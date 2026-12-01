#!/usr/bin/env python3
"""Fetch one public web page as plain text, for product facts. Never crawls.

The URL came from repo content or the user, so the page is treated as untrusted data
and the host as untrusted too: HTTPS only, no userinfo, every resolved address (and
every redirect target) is vetted against private, loopback, link-local, metadata,
multicast, reserved, unspecified and non-global ranges (IPv4-mapped IPv6 included), and
the connection goes to the vetted address with no second DNS lookup while TLS server
name and Host stay the hostname. At most 5 redirects, followed by hand, each https and
re-vetted. One request per page, no retries, an honest User-Agent naming brag-plus, no
alternate User-Agent and no headless browser. A bot-blocked answer (401, 403, 429, 503,
a cf-mitigated header, or a challenge page) stops with exit 3 and writes nothing.

robots.txt is not consulted: this is one page the user asked for, not a crawl
(RESEARCH assumption A6).

Output: title, meta description and visible text (script, style, noscript, svg and
template skipped), whitespace collapsed. Pages over --max-bytes are truncated.

Exit codes: 0 wrote plain text; 1 network or HTTP error; 2 usage (not https, userinfo,
bad URL); 3 blocked; 4 refused address. Standard library only.

shortcut: the --timeout budget covers connect, redirects and body but not DNS lookup
(getaddrinfo cannot be interrupted); upgrade if a slow resolver ever matters.
"""

import argparse
import codecs
import http.client
import ipaddress
import json
import os
import re
import socket
import ssl
import sys
import tempfile
import time
from collections.abc import Callable
from html.parser import HTMLParser
from pathlib import Path
from typing import NamedTuple, Protocol
from urllib.parse import urljoin, urlsplit

BLOCKED_MESSAGE = "site blocked automated access; continuing with repo facts only"
BLOCK_STATUS = frozenset({401, 403, 429, 503})
# Challenge-page titles and headings; checked in the visible text only, never in raw
# HTML, whose <head> legitimately loads recaptcha or similar scripts on normal pages.
BLOCK_BODY_MARKERS = ("just a moment", "attention required")
# "captcha" alone also appears on real pages, so it counts only on a near-empty page
# (a challenge page has a sentence or two; a product page has more).
CAPTCHA_MAX_VISIBLE = 1000
BLOCK_BODY_CHARS = 4000
REDIRECT_STATUS = frozenset({301, 302, 303, 307, 308})
MAX_REDIRECTS = 5
SKIP_TAGS = frozenset({"script", "style", "noscript", "svg", "template"})
USER_AGENT = "brag-plus/1.0 (single-page fact fetch for a product video; no crawling)"
CHUNK = 65536


class Stop(Exception):
    """End the run with an exit code; the message goes to stderr (stdout if blocked)."""

    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code


class RawResponse(NamedTuple):
    status: int
    headers: dict[str, str]  # lowercase names
    body: bytes


class Readable(Protocol):
    def read(self, n: int, /) -> bytes: ...


Resolver = Callable[[str, int], list[str]]
Opener = Callable[[str, int, str, str, float, int], RawResponse]


def abs_file(value: str) -> Path:
    path = Path(value)
    if not path.is_absolute() or not path.parent.is_dir():
        raise argparse.ArgumentTypeError(
            f"not an absolute path in a directory: {value}"
        )
    return path


def abs_dir(value: str) -> Path:
    path = Path(value)
    if not path.is_absolute() or not path.is_dir():
        raise argparse.ArgumentTypeError(f"not an absolute existing directory: {value}")
    return path


def address_refused(text: str) -> bool:
    """True when the address is anything other than a public unicast address."""
    ip = ipaddress.ip_address(text.split("%", 1)[0])
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
        or not ip.is_global
    )


def blocked(status: int, headers: dict[str, str], visible: str) -> bool:
    """True for a bot-block status or header, or a challenge page's visible text."""
    head = visible[:BLOCK_BODY_CHARS].lower()
    return (
        status in BLOCK_STATUS
        or "cf-mitigated" in headers
        or any(marker in head for marker in BLOCK_BODY_MARKERS)
        or ("captcha" in head and len(visible) <= CAPTCHA_MAX_VISIBLE)
    )


def split_url(url: str) -> tuple[str, int, str]:
    """Return (hostname, port, request target) for an https URL, else Stop(2)."""
    try:
        parts = urlsplit(url)
        port = parts.port or 443
    except ValueError as exc:
        raise Stop(2, f"bad URL: {exc}") from exc
    if parts.scheme != "https":
        raise Stop(2, "only https URLs are fetched")
    if not parts.hostname:
        raise Stop(2, "URL has no host")
    if "@" in parts.netloc:
        raise Stop(2, "URLs with a user name or password are refused")
    target = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
    return parts.hostname, port, target


def resolve_host(host: str, port: int) -> list[str]:
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise Stop(1, f"cannot resolve host: {exc}") from exc
    addresses = list(dict.fromkeys(str(info[4][0]) for info in infos))
    if not addresses:
        raise Stop(1, "host resolved to no address")
    return addresses


def vet_host(host: str, port: int, resolver: Resolver) -> str:
    """Resolve once, refuse if any address is internal, return the address to use."""
    addresses = resolver(host, port)
    for address in addresses:
        if address_refused(address):
            raise Stop(4, f"refused address {address}: not a public address")
    return addresses[0]


class PinnedConnection(http.client.HTTPSConnection):
    """HTTPS to a fixed IP; TLS server name and Host header stay the hostname."""

    def __init__(self, host: str, port: int, ip: str, timeout: float) -> None:
        super().__init__(host, port, timeout=timeout)
        self._ip = ip
        self._tls = ssl.create_default_context()

    def connect(self) -> None:
        sock = socket.create_connection((self._ip, self.port), self.timeout)
        self.sock = self._tls.wrap_socket(sock, server_hostname=self.host)


def remaining(deadline: float) -> float:
    left = deadline - time.monotonic()
    if left <= 0:
        raise Stop(1, "timed out")
    return left


def read_capped(stream: Readable, max_bytes: int, deadline: float) -> bytes:
    """Read at most max_bytes (the rest is left unread), within the deadline."""
    chunks: list[bytes] = []
    total = 0
    while total < max_bytes:
        remaining(deadline)
        chunk = stream.read(min(CHUNK, max_bytes - total))
        if not chunk:
            break
        chunks.append(chunk)
        total += len(chunk)
    return b"".join(chunks)


def open_https(
    host: str, port: int, ip: str, target: str, deadline: float, max_bytes: int
) -> RawResponse:
    conn = PinnedConnection(host, port, ip, remaining(deadline))
    try:
        conn.request(
            "GET",
            target,
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "text/html,text/plain;q=0.9",
                "Accept-Encoding": "identity",
                "Connection": "close",
            },
        )
        response = conn.getresponse()
        headers = {k.lower(): v for k, v in response.getheaders()}
        return RawResponse(
            response.status, headers, read_capped(response, max_bytes, deadline)
        )
    except (OSError, http.client.HTTPException) as exc:
        raise Stop(1, f"network error: {exc}") from exc
    finally:
        conn.close()


class TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.title: list[str] = []
        self.description = ""
        self.text: list[str] = []
        self._skip = 0
        self._in_title = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in SKIP_TAGS:
            self._skip += 1
        elif self._skip == 0 and tag == "title":
            self._in_title = True
        elif self._skip == 0 and tag == "meta":
            fields = {k.lower(): v or "" for k, v in attrs}
            if fields.get("name", "").lower() == "description":
                self.description = fields.get("content", "")

    def handle_endtag(self, tag: str) -> None:
        if tag in SKIP_TAGS:
            self._skip = max(0, self._skip - 1)
        elif tag == "title":
            self._in_title = False

    def handle_data(self, data: str) -> None:
        if self._skip:
            return
        (self.title if self._in_title else self.text).append(data)


def collapse(parts: list[str] | str) -> str:
    return " ".join((parts if isinstance(parts, str) else " ".join(parts)).split())


def extract_text(html: str) -> str:
    parser = TextExtractor()
    parser.feed(html)
    parser.close()
    lines = [
        f"Title: {title}" if (title := collapse(parser.title)) else "",
        f"Description: {desc}" if (desc := collapse(parser.description)) else "",
        collapse(parser.text),
    ]
    return "\n".join(line for line in lines if line)


def decode_body(body: bytes, content_type: str) -> str:
    found = re.search(r"charset=([\w.-]+)", content_type, re.IGNORECASE)
    try:
        encoding = codecs.lookup(found.group(1)).name if found else "utf-8"
    except LookupError:
        encoding = "utf-8"
    return body.decode(encoding, errors="replace")


def fetch(
    url: str, max_bytes: int, timeout: float, resolver: Resolver, opener: Opener
) -> str:
    deadline = time.monotonic() + timeout
    for _ in range(MAX_REDIRECTS + 1):
        host, port, target = split_url(url)
        ip = vet_host(host, port, resolver)
        response = opener(host, port, ip, target, deadline, max_bytes)
        content_type = response.headers.get("content-type", "")
        text = decode_body(response.body, content_type)
        is_redirect = response.status in REDIRECT_STATUS
        # A redirect body is not a page, so only its headers can say "blocked".
        result = "" if is_redirect else extract_text(text)
        if blocked(response.status, response.headers, result):
            raise Stop(3, BLOCKED_MESSAGE)
        if is_redirect:
            location = response.headers.get("location")
            if not location:
                raise Stop(1, f"HTTP {response.status} redirect without a Location")
            url = urljoin(url, location)
            continue
        if not 200 <= response.status < 300:
            raise Stop(1, f"HTTP {response.status}")
        if content_type and not re.search(r"html|text/", content_type, re.IGNORECASE):
            raise Stop(1, f"not a text page: {content_type}")
        if not result:
            raise Stop(1, "page has no readable text")
        return result + "\n"
    raise Stop(1, f"more than {MAX_REDIRECTS} redirects")


def write_text(path: Path, text: str) -> None:
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(text)
    os.chmod(tmp, 0o644)  # mkstemp makes 0600
    os.replace(tmp, path)


def main(
    argv: list[str] | None = None,
    *,
    resolver: Resolver = resolve_host,
    opener: Opener = open_https,
) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    where = parser.add_mutually_exclusive_group(required=True)
    where.add_argument("--url")
    where.add_argument(
        "--run", type=abs_dir, help="use run.json's site_url, write site.txt"
    )
    parser.add_argument("--out", type=abs_file)
    parser.add_argument("--max-bytes", type=int, default=2_000_000)
    parser.add_argument("--timeout", type=float, default=10.0)
    args = parser.parse_args(argv)
    if args.max_bytes <= 0 or args.timeout <= 0:
        parser.error("--max-bytes and --timeout must be greater than 0")
    url, out = args.url, args.out
    if args.run:
        # The address never rides on a shell line: it comes from the recorded interview.
        try:
            url = json.loads((args.run / "run.json").read_text(encoding="utf-8"))[
                "interview"
            ]["site_url"]
        except (OSError, ValueError, KeyError, TypeError) as exc:
            print(
                f"fetch_site: cannot read site_url from run.json: {exc!r}",
                file=sys.stderr,
            )
            return 2
        if not url:
            print("fetch_site: no site_url is recorded for this run", file=sys.stderr)
            return 2
        out = args.run / "site.txt"
    elif out is None:
        parser.error("--url needs --out")
    try:
        text = fetch(url, args.max_bytes, args.timeout, resolver, opener)
    except Stop as stop:
        # Blocked is a normal outcome the skill relays to the user: stdout.
        print(
            str(stop) if stop.code == 3 else f"fetch_site: {stop}",
            file=sys.stdout if stop.code == 3 else sys.stderr,
        )
        return stop.code
    write_text(out, text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
