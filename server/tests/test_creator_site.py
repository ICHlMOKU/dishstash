"""A post that only says "recipe on my website": the dish is found there, and somebody else's never is."""

import json

import pytest

from app.importers import creator_site, pipeline, social, web

PAGE = """<html><head><title>{title}</title><script type="application/ld+json">{data}</script></head><body><h1>{title}</h1></body></html>"""


def page(title, ingredients=("500 g lamb mince", "1 onion")):
    data = {"@context": "https://schema.org", "@type": "Recipe", "name": title, "recipeIngredient": list(ingredients),
            "recipeInstructions": [{"@type": "HowToStep", "text": "Grill them."}], "recipeYield": "4"}
    return PAGE.format(title=title, data=json.dumps(data))


@pytest.fixture()
def internet(monkeypatch):
    """[address start] → what it answers; everything else isn't there."""
    sites, asked = {}, []

    def get(client, url, headers=None):
        asked.append(url)
        return url, next((text for start, text in sorted(sites.items(), key=lambda s: -len(s[0])) if url.startswith(start)), "")
    monkeypatch.setattr(creator_site, "_get", get)
    monkeypatch.setattr(web, "fetch", lambda url: get(None, url))
    sites["asked"] = asked
    return sites


def post(caption, author="shred", platform="instagram"):
    return social.Post(url="https://www.instagram.com/p/ABC/", platform=platform, caption=caption, author=author, image_url="https://x/p.jpg")


@pytest.mark.parametrize("text,yes", [
    ("Lamb kabobs 🔥 Full recipe on my website!", True), ("Recipe: link in bio", True), ("Get the recipe at the link in my profile", True), ("RECIPE IS ON THE BLOG", True),
    ("Kabobs! Recipe at shredhappens.com", True), ("check out my website for more", True),
    ("Cook the onion in the pan.Co ver it", False), ("Follow @someone.com for more", False), ("The best kabobs ever", False), ("Mail me: cook@food.com", False), ("", False)])
def test_when_a_caption_points_elsewhere(text, yes):
    assert creator_site.points(text) is yes


@pytest.mark.parametrize("one,other,yes", [
    ("Homemade Kabobs with Garlicky Sauce", "Kabobs with Garlicky Sauce (Easy!)", True), ("Lamb kabobs", "Lamb Kabob Recipe", True), ("Tiramisu", "The Best Tiramisu", True),
    ("Lamb kabobs", "Chicken kabobs", False), ("Tiramisu", "Strawberry Tiramisu", False), ("Chicken", "Chicken Soup", False), ("Garlic bread", "About us", False),
    ("Chicken soup", "27 chicken soup, stew, curry, pasta, rice and salad dinners", False)])
def test_when_two_names_are_one_dish(one, other, yes):
    assert (creator_site.alike(one, other) > 0) is yes


def test_through_the_profile_and_the_sites_own_search(internet):
    internet["https://www.instagram.com/api/v1/users/web_profile_info/?username=shred"] = json.dumps({"data": {"user": {"external_url": "https://shredexample.com/"}}})
    internet["https://shredexample.com/wp-json/wp/v2/search"] = json.dumps([
        {"url": "https://shredexample.com/chicken-kabobs", "title": "Chicken Kabobs"}, {"url": "https://shredexample.com/lamb-kabobs", "title": "Lamb Kabobs &#038; Garlic Sauce"}])
    internet["https://shredexample.com/lamb-kabobs"] = page("Lamb Kabobs & Garlic Sauce")
    recipe = pipeline._read_social(post("Lamb kabobs with garlic sauce 🔥🔥\n\nFull recipe: link in bio #kabob"), "instagram", None)
    assert recipe["title"] == "Lamb Kabobs & Garlic Sauce" and recipe["source_kind"] == "instagram" and recipe["source_url"] == "https://www.instagram.com/p/ABC/"
    assert recipe["author"] == "shred" and "Full recipe from https://shredexample.com/lamb-kabobs" in recipe["notes"] and "page" not in recipe


def test_through_a_page_of_links(internet):
    internet["https://www.tiktok.com/@shred"] = '{"bioLink":{"link":"linktr.ee\\u002Fshred","risk":0}}'
    internet["https://linktr.ee/shred"] = '<a href="https://www.instagram.com/shred">Instagram</a><a href="https://amazon.com/x">Lamb kabob skewers</a><a href="https://other.example.com/">My website</a>'
    internet["https://other.example.com/?s="] = '<a href="/about">About</a><a href="https://other.example.com/2026/kabobs/">Lamb kabobs</a>'
    internet["https://other.example.com/2026/kabobs/"] = page("Lamb kabobs")
    found = creator_site.find(post("Lamb kabobs, link in bio", platform="tiktok"), ["Lamb kabobs"])
    assert found["page"] == "https://other.example.com/2026/kabobs/"


def test_another_dish_is_never_taken(internet):
    internet["https://shredexample.com/wp-json/wp/v2/search"] = json.dumps([{"url": "https://shredexample.com/chicken-kabobs", "title": "Chicken Kabobs"}])
    internet["https://shredexample.com/chicken-kabobs"] = page("Chicken Kabobs")
    assert creator_site.find(post("Lamb kabobs at shredexample.com"), ["Lamb kabobs"]) is None


def test_a_caption_with_the_recipe_in_it_asks_nobody(internet, monkeypatch):
    caption = "Lamb kabobs, more on my website\n\nIngredients:\n- 500 g lamb mince\n- 1 onion\n- 2 tsp salt\n\nMethod:\n1. Mix it all.\n2. Grill for 10 minutes."
    monkeypatch.setattr(pipeline, "_structure", lambda *a, **k: {"title": "Lamb kabobs", "ingredients": [{"text": "1 onion"}], "steps": []})
    pipeline._read_social(post(caption), "instagram", None)
    assert internet["asked"] == []


def test_the_name_can_come_from_the_video(internet, monkeypatch):
    internet["https://shredexample.com/wp-json/wp/v2/search"] = json.dumps([{"url": "https://shredexample.com/lamb-kabobs", "title": "Lamb Kabobs"}])
    internet["https://shredexample.com/lamb-kabobs"] = page("Lamb Kabobs")
    monkeypatch.setattr(pipeline, "_structure", lambda *a, **k: {"title": "Lamb kabobs", "ingredients": [{"text": "some lamb"}], "steps": []})
    recipe = pipeline._read_social(post("You asked for it! shredexample.com"), "instagram", None)
    assert [i["text"] for i in recipe["ingredients"]] == ["500 g lamb mince", "1 onion"]


def test_the_cookies_somebody_signed_in_with(monkeypatch, tmp_path):
    file = tmp_path / "c.txt"
    file.write_text("# Netscape HTTP Cookie File\n.instagram.com\tTRUE\t/\tTRUE\t0\tsessionid\tabc\n.other.com\tTRUE\t/\tTRUE\t0\tx\ty\n")
    monkeypatch.setattr(creator_site.logins, "current", lambda platform: file)
    assert creator_site._cookies("instagram") == {"sessionid": "abc"}
