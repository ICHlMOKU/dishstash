import json

from fractions import Fraction

import httpx

from app import ingredients
from app.importers import social, web
from app.text_parser import has_recipe, parse_text


def test_parse_numbers():
    assert ingredients.parse_number("1 1/2") == Fraction(3, 2)
    assert ingredients.parse_number("1½") == Fraction(3, 2)
    assert ingredients.parse_number("0,5") == Fraction(1, 2)
    assert ingredients.parse_number("abc") is None


def test_grocery_lines_and_aisles():
    line = ingredients.to_grocery("4 cloves garlic, crushed")
    assert line.name == "garlic"
    assert line.amount == "4 cloves"
    assert ingredients.categorize("garlic") == "Fruit & veg"
    assert ingredients.categorize("garlic powder") == "Herbs & spices"
    assert ingredients.categorize("chicken thighs") == "Meat & seafood"
    assert ingredients.categorize("Greek yoghurt") == "Dairy & eggs"
    assert ingredients.categorize("basmati rice") == "Pantry"
    assert ingredients.categorize("red bell pepper") == "Fruit & veg"
    assert ingredients.categorize("frozen peas") == "Frozen"
    merged = ingredients.merge_amounts("2 cups", ingredients.to_grocery("1 cup rice"))
    assert merged == "3 cups"
    assert ingredients.merge_amounts("200 g", ingredients.to_grocery("2 cups flour")) is None


def test_persian_units_on_the_grocery_list():
    # "۳۵۰گرم چرخ کرده" used to land on the list as "350 · گرم چرخ کرده"
    assert (lambda g: (g.name, g.amount))(ingredients.to_grocery("۳۵۰گرم چرخ کرده")) == ("چرخ کرده", "350 g")
    assert (lambda g: (g.name, g.amount))(ingredients.to_grocery("۲ قاشق غذاخوری رب گوجه")) == ("رب گوجه", "2 tbsp")
    assert (lambda g: (g.name, g.amount))(ingredients.to_grocery("1 پیمانه برنج", 2)) == ("برنج", "2 cups")
    assert (lambda g: (g.name, g.amount))(ingredients.to_grocery("۳ حبه سیر")) == ("سیر", "3 cloves")


def test_caption_with_headings():
    caption = (
        "Crispy Garlic Chicken 🍗🔥 Ready in 30 minutes!\n\nIngredients:\n- 6 chicken thighs\n- 4 tbsp butter\n"
        "- Salt to taste\n\nMethod:\n1. Preheat oven to 200C.\n2. Sear the chicken for 6 minutes until golden.\n"
        "3. Roast for 20 minutes.\n\nServes 4 | Prep 10 min | Cook 25 min\n#chicken #dinner"
    )
    recipe = parse_text(caption)
    assert recipe["title"] == "Crispy Garlic Chicken"
    assert [i["text"] for i in recipe["ingredients"]] == ["6 chicken thighs", "4 tbsp butter", "Salt to taste"]
    assert len(recipe["steps"]) == 3
    assert recipe["servings"] == 4
    assert recipe["prep_minutes"] == 10
    assert recipe["cook_minutes"] == 25
    assert has_recipe(recipe)


def test_caption_inline_list_and_promo():
    caption = (
        "The BEST lemon pasta 🍋 save this for later!!\n"
        "You'll need: 250g spaghetti, 1 lemon, 50g parmesan, 3 tbsp butter\n"
        "Cook the pasta until al dente. Melt the butter with the lemon zest. Toss everything together.\n"
        "Follow @pastaqueen for more 💛"
    )
    recipe = parse_text(caption)
    assert recipe["title"] == "The BEST lemon pasta"
    assert len(recipe["ingredients"]) == 4
    assert len(recipe["steps"]) == 3
    assert all("Follow" not in s["text"] for s in recipe["steps"])


def test_groups_without_headings():
    text = (
        "Tahdig\nFor the rice:\n2 cups basmati rice\n2 tbsp salt\nFor the crust:\n3 tbsp oil\n"
        "Rinse the rice until the water runs clear and soak for one hour.\n"
    )
    recipe = parse_text(text)
    groups = [i["group"] for i in recipe["ingredients"]]
    assert groups == ["Rice", "Rice", "Crust"]


def test_website_schema(fixture_text):
    recipe = web.from_html(fixture_text("recipe_page.html"), "https://example.com/shawarma")
    assert recipe["title"] == "Chicken Shawarma Bowls"
    assert len(recipe["ingredients"]) == 8
    assert len(recipe["steps"]) == 4
    assert recipe["servings"] == 4
    assert recipe["prep_minutes"] == 20
    assert recipe["cook_minutes"] == 25
    assert recipe["total_minutes"] == 45
    assert recipe["nutrition"]["Calories"] == "620 kcal"
    assert recipe["image_url"] == "https://example.com/images/shawarma.jpg"
    assert recipe["author"] == "Sam Cook"


def test_website_without_schema(fixture_text):
    html = fixture_text("plain_page.html")
    assert web.from_html(html, "https://example.com/pancakes") is None
    text = web.page_text(html)
    recipe = parse_text(text, title_hint=web.page_meta(html)["title"])
    assert recipe["title"] == "Grandma's Pancakes"
    assert len(recipe["ingredients"]) == 5
    assert len(recipe["steps"]) == 3


class FakeResponse:
    def __init__(self, text, status=200, url="https://www.instagram.com/"):
        self.text = text
        self.status_code = status
        self.headers = {}
        self.request = httpx.Request("GET", url)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def iter_bytes(self, size=None):
        yield self.text.encode()


class FakeClient:
    def __init__(self, pages):
        self.pages = pages

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def stream(self, method, url, headers=None):
        self.last_headers = headers or {}
        for key, text in self.pages.items():
            if key in url:
                return FakeResponse(text, url=url)
        return FakeResponse("", 404, url)


def test_instagram_caption(monkeypatch, fixture_text):
    monkeypatch.setattr(social, "_ytdlp_info", lambda url, platform: None)
    monkeypatch.setattr(social, "_client", lambda: FakeClient({"/embed/captioned/": fixture_text("instagram_embed.html")}))
    post = social.fetch_post("https://www.instagram.com/reel/ABC123xyz/?igsh=abc", "instagram")
    assert post.author == "saffron.kitchen"
    assert post.image_url.startswith("https://scontent.cdninstagram.com/")
    assert "&amp;" not in post.image_url
    recipe = parse_text(post.caption)
    assert recipe["title"] == "Joojeh Kabab"
    assert len(recipe["ingredients"]) == 5
    assert len(recipe["steps"]) == 3


def test_tiktok_oembed(monkeypatch):
    monkeypatch.setattr(social, "_ytdlp_info", lambda url, platform: None)
    payload = '{"title": "Easy fried rice 🍳 Ingredients: 2 cups cooked rice, 2 eggs, 2 tbsp soy sauce, 1 cup frozen peas", "author_name": "wokstar", "thumbnail_url": "https://p16.tiktokcdn.com/thumb.jpeg"}'
    monkeypatch.setattr(social, "_client", lambda: FakeClient({"/oembed": payload}))
    post = social.fetch_post("https://www.tiktok.com/@wokstar/video/7300000000000000000", "tiktok")
    assert post.author == "wokstar"
    recipe = parse_text(post.caption)
    assert len(recipe["ingredients"]) == 4


def test_facebook_share_link_is_read_like_a_browser_without_signing_in(monkeypatch, tmp_path, fixture_text):
    from app import logins

    client = FakeClient({"facebook.com/share/r/1CjRi8rC7c": fixture_text("facebook_share.html")})
    monkeypatch.setattr(social, "_client", lambda: client)
    monkeypatch.setattr(logins, "current", lambda platform: (tmp_path / f"{platform}_cookies.txt") if (tmp_path / f"{platform}_cookies.txt").exists() else None)

    def no_ytdlp(url, platform):
        raise AssertionError("without a Facebook sign-in yt-dlp finds no video, so it isn't asked")

    monkeypatch.setattr(social, "_ytdlp_info", no_ytdlp)
    post = social.fetch_post("https://www.facebook.com/share/r/1CjRi8rC7c/", "facebook")
    assert client.last_headers["Sec-Fetch-Mode"] == "navigate"  # without it Facebook answers 400
    assert post.url == "https://www.facebook.com/reel/2372125616952366/"
    assert post.author == "Coffee Drinks Daily"
    assert post.caption.startswith("One little teaspoon of butter")
    assert "6 oz milk $0.24" in post.caption and "| Facebook" not in post.caption  # the whole caption, from og:title
    assert post.is_video and post.video_url.startswith("https://video.fbne3-1.fna.fbcdn.net/") and "&oh=" in post.video_url
    assert post.image_url.startswith("https://scontent.fbne3-1.fna.fbcdn.net/")
    assert not social._is_short_link("https://www.facebook.com/share/r/1CjRi8rC7c/")


def test_a_facebook_page_without_its_video_is_asked_for_the_player(monkeypatch, fixture_text):
    """Issue #1: now and then the page has everything but og:video, and a spoken recipe couldn't be read."""
    from app import logins

    whole = fixture_text("facebook_share.html")
    page = whole.replace('"og:video', '"og:not-there')
    assert page != whole
    monkeypatch.setattr(logins, "current", lambda platform: None)
    share = "https://www.facebook.com/share/r/1CjRi8rC7c/"
    asked = []

    class Web(FakeClient):
        def stream(self, method, url, headers=None):
            asked.append(url)
            return super().stream(method, url, headers)

    def read(player, page=page):
        asked.clear()
        pages = {"facebook.com/share/r/": page} | ({"plugins/video.php?href=https%3A%2F%2Fwww.facebook.com%2Freel%2F2372125616952366%2F": player} if player else {})
        monkeypatch.setattr(social, "_client", lambda: Web(pages))
        post = social.fetch_post(share, "facebook")
        assert post.is_video and post.caption.startswith("One little teaspoon of butter")  # the rest is still the page's
        return post.video_url

    hd, sd = (rf'"{name}":"https:\/\/video.xx.fbcdn.net\/{name}.mp4?a=1\u0026oh=2"' for name in ("hd_src", "sd_src"))
    assert read("{" + hd + "," + sd + "}") == "https://video.xx.fbcdn.net/sd_src.mp4?a=1&oh=2"
    assert read("{" + hd + ',"sd_src":null}') == "https://video.xx.fbcdn.net/hd_src.mp4?a=1&oh=2"
    # anything that is no web address, a broken one, or no player at all leaves the post as it was
    for player in (r'{"sd_src":"file:\/\/\/etc\/passwd"}', r'{"sd_src":"https:\q"}', "<html>Video unavailable</html>", ""):
        assert read(player) == ""
    read("", whole)
    assert len(asked) == 1, "a page with its video isn't asked about twice"


def test_facebook_with_a_sign_in_also_asks_ytdlp_and_keeps_the_video_link(monkeypatch, tmp_path, fixture_text):
    from app import logins

    client = FakeClient({"facebook.com/share/r/": fixture_text("facebook_share.html")})
    monkeypatch.setattr(social, "_client", lambda: client)
    monkeypatch.setattr(logins, "current", lambda platform: (tmp_path / f"{platform}_cookies.txt") if (tmp_path / f"{platform}_cookies.txt").exists() else None)
    (tmp_path / "facebook_cookies.txt").write_text(
        "# Netscape HTTP Cookie File\n.facebook.com\tTRUE\t/\tTRUE\t4102444800\tc_user\t1000123\n"
    )
    asked = []
    long_description = "One little teaspoon of butter totally changes the game! " * 8

    def ytdlp(url, platform):
        asked.append(url)
        return {"description": long_description, "uploader": "Coffee Drinks Daily", "duration": 31, "formats": [{}]}

    monkeypatch.setattr(social, "_ytdlp_info", ytdlp)
    post = social.fetch_post("https://www.facebook.com/share/r/1CjRi8rC7c/", "facebook")
    assert asked == ["https://www.facebook.com/reel/2372125616952366/"]  # the real address, not the share link
    assert [c.name for c in client.cookies] == ["c_user"]  # the page was opened signed in
    assert post.caption == long_description.strip()
    assert post.video_url.startswith("https://video.fbne3-1.fna.fbcdn.net/")  # kept from the page


def test_a_facebook_login_page_is_not_taken_for_the_post(monkeypatch, tmp_path):
    from app import logins

    monkeypatch.setattr(social, "_client", lambda: FakeClient({"facebook.com": "<html><head><title>Log in to Facebook</title></head></html>"}))
    monkeypatch.setattr(logins, "current", lambda platform: (tmp_path / f"{platform}_cookies.txt") if (tmp_path / f"{platform}_cookies.txt").exists() else None)
    assert social._facebook_page("https://www.facebook.com/share/r/X/") is None


def test_platform_detection():
    assert social.platform_of("https://www.instagram.com/p/xyz/") == "instagram"
    assert social.platform_of("https://vm.tiktok.com/ZMabc/") == "tiktok"
    assert social.platform_of("https://youtu.be/abc") == "youtube"
    assert social.platform_of("https://pin.it/abc") == "pinterest"
    assert social.platform_of("https://www.recipetineats.com/x") is None


PERSIAN_CAPTION = (
    "این کباب دو رنگ رو واسه هر کسی درست کنی دلشو می‌بری😍\n@food_.arezou\n\n"
    "برای کوبیده مرغ✅👇\nنصف یک سینه مرغ کامل و یک عدد ران کامل\nجعفری یک فنجون خرد شده\n"
    "برای کوبیده ✅👇\n۳۵۰گرم چرخ کرده\n#آشپزی #کباب"
)
VIDEO_LINK = "https://instagram.fbne3-1.fna.fbcdn.net/o1/v/t2/f2/m86/AQM9iWCH.mp4?_nc_cat=102&oh=00_x"


def embed_page_with_context_json() -> str:
    """Instagram's embed page as served in Dec 2026: the post's data is JSON text inside a ServerJS script."""
    context = {
        "context": {"type": "GraphVideo", "shortcode": "Ddyg27bohEr", "copyright_blocked": False},
        "gql_data": {
            "shortcode_media": {
                "__typename": "GraphVideo",
                "shortcode": "Ddyg27bohEr",
                "is_video": True,
                "display_url": "https://instagram.fbne3-1.fna.fbcdn.net/v/t51.71878-15/825326474_n.jpg?stp=dst",
                "video_url": VIDEO_LINK,
                "owner": {"username": "food_.arezou", "edge_followed_by": {"count": 354528}},
                "edge_media_to_caption": {"edges": [{"node": {"text": PERSIAN_CAPTION}}]},
            }
        },
    }
    inner = json.dumps(context, ensure_ascii=False).replace("/", "\\/")
    server_js = json.dumps({"isSidecar": False, "contextJSON": inner}, ensure_ascii=False)
    return (
        '<html><body><div class="Embed">Instagram</div>'
        f'<script>requireLazy(["ServerJS"],function(ServerJS){{var s=(new ServerJS());s.handle({server_js});}});</script>'
        "</body></html>"
    )


def test_persian_caption_without_ai_keeps_every_part():
    # Without Ollama the simple reader must still keep both parts of the two-colour kebab
    # (it used to keep one line and push the chicken part into the description).
    recipe = parse_text(PERSIAN_CAPTION)
    assert recipe["title"] == "این کباب دو رنگ رو واسه هر کسی درست کنی دلشو می‌بری"
    assert [(i["text"], i["group"]) for i in recipe["ingredients"]] == [
        ("نصف یک سینه مرغ کامل و یک عدد ران کامل", "کوبیده مرغ"),
        ("جعفری یک فنجون خرد شده", "کوبیده مرغ"),
        ("۳۵۰گرم چرخ کرده", "کوبیده"),
    ]
    assert recipe["description"] == ""


def test_persian_method_and_tips_without_ai():
    text = (
        "کوکو سبزی\nمواد لازم:\nسبزی کوکو ۵۰۰ گرم\nتخم مرغ ۴ عدد\n"
        "طرز تهیه 👇\nسبزی را با تخم مرغ هم بزنید و در تابه سرخ کنید\n❌نکات مهم❌\nتابه باید داغ باشد"
    )
    recipe = parse_text(text)
    assert recipe["title"] == "کوکو سبزی"
    assert [(i["text"], i["group"]) for i in recipe["ingredients"]] == [("سبزی کوکو ۵۰۰ گرم", None), ("تخم مرغ ۴ عدد", None)]
    assert [s["text"] for s in recipe["steps"]] == ["سبزی را با تخم مرغ هم بزنید و در تابه سرخ کنید"]
    assert recipe["notes"] == "تابه باید داغ باشد"


def test_instagram_embed_json_gives_caption_picture_and_video(monkeypatch):
    calls = []
    client = FakeClient({"/embed/captioned/": embed_page_with_context_json()})
    monkeypatch.setattr(social, "_ytdlp_info", lambda url, platform: calls.append(url))
    monkeypatch.setattr(social, "_client", lambda: client)
    post = social.fetch_post("https://www.instagram.com/reel/Ddyg27bohEr/?igsh=abc", "instagram")
    assert client.last_headers.get("Sec-Fetch-Mode") == "navigate"  # without it Instagram leaves the data out
    assert post.caption == PERSIAN_CAPTION
    assert post.author == "food_.arezou"
    assert post.is_video is True
    assert post.video_url == VIDEO_LINK
    assert post.image_url.startswith("https://instagram.fbne3-1.fna.fbcdn.net/v/")
    assert calls == []  # no sign-in needed, so yt-dlp is not tried


def test_open_graph_caption_without_likes_prefix(monkeypatch):
    page = (
        '<html><head><meta property="og:description" content="food_.arezou on September 27, 2026: &quot;'
        'این کباب دو رنگ&#10;برای کوبیده مرغ&quot;." />'
        '<meta property="og:image" content="https://scontent.cdninstagram.com/x.jpg" /></head></html>'
    )

    class OGClient(FakeClient):
        pass

    monkeypatch.setattr(social.httpx, "Client", lambda **kwargs: OGClient({"instagram.com": page}))
    post = social._open_graph("https://www.instagram.com/p/Ddyg27bohEr/", "instagram")
    assert post.author == "food_.arezou"
    assert post.caption == "این کباب دو رنگ\nبرای کوبیده مرغ"


class StreamResponse:
    def __init__(self, data: bytes, status_code: int = 200):
        self.data = data
        self.status_code = status_code

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def iter_bytes(self, size):
        for i in range(0, len(self.data), size):
            yield self.data[i:i + size]


class StreamClient(FakeClient):
    def __init__(self, data: bytes):
        super().__init__({})
        self.data = data
        self.asked = []

    def stream(self, method, url):
        self.asked.append(url)
        return StreamResponse(self.data)


def test_video_is_saved_from_its_link_without_ytdlp(monkeypatch):
    from app import db, videos

    data = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 5000
    client = StreamClient(data)
    monkeypatch.setattr(videos.httpx, "Client", lambda **kwargs: client)
    monkeypatch.setattr(videos, "download_with_ytdlp", lambda *a: (_ for _ in ()).throw(AssertionError("yt-dlp used")))
    name = videos.fetch("https://www.instagram.com/p/Ddyg27bohEr/", "instagram", VIDEO_LINK)
    assert name and name.endswith(".mp4")
    assert (db.VIDEO_DIR / name).read_bytes() == data
    assert client.asked == [VIDEO_LINK]
    videos.delete(name)
    assert not (db.VIDEO_DIR / name).exists()


def test_speech_is_written_down_from_the_saved_video(monkeypatch, tmp_path):
    media = tmp_path / "media.mp4"
    media.write_bytes(b"\x00\x00\x00\x18ftypmp42")

    class Segment:
        def __init__(self, text, start, end):
            self.text, self.start, self.end = text, start, end

    class Info:
        language = "fa"

    class Model:
        def transcribe(self, path, **kwargs):
            assert path == str(media)
            return iter([Segment(" حرارت از اول بالا ", 0.5, 3.0), Segment("بعد کره و زعفران", 3.0, 6.0)]), Info()

    monkeypatch.setattr(social, "_get_whisper", lambda: Model())
    assert social.transcribe(media) == "حرارت از اول بالا بعد کره و زعفران"
    assert [(start, end) for start, end, _ in social.heard("media.mp4")] == [(0.5, 3.0), (3.0, 6.0)]
    assert social.heard("media.mp4") is None  # handed over once


def test_language_rule():
    from app.ai import language_rule

    assert "Persian (Farsi)" in language_rule(PERSIAN_CAPTION)
    assert "Arabic" in language_rule("كباب الدجاج مع الأرز والزعفران")
    assert language_rule("Mix the flour and sugar") == "Write everything in the language of the text."


def test_caption_parts_are_found():
    from app.parts import SPOKEN_HEADING, has_several_parts, split_parts

    caption = PERSIAN_CAPTION + "\n❌نکات مهم❌\nبعد از پنج دقیقه زیر و رو کنید"
    found = split_parts(caption + f"\n\n{SPOKEN_HEADING}\nاول حرارت بالا")
    assert [(p.name, p.kind) for p in found] == [
        ("کوبیده مرغ", "part"), ("کوبیده", "part"), ("نکات مهم", "tips"), ("the video", "method"),
    ]
    assert found[1].text == "۳۵۰گرم چرخ کرده"  # hashtags and @mentions are left out
    assert has_several_parts(found)

    english = "Chicken bowl!\nFor the chicken:\n500g chicken thigh\nFor the sauce 👇\n3 tbsp mayo\nMethod\nCook 6 min per side."
    assert [(p.name, p.kind) for p in split_parts(english)] == [("chicken", "part"), ("sauce", "part"), ("Method", "method")]
    single = "Pancakes\nIngredients:\n1 cup flour\n1 egg\nMethod:\nMix and fry."
    assert not has_several_parts(split_parts(single))


def test_a_numbered_ingredients_heading_keeps_the_whole_list(fixture_text):
    # Seen 2026-12-18: an Instagram lasagne came back with 8 of its 17 ingredients and no amounts. Its heading
    # "مواد لازم برای ۸ نفر:" has a number, so it wasn't taken for a heading; the list was dropped as the intro,
    # and the tips' sections ("سس قرمز:", "گوشت:", "سس بشامل:") were read as the recipe's parts.
    from app.parts import has_several_parts, heading, split_parts

    caption = fixture_text("lasagne_caption.txt")
    assert heading("مواد لازم برای ۸ نفر:") == "مواد لازم برای ۸ نفر"
    assert heading("برای ۸ نفر") is None  # a number still rules out other headings
    found = split_parts(caption)
    assert [(p.name, p.kind) for p in found] == [("", "part"), ("سس قرمز", "tips"), ("گوشت", "tips"), ("سس بشامل", "tips")]
    assert "پنیر موزارلا ۴۰۰ گرم" in found[0].text and "گوشت گوساله ۸۰۰ گرم" in found[0].text
    assert not has_several_parts(found)  # one ingredient list: the whole caption is read in one go

    # an ingredient list with no heading at all, before tips with sections, is kept too
    no_heading = "Lasagne\n800 g beef\n400 g mozzarella\nTips:\nSauce:\nCook it slowly."
    assert [(p.name, p.kind) for p in split_parts(no_heading)] == [("", "part"), ("Sauce", "tips")]


def test_lasagne_without_ai_keeps_every_ingredient(fixture_text):
    from app import text_parser

    recipe = text_parser.parse_text(fixture_text("lasagne_caption.txt"))
    texts = [item["text"] for item in recipe["ingredients"]]
    assert len(texts) == 17 and texts[0] == "گوشت گوساله ۸۰۰ گرم" and texts[-1] == "پنیر موزارلا ۴۰۰ گرم"
    assert {item["group"] for item in recipe["ingredients"]} == {None}
    assert recipe["servings"] == 8
    assert "سس قرمز" in recipe["notes"] and "سردست گوساله" in recipe["notes"]


def test_lasagne_is_read_by_the_ai_in_one_go_with_the_spoons_explained(monkeypatch, fixture_text):
    from app import ai

    prompts = []

    def fake_chat(prompt, schema, timeout=240.0):
        prompts.append(prompt)
        return {"is_recipe": True, "title": "لازانیا", "servings": 8, "ingredients": [{"text": "گوشت گوساله ۸۰۰ گرم"}],
                "steps": ["پیاز را تفت بده"]}

    monkeypatch.setattr(ai, "_chat", fake_chat)
    recipe = ai.structure_recipe(fixture_text("lasagne_caption.txt"))
    assert len(prompts) == 1
    assert "پنیر موزارلا ۴۰۰ گرم" in prompts[0] and "گوشت گوساله ۸۰۰ گرم" in prompts[0]
    assert "ق‌غ or ق غ means قاشق غذاخوری (tablespoon)" in prompts[0]
    assert recipe["ingredients"] == [{"text": "گوشت گوساله ۸۰۰ گرم", "group": None}]


def test_persian_amounts_after_the_name_and_shortened_spoons():
    from app import ingredients

    def grocery(line):
        found = ingredients.to_grocery(line)
        return found.name, found.amount

    assert grocery("کره ۲۰ گرم") == ("کره", "20 g")
    assert grocery("پیاز نگینی ۲.۵ پیمانه") == ("پیاز نگینی", "2½ cups")
    assert grocery("شیر حدودا ۳ لیوان") == ("شیر", "3 cups")
    assert grocery("آرد گندم ۴ ق‌غ") == ("آرد گندم", "4 tbsp")
    assert grocery("رب گوجه ۳ ق غ") == ("رب گوجه", "3 tbsp")
    assert grocery("نمک ۱ ق‌چ") == ("نمک", "1 tsp")
    assert grocery("ورق لازانیا ۱ بسته") == ("ورق لازانیا", "1 packet")
    assert grocery("۳۵۰گرم چرخ کرده") == ("چرخ کرده", "350 g")
    assert grocery("Oven at 180") == ("Oven at 180", "")  # only Persian lines put the amount last


def test_named_ingredient_groups_keep_their_name_and_cooking_time_is_method():
    # Seen 2026-12-18 on a chicken ham: "Reading 5 parts one at a time: مقدار مواد برای براین, , ادویه‌ها, نکته,
    # زمان پخت و درجه". "مواد اولیه" (the main ingredients) had lost its name, and "زمان پخت و درجه" (cooking
    # time and temperature) was read as ingredients, which made an ingredient "مرغ".
    from app.parts import split_parts
    from app import text_parser

    caption = (
        "ژامبون مرغ خونگی 🍗\nمقدار مواد برای براین:\n۸۰۰ گرم آب\n۵۰ گرم نمک\n۳ برگ بو\n"
        "مواد اولیه:\n۲ تکه سینه مرغ\n۲ ق غ روغن زیتون\nادویه‌ها:\n۲ ق چ پاپریکا\n۱ ق چ فلفل سیاه\n"
        "نکته:\nمرغ رو حداقل ۱۲ ساعت توی براین بذارید.\nزمان پخت و درجه:\nمرغ رو با دمای ۱۸۰ درجه ۳۰ دقیقه بپزید."
    )
    assert [(p.name, p.kind) for p in split_parts(caption)] == [
        ("مقدار مواد برای براین", "part"), ("مواد اولیه", "part"), ("ادویه‌ها", "part"),
        ("نکته", "tips"), ("زمان پخت و درجه", "method"),
    ]
    recipe = text_parser.parse_text(caption)
    groups = [item["group"] for item in recipe["ingredients"]]
    assert "مواد اولیه" in groups and "زمان پخت و درجه" not in groups
    assert not any(item["text"] == "مرغ" for item in recipe["ingredients"])


DIP = """Smoky Chilli Dip 🔥
👉 all my recipes in bio 🔗
—
INGREDIENTS
•½ cup mayo
•1-2 tbsp chilli paste (to taste)
•1 tbsp lime juice
•½ tsp lime zest
•2 small garlic cloves (grated)
•Salt & pepper (to taste)
INSTRUCTIONS
Whisk it all until smooth. Season to taste.
—
#dip"""


def test_a_point_of_a_list_is_no_heading():
    from app.parts import split_parts
    found = split_parts(DIP)
    assert [(part.name, part.kind) for part in found] == [("", "part"), ("INSTRUCTIONS", "method")]
    assert found[0].text.count("•") == 6
    for mark in "•-✅🔸*":
        names = [part.name for part in split_parts(f"{mark} For the sauce:\n{mark} 1 egg\n{mark} Salt ✨\n{mark} ¾ cup oil\n\n{mark} For the dough 👇\n{mark} 500 g flour\n{mark} Yeast")]
        assert names == ["sauce", "dough"], mark
    assert [part.name for part in split_parts("🔸 Dough\n500 g flour\n200 g butter\n🔸 Sauce\n1 egg")] == ["Dough", "Sauce"]


def test_what_an_ai_leaves_out_of_the_captions_list_is_put_back():
    from app.importers import pipeline
    from app.text_parser import parse_text
    quick = parse_text(DIP)
    recipe = {"ingredients": [{"text": t, "group": None} for t in ("1-2 tbsp chilli paste", "1 tbsp lime juice", "2 garlic cloves, grated", "salt and pepper")]}
    pipeline._none_lost(recipe, quick)
    assert [line["text"] for line in recipe["ingredients"]][::3] == ["½ cup mayo", "½ tsp lime zest"] and len(recipe["ingredients"]) == 6
    pipeline._none_lost(recipe, quick)
    assert len(recipe["ingredients"]) == 6
    other = {"ingredients": [{"text": "1 œuf", "group": None}, {"text": "sel", "group": None}]}
    pipeline._none_lost(other, quick)
    assert len(other["ingredients"]) == 2


# one post with several dishes, each numbered and with a list of its own

WRAPS = """Three wraps from one chicken! 👇

For the chicken:
* Chicken breast: 600 g
* Salt: 1 tsp

I poach it, shred it and split it in 3 (each 200 g).

1. Classic wrap (makes 2)
* Chicken: 200 g
* Yoghurt: 2 tbsp
* Garlic powder and pepper
* Celery: 30 g

2. Greek wrap (makes 2)
* Chicken: 200 g
* Olive oil: 1 tbsp
* Olives: 30 g
spices sumac and half a tsp mint

3. Italian wrap (makes 2)
* Chicken: 200 g
* Parmesan: 2 tbsp

Nutrition per wrap (without bread):
Classic:
283 kcal | protein 26 g
Greek:
301 kcal | protein 25 g

#wraps"""
WRAPS_SEEN = "\n\nWhat is done in the video:\nThe chicken is put on the bread: pickles\n2 spoons of something white and thick"


def test_every_numbered_dish_keeps_its_own_list():
    from app.parts import split_parts
    found = split_parts(WRAPS + WRAPS_SEEN)
    assert [(part.name, part.kind, len(part.text.splitlines())) for part in found] == [
        ("chicken", "part", 3), ("Classic wrap (makes 2)", "part", 4), ("Greek wrap (makes 2)", "part", 4), ("Italian wrap (makes 2)", "part", 2),
        ("Nutrition per wrap without bread", "facts", 5), ("the video", "method", 2)]
    quick = parse_text(WRAPS)
    assert {item["group"] for item in quick["ingredients"]} == {"For the chicken", "Classic wrap (makes 2)", "Greek wrap (makes 2)", "Italian wrap (makes 2)"}
    assert "283 kcal" in quick["notes"] and not any("kcal" in item["text"] for item in quick["ingredients"])


def test_a_lazy_ai_cant_lose_a_dish(monkeypatch):
    from app import ai

    def lazy(prompt, schema, **_):
        if "ingredients" in schema["properties"] and "title" not in schema["properties"]:
            body = prompt.rpartition("TEXT:")[2].strip().splitlines()
            return {"ingredients": [body[0].lstrip("* ")], "steps": []}
        return {"title": "Wraps", "is_recipe": True, "steps": ["Shred it."], "notes": ""}

    monkeypatch.setattr(ai, "_chat", lazy)
    recipe = ai.structure_recipe(WRAPS + WRAPS_SEEN)
    lists = {}
    for item in recipe["ingredients"]:
        lists.setdefault(item["group"], []).append(item["text"])
    assert lists["Classic wrap (makes 2)"] == ["Chicken: 200 g", "2 tbsp Yoghurt", "Garlic powder and pepper", "30 g Celery"]
    assert lists["Greek wrap (makes 2)"] == ["Chicken: 200 g", "1 tbsp Olive oil", "30 g Olives", "spices sumac and half a tsp mint"]
    assert lists["Italian wrap (makes 2)"] == ["Chicken: 200 g", "2 tbsp Parmesan"] and len(lists) == 4
    assert "301 kcal" in recipe["notes"] and not any("white" in item["text"] for item in recipe["ingredients"])


def test_put_back_only_what_is_missing():
    from app.parts import put_back
    assert put_back(["Olive oil: 2 tbsp", "Olives: 30 g", "Mayo: 1 tbsp"], ["2 tbsp olive oil", "1 tbsp mayonnaise"]) == (["2 tbsp olive oil", "30 g Olives", "1 tbsp mayonnaise"], [(1, "30 g Olives")])
    assert put_back(["Olives: 30 g"], ["30 g aceitunas"]) == (["30 g aceitunas"], [])  # it was translated
    assert put_back(["Olives: 30 g"], [])[0] == ["30 g Olives"]


def test_which_lines_are_names_of_dishes():
    from app.parts import split_parts

    def names(text):
        return [part.name for part in split_parts(text)]

    assert names("1️⃣ Pancakes\n2 bananas\n3 eggs\n\n2️⃣ Oats\n50 g oats\n120 ml milk") == ["Pancakes", "Oats"]
    assert names("Tzatziki\n• 1 cucumber\n• 200 g yoghurt\n\nHummus\n• 1 tin chickpeas\n• 2 tbsp tahini\n\nMethod\n1. Grate it.") == ["Tzatziki", "Hummus", "Method"]
    assert names("Ingredients:\n- 500 g flour\n- 7 g yeast\n\nMethod:\n1. Make the dough\n- mix 300 ml water in\n- rest 60 minutes\n2. Bake\n- 20 minutes at 220\n- 10 minutes to cool") == ["", "Method"]
    assert names("200 g pasta\n2 cloves garlic\n\n1. Boil the pasta 10 minutes\n2. Fry 2 cloves garlic\n3. Toss") == [""]
    assert names("Chilli\n\nServes 4\n- 500 g beef\n- 1 onion") == [""]
