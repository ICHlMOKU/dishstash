"""Where the server may connect for someone's import: the public internet only.

Importing opens links people send (recipe pages, their photos and videos). On a home server those requests start
inside the home network, so without a rule a link could make the server open the router, the NAS's own admin
pages or anything else on the LAN. Every untrusted fetch goes through client() below:

- Only http and https.
- The address is checked when the connection is made, after the name is looked up, and the connection goes to
  that checked address (so a name can't pass the check and then point somewhere else). Redirects make new
  connections, so every hop is checked too.
- Only public addresses: no private ranges (192.168.x, 10.x, 172.16-31.x), no loopback, link-local, carrier-grade
  NAT, multicast or reserved space, in IPv4 or IPv6 (IPv4 written inside IPv6 included).
- At most 5 redirects, a time limit, and read_capped() stops reading past a size limit.

The admin's own settings (a local Ollama, cloud storage) don't go through here: the admin chose those addresses.
"""

from __future__ import annotations

import ipaddress
import socket
import time
from urllib.parse import urlparse

import httpcore
import httpx

MAX_REDIRECTS = 5


class Blocked(Exception):
    """A link that points somewhere the server won't open for an import."""


# IPv4 addresses written as IPv6 on networks without IPv4 (NAT64)
_NAT64 = (ipaddress.ip_network("64:ff9b::/96"), ipaddress.ip_network("64:ff9b:1::/48"))


def public_ip(address: str) -> bool:
    try:
        ip = ipaddress.ip_address(address.split("%")[0])
    except ValueError:
        return False
    if ip.version == 6:
        if ip.ipv4_mapped is not None:
            ip = ip.ipv4_mapped
        elif any(ip in network for network in _NAT64):
            ip = ipaddress.IPv4Address(ip.packed[-4:])
    return ip.is_global and not ip.is_multicast


def _resolve(host: str, port: int) -> list[str]:
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError:
        return []
    seen: list[str] = []
    for info in infos:
        address = info[4][0]
        if address not in seen:
            seen.append(address)
    return seen


class _PublicOnly(httpcore.SyncBackend):
    """Opens a connection only to public addresses, and to the very address it checked."""

    def connect_tcp(self, host, port, timeout=None, local_address=None, socket_options=None):
        addresses = _resolve(host, port)
        if not addresses:
            raise httpcore.ConnectError(f"Couldn't find {host}")
        refused = [a for a in addresses if not public_ip(a)]
        if refused:
            raise httpcore.ConnectError(f"blocked: {host} is a private or home-network address")
        problem: Exception | None = None
        for address in addresses:
            try:
                return super().connect_tcp(address, port, timeout=timeout, local_address=local_address,
                                           socket_options=socket_options)
            except httpcore.ConnectError as exc:
                problem = exc
        raise problem or httpcore.ConnectError(f"Couldn't connect to {host}")


def _transport() -> httpx.HTTPTransport:
    transport = httpx.HTTPTransport(trust_env=False, retries=0)
    old = transport._pool
    transport._pool = httpcore.ConnectionPool(
        ssl_context=old._ssl_context,
        max_connections=10,
        max_keepalive_connections=5,
        keepalive_expiry=5.0,
        network_backend=_PublicOnly(),
    )
    return transport


def check_url(url: str) -> None:
    """Refuse a link before trying it: not http(s), no host, or a host on a private or home network."""
    try:
        parsed = urlparse(url)
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
    except ValueError as exc:
        raise Blocked("That link isn't a web address.") from exc
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise Blocked("Only web links (http or https) can be imported.")
    host = parsed.hostname
    addresses = _resolve(host, port)
    if addresses and not all(public_ip(a) for a in addresses):
        raise Blocked(f"{host} is a private or home-network address. Dishstash only opens public web pages.")


def client(timeout: float = 25.0, headers: dict | None = None, follow_redirects: bool = True) -> httpx.Client:
    """An HTTP client for untrusted links: public addresses only, checked at every connection and redirect."""
    return httpx.Client(
        transport=_transport(),
        timeout=timeout,
        headers=headers,
        follow_redirects=follow_redirects,
        max_redirects=MAX_REDIRECTS,
        trust_env=False,
    )


class TooBig(Exception):
    pass


def read_capped(response: httpx.Response, max_bytes: int, max_seconds: float = 120.0) -> bytes:
    """Read a streamed response, stopping past max_bytes or max_seconds."""
    declared = response.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > max_bytes:
        raise TooBig(f"{int(declared)} bytes")
    started = time.monotonic()
    chunks, size = [], 0
    for chunk in response.iter_bytes():
        size += len(chunk)
        if size > max_bytes:
            raise TooBig(f"more than {max_bytes} bytes")
        if time.monotonic() - started > max_seconds:
            raise TooBig(f"took more than {max_seconds:.0f} s")
        chunks.append(chunk)
    return b"".join(chunks)


def blocked_reason(exc: Exception) -> str | None:
    """The plain-words reason when a fetch failed because the address isn't allowed."""
    text = str(exc)
    if "blocked:" in text:
        return text.split("blocked:", 1)[1].strip().rstrip(".") + ". Dishstash only opens public web pages."
    return None
