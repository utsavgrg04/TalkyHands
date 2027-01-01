"""Hybrid Error Correction & Sign-Gloss Grammar Reconstruction Service.

1. When GEMINI_API_KEY is configured, uses Gemini (`gemini-3.8-flash`) with structured JSON
   to turn any choppy sign-language gloss sequence into fluent English or Hindi.
2. Falls back seamlessly to fast local Levenshtein edit-distance + grammar rules offline.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Tuple

from backend.services import llm

VOCABULARY: List[str] = [
    "hello", "hi", "namaste", "help", "please", "thank", "thanks", "you", "your", "sorry",
    "yes", "no", "water", "food", "coffee", "tea", "medicine", "doctor", "hospital",
    "ambulance", "nurse", "pain", "hurt", "headache", "fever", "dizzy", "allergic", "breathe",
    "blood", "emergency", "fire", "danger", "police", "call", "stop", "wait", "go", "going",
    "come", "home", "school", "college", "class", "classroom", "teacher", "student",
    "notebook", "exam", "library", "room", "bus", "train", "station", "lost", "where", "when",
    "what", "who", "how", "why", "need", "want", "like", "love", "good", "bad", "happy",
    "sad", "tired", "now", "today", "tomorrow", "morning", "night", "soon", "friend", "mom",
    "dad", "family", "phone", "message", "drink", "eat", "sleep", "rest", "bathroom",
    "restroom", "address", "name", "my", "me", "i", "we", "they", "is", "are", "am", "the",
    "a", "to", "for", "with", "in", "on", "at", "very", "much", "right", "here", "there",
    "safe", "okay", "ok", "sick", "appointment", "confirmed", "brought", "bring", "read",
    "write", "sign", "speak", "madad", "paani", "dard",
]

SHORTHAND: Dict[str, str] = {
    "u": "you", "ur": "your", "pls": "please", "plz": "please", "thx": "thanks",
    "ty": "thank you", "hlop": "help", "hlp": "help", "hlep": "help", "wter": "water",
    "wtr": "water", "docter": "doctor", "doc": "doctor", "dctr": "doctor",
    "hospitl": "hospital", "hsptl": "hospital", "emergncy": "emergency",
    "emrgncy": "emergency", "ambulence": "ambulance", "sory": "sorry", "srry": "sorry",
    "helo": "hello", "hlo": "hello", "thnk": "thank", "thnku": "thank you", "cls": "class",
    "msg": "message", "med": "medicine", "meds": "medicine", "idk": "I do not know",
    "cant": "cannot",
}

GLOSS_PATTERNS: List[Tuple[str, str, str]] = [
    (r"^i go hospital now pain$", "I am going to the hospital right now because I am in pain.", "मुझे दर्द हो रहा है, इसलिए मैं अभी अस्पताल जा रहा हूँ।"),
    (r"^i need doctor now$", "I need a doctor immediately.", "मुझे तुरंत डॉक्टर की ज़रूरत है।"),
    (r"^i need doctor$", "I need to see a doctor.", "मुझे डॉक्टर से मिलना है।"),
    (r"^i need help now$", "I need help right now!", "मुझे अभी मदद चाहिए!"),
    (r"^i need help$", "I need help, please.", "कृपया मेरी मदद कीजिए।"),
    (r"^help me now$", "Please help me right now!", "कृपया मेरी अभी मदद करें!"),
    (r"^help me please$", "Please help me.", "कृपया मेरी मदद करें।"),
    (r"^help me$", "Please help me.", "कृपया मेरी मदद करें।"),
    (r"^i need water please$", "May I please have some water?", "क्या मुझे कृपया थोड़ा पानी मिल सकता है?"),
    (r"^i need water$", "May I please have some water?", "क्या मुझे थोड़ा पानी मिल सकता है?"),
    (r"^need water$", "I would like some water, please.", "कृपया मुझे थोड़ा पानी दीजिए।"),
    (r"^thank you doctor$", "Thank you very much, doctor.", "बहुत धन्यवाद, डॉक्टर।"),
    (r"^i go home now$", "I am going home now.", "मैं अभी घर जा रहा हूँ।"),
    (r"^i go class now$", "I am going to class now.", "मैं अभी क्लास जा रहा हूँ।"),
    (r"^i am pain$", "I am in pain.", "मुझे दर्द हो रहा है।"),
    (r"^i pain$", "I am in pain.", "मुझे दर्द हो रहा है।"),
    (r"^my head pain$", "I have a headache.", "मेरे सिर में दर्द है।"),
    (r"^me need doctor$", "I need a doctor.", "मुझे डॉक्टर की ज़रूरत है।"),
    (r"^me need help$", "I need help.", "मुझे मदद चाहिए।"),
    (r"^me need water$", "I need some water.", "मुझे थोड़ा पानी चाहिए।"),
    (r"^i love you$", "I love you.", "मैं तुमसे प्यार करता हूँ।"),
    (r"^stop please$", "Please stop.", "कृपया रुक जाएं।"),
    (r"^wait please$", "Please wait a moment.", "कृपया एक पल प्रतीक्षा करें।"),
    (r"^sorry late$", "I am sorry for being late.", "देर होने के लिए मुझे खेद है।"),
    (r"^where bathroom$", "Excuse me, where is the bathroom?", "माफ़ कीजिए, बाथरूम कहाँ है?"),
    (r"^where restroom$", "Excuse me, where is the restroom?", "माफ़ कीजिए, वॉशरूम कहाँ है?"),
    (r"^where hospital$", "Where is the nearest hospital?", "सबसे नज़दीकी अस्पताल कहाँ है?"),
    (r"^call ambulance now$", "Please call an ambulance immediately!", "कृपया तुरंत एम्बुलेंस बुलाएं!"),
    (r"^call ambulance$", "Please call an ambulance!", "कृपया एम्बुलेंस बुलाएं!"),
    (r"^hello thank you$", "Hello, thank you very much!", "नमस्ते, आपका बहुत धन्यवाद!"),
]

WORD_TO_HI: Dict[str, str] = {
    "hello": "नमस्ते", "help": "मदद", "please": "कृपया", "thank": "धन्यवाद",
    "you": "आप", "water": "पानी", "doctor": "डॉक्टर", "hospital": "अस्पताल",
    "pain": "दर्द", "emergency": "आपातकाल", "stop": "रुकें", "wait": "इंतज़ार",
    "yes": "हाँ", "no": "नहीं", "sorry": "माफ़ कीजिए", "good": "अच्छा",
    "home": "घर", "class": "क्लास", "friend": "दोस्त", "ambulance": "एम्बुलेंस",
}


def levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, start=1):
        curr = [i]
        for j, cb in enumerate(b, start=1):
            ins = curr[j - 1] + 1
            dele = prev[j] + 1
            sub = prev[j - 1] + (0 if ca == cb else 1)
            curr.append(min(ins, dele, sub))
        prev = curr
    return prev[-1]


def _correct_token(token: str) -> Tuple[str, bool]:
    lower = token.lower()
    if lower in SHORTHAND:
        return SHORTHAND[lower], True
    if lower in VOCABULARY or len(lower) <= 2 or lower.isdigit():
        return lower, False

    best_word = lower
    best_dist = 999
    max_allowed = 1 if len(lower) <= 4 else 2
    for candidate in VOCABULARY:
        if abs(len(candidate) - len(lower)) > max_allowed:
            continue
        d = levenshtein(lower, candidate)
        if d < best_dist:
            best_dist = d
            best_word = candidate
    if best_dist <= max_allowed:
        return best_word, True
    return lower, False


def _local_correct(raw_text: str, language: str = "en-IN") -> Dict[str, Any]:
    raw_clean = re.sub(r"\s+", " ", raw_text.strip())
    if not raw_clean:
        return {
            "original": raw_text,
            "corrected": "",
            "changes": [],
            "grammar_applied": False,
            "confidence": 1.0,
            "language": language,
            "engine": "offline_rules",
        }

    tokens = re.findall(r"[A-Za-z0-9'\u0900-\u097F]+", raw_clean)
    corrected_tokens: List[str] = []
    changes: List[Dict[str, str]] = []

    for tok in tokens:
        if re.search(r"[\u0900-\u097F]", tok):
            if not corrected_tokens or corrected_tokens[-1] != tok:
                corrected_tokens.append(tok)
            continue
        fixed, was_fixed = _correct_token(tok)
        if was_fixed:
            changes.append({"from": tok, "to": fixed, "type": "spelling"})
        for part in fixed.split():
            if not corrected_tokens or corrected_tokens[-1] != part:
                corrected_tokens.append(part)
            else:
                changes.append({"from": tok, "to": "(deduplicated)", "type": "dedupe"})

    joined = " ".join(corrected_tokens).strip()
    grammar_applied = False
    sentence = joined

    for pattern, en_tpl, hi_tpl in GLOSS_PATTERNS:
        if re.match(pattern, joined):
            sentence = hi_tpl if language.startswith("hi") else en_tpl
            grammar_applied = True
            changes.append({"from": joined, "to": sentence, "type": "grammar"})
            break

    if not grammar_applied:
        if language.startswith("hi") and not re.search(r"[\u0900-\u097F]", joined):
            translated_words = [WORD_TO_HI.get(w, w) for w in corrected_tokens]
            sentence = " ".join(translated_words)
            if sentence != joined:
                grammar_applied = True
                changes.append({"from": joined, "to": sentence, "type": "translate_hi"})
        else:
            sentence = re.sub(r"\bme (need|want|go|am)\b", r"I \1", sentence)
            sentence = re.sub(r"\bi go\b", "I am going to", sentence)
            sentence = re.sub(r"\bi need (doctor|hospital|ambulance)\b", r"I need a \1", sentence)
            sentence = re.sub(r"\bi\b", "I", sentence)
            if sentence:
                sentence = sentence[0].upper() + sentence[1:]
                if sentence[-1] not in ".!?।":
                    if re.match(r"^(Where|When|What|Who|How|Why)\b", sentence):
                        sentence += "?"
                    elif any(w in sentence.lower() for w in ("emergency", "ambulance", "fire")):
                        sentence += "!"
                    else:
                        sentence += "."
            if sentence.lower().rstrip(".!?") != raw_clean.lower().rstrip(".!?"):
                grammar_applied = True

    conf = 0.94 if changes else 0.98
    return {
        "original": raw_clean,
        "corrected": sentence,
        "changes": changes,
        "grammar_applied": grammar_applied,
        "confidence": conf,
        "language": language,
        "engine": "offline_rules",
    }


def correct_text(raw_text: str, language: str = "en-IN", use_ai: bool = True) -> Dict[str, Any]:
    raw_clean = re.sub(r"\s+", " ", raw_text.strip())
    if not raw_clean:
        return _local_correct(raw_text, language=language)

    if use_ai and llm.is_configured():
        target_lang = "Hindi (Devanagari script)" if language.startswith("hi") else "natural Indian English"
        ai_res = llm.generate_json(
            prompt=(
                f"Input sign gloss or typo text: {raw_clean}\n"
                f"Output language: {target_lang}\n"
                "Return strict JSON with keys:\n"
                "- corrected: fluent natural sentence preserving urgency\n"
                "- changes: array of objects {from, to, type} where type is spelling|grammar|dedupe|translate\n"
                "- confidence: float between 0.75 and 0.99"
            ),
            system_instruction=(
                "You reconstruct choppy sign-language gloss sequences and fix spelling typos "
                "for deaf and hard-of-hearing users. Keep sentences concise and accurate. "
                "Never invent facts."
            ),
        )
        if ai_res and isinstance(ai_res.get("corrected"), str) and ai_res["corrected"].strip():
            raw_changes = ai_res.get("changes") if isinstance(ai_res.get("changes"), list) else []
            clean_changes = [
                {
                    "from": str(c.get("from", "")),
                    "to": str(c.get("to", "")),
                    "type": str(c.get("type", "grammar")),
                }
                for c in raw_changes
                if isinstance(c, dict)
            ]
            try:
                conf = max(0.5, min(0.99, float(ai_res.get("confidence", 0.95))))
            except (TypeError, ValueError):
                conf = 0.95
            return {
                "original": raw_clean,
                "corrected": ai_res["corrected"].strip(),
                "changes": clean_changes[:8],
                "grammar_applied": True,
                "confidence": round(conf, 2),
                "language": language,
                "engine": "gemini_ai",
            }

    return _local_correct(raw_clean, language=language)