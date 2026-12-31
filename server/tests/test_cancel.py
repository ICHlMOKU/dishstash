"""Cancelling a recipe that is being saved: it stops where it is, nothing is left of it, and it costs nothing."""

import threading
import time
import types

import pytest

from app import ai, cancel, db, images, jobs, logbook, quota, settings, videos
from app.importers import pipeline, social

GOOD = {"title": "Dip", "description": "", "servings": 4, "prep_minutes": 5, "cook_minutes": 20, "notes": "", "is_recipe": True, "category": "dip",
        "diets": [], "ingredients": [{"section": "", "text": "1 cup spinach"}], "steps": ["Mix everything.", "Bake for 20 minutes."]}


class Gate:
    """Something that takes a while: the test cancels while it's there."""

    def __init__(self):
        self.reached, self.go = threading.Event(), threading.Event()

    def __call__(self):
        self.reached.set()
        assert self.go.wait(20)


@pytest.fixture
def video(owner, monkeypatch, tmp_path):
    """A post with a video, which every part of the server handles in steps the test can stop at."""
    gates = {}

    def at(where):
        if where in gates:
            gates[where]()

    def ytdlp(page, platform):
        target = videos.path("half.mp4")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"x")
        at("downloading")
        try:
            cancel.check()
        except cancel.Cancelled:
            target.unlink()
            raise
        return "half.mp4"

    class Whisper:
        def transcribe(self, *_, **__):
            def said():
                for n in range(3):
                    if n == 1:
                        at("listening")
                    yield types.SimpleNamespace(start=n, end=n + 1, text="words")
                at("heard it all")
            return said(), types.SimpleNamespace(language="en", duration=3)

    def chat(*_, **__):
        at("the AI")
        return dict(GOOD)

    def picture(*_, **__):
        at("the photo")
        (db.IMAGE_DIR / "cancel.jpg").parent.mkdir(parents=True, exist_ok=True)
        (db.IMAGE_DIR / "cancel.jpg").write_bytes(b"x")
        return "cancel.jpg"

    monkeypatch.setattr(ai, "configured", lambda: True)
    monkeypatch.setattr(ai, "_chat", chat)
    monkeypatch.setattr(settings, "transcribe_enabled", lambda: True)
    monkeypatch.setattr(videos, "download_with_ytdlp", ytdlp)
    monkeypatch.setattr(social, "_get_whisper", Whisper)
    monkeypatch.setattr(pipeline, "_look", lambda *a: "")
    monkeypatch.setattr(images, "download", picture)
    monkeypatch.setattr(jobs.moments, "start", lambda *a: None)
    monkeypatch.setattr(social, "fetch_post", lambda url, platform: at("the post") or social.Post(
        url=url, platform=platform, caption="", author="Sue", is_video=True, image_url="https://x/p.jpg"))
    return gates


def start(owner):
    return owner.post("/api/imports", json={"url": f"https://www.tiktok.com/@sue/video/{time.monotonic_ns()}"}).json()["id"]


def last_line(job):
    for _ in range(200):
        lines = [line for line in logbook.ring.read(limit=5000) if line.get("task") == f"save-{job}" and line.get("result")]
        if lines and job not in cancel._asked:
            return lines[-1]
        time.sleep(0.05)
    raise AssertionError("it never ended")




@pytest.mark.parametrize("where", ["the post", "downloading", "listening", "heard it all", "the AI", "the photo"])
def test_wherever_it_is_it_stops_and_leaves_nothing(owner, video, where):
    gate = video[where] = Gate()
    before, uses = db.one("SELECT COUNT(*) AS n FROM recipes")["n"], quota.everyone_today()
    job = start(owner)
    assert gate.reached.wait(20), where
    answer = owner.delete(f"/api/imports/{job}").json()
    assert answer == {"ok": True, "cancelled": True}
    assert job not in [one["id"] for one in owner.get("/api/imports").json()] and owner.get(f"/api/imports/{job}").status_code == 404
    gate.go.set()
    end = last_line(job)
    assert end["result"] == "cancelled" and end["level"] == "info" and "cancelled saving a link\nNothing was saved" in end["message"]
    assert db.one("SELECT COUNT(*) AS n FROM recipes")["n"] == before and quota.everyone_today() == uses
    assert not videos.path("half.mp4").exists() and not (db.IMAGE_DIR / "cancel.jpg").exists()
    assert not db.one("SELECT 1 FROM video_subtitles WHERE video = 'half.mp4'")
    assert not any("Traceback" in line["message"] for line in logbook.ring.read(limit=5000) if line.get("task") == f"save-{job}")


def test_one_that_waits_its_turn_never_begins(owner, video):
    gate = video["the post"] = Gate()
    first, second, third = (start(owner) for _ in range(3))
    assert gate.reached.wait(20)
    assert owner.delete(f"/api/imports/{third}").json()["cancelled"]
    for job in (first, second):
        assert owner.delete(f"/api/imports/{job}").json()["cancelled"]
    gate.go.set()
    assert "before it began" in last_line(third)["message"]
    assert [last_line(job)["result"] for job in (first, second)] == ["cancelled"] * 2


def test_once_its_saved_its_too_late(owner, video, monkeypatch):
    gate, real = Gate(), jobs._add_to_folder
    monkeypatch.setattr(jobs, "_add_to_folder", lambda *a: (gate(), real(*a)))  # saved, and still busy with the rest
    job = start(owner)
    assert gate.reached.wait(20)
    assert owner.delete(f"/api/imports/{job}").json() == {"ok": True, "cancelled": False}
    gate.go.set()
    assert last_line(job)["result"] in ("saved", "check")
    done = owner.get(f"/api/imports/{job}").json()
    assert done["status"] == "done" and done["recipe"]["title"] == "Dip"
    assert owner.delete(f"/api/imports/{job}").json()["cancelled"] is False  # taking it off the list
    assert owner.get(f"/api/imports/{job}").status_code == 404


def test_nobody_else_can_cancel_it_and_the_next_one_works(owner, video):
    gate = video["the post"] = Gate()
    job = start(owner)
    assert gate.reached.wait(20)
    assert jobs.stop(job, 999_999) is False and owner.get(f"/api/imports/{job}").json()["status"] == "working"
    assert owner.delete(f"/api/imports/{job}").json()["cancelled"]
    gate.go.set()
    last_line(job)
    video.clear()
    assert last_line(start(owner))["result"] in ("saved", "check")


def test_a_real_download_stops_at_once(app_module, monkeypatch):
    import contextlib

    class Client:
        @contextlib.contextmanager
        def stream(self, *_):
            def bits(_):
                yield b"x" * 100
                cancel.ask("job")
                yield b"x" * 100
                raise AssertionError("went on")
            yield types.SimpleNamespace(status_code=200, iter_bytes=bits)

    monkeypatch.setattr(videos.net, "client", lambda **_: contextlib.nullcontext(Client()))
    db.VIDEO_DIR.mkdir(parents=True, exist_ok=True)
    before = set(db.VIDEO_DIR.iterdir())
    cancel.expect("job")
    cancel.begin("job")
    try:
        with pytest.raises(cancel.Cancelled):
            videos.fetch("https://x/", "instagram", "https://x/v.mp4")
    finally:
        cancel.end("job")
    assert set(db.VIDEO_DIR.iterdir()) == before


def test_yt_dlp_itself_lets_it_through(app_module, monkeypatch, tmp_path):
    """The real downloader, with a file from this machine: it has to stop, not to try again or say it's an error of its own."""
    import functools
    import http.server

    (tmp_path / "v.mp4").write_bytes(b"\0\0\0\x18ftypmp42" + b"x" * 3_000_000)
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(tmp_path))
    handler.log_message = lambda *a: None
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(social, "ytdlp_safety", lambda *a: {})
    monkeypatch.setattr(social, "ytdlp_sign_ins", lambda platform: [None, None])
    times = []
    monkeypatch.setattr(videos, "_stop_when_too_big", lambda now: (times.append(now["status"]), cancel.ask("job")))
    db.VIDEO_DIR.mkdir(parents=True, exist_ok=True)
    before = set(db.VIDEO_DIR.iterdir())
    cancel.expect("job")
    cancel.begin("job")
    try:
        with pytest.raises(cancel.Cancelled):
            videos.fetch(f"http://127.0.0.1:{server.server_port}/v.mp4", "web")
    finally:
        cancel.end("job")
        server.shutdown()
    assert len(times) == 1 and set(db.VIDEO_DIR.iterdir()) == before
