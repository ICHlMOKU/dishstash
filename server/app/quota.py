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
_how_read = contextvars.ContextVar("how_read", default="read without AI")  # the recipe itself, not only the video's screen
_whose: contextvars.ContextVar[int | None] = contextvars.ContextVar("whose", default=None)  # whose import it is
_taken: contextvars.ContextVar[str] = contextvars.ContextVar("taken", default="")  # the day its one AI use was taken
_worth_a_look = contextvars.ContextVar("worth_a_look", default=False)  # something went less well than it should
_notes: contextvars.ContextVar[tuple] = contextvars.ContextVar("notes", default=())


def today() -> str:
    return date.today().isoformat()


def _person(user_id: int):
    return db.one("SELECT is_admin, display_name, ai_daily_limit, storage_limit_mb FROM users WHERE id = ?", (user_id,))


def ai_used_today(user_id: int) -> int:
    row = db.one("SELECT count FROM ai_usage WHERE user_id = ? AND day = ?", (user_id, today()))
    return row["count"] if row else 0


def everyone_today() -> dict[int, int]:
    return {row["user_id"]: row["count"] for row in db.all_rows("SELECT user_id, count FROM ai_usage WHERE day = ?", (today(),))}


# a recipe's photo and video, and the photos somebody took of what they cooked
_FILES = ("SELECT owner_id, image, video FROM (SELECT owner_id, image, video FROM recipes UNION ALL "
          "SELECT user_id, photo, NULL FROM recipe_cooked WHERE photo IS NOT NULL)")


def storage_used(user_id: int) -> int:
    """Bytes taken by this person's recipe photos and videos, on the server or in the server's cloud storage.
    What is kept in anyone's own Google Drive, Dropbox or OneDrive doesn't count: that space is theirs."""
    return _space(db.all_rows(f"{_FILES} WHERE owner_id = ?", (user_id,)), cloud.server_size).get(user_id, 0)


def everyone_storage() -> dict[int, int]:
    sizes = cloud.server_sizes()
    return _space(db.all_rows(_FILES), lambda kind, name: sizes.get((kind, name), 0))


def _space(rows, in_cloud) -> dict[int, int]:
    total: dict[int, int] = {}
    for row in rows:
        for kind, folder, name in (("images", db.IMAGE_DIR, row["image"]), ("videos", db.VIDEO_DIR, row["video"])):
            if name:
                try:
                    size = (folder / name).stat().st_size
                except OSError:
                    # moved to the cloud; a copy of someone's recipe can still use the file in their own storage
                    size = in_cloud(kind, name)
                total[row["owner_id"]] = total.get(row["owner_id"], 0) + size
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


def count_ai(user_id: int, day: str | None = None, kind: str = "recipe") -> None:
    day = day or today()
    with db.transaction():
        db.execute("INSERT INTO ai_usage (user_id, day, count) VALUES (?, ?, 1) "
                   "ON CONFLICT(user_id, day) DO UPDATE SET count = count + 1", (user_id, day))
        db.execute("INSERT INTO ai_uses (user_id, day, kind, count) VALUES (?, ?, ?, 1) "
                   "ON CONFLICT(user_id, day, kind) DO UPDATE SET count = count + 1", (user_id, day, kind))


def take_ai(user_id: int, day: str | None = None, kind: str = "recipe") -> str | None:
    """[kind]: what it goes on, one of usage.KINDS. Count one AI use before it happens, so many asked for at once can't slip past the day's limit. Why not, when
    the limit is used up. give_back_ai() when the AI didn't answer."""
    with db.transaction():
        refusal = ai_refusal(user_id)
        if refusal is None:
            count_ai(user_id, day, kind)
    return refusal


def give_back_ai(user_id: int, day: str | None = None, kind: str = "recipe") -> None:
    """[day]: the one it was taken on, for work that can go on past midnight. [kind]: what it was taken for."""
    day = day or today()
    try:
        with db.transaction():
            db.execute("UPDATE ai_usage SET count = count - 1 WHERE user_id = ? AND day = ?", (user_id, day))
            db.execute("DELETE FROM ai_usage WHERE user_id = ? AND count <= 0", (user_id,))
            db.execute("UPDATE ai_uses SET count = count - 1 WHERE user_id = ? AND day = ? AND kind = ?", (user_id, day, kind))
            db.execute("DELETE FROM ai_uses WHERE user_id = ? AND count <= 0", (user_id,))
    except db.Restored:
        pass  # a backup was put back: it isn't counted in that, or it's somebody else's by now


def begin_import(user_id: int) -> None:
    """Before an import: what this person's limits allow it to do."""
    refusal = ai_refusal(user_id)
    full = storage_full(user_id)
    _ai_ok.set(refusal is None)
    _videos_ok.set(not full)
    _ai_used.set(False)
    _how_read.set("read without AI")
    _whose.set(user_id)
    _taken.set("")
    _notes.set(())
    _worth_a_look.set(False)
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
    day = today()
    if take_ai(user_id, day):
        _ai_ok.set(False)
        return False
    _taken.set(day)
    return True


def refund():
    """Gives back this import's AI use when called, also later and from another thread."""
    user_id, day = _whose.get(), _taken.get()
    return lambda: give_back_ai(user_id, day) if day else None


def end_import(used: bool) -> None:
    if not used:
        refund()()
    _whose.set(None)
    _taken.set("")


def videos_ok() -> bool:
    return _videos_ok.get()


def used_ai() -> None:
    _ai_used.set(True)


def ai_was_used() -> bool:
    return _ai_used.get()


def recipe_was(how: str) -> None:
    _how_read.set(how)


def how_read() -> str:
    """Who read the recipe, for the log: an AI that looked at the video may still not have answered about the recipe."""
    return _how_read.get()


def worth_a_look() -> bool:
    return _worth_a_look.get()


def note(text: str, *, fine: bool = False) -> None:
    """Something the import card says. [fine]: it's how it should be, nothing went wrong."""
    if not fine:
        _worth_a_look.set(True)
    if text not in _notes.get():
        _notes.set(_notes.get() + (text,))


def drop_note(text: str) -> None:
    """It isn't so any more: the recipe came from somewhere better."""
    _notes.set(tuple(note for note in _notes.get() if note != text))


def notes() -> str:
    return " ".join(_notes.get())
