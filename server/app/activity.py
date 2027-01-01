"""One line in the server log for everything anyone changes: who did what, in plain words.

Reading (GET) isn't logged unless it fails or is slow, and what was sent never is (it can hold passwords and keys). A
request that failed is a warning with who asked, the reason and the phone it came from.
Requests whose own code writes a fuller line (testing an AI, cloud storage, limits, imports) are left to it.
"""

from __future__ import annotations

import logging
import re

from . import db

log = logging.getLogger("dishstash.activity")

# (method, path pattern, words). None: the endpoint writes its own line.
_ACTIONS: list[tuple[str, str, str | None]] = [
    ("POST", r"/api/auth/login", None),
    ("POST", r"/api/auth/logout", "signed out"),
    ("POST", r"/api/auth/setup", "set up this server's first account (the admin)"),
    ("POST", r"/api/auth/register", "made an account with an invite"),
    ("PUT", r"/api/me", "changed their name"),
    ("PUT", r"/api/me/settings", "changed their app settings (units)"),
    ("DELETE", r"/api/me/sessions/(\d+)", None),
    ("DELETE", r"/api/me/sessions", None),
    ("PUT", r"/api/me/password", None),
    ("POST", r"/api/imports", None),
    ("POST", r"/api/imports/photos", None),
    ("DELETE", r"/api/imports/(\d+|[\w-]+)", None),
    ("POST", r"/api/recipes", None),
    ("PUT", r"/api/recipes/(\d+)", "edited recipe {0}"),
    ("DELETE", r"/api/recipes/(\d+)", "deleted recipe {0}"),
    ("POST", r"/api/recipes/(\d+)/image", "changed the photo of recipe {0}"),
    ("DELETE", r"/api/recipes/(\d+)/image", "removed the photo of recipe {0}"),
    ("DELETE", r"/api/recipes/(\d+)/video", "removed the video of recipe {0}"),
    ("PUT", r"/api/recipes/(\d+)/category", None),
    ("PUT", r"/api/recipes/(\d+)/diets", None),
    ("PUT", r"/api/recipes/(\d+)/mark", "changed their favourite or note on recipe {0}"),
    ("POST", r"/api/recipes/(\d+)/cooked", "cooked recipe {0}"),
    ("DELETE", r"/api/recipes/(\d+)/cooked", "took back cooking recipe {0}"),
    ("PUT", r"/api/recipes/(\d+)/cooked/(\d+)", "gave stars to recipe {0}"),
    ("DELETE", r"/api/recipes/(\d+)/cooked/(\d+)", "removed a time they cooked recipe {0}"),
    ("POST", r"/api/recipes/(\d+)/cooked/(\d+)/image", "added their own photo of recipe {0}"),
    ("DELETE", r"/api/recipes/(\d+)/cooked/(\d+)/image", "removed their own photo of recipe {0}"),
    ("POST", r"/api/recipes/(\d+)/print", "printed recipe {0}"),
    ("GET", r"/api/folders/(\d+)/print", "printed folder {0} as a cookbook"),
    ("PUT", r"/api/me/food", "changed the food they have at home"),
    ("PUT", r"/api/me/target", "changed their target for a day"),
    ("POST", r"/api/recipes/(\d+)/translate", None),
    ("POST", r"/api/recipes/(\d+)/video/played", None),
    ("POST", r"/api/recipes/cookable", "looked for recipes to cook with what's at home"),
    ("POST", r"/api/offline", None),
    ("POST", r"/api/recipes/(\d+)/speech", None),
    ("POST", r"/api/recipes/(\d+)/nutrition", "asked for nutrition for recipe {0}"),
    ("POST", r"/api/recipes/(\d+)/moments", "asked for the steps of recipe {0} in its video"),
    ("POST", r"/api/recipes/(\d+)/subtitles", "asked for subtitles in the video of recipe {0}"),
    ("POST", r"/api/recipes/(\d+)/cheaper", "asked for cheaper swaps for recipe {0}"),
    ("POST", r"/api/recipes/(\d+)/cheaper/apply", "applied cheaper swaps to recipe {0}"),
    ("POST", r"/api/recipes/(\d+)/copy", "saved a copy of recipe {0}"),
    ("POST", r"/api/recipes/(\d+)/share", "made a share link for recipe {0}"),
    ("DELETE", r"/api/recipes/(\d+)/share", "turned off the share link of recipe {0}"),
    ("POST", r"/api/shared/([\w-]+)/save", "saved a shared recipe"),
    ("POST", r"/api/folders", "made a folder"),
    ("PUT", r"/api/folders/(\d+)", "renamed folder {0}"),
    ("DELETE", r"/api/folders/(\d+)", "deleted folder {0}"),
    ("POST", r"/api/folders/(\d+)/recipes", "added a recipe to folder {0}"),
    ("DELETE", r"/api/folders/(\d+)/recipes/(\d+)", "took recipe {1} out of folder {0}"),
    ("POST", r"/api/folders/(\d+)/invite", "made an invite link for folder {0}"),
    ("DELETE", r"/api/folders/(\d+)/members/(\d+)", "removed person {1} from folder {0}"),
    ("POST", r"/api/invites/([\w-]+)/accept", "joined with an invite link"),
    ("POST", r"/api/lists", "made a grocery list"),
    ("PUT", r"/api/lists/(\d+)", "renamed grocery list {0}"),
    ("DELETE", r"/api/lists/(\d+)", "deleted grocery list {0}"),
    ("POST", r"/api/lists/(\d+)/items", "added an item to grocery list {0}"),
    ("PUT", r"/api/lists/(\d+)/items/(\d+)", "changed an item on grocery list {0}"),
    ("DELETE", r"/api/lists/(\d+)/items/(\d+)", "deleted an item from grocery list {0}"),
    ("POST", r"/api/lists/(\d+)/recipes", None),
    ("POST", r"/api/lists/(\d+)/clear", "cleared the ticked items on grocery list {0}"),
    ("POST", r"/api/lists/(\d+)/invite", "made an invite link for grocery list {0}"),
    ("DELETE", r"/api/lists/(\d+)/members/(\d+)", "removed person {1} from grocery list {0}"),
    ("POST", r"/api/plan", "added a meal to the plan"),
    ("PUT", r"/api/plan/(\d+)", "moved or changed meal {0} in the plan"),
    ("DELETE", r"/api/plan/(\d+)", "took meal {0} off the plan"),
    ("POST", r"/api/plan/ideas", "asked for ideas for the week"),
    ("POST", r"/api/plan/many", "put a week of ideas on the plan"),
    ("PUT", r"/api/me/pantry", "changed what is always at home"),
    ("POST", r"/api/recipes/(\d+)/ask", "asked a question about recipe {0}"),
    ("PUT", r"/api/push/evening", "turned on evening reminders in a browser"),
    ("POST", r"/api/push/evening/now", ""),
    ("POST", r"/api/push/evening/stop", "turned off evening reminders in a browser"),
    ("POST", r"/api/plan/to-list", "added the plan's ingredients to a grocery list"),
    ("POST", r"/api/users", "added a person"),
    ("PUT", r"/api/users/(\d+)/password", "set a new password for person {0}"),
    ("PUT", r"/api/users/(\d+)/limits", None),
    ("DELETE", r"/api/users/(\d+)", "deleted person {0}"),
    ("PUT", r"/api/settings", "changed listening to videos"),
    ("POST", r"/api/settings/test-ai", "tested an Ollama address"),
    ("POST", r"/api/settings/instagram-cookies", "uploaded an Instagram sign-in file"),
    ("DELETE", r"/api/settings/instagram-cookies", "removed the Instagram sign-in file"),
    ("POST", r"/api/settings/login/(\w+)", None),
    ("DELETE", r"/api/settings/login/(\w+)", None),
    ("PUT", r"/api/settings/logins-shared", None),
    ("POST", r"/api/settings/ai/(\w+)/test", None),
    ("PUT", r"/api/settings/ai/(\w+)", None),
    ("DELETE", r"/api/settings/ai/(\w+)", None),
    ("PUT", r"/api/settings/ai-order", None),
    ("PUT", r"/api/settings/ai-source", None),
    ("POST", r"/api/me/export", "asked for an export of their recipes"),
    ("POST", r"/api/me/import", "opened the page to import recipes"),
    ("POST", r"/api/push/timers", "started a timer in the browser"),
    ("DELETE", r"/api/push/timers/([\w-]+)", "stopped a timer in the browser"),
    ("POST", r"/api/backups", None),
    ("POST", r"/api/backups/([\w.-]+)/restore", None),
    ("POST", r"/api/backups/([\w.-]+)/download", "asked to download backup {0}"),
    ("POST", r"/api/backups/upload", "opened the page to restore a backup from a file"),
    ("POST", r"/api/storage/test", None),
    ("PUT", r"/api/storage", None),
    ("POST", r"/api/storage/move", None),
    ("DELETE", r"/api/storage", None),
    ("PUT", r"/api/storage/apps/(\w+)", None),
    ("DELETE", r"/api/storage/apps/(\w+)", None),
    ("POST", r"/api/storage/connect", None),
    ("POST", r"/api/storage/callback", None),
    ("PUT", r"/api/me/storage", None),
    ("POST", r"/api/me/storage/move", None),
    ("DELETE", r"/api/me/storage", None),
]
_COMPILED = [(method, re.compile(pattern + r"/?$"), words) for method, pattern, words in _ACTIONS]


def describe(method: str, path: str) -> str | None:
    """What a change-making request did, in plain words; None when it isn't logged here."""
    if method in ("GET", "HEAD", "OPTIONS"):
        return None
    for wanted, pattern, words in _COMPILED:
        if wanted == method:
            found = pattern.fullmatch(path)
            if found:
                return words.format(*found.groups()) if words else None
    return f"{method} {path}" if path.startswith("/api/") else None


_NAMED = {"recipe": ("recipes", "title"), "folder": ("folders", "name"), "grocery list": ("grocery_lists", "name"),
          "person": ("users", "display_name")}
_PATHS = [(re.compile(rf"/api/{part}/(\d{{1,18}})(?!\d)"), kind)
          for part, kind in (("recipes", "recipe"), ("folders", "folder"), ("lists", "grocery list"), ("users", "person"),
                             (r"(?:folders|lists)/\d+/members", "person"), (r"folders/\d+/recipes", "recipe"))]


def names(path: str) -> dict[str, str]:
    """What the numbers in a request's address are called: {"recipe 7": "Garlic noodles"}. Read before the request
    runs, as a deleted recipe has no name afterwards."""
    found = {}
    for pattern, kind in _PATHS:
        match = pattern.match(path)
        if match:
            table, column = _NAMED[kind]
            row = db.one(f"SELECT {column} AS name FROM {table} WHERE id = ?", (int(match.group(1)),))
            if row and row["name"]:
                found[f"{kind} {match.group(1)}"] = str(row["name"])[:80]
    return found


def _named(words: str, known: dict[str, str]) -> str:
    return re.sub(r"\b(recipe|folder|grocery list|person) \d+",
                  lambda m: f'{m.group(0)} "{known[m.group(0)]}"' if m.group(0) in known else m.group(0), words)


SLOW = 4.0  # seconds after which a request that worked is worth a line
# how a video ran is told when it's closed; measuring that video wakes a sleeping disk, and nobody waits for it
_TAKES_ITS_TIME = re.compile(r"/api/(recipes/\d+/(translate|speech|cheaper|ask|video/played)|settings/|storage|me/storage|backups|imports/photos)")


def record(method: str, path: str, status: int, who: str | None, *, known: dict[str, str] | None = None,
           device: str = "", took: float = 0.0, reason: str = "") -> None:
    under = " · ".join(part for part in (device, f"{took:.1f} s") if part)
    if status >= 400:
        path = re.sub(r"/(invites|shared)/[\w-]+", r"/\1/…", path)  # the code in a link lets anyone in
        if status == 401 and not who:
            reason = reason or "not signed in"
        said = reason.partition("\n")
        log.warning("%s: %s\n%s", who or "Someone", said[0] or "the server couldn't do what was asked",
                    "\n".join(part for part in (said[2], f"{method} {path} failed ({status})", under) if part))
        return
    words = describe(method, path)
    if words:
        log.info("%s %s\n%s", who or "Someone", _named(words, known or {}), under)
    elif took > SLOW and not _TAKES_ITS_TIME.match(path):
        log.warning("Slow answer for %s: %s %s\n%s", who or "someone", method, path, under)
