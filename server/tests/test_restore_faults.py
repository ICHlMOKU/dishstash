"""A restore in which one thing after the other goes wrong: every single time it touches the disk or the database, once by itself and
once with everything after it. Whatever that was, either all of it happened and it says so, or nothing did and it says that."""

import os
import resource
import shutil
import signal
import sqlite3
import tempfile
import time
import types
from pathlib import Path

import pytest

from app import backup, db, logins, push, settings, store
from tests.test_restore import elsewhere, person, recipe, server  # noqa: F401


class Faults:
    """Counts the calls that can fail and lets number [at] fail, or that one and all [lasting] ones after it."""

    def __init__(self, monkeypatch):
        self.count, self.at, self.lasting, self.hit, self.off = 0, 0, False, "", True
        for owner, names in ((Path, ("unlink", "write_text", "read_text", "iterdir", "glob", "mkdir", "replace", "stat", "chmod", "is_file", "is_dir")), (os, ("open",)),
                             (shutil, ("copyfile", "rmtree")), (tempfile, ("mkstemp",)), (sqlite3, ("connect",)), (db, ("one", "all_rows", "execute", "init", "conn", "highest"))):
            for name in names:
                monkeypatch.setattr(owner, name, self.around(getattr(owner, name), f"{getattr(owner, '__name__', owner)}.{name}"))

    def around(self, call, name):
        def maybe(*what, **how):
            if not self.off:
                self.count += 1
                if self.count == self.at or (self.lasting and self.at and self.count > self.at):
                    self.hit = self.hit or name
                    raise OSError(28, "No space left on device") if not name.startswith(("app.db", "sqlite3")) else sqlite3.OperationalError("disk I/O error")
            return call(*what, **how)

        return maybe


def everything() -> dict:
    """All a failed restore must leave alone."""
    tables = [r["name"] for r in db.all_rows("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name")]
    return {
        "database": {table: [tuple(row) for row in db.all_rows(f"SELECT * FROM {table}")] for table in tables if table != "sqlite_sequence"},
        "backups": {p.name: p.read_bytes() for p in backup.backup_dir().iterdir() if p.name != backup.ORDER},
        "sign-ins": {str(p.relative_to(logins.folder())): p.read_bytes() for p in logins.folder().rglob("*") if p.is_file()},
        "temporary": sorted(p.name for p in backup.work_dir().iterdir()),
    }


@pytest.fixture
def full(server, monkeypatch):  # noqa: F811
    """A server with as many of every kind of backup as are kept, and people who come and go."""
    monkeypatch.setattr(backup, "time", types.SimpleNamespace(time=time.time, monotonic=time.monotonic, sleep=lambda s: None))
    for watcher in ("remind_due", "ring_due"):  # these look at the database every minute, in a thread of their own
        monkeypatch.setattr(push, watcher, lambda: 0)
    gone = person("gone")
    first = backup.make_backup("manual")
    recipe("Only now")
    for name in ("new", "newer"):
        person(name)
    db.execute("DELETE FROM users WHERE id = ?", (gone,))  # by itself: its sign-in is still there, with a date
    logins.tidy()
    settings.put("ai_gemini_key", "the server's own")
    for _ in range(3):
        backup.save_upload(first)
        undo = first.with_name(backup._reserve("before-restore")[0].name)
        shutil.copyfile(first, undo)
        undo.with_suffix(".part").unlink()
    return first


@pytest.mark.parametrize("lasting", [False, True])
@pytest.mark.parametrize("way", ["picked", "a file"])
def test_whatever_goes_wrong_it_is_all_or_nothing(full, monkeypatch, tmp_path, way, lasting):
    keep = tmp_path.parent / f"{tmp_path.name}-keep"
    shutil.rmtree(keep, ignore_errors=True)
    db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    db.reset_connection()
    shutil.copytree(tmp_path, keep)
    faults = Faults(monkeypatch)
    said, points, at = [], set(), 0
    while True:
        at += 1
        faults.off = True
        db.reset_connection()
        for thing in tmp_path.iterdir():
            shutil.rmtree(thing) if thing.is_dir() else thing.unlink()
        shutil.copytree(keep, tmp_path, dirs_exist_ok=True)
        before, stale = everything(), db.belonging(lambda: recipe("From before"))
        upload = backup.work_dir() / "upload.db"
        shutil.copyfile(full, upload)
        faults.count, faults.at, faults.lasting, faults.hit, faults.off = 0, at, lasting, "", False
        try:
            if way == "picked":
                backup.restore(full)
            else:
                backup.restore(upload)
                backup.quietly(backup.save_upload, upload)
            outcome = "restored"
        except backup.NoWayBack:
            outcome = "no way back"
        except backup.ImportProblem:
            outcome = "nothing changed"
        finally:
            faults.off = True
        db.reset_connection()
        upload.unlink(missing_ok=True)
        where = f"call {at}, {faults.hit}, {outcome}"
        if not faults.hit:
            break
        points.add(faults.hit)
        said.append(outcome)
        until = time.monotonic() + 5
        while db._busy and time.monotonic() < until:  # another thread of the server looking something up just now
            time.sleep(0.01)
        assert db._alone is None and not db._busy, where
        after = everything()
        if outcome == "nothing changed":
            if lasting:  # nothing could be cleared up either
                after.pop("temporary"), before.pop("temporary")
                after["backups"] = {name: what for name, what in after["backups"].items() if name in before["backups"]}
                after["sign-ins"] = {name: what for name, what in after["sign-ins"].items() if name in before["sign-ins"]}
            assert after == before, where
            elsewhere(stale)  # it goes on: it's still the same database
            assert db.one("SELECT 1 FROM recipes WHERE title = 'From before'"), where
        else:
            elsewhere(stale)
            assert not db.one("SELECT 1 FROM recipes WHERE title = 'From before'"), where
        if outcome == "restored":
            assert [r["username"] for r in db.all_rows("SELECT username FROM users ORDER BY id")] == ["boss", "gone"], where
            assert not db.all_rows("SELECT 1 FROM recipes") and settings.get("ai_gemini_key") == "the server's own", where
        for name, what in after["backups"].items():  # nothing is among them that isn't whole
            if name.endswith(".db"):
                backup.check_database(backup.backup_dir() / name)
        # an hour later, with all well again
        backup._after_a_stop()
        logins.tidy()
        kinds = [backup._kind(p.name) for p in backup.backup_dir().iterdir() if p.name != backup.ORDER]
        assert None not in kinds, (where, [p.name for p in backup.backup_dir().iterdir() if p.name != backup.ORDER])
        dated = {p.parent.name for p in logins.folder().rglob(logins.ABSENT)}
        assert not dated & {r["uid"] for r in db.all_rows("SELECT uid FROM users")}, where
    assert outcome == "restored" and {"restored", "nothing changed"} <= set(said) and len(points) > 12
    # and when nothing goes wrong, there are as many of each kind as are kept
    kinds = [backup._kind(p.name) for p in backup.backup_dir().iterdir() if p.name != backup.ORDER]
    assert (kinds.count("before-restore"), kinds.count("uploaded")) == (3, 3)


def in_a_child(run) -> int:
    """[run] in a process of its own, with nothing of SQLite's open on either side. How it ended."""
    db.reset_connection()
    child = os.fork()
    if not child:
        try:
            run()
            os._exit(0)
        except backup.ImportProblem:
            os._exit(3)
        except BaseException:
            os._exit(4)
    return child


def is_whole() -> str:
    """Which of the two databases it is now, all of it."""
    db.reset_connection()
    db.init()
    assert db.one("PRAGMA integrity_check")[0] == "ok"
    people = {r["username"] for r in db.all_rows("SELECT username FROM users")}
    titles = db.one("SELECT COUNT(*) AS n FROM recipes")["n"]
    assert settings.get("ai_gemini_key") == "the server's own"
    assert (people, titles) in (({"boss", "new", "newer"}, 41), ({"boss", "gone"}, 0)), (people, titles)
    return "new" if titles else "old"


@pytest.mark.skipif(not hasattr(os, "fork"), reason="needs fork")
def test_the_server_stops_at_any_moment(full, tmp_path):
    for n in range(40):
        recipe(f"More {n}")
    db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    db.reset_connection()
    keep = tmp_path.parent / f"{tmp_path.name}-stops"
    shutil.copytree(tmp_path, keep)
    began = time.monotonic()
    os.waitpid(in_a_child(lambda: backup.restore(full)), 0)
    whole = time.monotonic() - began
    seen = set()
    for step in range(60):
        shutil.rmtree(tmp_path)
        shutil.copytree(keep, tmp_path)
        child = in_a_child(lambda: backup.restore(full))
        time.sleep(whole * 1.1 * step / 60)
        os.kill(child, signal.SIGKILL)
        os.waitpid(child, 0)
        seen.add(is_whole())
        backup._after_a_stop()
        logins.tidy()
        assert not list(backup.work_dir().iterdir()) and {backup._kind(p.name) for p in backup.backup_dir().iterdir() if p.name != backup.ORDER} == {"manual", "uploaded", "before-restore"}
        for left in backup.backup_dir().glob("*.db"):
            backup.check_database(left)
    assert seen == {"old", "new"}


@pytest.mark.skipif(not hasattr(os, "fork"), reason="needs fork")
def test_the_disk_is_full_at_any_moment(full, tmp_path):
    """For real: no file can grow past a size, whoever writes it."""
    for n in range(40):
        store.insert_recipe(1, {"title": f"More {n}", "ingredients": ["1 egg"], "steps": ["x" * 20_000]})
    db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    db.reset_connection()
    keep = tmp_path.parent / f"{tmp_path.name}-full"
    shutil.copytree(tmp_path, keep)
    size, ends = db.DB_PATH.stat().st_size, set()

    def restore(most: int):
        signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
        resource.setrlimit(resource.RLIMIT_FSIZE, (most, resource.RLIM_INFINITY))
        backup.restore(full)

    for step in range(26):
        shutil.rmtree(tmp_path)
        shutil.copytree(keep, tmp_path)
        end = os.waitstatus_to_exitcode(os.waitpid(in_a_child(lambda: restore(int(size * 1.3 * step / 25))), 0)[1])
        assert end in (0, 3), (step, end)
        assert is_whole() == ("old" if end == 0 else "new"), (step, end)
        ends.add(end)
    assert ends == {0, 3}
