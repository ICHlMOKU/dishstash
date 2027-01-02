"""App-wide settings, stored in the database with defaults from the container's variables."""

from __future__ import annotations

import os

from . import db

DEFAULTS = {
    "ollama_url": os.environ.get("OLLAMA_URL", ""),
    "ollama_model": os.environ.get("OLLAMA_MODEL", ""),
    "transcribe": os.environ.get("TRANSCRIBE_VIDEOS", "true"),
    "listener": "ai" if os.environ.get("LISTEN_WITH", "").strip().lower() == "ai" else "server",  # who listens to videos
    "whisper_model": os.environ.get("WHISPER_MODEL", "small"),
}


def get(key: str) -> str:
    row = db.one("SELECT value FROM settings WHERE key = ?", (key,))
    if row is not None:
        return row["value"]
    return DEFAULTS.get(key, "")


def put(key: str, value: str) -> None:
    db.execute(
        "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value),
    )


def make(key: str, value: str) -> str:
    """Keep a value the server made up, unless another request was quicker: then everyone uses that one."""
    db.execute("INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value "
               "WHERE settings.value = ''", (key, value))
    return get(key)


def ai_settings() -> dict:
    return {
        "ollama_url": get("ollama_url").strip(),
        "ollama_model": get("ollama_model").strip(),
    }


def transcribe_enabled() -> bool:
    return get("transcribe").strip().lower() in ("1", "true", "yes", "on")


LOGIN_PLATFORMS = ("instagram", "tiktok", "facebook")


# Sign-ins are per person now: see logins.py.
