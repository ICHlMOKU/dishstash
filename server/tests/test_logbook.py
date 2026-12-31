"""The log as the app shows it: saving a recipe is one entry with its steps, it says truly how it went, and it's still
there after the server was restarted."""

import json
import logging
import re

import pytest
from fastapi.testclient import TestClient

from app import ai, ai_providers, auth, db, jobs, logbook, screen, settings, videos
from app.importers import pipeline, social
from tests.test_api import wait_for

GOOD = {"title": "Spinach dip", "description": "", "servings": 4, "prep_minutes": 5, "cook_minutes": 20, "notes": "", "is_recipe": True, "category": "dip",
        "diets": [], "ingredients": [{"section": "", "text": "1 cup spinach"}], "steps": ["Mix everything.", "Bake for 20 minutes."]}
CAPTION = "Dip\n\nIngredients:\n1 cup spinach\n2 cups sour cream\n\nMethod:\n1. Mix everything.\n2. Bake for 20 minutes."


@pytest.fixture(scope="module")
def owner(app_module):
    db.execute("INSERT INTO users (username, display_name, password_hash, is_admin, created_at) VALUES ('logan', 'Logan', ?, 1, ?)",
               (auth.hash_password("secret123"), db.now()))
    client = TestClient(app_module.app)
    assert client.post("/api/auth/login", json={"username": "logan", "password": "secret123"}).status_code == 200
    return client


def of_task(job_id):
    return [line for line in logbook.ring.read(limit=5000) if line.get("task") == f"save-{job_id}"]


def save(owner, **what):
    logbook.setup()
    job = wait_for(owner, owner.post("/api/imports", json=what).json()["id"])
    for _ in range(100):  # the last line is written just after the job is done
        lines = of_task(job["id"])
        if any(line.get("result") for line in lines):
            break
        __import__("time").sleep(0.05)
    return job, lines, next(line for line in lines if line.get("result"))


@pytest.fixture
def with_ai(monkeypatch):
    monkeypatch.setattr(pipeline, "_ai_on", lambda: True)
    monkeypatch.setattr(ai, "_chat", lambda *a, **k: dict(GOOD))


def test_saving_a_recipe_is_one_entry_with_its_steps(owner, with_ai):
    job, lines, end = save(owner, text="A dip my aunt makes, with a cup of spinach, baked for twenty minutes.")
    assert job["status"] == "done"
    assert lines[0]["message"] == "Saving pasted text for Logan" and lines[0]["source"] == "Saving"
    assert end["result"] == "saved" and end["level"] == "info"
    assert end["message"].startswith('Saved "Spinach dip" (recipe ') and "\nRead by the AI\nNo video\n1 ingredients · 2 steps · written in English" in end["message"]
    assert re.search(r"\nTook [\d.]+ s", end["message"])


def test_it_never_says_read_by_the_ai_when_the_ai_only_saw_the_video(owner, with_ai, monkeypatch):
    """Issue #2: the AI had looked at the video, then didn't answer about the recipe, and the log said "read by the AI"."""
    def silent(*args, **kwargs):
        raise ai.AIUnavailable("Claude: Claude gave no answer within 160 seconds")

    link = "https://www.facebook.com/reel/77001/"
    monkeypatch.setattr(ai, "_chat", silent)
    monkeypatch.setattr(pipeline, "_whole", lambda quick: False)
    monkeypatch.setattr(screen, "read", lambda *a: (["1 cup spinach"], []))
    monkeypatch.setattr(settings, "transcribe_enabled", lambda: True)
    monkeypatch.setattr(social, "transcribe", lambda path: "")
    monkeypatch.setattr(social, "fetch_post", lambda url, platform: social.Post(url=link, platform="facebook", caption=CAPTION, author="Sue", is_video=True, video_url="https://x/v.mp4"))
    monkeypatch.setattr(videos, "fetch", lambda *a: "77001.mp4")
    monkeypatch.setattr(jobs.moments, "start", lambda *a: None)
    job, lines, end = save(owner, url=link)
    assert job["status"] == "done", job
    assert end["result"] == "check" and end["level"] == "warning"
    assert "Read by simple rules, because the AI didn't answer" in end["message"] and "Read by the AI" not in end["message"]
    assert end["message"].endswith(link)  # which link it was
    assert end in owner.get("/api/logs", params={"problems": True, "limit": 2000}).json()["lines"]
    # the same link again
    _, _, end = save(owner, url=link)
    assert end["result"] == "already"


def test_what_couldnt_be_saved_says_why_first(owner):
    job, _, end = save(owner, text="hello")
    assert job["status"] == "failed" and end["result"] == "failed"
    assert end["message"].split("\n")[:2] == ["Couldn't save pasted text for Logan", job["message"]]


def test_a_recipe_without_ingredients_is_worth_a_look(owner, monkeypatch):
    monkeypatch.setattr(pipeline, "_ai_on", lambda: False)
    job, _, end = save(owner, text="Quick dip\n1. Mix everything well.\n2. Bake for 20 minutes.")
    assert job["status"] == "done" and end["result"] == "check" and "It has no ingredients." in end["message"]


def test_the_log_is_still_there_after_a_restart(tmp_path):
    log = logging.getLogger("dishstash.jobs")

    def server():
        ring = logbook.Ring()
        ring.keep_in(tmp_path)
        log.addHandler(ring)
        return ring

    first = server()
    with logbook.task("save-1"):
        log.info("Saving a link for Sam")
        log.info("Saved \u2028 it\nwith a key AIzaSyA1234567890abcdefghijklmnop", extra={"result": "saved"})
    with logbook.task("save-2"):
        log.info("Saving a link for Mina")  # and then the server is switched off
    log.removeHandler(first)
    with (tmp_path / "recent.jsonl").open("a") as file:
        file.write('{"time": "2026-12-')

    second = server()
    lines = second.read(limit=99)
    log.removeHandler(second)
    assert [line["id"] for line in lines] == [1, 2, 3, 4] and second.started != first.started
    assert lines[1]["result"] == "saved" and "\u2028" in lines[1]["message"] and "AIzaSy" not in (tmp_path / "recent.jsonl").read_text()
    assert lines[3]["task"] == "save-2" and lines[3]["result"] == "failed" and logbook.STOPPED in lines[3]["message"]
    # once is enough: the next start finds it ended
    third = server()
    log.removeHandler(third)
    assert len(third.read(limit=99)) == 4


def test_the_first_start_brings_along_the_text_file(tmp_path):
    (tmp_path / "dishstash.log").write_text(
        "2026-12-29 21:04:05,120 INFO dishstash.jobs: Saved \"Dip\" (recipe 1) for Sam: read by the AI\n9 ingredients\n"
        "2026-12-29 21:05:00,000 WARNING dishstash.ai: Claude didn't answer\n")
    for _ in range(2):
        ring = logbook.Ring()
        ring.keep_in(tmp_path)
        assert [(line["level"], line["source"]) for line in ring.read()] == [("info", "Saving"), ("warning", "AI")]
        assert ring.read()[0]["message"].endswith("\n9 ingredients") and ring.read()[0]["time"].startswith("2026-12-29T21:04:05.120")
    assert len((tmp_path / "recent.jsonl").read_text().splitlines()) == 2 and json.loads((tmp_path / "recent.jsonl").read_text().splitlines()[0])


def test_the_web_servers_own_chatter_is_left_out():
    ring = logbook.Ring()
    for level in (logging.INFO, logging.ERROR):
        ring.handle(logging.LogRecord("uvicorn.error", level, "", 0, "Application startup complete." if level == logging.INFO else "It broke", (), None))
    assert [line["message"] for line in ring.read()] == ["It broke"]


def test_a_log_that_cant_be_read_doesnt_stop_the_server(tmp_path):
    (tmp_path / "recent.jsonl").write_bytes(b"\xff\xfe nonsense\n[1, 2]\n{\"time\": 5}\n")
    ring = logbook.Ring()
    ring.keep_in(tmp_path)
    assert ring.read() == []


def test_a_silent_ai_is_said_in_plain_words(monkeypatch):
    def nothing(*args, **kwargs):
        raise ai_providers.httpx.ReadTimeout("timed out")

    monkeypatch.setattr(ai_providers, "_request", nothing)
    with pytest.raises(ai_providers.AIUnavailable, match="^Claude gave no answer within 160 seconds$"):
        ai_providers._send(ai_providers.Provider("claude"), "POST", "https://api.anthropic.com/v1/messages", 160.0)
