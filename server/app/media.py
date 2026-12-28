"""Who may open a recipe's photo or video.

A photo or video address on its own isn't enough any more: it carries a grant, made by the server for the
people it shows that recipe to, or the recipe's share link.

- ?t=…  A grant for that one file, signed by the server and good for one to two weeks (the address stays the
  same for a week, so the phone can keep it cached). The app gets fresh ones every time it loads recipes, so a
  copied address stops working on its own.
- ?s=…  The recipe's share link: it works for that recipe's own photo only while the link is shared. Turning
  sharing off stops it straight away.

Files are also sent with headers that stop a browser treating them as a web page (no sniffing, no scripts),
and with their type chosen by the server from the file name it gave them.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import time
from urllib.parse import parse_qs

from . import db, settings

WEEK = 7 * 24 * 3600

TYPES = {
    ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp",
    ".mp4": "video/mp4", ".m4v": "video/mp4", ".webm": "video/webm", ".mov": "video/quicktime", ".mkv": "video/x-matroska",
}
SAFE_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": "default-src 'none'; sandbox",
    "Cross-Origin-Resource-Policy": "same-site",
    "Referrer-Policy": "no-referrer",
}


_known = b""  # every photo of every list is signed with it


def _secret() -> bytes:
    global _known
    if not _known:
        _known = (settings.get("media_secret") or settings.make("media_secret", secrets.token_urlsafe(32))).encode()
    return _known


def forget_secret() -> None:
    """The database was replaced: what it says now counts."""
    global _known
    _known = b""


def _sign(kind: str, name: str, week: int) -> str:
    digest = hmac.new(_secret(), f"{kind}/{name}/{week}".encode(), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(digest[:16]).decode().rstrip("=")


def url(kind: str, name: str | None) -> str | None:
    if not name:
        return None
    return f"/{kind}/{name}?t={_sign(kind, name, int(time.time() // WEEK))}"


def shared_url(kind: str, name: str | None, share_token: str | None) -> str | None:
    if not name or not share_token:
        return None
    return f"/{kind}/{name}?s={share_token}"


def allowed(kind: str, name: str, query_string: bytes) -> bool:
    query = parse_qs(query_string.decode("latin-1"))
    grant = (query.get("t") or [""])[0]
    if grant:
        week = int(time.time() // WEEK)
        if any(hmac.compare_digest(grant, _sign(kind, name, w)) for w in (week, week - 1)):
            return True
    share = (query.get("s") or [""])[0]
    if share and kind == "images":  # the shared page shows the photo, not the video
        return db.one("SELECT 1 FROM recipes WHERE share_token = ? AND image = ?", (share, name)) is not None
    return False


def content_type(name: str) -> str | None:
    dot = name.rfind(".")
    return TYPES.get(name[dot:].lower()) if dot >= 0 else None
