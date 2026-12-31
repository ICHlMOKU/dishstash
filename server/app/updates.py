"""Whether there is a newer Dishstash than this server runs. Only asked when the admin opens the app or the web page, and then at
most every six hours, or when they tap "Check for updates": GitHub is asked for its newest release, and is told nothing."""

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
READY_AFTER = 1800
AGAIN = 60  # however often somebody taps

_lock = threading.Lock()
# when it was asked, how long that's good for, the version, and one that only just came out
_known: tuple[float, float, str, str] | None = None


def _numbers(version: str) -> tuple[int, ...] | None:
    found = re.fullmatch(r"v?(\d{1,6})\.(\d{1,6})\.(\d{1,6})(?:-.*)?", version or "")
    return tuple(map(int, found.groups())) if found else None


def wanted() -> bool:
    return os.environ.get("DISHSTASH_UPDATE_CHECK", "true").lower() not in ("0", "false", "no", "off")


def _ask() -> tuple[float, str, str]:
    try:
        with net.client(timeout=10.0, headers={"Accept": "application/vnd.github+json", "User-Agent": "Dishstash"}) as client:
            answer = client.get(LATEST)
        answer.raise_for_status()
        said = answer.json()
        out = datetime.fromisoformat(said["published_at"].replace("Z", "+00:00"))
        age = (datetime.now(timezone.utc) - out).total_seconds()
        version = said["tag_name"].removeprefix("v") if _numbers(said["tag_name"]) else ""
        if age < READY_AFTER:
            return max(60.0, READY_AFTER - age), "", version
        return KEEP, version, ""
    except (httpx.HTTPError, ValueError, KeyError, AttributeError, TypeError, OSError) as exc:
        log.info("Couldn't ask GitHub for the newest Dishstash: %s", net.blocked_reason(exc) or exc)
        return AFTER_A_FAILURE, "", ""


def look(version: str, now: bool = False) -> dict[str, str]:
    """"latest": the newest version when it's later than [version], or ''; "soon": one that just came out, whose image for the
    server may still be on its way. Never for a build of one's own ("dev"). [now]: somebody tapped to look."""
    global _known
    mine = _numbers(version)
    if mine is None or not wanted():
        return {"latest": "", "soon": ""}
    with _lock:
        if _known is None or time.monotonic() - _known[0] > (min(AGAIN, _known[1]) if now else _known[1]):
            _known = (time.monotonic(), *_ask())
        _, _, latest, soon = _known
    return {name: found if found and _numbers(found) > mine else "" for name, found in (("latest", latest), ("soon", soon))}
