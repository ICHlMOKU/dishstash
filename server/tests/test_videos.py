"""What a saved video is, that one can't be bigger than is kept, and how it ran on somebody's screen."""

import shutil
import subprocess
import sys
import types

import pytest

from app import db, logbook, videos

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None, reason="needs ffmpeg")


@pytest.fixture
def clip(app_module):
    def make(name="clip.mp4", rate=50, seconds=2, sound=True, more=()):
        path = db.VIDEO_DIR / name
        path.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"testsrc2=size=320x180:rate={rate}:duration={seconds}",
                        *(["-f", "lavfi", "-i", f"sine=duration={seconds}"] if sound else []), "-c:v", "libx264", "-pix_fmt", "yuv420p", *more, str(path)], check=True, timeout=60)
        return name
    return make


@needs_ffmpeg
def test_the_log_says_what_kind_of_video_it_is(clip):
    it = videos.facts(clip())
    assert (it["width"], it["height"], it["rate"], round(it["seconds"]), it["picture"], it["sound"]) == (320, 180, 50, 2, "h264", "aac")
    words = videos.in_words(it)
    assert words.startswith("320 × 180, 50 pictures a second, 2 s, ") and words.endswith("Mbit/s), h264 with aac sound")
    assert videos.in_words(videos.facts(clip("silent.mp4", rate=25, sound=False))).endswith("h264, no sound")


@pytest.mark.parametrize("name", ["gone.mp4", "broken.mp4", "../../etc/passwd"])
def test_one_that_cant_be_read_is_nothing_to_worry_about(app_module, name):
    if name == "broken.mp4":
        db.VIDEO_DIR.mkdir(parents=True, exist_ok=True)
        (db.VIDEO_DIR / name).write_bytes(b"not a video")
    assert videos.facts(name) == {} and videos.in_words({}) == ""


def test_pictures_that_are_missing_in_the_video_itself_are_said():
    it = {"bytes": 1024 ** 2, "seconds": 100, "width": 1920, "height": 1080, "rate": 24.0, "steady": 60.0, "picture": "h264", "sound": "aac"}
    assert "24 pictures a second of the 60 it was made for" in videos.in_words(it)
    assert "made for" not in videos.in_words({**it, "steady": 25.0}) and "made for" not in videos.in_words({**it, "steady": 90000.0})


def test_a_download_without_a_size_stops_when_its_too_big(app_module, monkeypatch):
    got = []

    class Downloader:
        def __init__(self, options):
            self.options = options

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def download(self, links):
            assert "manifest-filesize-approx" in self.options["compat_opts"]
            half = self.options["outtmpl"].replace("%(ext)s", "mp4.part")
            open(half, "wb").write(b"x")
            for mb in range(0, 1000, 50):
                got.append(mb)
                for hook in self.options["progress_hooks"]:
                    hook({"status": "downloading", "downloaded_bytes": mb * 1024 ** 2})

    monkeypatch.setitem(sys.modules, "yt_dlp", types.SimpleNamespace(YoutubeDL=Downloader))
    monkeypatch.setattr("app.importers.social.ytdlp_safety", lambda *a: {})
    monkeypatch.setattr("app.importers.social.ytdlp_sign_ins", lambda platform: [None, None])
    assert videos.fetch("https://www.youtube.com/watch?v=x", "youtube") is None
    assert got[-1] == 450 and got.count(0) == 1  # and it isn't tried once more
    assert videos.problem() == "the video is bigger than 400 MB" and not list(db.VIDEO_DIR.glob("*.part"))


@needs_ffmpeg
def test_how_a_video_ran_is_a_line_in_the_log(owner, clip):
    recipe = owner.post("/api/recipes", json={"title": "Döner", "ingredients": ["1 onion"], "steps": ["Cut it."]}).json()["id"]
    db.execute("UPDATE recipes SET video = ? WHERE id = ?", (clip(), recipe))

    def played(**how):
        answer = owner.post(f"/api/recipes/{recipe}/video/played", json=how)
        assert answer.status_code == 200 and answer.json()["video"].startswith("320 × 180, 50 pictures")
        line = [line for line in logbook.ring.read(limit=20) if "watched the video" in line["message"]][-1]
        assert line["source"] == "Video" and 'watched the video of "Döner"' in line["message"] and "320 × 180, 50 pictures" in line["message"]
        return line

    fine = played(played=60, took=60.4, began=0.8)
    assert fine["level"] == "info" and "It never had to wait" in fine["message"] and "after 0.8 s" in fine["message"]
    slow = played(played=30, took=60)
    assert slow["level"] == "warning" and "It ran slow: 30 s of video took 1 min 0 s" in slow["message"]
    assert played(played=4.6, took=5.1, waits=1, waited=1.1)["level"] == "info"  # seen 1 Jan 2027: "5 s of video took 5 s"
    waiting = played(played=60, took=60, waits=3, waited=9.5)
    assert waiting["level"] == "warning" and "It stopped 3 times to wait for more of the video, 9.5 s in all" in waiting["message"]
    choppy = played(played=60, took=60, pictures=3000, skipped=1200)
    assert choppy["level"] == "warning" and "1,200 of 3,000 pictures were skipped" in choppy["message"]
    assert played(problem="codec not supported")["level"] == "warning"
    assert owner.post(f"/api/recipes/{recipe}/video/played", json={"played": -1}).status_code == 422
    assert owner.post("/api/recipes/999999/video/played", json={"played": 5}).status_code == 404
