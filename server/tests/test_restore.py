"""Going back to a backup: everyone keeps their own keys and nobody gets another's, and every backup and undo copy is its own file.

Each test has a server of its own (a database in a folder of the test), so what the other tests use isn't replaced."""

import os
import shutil
import sqlite3
import threading
import time
import types
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from functools import partial

import pytest
from fastapi.testclient import TestClient

from app import ai_providers, auth, backup, categories, cloud, db, drives, jobs, logins, moments, nutrition, quota, settings, store
from tests.test_api import FakeBucket


@pytest.fixture
def server(app_module, tmp_path, monkeypatch):
    monkeypatch.setattr(categories, "start", lambda *a: None)
    # every thread keeps its connection, also the ones that answer requests: none may go on with another test's database
    monkeypatch.setattr(db, "_local", threading.local())
    for name, place in (("DATA_DIR", tmp_path), ("DB_PATH", tmp_path / "dishstash.db"), ("IMAGE_DIR", tmp_path / "images"), ("VIDEO_DIR", tmp_path / "videos")):
        monkeypatch.setattr(db, name, place)
    db.reset_connection()
    db.init()
    auth.create_user("boss", "long-enough", "Boss", is_admin=True)
    yield
    db.reset_connection()


def person(name: str) -> int:
    """Someone with an AI key, a storage sign-in and an Instagram sign-in, each saying whose it is."""
    user = auth.create_user(name, "long-enough", name.title())
    ai_providers.set_source(user, "own")
    for key, value in (("ai_gemini_key", f"key of {name}"), ("ai_gemini_enabled", "true"), ("cloud:provider", "gdrive"), ("cloud:token", f"token of {name}")):
        db.execute("INSERT INTO user_settings (user_id, key, value) VALUES (?, ?, ?)", (user, key, value))
    logins.save(user, "instagram", f"cookies of {name}")
    return user


def secrets_of(name: str) -> list[str]:
    row = db.one("SELECT id FROM users WHERE username = ?", (name,))
    kept = [r["value"] for r in db.all_rows("SELECT value FROM user_settings WHERE user_id = ? AND key IN ('ai_gemini_key', 'cloud:token') ORDER BY key", (row["id"],))]
    place = logins.path_for(row["id"], "instagram")
    return kept + ([place.read_text()] if place.exists() else [])


def gone(user: int) -> None:
    """Deleted, by a version that gave the number to the next one."""
    uid = db.one("SELECT uid FROM users WHERE id = ?", (user,))["uid"]
    db.execute("DELETE FROM users WHERE id = ?", (user,))
    db.execute("DELETE FROM numbers")
    logins.forget_all(uid)


def without_uids(path) -> None:
    """The same backup as a version before 1.33 made it."""
    old = sqlite3.connect(path)
    old.execute("DROP TRIGGER ticks_of_an_item")
    old.execute("DROP TABLE ticks")
    for table in db.LASTING:
        old.execute(f"DROP TRIGGER {table}_uid")
        old.execute(f"ALTER TABLE {table} DROP COLUMN uid")
    for table in db.NUMBERED:
        old.execute(f"DROP TRIGGER {table}_numbers")
    old.execute("DROP TABLE numbers")
    old.commit()
    old.close()


ALL = ["key of {0}", "token of {0}", "cookies of {0}"]


@pytest.mark.parametrize("old", [False, True])
def test_nobody_gets_the_keys_of_who_had_their_number_later(server, old):
    settings.put("ai_gemini_key", "the server's own")
    stays, leaves = person("stays"), person("leaves")
    db.execute("INSERT INTO sessions (token, user_id, created_at, last_seen) VALUES ('x', ?, ?, ?)", (leaves, db.now(), db.now()))
    copy = backup.make_backup("manual")
    raw = copy.read_bytes()
    assert not any(marker.format(name).encode() in raw for marker in ALL for name in ("stays", "leaves"))
    if old:
        without_uids(copy)
    gone(leaves)
    assert person("later") == leaves
    later = db.one("SELECT uid FROM users WHERE id = ?", (leaves,))["uid"]
    again = backup.restore(copy)
    assert secrets_of("stays") == [marker.format("stays") for marker in ALL]
    assert secrets_of("leaves") == []
    assert again == ["Leaves"]  # and it is said who has to connect theirs again
    assert (logins.folder() / later).exists()  # nobody's, until the restore is undone or two weeks are over
    assert settings.get("ai_gemini_key") == "the server's own"
    assert not db.all_rows("SELECT 1 FROM sessions")
    # and back again: the later person isn't given what is there now either, and nobody loses more than they had
    undo = next(b for b in backup.list_backups() if b["kind"] == "before-restore")
    backup.restore(backup.local_copy(undo["name"]))
    assert secrets_of("later") == ["cookies of later"] and secrets_of("stays") == [marker.format("stays") for marker in ALL]
    assert stays != leaves


@pytest.mark.parametrize("old", [False, True])
def test_the_same_name_is_not_the_same_person(server, old):
    first = person("alex")
    copy = backup.make_backup("manual")
    if old:
        without_uids(copy)
    gone(first)
    assert person("alex") == first
    assert backup.restore(copy) == ["Alex"]
    assert secrets_of("alex") == []


def test_a_backup_from_another_server_brings_nobodys_keys_together(server, tmp_path, monkeypatch):
    person("mina")
    copy = tmp_path / "from-elsewhere.db"
    shutil.copyfile(backup.make_backup("manual"), copy)
    other = tmp_path / "other"
    monkeypatch.setattr(db, "DATA_DIR", other)
    monkeypatch.setattr(db, "DB_PATH", other / "dishstash.db")
    db.reset_connection()
    db.init()
    auth.create_user("chief", "long-enough", "Chief", is_admin=True)
    person("omar")
    backup.restore(copy)
    assert secrets_of("mina") == []


def test_what_is_there_already_gets_a_lasting_mark_once(server):
    marks = [r["uid"] for r in db.all_rows("SELECT uid FROM users")]
    person("one")
    db.init()
    after = [r["uid"] for r in db.all_rows("SELECT uid FROM users ORDER BY id")]
    assert after[: len(marks)] == marks and len(set(after)) == 2 and all(len(uid) == 24 for uid in after)


class Stopped(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 31, 2, 5, 7, 5)


def titled(title: str) -> None:
    db.execute("DELETE FROM recipes")
    db.execute("INSERT INTO recipes (owner_id, title, created_at, updated_at) VALUES (1, ?, ?, ?)", (title, db.now(), db.now()))


def title_in(path) -> str:
    copy = sqlite3.connect(path)
    try:
        return copy.execute("SELECT title FROM recipes").fetchone()[0]
    finally:
        copy.close()


def test_two_backups_and_two_restores_in_the_same_moment_are_all_kept(server, monkeypatch):
    monkeypatch.setattr(backup, "datetime", Stopped)
    monkeypatch.setattr(backup, "_last_moment", datetime.min)
    made = {}
    for title in ("A", "B", "C", "D"):
        titled(title)
        made[title] = backup.make_backup("manual")
    assert len({path.name for path in made.values()}) == 4 and [title_in(path) for path in made.values()] == ["A", "B", "C", "D"]
    titled("live")
    backup.restore(made["C"])
    backup.restore(made["D"])
    undo = [b["name"] for b in backup.list_backups() if b["kind"] == "before-restore"]
    assert [title_in(backup.backup_dir() / name) for name in undo] == ["C", "live"]  # newest first
    backup.restore(backup.backup_dir() / undo[1])
    assert db.one("SELECT title FROM recipes")["title"] == "live"
    uploads = {backup.save_upload(made[title]).name for title in ("A", "B")}
    assert len(uploads) == 2 and not list(backup.backup_dir().glob("*.part"))


def test_backups_asked_for_at_once_are_separate_files(server, monkeypatch):
    monkeypatch.setattr(backup, "datetime", Stopped)
    monkeypatch.setattr(backup, "_last_moment", datetime.min)

    def make(_):
        try:
            return backup.make_backup("manual").name
        finally:
            db.reset_connection()

    with ThreadPoolExecutor(4) as pool:
        assert len(set(pool.map(make, range(5)))) == 5


def test_old_and_new_names_are_kept_and_dropped_together(server, monkeypatch):
    folder = backup.backup_dir()
    source = backup.make_backup("auto")
    for name in ("dishstash-2026-12-28-0300-auto.db", "dishstash-2026-12-30-0300-auto.db", "dishstash-2026-12-30-030059-000001-auto.db", "dishstash-2026-12-29-0300-auto.db"):
        shutil.copyfile(source, folder / name)
    (folder / "dishstash-2026-12-30-03-auto.db").write_bytes(b"not one of ours")
    monkeypatch.setitem(backup.KEEP, "auto", 3)
    backup._prune()
    left = [b["name"] for b in backup.list_backups() if b["kind"] == "auto"]
    assert left == [source.name, "dishstash-2026-12-30-030059-000001-auto.db", "dishstash-2026-12-30-0300-auto.db"] or datetime.now() < datetime(2026, 12, 30)
    shown = {b["name"]: b["when"] for b in backup.list_backups()}
    assert shown["dishstash-2026-12-30-0300-auto.db"] == "2026-12-30 03:00" and shown["dishstash-2026-12-30-030059-000001-auto.db"] == "2026-12-30 03:00:59"
    assert backup.last_backup() == source.name


def test_in_cloud_storage_every_backup_is_its_own_too(server, monkeypatch):
    bucket = FakeBucket()
    monkeypatch.setattr(cloud.httpx, "Client", bucket)
    monkeypatch.setattr(backup, "datetime", Stopped)
    monkeypatch.setattr(backup, "_last_moment", datetime.min)
    cloud.save_config(cloud.Config("b2", "https://s3.us-west-004.backblazeb2.com", "dishstash-photos", "004keyid", "K004-secret-abcd", "us-west-004"))
    monkeypatch.setitem(backup.KEEP, "manual", 2)
    bucket.objects["/dishstash-photos/backups/dishstash-2026-12-31-0205-manual.db"] = b"an older one, of the same minute"
    made = []
    for title in ("A", "B"):
        titled(title)
        made.append(backup.make_backup("manual"))
    there = sorted(key.rsplit("/", 1)[1] for key in bucket.objects if "/backups/" in key)
    assert there == sorted(path.name for path in made)
    made[0].unlink()
    assert title_in(backup.local_copy(made[0].name)) == "A"


def test_the_grocery_lists_of_an_old_backup_are_tidied_at_once(server):
    db.execute("INSERT INTO grocery_lists (id, owner_id, name, created_at, updated_at) VALUES (1, 1, 'Home', '', '')")
    for name in ("برنج", "rice"):
        db.execute("INSERT INTO grocery_items (list_id, name, amount, recipe_title, created_at) VALUES (1, ?, '1 cup', 'Pilaf', ?)", (name, db.now()))
    copy = backup.make_backup("manual")
    without_uids(copy)
    backup.restore(copy)
    assert [tuple(r) for r in db.all_rows("SELECT name, amount, category FROM grocery_items")] == [("rice", "2 cups", "Pantry")]


# a restore that fails ------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("where", ["before", "while the server gets it", "just after"])
def test_a_restore_that_fails_changes_nothing(server, monkeypatch, where):
    person("stays")
    copy = backup.make_backup("manual")
    person("newer")
    settings.put("ai_gemini_key", "the server's own")
    db.execute("INSERT INTO sessions (token, user_id, created_at, last_seen) VALUES ('x', 1, ?, ?)", (db.now(), db.now()))
    init, broken = db.init, []

    def fails():
        if not broken:
            broken.append(1)
            if where == "while the server gets it":  # half of it is there
                db.execute("DELETE FROM users")
            raise sqlite3.OperationalError("disk I/O error")
        init()

    if where == "before":
        monkeypatch.setattr(backup, "_swap", lambda source: fails())
    else:
        monkeypatch.setattr(db, "init", fails)
    with pytest.raises((backup.ImportProblem, sqlite3.OperationalError)):
        backup.restore(copy)
    for name in ("stays", "newer"):
        assert secrets_of(name) == [marker.format(name) for marker in ALL]
    assert settings.get("ai_gemini_key") == "the server's own" and db.one("SELECT 1 FROM sessions WHERE token = 'x'")
    assert not list(backup.work_dir().iterdir())  # no copy with keys in it is left lying around


def test_after_a_failed_restore_a_new_try_works(server, monkeypatch):
    person("stays")
    copy = backup.make_backup("manual")
    person("newer")
    with monkeypatch.context() as broken:
        broken.setattr(backup, "_swap", lambda source: (_ for _ in ()).throw(backup.ImportProblem("no")))
        with pytest.raises(backup.ImportProblem):
            backup.restore(copy)
    backup.restore(copy)
    assert [r["username"] for r in db.all_rows("SELECT username FROM users ORDER BY id")] == ["boss", "stays"]


def test_the_files_of_older_versions_get_their_place_at_the_start(server):
    user = person("old")
    logins.path_for(user, "instagram").parent.rename(logins.folder() / str(user))
    stranger = logins.folder() / "999"
    stranger.mkdir()
    (stranger / "instagram_cookies.txt").write_text("nobody's")
    assert not logins.has(user, "instagram")
    logins.migrate()
    assert secrets_of("old")[-1] == "cookies of old" and not stranger.exists()
    logins.migrate()
    assert logins.has(user, "instagram") and oct(logins.path_for(user, "instagram").stat().st_mode & 0o777) == "0o600"


class Clock:
    """time.time() for logins, moved by hand."""

    def __init__(self, monkeypatch):
        self.now = 1_800_000_000.0
        monkeypatch.setattr(logins, "time", types.SimpleNamespace(time=lambda: self.now))

    def later(self, days: float) -> None:
        self.now += days * 86400


def test_sign_ins_nobody_has_an_account_for_go_after_two_weeks_whatever_is_restored_meanwhile(server, monkeypatch):
    clock = Clock(monkeypatch)
    copy = backup.make_backup("manual")
    place = logins.path_for(person("later"), "instagram").parent
    os.utime(place, (1, 1))
    backup.restore(copy)
    clock.later(13)
    backup._hourly()
    assert place.exists()  # the restore can still be undone
    stays = logins.path_for(person("stays"), "instagram")
    backup.restore(backup.make_backup("manual"))
    clock.later(2)
    logins.migrate()  # the server was started again
    backup._hourly()  # with the nightly backups off, as in all these tests
    assert not backup._automatic() and not backup.last_backup()
    assert not place.exists() and stays.read_text() == "cookies of stays"


def test_undoing_a_restore_in_time_begins_the_two_weeks_anew(server, monkeypatch):
    clock = Clock(monkeypatch)
    copy = backup.make_backup("manual")
    person("later")
    backup.restore(copy)
    clock.later(13)
    undo = next(b["name"] for b in backup.list_backups() if b["kind"] == "before-restore")
    backup.restore(backup.local_copy(undo))
    clock.later(30)
    logins.tidy()
    assert secrets_of("later")[-1] == "cookies of later"
    backup.restore(copy)
    clock.later(13)
    logins.tidy()
    backup.restore(backup.local_copy(undo))
    assert secrets_of("later")[-1] == "cookies of later"


def test_a_failed_restore_sets_nobodys_sign_ins_aside(server, monkeypatch):
    clock = Clock(monkeypatch)
    copy = backup.make_backup("manual")
    place = logins.path_for(person("later"), "instagram").parent
    with monkeypatch.context() as broken:
        broken.setattr(backup, "_swap", lambda source: (_ for _ in ()).throw(backup.ImportProblem("no")))
        with pytest.raises(backup.ImportProblem):
            backup.restore(copy)
    assert [file.name for file in place.iterdir()] == ["instagram_cookies.txt"]
    clock.later(30)
    logins.tidy()
    assert place.exists()


@pytest.mark.parametrize("fails", ["the swap", "writing the dates"])
def test_an_undo_that_fails_leaves_every_date_as_it_was(server, monkeypatch, fails):
    clock = Clock(monkeypatch)
    empty = backup.make_backup("manual")
    back = logins.path_for(person("back"), "instagram").parent
    full = backup.make_backup("manual")
    backup.restore(empty)
    since = (back / logins.ABSENT).read_text()
    stays = [logins.path_for(person(name), "instagram").parent for name in ("one", "two")]
    clock.later(13)
    note, noted = logins._note_absent, []

    def half_way(place, when):
        noted.append(place)
        if len(noted) == 2:
            (place / logins.ABSENT).write_text("")
            raise OSError("no space left")
        note(place, when)

    with monkeypatch.context() as broken:
        if fails == "the swap":
            broken.setattr(backup, "_swap", lambda source: (_ for _ in ()).throw(backup.ImportProblem("no")))
        else:
            broken.setattr(logins, "_note_absent", half_way)
        with pytest.raises((backup.ImportProblem, OSError)):
            backup.restore(full)
    assert (back / logins.ABSENT).read_text() == since and not any((place / logins.ABSENT).exists() for place in stays)
    with monkeypatch.context() as stopped:  # the server stops after the restore, before the date is taken off
        stopped.setattr(logins, "_absent_since", lambda place: 0.0)
        backup.restore(full)
    (back / logins.ABSENT).write_text(since)
    clock.later(2)
    backup._hourly()
    assert back.exists() and not (back / logins.ABSENT).exists()  # it's there again, so it stays


def test_a_date_goes_on_when_the_undo_failed(server, monkeypatch):
    clock = Clock(monkeypatch)
    empty = backup.make_backup("manual")
    place = logins.path_for(person("later"), "instagram").parent
    full = backup.make_backup("manual")
    backup.restore(empty)
    clock.later(13)
    with monkeypatch.context() as broken:
        broken.setattr(backup, "_swap", lambda source: (_ for _ in ()).throw(backup.ImportProblem("no")))
        with pytest.raises(backup.ImportProblem):
            backup.restore(full)
    clock.later(2)
    backup._hourly()
    assert not place.exists()


def test_what_1_34_set_aside_goes_by_the_time_it_gave_it(server, monkeypatch):
    clock = Clock(monkeypatch)
    for name, days in (("a" * 24, 15), ("b" * 24, 10)):
        place = logins.folder() / name
        place.mkdir()
        (place / "instagram_cookies.txt").write_text("x")
        os.utime(place, (clock.now - days * 86400,) * 2)
    logins.tidy()
    assert [place.name[0] for place in logins.folder().iterdir()] == ["b"]
    clock.later(5)
    logins.tidy()
    assert not list(logins.folder().iterdir())


# what others do meanwhile --------------------------------------------------------------------------------------------------

def recipe(title: str, user: int = 1) -> int:
    return store.insert_recipe(user, {"title": title, "ingredients": ["1 cup rice"], "steps": ["Boil."]})


def elsewhere(call, *what):
    """Like another request: in a thread with a connection of its own."""
    def run():
        try:
            return call(*what)
        finally:
            db.reset_connection()

    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(run).result(timeout=10)


def in_undo() -> set[str]:
    undo = sqlite3.connect(backup.local_copy(next(b["name"] for b in backup.list_backups() if b["kind"] == "before-restore")))
    titles = {row[0] for row in undo.execute("SELECT title FROM recipes")}
    undo.close()
    return titles


@pytest.mark.parametrize("fails", [False, True])
@pytest.mark.parametrize("moment", ["_current_secrets", "_copy", "_swap"])
def test_nothing_is_saved_in_between_and_lost(server, monkeypatch, moment, fails):
    """Whatever the server said was saved is in the undo copy and keeps its number, and the rest is told to try again."""
    empty = backup.make_backup("manual")
    before = recipe("Before")
    real, refused = getattr(backup, moment), []

    def with_others(*what, **how):
        for call in (lambda: recipe("Between"), lambda: db.one("SELECT 1")):
            with pytest.raises(db.Restored) as why:
                elsewhere(call)
            refused.append(str(why.value))
        done = real(*what, **how)
        if fails:
            raise backup.ImportProblem("no")
        return done

    if fails and moment == "_swap":
        real = lambda source: None
    monkeypatch.setattr(backup, moment, with_others)
    if fails:
        with pytest.raises(backup.ImportProblem):
            backup.restore(empty)
        assert [r["title"] for r in db.all_rows("SELECT title FROM recipes")] == ["Before"]
    else:
        backup.restore(empty)
        assert in_undo() == {"Before"} and not db.all_rows("SELECT 1 FROM recipes")
    assert len(refused) == 2 and "Try again" in refused[0]
    assert elsewhere(recipe, "After") > before


def test_a_save_that_is_going_on_is_finished_first(server):
    empty = backup.make_backup("manual")
    saving, go_on = threading.Event(), threading.Event()

    def slowly():
        with db.transaction():
            number = recipe("Slow")
            saving.set()
            assert go_on.wait(10)
            db.execute("UPDATE recipes SET title = 'Slow, all of it' WHERE id = ?", (number,))
            return number

    with ThreadPoolExecutor(max_workers=2) as pool:
        save = pool.submit(slowly)
        assert saving.wait(10)
        restore = pool.submit(backup.restore, empty)
        while db._alone is None:
            time.sleep(0.01)
        with pytest.raises(db.Restored):
            recipe("Too late")
        assert not restore.done()
        go_on.set()
        number = save.result(timeout=10)
        restore.result(timeout=20)
    assert in_undo() == {"Slow, all of it"} and recipe("After") > number


def test_a_save_that_takes_too_long_stops_the_restore_not_itself(server, monkeypatch):
    empty = backup.make_backup("manual")
    monkeypatch.setattr(db, "alone", partial(db.alone, 0.2))
    with ThreadPoolExecutor(max_workers=1) as pool, db.transaction():
        recipe("Slow")
        with pytest.raises(backup.ImportProblem, match="still saving something"):
            pool.submit(backup.restore, empty).result(timeout=20)
    assert elsewhere(recipe, "After") and len(db.all_rows("SELECT 1 FROM recipes")) == 2


def test_many_saving_at_once_while_backups_are_put_back(server):
    """Every number the server gave out is given out once, and is there or in the undo copy of the restore that took it."""
    empty, over, given = backup.make_backup("manual"), threading.Event(), []

    def keeps_saving():
        while not over.is_set():
            try:
                given.append(recipe("One of many"))
            except db.Restored:
                time.sleep(0.002)
        db.reset_connection()

    with ThreadPoolExecutor(max_workers=4) as pool:
        savers, undone = [pool.submit(keeps_saving) for _ in range(4)], []
        for _ in range(3):  # as many undo copies as are kept
            time.sleep(0.15)
            backup.restore(empty)
        over.set()
        for saver in savers:
            saver.result(timeout=20)
    for one in backup.list_backups():
        if one["kind"] == "before-restore":
            copy = sqlite3.connect(backup.local_copy(one["name"]))
            undone += [row[0] for row in copy.execute("SELECT id FROM recipes")]
            copy.close()
    left = [row["id"] for row in db.all_rows("SELECT id FROM recipes")]
    assert len(given) > 20 and len(set(given)) == len(given) and sorted(given) == sorted(undone + left)


def client_of(app_module, user: int) -> TestClient:
    return TestClient(app_module.app, headers={"Authorization": f"Bearer {auth.create_session(user)}"})


def test_two_people_on_their_phones_during_a_restore(server, app_module, monkeypatch):
    """One had begun saving before it, one begins during it. Neither is told it's saved when it isn't."""
    empty = backup.make_backup("manual")
    early, late = client_of(app_module, 1), client_of(app_module, 1)
    begun, swapping, go_on = threading.Event(), threading.Event(), threading.Event()
    swap, insert = backup._swap, store.insert_recipe

    def slow_swap(source):
        swapping.set()
        assert go_on.wait(10)
        swap(source)

    def slow_insert(user, what, *more):
        if what["title"] == "Early":
            begun.set()
            assert swapping.wait(10)
            time.sleep(0.05)
            try:
                return insert(user, what, *more)
            finally:
                go_on.set()
        return insert(user, what, *more)

    monkeypatch.setattr(backup, "_swap", slow_swap)
    monkeypatch.setattr(store, "insert_recipe", slow_insert)
    with ThreadPoolExecutor(max_workers=3) as pool:
        first = pool.submit(early.post, "/api/recipes", json={"title": "Early", "ingredients": ["1 egg"], "steps": []})
        assert begun.wait(10)
        restoring = pool.submit(backup.restore, empty)
        assert swapping.wait(10)
        second = pool.submit(late.post, "/api/recipes", json={"title": "Late", "ingredients": ["1 egg"], "steps": []})
        restoring.result(timeout=20)
        first, second = first.result(timeout=20), second.result(timeout=30)
    assert (first.status_code, first.headers["retry-after"]) == (503, "3") and "Try again" in first.json()["detail"]
    assert second.status_code == 401  # it waited, and everyone signs in again
    assert not db.all_rows("SELECT 1 FROM recipes") and not in_undo()
    assert client_of(app_module, 1).post("/api/recipes", json={"title": "After", "ingredients": ["1 egg"], "steps": []}).status_code == 200


def test_a_request_from_before_reads_nothing_of_the_new_database(server, app_module, monkeypatch):
    """Its person's number can be somebody else there."""
    empty = backup.make_backup("manual")
    phone, once = client_of(app_module, 1), []
    who = auth.user_from_request

    def then_restore(request):
        user = who(request)
        if user and not once:
            once.append(1)
            elsewhere(backup.restore, empty)
        return user

    monkeypatch.setattr(auth, "user_from_request", then_restore)
    assert phone.get("/api/recipes").status_code == 503
    assert phone.get("/api/recipes").status_code == 401


def test_the_one_who_restores_gets_an_answer(server, app_module):
    person("stays")
    boss = client_of(app_module, 1)
    name = boss.post("/api/backups").json()["backups"][0]["name"]
    recipe("Gone")
    assert boss.post(f"/api/backups/{name}/restore").json() == {"ok": True, "reconnect": []}
    assert boss.get("/api/recipes").status_code == 401 and not db.all_rows("SELECT 1 FROM recipes")


@pytest.mark.parametrize("way", ["picked", "a file"])
@pytest.mark.parametrize("first_fails", [False, True])
def test_a_second_restore_that_waited_for_the_first(server, app_module, monkeypatch, way, first_fails):
    """Whoever asked for it is signed out by the first, and what it would undo isn't what was on their screen."""
    empty = backup.make_backup("manual")
    recipe("Only in the second")
    full = backup.make_backup("manual")
    one, two = client_of(app_module, 1), client_of(app_module, 1)
    entered, queued = threading.Event(), threading.Event()
    restore, inner, swap = backup.restore, backup._restore, backup._swap

    def hold_the_first(path):
        if path.name == empty.name:
            entered.set()
            assert queued.wait(10)
        return inner(path)

    def tell_of_the_second(path):
        if path.name != empty.name:
            queued.set()
        return restore(path)

    def once(source):
        if first_fails and not source.execute("SELECT 1 FROM recipes").fetchone():
            raise backup.ImportProblem("no")
        swap(source)

    monkeypatch.setattr(backup, "_restore", hold_the_first)
    monkeypatch.setattr(backup, "restore", tell_of_the_second)
    monkeypatch.setattr(backup, "_swap", once)
    prior = {(path := backup.save_upload(full)): path.read_bytes() for _ in range(backup.KEEP["uploaded"])}
    link = two.post("/api/backups/upload").json()["url"]

    def second():
        if way == "picked":
            return two.post(f"/api/backups/{full.name}/restore")
        return two.post(link, files={"file": ("dishstash.db", full.read_bytes())}, headers={"accept": "application/json"})

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(one.post, f"/api/backups/{empty.name}/restore")
        assert entered.wait(10)
        then = pool.submit(second)
        first, then = first.result(timeout=20), then.result(timeout=20)
    titles = [r["title"] for r in db.all_rows("SELECT title FROM recipes")]
    kinds = [b["kind"] for b in backup.list_backups()]
    if first_fails:  # nothing changed, so the second is as good as before
        assert (first.status_code, then.status_code, titles) == (400, 200, ["Only in the second"])
        return
    assert (first.status_code, then.status_code, titles) == (200, 503, [])
    assert then.headers["retry-after"] and kinds.count("before-restore") == 1
    assert {path: path.read_bytes() for path in prior} == prior and kinds.count("uploaded") == len(prior)  # the refused one took no place
    assert client_of(app_module, 1).post(f"/api/backups/{full.name}/restore").status_code == 200  # signed in again
    assert [r["title"] for r in db.all_rows("SELECT title FROM recipes")] == ["Only in the second"]


def test_an_uploaded_backup_takes_a_place_once_it_is_restored(server, app_module, monkeypatch):
    source = backup.make_backup("manual")
    prior = [backup.save_upload(source) for _ in range(backup.KEEP["uploaded"])]

    def upload() -> tuple[int, dict]:
        boss = client_of(app_module, 1)
        said = boss.post(boss.post("/api/backups/upload").json()["url"], files={"file": ("snapshot.db", source.read_bytes())}, headers={"accept": "application/json"})
        return said.status_code, said.json()

    with monkeypatch.context() as broken:
        broken.setattr(backup, "_swap", lambda source: (_ for _ in ()).throw(backup.ImportProblem("no")))
        assert upload()[0] == 400
    now = {b["name"] for b in backup.list_backups() if b["kind"] in ("uploaded", "before-restore")}
    assert now == {path.name for path in prior} and not list(backup.work_dir().iterdir())
    assert upload() == (200, {"ok": True, "reconnect": [], "kept": True})
    names = [b["name"] for b in backup.list_backups() if b["kind"] == "uploaded"]
    assert len(names) == 3 and prior[0].name not in names and {prior[1].name, prior[2].name} < set(names)
    # restored, but there's no room for the file itself: that isn't a restore that failed
    recipe("Gone")
    with monkeypatch.context() as broken:
        broken.setattr(backup, "save_upload", lambda path: (_ for _ in ()).throw(OSError("no space left")))
        assert upload() == (200, {"ok": True, "reconnect": [], "kept": False})
    assert not db.all_rows("SELECT 1 FROM recipes")


@pytest.mark.parametrize("where", ["opening", "half way"])
def test_sign_ins_that_cant_be_tidied_dont_undo_a_restore(server, monkeypatch, where):
    empty = backup.make_backup("manual")
    for name in ("one", "two"):
        person(name)
    recipe("Before")
    late = db.belonging(lambda: recipe("Stale job"))
    swap, folder, swapped = backup._swap, logins.folder, []

    class Broken:
        def iterdir(self):
            yield next(folder().iterdir())
            raise OSError("the disk is gone")

    def unavailable():
        if not swapped:
            return folder()
        if where == "opening":
            raise OSError("the disk is gone")
        return Broken()

    with monkeypatch.context() as broken:
        broken.setattr(backup, "_swap", lambda source: (swap(source), swapped.append(1)))
        broken.setattr(logins, "folder", unavailable)
        backup.restore(empty)
    elsewhere(late)
    assert not db.all_rows("SELECT 1 FROM recipes")


def test_no_way_back(server, monkeypatch):
    """Restoring goes wrong half way, and so does putting back what was there. Then it doesn't say that nothing was changed."""
    empty = backup.make_backup("manual")
    recipe("Before")
    late = db.belonging(lambda: recipe("Stale job"))
    monkeypatch.setattr(backup, "time", types.SimpleNamespace(time=time.time, sleep=lambda s: None))
    with monkeypatch.context() as broken:
        broken.setattr(db, "init", lambda: (_ for _ in ()).throw(sqlite3.OperationalError("disk I/O error")))
        broken.setattr(db, "reset_connection", lambda: (_ for _ in ()).throw(sqlite3.OperationalError("disk I/O error")))
        with pytest.raises(backup.NoWayBack, match="Restart Dishstash"):
            backup.restore(empty)
    elsewhere(late)
    assert not db.one("SELECT 1 FROM recipes WHERE title = 'Stale job'") and in_undo() == {"Before"}


def test_a_backup_made_when_the_clock_was_put_back_isnt_the_one_to_go(server, monkeypatch):
    class Earlier(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2020, 1, 1, 12)

    made = [backup.make_backup("manual") for _ in range(backup.KEEP["manual"])]
    monkeypatch.setattr(backup, "datetime", Earlier)
    monkeypatch.setattr(backup, "_last_moment", datetime.min)
    new = backup.make_backup("manual")
    assert new.exists() and [path.exists() for path in made] == [False] + [True] * (len(made) - 1)


def test_what_was_being_written_when_the_server_stopped_goes_at_the_start(server):
    """A copy that isn't finished still has everyone's keys in it."""
    kept = backup.make_backup("manual")
    _, half = backup._reserve("auto")
    half.write_text("keys")
    before = backup.temp_file(".db")
    beside = kept.with_name(kept.name + "-wal")
    beside.write_text("")
    backup._after_a_stop()
    assert kept.exists() and not half.exists() and not before.exists() and not beside.exists()


class Waiting:
    """Work that waits until it's let go."""

    def __init__(self):
        self.jobs = []

    def submit(self, call, *what):
        self.jobs.append((call, what))

    def go(self):
        while self.jobs:
            call, what = self.jobs.pop(0)
            elsewhere(call, *what)


def test_work_in_the_background_ends_with_the_database_it_was_for(server, monkeypatch):
    queue, asked = Waiting(), []
    for where, line in ((nutrition, "_workers"), (moments, "_line"), (jobs, "_executor"), (cloud, "_mover")):
        monkeypatch.setattr(where, line, queue)
    monkeypatch.setattr(nutrition, "work_out", lambda *a: asked.append("nutrition"))
    monkeypatch.setattr(moments, "work_out", lambda *a: asked.append("moments"))
    monkeypatch.setattr(cloud, "upload", lambda *a: asked.append("cloud"))
    monkeypatch.setattr(jobs.pipeline, "import_text", lambda text: asked.append("import"))
    user = person("stays")
    number = store.insert_recipe(user, {"title": "Soup", "video": "a.mp4", "ingredients": ["1 onion"], "steps": ["Boil."]})
    copy = backup.make_backup("manual")
    quota.take_ai(user)
    nutrition.start(number, {"title": "Soup", "ingredients": [], "servings": None}, user, lambda: quota.give_back_ai(user))
    moments.start(number, user, lambda: quota.give_back_ai(user))
    jobs.start(user, "text", "text", "Soup")
    queue.submit(db.belonging(cloud._offload_quietly), "videos", "a.mp4", f"user:{user}")
    assert nutrition.status(number)["status"] == moments.status(number)["status"] == "working"
    backup.restore(copy)
    assert nutrition.status(number)["status"] == moments.status(number)["status"] == "idle"  # it can be asked for again
    queue.go()
    assert not asked and not db.all_rows("SELECT 1 FROM jobs WHERE status IN ('queued', 'working')")
    # what is asked for now is done
    moments.start(number, user)
    queue.go()
    assert asked == ["moments"]


@pytest.mark.parametrize("when", ["reading", "saved"])
def test_the_photo_and_video_of_an_import_stay_only_when_it_was_saved(server, monkeypatch, when):
    monkeypatch.setattr(jobs, "_executor", queue := Waiting())
    empty = backup.make_backup("manual")
    db.VIDEO_DIR.mkdir(parents=True, exist_ok=True)

    def read(text):
        (db.VIDEO_DIR / "new.mp4").write_bytes(b"x")
        if when == "reading":
            elsewhere(backup.restore, empty)
        return {"title": "Soup", "ingredients": ["1 onion"], "steps": ["Boil."], "video": "new.mp4", "image_url": "https://example.com/a.jpg"}

    def photo(*a, **b):
        (db.IMAGE_DIR / "new.jpg").write_bytes(b"x")
        return "new.jpg"

    monkeypatch.setattr(jobs.pipeline, "import_text", read)
    monkeypatch.setattr(jobs.images, "download", photo)
    monkeypatch.setattr(jobs, "_add_to_folder", lambda *a: when == "saved" and elsewhere(backup.restore, empty))
    jobs.start(1, "text", "text", "Soup")
    queue.go()
    there = when == "saved"  # then it's in the undo copy
    assert in_undo() == ({"Soup"} if there else set())
    assert ((db.VIDEO_DIR / "new.mp4").exists(), (db.IMAGE_DIR / "new.jpg").exists()) == (there, there)


def test_a_sign_in_renewed_during_a_restore_isnt_lost(server, monkeypatch):
    """OneDrive takes each one only once, so the new one has to be kept whatever the database is."""
    user, copy = person("stays"), None
    copy = backup.make_backup("manual")
    swap = backup._swap
    with ThreadPoolExecutor(max_workers=1) as pool:
        waits = []

        def meanwhile(source):
            waits.append(pool.submit(db.belonging(cloud.keep_token), f"user:{user}", "token of stays", "renewed"))
            time.sleep(0.05)
            swap(source)

        monkeypatch.setattr(backup, "_swap", meanwhile)
        backup.restore(copy)
        waits[0].result(timeout=10)
    assert "renewed" in secrets_of("stays")


# what goes by numbers ----------------------------------------------------------------------------------------------------

def test_no_number_is_given_out_twice(server):
    first = auth.create_user("one", "long-enough", "One")
    db.execute("DELETE FROM users WHERE id = ?", (first,))
    copy = backup.make_backup("manual")
    second = auth.create_user("two", "long-enough", "Two")
    assert second > first
    recipes = [store.insert_recipe(second, {"title": f"Dish {n}", "ingredients": ["1 egg"], "steps": []}) for n in range(3)]
    store.delete_recipe(recipes[-1])
    recipes.append(store.insert_recipe(second, {"title": "Next", "ingredients": [], "steps": []}))
    assert len(set(recipes)) == 4
    db.execute("DELETE FROM users WHERE id = ?", (second,))  # and what goes with an account counts too
    assert store.insert_recipe(1, {"title": "Mine", "ingredients": [], "steps": []}) > recipes[-1]
    backup.restore(copy)  # also not what was given out after the backup that is put back
    assert auth.create_user("three", "long-enough", "Three") > second
    assert store.insert_recipe(1, {"title": "Again", "ingredients": [], "steps": []}) > recipes[-1] + 1
    db.init()
    assert db.highest(db.conn())["users"] == second + 1


def test_a_recipe_being_saved_while_a_backup_is_put_back_goes_to_nobody(server, monkeypatch):
    copy = backup.make_backup("manual")
    user = auth.create_user("saver", "long-enough", "Saver")
    monkeypatch.setattr(jobs, "_executor", types.SimpleNamespace(submit=lambda *a: None))
    waits, works = (jobs.start(user, "text", "text", "Soup") for _ in range(2))
    read = []

    def slowly(text):
        read.append(text)
        backup.restore(copy)
        with db.transaction():  # the number is somebody else's in it
            db.execute("INSERT INTO users (id, username, display_name, password_hash, created_at) VALUES (?, 'other', 'Other', 'x', ?)", (user, db.now()))
        return {"title": "Soup", "ingredients": ["1 onion"], "steps": ["Boil."]}

    monkeypatch.setattr(jobs.pipeline, "import_text", slowly)
    jobs._work(works, user, "text", "Soup", None)
    jobs._work(waits, user, "text", "Soup", None)
    assert read == ["Soup"] and not db.all_rows("SELECT 1 FROM recipes")


def test_links_and_sign_ins_begun_before_a_restore_stop_working(server):
    copy = backup.make_backup("manual")
    user = auth.create_user("leaver", "long-enough", "Leaver")
    token = backup.make_link(user, "export")
    drives._pending["state"] = {"store": f"user:{user}"}
    backup.restore(copy)
    assert backup.use_link(token, "export") is None and not drives._pending


# which came after which ----------------------------------------------------------------------------------------------------

class Set(datetime):
    """A clock somebody can put back."""
    moment = datetime(2026, 12, 31, 12)

    @classmethod
    def now(cls, tz=None):
        return cls.moment


@pytest.fixture
def clock(monkeypatch):
    monkeypatch.setattr(backup, "datetime", Set)
    monkeypatch.setattr(Set, "moment", datetime(2026, 12, 31, 12))

    def restarted(hour: int) -> None:
        """The server is switched off and on again, and its clock says another time."""
        Set.moment = datetime(2026, 12, 31, hour)
        monkeypatch.setattr(backup, "_last_moment", datetime.min)
        backup._order_unsaved.clear()
        backup._after_a_stop()
    restarted(12)
    return restarted


def undone() -> list[str]:
    return [title_in(backup.local_copy(b["name"])) for b in backup.list_backups() if b["kind"] == "before-restore"]


def test_the_last_three_undo_copies_are_kept_when_the_clock_was_put_back_while_the_server_was_off(server, clock):
    titled("start")
    start = backup.make_backup("manual")
    for title, hour in (("A", 0), ("B", 0), ("C", 0), ("D", 11), ("E", 0), ("F", 9), ("G", 23), ("H", 3)):
        if hour:
            clock(hour)
        titled(title)
        backup.restore(start)
        wanted = "ABCDEFGH"[:"ABCDEFGH".index(title) + 1][::-1][:3]
        assert undone() == list(wanted), title
    # the names and the list still say what the clock said
    assert [b["when"] for b in backup.list_backups() if b["kind"] == "before-restore"] == ["2026-12-31 03:00:00", "2026-12-31 23:00:00", "2026-12-31 09:00:00"]


@pytest.mark.parametrize("kind", ["manual", "auto", "uploaded"])
def test_every_kind_goes_by_what_came_last(server, clock, monkeypatch, kind):
    monkeypatch.setitem(backup.KEEP, kind, 2)
    titled("start")
    source = backup.make_backup("before-restore")
    made = []
    for hour in (12, 12, 5, 4, 20, 1):
        clock(hour)
        made.append((backup.save_upload(source) if kind == "uploaded" else backup.make_backup(kind)).name)
        assert [b["name"] for b in backup.list_backups() if b["kind"] == kind] == made[::-1][:2]
    assert kind != "auto" or backup.last_backup() == made[-1]


def test_a_nightly_backup_is_made_by_the_clock_whatever_the_order(server, clock):
    clock(12)
    backup._back_up_tonight()
    backup._back_up_tonight()
    Set.moment = datetime(2026, 12, 30, 12)  # the clock was a day ahead
    backup._back_up_tonight()
    backup._back_up_tonight()
    assert [b["when"][:10] for b in backup.list_backups()] == ["2026-12-30", "2026-12-31"]


def test_names_from_before_there_were_numbers_come_first_and_by_their_time(server, clock):
    source, folder = backup.make_backup("manual"), backup.backup_dir()
    old = ["dishstash-2026-12-31-0900-auto.db", "dishstash-2026-12-31-100000-000001-auto.db", "dishstash-2026-12-31-1100-auto.db"]
    for name in old:
        shutil.copyfile(source, folder / name)
    (folder / backup.ORDER).unlink()
    clock(8)
    new = backup.make_backup("auto").name
    assert [b["name"] for b in backup.list_backups() if b["kind"] == "auto"] == [new, *old[::-1]]


@pytest.mark.parametrize("said", ["", "{", "[]", "null", '{"dishstash-x": 1}', '{"dishstash-2026-12-31-0900-auto.db": "a"}'])
def test_a_broken_order_goes_by_the_names_and_is_put_right(server, clock, said):
    first = backup.make_backup("manual").name
    (backup.backup_dir() / backup.ORDER).write_text(said)
    assert [b["name"] for b in backup.list_backups()] == [first]
    clock(7)
    second = backup.make_backup("manual").name
    clock(6)
    assert [b["name"] for b in backup.list_backups()] == [second, first]


def test_an_order_that_cant_be_saved_doesnt_stop_a_backup(server, clock, monkeypatch):
    first = backup.make_backup("manual").name
    monkeypatch.setattr(backup, "ORDER", "no/such/folder.json")
    Set.moment = datetime(2026, 12, 31, 2)
    second = backup.make_backup("manual").name
    assert [b["name"] for b in backup.list_backups()] == [second, first]
    monkeypatch.undo()


def test_in_the_cloud_too_the_last_ones_stay(server, clock, monkeypatch):
    bucket = FakeBucket()
    monkeypatch.setattr(cloud.httpx, "Client", bucket)
    cloud.save_config(cloud.Config("b2", "https://s3.us-west-004.backblazeb2.com", "dishstash-photos", "004keyid", "K004-secret-abcd", "us-west-004"))
    titled("start")
    start = backup.make_backup("manual")
    for title, hour in (("A", 0), ("B", 0), ("C", 0), ("D", 11), ("E", 0), ("F", 2)):
        if hour:
            clock(hour)
        titled(title)
        backup.restore(start)
    assert sum("before-restore" in key for key in bucket.objects) == 3
    for path in backup.backup_dir().glob("*before-restore.db"):
        path.unlink()  # and on the server they are gone
    assert undone() == ["F", "E", "D"]


def test_without_a_way_back_it_says_which_backup_to_restore(server, clock, monkeypatch):
    titled("start")
    start = backup.make_backup("manual")
    titled("mine")
    monkeypatch.setattr(backup, "_put_back", lambda copy: (_ for _ in ()).throw(backup.NoWayBack("no way back")))
    monkeypatch.setattr(db, "init", lambda *a: (_ for _ in ()).throw(sqlite3.OperationalError("disk I/O error")))
    with pytest.raises(backup.NoWayBack) as said:
        backup.restore(start)
    name = next(b["name"] for b in backup.list_backups() if b["kind"] == "before-restore")
    assert name in str(said.value) and title_in(backup.backup_dir() / name) == "mine"
