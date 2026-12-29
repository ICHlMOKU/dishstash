"""Recipes that are only in the video: the words on its screen and what the cook does."""

import base64
import io
import subprocess
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFont

from app import ai, ai_providers, parts, screen, settings
from app.importers import ImportFailed, pipeline, social
from tests.test_ai_providers import Answer, FakeWeb, clean_ai, turn_on  # noqa: F401

FONT = Path(__file__).resolve().parents[2] / "app/assets/fonts/PlusJakartaSans-Medium.ttf"
DISH = Path(__file__).resolve().parents[2] / "app/test/pictures/1.jpg"
LABELS = ["2 tbsp paprika", "onion powder", "1 kg chicken breast", "", "Air fry 200 C 12 min"]


@pytest.fixture(scope="module")
def reel(tmp_path_factory):
    """Ten seconds of one unmoving dish, upright, with small white words that change every two seconds."""
    folder = tmp_path_factory.mktemp("reel")
    dish = Image.open(DISH).convert("RGB").resize((1080, 1296)).crop((0, 0, 1080, 1290))
    for i, label in enumerate(LABELS):
        frame = Image.new("RGB", (1080, 1920), (40, 60, 52))
        frame.paste(dish, (0, 315))
        if label:
            ImageDraw.Draw(frame).text((540, 160), label, font=ImageFont.truetype(str(FONT), 44), fill="white", anchor="mm")
        frame.save(folder / f"{i}.png")
    video = folder / "reel.mp4"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-framerate", "1/2", "-i", str(folder / "%d.png"), "-r", "30", "-c:v", "libx264",
                    "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(video)], check=True, timeout=120)
    return video


def test_every_word_gets_a_still_and_the_same_picture_only_one(reel):
    pytesseract = pytest.importorskip("pytesseract")
    pictures, seconds = screen.stills(reel)
    assert round(seconds) == 10
    assert len(pictures) in (5, 6)  # one for each, the change itself may be on one
    images = [Image.open(io.BytesIO(p)) for p in pictures]
    assert all(max(i.size) == screen.SIDE and i.height > i.width for i in images)
    read = " ".join(pytesseract.image_to_string(i.crop((0, 40, i.width, 130)).resize((i.width * 3, 270)).convert("L").point(lambda v: 0 if v > 170 else 255), config="--psm 7")
                    for i in images).lower()
    for word in ("paprika", "onion", "chicken", "air fry"):
        assert word in read, read


def test_a_file_that_isnt_a_video_is_only_logged(tmp_path):
    broken = tmp_path / "x.mp4"
    broken.write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"nothing" * 50)
    assert screen.read(broken, "", "") == ([], [])


def test_each_service_is_shown_the_pictures(clean_ai, monkeypatch):  # noqa: F811
    seen = {"written": ["2 tbsp paprika"], "done": []}
    import json
    said = json.dumps(seen)
    web = FakeWeb({
        "api.openai.com": Answer(200, {"choices": [{"message": {"content": said}, "finish_reason": "stop"}]}),
        "api.anthropic.com": Answer(200, {"content": [{"type": "text", "text": said}], "stop_reason": "end_turn"}),
        "generativelanguage": Answer(200, {"candidates": [{"content": {"parts": [{"text": said}]}, "finishReason": "STOP"}]}),
    })
    monkeypatch.setattr(ai_providers.httpx, "Client", web)
    data = base64.b64encode(b"jpeg one").decode()
    for kind, model in (("openai", "gpt-5-mini"), ("claude", "claude-haiku-5-5"), ("gemini", "gemini-3.8-flash")):
        provider = ai_providers.Provider(kind, enabled=True, key="sk-test-123456789", model=model)
        assert ai_providers.ask(provider, "Look", screen.SCHEMA, 5.0, [b"jpeg one", b"jpeg two"]) == seen
    openai, claude, gemini = (sent["json"] for sent in web.sent)
    first = openai["messages"][0]["content"]
    assert first[0] == {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{data}"}} and first[2] == {"type": "text", "text": "Look"}
    first = claude["messages"][0]["content"]
    assert first[0] == {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": data}} and len(first) == 3
    first = gemini["contents"][0]["parts"]
    assert first[0] == {"inlineData": {"mimeType": "image/jpeg", "data": data}} and first[2] == {"text": "Look"}


def test_an_ollama_model_that_cant_see_leaves_it_to_the_next_ai(clean_ai, monkeypatch):  # noqa: F811
    settings.put("ollama_url", "http://ollama.local:11434")
    settings.put("ollama_model", "qwen3:4b")
    turn_on("gemini", "gemini-3.8-flash")
    ai_providers.set_order(["ollama", "gemini"])
    monkeypatch.setattr(ai_providers, "_can", lambda url, model, what, owner=None: False)
    web = FakeWeb({"generativelanguage": Answer(200, {"candidates": [{"content": {"parts": [{"text": '{"written": [], "done": []}'}]}}]})})
    monkeypatch.setattr(ai_providers.httpx, "Client", web)
    assert ai_providers.chat("Look", screen.SCHEMA, 5.0, pictures=[b"x"]) == {"written": [], "done": []}
    assert len(web.sent) == 1  # Ollama wasn't bothered with pictures
    assert ai_providers.spread(list(range(40)), 8) == [0, 6, 11, 17, 22, 28, 33, 39]


def post(caption):
    return social.Post(url="https://www.instagram.com/reel/abc/", platform="instagram", caption=caption, author="dosmacs", is_video=True)


@pytest.fixture
def watching(app_module, monkeypatch):
    """An AI is on; what it is asked is kept, and screen.read answers as if it had watched the skewers."""
    asked = {"looked": 0, "prompts": []}

    def look(video, caption, language):
        asked["looked"] += 1
        return ["black pepper", "onion powder", "2 tbsp paprika"], ["Thread the chicken onto skewers."]

    def chat(prompt, schema, timeout=240.0):
        asked["prompts"].append(prompt)
        return {"title": "Chicken skewers", "description": "", "servings": 0, "prep_minutes": 0, "cook_minutes": 0, "notes": "", "is_recipe": True,
                "category": "kebab", "diets": [], "ingredients": [{"section": "", "text": "2 tbsp paprika"}], "steps": ["Thread the chicken onto skewers."]}

    monkeypatch.setattr(pipeline, "_ai_on", lambda: True)
    monkeypatch.setattr(settings, "transcribe_enabled", lambda: True)
    monkeypatch.setattr(social, "transcribe", lambda path: "then into the air fryer for twelve minutes")
    monkeypatch.setattr(screen, "read", look)
    monkeypatch.setattr(ai, "_chat", chat)
    return asked


def test_the_screen_is_read_when_the_caption_has_no_recipe(watching):
    recipe = pipeline._read_social(post("Garlic Parmesan chicken skewers 😍"), "instagram", "x.mp4")
    assert watching["looked"] == 1 and recipe["ingredients"]
    prompt = watching["prompts"][0]
    text = prompt[prompt.index("TEXT:"):]
    # the caption, the screen and the talk, all in one
    for words in ("Garlic Parmesan chicken skewers", f"{parts.WRITTEN_HEADING}\nblack pepper\nonion powder\n2 tbsp paprika",
                  f"{parts.DONE_HEADING}\nThread the chicken", f"{parts.SPOKEN_HEADING}\nthen into the air fryer"):
        assert words in text, text


def test_a_video_without_a_caption_or_talk_still_becomes_a_recipe(watching, monkeypatch):
    monkeypatch.setattr(social, "transcribe", lambda path: "")
    assert pipeline._read_social(post(""), "instagram", "x.mp4")["ingredients"]


def test_nobody_watches_when_the_caption_has_it_all(watching):
    caption = "Skewers\n\nIngredients:\n1 kg chicken breast\n2 tbsp paprika\n1 tsp salt\n\nMethod:\n1. Mix the chicken with the spices.\n2. Air fry for 12 minutes."
    pipeline._read_social(post(caption), "instagram", "x.mp4")
    assert watching["looked"] == 0


def test_no_ai_that_can_see_doesnt_stop_the_import(watching, monkeypatch):
    def blind(*_):
        raise ai.AIUnavailable("qwen3:4b can't look at pictures")
    monkeypatch.setattr(screen, "read", blind)
    pipeline._read_social(post("Garlic Parmesan chicken skewers"), "instagram", "x.mp4")
    assert parts.WRITTEN_HEADING not in watching["prompts"][0]


@pytest.mark.parametrize("said,meant", [
    ("a dash of wash your sister sauce", "a dash of Worcestershire sauce"),
    ("What's this here sauce, one tablespoon", "Worcestershire sauce, one tablespoon"),
    ("whats-dis-here sauce", "Worcestershire sauce"), ("wooster sauce", "Worcestershire sauce"), ("worchestershire sauce", "Worcestershire sauce"),
    ("wash your hands, then the sauce", "wash your hands, then the sauce"), ("wash the spinach", "wash the spinach"), ("what is this sauce", "what is this sauce"),
    ("woolworths sauce", "woolworths sauce"), ("Worcester sauce", "Worcester sauce"), ("Worcestershire sauce", "Worcestershire sauce")])
def test_a_joke_name_becomes_the_real_one(said, meant):
    from app import misheard

    assert misheard.put_right(said) == meant


def test_the_talk_is_put_right_before_the_ai_reads_it(watching, monkeypatch):
    monkeypatch.setattr(social, "transcribe", lambda path: "add a dash of wash your sister sauce and mix it in")
    pipeline._read_social(post("Spinach dip 😍"), "facebook", "x.mp4")
    assert "a dash of Worcestershire sauce" in watching["prompts"][-1]
    assert "add a dash of wash your sister" not in watching["prompts"][-1]


def test_a_talk_no_ai_answered_about_isnt_saved_as_a_recipe_without_ingredients(watching, monkeypatch):
    """Issue #2: "today we make a dip" became 11 steps and no ingredients."""
    def down(*args, **kwargs):
        raise ai.AIUnavailable("Claude: Claude gave no answer within 160 seconds")

    noted = []
    monkeypatch.setattr(ai, "_chat", down)
    monkeypatch.setattr(screen, "read", down)
    monkeypatch.setattr(pipeline.quota, "note", noted.append)
    monkeypatch.setattr(social, "transcribe", lambda path: "1. today we make a dip and one cup of spinach goes in\n2. then you bake it for twenty minutes")
    with pytest.raises(ImportFailed, match="nothing was saved"):
        pipeline._read_social(post("Spinach dip 😍"), "facebook", "x.mp4")
    with pytest.raises(ImportFailed, match="nothing was saved"):
        pipeline.import_text("Spinach dip\n1. Mix everything.\n2. Bake for 20 minutes.")
    # with the ingredients in the caption it is still read without an AI, and says so
    noted.clear()
    recipe = pipeline.import_text("Dip\n\nIngredients:\n1 cup spinach\n2 cups sour cream\n\nMethod:\n1. Mix everything.\n2. Bake for 20 minutes.")
    assert len(recipe["ingredients"]) == 2 and len(recipe["steps"]) == 2
    assert noted == ["The AI didn't answer, so this was read without it. Check it, please."]
    # and with no AI set up at all, nothing changes
    noted.clear()
    monkeypatch.setattr(pipeline, "_ai_on", lambda: False)
    assert len(pipeline.import_text("Spinach dip\n1. Mix everything.\n2. Bake for 20 minutes.")["steps"]) == 2 and noted == []


# The description of the skewers reel (27 Dec): no recipe, but a cookbook advert that looks like a list of parts.
ADVERT = """Garlic Parmesan chicken skewers 🔥

Our cookbook is here 👇

Inside you’ll get:
✅ 50 recipes made for two
✅ Campfire and outdoor-grill favorites
✅ Easy one-skillet meals
✅ Flavorful foil-packet dinners
✅ Simple desserts
✅ Meal-planning, shopping and camping reference pages

1. Comment COOKBOOK
2. Check your messages for the link"""
SOLD = ["50 recipes made for two", "Campfire and outdoor-grill favorites", "Easy one-skillet meals", "Simple desserts",
        "Meal-planning, shopping and camping reference pages"]


def test_an_advert_in_the_description_doesnt_hide_the_screen(watching):
    recipe = pipeline._read_social(post(ADVERT), "instagram", "x.mp4")
    assert watching["looked"] == 1
    assert len(watching["prompts"]) == 1  # read as one, not the advert's "parts" on their own
    assert "2 tbsp paprika" in watching["prompts"][0]
    assert [i["text"] for i in recipe["ingredients"]] == ["2 tbsp paprika"]


def test_an_advert_is_never_the_ingredients_even_when_the_ai_says_so(watching, monkeypatch):
    answer = {"title": "Skewers", "is_recipe": True, "steps": [], "category": "kebab", "diets": []}

    def fooled(prompt, schema, timeout=240.0):
        items = [{"section": "Inside you’ll get", "text": line} for line in SOLD]
        if parts.WRITTEN_HEADING in prompt:
            items += [{"section": "", "text": "2 tbsp paprika"}, {"section": "", "text": "black pepper"}]
        return {**answer, "ingredients": items}

    monkeypatch.setattr(ai, "_chat", fooled)
    recipe = pipeline._read_social(post(ADVERT), "instagram", "x.mp4")
    assert [i["text"] for i in recipe["ingredients"]] == ["2 tbsp paprika", "black pepper"]
    # with nothing on the screen or said, it isn't a recipe at all
    monkeypatch.setattr(screen, "read", lambda *_: ([], []))
    monkeypatch.setattr(social, "transcribe", lambda path: "")
    with pytest.raises(pipeline.ImportFailed):
        pipeline._read_social(post(ADVERT), "instagram", "x.mp4")


def test_real_ingredients_are_never_taken_for_an_advert():
    from app import adverts

    real = [{"group": g, "text": t} for g, t in (
        ("Chicken", "2 lb chicken breast"), ("Chicken", "2 tbsp paprika"), ("Sauce", "½ cup butter"), ("Sauce", "4 garlic cloves"),
        (None, "نصف یک سینه مرغ"), (None, "1 cup gochujang"), (None, "2 cups plain flour (see link in bio)"))]
    assert adverts.without(real) == real
    assert adverts.lists_food(["500g chicken", "1 onion", "2 tbsp zizzle"])
    assert not adverts.lists_food(SOLD)


def test_a_real_two_part_description_is_still_read_part_by_part(watching):
    caption = "For the chicken 👇\n500g chicken breast\n2 tbsp paprika\n1 tsp salt\n\nFor the sauce 👇\n100g butter\n4 garlic cloves\n50g parmesan"
    pipeline._read_social(post(caption), "instagram", "x.mp4")
    assert len(watching["prompts"]) >= 3
