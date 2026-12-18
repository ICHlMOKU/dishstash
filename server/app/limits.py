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
    (re.compile(r"^/api/imports/photos$"), 160 * MB, False),
    (re.compile(r"^/api/recipes/\d+/image$"), 30 * MB, False),
]
DEFAULT = 4 * MB


def limit_for(path: str) -> tuple[int, bool]:
    for pattern, limit, needs_room in ROUTES:
        if pattern.match(path):
            return limit, needs_room
    return DEFAULT, False


def free_bytes() -> int:
    try:
        return shutil.disk_usage(db.DATA_DIR).free
    except OSError:
        return 0


class _TooLarge(Exception):
    pass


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
        declared = dict(scope.get("headers") or []).get(b"content-length", b"")
        if declared.isdigit():
            size = int(declared)
            if size > limit:
                return await _refuse(send, 413, f"That's too big to send (the most is {limit // MB} MB here).")
            if needs_room and size + SPARE > free_bytes():
                return await _refuse(send, 507, "The server doesn't have room for that file right now.")
        received = 0
        started = False

        async def counted():
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    raise _TooLarge()
            return message

        async def watched(message):
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, counted, watched)
        except _TooLarge:
            if not started:
                await _refuse(send, 413, f"That's too big to send (the most is {limit // MB} MB here).")
