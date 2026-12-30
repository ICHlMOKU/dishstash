"""Instagram, TikTok and Facebook sign-ins, one set per person.

Each person can sign the server in to their own accounts from the app; an import uses the sign-in of the person
who asked for it. Someone without their own imports public posts only, unless the admin switches on "Let others
use my sign-ins": then the admin's is used, and the import says whose it was. The files are only readable by
the server (they are live sign-ins) and are never part of backups or exports.
"""

from __future__ import annotations

import contextvars
import logging
import shutil
from contextlib import contextmanager
from pathlib import Path

from . import db, settings

log = logging.getLogger("dishstash.logins")

PLATFORMS = settings.LOGIN_PLATFORMS
NAMES = {"instagram": "Instagram", "tiktok": "TikTok", "facebook": "Facebook"}

# who the work at hand is for (an import); None outside one
_for_user: contextvars.ContextVar[int | None] = contextvars.ContextVar("login_user", default=None)
_used: contextvars.ContextVar[tuple] = contextvars.ContextVar("login_used", default=())


def folder() -> Path:
    path = db.DATA_DIR / "logins"
    path.mkdir(parents=True, exist_ok=True)
    return path


def path_for(user_id: int, platform: str) -> Path:
    if platform not in PLATFORMS:
        raise ValueError(platform)
    return folder() / str(int(user_id)) / f"{platform}_cookies.txt"


def has(user_id: int, platform: str) -> bool:
    return platform in PLATFORMS and path_for(user_id, platform).exists()


def save(user_id: int, platform: str, text: str) -> None:
    path = path_for(user_id, platform)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.parent.chmod(0o700)
    db.private_file(path).write_text(text, encoding="utf-8")  # a live sign-in: only the server may read it


def forget(user_id: int, platform: str) -> None:
    path_for(user_id, platform).unlink(missing_ok=True)


def forget_all(user_id: int) -> None:
    shutil.rmtree(folder() / str(int(user_id)), ignore_errors=True)


def keep_only(user_ids: set[int]) -> list[int]:
    """After a restore the same number can be somebody else: only the sign-ins of these people stay. Returns whose went."""
    gone = []
    for place in folder().iterdir():
        if place.is_dir() and place.name.isdigit() and int(place.name) not in user_ids:
            if any(place.iterdir()):
                gone.append(int(place.name))
            shutil.rmtree(place, ignore_errors=True)
    return gone


def shared() -> bool:
    return settings.get("logins_shared") == "true"


def _admin_id() -> int | None:
    row = db.one("SELECT id FROM users WHERE is_admin = 1 ORDER BY id LIMIT 1")
    return row["id"] if row else None


@contextmanager
def acting_for(user_id: int | None):
    token = _for_user.set(user_id)
    used = _used.set(())
    try:
        yield
    finally:
        _for_user.reset(token)
        _used.reset(used)


def current(platform: str) -> Path | None:
    """The sign-in to use for this platform, for the person the import is for; None: public posts only."""
    if platform not in PLATFORMS:
        return None
    user_id = _for_user.get()
    if user_id is None:
        return None
    own = path_for(user_id, platform)
    if own.exists():
        return own
    if shared():
        admin = _admin_id()
        if admin is not None and admin != user_id and path_for(admin, platform).exists():
            name = db.one("SELECT display_name FROM users WHERE id = ?", (admin,))
            note = f"{name['display_name'] if name else 'the admin'}'s {NAMES[platform]} sign-in"
            if note not in _used.get():
                _used.set(_used.get() + (note,))
            return path_for(admin, platform)
    return None


def used_shared() -> tuple:
    """Whose shared sign-ins this import used, e.g. ("Sam's Instagram sign-in",)."""
    return _used.get()


def migrate() -> None:
    """Before sign-ins were per person there was one file per site: it was the admin's, so it becomes theirs."""
    admin = _admin_id()
    for platform in PLATFORMS:
        old = db.DATA_DIR / f"{platform}_cookies.txt"
        if old.exists() and admin is not None:
            target = path_for(admin, platform)
            if not target.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(old), target)
                target.chmod(0o600)
                log.info("Moved the %s sign-in to the admin's own sign-ins", NAMES[platform])
            else:
                old.unlink(missing_ok=True)
