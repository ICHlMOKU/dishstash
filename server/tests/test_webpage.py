"""The web page: it opens at each of its addresses, only from this server, and works out amounts like the phone app."""

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from app import webpage

SERVER = Path(__file__).resolve().parents[1]
WEB = SERVER / "app" / "web"
sys.path.insert(0, str(SERVER / "tools"))


@pytest.fixture(scope="module")
def client(app_module):
    from fastapi.testclient import TestClient

    with TestClient(app_module.app) as c:
        yield c


def test_every_address_opens_the_page(client):
    for place in ("/", "/recipes", "/recipes/12", "/recipes/12/cook", "/folders/3", "/plan", "/groceries", "/settings", "/settings/logs", "/invite/abc", "/shared/abc"):
        answer = client.get(place)
        assert answer.status_code == 200, place
        assert f"/web/{webpage.V}/app.js" in answer.text and "{{v}}" not in answer.text
        assert "script-src 'self';" in answer.headers["content-security-policy"]
        assert answer.headers["x-frame-options"] == "DENY"


def test_an_address_that_isnt_there(client):
    page = client.get("/nowhere", headers={"accept": "text/html"})
    assert page.status_code == 404 and f"/web/{webpage.V}/app.js" in page.text
    assert client.get("/api/nowhere", headers={"accept": "text/html"}).json() == {"detail": "Not Found"}
    assert client.get("/nowhere").json() == {"detail": "Not Found"}


def test_every_file_the_page_asks_for_is_there(client):
    for script in WEB.rglob("*.js"):
        text = script.read_text(encoding="utf-8")
        for name in re.findall(r"(?:from|import) '(\.[^']+)'", text) + re.findall(r"new URL\('(\.[^']+)', import\.meta\.url\)", text):
            there = (script.parent / name).resolve().relative_to(WEB).as_posix()
            assert there == "." or client.get(f"/web/{webpage.V}/{there}").status_code == 200, f"{script.name} asks for {name}"
    for name in re.findall(r"url\((fonts/[^)]+)\)", (WEB / "app.css").read_text()):
        assert client.get(f"/web/{webpage.V}/{name}").status_code == 200, name
    icons = set(re.findall(r"""(?:icon=|icon: |name=)["']([a-z][a-z0-9-]+)["']""", "".join(p.read_text() for p in WEB.rglob("*.js"))))
    known = (WEB / "icons.js").read_text()
    assert not [name for name in icons if f"'{name}'" not in known and f'"{name}"' not in known and f"\n  {name}:" not in known]


def test_the_food_pictures_are_the_apps(client):
    for name in ("categories/kebab", "diets/keto", "ingredients/salt"):
        answer = client.get(f"/web/{webpage.V}/pictures/{name}.png")
        assert answer.status_code == 200 and answer.headers["content-type"] == "image/png", name


@pytest.mark.parametrize("name", ["../main.py", "..%2fmain.py", "pictures/../../../main.py", "%2e%2e/main.py", "index.html", "sw.js/../../db.py", "pictures/%2e%2e/%2e%2e/pubspec.yaml"])
def test_only_the_pages_own_files_are_sent(client, name):
    answer = client.get(f"/web/{webpage.V}/{name}")
    assert answer.status_code == 404


def test_other_websites_cant_use_someones_sign_in(client):
    body = {"username": "nobody", "password": "nothing"}
    ok = client.post("/api/auth/login", json=body)
    assert ok.status_code != 403
    for headers in ({"Sec-Fetch-Site": "cross-site"}, {"Sec-Fetch-Site": "same-site"}, {"Origin": "https://evil.example"}, {"Origin": "null"}):
        assert client.post("/api/auth/login", json=body, headers=headers).status_code == 403, headers
    for headers in ({"Origin": "http://testserver"}, {"Origin": "https://food.example", "X-Forwarded-Host": "food.example"},
                    {"Origin": "https://food.example", "Sec-Fetch-Site": "same-origin"}, {"Origin": "http://testserver:8484"}):
        assert client.post("/api/auth/login", json=body, headers=headers).status_code != 403, headers


def test_it_can_be_put_on_a_home_screen(client):
    manifest = client.get("/manifest.webmanifest").json()
    assert manifest["display"] == "standalone"
    for icon in manifest["icons"]:
        assert client.get(icon["src"]).status_code == 200
    worker = client.get("/sw.js")
    assert "{{v}}" not in worker.text and "/* files */" not in worker.text
    assert "/api/" not in worker.text  # answers with someone's data are kept by the page, which wipes them on signing out
    for name in json.loads(re.search(r"const OWN = (\[.*?\]);", worker.text).group(1)):
        assert client.get(name).status_code == 200, name


def test_words_and_lists_are_the_apps():
    import build_web_data

    assert (WEB / "logic" / "data.js").read_text(encoding="utf-8") == build_web_data.text(), \
        "the app's lists changed: run python tools/build_web_data.py"


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_amounts_and_times_come_out_like_in_the_app():
    done = subprocess.run(["node", str(SERVER / "tests" / "web" / "same_as_the_app.mjs")], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stdout[-3000:] + done.stderr[-3000:]

