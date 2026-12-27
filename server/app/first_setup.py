"""The setup code for a new server's first account.

A fresh server has no accounts, and whoever makes the first one becomes the admin. So that it is you and not
someone who found the server first, the server makes a code at its first start, prints it in its log and saves
it in setup-code.txt in its data folder; the app asks for it. (DISHSTASH_SETUP_CODE sets your own instead.)
Once the admin exists the code is gone.
"""

from __future__ import annotations

import hmac
import logging
import os
import secrets

from . import db, settings

log = logging.getLogger("dishstash.setup")

LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O or 1/I to mix up


def _file():
    return db.DATA_DIR / "setup-code.txt"


def _clean(code: str) -> str:
    return "".join(ch for ch in (code or "").upper() if ch.isalnum())


def _code() -> str:
    own = os.environ.get("DISHSTASH_SETUP_CODE", "").strip()
    if len(_clean(own)) >= 4:
        return own
    if own:
        log.warning("DISHSTASH_SETUP_CODE needs at least 4 letters or numbers, so the server made its own code")
    return settings.get("setup_code")


def ensure() -> None:
    """At start: with no accounts yet, make sure there is a code, and say where it is."""
    if db.one("SELECT 1 FROM users LIMIT 1"):
        return
    code = _code()
    if not code:
        raw = "".join(secrets.choice(LETTERS) for _ in range(8))
        code = f"{raw[:4]}-{raw[4:]}"
        settings.put("setup_code", code)
    path = db.private_file(_file())
    path.write_text(f"{code}\n", encoding="utf-8")
    log.warning("This server has no accounts yet. To make the first one (the admin), type this setup code in "
                "the app: %s (also in %s)", code, path)


def matches(typed: str) -> bool:
    code = _code()
    if not code:
        ensure()
        code = _code()
    return bool(_clean(code)) and hmac.compare_digest(_clean(typed), _clean(code))


def used() -> None:
    settings.put("setup_code", "")
    _file().unlink(missing_ok=True)
