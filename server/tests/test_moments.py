"""Tap a step, see it in the video: which second each step starts, checked before anyone sees it."""

import io
import json
import subprocess

import pytest
from PIL import Image, ImageDraw

from app import ai_providers, db, moments, screen, store, videos
from app.importers import social
from tests.test_ai_providers import clean_ai  # noqa: F401


def said(*pairs):
    return {"moments": [{"step": step, "shown": second is not None, "second": second or 0} for step, second in pairs]}


def test_each_step_runs_until_the_next_one_starts():
    assert moments.place(said((1, 5), (2, 20), (3, 21)), 3, 60.0) == [
        {"at": 4.6, "to": 20.0}, {"at": 19.6, "to": 23.6}, {"at": 20.6, "to": 46.0}]


def test_what_cant_be_right_is_left_out():
    # step 2 jumps back, step 4 isn't shown, step 5 is after the end, step 9 doesn't exist
    found = moments.place(said((1, 10), (2, 2), (3, 30), (4, None), (5, 99), (9, 12)), 5, 60.0)
    assert [bool(m) for m in found] == [True, False, True, False, False]
    assert moments.place({"moments": [{"step": "x"}, None, {}]}, 2, 60.0) == [None, None]
    assert moments.place({}, 0, 0.0) == []


def test_two_steps_at_the_same_moment_both_have_it():
    found = moments.place(said((1, 8), (2, 8), (3, 30)), 3, 40.0)
    assert found[0] == found[1] == {"at": 7.6, "to": 30.0}


def test_a_very_long_step_shows_its_first_minute():
    assert moments.place(said((1, 0), (2, 900)), 2, 1000.0)[0] == {"at": 0.0, "to": 60.0}


@pytest.fixture(scope="module")
def clip(tmp_path_factory):
    folder = tmp_path_factory.mktemp("clip")
    for i, colour in enumerate(("#884422", "#228844", "#442288", "#cc9911")):
        frame = Image.new("RGB", (360, 640), "white")
        ImageDraw.Draw(frame).rectangle((i * 80, 100, i * 80 + 100, 500), fill=colour)
        frame.save(folder / f"{i}.png")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-framerate", "1/3", "-i", str(folder / "%d.png"), "-r", "30", "-c:v", "libx264", "-preset", "ultrafast",
                    "-pix_fmt", "yuv420p", str(folder / "clip.mp4")], check=True, timeout=60)
    return folder / "clip.mp4"


def test_the_stills_know_their_second(clip):
    found, seconds = screen.stills_at(clip)
    assert round(seconds) == 12
    times = [at for at, _ in found]
    assert len(found) in (4, 5) and times[0] == 0
    for start in (3, 6, 9):  # each picture change is seen within about a second of it
        assert any(start - 0.2 <= at <= start + 1.4 for at in times), times
    marked = Image.open(io.BytesIO(moments.stamped(found[1][1], found[1][0])))
    assert marked.getpixel((3, 3))[0] < 40  # the black box with its second


@pytest.fixture
def cook(app_module, clip):
    from app import auth

    row = db.one("SELECT id FROM users WHERE username = 'watcher'")
    user = row["id"] if row else auth.create_user("watcher", "long-enough", "Watcher")
    videos.path("a1b2c3clip.mp4").write_bytes(clip.read_bytes())
    recipe = store.insert_recipe(user, {"title": "Test skewers", "video": "a1b2c3clip.mp4", "ingredients": ["1 onion"], "steps": ["Chop the onion.", "Grill it.", "Serve."]})
    yield user, recipe
    store.delete_recipe(recipe)


def test_from_a_video_to_its_steps(cook, clean_ai, monkeypatch):  # noqa: F811
    user, recipe = cook
    asked = []

    def chat(prompt, schema, timeout=0, pictures=None):
        asked.append((prompt, pictures))
        return said((1, 0), (2, 3.2), (3, 9.1))

    monkeypatch.setattr(ai_providers, "chat", chat)
    monkeypatch.setattr(social, "transcribe", lambda media: social._heard.__setitem__(media.name, [(3.0, 5.0, "now we grill it")]))
    moments._run(recipe, user)
    assert moments.status(recipe) == {"status": "done", "message": ""}
    prompt, pictures = asked[0]
    assert "2. Grill it." in prompt and "[3 s] now we grill it" in prompt and len(pictures) >= 4
    row = db.one("SELECT * FROM recipes WHERE id = ?", (recipe,))
    full = store.recipe_full(row, user)
    assert [m and m["at"] for m in full["step_moments"]] == [0.0, 2.8, 8.7]
    # one step rewritten and one added: the others keep their place
    store.update_recipe(recipe, {"title": "Test skewers", "ingredients": ["1 onion"], "steps": ["Chop the onion.", "Salt it.", "Grill it over charcoal.", "Serve."]})
    full = store.recipe_full(db.one("SELECT * FROM recipes WHERE id = ?", (recipe,)), user)
    assert [bool(m) for m in full["step_moments"]] == [True, False, False, True]
    copied = store.copy_recipe(db.one("SELECT * FROM recipes WHERE id = ?", (recipe,)), user)
    assert store.recipe_full(db.one("SELECT * FROM recipes WHERE id = ?", (copied,)), user)["step_moments"][0]
    db.execute("DELETE FROM recipes WHERE id = ?", (copied,))
    db.execute("UPDATE recipes SET video = NULL WHERE id = ?", (recipe,))
    assert store.recipe_full(db.one("SELECT * FROM recipes WHERE id = ?", (recipe,)), user)["step_moments"] is None
    db.execute("UPDATE recipes SET video = 'a1b2c3clip.mp4' WHERE id = ?", (recipe,))
    assert not list(db.DATA_DIR.glob("watching-*"))  # nothing left behind


def test_without_an_ai_that_sees_the_talk_is_enough_and_without_either_it_says_so(cook, clean_ai, monkeypatch):  # noqa: F811
    user, recipe = cook

    def chat(prompt, schema, timeout=0, pictures=None):
        if pictures:
            raise ai_providers.AIUnavailable("no AI can look at pictures")
        return said((2, 3.0))

    monkeypatch.setattr(ai_providers, "chat", chat)
    monkeypatch.setattr(social, "transcribe", lambda media: social._heard.__setitem__(media.name, [(3.0, 5.0, "now we grill it")]))
    moments._run(recipe, user)
    assert moments.status(recipe)["status"] == "done"
    monkeypatch.setattr(social, "transcribe", lambda media: "")
    moments._run(recipe, user)
    assert moments.status(recipe) == {"status": "failed", "message": "no AI can look at pictures"}


def test_asking_for_it(cook, app_module, clean_ai):  # noqa: F811
    from fastapi.testclient import TestClient

    from app import auth

    user, recipe = cook
    client = TestClient(app_module.app, headers={"Authorization": f"Bearer {auth.create_session(user)}"})
    assert client.post(f"/api/recipes/{recipe}/moments").status_code == 503  # no AI set up
    plain = store.insert_recipe(user, {"title": "No video", "steps": ["Stir."]})
    assert client.post(f"/api/recipes/{plain}/moments").status_code == 400
    assert client.get(f"/api/recipes/{plain}/moments").json() == {"status": "idle", "message": "", "moments": None}
    other = TestClient(app_module.app, headers={"Authorization": f"Bearer {auth.create_session(auth.create_user('stranger9', 'long-enough', 'S'))}"})
    assert other.get(f"/api/recipes/{recipe}/moments").status_code == 404
    store.delete_recipe(plain)
