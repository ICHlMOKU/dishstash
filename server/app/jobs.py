"""Runs imports in the background so the app stays responsive while a recipe is being read."""

from __future__ import annotations

import logging
import secrets
from concurrent.futures import ThreadPoolExecutor

from . import ai_providers, db, images, quota, store, videos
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


def start(user_id: int, kind: str, label: str, payload, folder_id: int | None = None) -> str:
    job_id = secrets.token_hex(8)
    stamp = db.now()
    db.execute(
        "INSERT INTO jobs (id, user_id, kind, input, status, message, folder_id, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, 'queued', '', ?, ?, ?)",
        (job_id, user_id, kind, label[:500], folder_id, stamp, stamp),
    )
    _executor.submit(_run, job_id, user_id, kind, payload, folder_id)
    return job_id


def _run(job_id: str, user_id: int, kind: str, payload, folder_id: int | None) -> None:
    # the importing person's AI: their own keys, the server's, or none when the admin isn't sharing it
    with ai_providers.acting_for(user_id):
        _work(job_id, user_id, kind, payload, folder_id)


def _work(job_id: str, user_id: int, kind: str, payload, folder_id: int | None) -> None:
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

        if recipe.get("source_url"):
            existing = db.one(
                "SELECT id FROM recipes WHERE owner_id = ? AND source_url = ?",
                (user_id, recipe["source_url"]),
            )
            if existing:
                videos.delete(recipe.get("video"))
                _add_to_folder(folder_id, existing["id"], user_id)
                _set(job_id, status="done", recipe_id=existing["id"], message="You already saved this one.")
                return

        image = None
        try:
            if recipe.get("image_url"):
                image = images.download(recipe["image_url"], referer=recipe.get("source_url") or None)
            recipe_id = store.insert_recipe(user_id, recipe, image)
        except BaseException:
            videos.delete(recipe.get("video"))
            raise
        _add_to_folder(folder_id, recipe_id, user_id)
        if quota.ai_was_used():
            quota.count_ai(user_id)
        # "Read without AI: today's AI limit is used up." and the like, shown on the import card
        _set(job_id, status="done", recipe_id=recipe_id, message=quota.notes())
    except ImportFailed as exc:
        _set(job_id, status="failed", message=str(exc))
    except Exception as exc:  # anything unexpected still ends the job cleanly
        log.exception("Import %s failed", job_id)
        _set(job_id, status="failed", message=f"Something went wrong while importing: {str(exc)[:200]}")
    finally:
        db.reset_connection()


def _add_to_folder(folder_id: int | None, recipe_id: int, user_id: int) -> None:
    if not folder_id or store.folder_role(folder_id, user_id) is None:
        return
    db.execute(
        "INSERT OR IGNORE INTO folder_recipes (folder_id, recipe_id, added_by, added_at) VALUES (?, ?, ?, ?)",
        (folder_id, recipe_id, user_id, db.now()),
    )
