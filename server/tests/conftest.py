import os
import sys
import tempfile
from pathlib import Path

import pytest

DATA = tempfile.mkdtemp(prefix="dishstash-test-")
os.environ["DISHSTASH_DATA"] = DATA
os.environ["DISHSTASH_AUTO_BACKUP"] = "false"
os.environ["DISHSTASH_SETUP_CODE"] = "TEST-CODE"
os.environ.setdefault("OLLAMA_URL", "")
os.environ.setdefault("OLLAMA_MODEL", "")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

FIXTURES = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture(scope="session")
def app_module():
    from app import main

    return main


@pytest.fixture()
def fixture_text():
    def read(name: str) -> str:
        return (FIXTURES / name).read_text(encoding="utf-8")

    return read


@pytest.fixture(scope="module")
def owner(app_module):
    """An admin, signed in, for the test files that don't make their own."""
    from uuid import uuid4

    from fastapi.testclient import TestClient

    from app import auth, db, logbook

    logbook.setup()
    name = f"owner{uuid4().hex[:8]}"
    db.execute("INSERT INTO users (username, display_name, password_hash, is_admin, created_at) VALUES (?, 'Owner', ?, 1, ?)",
               (name, auth.hash_password("secret123"), db.now()))
    client = TestClient(app_module.app)
    assert client.post("/api/auth/login", json={"username": name, "password": "secret123"}).status_code == 200
    return client


@pytest.fixture(autouse=True)
def nobodys_website(monkeypatch):
    """No test looks somebody's profile or website up on the real internet."""
    from app.importers import creator_site

    monkeypatch.setattr(creator_site, "_get", lambda client, url, headers=None: (url, ""))
