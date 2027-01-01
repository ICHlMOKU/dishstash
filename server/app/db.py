"""SQLite storage. Everything lives in one file under the data folder."""

from __future__ import annotations

import logging
import os
import sqlite3
import threading
from contextlib import contextmanager
from contextvars import ContextVar, Token
from datetime import datetime, timezone
from pathlib import Path

log = logging.getLogger("dishstash.db")

DATA_DIR = Path(os.environ.get("DISHSTASH_DATA", "/data"))
IMAGE_DIR = DATA_DIR / "images"
# Videos are big, so on Unraid they get their own folder on the array (the /videos path in the template);
# without it they stay next to the photos.
VIDEO_DIR = Path(os.environ.get("DISHSTASH_VIDEOS") or DATA_DIR / "videos")
DB_PATH = DATA_DIR / "dishstash.db"

LASTING = ("users", "recipes", "grocery_items")  # these have a "uid" next to their number: see bring_up_to_date()
NUMBERED = (*LASTING, "grocery_lists", "folders", "meal_plan")  # and none of these ever gives a number out twice: next_id()

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
    display_name TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    is_admin INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    last_seen TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS recipes (
    id INTEGER PRIMARY KEY,
    owner_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    image TEXT,
    video TEXT,
    source_url TEXT NOT NULL DEFAULT '',
    source_kind TEXT NOT NULL DEFAULT 'manual',
    author TEXT NOT NULL DEFAULT '',
    servings INTEGER,
    yields_text TEXT NOT NULL DEFAULT '',
    prep_minutes INTEGER,
    cook_minutes INTEGER,
    total_minutes INTEGER,
    ingredients TEXT NOT NULL DEFAULT '[]',
    steps TEXT NOT NULL DEFAULT '[]',
    nutrition TEXT NOT NULL DEFAULT '{}',
    nutrition_estimate TEXT,
    notes TEXT NOT NULL DEFAULT '',
    share_token TEXT UNIQUE,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS recipes_owner ON recipes(owner_id);
CREATE TABLE IF NOT EXISTS folders (
    id INTEGER PRIMARY KEY,
    owner_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS folder_members (
    folder_id INTEGER NOT NULL REFERENCES folders(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    joined_at TEXT NOT NULL,
    PRIMARY KEY (folder_id, user_id)
);
CREATE TABLE IF NOT EXISTS folder_recipes (
    folder_id INTEGER NOT NULL REFERENCES folders(id) ON DELETE CASCADE,
    recipe_id INTEGER NOT NULL REFERENCES recipes(id) ON DELETE CASCADE,
    added_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    added_at TEXT NOT NULL,
    PRIMARY KEY (folder_id, recipe_id)
);
CREATE TABLE IF NOT EXISTS grocery_lists (
    id INTEGER PRIMARY KEY,
    owner_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS grocery_members (
    list_id INTEGER NOT NULL REFERENCES grocery_lists(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    joined_at TEXT NOT NULL,
    PRIMARY KEY (list_id, user_id)
);
CREATE TABLE IF NOT EXISTS grocery_items (
    id INTEGER PRIMARY KEY,
    list_id INTEGER NOT NULL REFERENCES grocery_lists(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    amount TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL DEFAULT 'Other',
    checked INTEGER NOT NULL DEFAULT 0,
    recipe_id INTEGER REFERENCES recipes(id) ON DELETE SET NULL,
    recipe_title TEXT NOT NULL DEFAULT '',
    recipes TEXT NOT NULL DEFAULT '',
    added_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS grocery_items_list ON grocery_items(list_id);
CREATE TABLE IF NOT EXISTS meal_plan (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    day TEXT NOT NULL,
    slot TEXT NOT NULL,
    recipe_id INTEGER REFERENCES recipes(id) ON DELETE CASCADE,
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS meal_plan_user_day ON meal_plan(user_id, day);
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    kind TEXT NOT NULL,
    input TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL,
    message TEXT NOT NULL DEFAULT '',
    recipe_id INTEGER REFERENCES recipes(id) ON DELETE SET NULL,
    folder_id INTEGER REFERENCES folders(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS invites (
    code TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    target_id INTEGER NOT NULL,
    created_by INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS cloud_files (
    kind TEXT NOT NULL,
    name TEXT NOT NULL,
    size INTEGER NOT NULL,
    uploaded_at TEXT NOT NULL,
    store TEXT NOT NULL DEFAULT 'server',
    ref TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (kind, name)
);
CREATE TABLE IF NOT EXISTS user_settings (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    key TEXT NOT NULL,
    value TEXT NOT NULL,
    PRIMARY KEY (user_id, key)
);
-- what each person thinks of a recipe: theirs alone, also for recipes in a shared folder
CREATE TABLE IF NOT EXISTS recipe_marks (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    recipe_id INTEGER NOT NULL REFERENCES recipes(id) ON DELETE CASCADE,
    favourite INTEGER NOT NULL DEFAULT 0,
    note TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (user_id, recipe_id)
);
CREATE TABLE IF NOT EXISTS recipe_cooked (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    recipe_id INTEGER NOT NULL REFERENCES recipes(id) ON DELETE CASCADE,
    cooked_at TEXT NOT NULL,
    stars INTEGER,
    photo TEXT
);
CREATE INDEX IF NOT EXISTS recipe_cooked_who ON recipe_cooked(user_id, recipe_id);
CREATE TABLE IF NOT EXISTS home_food (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    goes_off TEXT
);
CREATE INDEX IF NOT EXISTS home_food_who ON home_food(user_id);
CREATE TABLE IF NOT EXISTS recipe_translations (
    recipe_id INTEGER NOT NULL REFERENCES recipes(id) ON DELETE CASCADE,
    language TEXT NOT NULL,
    data TEXT NOT NULL,
    made_from TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (recipe_id, language)
);
-- what is said in a saved video, with its times (subtitles.py): "spoken", and the languages it was put into. user_id is 0
-- for everyone who has the video, or the person whose own AI wrote them
CREATE TABLE IF NOT EXISTS video_subtitles (
    video TEXT NOT NULL,
    language TEXT NOT NULL,
    user_id INTEGER NOT NULL DEFAULT 0,
    lines TEXT NOT NULL,
    spoken_in TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    PRIMARY KEY (video, language, user_id)
);
CREATE TRIGGER IF NOT EXISTS subtitles_of_a_person AFTER DELETE ON users BEGIN
    DELETE FROM video_subtitles WHERE user_id = OLD.id AND user_id <> 0;
END;
-- the last tick each phone or browser sent for something on a list: an older one that arrives late is left alone
CREATE TABLE IF NOT EXISTS ticks (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    device TEXT NOT NULL,
    item TEXT NOT NULL,
    seq INTEGER NOT NULL,
    PRIMARY KEY (user_id, device, item)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS ticks_item ON ticks(item);
-- the highest number a table ever gave to something that was deleted since: next_id()
CREATE TABLE IF NOT EXISTS numbers (
    name TEXT PRIMARY KEY,
    last INTEGER NOT NULL
);
-- timers of the web page, for a message to a browser that's closed when they're over (push.py)
CREATE TABLE IF NOT EXISTS push_timers (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    key TEXT NOT NULL,
    label TEXT NOT NULL,
    place TEXT NOT NULL DEFAULT '/',
    ends REAL NOT NULL,
    endpoint TEXT NOT NULL,
    p256dh TEXT NOT NULL,
    auth TEXT NOT NULL,
    PRIMARY KEY (user_id, key)
);
-- browsers that want to hear in the evening what tomorrow's meals need (push.py)
CREATE TABLE IF NOT EXISTS push_evenings (
    endpoint TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    p256dh TEXT NOT NULL,
    auth TEXT NOT NULL,
    at TEXT NOT NULL,
    zone TEXT NOT NULL,
    sent TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS ai_usage (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    day TEXT NOT NULL,
    count INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (user_id, day)
);
CREATE TABLE IF NOT EXISTS ai_uses (  -- the same uses, by what they went on
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    day TEXT NOT NULL,
    kind TEXT NOT NULL,
    count INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (user_id, day, kind)
);
CREATE TABLE IF NOT EXISTS ai_answers (  -- which AI answered them; one use can take several answers
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    day TEXT NOT NULL,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    own INTEGER NOT NULL DEFAULT 0,
    answers INTEGER NOT NULL DEFAULT 0,
    sent INTEGER NOT NULL DEFAULT 0,
    received INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (user_id, day, provider, model, own)
);
"""

_local = threading.local()


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=30, isolation_level=None, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout = 30000")
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


# --- one database at a time: while a backup is put back, and after ---------------------------------------------------------
#
# Putting a backup back replaces everything, and its numbers can mean other people and other recipes. So from the moment the
# old database is copied until the new one is ready nobody else may read or write (alone()), and whatever was begun with the
# old one may not go on with the new one (Restored). What was written before is in the undo copy, and what comes after is told
# to try again: nothing is ever said to be saved and then missing from both.


class Restored(RuntimeError):
    """A backup is being put back, or was since this work began. Nothing more of it may be read or written."""

    def __init__(self, message: str = "A backup is being restored on the server. Try again in a moment."):
        super().__init__(message)


_gate = threading.Condition()
_alone: int | None = None  # the thread that is putting a backup back
_busy = 0  # threads reading or changing something this moment
_times = 0  # how often the database was replaced
_since: ContextVar[list[int] | None] = ContextVar("since", default=None)  # what _times was when this work began, when it says
_on_replaced: list = []


@contextmanager
def using():
    """Around every use of the database. alone() waits until all of them are over."""
    global _busy
    if getattr(_local, "using", 0) or _alone == threading.get_ident():
        yield  # part of what it is doing already
        return
    with _gate:
        began = _since.get()
        if _alone is not None or (began is not None and began[0] != _times):
            raise Restored()
        _busy += 1
    _local.using = 1
    try:
        yield
    finally:
        _local.using = 0
        with _gate:
            _busy -= 1
            _gate.notify_all()


@contextmanager
def alone(patience: float = 30.0):
    """Nobody else uses the database meanwhile. What is going on is finished first; when that takes longer than [patience]
    this is a TimeoutError, and everything goes on as it was. Work that was begun with another database is refused, as in
    using(): a second restore that waited for the first was asked for by somebody who is signed out by now."""
    global _alone
    assert not getattr(_local, "using", 0)
    with _gate:
        began = _since.get()
        if _alone is not None or (began is not None and began[0] != _times):
            raise Restored()
        _alone = threading.get_ident()
        if not _gate.wait_for(lambda: _busy == 0, patience):
            _alone = None
            _gate.notify_all()
            raise TimeoutError("the database is still in use")
    try:
        yield
    finally:
        with _gate:
            _alone = None
            _gate.notify_all()


def replaced() -> None:
    """Inside alone(): it's another database now. Only the work that did this may go on with it."""
    global _times
    assert _alone == threading.get_ident()
    with _gate:
        _times += 1
        if (began := _since.get()) is not None:
            began[0] = _times
    for forget in _on_replaced:
        try:
            forget()
        except Exception:  # what matters is done: nothing that was begun before can go on
            log.exception("Something couldn't forget what was there before the restore")


def times_replaced() -> int:
    return _times


def on_replaced(forget) -> None:
    """[forget] empties what a module remembers by numbers or for work that can't go on."""
    _on_replaced.append(forget)


def begin(patience: float = 0.0) -> Token | None:
    """From here on it's one piece of work, that ends when a backup is put back. None while that is going on, after
    [patience] seconds. finish() with what this gives."""
    with _gate:
        if not _gate.wait_for(lambda: _alone is None, patience):
            return None
        return _since.set([_times])


def finish(token: Token) -> None:
    _since.reset(token)


def belonging(run):
    """For another thread to do: it is still part of the work that asks for it here, however long it waits its turn."""
    began = _since.get()
    times = began[0] if began is not None else _times

    def go(*what):
        token = _since.set([times])
        try:
            return run(*what)
        except Restored:
            log.info("Something that was still being done was stopped, because a backup was restored")
        finally:
            _since.reset(token)
            reset_connection()

    return go


@contextmanager
def whichever():
    """For the rare change that is right in any database, since it looks for itself whether what it's about is there."""
    token = begin(60.0)
    if token is None:
        raise Restored()
    try:
        yield
    finally:
        finish(token)


def conn() -> sqlite3.Connection:
    """For what isn't one(), all_rows(), execute() or a transaction(): inside using()."""
    c = getattr(_local, "conn", None)
    if c is None:
        c = _connect()
        _local.conn = c
    return c


@contextmanager
def transaction():
    """Everything inside happens, or nothing does. Inside another one it is simply part of that."""
    with using():
        c = conn()
        if c.in_transaction:
            yield c
            return
        c.execute("BEGIN IMMEDIATE")
        _local.after = after = []
        try:
            yield c
            c.execute("COMMIT")
        except BaseException:
            if c.in_transaction:  # SQLite undoes some failures by itself
                c.execute("ROLLBACK")
            raise
        finally:
            _local.after = None
        for call in after:
            call()


def afterwards(call) -> None:
    """Do this when what is being saved is there for others to see: now, or at the end of the transaction."""
    after = getattr(_local, "after", None)
    if after is None:
        call()
    else:
        after.append(call)


def private_file(path: Path) -> Path:
    """An empty file only the server's own user may read, to be filled afterwards."""
    os.close(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600))
    path.chmod(0o600)  # one that was there already keeps its old permissions otherwise
    return path


def _adopt_old_database() -> None:
    """The app was called Ashpaz before; its database keeps working under the new name."""
    old = DATA_DIR / "ashpaz.db"
    if old.exists() and not DB_PATH.exists():
        for suffix in ("", "-wal", "-shm"):
            source = DATA_DIR / f"ashpaz.db{suffix}"
            if source.exists():
                source.rename(DATA_DIR / f"{DB_PATH.name}{suffix}")


def init() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    _adopt_old_database()
    IMAGE_DIR.mkdir(parents=True, exist_ok=True)
    VIDEO_DIR.mkdir(parents=True, exist_ok=True)
    if not DB_PATH.exists():
        private_file(DB_PATH)
    try:
        DB_PATH.chmod(0o600)  # accounts, sign-ins and keys are in it
    except OSError:  # a disk that keeps no permissions
        pass
    c = conn()
    c.execute("PRAGMA journal_mode = WAL")
    bring_up_to_date(c)


def missing_columns(c: sqlite3.Connection) -> list[str]:
    """What this version's tables have and these don't: then it isn't a Dishstash database, whatever its tables are called."""
    ours = sqlite3.connect(":memory:", isolation_level=None)
    try:
        bring_up_to_date(ours)
        tables = [row[0] for row in ours.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite%'")]
        return [f"{table}.{column}" for table in tables
                for column in sorted({row[1] for row in ours.execute(f"PRAGMA table_info({table})")} - {row[1] for row in c.execute(f"PRAGMA table_info({table})")})]
    finally:
        ours.close()


def bring_up_to_date(c: sqlite3.Connection) -> None:
    """The tables and columns of this version, in a new database or one from an older version."""
    c.executescript(SCHEMA)
    # databases made before videos were kept get the column added
    columns = [row[1] for row in c.execute("PRAGMA table_info(recipes)")]
    if "video" not in columns:
        c.execute("ALTER TABLE recipes ADD COLUMN video TEXT")
    # and those made before nutrition was worked out get its column
    if "nutrition_estimate" not in columns:
        c.execute("ALTER TABLE recipes ADD COLUMN nutrition_estimate TEXT")
    # what kind of dish it is, and who said so: the title, the AI, a guess, or the person ("you")
    if "category" not in columns:
        c.execute("ALTER TABLE recipes ADD COLUMN category TEXT NOT NULL DEFAULT ''")
    if "category_from" not in columns:
        c.execute("ALTER TABLE recipes ADD COLUMN category_from TEXT NOT NULL DEFAULT ''")
    # which diets it fits (a list), what that rests on, and what the AI said about it (empty: not asked)
    for column, kind in (("diets", "TEXT NOT NULL DEFAULT '[]'"), ("diets_from", "TEXT NOT NULL DEFAULT ''"), ("diets_ai", "TEXT"),
                         ("diets_foods", "TEXT")):  # what ingredient lines in another language are in English, as the AI said
        if column not in columns:
            c.execute(f"ALTER TABLE recipes ADD COLUMN {column} {kind}")
    # where in its video each step is (moments.py)
    if "step_moments" not in columns:
        c.execute("ALTER TABLE recipes ADD COLUMN step_moments TEXT")
    # per-person limits the admin sets (empty: no limit)
    cooked_columns = [row[1] for row in c.execute("PRAGMA table_info(recipe_cooked)")]
    for column, kind in (("stars", "INTEGER"), ("photo", "TEXT")):  # how it turned out, each time it was cooked
        if column not in cooked_columns:
            c.execute(f"ALTER TABLE recipe_cooked ADD COLUMN {column} {kind}")
    user_columns = [row[1] for row in c.execute("PRAGMA table_info(users)")]
    if "ai_daily_limit" not in user_columns:
        c.execute("ALTER TABLE users ADD COLUMN ai_daily_limit INTEGER")
    if "storage_limit_mb" not in user_columns:
        c.execute("ALTER TABLE users ADD COLUMN storage_limit_mb INTEGER")
    # which AI a person uses: the server's (the admin's) or their own keys
    if "ai_source" not in user_columns:
        c.execute("ALTER TABLE users ADD COLUMN ai_source TEXT NOT NULL DEFAULT 'server'")
    # whether the admin lets this person use the server's AI (per person, set in People)
    # which phone a session is (shown under Signed-in phones)
    session_columns = [row[1] for row in c.execute("PRAGMA table_info(sessions)")]
    if "device" not in session_columns:
        c.execute("ALTER TABLE sessions ADD COLUMN device TEXT NOT NULL DEFAULT ''")
    # a password the admin set (new account or reset) is changed by its owner at the next sign-in
    if "must_change_password" not in user_columns:
        c.execute("ALTER TABLE users ADD COLUMN must_change_password INTEGER NOT NULL DEFAULT 0")
    if "ai_allowed" not in user_columns:
        c.execute("ALTER TABLE users ADD COLUMN ai_allowed INTEGER NOT NULL DEFAULT 1")
    if c.execute("SELECT 1 FROM settings WHERE key = 'ai_shared' AND value = 'false'").fetchone():
        c.execute("UPDATE users SET ai_allowed = 0 WHERE is_admin = 0")
    c.execute("DELETE FROM settings WHERE key = 'ai_shared'")
    # every recipe something on a list is for, as [{"id", "title"}]: two dishes can share the onions
    if "recipes" not in [row[1] for row in c.execute("PRAGMA table_info(grocery_items)")]:
        c.execute("ALTER TABLE grocery_items ADD COLUMN recipes TEXT NOT NULL DEFAULT ''")
    # SQLite by itself gives the number of something deleted to the next one. Whatever still knew the old one (a phone, work that
    # waits its turn, a link) would then mean the new one, so the highest of the deleted ones is remembered.
    for table in NUMBERED:
        c.execute(f"CREATE TRIGGER IF NOT EXISTS {table}_numbers AFTER DELETE ON {table} BEGIN "
                  f"INSERT INTO numbers (name, last) VALUES ('{table}', OLD.id) ON CONFLICT(name) DO UPDATE SET last = MAX(last, excluded.last); END")
    # A backup that is put back can have other things under the same numbers. What must never be mistaken for another (whose key a
    # key is, which item a tick was for, which recipe a dish is) goes by this besides.
    for table in LASTING:
        if "uid" not in [row[1] for row in c.execute(f"PRAGMA table_info({table})")]:
            c.execute(f"ALTER TABLE {table} ADD COLUMN uid TEXT NOT NULL DEFAULT ''")
        c.execute(f"UPDATE {table} SET uid = lower(hex(randomblob(12))) WHERE uid = ''")
        c.execute(f"CREATE TRIGGER IF NOT EXISTS {table}_uid AFTER INSERT ON {table} WHEN NEW.uid = '' BEGIN "
                  f"UPDATE {table} SET uid = lower(hex(randomblob(12))) WHERE id = NEW.id; END")
    c.execute("CREATE TRIGGER IF NOT EXISTS ticks_of_an_item AFTER DELETE ON grocery_items BEGIN DELETE FROM ticks WHERE item = OLD.uid; END")
    # which storage a cloud file is in (the server's, or a person's own), and the service's name for it
    cloud_columns = [row[1] for row in c.execute("PRAGMA table_info(cloud_files)")]
    if "store" not in cloud_columns:
        c.execute("ALTER TABLE cloud_files ADD COLUMN store TEXT NOT NULL DEFAULT 'server'")
    if "ref" not in cloud_columns:
        c.execute("ALTER TABLE cloud_files ADD COLUMN ref TEXT NOT NULL DEFAULT ''")
    c.execute(
        "UPDATE jobs SET status='failed', message='The server restarted while this was importing. Try again.', updated_at=? "
        "WHERE status IN ('queued','working')",
        (now(),),
    )


def next_id(table: str) -> str:
    """For an INSERT: a number nothing in this table has or had."""
    assert table in NUMBERED
    return (f"(SELECT 1 + MAX(COALESCE((SELECT last FROM numbers WHERE name = '{table}'), 0), "
            f"COALESCE((SELECT MAX(id) FROM {table}), 0)))")


def highest(c: sqlite3.Connection) -> dict[str, int]:
    """The highest number each table has or ever had."""
    return {table: c.execute(f"SELECT {next_id(table)}").fetchone()[0] - 1 for table in NUMBERED}


def reset_connection() -> None:
    c = getattr(_local, "conn", None)
    if c is not None:
        c.close()
        _local.conn = None


def one(sql: str, params: tuple | list = ()) -> sqlite3.Row | None:
    with using():
        return conn().execute(sql, params).fetchone()


def all_rows(sql: str, params: tuple | list = ()) -> list[sqlite3.Row]:
    with using():
        return conn().execute(sql, params).fetchall()


def execute(sql: str, params: tuple | list = ()) -> sqlite3.Cursor:
    with using():
        return conn().execute(sql, params)
