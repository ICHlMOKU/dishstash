"""Imports open only public web addresses: never the server's own machine or home network, checked at every
connection and every redirect, with size limits."""

import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx
import pytest

from app import images, net
from app.importers import ImportFailed, web


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        port = self.server.server_address[1]
        if self.path == "/ok":
            body = b"<html><head><title>Soup</title></head><body>hello</body></html>"
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/to-lan":
            self.send_response(302)
            self.send_header("Location", f"http://lan.test:{port}/secret")
            self.end_headers()
        elif self.path == "/big":
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(b"x" * 300_000)
        else:
            self.send_response(404)
            self.end_headers()


@pytest.fixture()
def site():
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server.server_address[1]
    server.shutdown()


def test_which_addresses_are_public():
    for address in ("8.8.8.8", "1.1.1.1", "2606:4700:4700::1111", "142.250.70.4"):
        assert net.public_ip(address), address
    for address in ("127.0.0.1", "192.168.86.150", "10.0.0.5", "172.17.0.2", "169.254.169.254", "100.64.0.1",
                    "0.0.0.0", "::1", "fe80::1", "fc00::1", "::ffff:192.168.1.1", "::ffff:127.0.0.1", "224.0.0.1",
                    "not-an-ip"):
        assert not net.public_ip(address), address


def test_links_to_the_home_network_are_refused_before_and_during_the_connection(site):
    for url in (f"http://127.0.0.1:{site}/ok", "http://192.168.86.150:5000/", "http://localhost/", "http://[::1]/",
                "http://[::ffff:127.0.0.1]/", "ftp://example.com/file", "file:///etc/passwd", "javascript:alert(1)"):
        with pytest.raises(net.Blocked):
            net.check_url(url)
    # the connection itself refuses too, whatever was checked before
    with net.client() as client:
        with pytest.raises(httpx.ConnectError, match="blocked"):
            client.get(f"http://127.0.0.1:{site}/ok")
    with pytest.raises(ImportFailed, match="private or home-network"):
        web.fetch(f"http://127.0.0.1:{site}/ok")
    assert images.download(f"http://127.0.0.1:{site}/ok") is None


def test_the_checked_address_is_the_one_connected_to_and_every_redirect_is_checked(site, monkeypatch):
    names = {"public.test": ["127.0.0.1"], "lan.test": ["192.168.1.5"]}
    monkeypatch.setattr(net, "_resolve", lambda host, port: names.get(host, []))
    monkeypatch.setattr(net, "public_ip", lambda address: address == "127.0.0.1")  # stands in for a public server

    with net.client() as client:
        assert "hello" in client.get(f"http://public.test:{site}/ok").text  # public.test only exists as 127.0.0.1
        with pytest.raises(httpx.ConnectError, match="blocked"):
            client.get(f"http://public.test:{site}/to-lan")  # a public page redirecting into the home network
    url, page = web.fetch(f"http://public.test:{site}/ok")
    assert "Soup" in page
    with pytest.raises(ImportFailed, match="private or home-network"):
        web.fetch(f"http://public.test:{site}/to-lan")

    # size limits stop reading
    monkeypatch.setattr(web, "MAX_PAGE_BYTES", 100_000)
    with pytest.raises(ImportFailed, match="too big"):
        web.fetch(f"http://public.test:{site}/big")


def test_the_video_reader_stays_on_the_posts_own_site():
    from app.importers import social

    assert social.ytdlp_safety("https://www.instagram.com/reel/abc/", "instagram")["allowed_extractors"] == [r"instagram.*"]
    with pytest.raises(net.Blocked):
        social.ytdlp_safety("http://192.168.86.150/reel/abc/", "instagram")
    # an unknown platform gets no reader at all (the pattern matches nothing)
    assert social.ytdlp_safety("https://example.com/v", "other")["allowed_extractors"] == [r"(?!)"]
