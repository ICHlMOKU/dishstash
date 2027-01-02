"""Decides how to import a link, some text or some photos, and returns a recipe ready to save."""

from __future__ import annotations

import logging
import re
from urllib.parse import urlparse

from .. import adverts, ai, ai_providers, cancel, db, logbook, misheard, parts, quota, screen, settings, videos
from ..parts import DONE_HEADING, SPOKEN_HEADING, WRITTEN_HEADING
from ..text_parser import find_urls, has_recipe, parse_text
from . import creator_site, ImportFailed, ocr, social, web

log = logging.getLogger("dishstash.import")

PLATFORM_NAMES = {
    "instagram": "Instagram",
    "tiktok": "TikTok",
    "youtube": "YouTube",
    "facebook": "Facebook",
    "pinterest": "Pinterest",
}


def _empty(recipe: dict | None) -> bool:
    if not recipe:
        return True
    return not recipe.get("ingredients") and not recipe.get("steps")


def _ai_on() -> bool:
    """An AI is set up and this person's daily AI limit isn't used up."""
    if not ai.configured():
        if ai_providers.blocked():
            quota.note("Read without AI: the admin turned off their AI for you.")
            log.info("Reading without AI: the admin turned off their AI for this person")
        return False
    if not quota.ai_ok():
        quota.note("Read without AI: today's AI limit is used up.")
        return False
    return True


def _structure(text: str, hint: str = "", title_hint: str | None = None) -> dict | None:
    """Use the AI when it's set up; otherwise (or if it fails) read the text with simple rules."""
    cancel.check()
    text = misheard.put_right(text)
    answered = failed = False
    if _ai_on():
        try:
            with logbook.timed("the AI reading the recipe"):
                recipe = ai.structure_recipe(text, hint=hint)
            quota.used_ai()
            answered = True
            if not _empty(recipe):
                quota.recipe_was("read by the AI")
                return recipe
            quota.recipe_was("read by simple rules, because the AI found no recipe in it")
        except ai.AIUnavailable as exc:
            log.warning("Smart import unavailable, using basic reading: %s", exc)
            failed = True
            quota.recipe_was("read by simple rules, because the AI didn't answer")
    parsed = parse_text(text, title_hint=title_hint)
    parsed["ingredients"] = adverts.without(parsed.get("ingredients") or [])
    if failed and not parsed["ingredients"]:
        # what was said in a video became eleven steps and no ingredients, saved as if that were the recipe
        raise ImportFailed("The AI didn't answer, so nothing was saved. Try again in a moment; the server's log says why.")
    if failed:
        quota.note("The AI didn't answer, so this was read without it. Check it, please.")
    if answered and not parsed["ingredients"]:
        return None  # the AI found no recipe, and "1. Comment COOKBOOK" isn't one either
    return None if _empty(parsed) else parsed


def clean_url(url: str) -> str:
    url = url.strip().strip("<>\"'")
    found = find_urls(url)
    if found:
        url = found[0]
    url = url.rstrip(".,;)")
    return url


def import_url(url: str) -> dict:
    url = clean_url(url)
    if not re.match(r"^https?://", url):
        raise ImportFailed("That doesn't look like a link.")
    platform = social.platform_of(url)
    if platform:
        return import_social(url, platform)

    with logbook.timed("fetching the page"):
        final_url, html = web.fetch(url)
    platform = social.platform_of(final_url)
    if platform:
        return import_social(final_url, platform)
    return _import_page(final_url, html)


def _import_page(url: str, html: str) -> dict:
    recipe = web.from_html(html, url)
    if recipe and recipe.get("ingredients"):
        recipe.update(source_url=url, source_kind="web")
        return recipe
    meta = web.page_meta(html)
    text = web.page_text(html)
    if creator_site.locked(text):
        raise ImportFailed(f"That recipe is locked: {_host(url)} only shows it to paying subscribers.")
    if len(text) < 80 and not meta["description"]:
        raise ImportFailed("That page doesn't have a recipe on it.")
    structured = _structure(
        text[:20000],
        hint=f"Web page titled: {meta['title']}" if meta["title"] else "",
        title_hint=meta["title"] or None,
    )
    if _empty(structured) or not structured.get("ingredients"):
        raise ImportFailed("Couldn't find a recipe on that page.")
    structured.update(
        source_url=url,
        source_kind="web",
        image_url=(recipe or {}).get("image_url") or meta["image_url"],
        author=structured.get("author") or meta["site"],
    )
    return structured


def import_social(url: str, platform: str) -> dict:
    with logbook.timed("reading the post"):
        post = social.fetch_post(url, platform)
    # The video is saved so it plays in the app, and listened to for the steps said out loud.
    log.info(
        "%s post %s: caption %s characters, %s",
        PLATFORM_NAMES.get(platform, platform), post.url, len(post.caption or ""),
        ("video link found" if post.video_url else "video") if post.is_video else "no video",
    )
    if (post.caption or "").strip():
        log.info("The words under the post%s\n%s", f", by {post.author}" if post.author else "", logbook.quoted(post.caption))
    cancel.check()
    if post.is_video and not quota.videos_ok():
        quota.note("Saved without its video: the storage limit is reached.")
        video = None
    else:
        with logbook.timed("downloading the video"):
            video = videos.fetch(post.url, platform, post.video_url) if post.is_video else None
    if post.is_video and not video and quota.videos_ok():
        name = PLATFORM_NAMES.get(platform, platform)
        why = videos.problem() or "it couldn't be downloaded"
        log.warning("The %s video couldn't be saved (%s); the recipe is read from the caption only", name, why)
        quota.note(f"Saved without its {name} video: {why}.")
    try:
        recipe = _read_social(post, platform, video)
    except BaseException:
        videos.delete(video)
        raise
    recipe["video"] = video
    return recipe


def _whole(quick: dict | None) -> bool:
    """The caption already has the recipe, the ingredients as well as the steps, so nobody has to watch the video."""
    if not quick or not has_recipe(quick) or len(quick.get("steps") or []) < 2:
        return False
    return adverts.lists_food([item["text"] for item in quick["ingredients"]])  # and not what a cookbook has in it


FROM_THE_SCREEN = "Partly read from the video's screen, so check the amounts."


def _look(video, caption: str, spoken: str) -> str:
    """What an AI reads off the video's screen, under headings, or "" when there's nothing or none of them can see."""
    try:
        written, done = screen.read(video, caption, ai.language_rule(caption if caption.strip() else spoken))
    except ai.AIUnavailable as exc:
        log.warning("Nobody could look at the video's screen: %s", exc)
        quota.note("No AI could look at the video, so words on its screen are missing. The server's log says why.")
        return ""
    quota.used_ai()
    if written:
        quota.note(FROM_THE_SCREEN, fine=True)
    return "\n\n".join(f"{heading}\n" + "\n".join(lines) for heading, lines in ((WRITTEN_HEADING, written), (DONE_HEADING, done)) if lines)


def _measured(ingredients: list[dict]) -> bool:
    """At least half of them have an amount, as a written-out recipe does."""
    return bool(ingredients) and sum(1 for text in _texts(ingredients) if re.search(r"[\d½¼¾⅓⅔۰-۹٠-٩]", text)) * 2 >= len(ingredients)


def _none_lost(recipe: dict | None, quick: dict | None) -> None:
    """Puts back what the AI left out of a list of ingredients that is written out in the caption."""
    read = (recipe or {}).get("ingredients") or []
    written = [item for item in (quick or {}).get("ingredients") or [] if len(item["text"].split()) <= 12 and not item["text"].endswith(".")]
    if not read or not written:
        return
    _, lost = parts.put_back(_texts(written), _texts(read))
    if not lost or len(lost) * 2 > len(written):  # with most of it gone it was read in another way, such as in another language
        return
    groups = {item["text"]: item.get("group") for item in written}
    there = {item.get("group") for item in read}
    for at, line in lost:
        group = next((name for text, name in groups.items() if name in there and parts.same_line(text, line)), None)
        read.insert(at, {"text": line, "group": group})
    log.warning("The AI left out %s of the %s ingredients in the caption, and they were put back\n%s", len(lost), len(written), "\n".join(line for _, line in lost))


def _texts(ingredients: list) -> list[str]:
    return [line["text"] if isinstance(line, dict) else str(line) for line in ingredients]


def _on_their_site(post: social.Post, wanted: list[str], said: str = "", known: list[str] | None = None) -> dict | None:
    """Looking there is a chance for more, never a reason that the recipe isn't saved."""
    try:
        return creator_site.find(post, wanted, said, known, _read_page)
    except (cancel.Cancelled, db.Restored):
        raise
    except Exception:
        log.exception("Looking on the creator's website failed; the recipe is read from the post")
        return None


def _read_page(url: str, html: str) -> dict | None:
    """A recipe on a page that has no recipe data of its own, read by the AI. Only with its amounts is it worth more than the video."""
    if not _ai_on():
        return None
    meta = web.page_meta(html)
    try:
        recipe = ai.structure_recipe(web.page_text(html)[:20000], hint=f"Web page titled: {meta['title']}" if meta["title"] else "")
    except ai.AIUnavailable as exc:
        log.warning("Nobody could read %s: %s", url, exc)
        return None
    quota.used_ai()
    if not recipe or not recipe.get("ingredients") or not _measured(recipe["ingredients"]):
        log.info("%s was read, and has %s", url, f"{len(recipe['ingredients'])} ingredients, most without an amount" if recipe and recipe.get("ingredients") else "no ingredients")
        return None
    return {**recipe, "image_url": meta["image_url"]}


# "Comment KEBAB and I'll send you the recipe", "DM me for it": it isn't in the post, and comes in a message
_COMES_IN_A_MESSAGE = re.compile(
    r"\b(?:comment(?!s)|comentad?|kommentier\w*|commente[zr]?)\b[^\n]{0,90}?\b(?:recipe|send|dm|message|inbox|link|receta|receita|rezept|recette|envio|schick\w*|envoie)\b"
    r"|\b(?:recipe|send|link)\b[^\n.!?]{0,60}\bcomment (?!s?\b(?:section|below what))[\"“'‘«]?[A-Z]"
    r"|\b(?:dm|message) me\b[^\n]{0,60}\brecipe\b|\brecipe\b[^\n.!?]{0,40}\b(?:dm|message) me\b"
    r"|(?:کامنت|دایرکت)[^\n]{0,90}?(?:بفرست|می.?فرست|ارسال|رسپی|دستور)|(?:رسپی|دستور)[^\n]{0,60}?(?:کامنت|دایرکت)", re.IGNORECASE)
_THE_WORD = re.compile(r"(?:comment\w*|comenta\w*|kommentier\w*|type|write|کلمه|کامنت)\W{0,3}?(?:(?:the )?word |me |us )?(?:[\"“”'‘«»]\s*([^\"“”'‘’«»\n]{1,30}?)\s*[\"“”'’«»]|([A-Z][A-Z0-9]{2,20})\b)", re.IGNORECASE)


def word_to_comment(text: str) -> str | None:
    """What to comment to be sent the recipe; "" when it's sent, but for no word in particular; None when nobody sends anything."""
    found = _COMES_IN_A_MESSAGE.search(text or "")
    if not found:
        return None
    around = text[max(0, found.start() - 60):found.end() + 60]
    words = [one.group(1) or one.group(2) for one in _THE_WORD.finditer(around) if one.group(1) or (one.group(2) or "").isupper()]
    return words[0].strip() if words else ""


MADE_UP = re.compile(r"^(?:Recipe from .+|Recipe to come|Untitled recipe)$")
WAITING = re.compile(r"^The full recipe is sent to whoever .*$\n?", re.M)


def _comes_later(recipe: dict | None, post: social.Post, caption: str, word: str) -> dict:
    """The post with its video, kept for the recipe that is still to come."""
    do = f"comments “{word}” under the post" if word else "comments or writes to them"
    quota.note(f"The recipe isn't in this post: it's sent to whoever {do}. When you have it, open this recipe and tap “Paste the recipe”.")
    title = creator_site.dish_in(caption) or (parse_text(caption)["title"] if caption.strip() else "")
    if not title or title == "Untitled recipe":
        title = f"Recipe from {post.author}" if post.author else "Recipe to come"
    recipe = recipe if recipe and not _empty(recipe) else {"title": title, "ingredients": [], "steps": [], "notes": "", "description": ""}
    recipe["notes"] = "\n".join(part for part in (f"The full recipe is sent to whoever {do}.", recipe.get("notes")) if part)
    return recipe


def _host(url: str) -> str:
    return (urlparse(url).hostname or url).removeprefix("www.")


def _of_post(recipe: dict, post: social.Post, platform: str, page: str) -> dict:
    """A recipe from a website, kept as the post's: with its video, its creator, and where it was written."""
    quota.drop_note(FROM_THE_SCREEN)  # those amounts aren't the ones that are kept
    quota.recipe_was(f"read from {page}")
    recipe.update(source_url=post.url, source_kind=platform)
    recipe["author"] = post.author or recipe.get("author", "")
    recipe["image_url"] = recipe.get("image_url") or post.image_url
    recipe["notes"] = "\n".join(part for part in (recipe.get("notes"), f"Full recipe from {page}") if part)
    return recipe


def _read_social(post: social.Post, platform: str, video: str | None) -> dict:
    platform_name = PLATFORM_NAMES.get(platform, platform.title())
    caption = post.caption or ""
    if post.title and post.title not in caption and platform in ("youtube", "pinterest"):
        caption = f"{post.title}\n\n{caption}"

    quick = parse_text(caption) if caption else None

    # Pinterest pins and some captions point to the full recipe on a website.
    candidates = []
    if post.linked_url:
        candidates.append(post.linked_url)
    if not quick or not has_recipe(quick):
        candidates.extend(u for u in find_urls(caption) if not social.platform_of(u))
    for link in candidates[:2]:
        try:
            final_url, html = web.fetch(link)
            linked = web.from_html(html, final_url)
        except ImportFailed:
            continue
        if linked and linked.get("ingredients"):
            return _of_post(linked, post, platform, final_url)

    # "Recipe on my website", "link in bio": it's looked for there before anybody has to listen to the video
    whole = _whole(quick) and _measured(quick["ingredients"])
    dish = creator_site.dish_in(caption)
    locked = ""
    if not whole and dish and creator_site.points(caption):
        found = _on_their_site(post, [dish])
        locked = (found or {}).get("locked", "")
        if found and not locked:
            return _of_post(found, post, platform, found.pop("page"))

    text = caption
    spoken = seen = ""
    # A video is always listened to: the spoken steps often add what the caption leaves out.
    if video and _ai_on() and settings.transcribe_enabled():
        with logbook.timed("listening to it"):
            spoken = social.transcribe(videos.path(video))
        with logbook.timed("looking at its screen"):
            seen = _look(videos.path(video), caption, spoken) if not _whole(quick) else ""
        text = "\n\n".join(part for part in (caption, seen, f"{SPOKEN_HEADING}\n{spoken}" if spoken else "") if part)

    if not text.strip():
        if social.read_problem():
            # nobody could read the post, which looks like a post with no caption: say what the site answered
            raise ImportFailed(f"Couldn't read that {platform_name} post. {platform_name} answered: {social.read_problem()}.")
        raise ImportFailed(
            f"That {platform_name} post has no caption to read the recipe from."
        )

    title_hint = post.title if platform in ("youtube", "pinterest") and post.title else None
    recipe = _structure(text, hint=f"This is a {platform_name} post by {post.author}." if post.author else "", title_hint=title_hint)
    if _whole(quick):
        _none_lost(recipe, quick)
    # now the dish's name is known, and what's in it: a recipe that came without its amounts, or that is said to be on the
    # creator's website, is looked for there
    named = (recipe or {}).get("title") or ""
    known = _texts((recipe or {}).get("ingredients") or [])
    said = f"{spoken}\n{seen}"
    if not whole and not locked and named and platform != "pinterest" and (not _measured((recipe or {}).get("ingredients") or []) or creator_site.points(f"{caption}\n{said}")):
        found = _on_their_site(post, [named, *([dish] if dish else [])], said, known)
        locked = (found or {}).get("locked", "")
        if found and not locked:
            return _of_post(found, post, platform, found.pop("page"))
    if locked and _empty(recipe):
        raise ImportFailed(f"The recipe is only for paying subscribers of {_host(locked)}, and the post doesn't say it: {locked}")
    if locked:
        quota.note(f"The full recipe is on {_host(locked)}, only for paying subscribers. This is what the post and its video say.")
        recipe["notes"] = "\n".join(part for part in (recipe.get("notes"), f"The full recipe, for subscribers: {locked}") if part)
    word = word_to_comment(f"{caption}\n{spoken}") if not whole and not locked and not _measured((recipe or {}).get("ingredients") or []) else None
    if word is not None and (video or not _empty(recipe)):
        recipe = _comes_later(recipe, post, caption, word)
    elif _empty(recipe):
        raise ImportFailed(
            f"That {platform_name} post doesn't include the recipe in its caption"
            + (" or video." if spoken or seen else ".")
        )
    recipe.update(
        source_url=post.url,
        source_kind=platform,
        author=post.author,
        image_url=post.image_url,
    )
    return recipe


def import_text(text: str) -> dict:
    text = (text or "").strip()
    if not text:
        raise ImportFailed("Paste some recipe text first.")
    only_urls = find_urls(text)
    if only_urls and len(text) - len(only_urls[0]) < 40:
        return import_url(only_urls[0])
    recipe = _structure(text)
    if _empty(recipe):
        raise ImportFailed("Couldn't find a recipe in that text.")
    recipe.update(source_url="", source_kind="text")
    return recipe


def import_sent(text: str) -> dict:
    """The recipe somebody sent in a message: written out in it, or as a link with some words around it."""
    links = [url for url in find_urls(text) if not social.platform_of(url)]
    try:
        recipe = import_text(parts.unwrap(text))
        if recipe.get("ingredients") or not links:
            return recipe
    except ImportFailed:
        if not links:
            raise
    return import_url(links[0])


def _read_photos(photos: list[bytes]) -> str:
    """What is written on them, in one text: read by an AI when one can look at pictures, and by the server itself otherwise."""
    cancel.check()
    text, by = "", "an AI"
    if _ai_on():
        try:
            with logbook.timed("the AI reading the photos"):
                text = parts.unwrap(ocr.read_with_ai(photos))
            quota.used_ai()
        except ai.AIUnavailable as exc:
            log.warning("No AI could read the photos, so the server reads them itself: %s", exc)
    if not text:
        by = "the server itself"
        text = ocr.put_together([page for page in map(ocr.image_to_text, photos) if page])
    if not text:
        raise ImportFailed("Couldn't read any text in that photo. Try a sharper, brighter photo.")
    log.info("Read from %s by %s\n%s", "a photo" if len(photos) == 1 else f"{len(photos)} photos", by, logbook.quoted(text, 3000))
    return text


def import_photos(photos: list[bytes]) -> dict:
    if not photos:
        raise ImportFailed("Add a photo of the recipe first.")
    recipe = _structure(_read_photos(photos[:6]), hint="This text was read from a photo, so fix obvious reading mistakes.")
    if _empty(recipe):
        raise ImportFailed("Couldn't find a recipe in that photo.")
    recipe.update(source_url="", source_kind="photo")
    return recipe
