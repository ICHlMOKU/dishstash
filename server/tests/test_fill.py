"""The recipe a creator sends in a message goes into the saved video."""

import pytest

from app import activity, db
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
