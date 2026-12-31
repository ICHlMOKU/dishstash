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
    db.execute("UPDATE users SET ai_source = 'own' WHERE id = ?", (other_id,))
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


class Waiting:
    """A queue that is only worked off when the test says so."""

    def __init__(self):
        self.jobs = []

    def submit(self, work, *what):
        self.jobs.append((work, what))

    def go(self):
        while self.jobs:
            work, what = self.jobs.pop(0)
            work(*what)


@pytest.mark.parametrize("before,after,happens", [
    ("server", "server", "shared"), ("own", "own", "private"), ("server", "own", "refused"), ("own", "server", "refused"), ("server", None, "refused"), ("own", None, "refused")])
def test_whose_ai_it_is_stays_the_same_while_it_waits(kitchen, monkeypatch, before, after, happens):
    """Asked for with the server's AI (so for everyone), then switched to one's own while it waited: that wrote it, for everyone."""
    k = kitchen
    db.execute("UPDATE users SET is_admin = 0, ai_source = ? WHERE id = ?", (before, k.user))
    subtitles.heard(k.video, GERMAN, "de")
    queue, with_own, given = Waiting(), [], []
    monkeypatch.setattr(subtitles, "_writers", queue)
    monkeypatch.setattr(quota, "give_back_ai", lambda *a: given.append(a))
    chat = ai._chat
    monkeypatch.setattr(ai, "_chat", lambda *a, **b: with_own.append(ai_providers.own_keys()) or chat(*a, **b))
    assert k.client.post(k.path, json={"language": "en"}).json()["status"] == "working"
    if after:
        db.execute("UPDATE users SET ai_source = ? WHERE id = ?", (after, k.user))
    else:
        db.execute("DELETE FROM users WHERE id = ?", (k.user,))
    queue.go()
    kept = [row["user_id"] for row in db.all_rows("SELECT user_id FROM video_subtitles WHERE video = ? AND language = 'en'", (k.video,))]
    if happens == "refused":
        assert not kept and not with_own and len(given) == 1
        if after:
            now = k.client.get(k.path, params={"language": "en"}).json()
            assert now["status"] == "failed" and "Try again" in now["message"]
    else:
        assert kept == [0 if happens == "shared" else k.user] and with_own == [happens == "private"] and not given
    db.execute("DELETE FROM video_subtitles WHERE video = ?", (k.video,))


def test_finding_steps_and_nutrition_dont_switch_ais_either(kitchen, monkeypatch):
    from app import nutrition

    k = kitchen
    db.execute("UPDATE users SET is_admin = 0, ai_source = 'server' WHERE id = ?", (k.user,))
    queue, given = Waiting(), []
    monkeypatch.setattr(moments, "_line", queue)
    monkeypatch.setattr(nutrition, "_workers", queue)
    moments.start(k.recipe, k.user, lambda: given.append("steps"))
    nutrition.start(k.recipe, {"title": "x", "ingredients": [], "servings": 1}, k.user, lambda: given.append("nutrition"))
    db.execute("UPDATE users SET ai_source = 'own' WHERE id = ?", (k.user,))
    queue.go()
    assert given == ["steps", "nutrition"] and not k.asked
    assert "changed meanwhile" in moments.status(k.recipe)["message"] and "changed meanwhile" in nutrition.status(k.recipe)["message"]


@pytest.mark.parametrize("ends", ["well", "badly"])
def test_what_was_heard_goes_with_the_video_also_while_its_steps_are_looked_for(kitchen, monkeypatch, ends):
    k = kitchen
    monkeypatch.setattr(moments.screen, "stills_at", lambda path: ([], 9.0))

    def ask(*args):
        if ends == "badly":
            raise RuntimeError("broken")
        return {}

    monkeypatch.setattr(moments, "_ask", ask)
    listen = social.transcribe

    def deleted_meanwhile(media):
        assert k.client.delete(f"/api/recipes/{k.recipe}/video").status_code == 200
        return listen(media)

    monkeypatch.setattr(social, "transcribe", deleted_meanwhile)
    moments._run(k.recipe, k.user)
    assert not db.all_rows("SELECT 1 FROM video_subtitles WHERE video = ?", (k.video,))


def test_a_copy_of_the_recipe_keeps_the_video_and_its_subtitles(kitchen, monkeypatch):
    k = kitchen
    copied = store.copy_recipe(db.one("SELECT * FROM recipes WHERE id = ?", (k.recipe,)), k.user)
    monkeypatch.setattr(moments.screen, "stills_at", lambda path: ([], 9.0))
    monkeypatch.setattr(moments, "_ask", lambda *a: {})
    listen = social.transcribe
    monkeypatch.setattr(social, "transcribe", lambda media: k.client.delete(f"/api/recipes/{k.recipe}/video") and listen(media))
    moments._run(k.recipe, k.user)
    assert videos.path(k.video).exists() and subtitles.said_in(k.video)[0] == GERMAN[0]
    store.delete_recipe(copied)
    assert subtitles.said_in(k.video) is None


@pytest.mark.parametrize("count", [1999, 2000, 2001, 6000])
def test_a_long_talk_is_kept_to_its_last_word(kitchen, count):
    k = kitchen
    subtitles.heard(k.video, [(i * 0.3, i * 0.3 + 0.2, f"Wort {i}") for i in range(count)], "de")
    now = k.client.get(k.path).json()
    assert now["status"] == "done" and len(now["lines"]) == count and now["lines"][-1]["text"] == f"Wort {count - 1}"


def test_more_talk_than_can_be_right_isnt_kept_in_part(kitchen, monkeypatch):
    k = kitchen
    with pytest.raises(ValueError):
        subtitles.heard(k.video, [(i, i + 1, "x") for i in range(subtitles.MOST_LINES + 1)], "de")
    assert subtitles.said_in(k.video) is None


def test_the_ai_that_finds_the_steps_knows_when_it_doesnt_get_all_of_the_talk(monkeypatch):
    asked = []
    monkeypatch.setattr(ai_providers, "chat", lambda prompt, *a, **b: asked.append(prompt) or {})
    talk = [(i, i + 1, "a sentence of some words, spoken while cooking") for i in range(1000)]
    moments._ask("x", ["Boil."], talk, [], 1000.0)
    moments._ask("x", ["Boil."], talk[:10], [], 10.0)
    assert "more is said after this, up to 1000 s" in asked[0] and "more is said" not in asked[1]
    assert len(asked[0]) < moments.MOST_TALK + 3000


def switching(monkeypatch, user, to):
    """The person switches AIs the moment after the work has looked whose they use for the first time."""
    one, looked = db.one, []

    def look(sql, params=()):
        row = one(sql, params)
        if "ai_source" in sql and params == (user,) and not looked:
            looked.append(1)
            db.execute("UPDATE users SET ai_source = ? WHERE id = ?", (to, user))
        return row

    monkeypatch.setattr(db, "one", look)


@pytest.mark.parametrize("before,after", [("server", "own"), ("own", "server")])
def test_switching_ais_while_the_work_begins_never_shows_ones_own_to_the_others(kitchen, monkeypatch, before, after):
    k = kitchen
    db.execute("UPDATE users SET is_admin = 0, ai_source = ? WHERE id = ?", (before, k.user))
    subtitles.heard(k.video, GERMAN, "de")
    queue, with_own, given = Waiting(), [], []
    monkeypatch.setattr(subtitles, "_writers", queue)
    monkeypatch.setattr(quota, "give_back_ai", lambda *a: given.append(a))
    chat = ai._chat
    monkeypatch.setattr(ai, "_chat", lambda *a, **b: with_own.append(ai_providers.own_keys()) or chat(*a, **b))
    k.client.post(k.path, json={"language": "en"})
    switching(monkeypatch, k.user, after)
    queue.go()
    assert db.one("SELECT ai_source FROM users WHERE id = ?", (k.user,))["ai_source"] == after
    kept = [row["user_id"] for row in db.all_rows("SELECT user_id FROM video_subtitles WHERE video = ? AND language = 'en'", (k.video,))]
    # it goes on with the AI it was asked with, and only who may see that one's words does
    assert with_own == [before == "own"] and kept == [k.user if before == "own" else 0] and not given


def test_a_translation_of_someone_elses_recipe_by_ones_own_ai_is_never_kept_for_them(kitchen, monkeypatch):
    from app.routes import recipes

    k = kitchen
    guest = auth.create_user(f"guest{time.monotonic_ns()}", "long-enough", "Guest")
    db.execute("UPDATE users SET ai_source = 'own' WHERE id = ?", (guest,))
    monkeypatch.setattr(ai, "_chat", lambda prompt, *a, **b: {"title": "T", "description": "", "notes": "", "lines": [
        {"number": n, "text": "x"} for n in range(1, 4)]})
    row = db.one("SELECT * FROM recipes WHERE id = ?", (k.recipe,))
    switching(monkeypatch, guest, "server")
    assert recipes._translate_for({"id": guest, "display_name": "Guest"}, row, "fr")["title"] == "T"
    assert not db.all_rows("SELECT 1 FROM recipe_translations WHERE recipe_id = ?", (k.recipe,))
    db.execute("DELETE FROM users WHERE id = ?", (guest,))


@pytest.mark.parametrize("foods", ["the same", "others"])
def test_work_for_a_deleted_recipe_never_lands_on_the_one_with_its_number(kitchen, monkeypatch, foods):
    """As it was before numbers were only given out once, and as it still can be after a restore."""
    from app import nutrition

    k = kitchen
    queue, given, watched = Waiting(), [], []
    monkeypatch.setattr(moments, "_line", queue)
    monkeypatch.setattr(nutrition, "_workers", queue)
    monkeypatch.setattr(quota, "give_back_ai", lambda *a: given.append(a))
    monkeypatch.setattr(moments, "work_out", lambda title, steps, video: watched.append(title) or [{"at": 1, "to": 5}])
    monkeypatch.setattr(nutrition, "work_out", lambda recipe: watched.append(recipe["title"]) or {
        "per_serving": {"kcal": 1, "protein": 1, "carbs": 1, "fat": 1}, "items": [], "matched": 0, "total": 0})
    path = f"/api/recipes/{k.recipe}"
    assert [k.client.post(f"{path}/{what}").json()["status"] for what in ("moments", "nutrition")] == ["working"] * 2
    db.execute("DELETE FROM recipes WHERE id = ?", (k.recipe,))
    db.execute("DELETE FROM numbers WHERE name = 'recipes'")
    food = ["400 g Mehl", "4 Eier"] if foods == "the same" else ["1 cake"]
    second = store.insert_recipe(k.user, {"title": "Second", "video": f"second-{k.video}", "ingredients": food, "steps": ["Eat."]})
    db.execute("UPDATE recipes SET id = ? WHERE id = ?", (k.recipe, second))
    # the new one isn't kept waiting by the old one's work, and its own can be asked for
    assert [k.client.get(f"{path}/{what}").json()["status"] for what in ("moments", "nutrition")] == ["idle"] * 2
    assert [k.client.post(f"{path}/{what}").json()["status"] for what in ("moments", "nutrition")] == ["working"] * 2
    queue.jobs.append(queue.jobs.pop(0))  # its own first, then the old one's, or between them
    queue.go()
    assert sorted(watched) == ["Second", "Second"] and len(given) == 2
    row = db.one("SELECT * FROM recipes WHERE id = ?", (k.recipe,))
    assert json.loads(row["step_moments"])["video"] == f"second-{k.video}" and row["nutrition_estimate"]
    assert [k.client.get(f"{path}/{what}").json()["status"] for what in ("moments", "nutrition")] == ["done"] * 2


def test_a_recipe_deleted_while_the_ai_is_at_it_costs_nothing(kitchen, monkeypatch):
    from app import nutrition

    k = kitchen
    given = []
    monkeypatch.setattr(quota, "give_back_ai", lambda *a: given.append(a))

    def deleted(*args):
        db.execute("DELETE FROM recipes WHERE id = ?", (k.recipe,))
        return [{"at": 1, "to": 5}]

    monkeypatch.setattr(moments, "work_out", deleted)
    uid = moments._uid(k.recipe)
    moments._run(k.recipe, k.user, lambda: given.append("steps"))
    assert given == ["steps"] and moments.status(k.recipe, uid)["status"] == "failed" and nutrition.status(k.recipe)["status"] == "idle"
