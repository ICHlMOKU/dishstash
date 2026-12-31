"""Keeps the video of each saved post, so it plays inside the app.

Instagram's and TikTok's own video links stop working after a few days, so the file itself is saved in the data
folder next to the photos and served from /videos.
"""

from __future__ import annotations

import contextvars
import json
import logging
import re
import secrets
import subprocess
import time
from pathlib import Path

import httpx

from . import cancel, cloud, db, media, net, settings
from .images import BROWSER_UA

log = logging.getLogger("dishstash.videos")

MAX_BYTES = 400 * 1024 * 1024
MAX_SECONDS = 1800
DOWNLOAD_SECONDS = 600  # a direct video download that takes longer than this is stopped

# Why the last fetch() saved no video, in words the importing person can read (shown on the import and in the
# app's log). The reason used to reach only the server's log, so a recipe saved without its video said nothing.
_problem: contextvars.ContextVar[str] = contextvars.ContextVar("video_problem", default="")


def problem() -> str:
    """Why the last fetch() in this import saved no video ("" when it saved one, or nobody knows why)."""
    return _problem.get()


def _why(exc: BaseException) -> str:
    from .importers.social import short_error

    return short_error(exc)


def url(name: str | None) -> str | None:
    """The video's address with a grant for whoever is shown this recipe (see media.py)."""
    return media.url("videos", name)


def path(name: str) -> Path:
    """Where a video is kept. Only names this server gives: never a path out of the folder."""
    if not re.fullmatch(r"[A-Za-z0-9][\w.-]{0,120}", name):
        raise ValueError("not a video of this server")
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
        db.execute("DELETE FROM video_subtitles WHERE video = ?", (name,))  # what was said in it goes with it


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
                        cancel.check()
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
    except cancel.Cancelled:
        target.unlink(missing_ok=True)
        raise
    if not size:
        target.unlink(missing_ok=True)
        return None
    kept = checked(target)
    if kept is None:
        return None
    log.info("Saved the video from its link: %.1f MB in %.1f s\n%s", size / 1024 ** 2, time.monotonic() - started, in_words(facts(kept.name)))
    return kept.name


def _format(platform: str) -> str:
    """Which of a post's files to save: one the phone can play, with picture and sound."""
    if platform != "youtube":
        return "best[ext=mp4][height<=1080]/best[ext=mp4]/best"
    # YouTube keeps picture and sound apart (one ready-made file is rare now, and small when there is one), so take
    # both and ffmpeg joins them: H.264 and AAC, which every phone plays, the sharpest that fits the size limit.
    room = f"{(MAX_BYTES - 30 * 1024 * 1024) // 1024 ** 2}M"  # leaves room for half an hour of sound
    fits = f"[filesize<?{room}][filesize_approx<?{room}]"
    ways = [way for height in (1080, 720, 480, 360) for way in (
        f"bv[vcodec^=avc1][height<={height}]{fits}+ba[acodec^=mp4a]", f"b[ext=mp4][height<={height}]{fits}")]
    # nothing is known to fit: the smallest picture still worth watching, and the download stops when it's too big after all
    return "/".join([*ways, "b[ext=mp4][height<=480]", "w[ext=mp4]", "b"])


class _TooBig(Exception):
    pass


def _stop_when_too_big(now: dict) -> None:
    """For yt-dlp while it downloads. A video sent in many small parts has no size beforehand, so max_filesize can't hold it
    back (31 Dec: 386 MB came in with a limit of 150)."""
    if (now.get("downloaded_bytes") or 0) > MAX_BYTES:
        raise _TooBig()


def _clock(seconds: float) -> str:
    minutes, rest = divmod(round(seconds), 60)
    return f"{minutes} min {rest} s" if minutes else f"{rest} s"


def facts(name: str) -> dict:
    """What a saved video is: its size, how long, how sharp, and how many pictures a second. {} when it can't be read here."""
    try:
        file = path(name)
        size = file.stat().st_size
        said = json.loads(subprocess.run(
            ["ffprobe", "-v", "error", "-protocol_whitelist", "file", "-show_entries",
             "format=duration:stream=codec_type,codec_name,width,height,avg_frame_rate,r_frame_rate", "-of", "json", str(file)],
            capture_output=True, text=True, timeout=30, check=True).stdout)
        seconds = float(said.get("format", {}).get("duration") or 0)
    except (OSError, ValueError, subprocess.SubprocessError):
        return {}
    streams = said.get("streams") or []
    picture = next((s for s in streams if s.get("codec_type") == "video"), {})
    sound = next((s for s in streams if s.get("codec_type") == "audio"), {})
    return {"bytes": size, "seconds": round(seconds, 1), "width": picture.get("width") or 0, "height": picture.get("height") or 0,
            "rate": _rate(picture.get("avg_frame_rate")), "steady": _rate(picture.get("r_frame_rate")),
            "picture": picture.get("codec_name") or "", "sound": sound.get("codec_name") or ""}


def _rate(said) -> float:
    try:
        top, _, bottom = str(said or "0").partition("/")
        return round(float(top) / float(bottom or 1), 2)
    except (ValueError, ZeroDivisionError):
        return 0.0


def in_words(it: dict) -> str:
    """ "1920 × 1080, 50 pictures a second, 11 min 38 s, 386 MB (4.6 Mbit/s), h264 with aac sound"."""
    if not it:
        return ""
    rate = f"{it['rate']:g} pictures a second" if it["rate"] else ""
    # made for a steady rate, but some are missing: that is seen as stutter on every player
    if it["rate"] and it["steady"] and it["rate"] < it["steady"] * 0.9 and it["steady"] <= 120:
        rate += f" of the {it['steady']:g} it was made for"
    speed = f" ({it['bytes'] * 8 / it['seconds'] / 1e6:.1f} Mbit/s)" if it["seconds"] else ""
    return ", ".join(part for part in (
        f"{it['width']} × {it['height']}" if it["width"] else "", rate, _clock(it["seconds"]) if it["seconds"] else "",
        f"{it['bytes'] / 1024 ** 2:.1f} MB{speed}",
        f"{it['picture'] or 'no picture'} with {it['sound']} sound" if it["sound"] else f"{it['picture'] or 'no picture'}, no sound") if part)


def _wanted(info: dict, *, incomplete: bool = False) -> str | None:
    """For yt-dlp: None to save this one, or why not. A video whose length the site doesn't say is let through (seen
    on Instagram, 27 Dec: those were all skipped as too long); the size limit still holds."""
    if (info.get("duration") or 0) >= MAX_SECONDS:
        return TOO_LONG
    if "formats" in info and not info["formats"] and not info.get("url"):
        return "a picture, not a video"  # one of several in the same post
    return None


TOO_LONG = f"the video is longer than {MAX_SECONDS // 60} minutes"
TOO_BIG = f"the video is bigger than {MAX_BYTES // 1024 ** 2} MB"


def download_with_ytdlp(page_url: str, platform: str) -> str | None:
    """Save a post's video with yt-dlp, using the Instagram or TikTok sign-in saved from the app when there is one."""
    try:
        import yt_dlp
    except ImportError:
        _problem.set("the video downloader (yt-dlp) isn't installed on the server")
        return None
    stem = secrets.token_hex(12)
    started = time.monotonic()
    options = {
        "quiet": True,
        "noplaylist": True,
        "format": _format(platform),
        "merge_output_format": "mp4",
        "outtmpl": str(db.VIDEO_DIR / f"{stem}.%(ext)s"),
        "socket_timeout": 20,
        "max_filesize": MAX_BYTES,
        "progress_hooks": [_stop_when_too_big, cancel.check],
        "compat_opts": {"manifest-filesize-approx"},  # a size for one in many parts too, worked out from its bitrate and length
        "match_filter": _wanted,
        "ignore_no_formats_error": True,  # pictures in the same post don't stop its video from being saved
    }
    from .importers.social import YtdlpLog, ytdlp_identity, ytdlp_safety, ytdlp_sign_ins

    options.update(ytdlp_identity(platform))

    said = options["logger"] = YtdlpLog()

    try:
        options.update(ytdlp_safety(page_url, platform))
    except net.Blocked as exc:
        log.info("Not downloading %s: %s", page_url, exc)
        _problem.set(str(exc))
        return None
    for cookies in ytdlp_sign_ins(platform):  # the importing person's own sign-in, or the admin's when shared
        signed_in = {"cookiefile": str(cookies)} if cookies is not None else {}
        cancel.check()
        try:
            with yt_dlp.YoutubeDL({**options, **signed_in}) as ydl:
                ydl.download([page_url])
            _problem.set("")
            break
        except cancel.Cancelled:
            for left in db.VIDEO_DIR.glob(f"{stem}.*"):
                left.unlink(missing_ok=True)
            raise
        except _TooBig:
            log.info("Stopped the download of %s: it's bigger than %s MB", page_url, MAX_BYTES // 1024 ** 2)
            _problem.set(TOO_BIG)
            break
        except Exception as exc:
            log.info("yt-dlp couldn't download the video of %s (%s): %s", page_url,
                     "signed in" if signed_in else "not signed in", str(exc)[:300])
            _problem.set(f"the download failed: {_why(exc)}")
    # only the finished file: picture or sound alone ("<stem>.f137.mp4") is what a failed join leaves behind
    files = [p for p in db.VIDEO_DIR.glob(f"{stem}.*") if p.name.count(".") == 1 and p.suffix not in (".part", ".ytdl")]
    for leftover in db.VIDEO_DIR.glob(f"{stem}.*"):
        if leftover not in files[:1]:
            leftover.unlink(missing_ok=True)
    if not files:
        if not _problem.get():
            _problem.set({"long": TOO_LONG,
                          "big": TOO_BIG}.get(said.skipped, "the post has no video in it"))
        log.info("No video saved from %s: %s", page_url, _problem.get())
        return None
    kept = checked(files[0])
    if kept is None:
        _problem.set("what came back wasn't a video")
        return None
    log.info("Saved the video with yt-dlp: %.1f MB, %s, in %.1f s\n%s", kept.stat().st_size / 1024 ** 2, kept.suffix.lstrip("."),
             time.monotonic() - started, in_words(facts(kept.name)))
    return kept.name


def fetch(page_url: str, platform: str, video_url: str = "") -> str | None:
    """The saved video's file name, or None when the post's video couldn't be downloaded (problem() says why)."""
    _problem.set("")
    name = download(video_url) if video_url else None
    if name:
        return name
    _problem.set("")  # the video's own link failing first is normal; yt-dlp is the real try
    name = download_with_ytdlp(page_url, platform)
    if name:
        _problem.set("")
    return name


def log_played(who: str, row, how: dict, it: dict, device: str) -> None:
    """One line for a video somebody watched: how it ran on their screen, and what kind of video it is."""
    # the first second or so never adds up exactly, so a short look at it isn't called slow for that
    slow = how["took"] - how["played"] >= 2 and how["played"] < how["took"] * 0.93
    waited = how["waits"] > 0 and how["waited"] >= 1
    choppy = how["pictures"] >= 100 and how["skipped"] > how["pictures"] * 0.1
    bad = bool(how["problem"]) or slow or choppy or how["waited"] >= 3
    said = [
        how["problem"],
        f"It ran slow: {_clock(how['played'])} of video took {_clock(how['took'])}" if slow else f"{_clock(how['played'])} watched" if how["played"] >= 1 else "",
        f"It stopped {how['waits']} time{'' if how['waits'] == 1 else 's'} to wait for more of the video, {how['waited']:.1f} s in all" if waited else "It never had to wait for the video" if how["played"] >= 1 else "",
        f"{how['skipped']:,} of {how['pictures']:,} pictures were skipped: this device can't keep up with the video" if choppy else "",
        f"The picture was there after {how['began']:.1f} s" if how["began"] else "",
    ]
    playing.log(logging.WARNING if bad else logging.INFO, "%s watched the video of \"%s\" (recipe %s)\n%s", who, row["title"], row["id"],
                "\n".join(part for part in (*said, in_words(it) or "The video is in cloud storage or gone, so it can't be measured here", device) if part))


playing = logging.getLogger("dishstash.playing")
