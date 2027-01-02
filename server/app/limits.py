"""Size limits on what people send, applied while it arrives, so one big upload can't fill the memory or the
disk the rest of the household needs.

- Every request body has a ceiling by route (a recipe's photo 30 MB, up to six recipe photos 160 MB, an export
  or backup file 8 GB, anything else 4 MB), checked against the declared size first and counted as it arrives.
- An export or backup file is only taken when the server has room for it, plus 1 GB to spare.
"""

from __future__ import annotations

import json
import re
import shutil

from . import db

MB = 1024 * 1024
GB = 1024 * MB
SPARE = GB

ROUTES = [
    (re.compile(r"^/(import|restore)/[\w-]+$"), 8 * GB, True),
    (re.compile(r"^/api/(imports|recipes/\d+/fill)/photos$"), 160 * MB, False),
    (re.compile(r"^/api/recipes/\d+/(cooked/\d+/)?image$"), 30 * MB, False),
]
DEFAULT = 4 * MB


def limit_for(path: str) -> tuple[int, bool]:
    for pattern, limit, needs_room in ROUTES:
        if pattern.match(path):
            return limit, needs_room
    return DEFAULT, False


def free_bytes(folder=None) -> int:
    """Room on the disk the data is on, or the one [folder] is on: videos can have their own."""
    try:
        return shutil.disk_usage(folder or db.DATA_DIR).free
    except OSError:
        return 0


class _Refused(Exception):
    pass


NO_ROOM = "The server doesn't have room for that file right now."
LOOK_EVERY = 64 * MB  # how often the room on the disk is looked at while a big file arrives


async def _no_such_link(scope, receive, send) -> bool:
    """Big files are only taken from someone with a link this server made: otherwise not one byte is kept."""
    from . import backup
    from .routes import backups

    _, purpose, token = scope["path"].split("/")
    if backup.use_link(token, purpose) is not None:
        return False
    if dict(scope.get("headers") or []).get(b"accept", b"").startswith(b"application/json"):
        await _refuse(send, 410, "This link has run out. Try again.")
    else:
        await backups._gone()(scope, receive, send)
    return True


async def _refuse(send, status: int, detail: str) -> None:
    body = json.dumps({"detail": detail}).encode()
    await send({"type": "http.response.start", "status": status,
                "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]})
    await send({"type": "http.response.body", "body": body})


class BodyLimit:
    """ASGI middleware: refuses a body over its route's ceiling, by its declared size or as it arrives."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] in ("GET", "HEAD", "OPTIONS"):
            return await self.app(scope, receive, send)
        limit, needs_room = limit_for(scope["path"])
        if needs_room and await _no_such_link(scope, receive, send):
            return
        declared = dict(scope.get("headers") or []).get(b"content-length", b"")
        if declared.isdigit():
            size = int(declared)
            if size > limit:
                return await _refuse(send, 413, f"That's too big to send (the most is {limit // MB} MB here).")
            if needs_room and size + SPARE > free_bytes():
                return await _refuse(send, 507, NO_ROOM)
        received = looked = 0
        started, refusal = False, None

        async def counted():
            nonlocal received, looked, refusal
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    refusal = (413, f"That's too big to send (the most is {limit // MB} MB here).")
                elif needs_room and received - looked >= LOOK_EVERY:  # what was declared may not be true, or not said at all
                    looked = received
                    if free_bytes() < SPARE:
                        refusal = (507, NO_ROOM)
                if refusal:
                    raise _Refused()
            return message

        async def watched(message):
            nonlocal started
            if refusal and not started:  # whatever the app makes of a body that stopped
                return
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, counted, watched)
        except _Refused:
            pass
        if refusal and not started:
            await _refuse(send, *refusal)
