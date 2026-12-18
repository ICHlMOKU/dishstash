"""Keeps the video of each saved post, so it plays inside the app.

Instagram's and TikTok's own video links stop working after a few days, so the file itself is saved in the data
folder next to the photos and served from /videos.
"""

from __future__ import annotations

import logging
import secrets
import time
from pathlib import Path

import httpx

from . import cloud, db, logins, media, net, settings
from .images import BROWSER_UA

log = logging.getLogger("dishstash.videos")

MAX_BYTES = 150 * 1024 * 1024
MAX_SECONDS = 1800
DOWNLOAD_SECONDS = 600  # a direct video download that takes longer than this is stopped


def url(name: str | None) -> str | None:
    """The video's address with a grant for whoever is shown this recipe (see media.py)."""
    return media.url("videos", name)


def path(name: str) -> Path:
    return db.VIDEO_DIR / name


def kind_of(head: bytes) -> str | None:
    """What a video file really is, from its first bytes: '.mp4', '.mov', '.webm', '.mkv', or None for anything
    else (a web page, a script, an image...). The file name a download or an archive gave doesn't count."""
    if len(head) >= 12 and head[4:8] == b"ftyp":
        return ".mov" if head[8:12] == b"qt  " else ".mp4"
    if head[:4] == b"\x1a\x45\xdf\xa3":
        return ".webm" if b"webm" in head[:64] else ".mkv"
    return None


def checked(target: Path) -> Path | None:
    """Keep a downloaded file only if it really is a video, named for what it is. None (and deleted) otherwise."""
    try:
        with target.open("rb") as handle:
            kind = kind_of(handle.read(64))
    except OSError:
        return None
    if kind is None:
        log.warning("Dropped a download that isn't a video (%s)", target.name)
        target.unlink(missing_ok=True)
        return None
    if target.suffix.lower() != kind:
        renamed = target.with_suffix(kind)
        target.replace(renamed)
        return renamed
    return target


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
        started = time.monotonic()
        with net.client(timeout=30.0, headers={"User-Agent": BROWSER_UA}) as client:
            with client.stream("GET", video_url) as response:
                if response.status_code != 200:
                    log.info("Video link answered %s", response.status_code)
                    return None
                with target.open("wb") as out:
                    for chunk in response.iter_bytes(1 << 16):
                        size += len(chunk)
                        if size > MAX_BYTES:
                            raise ValueError("too big")
                        if time.monotonic() - started > DOWNLOAD_SECONDS:
                            raise ValueError("took too long")
                        out.write(chunk)
    except (httpx.HTTPError, ValueError, OSError) as exc:
        log.info("Couldn't download the video from its link: %s", net.blocked_reason(exc) or exc)
        target.unlink(missing_ok=True)
        return None
    if not size:
        target.unlink(missing_ok=True)
        return None
    kept = checked(target)
    if kept is None:
        return None
    log.info("Saved the video from its link: %s bytes", size)
    return kept.name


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
    from .importers.social import ytdlp_safety

    try:
        options.update(ytdlp_safety(page_url, platform))
    except net.Blocked as exc:
        log.info("Not downloading %s: %s", page_url, exc)
        return None
    cookies = logins.current(platform)  # the importing person's own sign-in, or the admin's when shared
    if cookies is not None:
        options["cookiefile"] = str(cookies)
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
    kept = checked(files[0])
    if kept is None:
        return None
    log.info("Saved the video with yt-dlp: %s bytes", kept.stat().st_size)
    return kept.name


def fetch(page_url: str, platform: str, video_url: str = "") -> str | None:
    """The saved video's file name, or None when the post's video couldn't be downloaded."""
    name = download(video_url) if video_url else None
    return name or download_with_ytdlp(page_url, platform)
