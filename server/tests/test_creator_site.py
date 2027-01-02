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
    ("Full recipes on my website", True), ("Kabobs! Recipe at shredhappens.com", True), ("check out my website for more", True),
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


# the reel this went wrong with: no recipe data on the page, a story for a caption, the address only said out loud, and the
# talk on the screen a word at a time

NO_DATA = """<html><head><title>{0}</title><meta property="og:image" content="https://pearl.example/p.jpg"></head><body><main><h1>{0}</h1>
<h2>Ingredients</h2><h3>For the meatballs</h3><ul><li><span>minced beef</span><span>400 g</span></li><li><span>parmesan, grated</span><span>50 g</span></li></ul>
<h3>For the sauce</h3><ul><li><span>sun-dried tomatoes in oil</span><span>125 g</span></li><li>baby spinach 80 g</li><li>red chili flakes</li><li>Italian seasoning</li></ul></main></body></html>"""
STORY = "If I could only make one more dinner for my husband, it would be this one.\n\nIt freezes perfectly.\n#marrymemeatballs #freezermeals #comfortfood"
HAVE = ["Italian-style herb seasoning", "chilli flakes", "sun-dried tomatoes", "parmesan", "spinach", "the meatballs", "a loaf of bread"]


@pytest.fixture()
def pearl(internet, monkeypatch):
    root = "https://pearlskitchenco.com"
    titles = {"swedish-meatballs": "Swedish Meatballs", "the-og-italian-meatballs": "The OG Italian Meatballs", "tuscan-style-marry-me-meatballs": "Tuscan-Style (Marry Me) Meatballs"}
    internet[f"{root}/wp-json/wp/v2/search"] = json.dumps([{"url": f"{root}/recipe/{slug}/", "title": title} for slug, title in titles.items()])
    for slug, title in titles.items():
        internet[f"{root}/recipe/{slug}/"] = NO_DATA.format(title) if slug.startswith("tuscan") else page(title, ("400 g minced beef", "1 egg", "2 tbsp flour"))
    monkeypatch.setattr(pipeline, "_ai_on", lambda: True)
    monkeypatch.setattr(pipeline.settings, "transcribe_enabled", lambda: True)
    monkeypatch.setattr(pipeline.videos, "path", lambda name: name)
    monkeypatch.setattr(pipeline, "_look", lambda *a: "one\nmore\nkitchen\nCo.com")

    def read(text, hint=""):
        if "For the sauce" in text:
            return {"title": "Tuscan-Style (Marry Me) Meatballs", "steps": [], "notes": "", "ingredients": [{"text": t, "group": None} for t in ("400 g minced beef", "50 g parmesan", "125 g sun-dried tomatoes", "80 g baby spinach")]}
        return {"title": "Creamy Italian Meatballs", "steps": [{"text": "Fry."}], "notes": "", "ingredients": [{"text": t, "group": None} for t in HAVE]}
    monkeypatch.setattr(pipeline.ai, "structure_recipe", read)
    return internet


@pytest.mark.parametrize("author,said", [("pearlskitchenco", "It freezes perfectly."), ("pearlhzll", "Full recipes on Pearl's Kitchen Co.com"), ("pearlhzll", "Full recipes on Perl's Kitchen Code.com")])
def test_a_reel_that_only_says_where_the_recipe_is(pearl, monkeypatch, author, said):
    monkeypatch.setattr(social, "transcribe", lambda path: said)
    recipe = pipeline._read_social(post(STORY, author), "instagram", "v.mp4")
    assert recipe["title"] == "Tuscan-Style (Marry Me) Meatballs" and recipe["ingredients"][0]["text"] == "400 g minced beef"
    assert recipe["image_url"] == "https://pearl.example/p.jpg" and recipe["source_kind"] == "instagram"


def test_when_the_site_has_only_other_meatballs(pearl, monkeypatch):
    for address in [a for a in pearl if "tuscan" in a]:
        del pearl[address]
    monkeypatch.setattr(social, "transcribe", lambda path: "Full recipes on Pearl's Kitchen Co.com")
    assert pipeline._read_social(post(STORY, "pearlhzll"), "instagram", "v.mp4")["title"] == "Creamy Italian Meatballs"


def test_subtitles_a_word_at_a_time_are_no_recipe():
    from app import ai, screen
    shown = ["one", "more", "house", "husband", "every", "same", "having", "beef", "garlic", "2 tbsp butter", "Italian Style Herb Seasoning", "180C"]
    assert screen.without_subtitles(shown) == ["2 tbsp butter", "Italian Style Herb Seasoning", "180C"]
    assert screen.without_subtitles(["garlic", "onion", "salt", "enjoy"]) == ["garlic", "onion", "salt", "enjoy"]
    assert ai._notes("one\nmore\nhouse\nhusband\nevery\nIt freezes perfectly.") == "It freezes perfectly."
    assert ai._notes("Delicious!\nFreezes well.") == "Delicious!\nFreezes well."


def test_a_site_that_trips_it_up_costs_nothing(pearl, monkeypatch):
    def broken(*_):
        raise RuntimeError("something nobody thought of")
    monkeypatch.setattr(creator_site, "_sites", broken)
    monkeypatch.setattr(social, "transcribe", lambda path: "Full recipes on my website")
    assert pipeline._read_social(post(STORY), "instagram", "v.mp4")["title"] == "Creamy Italian Meatballs"


# a creator whose recipes are on Provecho: the list is in the page's data, and a recipe can be locked

def shelf(internet, *names, text="Ingredients This recipe is locked. Please subscribe to unlock."):
    data = json.dumps({"props": {"pageProps": {"creatorRecipes": {"all": [{"id": f"abcdef{n}", "name": name} for n, name in enumerate(names)]}}}})
    internet["https://www.provecho.co/hungrydylan"] = internet["https://provecho.co/hungrydylan"] = f'<script id="__NEXT_DATA__" type="application/json">{data}</script>'
    for n, name in enumerate(names):
        internet[f"https://www.provecho.co/platform/recipe/abcdef{n}"] = f"<title>{name}</title><body><h1>{name}</h1><p>1 hr 15 min</p><p>8 sticks</p><p>{text}</p></body>"


def watched(monkeypatch, recipe):
    monkeypatch.setattr(pipeline, "_structure", lambda *a, **k: recipe and json.loads(json.dumps(recipe)))
    pipeline.quota.begin_import(0)


STICKS = {"title": "Hot honey mozzarella sticks", "notes": "", "ingredients": [{"text": "mozzarella"}, {"text": "hot honey"}], "steps": [{"text": "Fry."}]}


@pytest.mark.parametrize("links", [["https://provecho.co/hungrydylan", "https://kit.example/ebook"], []])  # []: Instagram didn't show the profile
def test_a_locked_recipe_is_told_and_the_post_is_read(app_module, internet, monkeypatch, links):
    monkeypatch.setattr(creator_site, "profile_links", lambda platform, name: links)
    shelf(internet, "Fried Mac & Cheese Balls", "Hot Honey Garlic Mozzarella Sticks 😍")
    watched(monkeypatch, STICKS)
    recipe = pipeline._read_social(post("HOT HONEY MOZZARELLA STICKS\nRecipe: link in bio", author="hungrydylan"), "instagram", None)
    assert recipe["steps"] and recipe["notes"] == "The full recipe, for subscribers: https://www.provecho.co/platform/recipe/abcdef1"
    assert "only for paying subscribers" in pipeline.quota.notes() and pipeline.quota.worth_a_look()
    assert internet["asked"].count("https://www.provecho.co/platform/recipe/abcdef1") == 1  # not looked for twice


def test_a_locked_recipe_the_post_says_nothing_about(app_module, internet, monkeypatch):
    monkeypatch.setattr(creator_site, "profile_links", lambda platform, name: ["https://provecho.co/hungrydylan"])
    shelf(internet, "Hot Honey Garlic Mozzarella Sticks")
    watched(monkeypatch, None)
    with pytest.raises(pipeline.ImportFailed, match="only for paying subscribers of provecho.co"):
        pipeline._read_social(post("HOT HONEY MOZZARELLA STICKS\nRecipe: link in bio", author="hungrydylan"), "instagram", None)


def test_a_free_recipe_there_is_taken(app_module, internet, monkeypatch):
    monkeypatch.setattr(creator_site, "profile_links", lambda platform, name: ["https://linktr.ee/hungrydylan"])
    internet["https://linktr.ee/hungrydylan"] = '<script>{"links":[{"title":"Ebook","url":"https:\\u002F\\u002Fkit.example\\u002Febook"},{"title":"Recipes","url":"https:\\u002F\\u002Fprovecho.co\\u002Fhungrydylan"}]}</script>'
    shelf(internet, "Hot Honey Garlic Mozzarella Sticks")
    internet["https://www.provecho.co/platform/recipe/abcdef0"] = page("Hot Honey Garlic Mozzarella Sticks", ("200 g mozzarella", "3 tbsp honey"))
    recipe = pipeline._read_social(post("HOT HONEY MOZZARELLA STICKS\nRecipe: link in bio", author="hungrydylan"), "instagram", None)
    assert [line["text"] for line in recipe["ingredients"]] == ["200 g mozzarella", "3 tbsp honey"]


def test_a_page_that_only_asks_to_subscribe_isnt_locked():
    assert creator_site.locked("Kabobs\nThis recipe is locked. Please subscribe to unlock.") and not creator_site.locked("Kabobs\n400 g beef\n1 onion")
    assert not creator_site.locked("Kabobs\n400 g beef\n1 onion\n2 tsp salt\n1 egg\nSubscribe to see my newsletter")


def test_a_link_to_a_locked_recipe_says_so():
    with pytest.raises(pipeline.ImportFailed, match="locked: provecho.co only shows it"):
        pipeline._import_page("https://www.provecho.co/platform/recipe/abcdef0", "<title>Sticks</title><body><h1>Sticks</h1><p>This recipe is locked. Please subscribe to unlock.</p></body>")


# "Comment KEBAB and I'll send you the recipe"

@pytest.mark.parametrize("words,word", [
    ("The best kebab ever. Comment KEBAB and I'll send you the recipe!", "KEBAB"),
    ('Want it? Comment "Garlic dip" for the recipe', "Garlic dip"),
    ("Comment the word “toum” below and I'll DM you the link", "toum"),
    ("comment recipe and I'll send it to you", ""),
    ("DM me for the full recipe", ""), ("برای دستورش کلمه «کباب» رو کامنت کن تا برات بفرستم", "کباب"), ("دستور پخت داخل کپشن", None),
    ("So good. Let me know in the comments what you think of this recipe", None),
    ("The full recipe is below. Leave a comment!", None),
    ("Recipe: 1 onion, 2 eggs", None)])
def test_what_to_comment_for_the_recipe(words, word):
    assert pipeline.word_to_comment(words) == word


def test_a_video_whose_recipe_is_sent_later_is_kept(app_module, internet, monkeypatch):
    monkeypatch.setattr(creator_site, "find", lambda *a, **k: None)
    monkeypatch.setattr(pipeline, "_ai_on", lambda: False)
    watched(monkeypatch, None)
    asks = post("Smoky kebab bowls\nComment KEBAB and I'll send you the recipe", author="grill")
    recipe = pipeline._read_social(asks, "instagram", "video.mp4")
    assert recipe["title"] == "Smoky kebab bowls" and recipe["ingredients"] == [] and recipe["notes"] == "The full recipe is sent to whoever comments “KEBAB” under the post."
    assert "“Paste the recipe”" in pipeline.quota.notes() and recipe["source_url"] == asks.url
    with pytest.raises(pipeline.ImportFailed):
        pipeline._read_social(post("Smoky kebab bowls, so good", author="grill"), "instagram", "video.mp4")
