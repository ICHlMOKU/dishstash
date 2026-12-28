"""Runs imports in the background so the app stays responsive while a recipe is being read."""

from __future__ import annotations

import json
import logging
import secrets
import time
from concurrent.futures import ThreadPoolExecutor

from . import ai, ai_providers, categories, db, diets, images, logins, moments, quota, settings, store, videos
from .importers import ImportFailed, pipeline

log = logging.getLogger("dishstash.jobs")

_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="import")


def job_dict(row) -> dict:
    recipe = None
    if row["recipe_id"]:
        r = db.one("SELECT id, title, image FROM recipes WHERE id = ?", (row["recipe_id"],))
        if r:
            recipe = {"id": r["id"], "title": r["title"], "image": store.image_url(r["image"])}
    return {
        "id": row["id"],
        "kind": row["kind"],
        "input": row["input"],
        "status": row["status"],
        "message": row["message"],
        "recipe": recipe,
        "created_at": row["created_at"],
    }


def _set(job_id: str, **fields) -> None:
    fields["updated_at"] = db.now()
    sets = ", ".join(f"{key} = :{key}" for key in fields)
    db.execute(f"UPDATE jobs SET {sets} WHERE id = :id", {**fields, "id": job_id})


PER_PERSON = 5  # imports waiting or running for one person
IN_TOTAL = 30  # and for everyone together


class Busy(Exception):
    """Too many imports are waiting; the person is told to try again shortly."""


def start(user_id: int, kind: str, label: str, payload, folder_id: int | None = None) -> str:
    with db.transaction():  # counted and added in one go, so many sent at once can't all get in
        job_id = _add(user_id, kind, label, folder_id)
    _executor.submit(_run, job_id, user_id, kind, payload, folder_id)
    return job_id


def _add(user_id: int, kind: str, label: str, folder_id: int | None) -> str:
    waiting = db.one("SELECT COUNT(*) AS mine, (SELECT COUNT(*) FROM jobs WHERE status IN ('queued', 'working')) AS everyone "
                     "FROM jobs WHERE user_id = ? AND status IN ('queued', 'working')", (user_id,))
    if waiting["mine"] >= PER_PERSON:
        log.warning("Import refused for person %s: %s already waiting", user_id, waiting["mine"])
        raise Busy(f"You have {waiting['mine']} imports going already. Try again when one has finished.")
    if waiting["everyone"] >= IN_TOTAL:
        log.warning("Import refused: %s imports already waiting on the server", waiting["everyone"])
        raise Busy("The server is busy with other imports. Try again in a minute.")
    job_id = secrets.token_hex(8)
    stamp = db.now()
    db.execute(
        "INSERT INTO jobs (id, user_id, kind, input, status, message, folder_id, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, 'queued', '', ?, ?, ?)",
        (job_id, user_id, kind, label[:500], folder_id, stamp, stamp),
    )
    return job_id


KIND_WORDS = {"url": "a link", "text": "pasted text", "photo": "photos"}


def _name(user_id: int) -> str:
    row = db.one("SELECT display_name FROM users WHERE id = ?", (user_id,))
    return row["display_name"] if row else f"person {user_id}"


def _what_came_out(recipe, took: float) -> str:
    return " · ".join(part for part in (
        f"{len(json.loads(recipe['ingredients'] or '[]'))} ingredients",
        f"{len(json.loads(recipe['steps'] or '[]'))} steps",
        f"serves {recipe['servings']}" if recipe["servings"] else "no servings given",
        f"category {categories.NAMES.get(recipe['category'], 'none')}",
        f"fits {diets.words(recipe['diets'])}" if diets.valid(recipe["diets"]) else "",
        "photo kept" if recipe["image"] else "no photo",
        f"{took:.1f} s in all",
    ) if part)


def _run(job_id: str, user_id: int, kind: str, payload, folder_id: int | None) -> None:
    who = _name(user_id)
    label = payload if kind == "url" else KIND_WORDS.get(kind, kind)
    started = time.monotonic()
    log.info("Importing %s for %s: %s", KIND_WORDS.get(kind, kind), who, str(label)[:200])
    # the importing person's AI: their own keys, the server's, or none when the admin turned it off for them
    with ai_providers.acting_for(user_id), logins.acting_for(user_id):
        _work(job_id, user_id, kind, payload, folder_id)
    row = db.one("SELECT status, message, recipe_id FROM jobs WHERE id = ?", (job_id,))
    if row is None:
        return
    if row["status"] == "failed":
        log.warning("Import for %s failed: %s\n%s · after %.1f s", who, row["message"], str(label)[:200], time.monotonic() - started)
    elif row["recipe_id"]:
        recipe = db.one("SELECT title, video, image, ingredients, steps, servings, category, diets FROM recipes WHERE id = ?", (row["recipe_id"],))
        if recipe and row["message"] == "You already saved this one.":
            log.info("%s already had \"%s\" (recipe %s)", who, recipe["title"], row["recipe_id"])
        elif recipe:
            log.info(
                "Saved \"%s\" (recipe %s) for %s: %s, %s%s\n%s",
                recipe["title"], row["recipe_id"], who,
                "read by the AI" if quota.ai_was_used() else "read without AI",
                "video kept" if recipe["video"] else "no video",
                f". {row['message']}" if row["message"] else "",
                _what_came_out(recipe, time.monotonic() - started),
            )
    db.reset_connection()


def _work(job_id: str, user_id: int, kind: str, payload, folder_id: int | None) -> None:
    used = False
    try:
        _set(job_id, status="working")
        quota.begin_import(user_id)
        if kind == "url":
            existing = db.one(
                "SELECT id FROM recipes WHERE owner_id = ? AND source_url = ? AND source_url != ''",
                (user_id, pipeline.clean_url(payload)),
            )
            if existing:
                _add_to_folder(folder_id, existing["id"], user_id)
                _set(job_id, status="done", recipe_id=existing["id"], message="You already saved this one.")
                return
            recipe = pipeline.import_url(payload)
        elif kind == "text":
            recipe = pipeline.import_text(payload)
        elif kind == "photo":
            recipe = pipeline.import_photos(payload)
        else:
            raise ImportFailed("Unknown import type.")
        recipe = store.storable(recipe)

        existing = _saved(user_id, recipe)
        if existing:
            _had_it(job_id, user_id, folder_id, existing, recipe, None)
            return

        image = None
        try:
            if recipe.get("image_url"):
                image = images.download(recipe["image_url"], referer=recipe.get("source_url") or None)
            with db.transaction():  # the same link shared twice, read at the same time, is one recipe
                existing = _saved(user_id, recipe)
                recipe_id = None if existing else store.insert_recipe(user_id, recipe, image)
        except BaseException:
            videos.delete(recipe.get("video"))
            raise
        if existing:
            _had_it(job_id, user_id, folder_id, existing, recipe, image)
            return
        _add_to_folder(folder_id, recipe_id, user_id)
        asked = categories.ask_about(recipe_id)
        for whose in logins.used_shared():
            quota.note(f"Read with {whose}.")
        used = quota.ai_was_used() or asked
        if recipe.get("video") and recipe.get("steps") and settings.transcribe_enabled() and ai.configured() and quota.ai_ok():
            # part of reading the video, so not another AI use; the only one there was when the rest needed no AI
            moments.start(recipe_id, user_id, *(() if used else (quota.refund(),)))
            used = True
        # "Read without AI: today's AI limit is used up." and the like, shown on the import card
        _set(job_id, status="done", recipe_id=recipe_id, message=quota.notes())
    except ImportFailed as exc:
        _set(job_id, status="failed", message=str(exc))
    except Exception as exc:  # anything unexpected still ends the job cleanly
        log.exception("Import %s failed", job_id)
        _set(job_id, status="failed", message=f"Something went wrong while importing: {str(exc)[:200]}")
    finally:
        quota.end_import(used)  # one that failed costs nothing
        db.reset_connection()


def _saved(user_id: int, recipe: dict) -> int | None:
    link = recipe.get("source_url")
    row = db.one("SELECT id FROM recipes WHERE owner_id = ? AND source_url = ?", (user_id, link)) if link else None
    return row["id"] if row else None


def _had_it(job_id: str, user_id: int, folder_id: int | None, recipe_id: int, recipe: dict, image: str | None) -> None:
    videos.delete(recipe.get("video"))
    if image:
        images.delete(image)
    _add_to_folder(folder_id, recipe_id, user_id)
    _set(job_id, status="done", recipe_id=recipe_id, message="You already saved this one.")


def _add_to_folder(folder_id: int | None, recipe_id: int, user_id: int) -> None:
    if not folder_id or store.folder_role(folder_id, user_id) is None:
        return
    db.execute(
        "INSERT OR IGNORE INTO folder_recipes (folder_id, recipe_id, added_by, added_at) VALUES (?, ?, ?, ?)",
        (folder_id, recipe_id, user_id, db.now()),
    )
