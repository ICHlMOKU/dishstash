"""Whether there is a newer Dishstash: asked seldom, only for the admin, and never a reason for anything to fail."""

import contextlib
import types
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from app import updates


@pytest.fixture
def github(monkeypatch):
    it = types.SimpleNamespace(asked=0, version="v1.42.0", hours=5.0, fails=None)

    class Client:
        def get(self, url):
            assert url == updates.LATEST
            it.asked += 1
            if it.fails:
                raise it.fails
            out = (datetime.now(timezone.utc) - timedelta(hours=it.hours)).strftime("%Y-%m-%dT%H:%M:%SZ")
            return httpx.Response(200, json={"tag_name": it.version, "published_at": out}, request=httpx.Request("GET", url))

    monkeypatch.setattr(updates.net, "client", lambda **_: contextlib.nullcontext(Client()))
    monkeypatch.setattr(updates, "_known", None)
    monkeypatch.delenv("DISHSTASH_UPDATE_CHECK", raising=False)
    return it


def test_a_newer_one_is_said_and_github_isnt_asked_each_time(github):
    assert [updates.newer_than(mine) for mine in ("1.41.0-abc1234", "1.42.0-abc1234", "1.43.0", "1.9.0")] == ["1.42.0", "", "", "1.42.0"]
    assert github.asked == 1


def test_a_build_of_ones_own_or_switched_off_asks_nobody(github, monkeypatch):
    assert updates.newer_than("dev") == ""
    monkeypatch.setenv("DISHSTASH_UPDATE_CHECK", "false")
    assert updates.newer_than("1.41.0") == "" and github.asked == 0


def test_the_first_hour_the_servers_image_may_not_be_there_yet(github):
    github.hours = 0.2
    assert updates.newer_than("1.41.0") == "" and 0 < updates._known[1] <= updates.READY_AFTER


@pytest.mark.parametrize("wrong", [httpx.ConnectError("no internet"), httpx.HTTPStatusError("403", request=None, response=None), ValueError("not JSON")])
def test_no_answer_is_no_update(github, wrong):
    github.fails = wrong
    assert updates.newer_than("1.41.0") == "" and updates.newer_than("1.41.0") == "" and github.asked == 1


@pytest.mark.parametrize("version", ["nightly", "", None, "v1", "v1.42.0; rm"])
def test_a_strange_version_is_no_update(github, version):
    github.version = version
    assert updates.newer_than("1.41.0") == ""


def test_only_the_admin_is_told(owner, github, monkeypatch, app_module):
    from fastapi.testclient import TestClient

    monkeypatch.setenv("DISHSTASH_VERSION", "1.41.0-abc1234")
    assert owner.get("/api/update").json() == {"latest": "1.42.0"}
    assert TestClient(app_module.app).get("/api/update").status_code == 401
