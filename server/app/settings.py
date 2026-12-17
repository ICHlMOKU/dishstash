"""App-wide settings, stored in the database with defaults from the container's variables."""

from __future__ import annotations

import os

from . import db

DEFAULTS = {
    "ollama_url": os.environ.get("OLLAMA_URL", ""),
    "ollama_model": os.environ.get("OLLAMA_MODEL", ""),
    "transcribe": os.environ.get("TRANSCRIBE_VIDEOS", "true"),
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


def ai_settings() -> dict:
    return {
        "ollama_url": get("ollama_url").strip(),
        "ollama_model": get("ollama_model").strip(),
    }


def transcribe_enabled() -> bool:
    return get("transcribe").strip().lower() in ("1", "true", "yes", "on")


LOGIN_PLATFORMS = ("instagram", "tiktok", "facebook")


def cookies_path(platform: str = "instagram"):
    """The sign-in cookies (cookies.txt format) the server uses to download videos from that site."""
    return db.DATA_DIR / f"{platform}_cookies.txt"
