"""Reading a recipe in another language: which one it is written in, and that its translations come along with it."""

import json

import pytest

from app import ai, db, language, logbook
from tests.test_languages import CAPTIONS

CODES = {"spanish": "es", "french": "fr", "german": "de", "italian": "it", "portuguese": "pt", "turkish": "tr", "arabic": "ar"}


@pytest.mark.parametrize("name", CODES)
def test_the_language_of_a_recipe_is_seen(name):
    assert language.guess(CAPTIONS[name]) == CODES[name]


@pytest.mark.parametrize("text, code", [
    ("Garlic noodles\n2 eggs\n1 cup flour\nMix the flour with the eggs and cook for 5 minutes.", "en"),
    ("Hollandse pannenkoeken\n250 g bloem\n2 el olie\nMeng de bloem met het ei en voeg de melk toe. Bak in een pan met boter tot ze bruin zijn.", "nl"),
    ("زرشک پلو با مرغ\nبرنج ۲ پیمانه\nمرغ را سرخ کنید", "fa"), ("चावल 2 कप\nपानी डालें", "hi"), ("Борщ\nСвекла 2 шт\nНарезать", "ru"),
    ("豚の生姜焼き\n豚肉 200g\n焼く", "ja"), ("红烧肉\n五花肉 500克\n切块", "zh"), ("김치찌개\n김치 200g\n끓인다", "ko"),
    ("Pancakes", ""), ("", ""), ("🍕", ""), ("Tofu 200 g\nMiso", ""),
])
def test_what_isnt_sure_isnt_said(text, code):
    assert language.guess(text) == code


GERMAN = {"title": "Döner-Spieß", "ingredients": ["1,3 kg Rindfleisch", "3 EL Salz", "1 Zwiebel"],
          "steps": ["Das Fleisch in dünne Scheiben schneiden und mit den Gewürzen vermengen.", "Über Nacht im Kühlschrank ziehen lassen."]}


def test_a_german_recipe_says_so_and_its_translation_comes_along(owner, monkeypatch):
    asked = []

    def chat(prompt, schema, timeout=0):
        asked.append(prompt)
        return {"title": "Döner spit", "description": "", "notes": "", "lines": [{"number": n, "text": f"line {n}"} for n in range(1, 6)]}

    monkeypatch.setattr(ai, "configured", lambda: True)
    monkeypatch.setattr(ai, "_chat", chat)
    recipe = owner.post("/api/recipes", json=GERMAN).json()["id"]
    path = f"/api/recipes/{recipe}"
    before = owner.get(path).json()
    assert (before["language"], before["translations"], before["told"]) == ("de", [], {})
    told = owner.post(f"{path}/translate", json={"language": "en"}).json()
    after = owner.get(path).json()
    assert after["translations"] == ["en"] and after["told"] == {"en": told} and after["title"] == GERMAN["title"]
    assert [line["text"] for line in after["told"]["en"]["steps"]] == ["line 4", "line 5"]
    assert owner.post(f"{path}/translate", json={"language": "en"}).json() == told and len(asked) == 1
    # in the log it is one entry with a beginning and an end
    lines = [line for line in logbook.ring.read(limit=50) if line.get("task", "").startswith("translate-")]
    assert len({line["task"] for line in lines[-2:]}) == 1 and "result" not in lines[-2] and lines[-1]["result"] == "done"
    assert lines[-2]["message"].startswith('Translating "Döner-Spieß" (recipe ') and "for " in lines[-1]["message"]
    # changed since: the old words don't come along
    db.execute("UPDATE recipes SET steps = ? WHERE id = ?", (json.dumps([{"text": "Neu.", "group": None}]), recipe))
    assert owner.get(path).json()["told"] == {}


def test_one_that_didnt_work_ends_in_the_log_too(owner, monkeypatch):
    monkeypatch.setattr(ai, "configured", lambda: True)
    recipe = owner.post("/api/recipes", json=GERMAN).json()["id"]
    for wrong, status in ((lambda *a, **k: (_ for _ in ()).throw(ai.AIUnavailable("too busy")), 503), (lambda *a, **k: {"title": "x", "lines": []}, 422),
                          (lambda *a, **k: (_ for _ in ()).throw(RuntimeError("a bug")), None)):
        monkeypatch.setattr(ai, "_chat", wrong)
        try:
            assert owner.post(f"/api/recipes/{recipe}/translate", json={"language": "fr"}).status_code == status
        except RuntimeError:
            assert status is None
        last = [line for line in logbook.ring.read(limit=50) if line.get("task", "").startswith("translate-")][-1]
        assert last["result"] == "failed" and last["level"] == "warning"


def test_a_part_of_saving_a_recipe_doesnt_end_it():
    with logbook.task("save-x"), logbook.own_task("steps"):
        assert logbook.current_task() == "save-x" and logbook.ended("done") == {}
    with logbook.own_task("steps"):
        assert logbook.current_task().startswith("steps-") and logbook.ended("done") == {"result": "done"}
    assert logbook.current_task() == ""


def test_what_took_so_long_is_said():
    with logbook.timing():
        for part, seconds in (("downloading the video", 111), ("listening to it", 78)):
            logbook._spent.get()[part] = seconds
        assert logbook.took(206.4) == "Took 3 min 26 s: downloading the video 1 min 51 s, listening to it 78.0 s"
    assert logbook.took(3) == "Took 3.0 s"
