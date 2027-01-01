"""A recipe, or a whole folder as a cookbook, as one page made for paper. The app and the page in the browser both print it
(or save it as a PDF, which is the same thing to them)."""

from __future__ import annotations

import html
import json
import logging

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .. import activity, auth, db, eating, media, store
from ..webpage import V
from .share import SOURCE_NAMES, _minutes

router = APIRouter(prefix="/api")
log = logging.getLogger("dishstash.printing")

MOST = 300  # recipes in one cookbook


class Shown(BaseModel):
    """As it is on the screen: in other amounts, other units or another language. What isn't given is printed as it was written."""
    title: str = Field("", max_length=500)
    description: str | None = Field(None, max_length=5000)
    notes: str | None = Field(None, max_length=20000)
    servings: str = Field("", max_length=60)
    ingredients: list[str] = Field([], max_length=500)
    steps: list[str] = Field([], max_length=500)


def _lines(raw, shown: list[str]) -> list[dict]:
    lines = json.loads(raw or "[]")
    if len(shown) == len(lines):
        return [{**line, "text": text} for line, text in zip(lines, shown)]
    return lines


def _in_groups(lines: list[dict]) -> list[tuple[str, list[str]]]:
    groups: list[tuple[str, list[str]]] = []
    for line in lines:
        name = line.get("group") or ""
        if not groups or groups[-1][0] != name:
            groups.append((name, []))
        groups[-1][1].append(str(line.get("text") or ""))
    return groups


def _recipe(row, shown: Shown | None = None, anchor: str = "") -> str:
    e = html.escape
    shown = shown or Shown()
    facts = [shown.servings or (f"Serves {row['servings']}" if row["servings"] else row["yields_text"] or "")]
    facts += [f"{label} {_minutes(row[key])}" for label, key in (("Prep", "prep_minutes"), ("Cook", "cook_minutes"), ("Total", "total_minutes")) if row[key]]
    each = eating.serving(row)
    if each:
        facts.append(f"{each['kcal']:,} kcal a serving")
    ingredients = "".join((f"<h3 dir='auto'>{e(name)}</h3>" if name else "") + "<ul>" + "".join(f"<li dir='auto'>{e(text)}</li>" for text in lines) + "</ul>"
                          for name, lines in _in_groups(_lines(row["ingredients"], shown.ingredients)))
    number, steps = 1, ""
    for name, lines in _in_groups(_lines(row["steps"], shown.steps)):
        steps += (f"<h3 dir='auto'>{e(name)}</h3>" if name else "") + f"<ol start='{number}'>" + "".join(f"<li dir='auto'>{e(text)}</li>" for text in lines) + "</ol>"
        number += len(lines)
    photo = media.url("images", row["image"])
    description = row["description"] if shown.description is None else shown.description
    notes = row["notes"] if shown.notes is None else shown.notes
    link = store.web_link(row["source_url"])
    source = ""
    if row["source_kind"] != "manual" and (link or row["author"]):
        where = SOURCE_NAMES.get(row["source_kind"], "the web")
        source = f"<p class='source'>From {e(where)}{f' by {e(row['author'])}' if row['author'] else ''}{f'<br>{e(link)}' if link else ''}</p>"
    return f"""<article{f" id='{anchor}'" if anchor else ""}>
<header>{f"<img src='{e(photo)}' alt=''>" if photo else ""}<div><h1 dir="auto">{e(shown.title or row["title"])}</h1>
<p class="facts">{"".join(f"<span>{e(fact)}</span>" for fact in facts if fact)}</p>
{f"<p class='about' dir='auto'>{e(description)}</p>" if description else ""}</div></header>
<div class="columns"><section class="ingredients"><h2>Ingredients</h2>{ingredients or "<p>None written down.</p>"}</section>
<section class="steps"><h2>Steps</h2>{steps or "<p>None written down.</p>"}</section></div>
{f"<section class='notes'><h2>Notes</h2><p dir='auto'>{e(notes)}</p></section>" if notes else ""}{source}</article>"""


def _page(title: str, body: str) -> dict:
    """Handed over as text, which the app and the page put in front of their own printing."""
    return {"title": title, "html": f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{html.escape(title)}</title>
<style>
@font-face {{ font-family:Bricolage; src:url(/web/{V}/fonts/BricolageGrotesque-ExtraBold.woff2) format("woff2"); font-weight:800; }}
@font-face {{ font-family:Jakarta; src:url(/web/{V}/fonts/PlusJakartaSans-Medium.woff2) format("woff2"); font-weight:500; }}
@font-face {{ font-family:Jakarta; src:url(/web/{V}/fonts/PlusJakartaSans-Bold.woff2) format("woff2"); font-weight:700; }}
@page {{ margin:14mm 14mm 16mm; }}
* {{ box-sizing:border-box; }}
html {{ -webkit-print-color-adjust:exact; print-color-adjust:exact; }}
body {{ margin:0; color:#16201C; background:#fff; font:500 10.5pt/1.5 Jakarta, system-ui, sans-serif; overflow-wrap:anywhere; }}
h1, h2, h3 {{ font-family:Bricolage, system-ui, sans-serif; font-weight:800; letter-spacing:-.015em; break-after:avoid; }}
h1 {{ font-size:25pt; line-height:1.08; margin:0 0 3mm; text-wrap:balance; }}
h2 {{ font-size:14pt; margin:0 0 2mm; }}
h3 {{ font-size:10.5pt; margin:4mm 0 1mm; color:#3F6B1F; }}
p {{ margin:0 0 2mm; }}
article + article {{ break-before:page; }}
header {{ display:flex; gap:8mm; align-items:center; margin-bottom:7mm; break-inside:avoid; }}
header img {{ width:58mm; height:46mm; object-fit:cover; border-radius:5mm; flex:none; }}
header div {{ flex:1; min-width:0; }}
.facts {{ display:flex; flex-wrap:wrap; gap:1mm 5mm; font-weight:700; color:#3F6B1F; }}
.about {{ color:#44514A; }}
.columns {{ display:grid; grid-template-columns:minmax(0, 34%) minmax(0, 1fr); gap:9mm; }}
ul {{ list-style:none; margin:0; padding:0; }}
ul li {{ padding:1.3mm 0; border-bottom:.25mm solid #DDE3D6; break-inside:avoid; }}
ol {{ margin:0; padding-inline-start:7mm; }}
ol li {{ margin-bottom:2.6mm; padding-inline-start:1mm; break-inside:avoid; }}
ol li::marker {{ font-weight:700; color:#B5760A; }}
.notes {{ margin-top:6mm; }} .notes p {{ white-space:pre-wrap; }}
.source {{ margin-top:6mm; font-size:8.5pt; color:#5C6A63; }}
.cover {{ break-after:page; }}
.cover h1 {{ font-size:44pt; margin:42mm 0 4mm; }}
.cover > p {{ font-size:12pt; color:#5C6A63; margin-bottom:16mm; }}
.cover ol {{ columns:2; column-gap:12mm; padding:0; list-style:none; }}
.cover li {{ margin:0; padding:1.6mm 0; border-bottom:.25mm solid #DDE3D6; }}
.cover a {{ color:inherit; text-decoration:none; }}
@media screen {{ body {{ padding:24px; max-width:210mm; margin:0 auto; }} }}
</style></head><body>{body}</body></html>"""}


@router.post("/recipes/{recipe_id}/print")
def print_recipe(recipe_id: int, body: Shown, user=Depends(auth.current_user)):
    row = store.get_visible_recipe(recipe_id, user["id"])
    if body.title and body.title != row["title"]:
        activity.tell(f"as \"{body.title[:80]}\"")
    return _page(body.title or row["title"], _recipe(row, body))


@router.get("/folders/{folder_id}/print")
def print_folder(folder_id: int, user=Depends(auth.current_user)):
    store.require_folder(folder_id, user["id"])
    name = db.one("SELECT name FROM folders WHERE id = ?", (folder_id,))["name"]
    rows = db.all_rows("SELECT r.* FROM folder_recipes fr JOIN recipes r ON r.id = fr.recipe_id WHERE fr.folder_id = ? ORDER BY r.title COLLATE NOCASE, r.id LIMIT ?",
                       (folder_id, MOST))
    if not rows:
        raise HTTPException(400, "This folder has no recipes to print yet.")
    e = html.escape
    contents = "".join(f"<li dir='auto'><a href='#r{row['id']}'>{e(row['title'])}</a></li>" for row in rows)
    cover = f"<section class='cover'><h1 dir='auto'>{e(name)}</h1><p>{len(rows)} recipe{'' if len(rows) == 1 else 's'}</p><ol>{contents}</ol></section>"
    log.info("Made a cookbook of \"%s\": %s recipes", name, len(rows))
    return _page(name, cover + "".join(_recipe(row, anchor=f"r{row['id']}") for row in rows))
