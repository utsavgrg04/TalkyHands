"""SQLite persistence layer for TalkyHands."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import sqlite3
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

DB_PATH = Path(os.environ.get("TALKYHANDS_DB_PATH", str(Path(__file__).resolve().parent / "talkyhands.db")))
SESSION_TTL_DAYS = 14


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def hash_password(password: str, salt: Optional[str] = None) -> str:
    """Hash a password with PBKDF2-HMAC-SHA256 using stdlib only."""
    use_salt = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), use_salt.encode("utf-8"), 120_000)
    return f"{use_salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    if "$" not in stored_hash:
        return False
    salt, expected_hex = stored_hash.split("$", 1)
    candidate = hash_password(password, salt=salt).split("$", 1)[1]
    return hmac.compare_digest(candidate, expected_hex)


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with get_connection() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'Student / User',
                preferred_lang TEXT NOT NULL DEFAULT 'en-IN',
                emergency_contact_name TEXT NOT NULL DEFAULT '',
                emergency_contact_phone TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS sessions (
                token TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS translations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                raw_gloss TEXT NOT NULL,
                corrected_text TEXT NOT NULL,
                language TEXT NOT NULL DEFAULT 'en-IN',
                emotion TEXT NOT NULL DEFAULT 'Calm',
                confidence REAL NOT NULL DEFAULT 0.9,
                source TEXT NOT NULL DEFAULT 'offline_rules',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS custom_signs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                label TEXT NOT NULL UNIQUE,
                phrase TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT 'Custom',
                samples_json TEXT NOT NULL,
                sample_count INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS notes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                raw_transcript TEXT NOT NULL,
                summary TEXT NOT NULL,
                key_points_json TEXT NOT NULL,
                action_items_json TEXT NOT NULL,
                glossary_json TEXT NOT NULL,
                quiz_json TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sender TEXT NOT NULL,
                channel TEXT NOT NULL,
                message TEXT NOT NULL,
                priority TEXT NOT NULL DEFAULT 'normal',
                emotion TEXT NOT NULL DEFAULT 'Calm',
                gloss_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS emergency_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                incident_id TEXT NOT NULL,
                alert_type TEXT NOT NULL,
                message TEXT NOT NULL,
                latitude REAL,
                longitude REAL,
                location_label TEXT,
                emotion TEXT,
                dispatch_status TEXT NOT NULL DEFAULT 'logged',
                created_at TEXT NOT NULL
            );
            """
        )

        # Safe column migration if older DB exists without quiz_json
        cols = {row["name"] for row in conn.execute("PRAGMA table_info(notes)").fetchall()}
        if "quiz_json" not in cols:
            conn.execute("ALTER TABLE notes ADD COLUMN quiz_json TEXT NOT NULL DEFAULT '[]'")

        # Seed demo user so judges can test immediately
        demo_email = "demo@talkyhands.ai"
        existing_demo = conn.execute("SELECT id FROM users WHERE email = ?", (demo_email,)).fetchone()
        if not existing_demo:
            now = utc_now()
            conn.execute(
                """
                INSERT INTO users (name, email, password_hash, role, preferred_lang, emergency_contact_name, emergency_contact_phone, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    "Aarav Sharma",
                    demo_email,
                    hash_password("Talky@2026"),
                    "Demo User",
                    "en-IN",
                    "Family Emergency Contact",
                    "+919876543210",
                    now,
                    now,
                ),
            )

        # Seed initial notifications if empty
        if conn.execute("SELECT COUNT(*) FROM notifications").fetchone()[0] == 0:
            seed_notifications = [
                (
                    "Campus Alert",
                    "SMS",
                    "Class moved to Room 204. Please bring your lab notebook.",
                    "high",
                    "Urgent",
                    json.dumps(["CLASS", "MOVE", "ROOM", "204", "PLEASE", "NOTEBOOK"]),
                    utc_now(),
                ),
                (
                    "Dr. Priya Sharma",
                    "WhatsApp",
                    "Hello, your checkup appointment is confirmed for tomorrow at 10 AM.",
                    "normal",
                    "Calm",
                    json.dumps(["HELLO", "DOCTOR", "APPOINTMENT", "TOMORROW"]),
                    utc_now(),
                ),
                (
                    "Mom",
                    "WhatsApp",
                    "Thank you! I love you. Please drink water and call home soon.",
                    "normal",
                    "Happy",
                    json.dumps(["THANK YOU", "I LOVE YOU", "PLEASE", "WATER", "HOME"]),
                    utc_now(),
                ),
            ]
            conn.executemany(
                """
                INSERT INTO notifications (sender, channel, message, priority, emotion, gloss_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                seed_notifications,
            )

        # Seed a few translation logs if empty so the dashboard chart feels immediately alive
        if conn.execute("SELECT COUNT(*) FROM translations").fetchone()[0] == 0:
            demo_user_row = conn.execute("SELECT id FROM users WHERE email = ?", (demo_email,)).fetchone()
            uid = demo_user_row["id"] if demo_user_row else None
            seed_translations = [
                (uid, "HELLO THANK YOU", "Hello, thank you very much!", "en-IN", "Happy", 0.96, "demo_seed", utc_now()),
                (uid, "I NEED WATER PLEASE", "May I please have some water?", "en-IN", "Calm", 0.94, "demo_seed", utc_now()),
                (uid, "I GO HOSPITL NOW PAIN", "I am going to the hospital right now because I am in pain.", "en-IN", "Distressed", 0.95, "demo_seed", utc_now()),
                (uid, "WAIT PLEASE", "Please wait a moment.", "en-IN", "Urgent", 0.92, "demo_seed", utc_now()),
            ]
            conn.executemany(
                """
                INSERT INTO translations (user_id, raw_gloss, corrected_text, language, emotion, confidence, source, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                seed_translations,
            )

        conn.commit()


# -------------------- Users & Auth Sessions --------------------

def _public_user(row: sqlite3.Row) -> Dict[str, Any]:
    return {
        "id": row["id"],
        "name": row["name"],
        "email": row["email"],
        "role": row["role"],
        "preferred_lang": row["preferred_lang"],
        "emergency_contact_name": row["emergency_contact_name"],
        "emergency_contact_phone": row["emergency_contact_phone"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def create_user(
    name: str,
    email: str,
    password: str,
    role: str = "Student / User",
    preferred_lang: str = "en-IN",
    emergency_contact_name: str = "",
    emergency_contact_phone: str = "",
) -> Dict[str, Any]:
    clean_email = email.strip().lower()
    now = utc_now()
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO users (name, email, password_hash, role, preferred_lang, emergency_contact_name, emergency_contact_phone, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                name.strip(),
                clean_email,
                hash_password(password),
                role.strip() or "Student / User",
                preferred_lang.strip() or "en-IN",
                emergency_contact_name.strip(),
                emergency_contact_phone.strip(),
                now,
                now,
            ),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM users WHERE email = ?", (clean_email,)).fetchone()
        return _public_user(row)


def authenticate_user(email: str, password: str) -> Optional[Dict[str, Any]]:
    clean_email = email.strip().lower()
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM users WHERE email = ?", (clean_email,)).fetchone()
        if not row or not verify_password(password, row["password_hash"]):
            return None
        return _public_user(row)


def create_session(user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    now_dt = datetime.now(timezone.utc)
    exp_dt = now_dt + timedelta(days=SESSION_TTL_DAYS)
    with get_connection() as conn:
        conn.execute(
            "INSERT INTO sessions (token, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
            (token, user_id, now_dt.isoformat(), exp_dt.isoformat()),
        )
        conn.commit()
    return token


def get_user_by_token(token: str) -> Optional[Dict[str, Any]]:
    if not token:
        return None
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT u.*, s.expires_at
            FROM sessions s
            JOIN users u ON u.id = s.user_id
            WHERE s.token = ?
            """,
            (token,),
        ).fetchone()
        if not row:
            return None
        try:
            expires_at = datetime.fromisoformat(row["expires_at"])
        except ValueError:
            return None
        if expires_at < datetime.now(timezone.utc):
            conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
            conn.commit()
            return None
        return _public_user(row)


def delete_session(token: str) -> None:
    if not token:
        return
    with get_connection() as conn:
        conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
        conn.commit()


def update_user_profile(
    user_id: int,
    *,
    name: Optional[str] = None,
    role: Optional[str] = None,
    preferred_lang: Optional[str] = None,
    emergency_contact_name: Optional[str] = None,
    emergency_contact_phone: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not row:
            return None
        now = utc_now()
        conn.execute(
            """
            UPDATE users
            SET name = ?, role = ?, preferred_lang = ?, emergency_contact_name = ?, emergency_contact_phone = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                name.strip() if name is not None and name.strip() else row["name"],
                role.strip() if role is not None and role.strip() else row["role"],
                preferred_lang.strip() if preferred_lang is not None and preferred_lang.strip() else row["preferred_lang"],
                emergency_contact_name.strip() if emergency_contact_name is not None else row["emergency_contact_name"],
                emergency_contact_phone.strip() if emergency_contact_phone is not None else row["emergency_contact_phone"],
                now,
                user_id,
            ),
        )
        conn.commit()
        updated = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return _public_user(updated)


# -------------------- Translations History & Dashboard --------------------

def save_translation(
    raw_gloss: str,
    corrected_text: str,
    language: str = "en-IN",
    emotion: str = "Calm",
    confidence: float = 0.9,
    source: str = "offline_rules",
    user_id: Optional[int] = None,
) -> Dict[str, Any]:
    now = utc_now()
    with get_connection() as conn:
        cur = conn.execute(
            """
            INSERT INTO translations (user_id, raw_gloss, corrected_text, language, emotion, confidence, source, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (user_id, raw_gloss.strip(), corrected_text.strip(), language, emotion, float(confidence), source, now),
        )
        conn.commit()
        return {
            "id": cur.lastrowid,
            "user_id": user_id,
            "raw_gloss": raw_gloss.strip(),
            "corrected_text": corrected_text.strip(),
            "language": language,
            "emotion": emotion,
            "confidence": float(confidence),
            "source": source,
            "created_at": now,
        }


def list_translations(limit: int = 30) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM translations ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


def delete_translation(translation_id: int) -> bool:
    with get_connection() as conn:
        cur = conn.execute("DELETE FROM translations WHERE id = ?", (translation_id,))
        conn.commit()
        return cur.rowcount > 0


def get_dashboard_metrics() -> Dict[str, Any]:
    with get_connection() as conn:
        total_translations = conn.execute("SELECT COUNT(*) FROM translations").fetchone()[0]
        total_custom_signs = conn.execute("SELECT COUNT(*) FROM custom_signs").fetchone()[0]
        total_notes = conn.execute("SELECT COUNT(*) FROM notes").fetchone()[0]
        total_notifications = conn.execute("SELECT COUNT(*) FROM notifications").fetchone()[0]
        total_emergencies = conn.execute("SELECT COUNT(*) FROM emergency_logs").fetchone()[0]
        total_users = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]

        tr_rows = conn.execute("SELECT * FROM translations ORDER BY id DESC LIMIT 100").fetchall()
        note_rows = conn.execute("SELECT id, title, created_at FROM notes ORDER BY id DESC LIMIT 5").fetchall()
        em_rows = conn.execute("SELECT incident_id, alert_type, location_label, created_at FROM emergency_logs ORDER BY id DESC LIMIT 5").fetchall()

    emotions = Counter(r["emotion"] for r in tr_rows)
    token_counter: Counter[str] = Counter()
    for r in tr_rows:
        for tok in r["raw_gloss"].upper().replace("THANK YOU", "THANK_YOU").replace("I LOVE YOU", "I_LOVE_YOU").split():
            if len(tok) > 1:
                token_counter[tok.replace("_", " ")] += 1

    avg_conf = round(
        sum(float(r["confidence"]) for r in tr_rows) / len(tr_rows), 3
    ) if tr_rows else 0.0

    return {
        "counts": {
            "translations": total_translations,
            "custom_signs": total_custom_signs,
            "notes": total_notes,
            "notifications": total_notifications,
            "emergencies": total_emergencies,
            "users": total_users,
        },
        "avg_confidence": avg_conf,
        "emotion_breakdown": dict(emotions.most_common()),
        "top_signs": [{"label": k, "count": v} for k, v in token_counter.most_common(6)],
        "recent_translations": [dict(r) for r in tr_rows[:6]],
        "recent_notes": [dict(r) for r in note_rows],
        "recent_emergencies": [dict(r) for r in em_rows],
    }


# -------------------- Custom Signs --------------------

def upsert_custom_sign(
    label: str, phrase: str, category: str, new_samples: List[List[float]]
) -> Dict[str, Any]:
    clean_label = label.strip().upper()
    now = utc_now()
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM custom_signs WHERE label = ?", (clean_label,)
        ).fetchone()
        if row:
            existing = json.loads(row["samples_json"])
            merged = (existing + new_samples)[-50:]
            conn.execute(
                """
                UPDATE custom_signs
                SET phrase = ?, category = ?, samples_json = ?, sample_count = ?, updated_at = ?
                WHERE label = ?
                """,
                (phrase.strip(), category.strip(), json.dumps(merged), len(merged), now, clean_label),
            )
            conn.commit()
            return {
                "id": row["id"],
                "label": clean_label,
                "phrase": phrase.strip(),
                "category": category.strip(),
                "sample_count": len(merged),
                "updated_at": now,
            }

        capped = new_samples[-50:]
        cur = conn.execute(
            """
            INSERT INTO custom_signs (label, phrase, category, samples_json, sample_count, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (clean_label, phrase.strip(), category.strip(), json.dumps(capped), len(capped), now, now),
        )
        conn.commit()
        return {
            "id": cur.lastrowid,
            "label": clean_label,
            "phrase": phrase.strip(),
            "category": category.strip(),
            "sample_count": len(capped),
            "created_at": now,
            "updated_at": now,
        }


def list_custom_signs(include_samples: bool = False) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM custom_signs ORDER BY updated_at DESC").fetchall()
    result = []
    for row in rows:
        item: Dict[str, Any] = {
            "id": row["id"],
            "label": row["label"],
            "phrase": row["phrase"],
            "category": row["category"],
            "sample_count": row["sample_count"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }
        if include_samples:
            item["samples"] = json.loads(row["samples_json"])
        result.append(item)
    return result


def delete_custom_sign(label: str) -> bool:
    clean_label = label.strip().upper()
    with get_connection() as conn:
        cur = conn.execute("DELETE FROM custom_signs WHERE label = ?", (clean_label,))
        conn.commit()
        return cur.rowcount > 0


# -------------------- Notes --------------------

def save_note(
    title: str,
    raw_transcript: str,
    summary: str,
    key_points: List[str],
    action_items: List[str],
    glossary: List[Dict[str, str]],
    quiz: Optional[List[Dict[str, str]]] = None,
) -> Dict[str, Any]:
    now = utc_now()
    quiz_list = quiz or []
    with get_connection() as conn:
        cur = conn.execute(
            """
            INSERT INTO notes (title, raw_transcript, summary, key_points_json, action_items_json, glossary_json, quiz_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                title,
                raw_transcript,
                summary,
                json.dumps(key_points),
                json.dumps(action_items),
                json.dumps(glossary),
                json.dumps(quiz_list),
                now,
            ),
        )
        conn.commit()
        return {
            "id": cur.lastrowid,
            "title": title,
            "raw_transcript": raw_transcript,
            "summary": summary,
            "key_points": key_points,
            "action_items": action_items,
            "glossary": glossary,
            "quiz": quiz_list,
            "created_at": now,
        }


def list_notes(limit: int = 25) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM notes ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [
        {
            "id": row["id"],
            "title": row["title"],
            "raw_transcript": row["raw_transcript"],
            "summary": row["summary"],
            "key_points": json.loads(row["key_points_json"]),
            "action_items": json.loads(row["action_items_json"]),
            "glossary": json.loads(row["glossary_json"]),
            "quiz": json.loads(row["quiz_json"]) if "quiz_json" in row.keys() and row["quiz_json"] else [],
            "created_at": row["created_at"],
        }
        for row in rows
    ]


def delete_note(note_id: int) -> bool:
    with get_connection() as conn:
        cur = conn.execute("DELETE FROM notes WHERE id = ?", (note_id,))
        conn.commit()
        return cur.rowcount > 0


# -------------------- Notifications --------------------

def save_notification(
    sender: str,
    channel: str,
    message: str,
    priority: str,
    emotion: str,
    gloss: List[str],
) -> Dict[str, Any]:
    now = utc_now()
    with get_connection() as conn:
        cur = conn.execute(
            """
            INSERT INTO notifications (sender, channel, message, priority, emotion, gloss_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (sender, channel, message, priority, emotion, json.dumps(gloss), now),
        )
        conn.commit()
        return {
            "id": cur.lastrowid,
            "sender": sender,
            "channel": channel,
            "message": message,
            "priority": priority,
            "emotion": emotion,
            "gloss": gloss,
            "created_at": now,
        }


def list_notifications(limit: int = 30) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM notifications ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [
        {
            "id": row["id"],
            "sender": row["sender"],
            "channel": row["channel"],
            "message": row["message"],
            "priority": row["priority"],
            "emotion": row["emotion"],
            "gloss": json.loads(row["gloss_json"]),
            "created_at": row["created_at"],
        }
        for row in rows
    ]


# -------------------- Emergency Logs --------------------

def save_emergency_log(
    incident_id: str,
    alert_type: str,
    message: str,
    latitude: Optional[float],
    longitude: Optional[float],
    location_label: str,
    emotion: str,
) -> Dict[str, Any]:
    now = utc_now()
    with get_connection() as conn:
        cur = conn.execute(
            """
            INSERT INTO emergency_logs (incident_id, alert_type, message, latitude, longitude, location_label, emotion, dispatch_status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'dispatched_ready', ?)
            """,
            (incident_id, alert_type, message, latitude, longitude, location_label, emotion, now),
        )
        conn.commit()
        return {
            "id": cur.lastrowid,
            "incident_id": incident_id,
            "alert_type": alert_type,
            "message": message,
            "latitude": latitude,
            "longitude": longitude,
            "location_label": location_label,
            "emotion": emotion,
            "dispatch_status": "dispatched_ready",
            "created_at": now,
        }


def list_emergency_logs(limit: int = 20) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM emergency_logs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [dict(row) for row in rows]