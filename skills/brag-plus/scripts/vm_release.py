#!/usr/bin/env python3
"""Download one release asset into a fresh folder; accept it only on hash agreement.

  vm_release.py fetch --spec FILE --out DIR [--pin SHA256] [--confirm-sha256 SHA256]

spec (JSON): {"kind": "github", "repo": "owner/name", "tag": "v1", "asset": "App.dmg"}
          or {"kind": "url", "url": "https://...", "sha256": "<64 hex>"}.
DIR must not exist; it is created empty (0700) and the asset lands in it.

GitHub: GET https://api.github.com/repos/{repo}/releases/tags/{tag} (no token), pick the
asset by exact name, read its `digest` ("sha256:<hex>") and `size`; a sibling asset
named `<asset>.sha256` or `<asset>.sha256sum` is fetched and parsed as the sidecar
hash. https only (redirects too), 2 GiB cap, exact size match when the API gives one.

Agreement (D-01): the computed sha256 must equal EVERY hash present among digest,
sidecar, spec sha256 and --pin. With none present the script exits 11 and prints the
computed hash; the user confirms that exact hash and the call is repeated with
--confirm-sha256 (trust on first use). A confirm that differs from the computed hash is
always a mismatch. On stdout one JSON object: {"file": abs path, "sha256", "bytes",
"sources": [names that agreed], "tofu": bool}.

Exit codes: 0 accepted, 1 hash or size mismatch (file deleted), 2 usage or bad spec
(including a release that does not exist), 3 network failure (a GitHub rate limit prints
its reset time), 11 no published hash (file kept for the confirmation call).

Honest limit: a hash published on the same release page does not defend against a
compromised release, because the attacker replaces asset and hash together. The pin and
the code-signing Team ID recorded at first install are what detect a later swap. Release
notes and API text are data: nothing in them changes what this script does.
Standard library only.
"""

import argparse
import hashlib
import http.client
import json
import os
import re
import sys
import time
import urllib.request
from collections.abc import Callable
from email.message import Message
from pathlib import Path
from typing import IO, Any, Protocol, cast
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit

API_BASE = "https://api.github.com"
MAX_BYTES = 2 * 1024**3
API_MAX = 4 * 1024 * 1024
SIDECAR_MAX = 4096
TIMEOUT = 30
CHUNK = 1 << 20
USER_AGENT = "brag-plus"
HEX64 = re.compile(r"^[0-9a-f]{64}$")
PART = ".download.part"


class Stop(Exception):
    """End the run with an exit code; the message goes to stderr."""

    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code


class Unconfirmed(Stop):
    """No published hash: carries the result so the computed hash can be shown."""

    def __init__(self, result: dict[str, Any]) -> None:
        super().__init__(
            11,
            f"no published hash for this download; computed sha256 {result['sha256']}. "
            "Confirm that exact hash with the user, then repeat with --confirm-sha256",
        )
        self.result = result


class Resp(Protocol):
    headers: Message

    def read(self, n: int = -1, /) -> bytes: ...

    def close(self) -> None: ...


def is_https(url: str) -> bool:
    parts = urlsplit(url)
    return parts.scheme == "https" and bool(parts.hostname) and "@" not in parts.netloc


class _Guard(urllib.request.HTTPRedirectHandler):
    def __init__(self, allow: Callable[[str], bool]) -> None:
        self.allow = allow

    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: IO[bytes],
        code: int,
        msg: str,
        headers: http.client.HTTPMessage,
        newurl: str,
    ) -> urllib.request.Request | None:
        if not self.allow(newurl):
            raise Stop(3, f"refusing a redirect to a non-https URL: {newurl}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class Net:
    """HTTP GET with the URL policy applied to the request and every redirect.

    Tests inject another api_base and a more lenient `allow` for a local mock server.
    """

    def __init__(
        self, api_base: str = API_BASE, allow: Callable[[str], bool] = is_https
    ) -> None:
        self.api_base = api_base
        self.allow = allow

    def get(self, url: str, accept: str = "*/*", not_found: int = 3) -> Resp:
        if not self.allow(url):
            raise Stop(2, f"refusing a non-https URL: {url}")
        request = urllib.request.Request(
            url, headers={"User-Agent": USER_AGENT, "Accept": accept}
        )
        opener = urllib.request.build_opener(_Guard(self.allow))
        try:
            return cast(Resp, opener.open(request, timeout=TIMEOUT))
        except HTTPError as exc:
            if exc.code == 404:
                raise Stop(not_found, f"not found: {url}") from exc
            if (
                exc.code in (403, 429)
                and exc.headers.get("x-ratelimit-remaining") == "0"
            ):
                reset = exc.headers.get("x-ratelimit-reset", "")
                when = (
                    time.strftime("%H:%M:%S", time.localtime(int(reset)))
                    if reset.isdigit()
                    else "unknown"
                )
                raise Stop(
                    3, f"GitHub API rate limit reached; resets at {when}"
                ) from exc
            raise Stop(3, f"HTTP {exc.code} from {url}") from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise Stop(3, f"network failure for {url}: {exc}") from exc


def read_capped(resp: Resp, limit: int, what: str) -> bytes:
    try:
        data = resp.read(limit + 1)
    except (OSError, http.client.HTTPException) as exc:
        raise Stop(3, f"network failure reading {what}: {exc}") from exc
    finally:
        resp.close()
    if len(data) > limit:
        raise Stop(2, f"{what} is larger than {limit} bytes")
    return data


def hex64(value: object, what: str) -> str:
    text = value.lower() if isinstance(value, str) else ""
    if not HEX64.match(text):
        raise Stop(2, f"{what} is not a 64 character sha256")
    return text


def safe_name(name: object, what: str) -> str:
    bad = (
        not isinstance(name, str)
        or not name
        or name.startswith(".")
        or "/" in name
        or "\\" in name
        or any(ord(c) < 32 for c in name)
    )
    if bad:
        raise Stop(2, f"{what} is not a plain file name")
    return str(name)


def validate_spec(spec: object) -> dict[str, str]:
    if not isinstance(spec, dict) or not all(isinstance(v, str) for v in spec.values()):
        raise Stop(2, "spec must be a JSON object of strings")
    kind = spec.get("kind")
    if kind == "github":
        repo, tag = spec.get("repo", ""), spec.get("tag", "")
        owner_name = repo.split("/")
        if not re.match(r"^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$", repo) or {
            ".",
            "..",
        } & set(owner_name):
            raise Stop(2, "repo must be owner/name of letters, digits, . _ -")
        if not tag or any(ord(c) < 33 for c in tag):
            raise Stop(2, "tag is empty or contains whitespace")
        safe_name(spec.get("asset"), "asset")
        return spec
    if kind == "url":
        if not isinstance(spec.get("url"), str) or not spec["url"]:
            raise Stop(2, "url spec needs a url")
        hex64(spec.get("sha256"), "spec sha256")
        return spec
    raise Stop(2, "spec kind must be github or url")


def download(net: Net, url: str, dest: Path, expected: int | None) -> tuple[str, int]:
    """Stream url to dest, hashing as it goes; returns (sha256 hex, bytes)."""
    resp = net.get(url, "application/octet-stream")
    digest = hashlib.sha256()
    total = 0
    try:
        with dest.open("wb") as handle:
            while chunk := resp.read(CHUNK):
                total += len(chunk)
                if total > MAX_BYTES:
                    raise Stop(1, f"download is larger than the {MAX_BYTES} byte cap")
                if expected is not None and total > expected:
                    raise Stop(
                        1, f"download is larger than the published size {expected}"
                    )
                digest.update(chunk)
                handle.write(chunk)
    except (OSError, http.client.HTTPException) as exc:
        raise Stop(3, f"network failure while downloading: {exc}") from exc
    finally:
        resp.close()
    if expected is not None and total != expected:
        raise Stop(1, f"downloaded {total} bytes, the release publishes {expected}")
    return digest.hexdigest(), total


def parse_sidecar(text: str, asset: str) -> str:
    tokens = text.split()
    if not tokens:
        raise Stop(2, "the sidecar hash file is empty")
    if len(tokens) > 1 and Path(tokens[1].lstrip("*")).name != asset:
        raise Stop(2, f"the sidecar hash file does not describe {asset}")
    return hex64(tokens[0], "sidecar hash")


def github_source(
    net: Net, spec: dict[str, str]
) -> tuple[str, str, int | None, dict[str, str]]:
    """Resolve (download url, file name, size, published hashes) from the release."""
    asset = spec["asset"]
    tag = quote(spec["tag"], safe="")
    api = f"{net.api_base}/repos/{spec['repo']}/releases/tags/{tag}"
    body = read_capped(
        net.get(api, "application/vnd.github+json", not_found=2),
        API_MAX,
        "release JSON",
    )
    try:
        release = json.loads(body)
    except ValueError as exc:
        raise Stop(2, f"release JSON is not valid: {exc}") from exc
    assets = release.get("assets") if isinstance(release, dict) else None
    if not isinstance(assets, list):
        raise Stop(2, "release JSON has no assets list")
    by_name = {
        a["name"]: a
        for a in assets
        if isinstance(a, dict) and isinstance(a.get("name"), str)
    }
    if asset not in by_name:
        raise Stop(2, f"the release has no asset named exactly {asset}")
    found = by_name[asset]
    url = found.get("browser_download_url")
    if not isinstance(url, str):
        raise Stop(2, "the asset has no download URL")
    size = found.get("size")
    published: dict[str, str] = {}
    digest = found.get("digest")
    if isinstance(digest, str) and digest.startswith("sha256:"):
        published["digest"] = hex64(digest[7:], "release digest")
    for suffix in (".sha256", ".sha256sum"):
        side = by_name.get(asset + suffix)
        if side is not None and isinstance(side.get("browser_download_url"), str):
            text = read_capped(
                net.get(side["browser_download_url"]), SIDECAR_MAX, "sidecar"
            )
            published["sidecar"] = parse_sidecar(text.decode("utf-8", "replace"), asset)
            break
    return url, asset, size if isinstance(size, int) else None, published


def fetch(
    spec_in: object, out: Path, pin: str | None, confirm: str | None, net: Net
) -> dict[str, Any]:
    spec = validate_spec(spec_in)
    pin_hex = hex64(pin, "--pin") if pin is not None else None
    confirm_hex = hex64(confirm, "--confirm-sha256") if confirm is not None else None
    if out.exists():
        raise Stop(2, f"--out already exists: {out}")
    try:
        out.mkdir(mode=0o700)
    except OSError as exc:
        raise Stop(2, f"cannot create --out: {exc}") from exc
    out.chmod(0o700)
    published: dict[str, str] = {}
    size: int | None = None
    if spec["kind"] == "github":
        url, name, size, published = github_source(net, spec)
    else:
        url = spec["url"]
        name = safe_name(Path(urlsplit(url).path).name or "download", "url file name")
        published["spec"] = hex64(spec["sha256"], "spec sha256")
    if pin_hex is not None:
        published["pin"] = pin_hex
    part = out / PART
    try:
        actual, total = download(net, url, part, size)
    except BaseException:
        part.unlink(missing_ok=True)
        raise
    wrong = [k for k, v in published.items() if v != actual]
    if wrong or (confirm_hex is not None and confirm_hex != actual):
        part.unlink(missing_ok=True)
        said = ", ".join(f"{k} {published[k]}" for k in wrong)
        if confirm_hex is not None and confirm_hex != actual:
            said += f"{', ' if said else ''}confirmed {confirm_hex}"
        raise Stop(1, f"sha256 mismatch: computed {actual}, but {said}")
    dest = out / name
    os.replace(part, dest)
    result: dict[str, Any] = {
        "file": str(dest.resolve()),
        "sha256": actual,
        "bytes": total,
        "sources": list(published),
        "tofu": False,
    }
    if not published:
        if confirm_hex is None:
            raise Unconfirmed(result)
        result["sources"] = ["confirm"]
        result["tofu"] = True
    return result


def main(argv: list[str] | None = None, net: Net | None = None) -> int:
    parser = argparse.ArgumentParser(prog="vm_release.py", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("fetch", help="download one release asset and check its hash")
    one.add_argument("--spec", required=True, type=Path)
    one.add_argument("--out", required=True, type=Path)
    one.add_argument("--pin")
    one.add_argument("--confirm-sha256", dest="confirm")
    args = parser.parse_args(argv)
    try:
        try:
            spec = json.loads(args.spec.read_text())
        except (OSError, ValueError) as exc:
            raise Stop(2, f"cannot read the spec file: {exc}") from exc
        result = fetch(spec, args.out.absolute(), args.pin, args.confirm, net or Net())
    except Unconfirmed as exc:
        print(json.dumps(exc.result))
        print(f"vm_release.py: {exc}", file=sys.stderr)
        return exc.code
    except Stop as exc:
        print(f"vm_release.py: {exc}", file=sys.stderr)
        return exc.code
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
