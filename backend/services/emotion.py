"""Emotion & Tone Analyzer for TalkyHands.

Combines English + Hindi text sentiment, sign urgency cues, gesture speed/intensity,
and optional facial landmark ratios. Transparently reports engine source.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

LEXICON: Dict[str, List[str]] = {
    "Distressed": [
        "pain", "hurt", "bleeding", "scared", "panic", "cant breathe", "can't breathe",
        "allergic", "dizzy", "chest", "danger", "fire", "trapped", "attack", "cry",
        "sick", "fever", "broken", "faint", "emergency", "sos", "ambulance",
        "दर्द", "आपातकाल", "खतरा", "आग", "एम्बुलेंस", "चक्कर", "घबराहट", "बीमार",
    ],
    "Urgent": [
        "help", "now", "quick", "hurry", "immediately", "asap", "fast", "stop",
        "wait", "urgent", "doctor", "hospital", "alert", "warning", "moved",
        "deadline", "important", "attention", "late",
        "मदद", "तुरंत", "अभी", "डॉक्टर", "अस्पताल", "रुकें", "जल्दी", "चेतावनी",
    ],
    "Happy": [
        "happy", "good", "great", "thank", "thanks", "love", "awesome", "nice",
        "welcome", "glad", "smile", "proud", "excited", "fun", "wonderful", "congrats",
        "hello", "friend", "namaste",
        "नमस्ते", "धन्यवाद", "अच्छा", "प्यार", "खुश", "बधाई", "दोस्त",
    ],
    "Confused": [
        "confused", "what", "why", "where", "repeat", "again", "understand",
        "question", "lost", "help me find", "which", "unclear", "sorry", "how",
        "कहाँ", "क्या", "क्यों", "कैसे", "माफ़", "दोहराएं", "समझ",
    ],
}

PROSODY_MAP: Dict[str, Dict[str, Any]] = {
    "Calm": {"rate": 0.96, "pitch": 1.0, "color": "#0F766E", "emoji": "😌", "expression": "neutral"},
    "Happy": {"rate": 1.04, "pitch": 1.16, "color": "#059669", "emoji": "😊", "expression": "happy"},
    "Urgent": {"rate": 1.18, "pitch": 1.12, "color": "#B45309", "emoji": "⚡", "expression": "urgent"},
    "Distressed": {"rate": 1.24, "pitch": 1.22, "color": "#DC2626", "emoji": "🚨", "expression": "distressed"},
    "Confused": {"rate": 0.90, "pitch": 1.08, "color": "#2563EB", "emoji": "🤔", "expression": "confused"},
}


def analyze_emotion(
    text: str = "",
    sign_label: str = "",
    gesture_speed: float = 0.35,
    facial_cues: Optional[Dict[str, float]] = None,
) -> Dict[str, Any]:
    """Analyze emotion from EN/HI text, active sign, gesture velocity, and optional facial cues."""
    scores: Dict[str, float] = {
        "Calm": 0.28,
        "Happy": 0.10,
        "Urgent": 0.10,
        "Distressed": 0.05,
        "Confused": 0.08,
    }

    combined = f"{text} {sign_label}".lower()
    reasons: List[str] = []

    for emotion, keywords in LEXICON.items():
        hits = []
        for kw in keywords:
            if re.search(r"[\u0900-\u097F]", kw):
                if kw in combined:
                    hits.append(kw)
            elif re.search(rf"\b{re.escape(kw)}\b", combined):
                hits.append(kw)
        if hits:
            scores[emotion] += 0.34 * min(len(hits), 3)
            reasons.append(f"Keywords: {', '.join(hits[:3])}")

    if "!" in text:
        if scores["Urgent"] > 0.20 or scores["Distressed"] > 0.15:
            scores["Urgent"] += 0.22
            scores["Distressed"] += 0.14 if scores["Distressed"] > 0.15 else 0.0
            reasons.append("High-emphasis alert punctuation (!)")
        elif scores["Happy"] > 0.20:
            scores["Happy"] += 0.22
            reasons.append("Warm exclamation (!)")
        else:
            scores["Urgent"] += 0.10
            reasons.append("Emphasis punctuation (!)")
    if "?" in text:
        scores["Confused"] += 0.35
        reasons.append("Question tone (?)")
    if len(text) >= 4 and text.isupper() and re.search(r"[A-Z]", text):
        scores["Urgent"] += 0.24
        reasons.append("All-caps urgency")

    if gesture_speed >= 0.72:
        scores["Urgent"] += 0.25
        scores["Distressed"] += 0.15
        reasons.append("Rapid signing velocity")
    elif gesture_speed <= 0.22:
        scores["Calm"] += 0.18

    if facial_cues:
        smile = float(facial_cues.get("smile", 0.0))
        brow_raise = float(facial_cues.get("brow_raise", 0.0))
        mouth_open = float(facial_cues.get("mouth_open", 0.0))
        brow_furrow = float(facial_cues.get("brow_furrow", 0.0))

        if smile > 0.55:
            scores["Happy"] += 0.45
            reasons.append("Facial smile cue")
        if brow_furrow > 0.55:
            scores["Distressed"] += 0.30
            scores["Urgent"] += 0.18
            reasons.append("Furrowed brow cue")
        if brow_raise > 0.60 and mouth_open > 0.45:
            scores["Urgent"] += 0.30
            scores["Confused"] += 0.18
            reasons.append("Raised brow / open mouth cue")

    ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)
    total = sum(scores.values()) or 1.0
    top_emotion, top_score = ranked[0]
    confidence = round(min(0.98, max(0.38, top_score / total + 0.28)), 2)

    prosody = PROSODY_MAP[top_emotion]
    return {
        "emotion": top_emotion,
        "confidence": confidence,
        "expression": prosody["expression"],
        "emoji": prosody["emoji"],
        "color": prosody["color"],
        "speech_rate": prosody["rate"],
        "speech_pitch": prosody["pitch"],
        "reasons": reasons[:4] or ["Neutral baseline prosody"],
        "scores": {k: round(v / total, 3) for k, v in ranked},
        "engine": "multimodal_lexicon",
    }