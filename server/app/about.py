"""What this server is and what it has, in a few lines: shown above its log, sent along with it, and written at start."""

from __future__ import annotations

import importlib.metadata
import shutil
import subprocess
import time

from . import ai_providers, cloud, db, listening, settings

_started = time.monotonic()
_tools = ""


def _size(size: int) -> str:
    return f"{size / 1024 ** 3:.1f} GB" if size >= 1024 ** 3 else f"{size / 1024 ** 2:.0f} MB"


def _up() -> str:
    minutes = int((time.monotonic() - _started) / 60)
    if minutes < 1:
        return "just started"
    if minutes < 120:
        return f"up {minutes} min"
    return f"up {minutes // 60} hours" if minutes < 2880 else f"up {minutes // 1440} days"


def _version(package: str) -> str:
    try:
        return importlib.metadata.version(package)
    except importlib.metadata.PackageNotFoundError:
        return "missing"


def _helpers() -> str:
    """The programs imports need, looked up once: they only change when the container starts again."""
    global _tools
    if not _tools:
        ffmpeg = "missing"
        if shutil.which("ffmpeg"):
            try:
                said = subprocess.run(["ffmpeg", "-version"], capture_output=True, text=True, timeout=10).stdout.split()
                ffmpeg = said[2] if len(said) > 2 else "there"
            except (OSError, subprocess.SubprocessError):
                ffmpeg = "not working"
        _tools = (f"yt-dlp {_version('yt-dlp')}, ffmpeg {ffmpeg}, deno {'there' if shutil.which('deno') else 'missing'}, "
                  f"scanning {'there' if shutil.which('tesseract') else 'missing'}")
    return _tools


def _storage() -> str:
    cfg = cloud.config()
    if not cfg.complete:
        return "on the server's disk"
    where = cloud.PROVIDERS.get(cfg.provider, cfg.provider)
    return (f"{where}, {_size(cloud.used_bytes())} of {_size(cloud.limit_bytes())} used, "
            f"new videos and photos go {'there' if cloud.is_on() else 'on the server'}")


def facts(version: str) -> dict[str, str]:
    count = db.one("SELECT (SELECT COUNT(*) FROM users) AS people, (SELECT COUNT(*) FROM recipes) AS recipes, "
                   "(SELECT COUNT(*) FROM recipes WHERE video IS NOT NULL AND video != '') AS videos")
    ais = ", ".join(f"{p.name} ({p.model})" for p in ai_providers.all_providers() if p.enabled and p.ready)
    lines = {
        "Server": f"Dishstash {version}, {_up()}",
        "Kept": f"{count['recipes']} recipes, {count['videos']} with a video, {count['people']} {'person' if count['people'] == 1 else 'people'}",
        "AIs": f"{ais or 'none switched on'}; listening to videos {('by Gemini' if listening.with_ai() else 'by the server') if settings.transcribe_enabled() else 'off'}",
        "Storage": _storage(),
        "Helpers": _helpers(),
    }
    try:
        disk = shutil.disk_usage(db.VIDEO_DIR)
        lines["Disk"] = f"{_size(disk.free)} free of {_size(disk.total)} (videos)"
    except OSError:
        lines["Disk"] = "couldn't be read"
    return lines
