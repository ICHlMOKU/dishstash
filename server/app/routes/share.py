"""Public share links for single recipes."""

from __future__ import annotations

import html
import json

from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse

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
        "source_url": row["source_url"],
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
    if row["owner_id"] == user["id"]:
        return {"id": row["id"]}
    existing = db.one(
        "SELECT id FROM recipes WHERE owner_id = ? AND title = ? AND source_url = ?",
        (user["id"], row["title"], row["source_url"]),
    )
    if existing:
        return {"id": existing["id"]}
    return {"id": store.copy_recipe(row, user["id"])}


def _minutes(value) -> str:
    if not value:
        return ""
    hours, minutes = divmod(int(value), 60)
    if hours and minutes:
        return f"{hours} hr {minutes} min"
    if hours:
        return f"{hours} hr"
    return f"{minutes} min"


def public_base(request: Request) -> str:
    base = str(request.base_url).rstrip("/")
    proto = request.headers.get("x-forwarded-proto")
    host = request.headers.get("x-forwarded-host") or request.headers.get("host")
    if proto and host:
        base = f"{proto}://{host}"
    return base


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
        f"<a class='save' href='{e(app_link(request, 'join/' + code))}'>Open in Dishstash</a>"
        "<p class='by'>You need the Dishstash app on your phone. If you don't have an account yet, the app lets you make one.</p>"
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
  <p class="facts">{e("  ·  ".join(facts))}</p>
  {source}
  <a class="save" href="{e(app_link(request, 'shared/' + token))}">Save in Dishstash</a>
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

<style>
:root {{ --ink:#1E2A24; --paper:#FFFFFF; --muted:#5E6B64; --line:#E3E7E1; --saffron:#E39B12; --sage:#F1F4EE; }}
@media (prefers-color-scheme: dark) {{ :root {{ --ink:#E8EDE9; --paper:#121815; --muted:#9AA79F; --line:#2A332E; --sage:#1A221E; }} }}
* {{ box-sizing:border-box; }}
body {{ margin:0; font:17px/1.6 system-ui, -apple-system, "Segoe UI", sans-serif; color:var(--ink); background:var(--paper); }}
.hero {{ width:100%; max-height:420px; object-fit:cover; display:block; }}
.wrap {{ max-width:680px; margin:0 auto; padding:24px 16px 64px; }}
h1 {{ font-family:Georgia, serif; font-size:2rem; line-height:1.15; margin:.2em 0 .4em; }}
h2 {{ font-size:1.15rem; margin:2em 0 .6em; }}
h3 {{ font-size:1rem; margin:1.2em 0 .3em; color:var(--muted); }}
.by, .facts, .src {{ color:var(--muted); margin:.3em 0; }}
.src a {{ color:inherit; }}
.desc {{ margin:.4em 0 1em; }}
.save {{ display:inline-block; margin-top:16px; background:var(--saffron); color:#1E1608; font-weight:600; padding:12px 20px; border-radius:999px; text-decoration:none; }}
ul.ing {{ list-style:none; padding:0; margin:0; }}
ul.ing li {{ padding:10px 0; border-bottom:1px solid var(--line); }}
ol.steps {{ padding-left:1.4em; }}
ol.steps li {{ margin:0 0 1em; padding-left:.3em; }}
.nut {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(140px,1fr)); gap:8px; }}
.nut div {{ background:var(--sage); border-radius:12px; padding:10px 12px; }}
.nut dt {{ font-size:.85rem; color:var(--muted); }} .nut dd {{ margin:0; font-weight:600; }}
.notes {{ white-space:pre-wrap; }}
.big {{ font-family:Georgia, serif; font-size:1.5rem; margin:.2em 0 .6em; }}
</style></head><body>{body}</body></html>"""
