"""End-to-end smoke test suite for TalkyHands v2.0 FastAPI backend.

Run with:
    python3 backend/tests/test_api.py
"""

from __future__ import annotations

import io
import math
import os
import struct
import sys
import tempfile
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

# Use isolated temp DB so tests never dirty the repo database
_tmp_db = Path(tempfile.gettempdir()) / "talkyhands_test_suite.db"
if _tmp_db.exists():
    _tmp_db.unlink()
os.environ["TALKYHANDS_DB_PATH"] = str(_tmp_db)

from fastapi.testclient import TestClient  # noqa: E402
from backend.main import app  # noqa: E402


def make_synthetic_landmarks(pattern: list[float], spread: float = 0.5) -> list[float]:
    pts = [[0.5, 0.85, 0.0]]
    mcp_x = [0.38, 0.42, 0.50, 0.58, 0.66]
    mcp_y = [0.74, 0.62, 0.60, 0.62, 0.66]
    fan_delta = 0.045 + spread * 0.095
    for f in range(5):
        ext = max(0.0, min(1.0, pattern[f]))
        bx, by = mcp_x[f], mcp_y[f]
        if f == 0:
            pts.append([bx + 0.02, by + 0.05, 0.0])
            pts.append([bx - 0.02 * ext, by - 0.02, 0.0])
            pts.append([bx - 0.03 - 0.10 * ext, by - 0.05 - 0.03 * ext, 0.0])
            pts.append([bx - 0.02 - 0.21 * ext, by - 0.06 - 0.07 * ext, 0.0])
        else:
            tx = 0.50 + (f - 2) * fan_delta * ext
            pip_y = by - 0.07 - 0.04 * ext
            tip_ratio = 0.90 + ext * 0.42
            tip_y = 0.85 - (0.85 - pip_y) * tip_ratio
            dip_y = pip_y + (tip_y - pip_y) * 0.55
            pts.append([bx, by, 0.0])
            pts.append([bx + (tx - bx) * 0.35, pip_y, 0.0])
            pts.append([bx + (tx - bx) * 0.72, dip_y, -0.02 * (1 - ext)])
            pts.append([tx, tip_y, -0.04 * (1 - ext)])
    return [c for p in pts for c in p]


def make_noisy_wav() -> bytes:
    sr = 16000
    n = sr  # 1s
    samples = []
    for i in range(n):
        t = i / sr
        tone = 0.35 * math.sin(2 * math.pi * 440 * t) if 0.25 <= t <= 0.75 else 0.0
        hum = 0.04 * math.sin(2 * math.pi * 50 * t)
        samples.append(int(max(-32767, min(32767, (tone + hum) * 32767))))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(struct.pack(f"<{len(samples)}h", *samples))
    return buf.getvalue()


def main() -> None:
    with TestClient(app) as client:
        # 1. Health & static assets
        r = client.get("/api/health")
        assert r.status_code == 200 and r.json()["service"] == "TalkyHands", r.text
        assert client.get("/").status_code == 200
        assert client.get("/manifest.json").status_code == 200
        assert client.get("/sw.js").status_code == 200
        assert client.get("/static/js/chatbot-robot.png").status_code == 200
        print("OK: health & static assets (including chatbot-robot.png)")

        # 2. Auth: demo login, register, /me, profile update, logout
        r = client.post("/api/auth/login", json={"email": "demo@talkyhands.ai", "password": "Talky@2026"})
        assert r.status_code == 200, r.text
        demo_tok = r.json()["token"]

        r = client.post(
            "/api/auth/register",
            json={
                "name": "Priya Test",
                "email": "priya@example.com",
                "password": "Password123!",
                "role": "Student / User",
                "emergency_contact_phone": "+919999888877",
            },
        )
        assert r.status_code == 200, r.text
        tok = r.json()["token"]
        headers = {"Authorization": f"Bearer {tok}"}

        r = client.get("/api/auth/me", headers=headers)
        assert r.status_code == 200 and r.json()["user"]["email"] == "priya@example.com", r.text

        r = client.put(
            "/api/auth/profile",
            headers=headers,
            json={"preferred_lang": "hi-IN", "emergency_contact_name": "Mom"},
        )
        assert r.status_code == 200 and r.json()["user"]["preferred_lang"] == "hi-IN", r.text
        assert client.post("/api/auth/logout", headers={"Authorization": f"Bearer {demo_tok}"}).status_code == 200
        print("OK: auth register/login/me/profile/logout")

        # 3. Real landmark recognition (NO hardcoded hint_label!)
        lm_hello = make_synthetic_landmarks([1.0, 1.0, 1.0, 1.0, 1.0], spread=0.90)
        r = client.post("/api/recognize", json={"landmarks": lm_hello, "language": "en-IN"})
        assert r.status_code == 200 and r.json()["prediction"]["label"] == "HELLO", r.text

        lm_water = make_synthetic_landmarks([0.05, 1.0, 1.0, 1.0, 0.0], spread=0.75)
        r = client.post("/api/recognize", json={"landmarks": lm_water, "language": "hi-IN"})
        assert r.status_code == 200 and r.json()["prediction"]["label"] == "WATER", r.text
        assert "पानी" in r.json()["prediction"]["phrase"], r.text
        print("OK: real geometric recognition (EN & HI, no shortcut)")

        # 4. Custom sign train -> recognize -> delete
        lm_shaka = make_synthetic_landmarks([1.0, 0.0, 0.0, 0.0, 1.0], spread=0.70)
        r = client.post(
            "/api/signs/train",
            json={"label": "CHAI", "phrase": "Let's have chai!", "category": "Daily", "samples": [lm_shaka, lm_shaka, lm_shaka]},
        )
        assert r.status_code == 200, r.text
        r = client.post("/api/recognize", json={"landmarks": lm_shaka})
        assert r.json()["prediction"]["label"] == "CHAI", r.text
        assert client.delete("/api/signs/CHAI").status_code == 200
        print("OK: custom sign train / recognize / delete")

        # 5. Error correction (EN + HI) & dashboard analytics
        r = client.post("/api/correct", headers=headers, json={"text": "I GO HOSPITL NOW PAIN", "language": "en-IN"})
        assert r.status_code == 200 and "hospital" in r.json()["corrected"].lower(), r.text
        r = client.post("/api/correct", headers=headers, json={"text": "I NEED WATER", "language": "hi-IN"})
        assert r.status_code == 200 and "पानी" in r.json()["corrected"], r.text
        print("OK: error correction (EN & HI)")

        # 6. Classroom notes + quiz flashcards
        sample = (
            "Welcome everyone. MediaPipe extracts 21 hand landmarks for real-time recognition. "
            "LSTM models process temporal sequences with high accuracy. "
            "Remember to submit your assignment by Friday before 5 PM."
        )
        r = client.post("/api/notes/summarize", json={"transcript": sample, "save": True})
        assert r.status_code == 200 and len(r.json()["note"]["quiz"]) >= 1, r.text
        note_id = r.json()["note"]["id"]
        assert client.delete(f"/api/notes/{note_id}").status_code == 200
        print("OK: classroom notes + flashcards + delete")

        # 7. Notifications & Emergency SOS with real dispatch links
        r = client.post("/api/notifications", json={"sender": "Lab", "channel": "SMS", "message": "Help! Emergency exit open."})
        assert r.status_code == 200 and r.json()["notification"]["priority"] in ("high", "critical"), r.text

        r = client.post(
            "/api/emergency",
            headers=headers,
            json={"alert_type": "Call Ambulance", "message": "Need help fast", "latitude": 28.6139, "longitude": 77.2090},
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["tel_uri"] == "tel:112"
        assert "wa.me/919999888877" in body["whatsapp_url"], body
        assert "maps.google.com/?q=28.61390,77.20900" in body["maps_url"], body
        print("OK: notifications & SOS actionable links (112, SMS, WhatsApp, Maps)")

        # 8. WAV Denoiser honest metrics
        wav_bytes = make_noisy_wav()
        r = client.post("/api/audio/denoise", files={"file": ("test.wav", wav_bytes, "audio/wav")})
        assert r.status_code == 200, r.text
        m = r.json()["metrics"]
        assert "noise_floor_reduction_db" in m and "snr_before_db" in m and "snr_after_db" in m, m
        print(f"OK: WAV denoiser (floor drop={m['noise_floor_reduction_db']} dB, gated={m['gated_frames_pct']}%)")

        # 9. Chatbot clean fallback (no ugly error prefix!)
        r = client.post("/api/chat", json={"message": "How does Two-Way Talk work?", "language": "en-IN"})
        assert r.status_code == 200, r.text
        reply = r.json()["reply"]
        assert "(AI key not set)" not in reply and "Two-Way Talk" in reply, r.json()
        print(f"OK: chatbot clean response (mode={r.json()['mode']})")

        # 10. Dashboard summary
        r = client.get("/api/dashboard/summary", headers=headers)
        assert r.status_code == 200 and r.json()["counts"]["translations"] >= 5, r.text
        print("OK: dashboard summary KPIs & analytics")

    if _tmp_db.exists():
        _tmp_db.unlink()
    print("\nALL 10 TALKYHANDS v2.0 SMOKE TESTS PASSED!")


if __name__ == "__main__":
    main()
