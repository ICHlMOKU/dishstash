"""Every address of the server, asked everything that can go wrong: with values no app sends, and as the wrong person.

A new address is in these tests by itself: they read what there is from the server.
"""

import json
import re

import pytest
from fastapi.openapi.utils import get_openapi
from fastapi.testclient import TestClient

from app import auth, db

ODD = [None, True, -1, 0, 2 ** 70, 1.5, float("inf"), float("nan"), "", "x", "\ud800", "\x00", "²", "x" * 5000, "http://[", "http://²", "9999-12-31", "../../etc",
       [], [None], [1], ["\ud800"], {}, {"a": 1}]
BAD_IDS = ["0", "-1", "9" * 23, "x", "%00", "²"]
NOT_ASKED = ("/api/backups", "/api/auth/setup", "/api/auth/logout")  # they replace or close what the other tests use


@pytest.fixture()
def house(app_module):
    """Two people and what the first one has. The second is in the shared folder and on the shared list."""
    people = []
    for name, admin in (("farah", 1), ("noor", 0), ("ivo", 0)):
        db.execute("INSERT INTO users (username, display_name, password_hash, is_admin, created_at) VALUES (?, ?, ?, ?, ?)",
                   (name, name.title(), auth.hash_password("secret123"), admin, db.now()))
        client = TestClient(app_module.app)  # an error the server didn't expect is raised here
        assert client.post("/api/auth/login", json={"username": name, "password": "secret123"}).status_code == 200
        client.id = db.one("SELECT id FROM users WHERE username = ?", (name,))["id"]
        people.append(client)
    owner, member, stranger = people
    shared = owner.post("/api/recipes", json={"title": "Soup", "ingredients": ["1 egg"], "steps": ["Boil."]}).json()["id"]
    private = owner.post("/api/recipes", json={"title": "Private pie", "ingredients": ["1 pie"], "steps": ["Eat."]}).json()["id"]
    folder = owner.post("/api/folders", json={"name": "Family"}).json()["id"]
    owner.post(f"/api/folders/{folder}/recipes", json={"recipe_id": shared})
    list_id = owner.get("/api/lists").json()[0]["id"]
    owner.post(f"/api/lists/{list_id}/items", json={"text": "milk"})
    item = owner.get(f"/api/lists/{list_id}").json()["items"][0]["id"]
    owner.post("/api/plan", json={"day": "2026-12-29", "slot": "Dinner", "recipe_id": private})
    for place in (f"folders/{folder}", f"lists/{list_id}"):
        code = owner.post(f"/api/{place}/invite").json()["code"]
        assert member.post(f"/api/invites/{code}/accept").status_code == 200
    ids = {"recipe_id": shared, "folder_id": folder, "list_id": list_id, "item_id": item, "user_id": owner.id, "member_id": owner.id,
           "entry_id": owner.get("/api/plan", params={"start": "2026-12-29"}).json()["entries"][0]["id"],
           "session_id": owner.get("/api/me/sessions").json()[0]["id"], "kind": "ollama", "platform": "instagram", "service": "dropbox"}
    yield owner, member, stranger, ids, private
    for client in people:
        db.execute("DELETE FROM users WHERE id = ?", (client.id,))


class Routes:
    def __init__(self, app_module, ids):
        self.spec = get_openapi(title="", version="", routes=app_module.app.routes)
        self.ids = ids

    def __iter__(self):
        for path, methods in sorted(self.spec["paths"].items()):
            for method, about in methods.items():
                if not path.startswith(NOT_ASKED):
                    yield method.upper(), path, about

    def path(self, path: str, value: str | None = None) -> str:
        return re.sub(r"\{(\w+)[^}]*\}", lambda found: value or str(self.ids.get(found[1], "x")), path)

    def shape(self, schema: dict, name: str = ""):
        """Something this address would take."""
        while "$ref" in schema:
            schema = self.spec["components"]["schemas"][schema["$ref"].rsplit("/", 1)[-1]]
        if "anyOf" in schema:
            return self.shape(schema["anyOf"][0], name)
        kind = schema.get("type")
        if kind == "object":
            fields = {key: self.shape(value, key) for key, value in schema.get("properties", {}).items()}
            return fields or {"title": "Taken over", "description": "", "notes": "", "author": "", "source_url": "", "ingredients": ["1 egg"], "steps": ["Boil."],
                              "servings": 2, "prep_minutes": 5, "nutrition": {"Calories": "5"}, "category": "soup", "diets": [], "folder_id": self.ids["folder_id"]}
        if kind == "array":
            return [self.shape(schema.get("items", {}), name)]
        if kind in ("integer", "number"):
            return self.ids.get(name, 1)
        if kind == "boolean":
            return True
        return {"day": "2026-12-29", "start": "2026-12-29", "slot": "Dinner", "language": "de", "password": "secret123"}.get(name, "x")

    def body(self, about: dict):
        found = about.get("requestBody", {}).get("content", {}).get("application/json")
        return self.shape(found["schema"]) if found else None


@pytest.fixture()
def offline(monkeypatch):
    """Nothing here may reach another computer."""
    import socket

    def none(*args, **kwargs):
        raise socket.gaierror("no network in this test")

    monkeypatch.setattr(socket, "getaddrinfo", none)


def everything() -> dict[str, list]:
    """All that is kept, but for what a refused request may change: when someone was last here, and an AI use that is taken
    and given back."""
    tables = [r[0] for r in db.conn().execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite%'")]
    return {table: [tuple(row) for row in db.conn().execute(f"SELECT * FROM {table}")] for table in tables if table not in ("sessions", "ai_usage", "ai_uses")}


def test_no_value_breaks_the_server(app_module, house, offline, monkeypatch):
    """No unexpected error, and a request that is refused leaves nothing behind."""
    from app import categories, jobs

    monkeypatch.setattr(jobs, "_run", lambda *args: None)
    monkeypatch.setattr(categories, "start", lambda *args: None)  # it sorts in the background, whenever it gets to it
    owner, _, _, ids, _ = house
    routes = Routes(app_module, {**ids, "user_id": house[1].id, "session_id": 0})  # who asks stays signed in
    broken, asked = set(), 0
    changed = lambda: db.conn().execute("PRAGMA data_version").fetchone()[0]  # noqa: E731  (goes up when someone else writes)
    version, kept = changed(), everything()

    def ask(method, path, **more):
        nonlocal asked, version, kept
        asked += 1
        try:
            status = owner.request(method, path, **more).status_code
        except Exception as exc:  # what a person would see as "Internal Server Error"
            status = f"{exc.__class__.__name__}: {str(exc)[:80]}"
        if status == 500 or isinstance(status, str):
            broken.add(f"{method} {path[:60]} {str(more)[:120]}: {status}")
        if changed() != version:
            before, version, kept = kept, changed(), everything()
            if isinstance(status, int) and status >= 400 and kept != before:
                broken.add(f"{method} {path[:60]} {str(more)[:120]}: {status}, but it changed {[t for t in kept if kept[t] != before[t]]}")

    for method, path, about in routes:
        if "multipart/form-data" in about.get("requestBody", {}).get("content", {}):
            for data in (b"", b"x", b"\xff\xd8\xff\xe0" + b"\0" * 50, b"\x89PNG\r\n\x1a\n", b"GIF89a\xff\xff\xff\xff\x00", b"a\tb\tc\td\te\tsessionid\t\xff"):
                for name in ("file", "files"):
                    ask(method, routes.path(path), files={name: ("x.jpg", data)})
                    for value in ("", "x", "9" * 23, "\x00"):
                        ask(method, routes.path(path), files={name: ("\x00", data)}, data={"folder_id": value})
        whole = method == "DELETE" and path.count("{") == 1  # with a real number it would take away what the rest needs
        body = routes.body(about)
        if "{" in path:
            for value in BAD_IDS:
                ask(method, routes.path(path, value), **({"json": body} if body is not None else {}))
        for name in [q["name"] for q in about.get("parameters", []) if q["in"] == "query"]:
            for value in ("", "x", "-1", "9" * 23, "\x00", "2026-13-45", "9999-12-31", "0001-01-01"):
                ask(method, routes.path(path), params={"start": "2026-12-29", name: value})
        if whole or body is None:
            continue
        for value in ODD:
            ask(method, routes.path(path), content=json.dumps(value), headers={"content-type": "application/json"})
            for name in body:
                ask(method, routes.path(path), content=json.dumps({**body, name: value}), headers={"content-type": "application/json"})
        for raw in (b"", b"{", b"\xff\xfe", b"[" * 100_000):
            ask(method, routes.path(path), content=raw, headers={"content-type": "application/json"})
    assert asked > 3000, "the server's addresses were found"
    assert owner.get("/api/lists").status_code == 200, "still signed in, so everything was really asked"
    assert not broken, "\n".join(sorted(broken))


def test_nobody_changes_or_sees_what_isnt_theirs(app_module, house, offline):
    owner, member, stranger, ids, private = house
    routes = Routes(app_module, ids)
    tables = [r[0] for r in db.conn().execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite%'")
              if r[0] not in ("ai_usage", "ai_uses")]  # the owner's own new recipes are still being sorted meanwhile, which counts there
    together = {"grocery_items", "grocery_lists"}  # everyone on a list writes on it

    def what_the_owner_has(but=()):
        rows = set()
        for table in tables:
            if table in but:
                continue
            columns = [c[1] for c in db.conn().execute(f"PRAGMA table_info({table})")]
            for values in db.conn().execute(f"SELECT * FROM {table}"):
                row = dict(zip(columns, tuple(values)))
                if owner.id in [row.get(c) for c in ("user_id", "owner_id", "created_by")] or (table == "users" and row["id"] == owner.id):
                    row.pop("last_seen", None)
                    rows.add((table, str(sorted(row.items(), key=str))))
        return rows

    for who, recipe, shared in ((stranger, ids["recipe_id"], ()), (stranger, private, ()), (member, private, together), (member, ids["recipe_id"], together)):
        routes.ids = {**ids, "recipe_id": recipe}
        for method, path, about in routes:
            if path.startswith("/api/auth"):
                continue
            body = routes.body(about)
            before = what_the_owner_has(shared)
            answer = who.request(method, routes.path(path), params={"start": "2026-12-29"} if "plan" in path and method == "GET" else None,
                                 **({"json": body} if body is not None else {}))
            assert what_the_owner_has(shared) == before, f"{method} {path} as {'the member' if who is member else 'a stranger'}: {answer.status_code}"
            assert "Private pie" not in answer.text, f"{method} {path} shows it"
