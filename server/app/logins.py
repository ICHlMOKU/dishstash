"""Instagram, TikTok and Facebook sign-ins, one set per person.

Each person can sign the server in to their own accounts from the app; an import uses the sign-in of the person
who asked for it. Someone without their own imports public posts only, unless the admin switches on "Let others
use my sign-ins": then the admin's is used, and the import says whose it was. The files are only readable by
the server (they are live sign-ins) and are never part of backups or exports.
"""

from __future__ import annotations

import contextvars
import logging
import os
import shutil
import time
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


def _place(user_id: int) -> Path:
    """An account's own folder, named after its uid. Its number wouldn't do: in a backup that is put back, that can be somebody
    else, and then these files would be theirs. This way they need no moving, whatever happens to the database."""
    row = db.one("SELECT uid FROM users WHERE id = ?", (user_id,))
    return folder() / (row["uid"] if row is not None else "nobody")


def path_for(user_id: int, platform: str) -> Path:
    if platform not in PLATFORMS:
        raise ValueError(platform)
    return _place(user_id) / f"{platform}_cookies.txt"


def has(user_id: int, platform: str) -> bool:
    return platform in PLATFORMS and path_for(user_id, platform).exists()


def save(user_id: int, platform: str, text: str) -> None:
    path = path_for(user_id, platform)
    if path.parent.name == "nobody":
        raise ValueError("that account is gone")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.parent.chmod(0o700)
    db.private_file(path).write_text(text, encoding="utf-8")  # a live sign-in: only the server may read it


def forget(user_id: int, platform: str) -> None:
    path_for(user_id, platform).unlink(missing_ok=True)


def forget_all(uid: str) -> None:
    """After an account was deleted: its uid, as there is no one to look it up for any more."""
    if uid:
        shutil.rmtree(folder() / uid, ignore_errors=True)


ABSENT = ".absent-since"  # beside the sign-ins of an account that isn't there: when that began


def owners() -> set[str]:
    """The uids that have a sign-in here."""
    return {place.name for place in folder().iterdir() if place.is_dir() and any(file.name != ABSENT for file in place.iterdir())}


KEPT_DAYS = 14


def _absent_since(place: Path) -> float | None:
    try:
        return float((place / ABSENT).read_text())
    except (OSError, ValueError):
        return None


def _note_absent(place: Path, since: float) -> None:
    db.private_file(place / ABSENT).write_text(str(since))


@contextmanager
def set_aside(here: set[str]):
    """Around a restore: the sign-ins of accounts that won't be there any more, as only those of [here] will. Nobody can use them,
    and they stay two weeks for when the restore is undone. That counts from the first restore without the account, whatever is
    restored later. When the restore fails every date is what it was. An account that is back loses its date only when the
    restore is over; tidy() does the same when the server stops half way."""
    new = []
    try:
        for place in folder().iterdir():
            if place.is_dir() and place.name not in here and _absent_since(place) is None:
                new.append(place)  # first: also when writing it goes wrong half way
                _note_absent(place, time.time())
        yield
    except BaseException:
        for place in new:
            (place / ABSENT).unlink(missing_ok=True)
        raise
    for place in folder().iterdir():
        try:
            if place.name in here and place.is_dir():
                (place / ABSENT).unlink(missing_ok=True)
        except OSError:  # the restore is done, and tidy() comes by every hour
            log.warning("Couldn't take the date off the sign-ins of an account that is back")


def _uids() -> set[str]:
    return {row["uid"] for row in db.all_rows("SELECT uid FROM users")}


def tidy() -> None:
    """Every hour, and at the start."""
    with db.using():  # no backup is put back between looking who is here and deleting
        here, now = _uids(), time.time()
        for place in folder().iterdir():
            if not place.is_dir():
                continue
            if place.name in here:
                (place / ABSENT).unlink(missing_ok=True)
                continue
            since = _absent_since(place)
            if since is None:  # 1.34 kept it as the folder's own time
                since = place.stat().st_mtime
                _note_absent(place, min(since, now))
            if since > now:  # the server's clock was wrong then
                _note_absent(place, now)
            elif now - since > KEPT_DAYS * 86400:
                shutil.rmtree(place, ignore_errors=True)
                log.info("Deleted the sign-ins of an account that is gone")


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
    """At start: the files of older versions go where they are now. Before sign-ins were per person there was one file per site: it
    was the admin's, so it becomes theirs."""
    for place in folder().iterdir():  # until 1.33 the folders had the account's number
        if place.is_dir() and place.name.isdigit() and len(place.name) < 20:
            row = db.one("SELECT uid FROM users WHERE id = ?", (int(place.name),))
            if row is None:
                shutil.rmtree(place, ignore_errors=True)
            elif not (folder() / row["uid"]).exists():
                place.rename(folder() / row["uid"])
            else:
                shutil.rmtree(place, ignore_errors=True)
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
