"""The server's log: what it did and what went wrong.

Every line goes to three places: the container log (as before), the file /data/logs/dishstash.log (five files of 2 MB),
and the last 2,000 lines the app shows in Settings → Logs. Those are kept in /data/logs/recent.jsonl too, so they are
still there after the server was updated or restarted.

Everything written while one recipe is being saved, translated, weighed for its nutrition or given subtitles belongs
together: the lines carry the same task, and the line that ends it says how it went (RESULTS). The app shows such a task as
one entry, with its lines as the steps under it.

Kept: everything Dishstash writes itself (imports, which AI answered and how long it took, nutrition, sign-ins,
grocery adds), every request that failed, with who asked and the reason (the busy polling and health checks that
succeed are left out), slow answers, and server errors with their traceback. A line's first line says what happened;
the lines under it are the details. API keys and sign-in cookies are hidden if one ever ends up in a line.
"""

from __future__ import annotations

import collections
import contextlib
import contextvars
import json
import logging
import re
import secrets
import threading
import time
from datetime import datetime
from logging.handlers import RotatingFileHandler

from . import db

KEEP = 2000
# how a task ended: a recipe saved, something else done, done but worth a look, it was there already, somebody
# cancelled it, or nothing came of it
RESULTS = ("saved", "done", "check", "already", "cancelled", "failed")
STOPPED = "The server was restarted before this was finished. Save the link again."
STOPPED_ELSE = "The server was restarted before this was finished. Ask for it again."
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


_SOURCES = {"jobs": "Saving", "import": "Saving", "social": "Post", "videos": "Video", "screen": "Video", "web": "Web page", "ocr": "Photo",
            "ai": "AI", "moments": "Video steps", "speech": "Reading aloud", "logins": "Sign-in", "accounts": "People", "setup": "Server",
            "activity": "Activity", "translate": "Translation", "playing": "Video", "push": "Reminders", "ask": "Questions", "quota": "Limits", "shopping": "Groceries", "widget": "Widget", "creator_site": "Web page", "printing": "Printing"}


def _source(name: str) -> str:
    """The part of Dishstash a line is about, in a word anyone knows."""
    if name.startswith("uvicorn"):
        return "Request" if name == "uvicorn.access" else "Server"
    part = name.removeprefix("dishstash").removeprefix(".")
    return _SOURCES.get(part) or part.capitalize() or "Server"


_task: contextvars.ContextVar[str] = contextvars.ContextVar("task", default="")


@contextlib.contextmanager
def task(name: str):
    """Everything logged inside belongs to this task."""
    before = _task.set(name)
    try:
        yield
    finally:
        _task.reset(before)


def current_task() -> str:
    return _task.get()


_over: contextvars.ContextVar[dict | None] = contextvars.ContextVar("over", default=None)


@contextlib.contextmanager
def own_task(kind: str):
    """Work that is an entry of its own in the log, unless it's a part of something bigger, such as saving a recipe. The first
    line written inside says what it is, and the last carries [ended]."""
    if _task.get():
        yield
        return
    with task(f"{kind}-{secrets.token_hex(6)}"):
        over = {"over": False}
        before = _over.set(over)
        try:
            yield
        except BaseException as exc:
            if not over["over"]:  # so it doesn't stay "working" in the log for good
                logging.getLogger("dishstash").warning("Stopped before it was finished: %s", exc or exc.__class__.__name__, extra={"result": "failed"})
            raise
        finally:
            _over.reset(before)


def ended(result: str) -> dict:
    """For the line that ends an [own_task]: how it went. As a part of saving a recipe it ends nothing."""
    if (over := _over.get()) is None:
        return {}
    over["over"] = True
    return {"result": result}


_spent: contextvars.ContextVar[dict | None] = contextvars.ContextVar("spent", default=None)


@contextlib.contextmanager
def timed(part: str):
    """How long this part of saving a recipe takes, for [took]."""
    began = time.monotonic()
    try:
        yield
    finally:
        spent = _spent.get()
        if spent is not None:
            spent[part] = spent.get(part, 0.0) + time.monotonic() - began


@contextlib.contextmanager
def timing():
    before = _spent.set({})
    try:
        yield
    finally:
        _spent.reset(before)


def quoted(text: str, longest: int = 1500) -> str:
    """What somebody wrote or said, as a step in the log: without empty lines, and not endless."""
    lines = "\n".join(line.strip() for line in str(text).splitlines() if line.strip())
    return lines if len(lines) <= longest else f"{lines[:longest].rstrip()}… ({len(lines) - longest:,} more characters)"


def how_long(seconds: float) -> str:
    return f"{seconds:.1f} s" if seconds < 100 else f"{int(seconds) // 60} min {int(seconds) % 60} s"


def took(seconds: float) -> str:
    """"Took 3 min 26 s: downloading the video 1 min 51 s, listening to it 78.0 s, the AI 15.2 s"."""
    parts = [f"{part} {how_long(its)}" for part, its in (_spent.get() or {}).items() if its >= 0.05]
    return f"Took {how_long(seconds)}" + (f": {', '.join(parts)}" if parts else "")


def _stamp(at: float | None = None) -> str:
    moment = datetime.now() if at is None else datetime.fromtimestamp(at)
    return moment.astimezone().isoformat(timespec="milliseconds")


def _read_back(path) -> list[dict]:
    lines = []
    try:
        for text in path.read_text(encoding="utf-8", errors="replace").split("\n"):
            try:
                line = json.loads(text)
            except ValueError:  # half a line, from a server that was switched off while writing it
                continue
            if isinstance(line, dict) and all(isinstance(line.get(key), str) for key in ("time", "level", "source", "message")):
                lines.append(line)
    except OSError:
        pass
    return lines


_TEXT_LINE = re.compile(r"(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d),(\d{3}) ([A-Z]+) ([\w.]+): (.*)")


def _from_text(path) -> list[dict]:
    """The lines of the text file, for the first start with a server that keeps recent.jsonl."""
    lines: list[dict] = []
    try:
        texts = path.read_text(encoding="utf-8", errors="replace").split("\n")
    except OSError:
        return []
    for text in texts:
        found = _TEXT_LINE.fullmatch(text)
        if found:
            when = datetime.strptime(f"{found[1]}.{found[2]}", "%Y-%m-%d %H:%M:%S.%f")
            lines.append({"time": _stamp(when.timestamp()), "level": found[3].lower(), "source": _source(found[4]), "message": found[5]})
        elif lines and text:
            lines[-1]["message"] += f"\n{text}"
    return lines


class Ring(logging.Handler):
    """The last lines in memory, numbered so the app can ask for only the new ones."""

    def __init__(self, keep: int = KEEP):
        super().__init__()
        self.lines: collections.deque[dict] = collections.deque(maxlen=keep)
        self._guard = threading.Lock()
        self._next = 1
        self.started = secrets.token_hex(4)
        self.setFormatter(_HidingFormatter("%(message)s"))
        self._kept: RotatingFileHandler | None = None

    def keep_in(self, folder) -> None:
        """Reads back what was logged before the server restarted, and writes every line from now on."""
        path = folder / "recent.jsonl"
        older = [file for file in (folder / "recent.jsonl.1", path) if file.exists()]
        lines = [line for file in older for line in _read_back(file)] if older else _from_text(folder / "dishstash.log")
        kept = RotatingFileHandler(path, maxBytes=4_000_000, backupCount=1, encoding="utf-8")
        kept.setFormatter(logging.Formatter("%(message)s"))
        with self._guard:
            now = list(self.lines)
            self.lines.clear()
            self._next = 1
            self._kept = kept
            for line in lines[-self.lines.maxlen:]:
                self._add(line, write=not older)
            ended = {line["task"] for line in self.lines if line.get("task") and line.get("result")}
            for name in dict.fromkeys(line["task"] for line in list(self.lines) if line.get("task")):
                if name not in ended:
                    began = next(line for line in self.lines if line.get("task") == name)
                    self._add({"time": _stamp(), "level": "warning", "source": began["source"], "task": name, "result": "failed",
                               "message": f"{began['message'].partition(chr(10))[0]}\n{STOPPED if name.startswith('save-') else STOPPED_ELSE}"})
            for line in now:
                self._add(line)

    def _add(self, line: dict, write: bool = True) -> None:
        line["id"] = self._next
        self._next += 1
        self.lines.append(line)
        if write and self._kept is not None:
            self._kept.handle(logging.makeLogRecord({"msg": json.dumps({k: v for k, v in line.items() if k != "id"}, ensure_ascii=False)}))

    @property
    def last(self) -> int:
        return self._next - 1

    def emit(self, record: logging.LogRecord) -> None:
        if record.name == "uvicorn.error" and record.levelno < logging.WARNING:
            return  # "Waiting for application startup." and the like, at every start; Dishstash says itself that it started
        try:
            message = self.format(record)
        except Exception:  # a line that can't be formatted must never break the request that logged it
            return
        line = {
            "time": _stamp(record.created),
            "level": record.levelname.lower(),
            "source": _source(record.name),
            "message": message,
        }
        if _task.get():
            line["task"] = _task.get()
            if getattr(record, "result", "") in RESULTS:
                line["result"] = record.result
        with self._guard:
            self._add(line)

    def read(self, since: int = 0, problems_only: bool = False, limit: int = 500) -> list[dict]:
        with self._guard:
            lines = [line for line in self.lines if line["id"] > since]
        if problems_only:
            lines = [line for line in lines if line["level"] in ("warning", "error", "critical") or line.get("result") in ("check", "failed")]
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
        to_file = RotatingFileHandler(folder / "dishstash.log", maxBytes=2_000_000, backupCount=4, encoding="utf-8")
        to_file.setFormatter(_HidingFormatter(FORMAT))
        handlers.append(to_file)
        ring.keep_in(folder)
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
