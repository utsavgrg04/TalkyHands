"""TalkyHands AI chatbot: Gemini AI answers with multi-turn memory and clean offline help fallback."""

from __future__ import annotations

import re
from typing import Dict, List, Optional

from backend.services import llm

TOPICS = [
    (
        ("hello", "hi", "hey", "namaste", "नमस्ते"),
        "Hello! I'm your TalkyHands assistant. Ask me about the Dashboard, Two-Way Conversation, Live Translator, Avatar, Classroom Notes, AI Trainer, Audio Denoiser, or Emergency SOS.",
        "नमस्ते! मैं TalkyHands सहायक हूँ। आप डैशबोर्ड, टू-वे बातचीत, लाइव ट्रांसलेटर, अवतार, क्लासरूम नोट्स, AI ट्रेनर, ऑडियो डेनॉइज़र या इमरजेंसी SOS के बारे में पूछ सकते हैं।",
    ),
    (
        ("sos", "emergency", "danger", "ambulance", "help", "आपातकाल", "मदद"),
        "Press the red SOS button in the sidebar or open Emergency SOS. You can dial 112, send a pre-filled SMS, or share your GPS pin on WhatsApp. In real danger, call 112 immediately.",
        "साइडबार में लाल SOS बटन दबाएं या Emergency SOS टैब खोलें। आप 112 पर कॉल कर सकते हैं, SMS भेज सकते हैं या WhatsApp पर GPS लोकेशन शेयर कर सकते हैं। गंभीर खतरे में तुरंत 112 कॉल करें।",
    ),
    (
        ("dashboard", "stats", "analytics", "login", "account", "profile"),
        "Use the Dashboard tab to track total translations, emotion distribution, top signs, and saved items. Click your profile chip to update your emergency contact and default language (English/Hindi).",
        "Dashboard टैब में कुल अनुवाद, भावनाओं का ग्राफ, प्रमुख संकेत और हाल की गतिविधि देखें। अपना इमरजेंसी कॉन्टैक्ट और भाषा बदलने के लिए प्रोफाइल बटन पर क्लिक करें।",
    ),
    (
        ("conversation", "two-way", "chat", "talk"),
        "Open the Two-Way Talk tab for split-screen live conversation: one side translates signs into speech, and the other turns spoken English/Hindi into captions plus avatar signing.",
        "Two-Way Talk टैब खोलें: एक तरफ संकेत आवाज़ में बदलते हैं, दूसरी तरफ बोली गई अंग्रेज़ी/हिंदी कैप्शन और अवतार साइन में दिखती है।",
    ),
    (
        ("recognize", "recognition", "camera", "translate", "translator"),
        "Open Live Translator, click Start Camera to track hand landmarks with stability debouncing, or test signs instantly using the Demo Sign Pad. Switch EN / HI anytime in the top bar.",
        "Live Translator खोलें और Start Camera दबाएं। आप नीचे Demo Sign Pad से भी तुरंत टेस्ट कर सकते हैं और ऊपर EN / HI भाषा बदल सकते हैं।",
    ),
    (
        ("avatar", "notification", "alert", "alerts"),
        "Open Avatar & Alerts to type or speak any message and see it animated by the signing avatar with real-time WebSocket notifications and emotion expressions.",
        "Avatar & Alerts टैब में कोई भी संदेश लिखें या बोलें और उसे अवतार के संकेतों व भावनाओं के साथ लाइव देखें।",
    ),
    (
        ("notes", "classroom", "lecture", "summary", "quiz", "flashcard"),
        "Open Classroom Notes to capture live captions, generate structured summaries, deadlines, glossary terms, and quick quiz flashcards, then export as Markdown.",
        "Classroom Notes में लाइव कैप्शन रिकॉर्ड करें, सारांश, डेडलाइन, शब्दावली और क्विज़ फ्लैशकार्ड बनाएं, और Markdown में एक्सपोर्ट करें।",
    ),
    (
        ("train", "trainer", "custom", "learn"),
        "Open AI Trainer & Audio to record custom gestures (even with a 3-shot webcam countdown) and immediately recognize them using the live k-NN classifier.",
        "AI Trainer & Audio टैब में वेबकैम से नए कस्टम साइन रिकॉर्ड करें और उन्हें तुरंत लाइव पहचानें।",
    ),
    (
        ("noise", "audio", "denoise", "mic", "wav"),
        "Open AI Trainer & Audio to filter live mic noise, record a 5-second A/B sample to hear Raw vs Denoised audio, or upload any 16-bit PCM WAV file for honest server-side DSP denoising.",
        "AI Trainer & Audio में लाइव माइक नॉइज़ हटाएं, 5-सेकंड का Raw बनाम Denoised ऑडियो सुनें, या WAV फ़ाइल अपलोड करें।",
    ),
    (
        ("offline", "internet", "pwa", "sync"),
        "TalkyHands caches its app shell via a Service Worker and queues custom signs, notes, and SOS logs locally in offline mode — syncing automatically once you reconnect.",
        "TalkyHands ऑफलाइन मोड में कस्टम साइन, नोट्स और SOS अलर्ट स्थानीय रूप से सेव करता है और ऑनलाइन आने पर अपने आप सिंक कर देता है।",
    ),
    (
        ("thanks", "thank", "धन्यवाद"),
        "You're welcome! Happy to help you communicate without barriers.",
        "आपका स्वागत है! बिना बाधा संवाद करने में मदद करके खुशी हुई।",
    ),
]

SYSTEM_PROMPT = (
    "You are the friendly AI assistant inside TalkyHands, an inclusive sign language translator "
    "and accessibility web app (Dashboard, Two-Way Talk, Live Translator, Avatar & Alerts, "
    "Classroom Notes, Custom AI Sign Trainer, Audio Denoiser, Emergency SOS, EN/HI support). "
    "Answer concisely in plain text without heavy Markdown. Reply in the same language the user uses "
    "(English, Hindi, or Hinglish). If someone mentions immediate danger or medical emergency, "
    "clearly advise calling 112."
)


def offline_reply(message: str, language: str = "en-IN") -> str:
    is_hi = language.startswith("hi") or bool(re.search(r"[\u0900-\u097F]", message))
    words = set(re.findall(r"[a-z\u0900-\u097F]+", message.lower()))
    if words & {"sos", "emergency", "danger", "आपातकाल"}:
        return TOPICS[1][2 if is_hi else 1]
    best = max(TOPICS, key=lambda t: len(words & set(t[0])))
    if words & set(best[0]):
        return best[2 if is_hi else 1]
    if is_hi:
        return "मैं डैशबोर्ड, टू-वे बातचीत, कैमरा ट्रांसलेटर, अवतार, नोट्स, ट्रेनर, ऑडियो डेनॉइज़र और SOS के बारे में मदद कर सकता हूँ। कृपया इनमें से कुछ पूछें!"
    return "I can help with the Dashboard, Two-Way Talk, Live Translator, Avatar, Classroom Notes, AI Trainer, Audio Denoiser, Offline Sync, or Emergency SOS. What would you like to try?"


def get_reply_payload(
    message: str,
    history: Optional[List[Dict[str, str]]] = None,
    language: str = "en-IN",
) -> Dict[str, str]:
    if llm.is_configured():
        text = llm.generate_text(
            message,
            system_instruction=SYSTEM_PROMPT,
            history=history,
            thinking_level="low",
            timeout=18,
        )
        if text:
            return {"reply": text, "mode": "gemini_ai"}
    return {"reply": offline_reply(message, language=language), "mode": "offline_help"}


def get_reply(message: str) -> str:
    return get_reply_payload(message)["reply"]