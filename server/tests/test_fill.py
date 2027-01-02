"""The recipe a creator sends in a message goes into the saved video."""

import io

import pytest
from PIL import Image, ImageDraw, ImageFont

from app import activity, ai_providers, db
from app.importers import ImportFailed, pipeline

SENT = "Hey! Here it is 😍\n\nIngredients:\n- 500 g beef\n- 1 onion\n- 2 tsp cumin\n\nMethod:\n1. Mix it all.\n2. Grill 10 minutes."


@pytest.fixture()
def waiting(owner, monkeypatch):
    monkeypatch.setattr(pipeline, "_ai_on", lambda: False)
    recipe = owner.post("/api/recipes", json={"title": "Recipe from grill", "ingredients": [], "steps": [], "source_url": "https://www.instagram.com/p/abc/",
                                              "notes": "The full recipe is sent to whoever comments “KEBAB” under the post.\nMum likes it."}).json()["id"]
    db.execute("UPDATE recipes SET video = 'kept.mp4', author = 'grill' WHERE id = ?", (recipe,))
    return recipe


def test_a_sent_recipe_goes_into_the_saved_video(owner, waiting):
    answer = owner.post(f"/api/recipes/{waiting}/fill", json={"text": SENT})
    recipe = answer.json()
    assert answer.status_code == 200 and [line["text"] for line in recipe["ingredients"]] == ["500 g beef", "1 onion", "2 tsp cumin"] and len(recipe["steps"]) == 2
    assert recipe["video"] and recipe["author"] == "grill" and recipe["source_url"].endswith("/p/abc/") and recipe["notes"] == "Mum likes it."
    assert recipe["title"] == "Recipe from grill"  # "Hey! Here it is" is no name
    # and a second time it's replaced
    title = recipe["title"]
    again = owner.post(f"/api/recipes/{waiting}/fill", json={"text": "Better one\n\nIngredients:\n- 1 kg lamb\n- 2 onions"}).json()
    assert [line["text"] for line in again["ingredients"]] == ["1 kg lamb", "2 onions"] and len(again["steps"]) == 2 and again["title"] == title


def test_a_link_in_the_message_is_opened(owner, waiting, monkeypatch):
    asked = []

    def page(url):
        asked.append(url)
        return {"title": "Grilled kebab", "ingredients": [{"text": "500 g beef"}], "steps": [{"text": "Grill."}], "source_url": url, "source_kind": "web"}

    monkeypatch.setattr(pipeline, "import_url", page)
    recipe = owner.post(f"/api/recipes/{waiting}/fill", json={"text": "Hi lovely, thanks for your comment! Here you go https://grill.example/kebab and follow me for more"}).json()
    assert asked == ["https://grill.example/kebab"] and recipe["title"] == "Grilled kebab" and recipe["source_url"].endswith("/p/abc/")


def test_what_isnt_a_recipe_changes_nothing(owner, waiting, monkeypatch):
    monkeypatch.setattr(pipeline, "import_sent", lambda text: (_ for _ in ()).throw(ImportFailed("Couldn't find a recipe in that text.")))
    answer = owner.post(f"/api/recipes/{waiting}/fill", json={"text": "Thanks for your comment!"})
    assert answer.status_code == 422 and "Couldn't find" in answer.json()["detail"]
    assert owner.post(f"/api/recipes/{waiting}/fill", json={"text": "  "}).status_code == 400
    assert owner.get(f"/api/recipes/{waiting}").json()["title"] == "Recipe from grill"
    assert activity.describe("POST", f"/api/recipes/{waiting}/fill") is None


# a message that can't be copied: screenshots of it, which overlap

TOP = ["22:32", "Sam Grill", "High protein calzones", "", "DOUGH", "", "* 300g bread flour", "* 300g fat-free Greek", "yoghurt", "", "RANCH SAUCE", "", "* 200g fat-free cottage", "cheese", "* 4 garlic cloves"]
BOTTOM = ["22:33", "Sam Grill", "", "RANCH SAUCE", "", "* 200g fat-free cottage", "cheese", "* 4 garlic cloves", "* 3 tbsp ranch seasoning", "", "DIRECTIONS", "", "1. Mix dough ingredients.",
          "2. Blend sauce ingredients", "until smooth."]


def screenshot(lines: list[str]) -> bytes:
    picture = Image.new("RGB", (1080, 130 + 80 * len(lines)), "#202127")  # a phone in dark mode
    draw = ImageDraw.Draw(picture)
    for n, line in enumerate(lines):
        draw.text((60, 60 + n * 80), line, fill="white", font=ImageFont.load_default(size=44))
    out = io.BytesIO()
    picture.save(out, "PNG")
    return out.getvalue()


@pytest.mark.parametrize("order", [(TOP, BOTTOM), (BOTTOM, TOP)])
def test_screenshots_of_a_message_become_one_recipe(owner, waiting, order):
    answer = owner.post(f"/api/recipes/{waiting}/fill/photos", files=[("files", (f"{n}.png", screenshot(lines), "image/png")) for n, lines in enumerate(order)])
    recipe = answer.json()
    assert answer.status_code == 200, recipe
    assert [(line["group"], line["text"]) for line in recipe["ingredients"]] == [
        ("DOUGH", "300g bread flour"), ("DOUGH", "300g fat-free Greek yoghurt"), ("RANCH SAUCE", "200g fat-free cottage cheese"), ("RANCH SAUCE", "4 garlic cloves"),
        ("RANCH SAUCE", "3 tbsp ranch seasoning")]
    assert [line["text"] for line in recipe["steps"]] == ["Mix dough ingredients.", "Blend sauce ingredients until smooth."] and recipe["video"]


def test_an_ai_that_can_see_reads_the_screenshots(owner, waiting, monkeypatch):
    asked = []

    def chat(prompt, schema, timeout=240.0, pictures=None):
        if pictures:  # and not the sorting into categories, which goes on in the background
            asked.append(pictures)
            return {"text": "Ingredients:\n- 300 g flour\n- ⅓ cup oil\n\nMethod:\n1. Mix.\n2. Bake."}
        raise ai_providers.AIUnavailable("not now")

    monkeypatch.setattr(pipeline, "_ai_on", lambda: True)
    monkeypatch.setattr(ai_providers, "chat", chat)
    recipe = owner.post(f"/api/recipes/{waiting}/fill/photos", files=[("files", ("a.png", screenshot(TOP), "image/png"))] * 2).json()
    assert [line["text"] for line in recipe["ingredients"]] == ["300 g flour", "⅓ cup oil"]
    assert len(asked) == 1 and len(asked[0]) == 2 and all(picture[:2] == b"\xff\xd8" for picture in asked[0])


def test_screenshots_that_cant_be_read(owner, waiting):
    path = f"/api/recipes/{waiting}/fill/photos"
    assert owner.post(path, files=[("files", ("a.png", b"", "image/png"))]).status_code == 400
    assert owner.post(path, files=[("files", ("a.png", b"no picture", "image/png"))]).status_code == 422
    assert owner.get(f"/api/recipes/{waiting}").json()["ingredients"] == []


def test_lines_a_narrow_screen_broke():
    from app.parts import split_parts, unwrap
    assert unwrap("* 300g low-moisture\nmozzarella\n* Salt\n\nsalt\npepper\n1. Bake it\nuntil done.\nenjoy") == "* 300g low-moisture mozzarella\n* Salt\n\nsalt\npepper\n1. Bake it until done.\nenjoy"
    assert [part.name for part in split_parts("🍞 DOUGH\n\n* 300 g flour\n* 7 g yeast\n\n🧄 RANCH\n\n* 200 g yoghurt\n* 4 cloves garlic")] == ["DOUGH", "RANCH"]


POCKETS = """🥟 DOUGH

* 600g nonfat yogurt
* 2 cups protein
flour

🧀 FILLING

* 200g fat-free mozzarella
* 300g low-moisture
mozzarella
"""


def test_the_end_of_a_broken_line_is_no_ingredient(monkeypatch):
    from app import ai, parts

    def reader(prompt, schema, **_):
        if "FILLING" in prompt.partition("TEXT:")[0]:
            return {"ingredients": ["200 g fat-free mozzarella", "300 g low-moisture mozzarella"], "steps": []}
        if "DOUGH" in prompt.partition("TEXT:")[0]:
            return {"ingredients": ["600 g nonfat yogurt", "2 cups protein flour"], "steps": []}
        return {"title": "Pockets", "is_recipe": True}

    monkeypatch.setattr(ai, "_chat", reader)
    for text in (POCKETS, parts.unwrap(POCKETS)):  # as it came, and as what is pasted is read
        assert [line["text"] for line in ai.structure_recipe(text)["ingredients"]] == [
            "600 g nonfat yogurt", "2 cups protein flour", "200 g fat-free mozzarella", "300 g low-moisture mozzarella"]
