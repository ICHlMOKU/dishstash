"""Backups.

1. A person's own recipes as one file (export), and that file loaded back (import) on this server or another.
   The file is a zip: export.json (recipes, folders, grocery lists, app settings) plus each recipe's photo and,
   when asked for, its video. Importing never duplicates: a recipe already there (same link, or the same title
   and ingredients) is skipped.
2. The server's database, copied every night after 3 am (server time) and on demand, the last 7 nightly copies
   kept in data/backups and, when cloud storage is connected, in the bucket too, so a dead disk doesn't take
   everything. The admin can restore any copy; the database as it was is copied first. Photos and videos are
   files, not part of these copies: keep the data folder on a disk that is backed up, or in cloud storage.
"""

from __future__ import annotations

import json
import logging
import os
import re
import secrets
import shutil
import sqlite3
import tempfile
import threading
import time
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

from . import categories, cloud, db, diets, images, limits, other_apps, pantry, quota, settings, store, videos

log = logging.getLogger("dishstash.backup")

FORMAT = "dishstash-export"
KEEP = {"auto": 7, "manual": 5, "before-restore": 3, "uploaded": 3}
NAME = re.compile(r"^dishstash-(\d{4}-\d{2}-\d{2})-(\d{4})-(auto|manual|before-restore|uploaded)\.db$")
NIGHTLY_HOUR = 3


def backup_dir() -> Path:
    folder = db.DATA_DIR / "backups"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def work_dir() -> Path:
    folder = db.DATA_DIR / "tmp"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


# --- one-time links, for downloads and uploads done in the phone's browser ----------------------------------------

_links: dict[str, dict] = {}
_links_lock = threading.Lock()


def make_link(user_id: int, purpose: str, data: dict | None = None, minutes: int = 15) -> str:
    token = secrets.token_urlsafe(24)
    with _links_lock:
        now = time.time()
        for old in [t for t, v in _links.items() if v["expires"] < now]:
            _links.pop(old, None)
        _links[token] = {"user_id": user_id, "purpose": purpose, "data": data or {}, "expires": now + minutes * 60}
    return token


def use_link(token: str, purpose: str, once: bool = False) -> dict | None:
    with _links_lock:
        link = _links.get(token)
        if link is None or link["purpose"] != purpose or link["expires"] < time.time():
            return None
        if once:
            _links.pop(token, None)
        return link


# --- a person's recipes as one file ------------------------------------------------------------------------------

def _json(raw, default):
    try:
        return json.loads(raw) if raw else default
    except ValueError:
        return default


def _put_file(archive: zipfile.ZipFile, kind: str, name: str | None) -> str | None:
    """Add a recipe's photo or video (from the server or the cloud). Its path inside the zip, or None."""
    if not name or "/" in name or ".." in name:
        return None
    local = (db.IMAGE_DIR if kind == "images" else db.VIDEO_DIR) / name
    inside = f"{kind}/{name}"
    if local.is_file():
        archive.write(local, inside)
        return inside
    tmp = work_dir() / f"export-{secrets.token_hex(6)}-{name}"
    try:
        if cloud.fetch_to(kind, name, tmp):
            archive.write(tmp, inside)
            return inside
    except cloud.CloudError as exc:
        log.warning("Export: couldn't fetch %s from the cloud: %s", name, exc)
    finally:
        tmp.unlink(missing_ok=True)
    return None


def export(user_id: int, with_videos: bool) -> tuple[Path, dict]:
    """Write the zip; returns its path and a count of what's in it."""
    person = db.one("SELECT username, display_name FROM users WHERE id = ?", (user_id,))
    rows = db.all_rows("SELECT * FROM recipes WHERE owner_id = ? ORDER BY id", (user_id,))
    path = work_dir() / f"export-{secrets.token_hex(8)}.zip"
    try:
        return _write_export(path, user_id, person, rows, with_videos)
    except Exception:
        path.unlink(missing_ok=True)  # no half-written file left behind
        raise


def _write_export(path: Path, user_id: int, person, rows, with_videos: bool) -> tuple[Path, dict]:
    recipes, index_of = [], {}
    counts = {"recipes": 0, "photos": 0, "videos": 0, "folders": 0, "lists": 0}
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_STORED) as archive:
        for row in rows:
            index_of[row["id"]] = len(recipes)
            photo = _put_file(archive, "images", row["image"])
            video = _put_file(archive, "videos", row["video"]) if with_videos else None
            counts["photos"] += bool(photo)
            counts["videos"] += bool(video)
            recipes.append({
                "title": row["title"], "description": row["description"], "source_url": row["source_url"],
                "source_kind": row["source_kind"],
                "category": row["category"], "category_from": row["category_from"],
                "diets": diets.valid(row["diets"]), "diets_from": row["diets_from"],
                "diets_ai": _json(row["diets_ai"], None), "author": row["author"], "servings": row["servings"],
                "yields_text": row["yields_text"], "prep_minutes": row["prep_minutes"],
                "cook_minutes": row["cook_minutes"], "total_minutes": row["total_minutes"],
                "ingredients": _json(row["ingredients"], []), "steps": _json(row["steps"], []),
                "nutrition": _json(row["nutrition"], {}), "nutrition_estimate": _json(row["nutrition_estimate"], None),
                "notes": row["notes"], "created_at": row["created_at"], "image": photo, "video": video,
                "mine": {
                    **{k: v for k, v in store.my_marks(row["id"], user_id).items() if k in ("favourite", "my_note")},
                    "cooked_at": [r["cooked_at"] for r in db.all_rows(
                        "SELECT cooked_at FROM recipe_cooked WHERE user_id = ? AND recipe_id = ? ORDER BY id", (user_id, row["id"]))],
                },
            })
        folders = []
        for folder in db.all_rows("SELECT id, name FROM folders WHERE owner_id = ? ORDER BY id", (user_id,)):
            members = [r["recipe_id"] for r in db.all_rows("SELECT recipe_id FROM folder_recipes WHERE folder_id = ?", (folder["id"],))]
            folders.append({"name": folder["name"], "recipes": [index_of[r] for r in members if r in index_of]})
        lists = []
        for grocery in db.all_rows("SELECT id, name FROM grocery_lists WHERE owner_id = ? ORDER BY id", (user_id,)):
            items = db.all_rows("SELECT name, amount, category, checked, recipe_title FROM grocery_items WHERE list_id = ? ORDER BY id",
                                (grocery["id"],))
            lists.append({"name": grocery["name"], "items": [dict(item) for item in items]})
        settings_rows = db.all_rows("SELECT key, value FROM user_settings WHERE user_id = ? AND key LIKE 'app:%'", (user_id,))
        data = {
            "format": FORMAT, "version": 1, "exported_at": db.now(),
            "from": person["display_name"] if person else "",
            "recipes": recipes, "folders": folders, "lists": lists,
            "settings": {r["key"][4:]: r["value"] for r in settings_rows},
        }
        counts.update(recipes=len(recipes), folders=len(folders), lists=len(lists))
        archive.writestr("export.json", json.dumps(data, ensure_ascii=False, indent=1), compress_type=zipfile.ZIP_DEFLATED)
    log.info("Exported %s recipes, %s photos, %s videos, %s folders and %s grocery lists for %s (%s)",
             counts["recipes"], counts["photos"], counts["videos"], counts["folders"], counts["lists"],
             person["display_name"] if person else user_id, cloud._gb(path.stat().st_size))
    return path, counts


class ImportProblem(Exception):
    pass


MAX_LIST_BYTES = 50 * 1024 * 1024  # the recipe list itself
MAX_PHOTO_BYTES = 25 * 1024 * 1024
MAX_VIDEO_BYTES = 200 * 1024 * 1024


def _copy_at_most(archive: zipfile.ZipFile, name: str, target: Path, size: int) -> None:
    """Unpack one file, never writing more than the size its entry declares."""
    written = 0
    with archive.open(name) as source, target.open("wb") as out:
        while chunk := source.read(1024 * 1024):
            written += len(chunk)
            if written > size:
                raise ImportProblem("That file looks damaged (a video is bigger than it says).")
            out.write(chunk)


NOT_KNOWN = "That file isn't one Dishstash can read. It reads what Dishstash, Paprika, Mealie and Tandoor export (.zip or .paprikarecipes)."


def _import_other(user_id: int, app: str, found) -> dict:
    """Recipes from another recipe app: its categories become folders, and nothing that is already here doubles up."""
    have = db.all_rows("SELECT title, source_url, ingredients FROM recipes WHERE owner_id = ?", (user_id,))
    links = {r["source_url"] for r in have if r["source_url"]}
    words = {(r["title"], r["ingredients"]) for r in have}
    result = {"from": app, "recipes": 0, "skipped": 0, "photos": 0, "unreadable": 0, "videos": 0, "videos_skipped": 0, "folders": 0, "lists": 0}
    folders: dict[str, int] = {r["name"].lower(): r["id"] for r in db.all_rows("SELECT id, name FROM folders WHERE owner_id = ?", (user_id,))}
    for item in found:
        if item is None:
            result["unreadable"] += 1
            continue
        recipe, picture = item
        values = store.recipe_values(recipe)
        # two recipes of one file can come from one page, so among themselves only the same words count
        if (values["source_url"] and values["source_url"] in links) or (values["title"], values["ingredients"]) in words:
            result["skipped"] += 1
            continue
        words.add((values["title"], values["ingredients"]))
        photo = images.save_bytes(picture) if picture else None
        result["photos"] += bool(photo)
        recipe_id = store.insert_recipe(user_id, {key: value for key, value in recipe.items() if key not in ("folders", "mine")}, photo)
        result["recipes"] += 1
        if (recipe.get("mine") or {}).get("favourite"):
            db.execute("INSERT INTO recipe_marks (user_id, recipe_id, favourite, note) VALUES (?, ?, 1, '')", (user_id, recipe_id))
        for name in dict.fromkeys(name[:80] for name in recipe.get("folders") or []):
            if name.lower() not in folders:
                folders[name.lower()] = db.execute("INSERT INTO folders (owner_id, name, created_at) VALUES (?, ?, ?)", (user_id, name, db.now())).lastrowid
                result["folders"] += 1
            db.execute("INSERT OR IGNORE INTO folder_recipes (folder_id, recipe_id, added_by, added_at) VALUES (?, ?, ?, ?)",
                       (folders[name.lower()], recipe_id, user_id, db.now()))
    if not result["recipes"] and not result["skipped"]:
        raise ImportProblem(f"No recipe in that {app} file could be read.")
    person = db.one("SELECT display_name FROM users WHERE id = ?", (user_id,))
    log.info("Imported from %s for %s: %s recipes (%s already there, %s couldn't be read), %s photos, %s new folders", app,
             person["display_name"] if person else user_id, result["recipes"], result["skipped"], result["unreadable"], result["photos"], result["folders"])
    return result


def import_file(user_id: int, path: Path) -> dict:
    """Load an export into this person's account, Dishstash's own or another app's. Returns what was added and skipped."""
    if path.stat().st_size <= other_apps.MOST_TEXT:
        with path.open("rb") as opened:
            alone = opened.read(2) == b"\x1f\x8b"
        if alone:
            return _import_other(user_id, *other_apps.single(path.read_bytes()))
    try:
        archive = zipfile.ZipFile(path)
    except zipfile.BadZipFile as exc:
        raise ImportProblem(NOT_KNOWN) from exc
    with archive:
        entries = {info.filename: info for info in archive.infolist()}
        for info in entries.values():
            # a few bytes that unpack into gigabytes: refused before anything is unpacked
            if info.file_size > 50 * limits.MB and info.compress_size and info.file_size / info.compress_size > 200:
                raise ImportProblem("That file looks damaged (it unpacks to far more than its size).")
        listing = entries.get("export.json")
        if listing is None:
            other = other_apps.read(archive)
            if other is None:
                raise ImportProblem(NOT_KNOWN)
            return _import_other(user_id, *other)
        if listing.file_size > MAX_LIST_BYTES:
            raise ImportProblem("That zip isn't a Dishstash export: it has no recipe list in it.")
        video_bytes = sum(i.file_size for n, i in entries.items() if n.startswith("videos/") and i.file_size <= MAX_VIDEO_BYTES)
        if video_bytes + limits.SPARE > limits.free_bytes():
            raise ImportProblem("The server doesn't have room for the videos in that file. Import it without videos, "
                                "or free some space first.")
        room = quota.storage_room(user_id)
        try:
            data = json.loads(archive.read("export.json"))
        except (KeyError, ValueError) as exc:
            raise ImportProblem("That zip isn't a Dishstash export: it has no recipe list in it.") from exc
        if not isinstance(data, dict) or data.get("format") != FORMAT:
            raise ImportProblem("That zip isn't a Dishstash export.")
        names = set(archive.namelist())
        have = db.all_rows("SELECT id, title, source_url, ingredients FROM recipes WHERE owner_id = ?", (user_id,))
        by_link = {r["source_url"]: r["id"] for r in have if r["source_url"]}
        by_text = {(r["title"], r["ingredients"]): r["id"] for r in have}
        result = {"recipes": 0, "skipped": 0, "photos": 0, "videos": 0, "videos_skipped": 0, "folders": 0, "lists": 0}
        id_of: dict[int, int] = {}
        for index, recipe in enumerate(data.get("recipes") or []):
            if not isinstance(recipe, dict):
                continue
            values = store.recipe_values(recipe)
            same = by_link.get(values["source_url"]) if values["source_url"] else None
            same = same or by_text.get((values["title"], values["ingredients"]))
            if same:
                id_of[index] = same
                result["skipped"] += 1
                continue
            photo = None
            if recipe.get("image") in names and entries[recipe["image"]].file_size <= MAX_PHOTO_BYTES:
                photo = images.save_bytes(archive.read(recipe["image"]))
                result["photos"] += bool(photo)
            video = None
            if recipe.get("video") in names:
                size = entries[recipe["video"]].file_size
                if size > MAX_VIDEO_BYTES or (room is not None and size > room):
                    result["videos_skipped"] += 1
                else:
                    with archive.open(recipe["video"]) as source:
                        kind = videos.kind_of(source.read(64))
                    if kind is None:  # not a video, whatever its name says: never saved
                        result["videos_skipped"] += 1
                        log.warning("Import: left out %s, which isn't a video", recipe["video"][:80])
                    else:
                        video = f"{secrets.token_hex(12)}{kind}"
                        target_path = db.VIDEO_DIR / video
                        try:
                            _copy_at_most(archive, recipe["video"], target_path, size)
                        except Exception:
                            target_path.unlink(missing_ok=True)  # no half-written files left behind
                            raise
                        if room is not None:
                            room -= size
                        result["videos"] += 1
            recipe_id = store.insert_recipe(user_id, {**recipe, "video": video}, photo)
            estimate = recipe.get("nutrition_estimate")
            if isinstance(estimate, dict):
                db.execute("UPDATE recipes SET nutrition_estimate = ? WHERE id = ?", (json.dumps(estimate), recipe_id))
                diets.refresh(recipe_id)
            mine = recipe.get("mine")
            if isinstance(mine, dict):
                note = str(mine.get("my_note") or "")[:4000]
                if mine.get("favourite") is True or note:
                    db.execute("INSERT INTO recipe_marks (user_id, recipe_id, favourite, note) VALUES (?, ?, ?, ?)",
                               (user_id, recipe_id, int(mine.get("favourite") is True), note))
                times = mine.get("cooked_at") if isinstance(mine.get("cooked_at"), list) else []
                for when in times[:1000]:
                    db.execute("INSERT INTO recipe_cooked (user_id, recipe_id, cooked_at) VALUES (?, ?, ?)",
                               (user_id, recipe_id, str(when)[:20]))
            id_of[index] = recipe_id
            by_link[values["source_url"]] = recipe_id
            by_text[(values["title"], values["ingredients"])] = recipe_id
            result["recipes"] += 1
        for folder in data.get("folders") or []:
            name = str(folder.get("name") or "").strip()[:80] if isinstance(folder, dict) else ""
            if not name:
                continue
            row = db.one("SELECT id FROM folders WHERE owner_id = ? AND name = ?", (user_id, name))
            if row is None:
                folder_id = db.execute("INSERT INTO folders (owner_id, name, created_at) VALUES (?, ?, ?)",
                                       (user_id, name, db.now())).lastrowid
                result["folders"] += 1
            else:
                folder_id = row["id"]
            for index in folder.get("recipes") or []:
                if isinstance(index, int) and index in id_of:
                    db.execute("INSERT OR IGNORE INTO folder_recipes (folder_id, recipe_id, added_by, added_at) VALUES (?, ?, ?, ?)",
                               (folder_id, id_of[index], user_id, db.now()))
        for grocery in data.get("lists") or []:
            name = str(grocery.get("name") or "").strip()[:80] if isinstance(grocery, dict) else ""
            if not name:
                continue
            row = db.one("SELECT id FROM grocery_lists WHERE owner_id = ? AND name = ?", (user_id, name))
            stamp = db.now()
            if row is None:
                list_id = db.execute("INSERT INTO grocery_lists (owner_id, name, created_at, updated_at) VALUES (?, ?, ?, ?)",
                                     (user_id, name, stamp, stamp)).lastrowid
                result["lists"] += 1
            else:
                list_id = row["id"]
            there = {(r["name"], r["amount"]) for r in db.all_rows("SELECT name, amount FROM grocery_items WHERE list_id = ?", (list_id,))}
            for item in grocery.get("items") or []:
                if not isinstance(item, dict) or not str(item.get("name") or "").strip():
                    continue
                key = (str(item["name"])[:200], str(item.get("amount") or "")[:60])
                if key in there:
                    continue
                there.add(key)
                db.execute(
                    "INSERT INTO grocery_items (list_id, name, amount, category, checked, recipe_title, added_by, created_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (list_id, key[0], key[1], str(item.get("category") or "Other")[:40], 1 if item.get("checked") else 0,
                     str(item.get("recipe_title") or "")[:300], user_id, stamp),
                )
        units = (data.get("settings") or {}).get("units") if isinstance(data.get("settings"), dict) else None
        if units in ("asWritten", "metric", "us"):
            db.execute("INSERT INTO user_settings (user_id, key, value) VALUES (?, 'app:units', ?) "
                       "ON CONFLICT(user_id, key) DO UPDATE SET value = excluded.value", (user_id, units))
        always = _json((data.get("settings") or {}).get("pantry"), None) if isinstance(data.get("settings"), dict) else None
        if isinstance(always, list):
            pantry.put(user_id, always)
    person = db.one("SELECT display_name FROM users WHERE id = ?", (user_id,))
    log.info("Imported for %s: %s recipes (%s already there), %s photos, %s videos (%s left out, storage full), "
             "%s new folders, %s new grocery lists", person["display_name"] if person else user_id, result["recipes"],
             result["skipped"], result["photos"], result["videos"], result["videos_skipped"], result["folders"], result["lists"])
    return result


# --- the server's database --------------------------------------------------------------------------------------

_backup_lock = threading.Lock()


def _stamp() -> str:
    return datetime.now().strftime("%Y-%m-%d-%H%M")


# Never in a backup: anything that would let someone holding the file sign in or spend money as you.
# (Password hashes stay: without them nobody could sign in after a restore, and they can't be turned back
# into passwords.) Social sign-ins are files outside the database, so they aren't in backups either.
SECRET_SETTINGS = ("ai_ollama_key", "ai_gemini_key", "ai_openai_key", "ai_claude_key", "cloud_secret", "cloud_token",
                   "media_secret", "push_key", "oauth_gdrive_secret", "oauth_dropbox_secret", "oauth_onedrive_secret")
SECRET_PATTERN = "ai_%_key"
# a person's own AI keys and the sign-in to their own Google Drive, Dropbox or OneDrive
OWN_SECRETS = "(key LIKE 'ai_%_key' OR key = 'cloud:token')"


def _scrub(connection: sqlite3.Connection) -> None:
    connection.execute("DELETE FROM sessions")
    connection.execute(f"DELETE FROM settings WHERE key IN ({','.join('?' * len(SECRET_SETTINGS))}) OR key LIKE ?",
                       (*SECRET_SETTINGS, SECRET_PATTERN))
    tables = {r[0] for r in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    if "user_settings" in tables:
        connection.execute(f"DELETE FROM user_settings WHERE {OWN_SECRETS}")
    for table in {"push_timers", "push_evenings"} & tables:
        connection.execute(f"DELETE FROM {table}")  # browsers' message addresses
    connection.commit()
    connection.execute("VACUUM")  # rewrites the file, so nothing deleted is left in it


def _current_secrets() -> dict:
    rows = db.all_rows(f"SELECT key, value FROM settings WHERE key IN ({','.join('?' * len(SECRET_SETTINGS))}) OR key LIKE ?",
                       (*SECRET_SETTINGS, SECRET_PATTERN))
    own = db.all_rows(f"SELECT user_id, key, value FROM user_settings WHERE {OWN_SECRETS}")
    return {"settings": [(r["key"], r["value"]) for r in rows], "own": [(r["user_id"], r["key"], r["value"]) for r in own]}


def make_backup(kind: str = "manual") -> Path:
    """A consistent copy of the database, taken while the server keeps running, without any secrets."""
    with _backup_lock:
        path = backup_dir() / f"dishstash-{_stamp()}-{kind}.db"
        tmp = path.with_suffix(".part")
        target = sqlite3.connect(tmp)
        try:
            db.conn().backup(target)
            _scrub(target)
        finally:
            target.close()
        tmp.chmod(0o600)
        tmp.replace(path)
        _prune()
    log.info("Backed up the database (%s, %s)", path.name, cloud._gb(path.stat().st_size))
    _to_cloud(path)
    return path


def _prune() -> None:
    for kind, keep in KEEP.items():
        copies = sorted((p for p in backup_dir().glob("dishstash-*.db") if (m := NAME.match(p.name)) and m.group(3) == kind),
                        key=lambda p: p.name, reverse=True)
        for old in copies[keep:]:
            old.unlink(missing_ok=True)


def _to_cloud(path: Path) -> None:
    cfg = cloud.config()
    if not cfg.complete:
        return
    try:
        size = path.stat().st_size
        if cloud.used_bytes() + size > cloud.limit_bytes():
            log.warning("Backup %s stays on the server only: cloud storage is full", path.name)
            return
        cloud.upload(cfg, f"backups/{path.name}", path)
        kept = cloud.list_keys(cfg, "backups/")
        for kind, keep in KEEP.items():
            copies = sorted((k for k, _ in kept if (m := NAME.match(k.removeprefix("backups/"))) and m.group(3) == kind), reverse=True)
            for old in copies[keep:]:
                cloud.remove_object(cfg, old)
        kept = cloud.list_keys(cfg, "backups/")
        settings.put("cloud_backup_bytes", str(sum(size for _, size in kept)))
        log.info("Copied backup %s to cloud storage", path.name)
    except cloud.CloudError as exc:
        log.warning("Couldn't copy backup %s to cloud storage: %s", path.name, exc)


def list_backups() -> list[dict]:
    found: dict[str, dict] = {}
    for path in backup_dir().glob("dishstash-*.db"):
        match = NAME.match(path.name)
        if match:
            found[path.name] = {"name": path.name, "size": path.stat().st_size, "kind": match.group(3),
                                "on_server": True, "in_cloud": False}
    cfg = cloud.config()
    if cfg.complete:
        try:
            for key, size in cloud.list_keys(cfg, "backups/"):
                name = key.removeprefix("backups/")
                match = NAME.match(name)
                if match:
                    entry = found.setdefault(name, {"name": name, "size": size, "kind": match.group(3), "on_server": False})
                    entry["in_cloud"] = True
        except cloud.CloudError as exc:
            log.warning("Couldn't list the backups in cloud storage: %s", exc)
    for entry in found.values():
        match = NAME.match(entry["name"])
        day, clock = match.group(1), match.group(2)
        entry["when"] = f"{day} {clock[:2]}:{clock[2:]}"
    return sorted(found.values(), key=lambda e: e["name"][10:26], reverse=True)


def local_copy(name: str) -> Path:
    """The backup on the server's disk, fetched from the cloud first when it is only there."""
    if not NAME.match(name):
        raise ImportProblem("There's no backup with that name.")
    path = backup_dir() / name
    if not path.is_file():
        try:
            cloud.download(cloud.config(), f"backups/{name}", path)
        except cloud.CloudError as exc:
            raise ImportProblem(f"Couldn't fetch that backup from cloud storage: {exc}") from exc
    return path


def check_database(path: Path) -> None:
    try:
        check = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            ok = check.execute("PRAGMA integrity_check").fetchone()[0]
            tables = {r[0] for r in check.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        finally:
            check.close()
    except sqlite3.DatabaseError as exc:
        raise ImportProblem("That file isn't a Dishstash backup (it isn't a database).") from exc
    if ok != "ok":
        raise ImportProblem("That backup is damaged and can't be restored.")
    if not {"users", "recipes", "settings"} <= tables:
        raise ImportProblem("That database isn't a Dishstash backup.")


def restore(path: Path) -> None:
    """Put a backup in place of the current database. The current one is backed up first. Everyone is signed
    out, and the keys this server has now (AI keys, the cloud storage secret) are kept, since backups have none."""
    check_database(path)
    keep = _current_secrets()
    make_backup("before-restore")
    with _backup_lock:
        source = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            source.backup(db.conn())
        finally:
            source.close()
    db.init()  # brings an older backup up to date with this version
    db.execute("DELETE FROM sessions")  # nobody stays signed in from before (or from the backup's time)
    for key, value in keep["settings"]:
        if not settings.get(key):
            settings.put(key, value)
    for user_id, key, value in keep["own"]:
        if db.one("SELECT 1 FROM users WHERE id = ?", (user_id,)):
            db.execute("INSERT INTO user_settings (user_id, key, value) VALUES (?, ?, ?) "
                       "ON CONFLICT(user_id, key) DO UPDATE SET value = excluded.value "
                       "WHERE user_settings.value = ''", (user_id, key, value))
    log.warning("Restored the database from %s; everyone signs in again", path.name)
    categories.start()  # a backup from before categories has none


def save_upload(path: Path) -> Path:
    check_database(path)
    target = backup_dir() / f"dishstash-{_stamp()}-uploaded.db"
    shutil.copyfile(path, target)
    _prune()
    return target


def last_backup() -> str:
    names = sorted((p.name for p in backup_dir().glob("dishstash-*-auto.db")), reverse=True)
    return names[0] if names else ""


def _nightly() -> None:
    while True:
        try:
            now = datetime.now()
            today = f"dishstash-{now:%Y-%m-%d}-"
            if now.hour >= NIGHTLY_HOUR and not any(p.name.startswith(today) and p.name.endswith("-auto.db")
                                                    for p in backup_dir().glob("dishstash-*.db")):
                make_backup("auto")
        except Exception:  # a failed night is logged and tried again next hour
            log.exception("The nightly backup failed")
        finally:
            db.reset_connection()
        time.sleep(3600 - datetime.now().minute * 60 if datetime.now().minute else 3600)


def start_nightly() -> None:
    if os.environ.get("DISHSTASH_AUTO_BACKUP", "true").lower() in ("0", "false", "no", "off"):
        return
    threading.Thread(target=_nightly, daemon=True, name="nightly-backup").start()


def next_backup() -> str:
    now = datetime.now()
    upcoming = now.replace(hour=NIGHTLY_HOUR, minute=0, second=0, microsecond=0)
    if now >= upcoming:
        upcoming += timedelta(days=1)
    return upcoming.strftime("%Y-%m-%d %H:%M")


def cleanup_temp() -> None:
    for path in work_dir().glob("*"):
        try:
            if time.time() - path.stat().st_mtime > 3600:
                path.unlink()
        except OSError:
            pass


def temp_file(suffix: str) -> Path:
    handle, name = tempfile.mkstemp(dir=work_dir(), suffix=suffix)
    os.close(handle)
    return Path(name)
