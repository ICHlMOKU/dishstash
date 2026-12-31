"""Whether there is a newer Dishstash than this server runs. Only asked when the admin opens the app or the web page, and then at
most every six hours: GitHub is asked for its newest release, and is told nothing."""

from __future__ import annotations

import logging
import os
import re
import threading
import time
from datetime import datetime, timezone

import httpx

from . import net

log = logging.getLogger("dishstash.updates")

LATEST = "https://api.github.com/repos/ICHlMOKU/dishstash/releases/latest"
KEEP, AFTER_A_FAILURE = 6 * 3600, 3600
# the app is released first; the server's image takes a while longer to be built
READY_AFTER = 3600

_lock = threading.Lock()
_known: tuple[float, float, str] | None = None  # when it was asked, how long that's good for, and the version


def _numbers(version: str) -> tuple[int, ...] | None:
    found = re.fullmatch(r"v?(\d{1,6})\.(\d{1,6})\.(\d{1,6})(?:-.*)?", version or "")
    return tuple(map(int, found.groups())) if found else None


def wanted() -> bool:
    return os.environ.get("DISHSTASH_UPDATE_CHECK", "true").lower() not in ("0", "false", "no", "off")


def _ask() -> tuple[float, str]:
    try:
        with net.client(timeout=10.0, headers={"Accept": "application/vnd.github+json", "User-Agent": "Dishstash"}) as client:
            answer = client.get(LATEST)
        answer.raise_for_status()
        said = answer.json()
        out = datetime.fromisoformat(said["published_at"].replace("Z", "+00:00"))
        age = (datetime.now(timezone.utc) - out).total_seconds()
        if age < READY_AFTER:
            return max(60.0, READY_AFTER - age), ""
        return KEEP, said["tag_name"].removeprefix("v") if _numbers(said["tag_name"]) else ""
    except (httpx.HTTPError, ValueError, KeyError, AttributeError, TypeError, OSError) as exc:
        log.info("Couldn't ask GitHub for the newest Dishstash: %s", net.blocked_reason(exc) or exc)
        return AFTER_A_FAILURE, ""


def newer_than(version: str) -> str:
    """The newest version when it's later than [version], or ''. Never for a build of one's own ("dev")."""
    global _known
    mine = _numbers(version)
    if mine is None or not wanted():
        return ""
    with _lock:
        if _known is None or time.monotonic() - _known[0] > _known[1]:
            keep, latest = _ask()
            _known = (time.monotonic(), keep, latest)
        latest = _known[2]
    return latest if latest and _numbers(latest) > mine else ""
