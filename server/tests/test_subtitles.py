"""Subtitles for a saved video: heard once, translated line by line with the times kept, and only shown to who may see them."""

import json
import time
import types

import pytest
from fastapi.testclient import TestClient

from app import ai, ai_providers, auth, db, moments, quota, store, subtitles, videos
from app.importers import social
from tests.test_ai_providers import clean_ai  # noqa: F401

GERMAN = [(0.5, 3.0, "Heute machen wir Spätzle."), (3.2, 6.0, "Zuerst das Mehl und vier Eier"), (6.0, 8.5, "in eine Schüssel geben.")]
ENGLISH = {1: "Today we're making spaetzle.", 2: "First put the flour and four eggs", 3: "in a bowl."}


@pytest.fixture
def kitchen(app_module, clean_ai, monkeypatch):  # noqa: F811
    name = f"cook{time.monotonic_ns()}"
    user = auth.create_user(name, "long-enough", "Cook")
    db.execute("UPDATE users SET is_admin = 1 WHERE id = ?", (user,))
    video = f"{name}.mp4"
    videos.path(video).write_bytes(b"not really a video")
    recipe = store.insert_recipe(user, {"title": "Käsespätzle", "video": video, "ingredients": ["400 g Mehl", "4 Eier"], "steps": ["Mischen."]})
    listened, asked = [], []

    class Whisper:
        def transcribe(self, path, **_):
            listened.append(path)
            return (types.SimpleNamespace(start=a, end=b, text=f" {t}") for a, b, t in GERMAN), types.SimpleNamespace(language="de", duration=9)

    def chat(prompt, schema, timeout=0):
        asked.append(prompt)
        wanted = [int(line.split(".")[0]) for line in prompt.split("LINES:\n")[1].split("\n") if line[:1].isdigit()]
        return {"lines": [{"number": n, "text": ENGLISH[n]} for n in wanted]}

    monkeypatch.setattr(social, "_get_whisper", Whisper)
    monkeypatch.setattr(ai, "configured", lambda: True)
    monkeypatch.setattr(ai, "_chat", chat)
    client = TestClient(app_module.app, headers={"Authorization": f"Bearer {auth.create_session(user)}"})
    yield types.SimpleNamespace(user=user, recipe=recipe, video=video, listened=listened, asked=asked, client=client, path=f"/api/recipes/{recipe}/subtitles")
    db.execute("DELETE FROM users WHERE id = ?", (user,))
    videos.delete(video)


def finished(client, path, language):
    for _ in range(200):
        now = client.get(path, params={"language": language}).json()
        if now["status"] != "working":
            return now
        time.sleep(0.02)
    raise AssertionError("never finished")


def test_a_german_video_in_english(kitchen):
    k = kitchen
    before = k.client.get(k.path, params={"language": "en"}).json()
    assert before == {"status": "idle", "message": "", "language": "en", "spoken_in": None, "ready": [], "lines": None}
    assert k.client.post(k.path, json={"language": "en"}).status_code == 200
    now = finished(k.client, k.path, "en")
    assert now["status"] == "done" and now["spoken_in"] == "de" and now["ready"] == ["en", "spoken"]
    assert [line["text"] for line in now["lines"]] == list(ENGLISH.values())
    assert [(line["from"], line["to"]) for line in now["lines"]] == [(0.5, 3.0), (3.2, 6.0), (6.0, 8.5)]
    assert "- 400 g Mehl" in k.asked[0] and "2. Zuerst das Mehl" in k.asked[0] and "in English" in k.asked[0]
    # both are there now: nothing is listened to or asked again, and German is what was spoken
    assert quota.ai_used_today(k.user) == 1
    for language, first in (("en", ENGLISH[1]), ("spoken", GERMAN[0][2]), ("de", GERMAN[0][2])):
        assert k.client.post(k.path, json={"language": language}).json()["lines"][0]["text"] == first
    assert len(k.listened) == 1 and len(k.asked) == 1
    assert quota.ai_used_today(k.user) == 1
    # finding the steps doesn't listen again either
    assert subtitles.said_in(k.video)[0] == GERMAN[0]
    # another language only asks the AI
    k.client.post(k.path, json={"language": "fr"})
    assert finished(k.client, k.path, "fr")["status"] == "done" and len(k.listened) == 1


def test_lines_left_out_are_asked_for_again_and_never_guessed(kitchen, monkeypatch):
    k = kitchen
    answers = [{"lines": [{"number": 1, "text": "One"}, {"number": 9, "text": "?"}, {"number": "x"}, None]}, {"lines": [{"number": 2, "text": "Two"}, {"number": 3, "text": "Three"}]}]
    asked = []
    monkeypatch.setattr(ai, "_chat", lambda prompt, *a, **b: asked.append(prompt) or answers[len(asked) - 1])
    k.client.post(k.path, json={"language": "en"})
    assert [line["text"] for line in finished(k.client, k.path, "en")["lines"]] == ["One", "Two", "Three"]
    assert "1. Heute" not in asked[1].split("LINES:")[1]
    # never all of them: nothing is kept, it says so, and the AI use is given back
    given = []
    monkeypatch.setattr(quota, "give_back_ai", lambda *a: given.append(a))
    monkeypatch.setattr(ai, "_chat", lambda *a, **b: {"lines": []})
    k.client.post(k.path, json={"language": "es"})
    now = finished(k.client, k.path, "es")
    assert now["status"] == "failed" and "left some lines out" in now["message"] and now["lines"] is None and len(given) == 1


def test_a_video_in_which_nobody_speaks(kitchen, monkeypatch):
    k = kitchen
    given = []
    monkeypatch.setattr(quota, "give_back_ai", lambda *a: given.append(a))
    monkeypatch.setattr(social, "_get_whisper", lambda: types.SimpleNamespace(transcribe=lambda *a, **b: (iter(()), types.SimpleNamespace(language="en", duration=9))))
    k.client.post(k.path, json={"language": "en"})
    now = finished(k.client, k.path, "en")
    assert (now["status"], now["message"], now["ready"], now["lines"]) == ("failed", subtitles.SILENT, [], None) and len(given) == 1
    assert k.client.post(k.path, json={"language": "fr"}).json()["message"] == subtitles.SILENT and not k.asked and len(given) == 1


def test_a_video_that_cant_be_heard_or_is_gone(kitchen, monkeypatch):
    k = kitchen

    def broken():
        raise RuntimeError("no model")

    monkeypatch.setattr(social, "_get_whisper", broken)
    k.client.post(k.path, json={"language": "spoken"})
    now = finished(k.client, k.path, "spoken")
    assert now["status"] == "failed" and "couldn't listen" in now["message"]
    videos.path(k.video).unlink()
    k.client.post(k.path, json={"language": "spoken"})
    assert "isn't on the server" in finished(k.client, k.path, "spoken")["message"]


def test_who_may_and_what_with(kitchen, app_module, monkeypatch):
    k = kitchen
    other_id = auth.create_user(f"other{time.monotonic_ns()}", "long-enough", "Other")
    other = TestClient(app_module.app, headers={"Authorization": f"Bearer {auth.create_session(other_id)}"})
    assert other.get(k.path).status_code == 404 and other.post(k.path, json={"language": "en"}).status_code == 404
    assert k.client.post(k.path, json={"language": "xx"}).status_code == 400 and k.client.get(k.path, params={"language": "xx"}).status_code == 400
    plain = store.insert_recipe(k.user, {"title": "No video", "steps": ["Stir."]})
    assert k.client.post(f"/api/recipes/{plain}/subtitles", json={"language": "en"}).status_code == 400
    assert k.client.get(f"/api/recipes/{plain}/subtitles").json()["status"] == "idle"
    # without an AI it can still be read as it was spoken
    monkeypatch.setattr(ai, "configured", lambda: False)
    assert k.client.post(k.path, json={"language": "en"}).status_code == 503
    k.client.post(k.path, json={"language": "spoken"})
    assert finished(k.client, k.path, "spoken")["lines"][0]["text"] == GERMAN[0][2]
    # what someone's own AI wrote is theirs only; what was heard is everyone's who has the video
    monkeypatch.setattr(ai, "configured", lambda: True)
    folder = k.client.post("/api/folders", json={"name": "Shared"}).json()["id"]
    k.client.post(f"/api/folders/{folder}/recipes", json={"recipe_id": k.recipe})
    db.execute("INSERT INTO folder_members (folder_id, user_id, joined_at) VALUES (?, ?, ?)", (folder, other_id, db.now()))
    monkeypatch.setattr(ai_providers, "source_of", lambda user_id: "own" if user_id == other_id else "server")
    other.post(k.path, json={"language": "en"})
    assert finished(other, k.path, "en")["ready"] == ["en", "spoken"]
    mine = k.client.get(k.path, params={"language": "en"}).json()
    assert mine["status"] == "idle" and mine["ready"] == ["spoken"] and mine["lines"] is None
    db.execute("DELETE FROM users WHERE id = ?", (other_id,))
    assert not db.all_rows("SELECT 1 FROM video_subtitles WHERE user_id = ?", (other_id,))
    # and with the video goes what was said in it
    assert k.client.delete(f"/api/recipes/{k.recipe}/video").status_code == 200
    assert not db.all_rows("SELECT 1 FROM video_subtitles WHERE video = ?", (k.video,))


def test_the_steps_are_found_with_what_was_heard_before(kitchen, monkeypatch):
    k = kitchen
    subtitles.heard(k.video, GERMAN, "de")
    monkeypatch.setattr(moments.screen, "taken", lambda video: ([], 9.0))
    seen = []
    monkeypatch.setattr(moments, "_ask", lambda title, steps, said, pictures, seconds: seen.append(said) or {})
    moments.work_out("x", ["Mischen."], k.video)
    assert seen == [GERMAN] and not k.listened


def test_long_lines_are_split_and_short_ones_stay_long_enough():
    long = "First we take the flour, about 1,5 cups of it, and put it in a big bowl. Then come the eggs, one after the other, and a good pinch of salt."
    shown = subtitles.shown([[0, 12, long], [12, 12.2, "Yes!"], [12.9, 13, "Now."], [20, 20.1, "Bye."]])
    assert " ".join(line["text"] for line in shown[:-3]) == long and all(len(line["text"]) <= subtitles.WIDE for line in shown)
    assert shown[0]["from"] == 0 and shown[0]["text"].endswith((".", ",")) and not any(line["text"].endswith("1,") for line in shown)
    assert all(a["to"] <= b["from"] for a, b in zip(shown, shown[1:]))
    assert shown[-3]["to"] == 12.9 and shown[-1]["to"] == 21.4
    chinese = "首先我们把面粉倒进大碗里，然后加入四个鸡蛋和一点盐，用筷子慢慢搅拌均匀，直到面糊变得光滑没有颗粒为止。"
    pieces = [line["text"] for line in subtitles.shown([[0, 9, chinese]])]
    assert "".join(pieces) == chinese and all(len(piece) <= subtitles.WIDE_CJK for piece in pieces)
    assert subtitles.shown([]) == [] and len(subtitles.shown([[0, 1, "x" * 300]])) == 4


def test_a_long_video_is_asked_for_in_parts(monkeypatch):
    asked = []

    def chat(prompt, schema, timeout=0):
        numbers = [int(line.split(".")[0]) for line in prompt.split("LINES:\n")[1].split("\n") if line[:1].isdigit()]
        asked.append((numbers[0], numbers[-1], "JUST BEFORE" in prompt))
        return {"lines": [{"number": n, "text": f"line {n}"} for n in numbers]}

    monkeypatch.setattr(ai, "_chat", chat)
    told = subtitles._ask([[i, i + 1, f"Zeile {i}"] for i in range(230)], "en", "x", [])
    assert asked == [(1, 100, False), (101, 200, True), (201, 230, True)]
    assert told[229] == [229, 230, "line 230"] and json.dumps(told)
