"""Stopping the saving of a recipe that somebody cancelled, wherever it is: between two steps, in the middle of a download, or
while the server listens to a video. Only an AI that is thinking already isn't interrupted; what it says isn't used."""

from __future__ import annotations

import contextvars
import threading


class Cancelled(BaseException):
    """Not an Exception: whatever tries again or goes on without the video when something fails must not do that now."""


_asked: dict[str, threading.Event] = {}  # by import
_mine: contextvars.ContextVar[threading.Event | None] = contextvars.ContextVar("cancelled", default=None)


def expect(job_id: str) -> None:
    """From now on this import can be cancelled."""
    _asked[job_id] = threading.Event()


def ask(job_id: str) -> None:
    if event := _asked.get(job_id):
        event.set()


def was_asked(job_id: str) -> bool:
    event = _asked.get(job_id)
    return event is not None and event.is_set()


def begin(job_id: str) -> None:
    _mine.set(_asked.get(job_id))


def end(job_id: str) -> None:
    _asked.pop(job_id, None)
    _mine.set(None)


def check(*_) -> None:
    """Goes no further when the import this is part of was cancelled. Takes anything, so it can be a downloader's hook."""
    event = _mine.get()
    if event is not None and event.is_set():
        raise Cancelled()
