"""Smart Classroom Notes Service for TalkyHands.

Hybrid pipeline:
- Uses Gemini (`gemini-3.8-flash`) JSON output when configured for accurate summaries,
  action items, glossary, and quick revision quiz flashcards (English or Hindi).
- Falls back cleanly to fast local extractive summarization offline.
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any, Dict, List

from backend.services import llm

STOPWORDS = {
    "the", "and", "for", "that", "this", "with", "from", "are", "was", "were", "have", "has",
    "had", "not", "but", "you", "your", "they", "their", "them", "our", "will", "would",
    "can", "could", "should", "may", "might", "into", "about", "there", "then", "than",
    "also", "very", "more", "some", "such", "when", "what", "which", "while", "where",
    "who", "how", "all", "any", "each", "many", "most", "much", "over", "under", "like",
    "just", "being", "been", "because", "today", "okay", "right", "well", "going", "lecture",
    "everyone", "class", "welcome", "please", "thank", "guys", "make", "sure", "know",
    "think", "thing", "things", "really", "actually", "basically", "so", "its", "it's",
    "we're", "don't", "do", "does", "did", "is", "am", "be", "to", "of", "in", "on", "at",
    "by", "as", "an", "a", "or", "if", "we", "it", "he", "she",
}

ACTION_CUES = [
    r"\bsubmit\b", r"\bdue\b", r"\bdeadline\b", r"\bassignment\b", r"\bhomework\b",
    r"\bexam\b", r"\bquiz\b", r"\btest\b", r"\bproject\b", r"\bbring\b", r"\bread\b",
    r"\bprepare\b", r"\breview\b", r"\btomorrow\b", r"\bnext week\b", r"\bfriday\b",
    r"\bmonday\b", r"\btuesday\b", r"\bwednesday\b", r"\bthursday\b", r"\breminder\b",
    r"\bremember to\b", r"\bdon't forget\b",
]

KNOWN_DEFINITIONS: Dict[str, str] = {
    "mediapipe": "Google's real-time framework for extracting 21 3D hand & face landmarks.",
    "lstm": "Long Short-Term Memory neural network ideal for time-series gesture sequences.",
    "cnn": "Convolutional Neural Network for extracting visual features from image frames.",
    "fastapi": "High-performance asynchronous Python web framework for ML APIs.",
    "websocket": "Bi-directional real-time communication channel between server and browser.",
    "accessibility": "Designing tools so deaf, hard-of-hearing, and diverse users communicate equally.",
    "neural": "Computing model inspired by interconnected biological neurons.",
    "algorithm": "Step-by-step mathematical procedure to solve a task or classification problem.",
    "dataset": "Curated collection of labeled examples used to train and validate AI models.",
    "accuracy": "Percentage of predictions matching the true target label.",
    "transformer": "Attention-based deep learning architecture used in modern NLP and vision.",
    "photosynthesis": "Process by which plants convert sunlight, CO2, and water into glucose.",
    "gravity": "Attractive force pulling masses toward one another.",
    "entropy": "Measure of disorder or uncertainty in a thermodynamic or information system.",
    "database": "Structured system for storing, querying, and updating persistent records.",
    "latency": "Delay between an input gesture and the translated text or speech output.",
    "encryption": "Encoding data so only authorized parties can read it.",
    "knn": "Instance-based classifier comparing a new sample against nearest stored examples.",
}


def _split_sentences(text: str) -> List[str]:
    clean = re.sub(r"\s+", " ", text.strip())
    if not clean:
        return []
    parts = re.split(r"(?<=[.!?।])\s+", clean)
    return [p.strip() for p in parts if len(p.strip()) > 3]


def _local_summarize(transcript: str, custom_title: str = "", language: str = "en-IN") -> Dict[str, Any]:
    sentences = _split_sentences(transcript)
    if not sentences:
        return {
            "title": custom_title or "Untitled Lecture Note",
            "summary": "No speech transcript provided yet.",
            "key_points": [],
            "action_items": [],
            "glossary": [],
            "quiz": [],
            "word_count": 0,
            "engine": "offline_extractive",
        }

    words = [
        w.lower().strip(".,!?;:\"'()[]{}")
        for w in re.findall(r"[A-Za-z][A-Za-z0-9'-]{2,}", transcript)
    ]
    meaningful = [w for w in words if w not in STOPWORDS]
    freq = Counter(meaningful)

    action_items: List[str] = []
    for sent in sentences:
        low = sent.lower()
        if any(re.search(cue, low) for cue in ACTION_CUES):
            if sent not in action_items:
                action_items.append(sent)

    edu_cues = ("important", "key", "means", "defined", "consists", "works by", "used for", "causes", "main", "step")
    scored = []
    for idx, sent in enumerate(sentences):
        toks = [w.lower() for w in re.findall(r"[A-Za-z][A-Za-z0-9'-]{2,}", sent) if w.lower() not in STOPWORDS]
        if not toks:
            continue
        score = sum(freq[t] for t in toks) / (len(toks) ** 0.7)
        if any(cue in sent.lower() for cue in edu_cues):
            score *= 1.35
        if idx == 0:
            score *= 1.15
        scored.append((score, idx, sent))

    scored.sort(key=lambda x: x[0], reverse=True)
    top_indices = sorted([item[1] for item in scored[: min(5, len(scored))]])
    key_points = [sentences[i] for i in top_indices] or sentences[:4]

    summary_indices = sorted([item[1] for item in scored[: min(2, len(scored))]])
    summary = " ".join(sentences[i] for i in summary_indices) or sentences[0]

    glossary: List[Dict[str, str]] = []
    seen_terms = set()
    for term, _count in freq.most_common(15):
        if term in seen_terms or len(term) < 4:
            continue
        if term in KNOWN_DEFINITIONS:
            glossary.append(
                {
                    "term": term.title(),
                    "sign_token": term.upper(),
                    "definition": KNOWN_DEFINITIONS[term],
                }
            )
            seen_terms.add(term)
        if len(glossary) >= 6:
            break

    if len(glossary) < 4:
        for term, count in freq.most_common(10):
            if term in seen_terms or len(term) < 5:
                continue
            glossary.append(
                {
                    "term": term.title(),
                    "sign_token": term.upper(),
                    "definition": f"Key lecture term mentioned {count} time(s) in this session.",
                }
            )
            seen_terms.add(term)
            if len(glossary) >= 5:
                break

    quiz: List[Dict[str, str]] = []
    for g in glossary[:3]:
        quiz.append(
            {
                "question": f"What does '{g['term']}' refer to in this lecture?",
                "answer": g["definition"],
            }
        )
    if action_items and len(quiz) < 3:
        quiz.append(
            {
                "question": "What key deadline or task was mentioned?",
                "answer": action_items[0],
            }
        )

    if custom_title.strip():
        title = custom_title.strip()
    else:
        top_terms = [g["term"] for g in glossary[:2]] or [t.title() for t, _ in freq.most_common(2)]
        title = f"{' & '.join(top_terms)} — Smart Notes" if top_terms else "Classroom Lecture Notes"

    return {
        "title": title,
        "summary": summary,
        "key_points": key_points,
        "action_items": action_items[:5],
        "glossary": glossary,
        "quiz": quiz[:3],
        "word_count": len(transcript.split()),
        "language": language,
        "engine": "offline_extractive",
    }


def summarize_classroom_speech(
    transcript: str,
    custom_title: str = "",
    language: str = "en-IN",
    use_ai: bool = True,
) -> Dict[str, Any]:
    if use_ai and llm.is_configured() and len(transcript.strip()) >= 12:
        lang_hint = "Hindi (Devanagari)" if language.startswith("hi") else "clear, simple English"
        ai_res = llm.generate_json(
            prompt=(
                f"Create accessible structured classroom notes in {lang_hint} from this transcript.\n"
                f"Preferred title (optional): {custom_title or 'auto'}\n"
                f"Transcript:\n{transcript.strip()[:6000]}\n\n"
                "Return strict JSON with keys:\n"
                "- title: concise string\n"
                "- summary: 2-sentence executive summary\n"
                "- key_points: array of 3-5 bullet takeaway strings\n"
                "- action_items: array of deadlines/tasks strings (empty array if none)\n"
                "- glossary: array of 4-6 objects {term, sign_token, definition} where sign_token is uppercase\n"
                "- quiz: array of 3 flashcard objects {question, answer}"
            ),
            system_instruction="You create clear, accessible study notes for deaf and hard-of-hearing students.",
            timeout=22,
        )
        if ai_res and isinstance(ai_res.get("summary"), str) and ai_res["summary"].strip():
            return {
                "title": custom_title.strip() or str(ai_res.get("title", "Smart Lecture Notes")).strip(),
                "summary": ai_res["summary"].strip(),
                "key_points": [str(x) for x in (ai_res.get("key_points") or [])][:6],
                "action_items": [str(x) for x in (ai_res.get("action_items") or [])][:6],
                "glossary": [
                    {
                        "term": str(g.get("term", "")),
                        "sign_token": str(g.get("sign_token", g.get("term", ""))).upper(),
                        "definition": str(g.get("definition", "")),
                    }
                    for g in (ai_res.get("glossary") or [])
                    if isinstance(g, dict) and g.get("term")
                ][:6],
                "quiz": [
                    {
                        "question": str(q.get("question", "")),
                        "answer": str(q.get("answer", "")),
                    }
                    for q in (ai_res.get("quiz") or [])
                    if isinstance(q, dict) and q.get("question")
                ][:4],
                "word_count": len(transcript.split()),
                "language": language,
                "engine": "gemini_ai",
            }

    return _local_summarize(transcript, custom_title=custom_title, language=language)