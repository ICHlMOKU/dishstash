"""Per-person limits the admin sets: how many times a day someone's actions may use the AI, and how much room
their videos and photos may take. No limit is the default, and the admin is never limited.

The AI limit is only for the admin's AI: someone using their own keys isn't limited (their uses are still
counted, so People shows them). One "AI use" is one action: a recipe read by the AI (however many questions that takes), a nutrition estimate,
or a Make it cheaper. Over the day's limit a recipe is still saved, read without AI; over the storage limit it is
still saved, without its video. The day is the server's day (its TZ).
"""

import contextvars
import logging
from datetime import date

from . import ai_providers, cloud, db

log = logging.getLogger("dishstash.quota")

# For the import running on this thread: what it may do, and what it did.
_ai_ok = contextvars.ContextVar("ai_ok", default=True)
_videos_ok = contextvars.ContextVar("videos_ok", default=True)
_ai_used = contextvars.ContextVar("ai_used", default=False)
_whose: contextvars.ContextVar[int | None] = contextvars.ContextVar("whose", default=None)  # whose import it is
_taken = contextvars.ContextVar("taken", default=False)  # it has its one AI use already
_notes: contextvars.ContextVar[tuple] = contextvars.ContextVar("notes", default=())


def today() -> str:
    return date.today().isoformat()


def _person(user_id: int):
    return db.one("SELECT is_admin, display_name, ai_daily_limit, storage_limit_mb FROM users WHERE id = ?", (user_id,))


def ai_used_today(user_id: int) -> int:
    row = db.one("SELECT count FROM ai_usage WHERE user_id = ? AND day = ?", (user_id, today()))
    return row["count"] if row else 0


def storage_used(user_id: int) -> int:
    """Bytes taken by this person's recipe photos and videos, on the server or in the server's cloud storage.
    What they keep in their own Google Drive, Dropbox or OneDrive doesn't count: that space is theirs."""
    total = 0
    own = f"user:{user_id}"
    for row in db.all_rows("SELECT image, video FROM recipes WHERE owner_id = ?", (user_id,)):
        for kind, folder, name in (("images", db.IMAGE_DIR, row["image"]), ("videos", db.VIDEO_DIR, row["video"])):
            if name:
                try:
                    total += (folder / name).stat().st_size
                except OSError:
                    if cloud.store_of(kind, name) != own:
                        total += cloud.size_of(kind, name) or 0  # moved to the cloud
    return total


def ai_refusal(user_id: int) -> str | None:
    """Why this person can't use the AI now, or None when they can."""
    person = _person(user_id)
    if person is None or person["is_admin"] or person["ai_daily_limit"] is None:
        return None
    if ai_providers.source_of(user_id) == "own":
        return None  # their own keys, their own bill
    if ai_used_today(user_id) < person["ai_daily_limit"]:
        return None
    return f"Today's AI limit ({person['ai_daily_limit']}) is used up. It starts again at midnight."


def storage_room(user_id: int) -> int | None:
    """Bytes this person may still add, or None when they have no storage limit."""
    person = _person(user_id)
    if person is None or person["is_admin"] or person["storage_limit_mb"] is None:
        return None
    return max(0, person["storage_limit_mb"] * 1024 * 1024 - storage_used(user_id))


def storage_full(user_id: int) -> bool:
    person = _person(user_id)
    if person is None or person["is_admin"] or person["storage_limit_mb"] is None:
        return False
    return storage_used(user_id) >= person["storage_limit_mb"] * 1024 * 1024


def count_ai(user_id: int) -> None:
    db.execute(
        "INSERT INTO ai_usage (user_id, day, count) VALUES (?, ?, 1) "
        "ON CONFLICT(user_id, day) DO UPDATE SET count = count + 1",
        (user_id, today()),
    )


def take_ai(user_id: int) -> str | None:
    """Count one AI use before it happens, so many asked for at once can't slip past the day's limit. Why not, when
    the limit is used up. give_back_ai() when the AI didn't answer."""
    with db.transaction():
        refusal = ai_refusal(user_id)
        if refusal is None:
            count_ai(user_id)
    return refusal


def give_back_ai(user_id: int) -> None:
    db.execute("UPDATE ai_usage SET count = count - 1 WHERE user_id = ? AND day = ?", (user_id, today()))
    db.execute("DELETE FROM ai_usage WHERE user_id = ? AND count <= 0", (user_id,))


def begin_import(user_id: int) -> None:
    """Before an import: what this person's limits allow it to do."""
    refusal = ai_refusal(user_id)
    full = storage_full(user_id)
    _ai_ok.set(refusal is None)
    _videos_ok.set(not full)
    _ai_used.set(False)
    _whose.set(user_id)
    _taken.set(False)
    _notes.set(())
    if refusal or full:
        person = _person(user_id)
        log.info(
            "%s: %s", person["display_name"] if person else f"person {user_id}",
            "; ".join(part for part in (refusal and "today's AI limit is used up", full and "storage limit reached") if part),
        )


def ai_ok() -> bool:
    """Whether this import may ask the AI. The first time takes its one use, so two imports at once can't both have the
    last one of the day; end_import() gives it back when nothing came of it."""
    user_id = _whose.get()
    if user_id is None or _taken.get() or not _ai_ok.get():
        return _ai_ok.get()
    if take_ai(user_id):
        _ai_ok.set(False)
        return False
    _taken.set(True)
    return True


def end_import(used: bool) -> None:
    if _taken.get() and not used:
        give_back_ai(_whose.get())
    _whose.set(None)
    _taken.set(False)


def videos_ok() -> bool:
    return _videos_ok.get()


def used_ai() -> None:
    _ai_used.set(True)


def ai_was_used() -> bool:
    return _ai_used.get()


def note(text: str) -> None:
    if text not in _notes.get():
        _notes.set(_notes.get() + (text,))


def notes() -> str:
    return " ".join(_notes.get())
