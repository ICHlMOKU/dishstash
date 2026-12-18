"""Keeps the video of each saved post, so it plays inside the app.

Instagram's and TikTok's own video links stop working after a few days, so the file itself is saved in the data
folder next to the photos and served from /videos.
"""

from __future__ import annotations

import logging
import secrets
from pathlib import Path

import httpx

from . import cloud, db, settings
from .images import BROWSER_UA

log = logging.getLogger("dishstash.videos")

MAX_BYTES = 150 * 1024 * 1024
MAX_SECONDS = 1800


def url(name: str | None) -> str | None:
    return f"/videos/{name}" if name else None


def path(name: str) -> Path:
    return db.VIDEO_DIR / name


def delete(name: str | None) -> None:
    if name and "/" not in name and ".." not in name:
        path(name).unlink(missing_ok=True)
        cloud.remove("videos", name)


def _new_name(ext: str = "mp4") -> str:
    return f"{secrets.token_hex(12)}.{ext}"


def download(video_url: str) -> str | None:
    """Save a video from its own link (Instagram's embed page gives one), without yt-dlp or a sign-in."""
    name = _new_name()
    target = path(name)
    size = 0
    try:
        with httpx.Client(timeout=30.0, follow_redirects=True, headers={"User-Agent": BROWSER_UA}) as client:
            with client.stream("GET", video_url) as response:
                if response.status_code != 200:
                    log.info("Video link answered %s", response.status_code)
                    return None
                with target.open("wb") as out:
                    for chunk in response.iter_bytes(1 << 16):
                        size += len(chunk)
                        if size > MAX_BYTES:
                            raise ValueError("too big")
                        out.write(chunk)
    except (httpx.HTTPError, ValueError, OSError) as exc:
        log.info("Couldn't download the video from its link: %s", exc)
        target.unlink(missing_ok=True)
        return None
    if not size:
        target.unlink(missing_ok=True)
        return None
    log.info("Saved the video from its link: %s bytes", size)
    return name


def download_with_ytdlp(page_url: str, platform: str) -> str | None:
    """Save a post's video with yt-dlp, using the Instagram or TikTok sign-in saved from the app when there is one."""
    try:
        import yt_dlp
    except ImportError:
        return None
    stem = secrets.token_hex(12)
    options = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        # one file with picture and sound, so the app can play it
        "format": "best[ext=mp4][height<=1080]/best[ext=mp4]/best",
        "outtmpl": str(db.VIDEO_DIR / f"{stem}.%(ext)s"),
        "socket_timeout": 20,
        "max_filesize": MAX_BYTES,
        "match_filter": yt_dlp.utils.match_filter_func(f"duration < {MAX_SECONDS}"),
        "http_headers": {"User-Agent": BROWSER_UA},
    }
    if platform in settings.LOGIN_PLATFORMS and settings.cookies_path(platform).exists():
        options["cookiefile"] = str(settings.cookies_path(platform))
    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            ydl.download([page_url])
    except Exception as exc:
        log.info("yt-dlp couldn't download the video of %s: %s", page_url, str(exc)[:300])
    files = [p for p in db.VIDEO_DIR.glob(f"{stem}.*") if not p.name.endswith((".part", ".ytdl"))]
    for leftover in db.VIDEO_DIR.glob(f"{stem}.*"):
        if leftover not in files[:1]:
            leftover.unlink(missing_ok=True)
    if not files:
        return None
    log.info("Saved the video with yt-dlp: %s bytes", files[0].stat().st_size)
    return files[0].name


def fetch(page_url: str, platform: str, video_url: str = "") -> str | None:
    """The saved video's file name, or None when the post's video couldn't be downloaded."""
    name = download(video_url) if video_url else None
    return name or download_with_ytdlp(page_url, platform)
