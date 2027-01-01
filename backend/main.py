"""TalkyHands — FastAPI Backend Server (v2.0).

Run with:
    uvicorn backend.main:app --reload --port 8000
"""

from __future__ import annotations

import base64
import os
import re
import sqlite3
import urllib.parse
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from fastapi import FastAPI

app = FastAPI()

from backend.env_loader import load_dotenv_file

load_dotenv_file()

from backend import database as db  # noqa: E402
from backend.services import llm  # noqa: E402
from backend.services.chatbot import get_reply_payload  # noqa: E402
from backend.services.corrector import correct_text  # noqa: E402
from backend.services.denoiser import denoise_wav_bytes  # noqa: E402
from backend.services.emotion import analyze_emotion  # noqa: E402
from backend.services.notes import summarize_classroom_speech  # noqa: E402
from backend.services.recognizer import SignRecognizer, list_all_signs_metadata  # noqa: E402

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"

recognizer = SignRecognizer()


class ConnectionManager:
    """Broadcasts live notifications and emergency alerts to connected web clients."""

    def __init__(self) -> None:
        self.active: List[WebSocket] = []

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self.active.append(ws)

    def disconnect(self, ws: WebSocket) -> None:
        if ws in self.active:
            self.active.remove(ws)

    async def broadcast(self, payload: Dict[str, Any]) -> None:
        dead: List[WebSocket] = []
        for ws in self.active:
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(ws)


ws_manager = ConnectionManager()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db.init_db()
    recognizer.load_custom_signs(db.list_custom_signs(include_samples=True))
    yield


app = FastAPI(
    title="TalkyHands API",
    description=(
        "Communication Without Barriers — Auth, Dashboard Analytics, Two-Way Conversation, "
        "Sign Recognition, Avatar, Emotion, Hybrid AI Error Correction, Emergency SOS, "
        "Offline Sync, Custom Sign Trainer, Noise Removal, Notifications & Smart Classroom Notes."
    ),
    version="2.0.0",
    lifespan=lifespan,
)

raw_origins = os.environ.get(
    "ALLOWED_ORIGINS",
    "http://localhost:8000,http://127.0.0.1:8000",
)
allowed_origins = [o.strip() for o in raw_origins.split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=False if "*" in allowed_origins else True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# -------------------- Pydantic Schemas --------------------

class RegisterRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=80)
    email: str = Field(..., min_length=5, max_length=120)
    password: str = Field(..., min_length=6, max_length=120)
    role: str = "Student / User"
    preferred_lang: str = "en-IN"
    emergency_contact_name: str = ""
    emergency_contact_phone: str = ""


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=120)
    password: str = Field(..., min_length=1, max_length=120)


class ProfileUpdateRequest(BaseModel):
    name: Optional[str] = None
    role: Optional[str] = None
    preferred_lang: Optional[str] = None
    emergency_contact_name: Optional[str] = None
    emergency_contact_phone: Optional[str] = None


class RecognizeRequest(BaseModel):
    landmarks: List[float] = Field(..., description="Flattened 21x3 MediaPipe hand landmarks (63 floats)")
    hint_label: Optional[str] = Field(None, description="Optional metadata tag; never bypasses scoring")
    sequence: Optional[List[List[float]]] = Field(None, description="Optional frame sequence for Keras LSTM")
    gesture_speed: float = Field(0.35, ge=0.0, le=1.0)
    language: str = "en-IN"
    facial_cues: Optional[Dict[str, float]] = None


class EmotionRequest(BaseModel):
    text: str = ""
    sign_label: str = ""
    gesture_speed: float = Field(0.35, ge=0.0, le=1.0)
    facial_cues: Optional[Dict[str, float]] = None


class CorrectRequest(BaseModel):
    text: str
    language: str = "en-IN"
    save_history: bool = True
    emotion: Optional[str] = None
    confidence: Optional[float] = None


class TranslationCreateRequest(BaseModel):
    raw_gloss: str = Field(..., min_length=1, max_length=400)
    corrected_text: str = Field(..., min_length=1, max_length=600)
    language: str = "en-IN"
    emotion: str = "Calm"
    confidence: float = 0.9
    source: str = "conversation"


class TrainSignRequest(BaseModel):
    label: str = Field(..., min_length=1, max_length=40)
    phrase: str = Field(..., min_length=1, max_length=200)
    category: str = "Custom"
    samples: List[List[float]] = Field(..., min_length=1)


class NoteSummarizeRequest(BaseModel):
    transcript: str = Field(..., min_length=3)
    title: str = ""
    language: str = "en-IN"
    save: bool = True


class NotificationCreateRequest(BaseModel):
    sender: str = "System"
    channel: str = "App"
    message: str = Field(..., min_length=1, max_length=500)
    priority: str = "normal"


class EmergencyRequest(BaseModel):
    alert_type: str = "General SOS"
    message: str = "Emergency! I need immediate assistance."
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    location_label: str = "Location shared via TalkyHands"
    emotion: str = "Distressed"
    contact_phone: Optional[str] = None


class OfflineSyncRequest(BaseModel):
    custom_signs: List[TrainSignRequest] = []
    notes: List[NoteSummarizeRequest] = []
    emergencies: List[EmergencyRequest] = []
    translations: List[TranslationCreateRequest] = []


class ChatTurn(BaseModel):
    role: str = "user"
    text: str = ""


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=400)
    history: List[ChatTurn] = []
    language: str = "en-IN"


# -------------------- Auth Helpers --------------------

def _extract_bearer(authorization: Optional[str]) -> Optional[str]:
    if not authorization:
        return None
    parts = authorization.strip().split(" ", 1)
    if len(parts) == 2 and parts[0].lower() == "bearer":
        return parts[1].strip()
    return None


def get_optional_user(authorization: Optional[str] = Header(default=None)) -> Optional[Dict[str, Any]]:
    token = _extract_bearer(authorization)
    return db.get_user_by_token(token) if token else None


def require_user(authorization: Optional[str] = Header(default=None)) -> Dict[str, Any]:
    user = get_optional_user(authorization)
    if not user:
        raise HTTPException(status_code=401, detail="Authentication required. Please log in.")
    return user


# -------------------- Gloss Helper --------------------

SIGNABLE_WORDS = {
    "HELLO", "HI", "STOP", "YES", "NO", "HELP", "EMERGENCY", "LOVE", "GOOD", "WATER",
    "DOCTOR", "PLEASE", "THANK", "YOU", "PAIN", "SORRY", "CLASS", "ROOM", "HOME",
    "TOMORROW", "APPOINTMENT", "NOTEBOOK", "MOVE", "DRINK", "CALL", "WAIT", "FRIEND",
}


def text_to_gloss(message: str) -> List[str]:
    clean = message.upper()
    if "THANK YOU" in clean:
        clean = clean.replace("THANK YOU", "THANK_YOU")
    if "I LOVE YOU" in clean:
        clean = clean.replace("I LOVE YOU", "I_LOVE_YOU")
    tokens = re.findall(r"[A-Z0-9_'\u0900-\u097F]+", clean)
    gloss: List[str] = []
    stopwords = {"THE", "A", "AN", "IS", "ARE", "AM", "FOR", "TO", "AT", "IN", "ON", "OF", "AND", "YOUR", "MY", "BE"}
    for t in tokens:
        if t == "THANK_YOU":
            gloss.append("THANK YOU")
        elif t == "I_LOVE_YOU":
            gloss.append("I LOVE YOU")
        elif t in SIGNABLE_WORDS or (t not in stopwords and len(t) > 1):
            gloss.append(t)
    return gloss[:18] or tokens[:10]


# -------------------- Health & Dashboard --------------------

@app.get("/api/health")
def health() -> Dict[str, Any]:
    return {
        "status": "ok",
        "service": "TalkyHands",
        "version": "2.0.0",
        "ai_configured": llm.is_configured(),
        "ai_model": llm.get_model_name() if llm.is_configured() else None,
        "model": recognizer.get_model_info(),
        "counts": {
            "custom_signs": len(recognizer.custom_signs),
            "notes": len(db.list_notes(limit=100)),
            "notifications": len(db.list_notifications(limit=100)),
            "emergencies": len(db.list_emergency_logs(limit=100)),
        },
    }


@app.get("/api/dashboard/summary")
def dashboard_summary(user: Optional[Dict[str, Any]] = Depends(get_optional_user)) -> Dict[str, Any]:
    metrics = db.get_dashboard_metrics()
    return {
        **metrics,
        "model": recognizer.get_model_info(),
        "ai": {
            "configured": llm.is_configured(),
            "model": llm.get_model_name() if llm.is_configured() else "offline_fallback",
        },
        "user": user,
    }


# -------------------- Auth Endpoints --------------------

@app.post("/api/auth/register")
def register(req: RegisterRequest) -> Dict[str, Any]:
    if "@" not in req.email or "." not in req.email.split("@")[-1]:
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")
    try:
        user = db.create_user(
            name=req.name,
            email=req.email,
            password=req.password,
            role=req.role,
            preferred_lang=req.preferred_lang,
            emergency_contact_name=req.emergency_contact_name,
            emergency_contact_phone=req.emergency_contact_phone,
        )
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status_code=409, detail="An account with this email already exists.") from exc
    token = db.create_session(user["id"])
    return {"token": token, "user": user}


@app.post("/api/auth/login")
def login(req: LoginRequest) -> Dict[str, Any]:
    user = db.authenticate_user(req.email, req.password)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    token = db.create_session(user["id"])
    return {"token": token, "user": user}


@app.post("/api/auth/logout")
def logout(authorization: Optional[str] = Header(default=None)) -> Dict[str, str]:
    token = _extract_bearer(authorization)
    if token:
        db.delete_session(token)
    return {"status": "logged_out"}


@app.get("/api/auth/me")
def get_me(user: Dict[str, Any] = Depends(require_user)) -> Dict[str, Any]:
    return {"user": user}


@app.put("/api/auth/profile")
def update_profile(
    req: ProfileUpdateRequest,
    user: Dict[str, Any] = Depends(require_user),
) -> Dict[str, Any]:
    updated = db.update_user_profile(
        user["id"],
        name=req.name,
        role=req.role,
        preferred_lang=req.preferred_lang,
        emergency_contact_name=req.emergency_contact_name,
        emergency_contact_phone=req.emergency_contact_phone,
    )
    if not updated:
        raise HTTPException(status_code=404, detail="User not found.")
    return {"user": updated}


# -------------------- Signs & Recognition --------------------

@app.get("/api/signs")
def get_signs() -> Dict[str, Any]:
    return {
        "model": recognizer.get_model_info(),
        "signs": list_all_signs_metadata(recognizer),
    }


@app.post("/api/recognize")
def recognize_sign(req: RecognizeRequest) -> Dict[str, Any]:
    if len(req.landmarks) < 63:
        raise HTTPException(status_code=400, detail="Expected at least 63 floats (21 x 3 landmarks).")
    prediction = recognizer.predict(
        req.landmarks,
        hint_label=req.hint_label,
        sequence=req.sequence,
        language=req.language,
    )
    emotion = analyze_emotion(
        text=prediction.get("phrase_en") or prediction["phrase"],
        sign_label=prediction["label"],
        gesture_speed=req.gesture_speed,
        facial_cues=req.facial_cues,
    )
    return {
        "prediction": prediction,
        "emotion": emotion,
        "auto_emergency_suggested": bool(
            prediction["emergency"] and (prediction["confidence"] >= 0.68 or emotion["emotion"] == "Distressed")
        ),
    }


@app.post("/api/emotion")
def detect_emotion(req: EmotionRequest) -> Dict[str, Any]:
    return analyze_emotion(
        text=req.text,
        sign_label=req.sign_label,
        gesture_speed=req.gesture_speed,
        facial_cues=req.facial_cues,
    )


@app.post("/api/correct")
def error_correct(
    req: CorrectRequest,
    user: Optional[Dict[str, Any]] = Depends(get_optional_user),
) -> Dict[str, Any]:
    res = correct_text(req.text, language=req.language)
    if req.save_history and res.get("corrected"):
        emo = analyze_emotion(text=res["corrected"])
        db.save_translation(
            raw_gloss=req.text,
            corrected_text=res["corrected"],
            language=req.language,
            emotion=req.emotion or emo["emotion"],
            confidence=req.confidence or res.get("confidence", 0.94),
            source=res.get("engine", "offline_rules"),
            user_id=user["id"] if user else None,
        )
    return res


@app.get("/api/translations")
def get_translations(limit: int = 30) -> Dict[str, Any]:
    return {"translations": db.list_translations(limit=max(1, min(limit, 100)))}


@app.post("/api/translations")
def log_translation(
    req: TranslationCreateRequest,
    user: Optional[Dict[str, Any]] = Depends(get_optional_user),
) -> Dict[str, Any]:
    saved = db.save_translation(
        raw_gloss=req.raw_gloss,
        corrected_text=req.corrected_text,
        language=req.language,
        emotion=req.emotion,
        confidence=req.confidence,
        source=req.source,
        user_id=user["id"] if user else None,
    )
    return {"translation": saved}


@app.delete("/api/translations/{translation_id}")
def remove_translation(translation_id: int) -> Dict[str, Any]:
    if not db.delete_translation(translation_id):
        raise HTTPException(status_code=404, detail="Translation entry not found.")
    return {"status": "deleted", "id": translation_id}


@app.post("/api/signs/train")
def train_custom_sign(req: TrainSignRequest) -> Dict[str, Any]:
    valid_samples = [s[:63] for s in req.samples if len(s) >= 63]
    if not valid_samples:
        raise HTTPException(status_code=400, detail="Provide at least one valid 63-float landmark sample.")
    saved = db.upsert_custom_sign(req.label, req.phrase, req.category, valid_samples)
    recognizer.load_custom_signs(db.list_custom_signs(include_samples=True))
    return {
        "status": "trained",
        "sign": saved,
        "model": recognizer.get_model_info(),
    }


@app.delete("/api/signs/{label}")
def remove_custom_sign(label: str) -> Dict[str, Any]:
    deleted = db.delete_custom_sign(label)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Custom sign '{label}' not found.")
    recognizer.load_custom_signs(db.list_custom_signs(include_samples=True))
    return {"status": "deleted", "label": label.upper(), "model": recognizer.get_model_info()}


@app.get("/api/signs/export")
def export_custom_dataset() -> Dict[str, Any]:
    rows = db.list_custom_signs(include_samples=True)
    return {
        "app": "TalkyHands",
        "format": "mediapipe_hands_21x3",
        "total_classes": len(rows),
        "dataset": rows,
    }


# -------------------- Smart Classroom Notes --------------------

@app.post("/api/notes/summarize")
def create_smart_note(req: NoteSummarizeRequest) -> Dict[str, Any]:
    structured = summarize_classroom_speech(
        req.transcript,
        custom_title=req.title,
        language=req.language,
    )
    if req.save:
        saved = db.save_note(
            title=structured["title"],
            raw_transcript=req.transcript.strip(),
            summary=structured["summary"],
            key_points=structured["key_points"],
            action_items=structured["action_items"],
            glossary=structured["glossary"],
            quiz=structured.get("quiz", []),
        )
        return {
            "note": {**saved, "engine": structured.get("engine", "offline_extractive")},
            "word_count": structured["word_count"],
        }
    return {
        "note": {**structured, "raw_transcript": req.transcript.strip()},
        "word_count": structured["word_count"],
    }


@app.get("/api/notes")
def get_notes() -> Dict[str, Any]:
    return {"notes": db.list_notes()}


@app.delete("/api/notes/{note_id}")
def remove_note(note_id: int) -> Dict[str, Any]:
    if not db.delete_note(note_id):
        raise HTTPException(status_code=404, detail="Note not found.")
    return {"status": "deleted", "id": note_id}


# -------------------- Notifications & Emergency SOS --------------------

@app.get("/api/notifications")
def get_notifications() -> Dict[str, Any]:
    return {"notifications": db.list_notifications()}


@app.post("/api/notifications")
async def push_notification(req: NotificationCreateRequest) -> Dict[str, Any]:
    emo = analyze_emotion(text=req.message)
    gloss = text_to_gloss(req.message)
    priority = req.priority
    if emo["emotion"] == "Distressed" and priority == "normal":
        priority = "critical"
    elif emo["emotion"] == "Urgent" and priority == "normal":
        priority = "high"

    saved = db.save_notification(
        sender=req.sender.strip() or "System",
        channel=req.channel.strip() or "App",
        message=req.message.strip(),
        priority=priority,
        emotion=emo["emotion"],
        gloss=gloss,
    )
    await ws_manager.broadcast({"type": "notification", "data": saved, "emotion": emo})
    return {"notification": saved, "emotion": emo}


@app.post("/api/emergency")
async def trigger_emergency(
    req: EmergencyRequest,
    user: Optional[Dict[str, Any]] = Depends(get_optional_user),
) -> Dict[str, Any]:
    incident_id = f"SOS-{uuid.uuid4().hex[:6].upper()}"
    saved = db.save_emergency_log(
        incident_id=incident_id,
        alert_type=req.alert_type,
        message=req.message,
        latitude=req.latitude,
        longitude=req.longitude,
        location_label=req.location_label,
        emotion=req.emotion,
    )

    if req.latitude is not None and req.longitude is not None:
        coords = f"{req.latitude:.5f}, {req.longitude:.5f}"
        maps_url = f"https://maps.google.com/?q={req.latitude:.5f},{req.longitude:.5f}"
    else:
        coords = "Unavailable"
        maps_url = ""

    phone = (req.contact_phone or (user.get("emergency_contact_phone") if user else "") or "").strip()
    clean_phone = re.sub(r"[^0-9+]", "", phone)
    wa_digits = re.sub(r"[^0-9]", "", phone)

    sms_preview = (
        f"[{incident_id}] TALKYHANDS SOS ({req.alert_type}): {req.message} | "
        f"Location: {req.location_label} ({coords})"
        + (f" | Map: {maps_url}" if maps_url else "")
    )
    encoded = urllib.parse.quote(sms_preview)
    whatsapp_url = f"https://wa.me/{wa_digits}?text={encoded}" if wa_digits else f"https://wa.me/?text={encoded}"
    sms_uri = f"sms:{clean_phone}?body={encoded}" if clean_phone else f"sms:?body={encoded}"

    gloss = text_to_gloss(f"EMERGENCY {req.alert_type} {req.message}")
    notif = db.save_notification(
        sender="Emergency SOS",
        channel="Alert",
        message=f"{req.alert_type}: {req.message}",
        priority="critical",
        emotion="Distressed",
        gloss=gloss,
    )
    await ws_manager.broadcast({"type": "emergency", "data": saved, "notification": notif})
    return {
        "incident": saved,
        "sms_preview": sms_preview,
        "maps_url": maps_url,
        "whatsapp_url": whatsapp_url,
        "sms_uri": sms_uri,
        "tel_uri": "tel:112",
        "contact_phone": clean_phone,
        "notification": notif,
    }


@app.get("/api/emergency/logs")
def get_emergency_logs() -> Dict[str, Any]:
    return {"logs": db.list_emergency_logs()}


# -------------------- Audio Denoising --------------------

@app.post("/api/audio/denoise")
async def denoise_audio(
    file: UploadFile = File(...),
    highpass_hz: float = Form(100.0),
    lowpass_hz: float = Form(3800.0),
    gate_strength: float = Form(0.75),
) -> JSONResponse:
    raw = await file.read()
    if len(raw) > 15 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="File too large (max 15 MB).")
    try:
        cleaned_bytes, metrics = denoise_wav_bytes(
            raw,
            highpass_hz=highpass_hz,
            lowpass_hz=lowpass_hz,
            gate_strength=gate_strength,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Could not denoise WAV: {exc}") from exc

    return JSONResponse(
        {
            "metrics": metrics,
            "filename": f"denoised_{file.filename or 'audio.wav'}",
            "audio_base64": base64.b64encode(cleaned_bytes).decode("ascii"),
            "mime_type": "audio/wav",
        }
    )


# -------------------- Offline Sync --------------------

@app.post("/api/sync")
def sync_offline_queue(
    req: OfflineSyncRequest,
    user: Optional[Dict[str, Any]] = Depends(get_optional_user),
) -> Dict[str, Any]:
    synced = {"custom_signs": 0, "notes": 0, "emergencies": 0, "translations": 0}
    for s in req.custom_signs:
        valid = [x[:63] for x in s.samples if len(x) >= 63]
        if valid:
            db.upsert_custom_sign(s.label, s.phrase, s.category, valid)
            synced["custom_signs"] += 1
    if synced["custom_signs"] > 0:
        recognizer.load_custom_signs(db.list_custom_signs(include_samples=True))

    for n in req.notes:
        st = summarize_classroom_speech(n.transcript, custom_title=n.title, language=n.language)
        db.save_note(
            title=st["title"],
            raw_transcript=n.transcript.strip(),
            summary=st["summary"],
            key_points=st["key_points"],
            action_items=st["action_items"],
            glossary=st["glossary"],
            quiz=st.get("quiz", []),
        )
        synced["notes"] += 1

    for e in req.emergencies:
        db.save_emergency_log(
            incident_id=f"SOS-{uuid.uuid4().hex[:6].upper()}",
            alert_type=e.alert_type,
            message=e.message,
            latitude=e.latitude,
            longitude=e.longitude,
            location_label=e.location_label,
            emotion=e.emotion,
        )
        synced["emergencies"] += 1

    for t in req.translations:
        db.save_translation(
            raw_gloss=t.raw_gloss,
            corrected_text=t.corrected_text,
            language=t.language,
            emotion=t.emotion,
            confidence=t.confidence,
            source=t.source,
            user_id=user["id"] if user else None,
        )
        synced["translations"] += 1

    return {"status": "synced", "synced": synced, "model": recognizer.get_model_info()}


# -------------------- WebSocket & Chatbot --------------------

@app.websocket("/ws/notifications")
async def websocket_notifications(ws: WebSocket) -> None:
    await ws_manager.connect(ws)
    try:
        while True:
            msg = await ws.receive_text()
            if msg == "ping":
                await ws.send_json({"type": "pong"})
    except WebSocketDisconnect:
        ws_manager.disconnect(ws)


@app.post("/api/chat")
def chat(req: ChatRequest) -> Dict[str, str]:
    hist = [{"role": t.role, "text": t.text} for t in req.history]
    return get_reply_payload(req.message, history=hist, language=req.language)


# -------------------- Static Frontend & PWA --------------------

@app.get("/")
def serve_index() -> FileResponse:
    return FileResponse(FRONTEND_DIR / "index.html")


@app.get("/manifest.json")
def serve_manifest() -> FileResponse:
    return FileResponse(FRONTEND_DIR / "manifest.json", media_type="application/manifest+json")


@app.get("/sw.js")
def serve_sw() -> FileResponse:
    return FileResponse(FRONTEND_DIR / "sw.js", media_type="application/javascript")


if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")