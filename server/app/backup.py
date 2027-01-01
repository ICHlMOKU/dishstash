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
import zlib
from datetime import datetime, timedelta
from pathlib import Path

from . import at_home, categories, cloud, db, diets, drives, eating, images, limits, logins, media, nutrition, other_apps, pantry, quota, settings, shopping, store, videos

log = logging.getLogger("dishstash.backup")

FORMAT = "dishstash-export"
KEEP = {"auto": 7, "manual": 5, "before-restore": 3, "uploaded": 3}
# the moment it was made, to the millionth of a second, so no two have the same name (until 1.32: to the minute)
NAME = re.compile(r"^dishstash-(\d{4}-\d{2}-\d{2})-(\d{4})(?:(\d{2})-(\d{6}))?-(auto|manual|before-restore|uploaded)\.db\Z")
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
MOST_LINKS = 1000


def make_link(user_id: int, purpose: str, data: dict | None = None, minutes: int = 15) -> str:
    token = secrets.token_urlsafe(24)
    with _links_lock:
        now = time.time()
        for old in [t for t, v in _links.items() if v["expires"] < now] + list(_links)[:max(0, len(_links) - MOST_LINKS)]:
            _forget_link(old)
        _links[token] = {"user_id": user_id, "purpose": purpose, "data": data or {}, "expires": now + minutes * 60, "lock": threading.Lock()}
    return token


def _forget_link(token: str) -> None:
    link = _links.pop(token, None)
    if link and link.get("file"):
        quietly(link["file"].unlink, missing_ok=True)


def _forget_links() -> None:
    with _links_lock:
        for token in list(_links):
            _forget_link(token)


def quietly(clear_up, *what, **how) -> None:
    """For clearing up after something that is done, or that failed for another reason: it can't change how that went."""
    try:
        clear_up(*what, **how)
    except Exception:
        log.exception("Something couldn't be cleared up; it's tried again later")


# what goes by the numbers or the keys of the database that was here
db.on_replaced(_forget_links)
db.on_replaced(drives.forget_pending)
db.on_replaced(media.forget_secret)


def exported(token: str) -> Path | None:
    """The file of an export link, written at the first ask. Browsers ask again: to look first, to download in parts,
    or after the connection dropped, so it stays until the link runs out."""
    link = use_link(token, "export")
    if link is None:
        return None
    with link["lock"]:
        if not (link.get("file") and link["file"].is_file()):
            link["file"], _ = export(link["user_id"], bool(link["data"].get("videos")))
            link["expires"] = time.time() + EXPORT_KEPT
    return link["file"]


EXPORT_KEPT = 60 * 60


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
                    # the same times with the stars and the photo of each; "cooked_at" stays for older versions
                    "cooks": [{"at": r["cooked_at"], "stars": r["stars"], "photo": _put_file(archive, "images", r["photo"])} for r in db.all_rows(
                        "SELECT cooked_at, stars, photo FROM recipe_cooked WHERE user_id = ? AND recipe_id = ? ORDER BY id", (user_id, row["id"]))],
                },
            })
        folders = []
        for folder in db.all_rows("SELECT id, name FROM folders WHERE owner_id = ? ORDER BY id", (user_id,)):
            members = [r["recipe_id"] for r in db.all_rows("SELECT recipe_id FROM folder_recipes WHERE folder_id = ?", (folder["id"],))]
            folders.append({"name": folder["name"], "recipes": [index_of[r] for r in members if r in index_of]})
        lists = []
        for grocery in db.all_rows("SELECT id, name FROM grocery_lists WHERE owner_id = ? ORDER BY id", (user_id,)):
            items = db.all_rows("SELECT name, amount, category, checked, recipe_title, recipes FROM grocery_items WHERE list_id = ? ORDER BY id",
                                (grocery["id"],))
            # which dishes each is for, by name: a recipe has another number on another server
            lists.append({"name": grocery["name"], "items": [
                {**{k: item[k] for k in ("name", "amount", "category", "checked", "recipe_title")},
                 "dishes": [dish["title"] for dish in shopping.dishes_of({**dict(item), "recipe_id": None})]} for item in items]})
        settings_rows = db.all_rows("SELECT key, value FROM user_settings WHERE user_id = ? AND key LIKE 'app:%'", (user_id,))
        data = {
            "format": FORMAT, "version": 1, "exported_at": db.now(),
            "from": person["display_name"] if person else "",
            "recipes": recipes, "folders": folders, "lists": lists,
            "settings": {r["key"][4:]: r["value"] for r in settings_rows}, "food": at_home.of(user_id),
        }
        counts.update(recipes=len(recipes), folders=len(folders), lists=len(lists))
        archive.writestr("export.json", json.dumps(data, ensure_ascii=False, indent=1), compress_type=zipfile.ZIP_DEFLATED)
    log.info("Exported %s recipes, %s photos, %s videos, %s folders and %s grocery lists for %s (%s)",
             counts["recipes"], counts["photos"], counts["videos"], counts["folders"], counts["lists"],
             person["display_name"] if person else user_id, cloud._gb(path.stat().st_size))
    return path, counts


class ImportProblem(Exception):
    pass


class _Added:
    """The photos and videos an import saved. When it can't be finished they go again, and no recipe of it stays."""

    def __init__(self):
        self.files: list[Path] = []

    def __enter__(self):
        return self

    def photo(self, data: bytes | None) -> str | None:
        name = images.save_bytes(data) if data else None
        if name:
            self.files.append(db.IMAGE_DIR / name)
        return name

    def __exit__(self, kind, *_):
        if kind is not None:
            for file in self.files:
                file.unlink(missing_ok=True)


def _cooks(archive, entries: dict, budget, added: _Added, mine, result: dict) -> list[tuple[str, int | None, str | None]]:
    """The times somebody cooked a recipe, as an export has them: when, the stars, and their own photo."""
    if not isinstance(mine, dict):
        return []
    told = _list(mine.get("cooks")) or [{"at": when} for when in _list(mine.get("cooked_at"))]
    found = []
    for cook in told[:1000]:
        when = str(cook.get("at")) if isinstance(cook, dict) else ""
        if not re.match(r"\d{4}-\d\d-\d\dT\d\d:\d\d", when):
            continue
        stars = cook.get("stars")
        file = entries.get(cook.get("photo")) if isinstance(cook.get("photo"), str) else None
        photo = None
        if file and file.file_size <= MAX_PHOTO_BYTES:
            budget.take(file.file_size)
            try:
                photo = added.photo(_read_at_most(archive, file.filename, MAX_PHOTO_BYTES))
            except (zipfile.BadZipFile, zlib.error, NotImplementedError):
                log.warning("Import: the photo %s is damaged and was left out", file.filename[:80])
            result["photos"] += bool(photo)
        found.append((when[:20], stars if type(stars) is int and 1 <= stars <= 5 else None, photo))
    return found


MAX_LIST_BYTES = 50 * 1024 * 1024  # the recipe list itself
MAX_PHOTO_BYTES = 25 * 1024 * 1024
MAX_VIDEO_BYTES = 200 * 1024 * 1024


def _read_at_most(archive: zipfile.ZipFile, name: str, most: int) -> bytes:
    with archive.open(name) as source:
        data = source.read(most + 1)
    if len(data) > most:
        raise ImportProblem("That file looks damaged (part of it is bigger than it says).")
    return data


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
    with _Added() as added:
        return _add_other(user_id, app, found, added)


def _add_other(user_id: int, app: str, found, added: _Added) -> dict:
    have = db.all_rows("SELECT title, source_url, ingredients FROM recipes WHERE owner_id = ?", (user_id,))
    links = {r["source_url"] for r in have if r["source_url"]}
    words = {(r["title"], r["ingredients"]) for r in have}
    result = {"from": app, "recipes": 0, "skipped": 0, "photos": 0, "unreadable": 0, "videos": 0, "videos_skipped": 0, "folders": 0, "lists": 0}
    folders: dict[str, int] = {r["name"].lower(): r["id"] for r in db.all_rows("SELECT id, name FROM folders WHERE owner_id = ?", (user_id,))}
    ready = []
    for item in found:
        if item is None:
            result["unreadable"] += 1
            continue
        recipe, picture = store.storable(item[0]), item[1]
        values = store.recipe_values(recipe)
        # two recipes of one file can come from one page, so among themselves only the same words count
        if (values["source_url"] and values["source_url"] in links) or (values["title"], values["ingredients"]) in words:
            result["skipped"] += 1
            continue
        words.add((values["title"], values["ingredients"]))
        photo = added.photo(picture)
        result["photos"] += bool(photo)
        ready.append((recipe, photo))
    if not ready and not result["skipped"]:
        raise ImportProblem(f"No recipe in that {app} file could be read.")
    with db.transaction():  # all of them, or none
        for recipe, photo in ready:
            recipe_id = store.insert_recipe(user_id, {key: value for key, value in recipe.items() if key not in ("folders", "mine")}, photo)
            result["recipes"] += 1
            if (recipe.get("mine") or {}).get("favourite"):
                db.execute("INSERT INTO recipe_marks (user_id, recipe_id, favourite, note) VALUES (?, ?, 1, '')", (user_id, recipe_id))
            for name in dict.fromkeys(name[:80] for name in recipe.get("folders") or []):
                if name.lower() not in folders:
                    folders[name.lower()] = db.execute(f"INSERT INTO folders (id, owner_id, name, created_at) VALUES ({db.next_id('folders')}, ?, ?, ?)", (user_id, name, db.now())).lastrowid
                    result["folders"] += 1
                db.execute("INSERT OR IGNORE INTO folder_recipes (folder_id, recipe_id, added_by, added_at) VALUES (?, ?, ?, ?)",
                           (folders[name.lower()], recipe_id, user_id, db.now()))
    person = db.one("SELECT display_name FROM users WHERE id = ?", (user_id,))
    log.info("Imported from %s for %s: %s recipes (%s already there, %s couldn't be read), %s photos, %s new folders", app,
             person["display_name"] if person else user_id, result["recipes"], result["skipped"], result["unreadable"], result["photos"], result["folders"])
    return result


TOO_MUCH = "That file looks damaged (it unpacks to far more than its size)."
NO_ROOM = "The server doesn't have room for the videos in that file. Import it without videos, or free some space first."


def import_file(user_id: int, path: Path) -> dict:
    """Load an export into this person's account, Dishstash's own or another app's. Returns what was added and skipped."""
    try:
        return _import_file(user_id, path)
    except ImportProblem:
        raise
    except other_apps.TooMuch as exc:
        raise ImportProblem(TOO_MUCH) from exc
    except Exception as exc:  # such a file can come from anywhere, and be wrong in any way
        log.exception("Importing a recipe file stopped")
        raise ImportProblem("Something in that file can't be read, so nothing was added. The server's log says more.") from exc


def _list(value) -> list:
    return value if isinstance(value, list) else []


def _import_file(user_id: int, path: Path) -> dict:
    if path.stat().st_size <= other_apps.MOST_TEXT:
        with path.open("rb") as opened:
            alone = opened.read(2) == b"\x1f\x8b"
        if alone:
            return _import_other(user_id, *other_apps.single(path.read_bytes()))
    try:
        archive = zipfile.ZipFile(path)
    except zipfile.BadZipFile as exc:
        raise ImportProblem(NOT_KNOWN) from exc
    with archive, _Added() as added:
        entries = {info.filename: info for info in archive.infolist()}
        for info in entries.values():
            if info.flag_bits & 1:
                raise ImportProblem("That zip has a password. Export your recipes again without one.")
            # a few bytes that unpack into gigabytes: refused before anything is unpacked
            if info.file_size > 5 * limits.MB and info.compress_size and info.file_size / info.compress_size > 200:
                raise ImportProblem(TOO_MUCH)
        listing = entries.get("export.json")
        if listing is None:
            other = other_apps.read(archive, path.stat().st_size)
            if other is None:
                raise ImportProblem(NOT_KNOWN)
            return _import_other(user_id, *other)
        if listing.file_size > MAX_LIST_BYTES:
            raise ImportProblem("That zip isn't a Dishstash export: it has no recipe list in it.")
        video_bytes = sum(i.file_size for n, i in entries.items() if n.startswith("videos/") and i.file_size <= MAX_VIDEO_BYTES)
        if video_bytes + limits.SPARE > limits.free_bytes(db.VIDEO_DIR):
            raise ImportProblem(NO_ROOM)
        budget = other_apps.Budget(path.stat().st_size, 3)  # photos and videos don't get smaller in a zip
        room = quota.storage_room(user_id)
        try:
            data = json.loads(_read_at_most(archive, "export.json", MAX_LIST_BYTES))
        except (KeyError, ValueError, zipfile.BadZipFile) as exc:
            raise ImportProblem("That zip isn't a Dishstash export: it has no recipe list in it.") from exc
        if not isinstance(data, dict) or data.get("format") != FORMAT:
            raise ImportProblem("That zip isn't a Dishstash export.")
        data = store.storable(data)
        have = db.all_rows("SELECT id, title, source_url, ingredients FROM recipes WHERE owner_id = ?", (user_id,))
        by_link = {r["source_url"]: r["id"] for r in have if r["source_url"]}
        by_text = {(r["title"], r["ingredients"]): r["id"] for r in have}
        result = {"recipes": 0, "skipped": 0, "photos": 0, "videos": 0, "videos_skipped": 0, "folders": 0, "lists": 0}
        id_of: dict[int, int] = {}
        ready = []
        for index, recipe in enumerate(_list(data.get("recipes"))):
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
            image, film = (entries.get(name) if isinstance(name, str) else None for name in (recipe.get("image"), recipe.get("video")))
            if image and image.file_size <= MAX_PHOTO_BYTES:
                budget.take(image.file_size)
                try:
                    photo = added.photo(_read_at_most(archive, image.filename, MAX_PHOTO_BYTES))
                except (zipfile.BadZipFile, zlib.error, NotImplementedError):  # one damaged photo doesn't cost the rest
                    log.warning("Import: the photo %s is damaged and was left out", image.filename[:80])
                result["photos"] += bool(photo)
            video = None
            if film:
                size = film.file_size
                if size > MAX_VIDEO_BYTES or (room is not None and size > room):
                    result["videos_skipped"] += 1
                else:
                    with archive.open(film) as source:
                        kind = videos.kind_of(source.read(64))
                    if kind is None:  # not a video, whatever its name says: never saved
                        result["videos_skipped"] += 1
                        log.warning("Import: left out %s, which isn't a video", film.filename[:80])
                    else:
                        budget.take(size)
                        if size + limits.SPARE > limits.free_bytes(db.VIDEO_DIR):  # one video can be in the list more than once
                            raise ImportProblem(NO_ROOM)
                        video = f"{secrets.token_hex(12)}{kind}"
                        target_path = db.VIDEO_DIR / video
                        added.files.append(target_path)
                        _copy_at_most(archive, film.filename, target_path, size)
                        if room is not None:
                            room -= size
                        result["videos"] += 1
            # its number comes when it is added; until then the same recipe further on refers to it as -1 - index
            id_of[index] = by_link[values["source_url"]] = by_text[(values["title"], values["ingredients"])] = -1 - index
            ready.append((index, {**recipe, "video": video}, photo, _cooks(archive, entries, budget, added, recipe.get("mine"), result)))
        with db.transaction():  # everything in the file, or nothing
            for index, recipe, photo, cooks in ready:
                recipe_id = store.insert_recipe(user_id, recipe, photo)
                estimate = nutrition.from_file(recipe.get("nutrition_estimate"))
                if estimate:
                    db.execute("UPDATE recipes SET nutrition_estimate = ? WHERE id = ?", (json.dumps(estimate), recipe_id))
                    diets.refresh(recipe_id)
                mine = recipe.get("mine")
                if isinstance(mine, dict):
                    note = str(mine.get("my_note") or "")[:4000]
                    if mine.get("favourite") is True or note:
                        db.execute("INSERT INTO recipe_marks (user_id, recipe_id, favourite, note) VALUES (?, ?, ?, ?)",
                                   (user_id, recipe_id, int(mine.get("favourite") is True), note))
                for when, stars, own in cooks:
                    db.execute("INSERT INTO recipe_cooked (user_id, recipe_id, cooked_at, stars, photo) VALUES (?, ?, ?, ?, ?)",
                               (user_id, recipe_id, when, stars, own))
                    if own:
                        cloud.queue("images", own, user_id)
                id_of[index] = recipe_id
                result["recipes"] += 1
            id_of = {index: found if found > 0 else id_of[-1 - found] for index, found in id_of.items()}
            for folder in _list(data.get("folders")):
                name = str(folder.get("name") or "").strip()[:80] if isinstance(folder, dict) else ""
                if not name:
                    continue
                row = db.one("SELECT id FROM folders WHERE owner_id = ? AND name = ?", (user_id, name))
                if row is None:
                    folder_id = db.execute(f"INSERT INTO folders (id, owner_id, name, created_at) VALUES ({db.next_id('folders')}, ?, ?, ?)",
                                           (user_id, name, db.now())).lastrowid
                    result["folders"] += 1
                else:
                    folder_id = row["id"]
                for index in _list(folder.get("recipes")):
                    if isinstance(index, int) and index in id_of:
                        db.execute("INSERT OR IGNORE INTO folder_recipes (folder_id, recipe_id, added_by, added_at) VALUES (?, ?, ?, ?)",
                                   (folder_id, id_of[index], user_id, db.now()))
            for grocery in _list(data.get("lists")):
                name = str(grocery.get("name") or "").strip()[:80] if isinstance(grocery, dict) else ""
                if not name:
                    continue
                row = db.one("SELECT id FROM grocery_lists WHERE owner_id = ? AND name = ?", (user_id, name))
                stamp = db.now()
                if row is None:
                    list_id = db.execute(f"INSERT INTO grocery_lists (id, owner_id, name, created_at, updated_at) VALUES ({db.next_id('grocery_lists')}, ?, ?, ?, ?)",
                                         (user_id, name, stamp, stamp)).lastrowid
                    result["lists"] += 1
                else:
                    list_id = row["id"]
                there = {(r["name"], r["amount"]) for r in db.all_rows("SELECT name, amount FROM grocery_items WHERE list_id = ?", (list_id,))}
                for item in _list(grocery.get("items")):
                    if not isinstance(item, dict) or not str(item.get("name") or "").strip():
                        continue
                    key = (str(item["name"])[:200], str(item.get("amount") or "")[:60])
                    if key in there:
                        continue
                    there.add(key)
                    db.execute(
                        "INSERT INTO grocery_items (id, list_id, name, amount, category, checked, recipe_title, recipes, added_by, created_at) "
                        f"VALUES ({db.next_id('grocery_items')}, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (list_id, key[0], key[1], str(item.get("category") or "Other")[:40], 1 if item.get("checked") else 0,
                         str(item.get("recipe_title") or "")[:300],
                         json.dumps([{"id": None, "title": dish[:300]} for dish in _list(item.get("dishes")) if isinstance(dish, str) and dish][:2000], ensure_ascii=False),
                         user_id, stamp),
                    )
            units = (data.get("settings") or {}).get("units") if isinstance(data.get("settings"), dict) else None
            if units in ("asWritten", "metric", "us"):
                db.execute("INSERT INTO user_settings (user_id, key, value) VALUES (?, 'app:units', ?) "
                           "ON CONFLICT(user_id, key) DO UPDATE SET value = excluded.value", (user_id, units))
            always = data["settings"].get("pantry") if isinstance(data.get("settings"), dict) else None
            always = _list(_json(always, None)) if isinstance(always, str) else []
            aim = _json(data["settings"].get("day_target"), None) if isinstance(data.get("settings"), dict) and isinstance(data["settings"].get("day_target"), str) else None
            if isinstance(aim, dict):
                eating.set_target(user_id, {name: aim.get(name) for name in eating.TARGETS if type(aim.get(name)) is int and 0 < aim[name] <= 10000})
            food = [item for item in _list(data.get("food")) if isinstance(item, dict)]
            if food:  # what is here already stays, with its own day
                at_home.put(user_id, [*store.storable(food[:at_home.MOST]), *at_home.of(user_id)])
            if always:
                pantry.put(user_id, [food for food in store.storable(always) if isinstance(food, str)])
    person = db.one("SELECT display_name FROM users WHERE id = ?", (user_id,))
    log.info("Imported for %s: %s recipes (%s already there), %s photos, %s videos (%s left out, storage full), "
             "%s new folders, %s new grocery lists", person["display_name"] if person else user_id, result["recipes"],
             result["skipped"], result["photos"], result["videos"], result["videos_skipped"], result["folders"], result["lists"])
    return result


# --- the server's database --------------------------------------------------------------------------------------

_backup_lock = threading.Lock()
_names_lock = threading.Lock()
_restore_lock = threading.Lock()  # one restore at a time: each has its own undo copy


_last_moment = datetime.min


def _reserve(kind: str) -> tuple[Path, Path]:
    """A name no other backup has, with the time on the clock in it, and the file beside it to write in first."""
    global _last_moment
    with _names_lock:
        moment = datetime.now()
        while True:
            path = backup_dir() / f"dishstash-{moment:%Y-%m-%d-%H%M%S-%f}-{kind}.db"
            tmp = path.with_suffix(".part")
            if moment != _last_moment and not path.exists():
                try:
                    os.close(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
                except FileExistsError:
                    pass
                else:
                    _last_moment = moment
                    try:
                        _is_next(path.name)
                    except BaseException:
                        clear_up(tmp)
                        raise
                    return path, tmp
            moment += timedelta(microseconds=1)


def _kind(name: str) -> str | None:
    match = NAME.match(name)
    return match.group(5) if match else None


def _made(name: str) -> tuple:
    """What a backup's name says of when it was made: before 1.33 only the minute."""
    match = NAME.match(name)
    return (match.group(1), match.group(2), match.group(3) or "", match.group(4) or "") if match else ("",)


# Which backup came after which. The time in a name doesn't tell: the clock can have been put back, also while the server was
# off (31 Dec: five restores, and the newest undo copy was the last on the list and the next to go). So each gets a number
# above all others when it's made, in a file beside them.
ORDER = "order.json"
_order_unsaved: dict[str, dict[str, int]] = {}  # what couldn't be written, by the file it belongs in


def _order() -> dict[str, int]:
    file = backup_dir() / ORDER
    try:
        said = json.loads(file.read_text(encoding="utf-8"))
        known = {name: number for name, number in said.items() if isinstance(number, int) and NAME.match(name)}
    except (OSError, ValueError, AttributeError):
        known = {}
    return {**known, **_order_unsaved.get(str(file), {})}


def _is_next(name: str) -> None:
    """[name] is the newest from now on, also of those from before there were numbers, which go by the time in their names."""
    here = [p.name for p in backup_dir().glob("dishstash-*.db") if _kind(p.name)]
    known = _order()
    if set(here) - set(known):
        known = {old: number for number, old in enumerate(reversed(newest_first({*here, *known})), 1)}
    known[name] = max(known.values(), default=0) + 1
    known = dict(sorted(known.items(), key=lambda entry: entry[1])[-1000:])
    file = backup_dir() / ORDER
    tmp = file.with_suffix(".tmp")
    try:
        with tmp.open("w", encoding="utf-8") as out:
            json.dump(known, out)
            out.flush()
            os.fsync(out.fileno())
        tmp.replace(file)
        _order_unsaved.pop(str(file), None)
    except OSError:
        log.exception("The order of the backups couldn't be saved; it's tried again with the next one")
        _order_unsaved[str(file)] = known


def newest_first(names) -> list[str]:
    """By when they were made. One without a number (a copy in the cloud from another server, or from before there were numbers)
    comes after the last numbered one that its name says is older."""
    known = _order()

    def place(name: str) -> tuple:
        if name in known:
            return known[name], 0, _made(name)
        return max((number for other, number in known.items() if _made(other) <= _made(name)), default=0), 1, _made(name)

    return sorted(names, key=place, reverse=True)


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
    people = db.all_rows("SELECT id, uid, username, password_hash, display_name FROM users")
    return {"settings": [(r["key"], r["value"]) for r in rows], "own": [(r["user_id"], r["key"], r["value"]) for r in own],
            "people": {r["id"]: dict(r) for r in people}}


def _same_people(copy: sqlite3.Connection, people: dict[int, dict], lasting: bool) -> set[int]:
    """The accounts of this server that are in the copy too. A number and a name don't tell: both are given out again after an
    account is deleted. Its uid does. A backup from before accounts had one ([lasting] is false) is only trusted where the
    number and the password's fingerprint, which has its own salt, are the same; that account then gets its uid back."""
    same = set()
    for number, uid, fingerprint in copy.execute("SELECT id, uid, password_hash FROM users").fetchall():
        now = people.get(number)
        if now is None or not (uid == now["uid"] if lasting else fingerprint == now["password_hash"]):
            continue
        same.add(number)
        if not lasting:
            copy.execute("UPDATE users SET uid = ? WHERE id = ?", (now["uid"], number))
    return same


def _with_secrets(copy: sqlite3.Connection, keep: dict, same: set[int]) -> list[str]:
    """Into a copy of a backup: this server's keys, everyone's own keys when the account is the [same], and nobody signed in
    from the time it was made. Returns who has to connect their own AI or storage again."""
    tables = {r[0] for r in copy.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    if "sessions" in tables:
        copy.execute("DELETE FROM sessions")
    copy.executemany("INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                     [(key, value) for key, value in keep["settings"] if value])
    if "user_settings" in tables:
        copy.execute(f"DELETE FROM user_settings WHERE {OWN_SECRETS}")
        copy.executemany("INSERT INTO user_settings (user_id, key, value) VALUES (?, ?, ?) "
                         "ON CONFLICT(user_id, key) DO UPDATE SET value = excluded.value",
                         [row for row in keep["own"] if row[0] in same and row[2]])
    copy.commit()
    if "user_settings" not in tables:
        return []
    return [r[0] for r in copy.execute(
        "SELECT display_name FROM users u WHERE is_admin = 0 AND ("
        "(ai_source = 'own' AND EXISTS (SELECT 1 FROM user_settings s WHERE s.user_id = u.id AND s.key IN ('ai_gemini_enabled', 'ai_openai_enabled', 'ai_claude_enabled') AND s.value = 'true') "
        " AND NOT EXISTS (SELECT 1 FROM user_settings s WHERE s.user_id = u.id AND s.key LIKE 'ai_%_key' AND s.value != ''))"
        " OR (EXISTS (SELECT 1 FROM user_settings s WHERE s.user_id = u.id AND s.key = 'cloud:provider' AND s.value != '') "
        " AND NOT EXISTS (SELECT 1 FROM user_settings s WHERE s.user_id = u.id AND s.key = 'cloud:token' AND s.value != ''))) ORDER BY id")]


def make_backup(kind: str = "manual") -> Path:
    """A consistent copy of the database, taken while the server keeps running, without any secrets."""
    path = _copy(kind)
    quietly(_to_cloud, path)
    return path


def _copy(kind: str, prune: bool = True) -> Path:
    with _backup_lock:
        path, tmp = _reserve(kind)  # only the server may read it: until it is scrubbed, keys and sign-ins are in it
        try:
            target = sqlite3.connect(tmp)
            try:
                with db.using():
                    db.conn().backup(target)
                _scrub(target)
            finally:
                target.close()
            size = tmp.stat().st_size
            tmp.replace(path)  # the last thing that can go wrong: from here on it is there
        except BaseException:
            clear_up(tmp)
            raise
        if prune:
            _prune(path)
    log.info("Backed up the database (%s, %s)", path.name, cloud._gb(size))
    return path


def clear_up(database: Path) -> None:
    """A database that isn't needed any more, with what SQLite puts beside it."""
    for end in ("", "-journal", "-wal", "-shm"):
        quietly(database.with_name(database.name + end).unlink, missing_ok=True)


def _prune(new: Path | None = None) -> None:
    """Takes away the oldest of the kind of [new], a backup that is there and complete, so there are no more than are kept. Never
    [new] itself."""
    for kind in [_kind(new.name)] if new else KEEP:
        others = newest_first(p.name for p in backup_dir().glob("dishstash-*.db") if _kind(p.name) == kind and p != new)
        for old in others[KEEP[kind] - bool(new):]:
            quietly((backup_dir() / old).unlink, missing_ok=True)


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
            names = (k.removeprefix("backups/") for k, _ in kept)
            copies = newest_first(name for name in names if _kind(name) == kind and name != path.name)
            for old in copies[keep - (kind == _kind(path.name)):]:
                cloud.remove_object(cfg, f"backups/{old}")
        kept = cloud.list_keys(cfg, "backups/")
        settings.put("cloud_backup_bytes", str(sum(size for _, size in kept)))
        log.info("Copied backup %s to cloud storage", path.name)
    except cloud.CloudError as exc:
        log.warning("Couldn't copy backup %s to cloud storage: %s", path.name, exc)


def list_backups() -> list[dict]:
    found: dict[str, dict] = {}
    for path in backup_dir().glob("dishstash-*.db"):
        if kind := _kind(path.name):
            try:
                size = path.stat().st_size
            except FileNotFoundError:  # a newer one took its place just now
                continue
            found[path.name] = {"name": path.name, "size": size, "kind": kind,
                                "on_server": True, "in_cloud": False}
    cfg = cloud.config()
    if cfg.complete:
        try:
            for key, size in cloud.list_keys(cfg, "backups/"):
                name = key.removeprefix("backups/")
                if kind := _kind(name):
                    entry = found.setdefault(name, {"name": name, "size": size, "kind": kind, "on_server": False})
                    entry["in_cloud"] = True
        except cloud.CloudError as exc:
            log.warning("Couldn't list the backups in cloud storage: %s", exc)
    for entry in found.values():
        day, clock, seconds, _ = _made(entry["name"])
        entry["when"] = f"{day} {clock[:2]}:{clock[2:]}" + (f":{seconds}" if seconds else "")
    return [found[name] for name in newest_first(found)]


def local_copy(name: str) -> Path:
    """The backup on the server's disk, fetched from the cloud first when it is only there."""
    if not NAME.match(name):
        raise ImportProblem("There's no backup with that name.")
    path = backup_dir() / name
    if not path.is_file():
        tmp = temp_file(".db")
        try:
            cloud.download(cloud.config(), f"backups/{name}", tmp)
            shutil.move(tmp, path)
        except cloud.CloudError as exc:
            tmp.unlink(missing_ok=True)
            raise ImportProblem(f"Couldn't fetch that backup from cloud storage: {exc}") from exc
    return path


def check_database(path: Path) -> None:
    try:
        # immutable: looking at it leaves no files of SQLite's own beside it
        check = sqlite3.connect(f"{path.absolute().as_uri()}?immutable=1", uri=True)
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


NOTHING_CHANGED = "Restoring didn't work, so nothing was changed. Settings → Logs says why."


class NoWayBack(ImportProblem):
    """Restoring failed half way, and so did putting back what was there."""


def restore(path: Path) -> list[str]:
    """Put a backup in place of the current database. The current one is backed up first. Everyone is signed
    out, and the keys this server has now (AI keys, the cloud storage secret) are kept, since backups have none. A person's
    own keys stay with that person's account, never with whoever has its number in the backup. Returns who has to connect
    their own AI or storage again. An ImportProblem means that nothing was changed, and no backup was taken away for it."""
    with _restore_lock:
        try:
            return _restore(path)
        except (OSError, sqlite3.Error) as exc:  # never after the change itself: see _replace()
            log.exception("Restoring didn't work; the server goes on with the database it had")
            raise ImportProblem(NOTHING_CHANGED) from exc


def _swap(source: sqlite3.Connection) -> None:
    """[source] becomes the server's database, inside db.alone(), and from that very moment nothing that was begun before goes on
    (db.replaced()). When this raises, the server has the database it had, as it was: the undo copy wouldn't do for that, it
    has no keys and nobody signed in."""
    before = temp_file(".db")  # only the server may read it, and it's gone when this is over
    try:
        with _backup_lock:
            copy = sqlite3.connect(before)
            try:
                db.conn().backup(copy)
                try:
                    source.backup(db.conn())
                    db.init()
                except BaseException as exc:
                    log.exception("Restoring failed; the server goes back to the database it had")
                    _put_back(copy)
                    if isinstance(exc, Exception):
                        raise ImportProblem(NOTHING_CHANGED) from exc
                    raise
                db.replaced()
            finally:
                quietly(copy.close)
    finally:
        clear_up(before)


def _put_back(copy: sqlite3.Connection) -> None:
    for left in (2, 1, 0):
        try:
            db.reset_connection()
            copy.backup(db.conn())
            media.forget_secret()
            return
        except Exception as exc:
            log.exception("Going back to the database from before the restore failed")
            if not left:
                db.replaced()  # what is there now isn't what anything was begun with
                raise NoWayBack("Restoring failed half way, and the server couldn't go back either.") from exc
            time.sleep(0.5)


def _restore(path: Path) -> list[str]:
    check_database(path)
    ready = temp_file(".db")
    try:
        shutil.copyfile(path, ready)
        source = sqlite3.connect(ready, isolation_level=None)
        try:
            # Everything that can go wrong goes wrong here, with a copy, while the server still has its own database.
            try:
                lasting = "uid" in [row[1] for row in source.execute("PRAGMA table_info(users)")]
                db.bring_up_to_date(source)  # a backup from an older version
                missing = db.missing_columns(source)
            except sqlite3.Error as exc:
                raise ImportProblem("That database isn't a Dishstash backup, or it is damaged.") from exc
            if missing:
                log.warning("A backup can't be restored: it has no %s", ", ".join(missing[:8]))
                raise ImportProblem("That database isn't a Dishstash backup.")
            try:
                with db.alone():
                    undo, reconnect = _replace(source, lasting)
            except TimeoutError as exc:
                raise ImportProblem("The server is still saving something, so nothing was restored. Try again in a minute.") from exc
        finally:
            quietly(source.close)
    finally:
        clear_up(ready)
    log.warning("Restored the database from %s; everyone signs in again%s", path.name if _kind(path.name) else "an uploaded file",
                f"\nTheir own AI, storage or Instagram sign-in has to be connected again: {', '.join(reconnect)}" if reconnect else "")
    quietly(_to_cloud, undo)
    quietly(categories.start)  # a backup from before categories has none
    return reconnect


def _replace(source: sqlite3.Connection, lasting: bool) -> tuple[Path, list[str]]:
    """Everything that has to be of one moment, while nobody else can read or write: the undo copy, the keys, the numbers given
    out, and the change itself. Returns the undo copy, and who has to connect their own AI or storage again. When this raises
    nothing was changed; once the database was replaced it doesn't, whatever goes wrong with the clearing up."""
    keep, times, absent = _current_secrets(), db.times_replaced(), []
    undo = _copy("before-restore", prune=False)  # an older one only goes when this one is needed
    try:
        # The keys are put in before it takes the database's place, so there is no moment without them: photos' addresses and
        # browsers' timers go by some.
        same = _same_people(source, keep["people"], lasting)
        reconnect = _with_secrets(source, keep, same)
        # Instagram, TikTok and Facebook sign-ins are files that go by the account's uid, so they need nothing here
        there, signed_in = {r[0] for r in source.execute("SELECT username FROM users")}, logins.owners()
        reconnect += [person["display_name"] for number, person in keep["people"].items()
                      if number not in same and person["uid"] in signed_in and person["username"] in there]
        # what was numbered since the backup was made was seen by phones and browsers: those numbers aren't given again
        for table, last in db.highest(db.conn()).items():
            source.execute("INSERT INTO numbers (name, last) VALUES (?, ?) ON CONFLICT(name) DO UPDATE SET last = MAX(last, excluded.last)", (table, last))
        logins.set_aside({r[0] for r in source.execute("SELECT uid FROM users")}, absent)
        _swap(source)
    except BaseException as exc:
        if isinstance(exc, NoWayBack):
            # the undo copy is what's left to go back to
            raise NoWayBack("Restoring failed half way, and the server couldn't go back either. Restart Dishstash, then restore the backup "
                            f"{undo.name}, which was taken just before this. Settings → Logs says what went wrong.") from exc
        if db.times_replaced() == times:
            quietly(logins.not_set_aside, absent)
            clear_up(undo)
            raise
        log.exception("The backup is restored, but something after that went wrong")
    quietly(logins.tidy)
    with _backup_lock:
        quietly(_prune, undo)
    quietly(shopping.tidy_lists)  # one from an older version has the grocery lists as that wrote them
    return undo, list(dict.fromkeys(reconnect))


def save_upload(path: Path) -> Path:
    """Among the server's own backups, once it was restored: one that couldn't be isn't one to pick again, and mustn't take the
    place of one that can."""
    check_database(path)
    with _backup_lock:
        target, tmp = _reserve("uploaded")
        try:
            shutil.copyfile(path, tmp)
            tmp.replace(target)
        except BaseException:
            clear_up(tmp)
            raise
        _prune(target)
    return target


def last_backup() -> str:
    names = newest_first(p.name for p in backup_dir().glob("dishstash-*-auto.db"))
    return names[0] if names else ""


def _automatic() -> bool:
    return os.environ.get("DISHSTASH_AUTO_BACKUP", "true").lower() not in ("0", "false", "no", "off")


def _hourly() -> None:
    """What has to be done from time to time. The clearing up isn't part of the nightly backup, which can be switched off."""
    for what in (cleanup_temp, logins.tidy, *([_back_up_tonight] if _automatic() else [])):
        try:
            db.belonging(what)()
        except Exception:  # logged and tried again next hour, and the others still get their turn
            log.exception("Something the server does every hour failed")


def _back_up_tonight() -> None:
    now = datetime.now()
    today = f"dishstash-{now:%Y-%m-%d}-"
    if now.hour >= NIGHTLY_HOUR and not any(p.name.startswith(today) and p.name.endswith("-auto.db") for p in backup_dir().glob("dishstash-*.db")):
        make_backup("auto")


def _every_hour() -> None:
    while True:
        _hourly()
        time.sleep(3600 - datetime.now().minute * 60 if datetime.now().minute else 3600)


def _after_a_stop() -> None:
    """Whatever was being written when the server stopped is no use to anyone, and can have keys in it: a backup is only a backup
    once they are taken out."""
    for left in (*backup_dir().glob("dishstash-*.part*"), *backup_dir().glob("dishstash-*.db-*"), *backup_dir().glob("*.tmp"), *work_dir().glob("*")):
        if left.is_file():
            quietly(left.unlink, missing_ok=True)


def start_hourly() -> None:
    quietly(_after_a_stop)
    threading.Thread(target=_every_hour, daemon=True, name="hourly").start()


def next_backup() -> str:
    now = datetime.now()
    upcoming = now.replace(hour=NIGHTLY_HOUR, minute=0, second=0, microsecond=0)
    if now >= upcoming:
        upcoming += timedelta(days=1)
    return upcoming.strftime("%Y-%m-%d %H:%M")


def cleanup_temp() -> None:
    with _links_lock:
        for old in [t for t, v in _links.items() if v["expires"] < time.time()]:
            _forget_link(old)
        wanted = {v["file"] for v in _links.values() if v.get("file")}
    for path in work_dir().glob("*"):
        try:
            if path not in wanted and time.time() - path.stat().st_mtime > 3600:
                path.unlink()
        except OSError:
            pass


def temp_file(suffix: str) -> Path:
    handle, name = tempfile.mkstemp(dir=work_dir(), suffix=suffix)
    os.close(handle)
    return Path(name)
