"""Saving the video of an Instagram post with the real yt-dlp, from a web server on this machine."""

import functools
import http.server
import subprocess
import threading

import pytest

from app import net, videos
from app.importers import social

MINUTE_PICTURE = {"pk": "2", "image_versions2": {"candidates": [{"url": "http://127.0.0.1/p.jpg"}]}}


@pytest.fixture(scope="module")
def video_link(tmp_path_factory):
    folder = tmp_path_factory.mktemp("video")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=d=1:s=160x120", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    str(folder / "a.mp4")], check=True)

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(folder)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/a.mp4"
    server.shutdown()


def video(link, seconds=None):
    return {"pk": "1", "video_versions": [{"url": link, "width": 160, "height": 120}], **({"video_duration": seconds} if seconds else {})}


@pytest.mark.parametrize("post, problem", [
    (lambda link: video(link, 60.0), ""),
    (lambda link: video(link), ""),  # Instagram often doesn't say how long it is (seen 27 Dec: skipped as "too long")
    (lambda link: video(link, 4000.0), "the video is longer than 30 minutes"),
    (lambda link: {"pk": "9", "carousel_media": [MINUTE_PICTURE, video(link)]}, ""),
    (lambda link: {"pk": "9", "carousel_media": [video(link), MINUTE_PICTURE]}, ""),
    (lambda link: {"pk": "9", "carousel_media": [MINUTE_PICTURE]}, "the post has no video in it"),
])
def test_an_instagram_posts_video_is_saved_or_says_why_not(app_module, monkeypatch, video_link, post, problem):
    from yt_dlp.extractor.instagram import InstagramIE

    monkeypatch.setattr(net, "check_url", lambda url: None)
    monkeypatch.setattr(InstagramIE, "_real_initialize", lambda self: None)
    monkeypatch.setattr(InstagramIE, "_real_extract",
                        lambda self, url: self._extract_product(post(video_link), video_id="abc", get_comments=False))
    videos._problem.set("")
    name = videos.download_with_ytdlp("https://www.instagram.com/reel/abc/", "instagram")
    assert videos.problem() == problem
    assert bool(name) == (not problem)
    if name:
        assert videos.path(name).stat().st_size > 1000
        videos.delete(name)


def test_a_video_among_pictures_is_found_in_the_embed_page():
    media = {"is_video": False, "display_url": "p.jpg", "owner": {"username": "cook"}, "edge_sidecar_to_children": {"edges": [
        {"node": {"is_video": False}}, {"node": {"is_video": True, "video_url": "https://x/v.mp4"}}]}}
    post = social._post_from_media(media, "abc")
    assert post.is_video and post.video_url == "https://x/v.mp4"
