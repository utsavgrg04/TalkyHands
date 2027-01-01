# TalkyHands — Communication Without Barriers

Full-stack AI-powered sign language translator, two-way conversation suite, animated avatar, classroom notes generator, audio denoiser, custom sign trainer, dashboard, authentication, and emergency SOS web app.

## What's New in v2.0 (Hackathon Final Edition)

- **Auth & User Profile:** Register, Login, Logout, PBKDF2-SHA256 hashed passwords, persistent sessions, personal emergency contact & preferred language (`en-IN` / `hi-IN`).
  - Demo Account: `demo@talkyhands.ai` / `Talky@2026`
- **Live Dashboard:** Real SQLite KPIs (translations, learned signs, notes, alerts, SOS incidents), emotion distribution chart, top signs, recent activity, emergency readiness, and AI engine status.
- **Two-Way Conversation Mode:** Split-screen live dialogue between a deaf/hard-of-hearing signer (signs -> corrected sentence + emotion voice) and a hearing person (speech/text -> captions + animated avatar).
- **Hybrid AI (Online Gemini + Offline Fallback):** Optional `GEMINI_API_KEY` upgrades Grammar Correction, Classroom Notes (with quiz flashcards!), and the TalkyHands Assistant chatbot using `gemini-3.8-flash` (`thinking_level: low`). Works smoothly offline with zero-dependency local fallbacks.
- **English + Hindi (`en-IN` / `hi-IN`) Support:** Bilingual sign phrases, gloss reconstruction, emotion lexicon, voice recognition, and speech synthesis.
- **Upgraded Live Recognition:** Removes hardcoded demo shortcuts, adds finger spread + palm geometry cues, temporal stability debouncing (multi-frame vote), optional 2-hand tracking, and real `ml/model.keras` sequence inference hook.
- **Real Actionable Emergency SOS:** Hold `EMERGENCY` on webcam for 2s (3s cancelable countdown) or tap quick cards for `tel:112`, pre-filled `sms:`, WhatsApp share (`wa.me`), and Google Maps coordinates link.
- **Honest Audio Denoiser:** Live Web Audio filter + **5-second Record Raw vs Denoised A/B playback** + FastAPI WAV denoiser with measured before/after noise-floor dB reduction.
- **PWA & Offline Queue:** Updated Service Worker caches all frontend modules (including chatbot & robot icon) and auto-syncs queued signs, notes, translations, and SOS incidents when back online.

## Quick Start

```bash
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# Optional: copy .env.example to .env and add GEMINI_API_KEY
cp .env.example .env

uvicorn backend.main:app --reload --port 8000
```

Open **http://localhost:8000** in Chrome or Edge.

## Run Automated Smoke Tests

```bash
python3 backend/tests/test_api.py
```

## Optional ML Training Pipeline (CNN + LSTM)

```bash
pip install -r requirements-ml.txt
python ml/collect_dataset.py --label HELLO --sequences 25 --frames 30
python ml/train_lstm.py
```

Restart the server after `ml/model.keras` and `ml/labels.json` are generated — `backend/services/recognizer.py` automatically runs sequence inference when frame sequences are supplied.

## Project Structure

```text
TalkyHands/
├── backend/
│   ├── main.py              # FastAPI app, REST APIs, WebSocket & static serving
│   ├── database.py          # SQLite persistence (users, sessions, translations, signs, notes, SOS)
│   ├── env_loader.py        # Zero-dependency .env loader
│   ├── services/
│   │   ├── llm.py           # Shared Gemini REST client (thinking_level=low, JSON mode)
│   │   ├── recognizer.py    # Hybrid geometric + adaptive k-NN + optional Keras LSTM
│   │   ├── corrector.py     # Hybrid Gemini + Levenshtein/grammar corrector (EN/HI)
│   │   ├── emotion.py       # Bilingual EN/HI emotion & prosody analyzer
│   │   ├── notes.py         # Smart classroom notes + quiz flashcards
│   │   ├── denoiser.py      # Pure-Python DSP WAV denoiser with measured metrics
│   │   └── chatbot.py       # Multi-turn TalkyHands assistant + clean offline fallback
│   └── tests/test_api.py    # End-to-end API smoke test suite
├── frontend/
│   ├── index.html           # Auth screen + Dashboard + 6 interactive workspaces + Profile modal
│   ├── manifest.json        # PWA manifest (TalkyHands)
│   ├── sw.js                # Service Worker (talkyhands-v2)
│   ├── css/styles.css       # Cohesive Navy + Teal + Soft Blue design system
│   └── js/
│       ├── signs-data.js    # Built-in EN/HI sign metadata, poses, alphabet & synthetic vectors
│       ├── avatar.js        # 60 FPS articulated 2D signing avatar with emotions
│       ├── camera.js        # MediaPipe 2-hand webcam tracker + motion velocity
│       ├── audio.js         # Web Audio denoiser + Record Raw vs Denoised A/B engine
│       ├── app.js           # Auth, Dashboard, Conversation, Translator, Notes, Trainer, SOS
│       └── chatbot.js       # Fixed floating assistant (multi-turn + clean status pill)
└── ml/
    ├── collect_dataset.py   # Webcam landmark dataset collector
    └── train_lstm.py        # 1D-Conv + LSTM trainer
```