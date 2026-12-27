"""The server's log: what it did and what went wrong.

Every line goes to three places: the container log (as before), the file /data/logs/dishstash.log (kept across
restarts, five files of 1 MB), and the last 2,000 lines in memory, which the app shows in Settings → Logs.

Kept: everything Dishstash writes itself (imports, which AI answered and how long it took, nutrition, sign-ins,
grocery adds), every request that failed, with who asked and the reason (the busy polling and health checks that
succeed are left out), slow answers, and server errors with their traceback. A line's first line says what happened;
the lines under it are the details. API keys and sign-in cookies are hidden if one ever ends up in a line.
"""

from __future__ import annotations

import collections
import logging
import re
import secrets
import threading
from datetime import datetime
from logging.handlers import RotatingFileHandler

from . import db

KEEP = 2000
FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"

_SECRETS = re.compile(
    r"(AIza[0-9A-Za-z_\-]{20,}"  # Google
    r"|sk-[A-Za-z0-9_\-]{16,}"  # OpenAI and Anthropic
    r"|(?:sessionid|sessionid_ss|sid_tt|c_user|xs)=[^;\s\"']+"  # sign-in cookies
    r"|Bearer\s+[A-Za-z0-9._\-]{16,})"
)
# what stands before a secret stays, so the line still says what it was
_AFTER = re.compile(
    r"((?:[?&](?:t|s|token|code|state|key|access_token|refresh_token|X-Amz-Signature|X-Amz-Credential|sig)=)"  # links that let anyone in
    r"|/(?:s|join|invite|invites|shared|import|export|restore|backup)/(?=[\w-]{10,}(?![\w-])(?!\.))"
    r"|\"(?:access_token|refresh_token|client_secret|code)\":\s*\")"
    r"([\w%.~+/=-]{6,})", re.I)
_SIGN_IN = re.compile(r"(://)[^/@\s:]+:[^/@\s]+@")


def hide_secrets(text: str) -> str:
    return _SIGN_IN.sub(r"\1[hidden]@", _AFTER.sub(r"\1[hidden]", _SECRETS.sub("[hidden]", text)))


class _HidingFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return hide_secrets(super().format(record))


def _source(name: str) -> str:
    if name == "uvicorn.access":
        return "request"
    if name.startswith("uvicorn"):
        return "server"
    return name.removeprefix("dishstash.").removeprefix("dishstash") or "server"


class Ring(logging.Handler):
    """The last lines in memory, numbered so the app can ask for only the new ones."""

    def __init__(self, keep: int = KEEP):
        super().__init__()
        self.lines: collections.deque[dict] = collections.deque(maxlen=keep)
        self._guard = threading.Lock()
        self._next = 1
        self.started = secrets.token_hex(4)
        self.setFormatter(_HidingFormatter("%(message)s"))

    @property
    def last(self) -> int:
        return self._next - 1

    def emit(self, record: logging.LogRecord) -> None:
        try:
            message = self.format(record)
        except Exception:  # a line that can't be formatted must never break the request that logged it
            return
        line = {
            "time": datetime.fromtimestamp(record.created).astimezone().isoformat(timespec="seconds"),
            "level": record.levelname.lower(),
            "source": _source(record.name),
            "message": message,
        }
        with self._guard:
            line["id"] = self._next
            self._next += 1
            self.lines.append(line)

    def read(self, since: int = 0, problems_only: bool = False, limit: int = 500) -> list[dict]:
        with self._guard:
            lines = [line for line in self.lines if line["id"] > since]
        if problems_only:
            lines = [line for line in lines if line["level"] in ("warning", "error", "critical")]
        return lines[-limit:]


class _FailedRequests(logging.Filter):
    """Only requests that failed: uvicorn's access lines carry the status code as their fifth argument. The app's own
    (/api/) are left to activity.py, which knows who asked and why it failed, except a crash, which never got there."""

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if isinstance(args, tuple) and len(args) >= 5:
            try:
                status = int(args[4])
                failed = status >= 400 and (status == 500 or not str(args[2]).startswith("/api/"))
            except (TypeError, ValueError):
                return False
            if failed:
                record.levelno, record.levelname = logging.WARNING, "WARNING"
            return failed
        return False


ring = Ring()
_ready = False


def setup() -> None:
    """Attach the file and the in-memory log to Dishstash's own logger and to the web server's."""
    global _ready
    if _ready:
        return
    _ready = True
    handlers: list[logging.Handler] = [ring]
    try:
        folder = db.DATA_DIR / "logs"
        folder.mkdir(parents=True, exist_ok=True)
        to_file = RotatingFileHandler(folder / "dishstash.log", maxBytes=1_000_000, backupCount=4, encoding="utf-8")
        to_file.setFormatter(_HidingFormatter(FORMAT))
        handlers.append(to_file)
    except OSError as exc:
        logging.getLogger("dishstash").warning("Can't write the log file in %s: %s", db.DATA_DIR / "logs", exc)

    # The container's own console lines hide keys too.
    for handler in logging.getLogger("dishstash").handlers:
        if type(handler) is logging.StreamHandler:
            handler.setFormatter(_HidingFormatter(FORMAT))

    for handler in handlers:
        logging.getLogger("dishstash").addHandler(handler)
        logging.getLogger("uvicorn.error").addHandler(handler)

    failed_only = _FailedRequests()
    for handler in handlers:
        access = _AccessCopy(handler)
        access.addFilter(failed_only)
        logging.getLogger("uvicorn.access").addHandler(access)


class _AccessCopy(logging.Handler):
    """Passes failed requests on to one of the log's handlers without changing uvicorn's own console line."""

    def __init__(self, target: logging.Handler):
        super().__init__()
        self.target = target

    def handle(self, record: logging.LogRecord) -> bool:
        copy = logging.makeLogRecord(record.__dict__)
        if not self.filter(copy):
            return False
        self.target.handle(copy)
        return True

    def emit(self, record: logging.LogRecord) -> None:  # handle() does the work
        pass
