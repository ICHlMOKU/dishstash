"""AI usage: everyone sees their own, the admin sees all of it."""

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app import ai_providers, auth, db, quota, usage


@pytest.fixture()
def two(app_module):
    people = []
    for name, admin in (("counter", 1), ("counted", 0)):
        db.execute("INSERT OR IGNORE INTO users (username, display_name, password_hash, is_admin, created_at) VALUES (?, ?, ?, ?, ?)",
                   (name, name.title(), auth.hash_password("secret123"), admin, db.now()))
        people.append(TestClient(app_module.app))
        assert people[-1].post("/api/auth/login", json={"username": name, "password": "secret123"}).status_code == 200
    for table in ("ai_usage", "ai_uses", "ai_answers"):
        db.execute(f"DELETE FROM {table}")
    yield (*people, *(db.one("SELECT id FROM users WHERE username = ?", (name,))["id"] for name in ("counter", "counted")))
    db.execute("DELETE FROM users WHERE username IN ('counter', 'counted')")


def test_everyone_sees_their_own_and_the_admin_everyones(two):
    owner, other, admin, person = two
    db.execute("UPDATE users SET ai_daily_limit = 5 WHERE id = ?", (person,))
    today = date.fromisoformat(quota.today())
    for kind in ("recipe", "recipe", "translate"):
        assert quota.take_ai(person, kind=kind) is None
    quota.take_ai(person, kind="nutrition")
    quota.give_back_ai(person, kind="nutrition")
    quota.take_ai(admin, kind="week")
    # before this version only the day's number was kept
    db.execute("INSERT INTO ai_usage (user_id, day, count) VALUES (?, ?, 4), (?, ?, 9)",
               (person, (today - timedelta(days=3)).isoformat(), person, (today - timedelta(days=8)).isoformat()))

    mine = other.get("/api/ai-usage?days=7").json()
    assert (mine["total"], mine["before"], mine["today"], mine["limit"], mine["left"]) == (7, 9, 3, 5, 2)
    assert [(w["label"], w["uses"]) for w in mine["what"]] == [("Reading recipes", 2), ("Translating recipes", 1), ("Before this page was here", 4)]
    assert [d["uses"] for d in mine["days"]] == [0, 0, 0, 4, 0, 0, 3] and mine["days"][-1]["day"] == today.isoformat()
    assert "people" not in mine

    assert other.get("/api/ai-usage?everyone=true").status_code == 403
    assert other.get(f"/api/ai-usage?person={admin}").status_code == 403
    assert other.get("/api/ai-usage?days=3650").status_code == 400
    assert owner.get("/api/ai-usage?person=999999").status_code == 404
    assert owner.get(f"/api/ai-usage?person={person}&days=30").json()["total"] == 16
    everyone = owner.get("/api/ai-usage?everyone=true&days=7").json()
    assert everyone["total"] == 8 and [(p["id"], p["uses"]) for p in everyone["people"]][:2] == [(person, 7), (admin, 1)]
    assert owner.get("/api/ai-usage").json()["limit"] is None


def test_which_ai_answered_and_its_tokens(two, monkeypatch):
    owner, other, admin, person = two
    provider = ai_providers.Provider("openai", True, key="k", model="gpt-mini")
    monkeypatch.setattr(ai_providers, "active", lambda: [provider])

    def answer(*args, **kwargs):
        ai_providers._tokens(1000, 200)
        return {}

    monkeypatch.setattr(ai_providers, "ask", answer)
    with ai_providers.acting_for(person):
        ai_providers.chat("x", {})
        ai_providers.chat("y", {})
    ai_providers.chat("nobody's", {})
    db.execute("UPDATE users SET ai_source = 'own' WHERE id = ?", (person,))
    with ai_providers.acting_for(person):
        ai_providers.chat("z", {})
    db.execute("UPDATE users SET ai_source = 'server' WHERE id = ?", (person,))
    found = other.get("/api/ai-usage").json()["ais"]
    assert found == [{"name": "ChatGPT", "model": "gpt-mini", "own": False, "answers": 2, "sent": 2000, "received": 400},
                     {"name": "ChatGPT", "model": "gpt-mini", "own": True, "answers": 1, "sent": 1000, "received": 200}]
    assert owner.get("/api/ai-usage").json()["ais"] == []


def test_thinking_and_answers_that_were_cut_off_are_counted_too(two, monkeypatch):
    _, other, _, person = two
    gemini = ai_providers.Provider("gemini", True, key="k", model="gemini-flash")
    luna = ai_providers.Provider("openai", True, key="k", model="gpt-6-luna")
    monkeypatch.setattr(ai_providers, "active", lambda: [gemini, luna])

    def send(provider, *args, **kwargs):
        if provider is gemini:  # it thinks until there's no room left
            return {"candidates": [{"finishReason": "MAX_TOKENS"}], "usageMetadata": {"promptTokenCount": 900, "thoughtsTokenCount": 16000}}
        return {"choices": [{"message": {"content": "{}"}}], "usage": {"prompt_tokens": 800, "completion_tokens": 300}}

    monkeypatch.setattr(ai_providers, "_send", send)
    with ai_providers.acting_for(person):
        ai_providers.chat("x", {"type": "object", "properties": {}})
    found = {ai["model"]: (ai["answers"], ai["sent"], ai["received"]) for ai in other.get("/api/ai-usage").json()["ais"]}
    assert found == {"gemini-flash": (0, 900, 16000), "gpt-6-luna": (1, 800, 300)}


def test_every_kind_that_is_counted_has_a_name():
    import re
    from pathlib import Path

    app = Path(usage.__file__).parent
    said = " ".join(f.read_text(encoding="utf-8") for f in app.rglob("*.py"))
    found = set(re.findall(r'_one_ai_use\(user, "[^"]+", "(\w+)"\)', said)) | set(re.findall(r'(?:take|give_back)_ai\([^()]*(?:\[[^]]*\])?[^()]*, "(\w+)"\)', said))
    assert len(found) >= 9 and found <= set(usage.KINDS)
