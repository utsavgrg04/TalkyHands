"""Minimal zero-dependency .env loader for TalkyHands."""

from __future__ import annotations

import os
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent


def load_dotenv_file(env_path: Path | None = None) -> None:
    """Populate os.environ from .env without overriding already-set variables."""
    target = env_path or (ROOT_DIR / ".env")
    if not target.exists():
        return
    try:
        for raw_line in target.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value
    except OSError:
        pass
