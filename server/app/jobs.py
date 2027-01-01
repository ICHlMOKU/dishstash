"""Runs imports in the background so the app stays responsive while a recipe is being read."""

from __future__ import annotations

import json
import logging
import re
import secrets
import time
from concurrent.futures import ThreadPoolExecutor

from . import ai, ai_providers, cancel, categories, db, diets, images, language, logbook, logins, moments, quota, settings, store, translate, videos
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
        cancel.expect(job_id)
    _executor.submit(db.belonging(_run), job_id, user_id, kind, payload, folder_id)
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


def stop(job_id: str, user_id: int) -> bool:
    """Cancels an import that is waiting or going on. False when it isn't: it ended, or its recipe is saved already."""
    # the recipe and its number here are written in one go, so it's either cancelled or saved, never both
    gone = db.execute("DELETE FROM jobs WHERE id = ? AND user_id = ? AND status IN ('queued', 'working') AND recipe_id IS NULL", (job_id, user_id)).rowcount
    if gone:
        cancel.ask(job_id)
    return bool(gone)


KIND_WORDS = {"url": "a link", "text": "pasted text", "photo": "photos"}


def _name(user_id: int) -> str:
    row = db.one("SELECT display_name FROM users WHERE id = ?", (user_id,))
    return row["display_name"] if row else f"person {user_id}"


def _without_amount(lines: list[str]) -> str:
    """The ingredients nobody can weigh or multiply: worth a look when there are many."""
    bare = [line for line in lines if not re.search(r"\d|[½⅓⅔¼¾⅛]|[۰-۹٠-٩]", line)]
    return f"{len(bare)} without an amount ({', '.join(bare)[:160]})" if bare else ""


def _listed(lines: list[str], longest: int = 3000) -> str:
    text = "\n".join(f"{n}. {' '.join(line.split())}" for n, line in enumerate(lines, 1))
    return text if len(text) <= longest else text[:longest].rsplit("\n", 1)[0] + "\n…"


def _what_came_out(recipe) -> str:
    written = language.of(recipe)
    return " · ".join(part for part in (
        f"{len(json.loads(recipe['ingredients'] or '[]'))} ingredients",
        _without_amount([line.get("text", "") for line in json.loads(recipe["ingredients"] or "[]")]),
        f"{len(json.loads(recipe['steps'] or '[]'))} steps",
        f"written in {translate.LANGUAGES[written]}" if written else "",
        f"serves {recipe['servings']}" if recipe["servings"] else "no servings given",
        f"category {categories.NAMES.get(recipe['category'], 'none')}",
        f"fits {diets.words(recipe['diets'])}" if diets.valid(recipe["diets"]) else "",
        "photo kept" if recipe["image"] else "no photo",
    ) if part)


def _run(job_id: str, user_id: int, kind: str, payload, folder_id: int | None) -> None:
    with logbook.task(f"save-{job_id}"), logbook.timing():
        cancel.begin(job_id)
        try:
            _save(job_id, user_id, kind, payload, folder_id)
        finally:
            cancel.end(job_id)


def _save(job_id: str, user_id: int, kind: str, payload, folder_id: int | None) -> None:
    who = _name(user_id)
    label = payload if kind == "url" else KIND_WORDS.get(kind, kind)
    started = time.monotonic()
    link = f"\n{str(label)[:200]}" if kind == "url" else ""
    if cancel.was_asked(job_id):  # while it waited its turn
        log.info("%s cancelled saving %s before it began%s", who, KIND_WORDS.get(kind, kind), link, extra={"result": "cancelled"})
        return
    log.info("Saving %s for %s%s", KIND_WORDS.get(kind, kind), who, link)
    # the importing person's AI: their own keys, the server's, or none when the admin turned it off for them
    with ai_providers.acting_for(user_id), logins.acting_for(user_id):
        _work(job_id, user_id, kind, payload, folder_id)
    row = db.one("SELECT status, message, recipe_id FROM jobs WHERE id = ?", (job_id,))
    if row is None:
        if cancel.was_asked(job_id):
            log.info("%s cancelled saving %s\nNothing was saved%s\n%s", who, KIND_WORDS.get(kind, kind), link,
                     logbook.took(time.monotonic() - started), extra={"result": "cancelled"})
        db.reset_connection()
        return
    if row["status"] == "failed":
        log.warning("Couldn't save %s for %s\n%s%s\n%s", KIND_WORDS.get(kind, kind), who, row["message"], link,
                    logbook.took(time.monotonic() - started), extra={"result": "failed"})
    elif row["recipe_id"]:
        recipe = db.one("SELECT title, description, notes, video, image, ingredients, steps, servings, category, diets FROM recipes WHERE id = ?", (row["recipe_id"],))
        if recipe and row["message"] == "You already saved this one.":
            log.info("%s already had \"%s\" (recipe %s)%s", who, recipe["title"], row["recipe_id"], link, extra={"result": "already"})
        elif recipe:
            missing = [what for what in ("ingredients", "steps") if not json.loads(recipe[what] or "[]")]
            look = quota.worth_a_look() or bool(missing)
            for what in ("ingredients", "steps"):
                lines = [line.get("text", "") if isinstance(line, dict) else str(line) for line in json.loads(recipe[what] or "[]")]
                if lines:
                    log.info("The %s as they were kept: %s\n%s", what, len(lines), _listed(lines))
            log.log(
                logging.WARNING if look else logging.INFO,
                "Saved \"%s\" (recipe %s) for %s\n%s%s\n%s\n%s\n%s%s",
                recipe["title"], row["recipe_id"], who,
                "".join(f"{line}\n" for line in (row["message"], f"It has no {' and no '.join(missing)}." if missing else "") if line),
                "R" + quota.how_read()[1:],
                f"Video kept: {videos.in_words(videos.facts(recipe['video'])) or 'it can\'t be read here'}" if recipe["video"] else "No video",
                _what_came_out(recipe), logbook.took(time.monotonic() - started), link,
                extra={"result": "check" if look else "saved"},
            )
    db.reset_connection()


def _work(job_id: str, user_id: int, kind: str, payload, folder_id: int | None) -> None:
    used, saved, recipe, image = False, False, {}, None
    if not db.execute("UPDATE jobs SET status = 'working', updated_at = ? WHERE id = ? AND status = 'queued'", (db.now(), job_id)).rowcount:
        return  # a backup was put back while it waited, or its account was deleted
    try:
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
        if cancel.was_asked(job_id):
            videos.delete(recipe.get("video"))
            cancel.check()

        existing = _saved(user_id, recipe)
        if existing:
            _had_it(job_id, user_id, folder_id, existing, recipe, None)
            return

        try:
            if recipe.get("image_url"):
                with logbook.timed("its photo"):
                    image = images.download(recipe["image_url"], referer=recipe.get("source_url") or None)
            with db.transaction():  # the same link shared twice, read at the same time, is one recipe
                if db.one("SELECT 1 FROM jobs WHERE id = ? AND user_id = ? AND status = 'working'", (job_id, user_id)) is None:
                    cancel.check()
                    # a backup was put back meanwhile: this number can be somebody else's account in it
                    raise ImportFailed("A backup was restored while this was importing. Try again.")
                existing = _saved(user_id, recipe)
                recipe_id = None if existing else store.insert_recipe(user_id, recipe, image)
                if recipe_id:
                    db.execute("UPDATE jobs SET recipe_id = ? WHERE id = ?", (recipe_id, job_id))  # too late to cancel now
            saved = not existing
        except BaseException:
            videos.delete(recipe.get("video"))
            if image:
                images.delete(image)
            raise
        if existing:
            _had_it(job_id, user_id, folder_id, existing, recipe, image)
            return
        _add_to_folder(folder_id, recipe_id, user_id)
        asked = categories.ask_about(recipe_id)
        for whose in logins.used_shared():
            quota.note(f"Read with {whose}.", fine=True)
        used = quota.ai_was_used() or asked
        if recipe.get("video") and recipe.get("steps") and settings.transcribe_enabled() and ai.configured() and quota.ai_ok():
            # part of reading the video, so not another AI use; the only one there was when the rest needed no AI
            moments.start(recipe_id, user_id, *(() if used else (quota.refund(),)))
            used = True
        # "Read without AI: today's AI limit is used up." and the like, shown on the import card
        _set(job_id, status="done", recipe_id=recipe_id, message=quota.notes())
    except db.Restored:  # a backup was put back: this account, or this import, needn't be in it
        if not saved:  # one that was saved before is in the undo copy, with its photo and video
            for path in (videos.path(recipe["video"]) if recipe.get("video") else None, db.IMAGE_DIR / image if image else None):
                if path is not None:
                    path.unlink(missing_ok=True)
        raise
    except cancel.Cancelled:
        pass  # what was fetched is deleted already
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
