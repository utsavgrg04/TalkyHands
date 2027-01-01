"""Shared optional Gemini AI client for TalkyHands.

Uses the Google Gemini REST API (`gemini-3.8-flash` by default) via Python stdlib
so the app stays dependency-free and falls back cleanly when offline or unconfigured.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional


def get_api_key() -> str:
    return os.environ.get("GEMINI_API_KEY", "").strip()


def get_model_name() -> str:
    return os.environ.get("GEMINI_MODEL", "gemini-3.8-flash").strip() or "gemini-3.8-flash"


def is_configured() -> bool:
    return bool(get_api_key())


def generate_text(
    prompt: str,
    *,
    system_instruction: str = "",
    history: Optional[List[Dict[str, str]]] = None,
    thinking_level: str = "low",
    timeout: int = 18,
    response_mime_type: Optional[str] = None,
) -> Optional[str]:
    """Call Gemini generateContent API. Returns text string or None on failure/unconfigured."""
    api_key = get_api_key()
    if not api_key:
        return None

    model = get_model_name()
    contents: List[Dict[str, Any]] = []
    if history:
        for turn in history[-8:]:
            role = "model" if turn.get("role") == "assistant" else "user"
            text = str(turn.get("text", "")).strip()
            if text:
                contents.append({"role": role, "parts": [{"text": text}]})
    contents.append({"role": "user", "parts": [{"text": prompt}]})

    body: Dict[str, Any] = {"contents": contents}
    if system_instruction:
        body["system_instruction"] = {"parts": [{"text": system_instruction}]}

    gen_cfg: Dict[str, Any] = {}
    if thinking_level in ("low", "medium", "high"):
        gen_cfg["thinkingConfig"] = {"thinkingLevel": thinking_level}
    if response_mime_type:
        gen_cfg["responseMimeType"] = response_mime_type
    if gen_cfg:
        body["generationConfig"] = gen_cfg

    req = urllib.request.Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": api_key,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.load(resp)
        candidates = data.get("candidates") or []
        if not candidates:
            return None
        parts = candidates[0].get("content", {}).get("parts") or []
        text = "".join(p.get("text", "") for p in parts).strip()
        return text or None
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, ValueError, KeyError) as exc:
        print(f"[TalkyHands Gemini fallback] {exc}")
        return None


def generate_json(
    prompt: str,
    *,
    system_instruction: str = "",
    timeout: int = 18,
) -> Optional[Dict[str, Any]]:
    """Request structured JSON output from Gemini and parse it safely."""
    raw = generate_text(
        prompt,
        system_instruction=system_instruction,
        thinking_level="low",
        timeout=timeout,
        response_mime_type="application/json",
    )
    if not raw:
        return None
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`").strip()
        if cleaned.lower().startswith("json"):
            cleaned = cleaned[4:].strip()
    try:
        parsed = json.loads(cleaned)
        return parsed if isinstance(parsed, dict) else None
    except ValueError:
        return None
