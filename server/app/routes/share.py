"""Public share links for single recipes."""

from __future__ import annotations

import html
import json
import re

from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse

from ..webpage import V
from .. import auth, db, media, store

router = APIRouter()

SOURCE_NAMES = {
    "instagram": "Instagram",
    "tiktok": "TikTok",
    "youtube": "YouTube",
    "facebook": "Facebook",
    "pinterest": "Pinterest",
    "web": "the web",
}


def _shared_row(token: str):
    row = db.one("SELECT * FROM recipes WHERE share_token = ?", (token,))
    if row is None:
        raise HTTPException(404, "This recipe isn't shared any more.")
    return row


def public_recipe(row) -> dict:
    owner = db.one("SELECT display_name FROM users WHERE id = ?", (row["owner_id"],))
    return {
        "title": row["title"],
        "description": row["description"],
        # the shared page's photo works only while the recipe is shared
        "image": media.shared_url("images", row["image"], row["share_token"]),
        "source_url": store.web_link(row["source_url"]),
        "source_kind": row["source_kind"],
        "author": row["author"],
        "servings": row["servings"],
        "yields_text": row["yields_text"],
        "prep_minutes": row["prep_minutes"],
        "cook_minutes": row["cook_minutes"],
        "total_minutes": row["total_minutes"],
        "ingredients": json.loads(row["ingredients"] or "[]"),
        "steps": json.loads(row["steps"] or "[]"),
        "nutrition": json.loads(row["nutrition"] or "{}"),
        "notes": row["notes"],
        "shared_by": owner["display_name"] if owner else "",
    }


@router.get("/api/shared/{token}")
def shared(token: str):
    return public_recipe(_shared_row(token))


@router.post("/api/shared/{token}/save")
def save_shared(token: str, user=Depends(auth.current_user)):
    row = _shared_row(token)
    return {"id": store.my_copy(row, user["id"])}


def _minutes(value) -> str:
    if not value:
        return ""
    hours, minutes = divmod(int(value), 60)
    if hours and minutes:
        return f"{hours} hr {minutes} min"
    if hours:
        return f"{hours} hr"
    return f"{minutes} min"


_HOST = re.compile(r"(?:[\w-]+(?:\.[\w-]+)*\.?|\[[0-9A-Fa-f:.]+\])(?::\d{1,5})?")


def public_base(request: Request) -> str:
    """The address this server is opened at, as the proxy in front of it says (only when that is an address at all)."""
    proto = request.headers.get("x-forwarded-proto", "").split(",")[0].strip().lower()
    host = (request.headers.get("x-forwarded-host") or request.headers.get("host") or "").split(",")[0].strip()
    if proto in ("http", "https") and _HOST.fullmatch(host):
        return f"{proto}://{host}"
    return str(request.base_url).rstrip("/")


def app_link(request: Request, path: str) -> str:
    """A link that opens the Dishstash app and tells it which server this is."""
    return f"dishstash://{path}?server={quote(public_base(request), safe='')}"


@router.get("/join/{code}", response_class=HTMLResponse)
def join_page(code: str, request: Request):
    from .invites import load_invite

    invite = load_invite(code)
    e = html.escape
    if invite is None:
        return HTMLResponse(simple_page("Invite expired", "<h1>This invite link has expired.</h1><p>Ask for a new one.</p>"), 404)
    table = "folders" if invite["kind"] == "folder" else "grocery_lists"
    target = db.one(f"SELECT name FROM {table} WHERE id = ?", (invite["target_id"],))
    inviter = db.one("SELECT display_name FROM users WHERE id = ?", (invite["created_by"],))
    what = "recipe folder" if invite["kind"] == "folder" else "grocery list"
    body = (
        f"<h1>{e(inviter['display_name'] if inviter else 'Someone')} shared a {what} with you</h1>"
        f"<p class='big'>{e(target['name'] if target else '')}</p>"
        f"<a class='save' href='{e(app_link(request, 'join/' + code))}'>Open in the app</a> "
        f"<a class='save quiet' href='/invite/{e(code)}'>Open in this browser</a>"
        "<p class='by'>If you don't have an account yet, you can make one.</p>"
    )
    return HTMLResponse(simple_page("Invite", body))


@router.get("/s/{token}", response_class=HTMLResponse)
def shared_page(token: str, request: Request):
    try:
        recipe = public_recipe(_shared_row(token))
    except HTTPException:
        return HTMLResponse(simple_page("Recipe not found", "<h1>This recipe isn't shared any more.</h1>"), 404)
    e = html.escape
    facts = []
    if recipe["servings"]:
        facts.append(f"Serves {recipe['servings']}")
    for label, key in (("Prep", "prep_minutes"), ("Cook", "cook_minutes"), ("Total", "total_minutes")):
        if recipe[key]:
            facts.append(f"{label} {_minutes(recipe[key])}")
    groups: list[str] = []
    current = object()
    for item in recipe["ingredients"]:
        if item.get("group") != current:
            if groups:
                groups.append("</ul>")
            current = item.get("group")
            if current:
                groups.append(f"<h3>{e(current)}</h3>")
            groups.append("<ul class='ing'>")
        groups.append(f"<li>{e(item['text'])}</li>")
    if groups:
        groups.append("</ul>")
    steps = "".join(f"<li>{e(s['text'])}</li>" for s in recipe["steps"])
    source = ""
    if recipe["source_url"]:
        where = SOURCE_NAMES.get(recipe["source_kind"], "the original")
        by = f" by {e(recipe['author'])}" if recipe["author"] else ""
        source = f"<p class='src'>Originally on <a href='{e(recipe['source_url'])}' rel='noopener'>{where}</a>{by}</p>"
    image = f"<img class='hero' src='{e(recipe['image'])}' alt=''>" if recipe["image"] else ""
    nutrition = ""
    if recipe["nutrition"]:
        rows = "".join(f"<div><dt>{e(k)}</dt><dd>{e(v)}</dd></div>" for k, v in recipe["nutrition"].items())
        nutrition = f"<h2>Nutrition</h2><dl class='nut'>{rows}</dl>"
    notes = f"<h2>Notes</h2><p class='notes'>{e(recipe['notes'])}</p>" if recipe["notes"] else ""
    description = f"<p class='desc'>{e(recipe['description'])}</p>" if recipe["description"] else ""
    body = f"""
{image}
<main class="wrap">
  <p class="by">Shared by {e(recipe['shared_by'])}</p>
  <h1>{e(recipe['title'])}</h1>
  {description}
  <p class="facts">{e(", ".join(facts))}</p>
  {source}
  <a class="save" href="{e(app_link(request, 'shared/' + token))}">Save in the app</a>
  <a class="save quiet" href="/shared/{e(token)}">Save in this browser</a>
  <h2>Ingredients</h2>
  {''.join(groups)}
  <h2>Method</h2>
  <ol class="steps">{steps}</ol>
  {nutrition}
  {notes}
</main>"""
    return HTMLResponse(_page(recipe["title"], body, recipe["image"]))


def simple_page(title: str, inner: str) -> str:
    return _page(title, f"<main class='wrap'>{inner}</main>")


def _page(title: str, body: str, image: str | None = None) -> str:
    e = html.escape
    og_image = f"<meta property='og:image' content='{e(image)}'>" if image else ""
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title><meta property="og:title" content="{e(title)}">{og_image}
<link rel="icon" href="/web/{V}/icons/icon-192.png">
<style>
@font-face {{ font-family:Bricolage; src:url(/web/{V}/fonts/BricolageGrotesque-ExtraBold.woff2) format("woff2"); font-weight:800; font-display:swap; }}
@font-face {{ font-family:Jakarta; src:url(/web/{V}/fonts/PlusJakartaSans-Medium.woff2) format("woff2"); font-weight:500; font-display:swap; }}
@font-face {{ font-family:Jakarta; src:url(/web/{V}/fonts/PlusJakartaSans-Bold.woff2) format("woff2"); font-weight:700; font-display:swap; }}
:root {{ color-scheme:light dark; --ink:#16201C; --paper:#F4F6F0; --card:#FFFFFF; --muted:#5C6A63; --line:#DDE3D6; --saffron:#E39B12; --sage:#E8EDE2; --link:#3F6B1F; }}
@media (prefers-color-scheme: dark) {{ :root {{ --ink:#F3EEE4; --paper:#0F1E1B; --card:#1A2C28; --muted:#A9B8B0; --line:#2C433E; --saffron:#F0A824; --sage:#243A35; --link:#F0A824; }} }}
* {{ box-sizing:border-box; }}
body {{ margin:0; font:500 17px/1.6 Jakarta, system-ui, sans-serif; color:var(--ink); background:var(--paper); overflow-wrap:anywhere; }}
.wrap {{ max-width:720px; margin:0 auto; padding:32px 22px 80px; }}
.hero {{ width:100%; max-width:720px; aspect-ratio:1/.9; max-height:560px; object-fit:cover; display:block; margin:0 auto; border-radius:0 0 32px 32px; }}
h1, h2, h3, .big {{ font-family:Bricolage, system-ui, sans-serif; font-weight:800; letter-spacing:-.02em; text-wrap:balance; }}
h1 {{ font-size:clamp(2.1rem, 1.6rem + 2.4vw, 3.2rem); line-height:1.05; margin:.2em 0 .45em; }}
h2 {{ font-size:1.6rem; margin:1.8em 0 .5em; }}
h3 {{ font-size:1.05rem; margin:1.5em 0 .3em; color:var(--link); }}
.by, .facts, .src {{ color:var(--muted); margin:.4em 0; }}
.src a, .wrap p a {{ color:var(--link); }}
.desc {{ margin:.4em 0 1em; color:var(--muted); }}
.save, form button {{ display:inline-block; margin:18px 8px 0 0; background:var(--saffron); color:#1E1608; font:700 1rem/1.4 Jakarta, system-ui, sans-serif; border:0; padding:14px 24px; border-radius:99px; text-decoration:none; cursor:pointer; }}
a.quiet {{ background:var(--sage); color:var(--ink); }}
ul.ing {{ list-style:none; padding:0; margin:0; }}
ul.ing li {{ padding:12px 0; }} ul.ing li + li {{ border-top:1px solid var(--line); }}
ol.steps {{ list-style:none; padding:0; margin:1.2em 0 0; }}
ol.steps li {{ position:relative; margin:0 0 1.5em; padding-left:52px; }}
ol.steps li::before {{ content:counter(list-item); position:absolute; left:0; top:-.12em; font:800 1.75rem/1.2 Bricolage, system-ui, sans-serif; color:var(--saffron); }}
.nut {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(140px,1fr)); gap:10px; }}
.nut div {{ background:var(--card); border-radius:18px; padding:14px 16px; }}
.nut dt {{ font-size:.875rem; color:var(--muted); }} .nut dd {{ margin:0; font-weight:700; }}
.notes {{ white-space:pre-wrap; }}
.big {{ font-size:1.5rem; margin:.2em 0 .6em; color:var(--link); }}
</style></head><body>{body}</body></html>"""
