#!/usr/bin/env python3
"""Find the web framework and the hero section of the project in --root. Read-only.

`detect_site.py --root ROOT` prints one JSON object (schema_version 1) and exits 0, also
when nothing is found: framework, the static folder media should be copied into, the
base path the site is served under, and up to three hero candidates (file, line, kind,
score, a ten-line excerpt). It never writes, never runs anything and treats every file
as data: text found in the repo is summarised, never followed. Folders such as
node_modules, .git, build output, virtual environments, brag-plus-runs, .planning and
tests are skipped; files over 1 MB or not UTF-8 are not read.

The framework conventions (page and static folder locations) are assumptions checked
only against the fixture sites in tests/; the failure mode is "nothing found".

Exit codes: 0 ok, 2 usage. Standard library only.
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1
SKIP_DIRS = frozenset(
    {
        "node_modules",
        ".git",
        "dist",
        "build",
        ".next",
        ".astro",
        ".output",
        "venv",
        ".venv",
        "brag-plus-runs",
        ".planning",
        "tests",
    }
)
MAX_BYTES = 1 << 20
KINDS = {
    ".html": "html",
    ".htm": "html",
    ".astro": "astro",
    ".tsx": "jsx",
    ".jsx": "jsx",
    ".njk": "template",
    ".liquid": "template",
    ".hbs": "template",
    ".ejs": "template",
}
STATIC_PAGES = ("", "public", "site", "docs", "www")
HERO = re.compile(
    r"""\b(?:class|className|id)\s*=\s*(?:"[^"]*"|'[^']*'|\{[^}]*\})""", re.IGNORECASE
)
HERO_WORD = re.compile(r"(?<![A-Za-z0-9])hero(?![A-Za-z0-9])", re.IGNORECASE)
H1 = re.compile(r"<h1[\s>]", re.IGNORECASE)
CTA = re.compile(
    r"""<a\b[^>]*\b(?:class|className)\s*=\s*["'{][^"'}]*(?:btn|button|cta)""",
    re.IGNORECASE,
)
BASE_KEY = {"astro": "base", "vite": "base", "next": "basePath"}
EXCERPT_LINES = 10
EXCERPT_WIDTH = 160


def read_text(path: Path) -> str | None:
    """The file as text, or None when it is a link, too large or not UTF-8."""
    try:
        if path.is_symlink() or path.stat().st_size > MAX_BYTES:
            return None
        return path.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def site_files(root: Path) -> list[Path]:
    """Every file with a page-like extension under root, skip folders pruned."""
    found: list[Path] = []
    for folder, dirs, names in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        found += [Path(folder) / n for n in sorted(names) if Path(n).suffix in KINDS]
    return found


def has(root: Path, pattern: str) -> bool:
    return any(root.glob(pattern))


def package_has_next(root: Path) -> bool:
    text = read_text(root / "package.json")
    if text is None:
        return False
    try:
        pkg = json.loads(text)
    except ValueError:
        return False
    if not isinstance(pkg, dict):
        return False
    return any(
        isinstance(pkg.get(k), dict) and "next" in pkg[k]
        for k in ("dependencies", "devDependencies")
    )


def static_page(root: Path) -> str | None:
    """Folder (relative, "" for the root) of the first index.html of a plain site."""
    for folder in STATIC_PAGES:
        if (root / folder / "index.html").is_file():
            return folder
    return None


def framework(root: Path) -> tuple[str, str | None]:
    """(framework, static folder relative to root or None)."""
    if has(root, "astro.config.*"):
        return "astro", "public"
    if has(root, "next.config.*") or package_has_next(root):
        return "next", "public"
    if has(root, "vite.config.*"):
        return "vite", "public"
    if has(root, "hugo.toml") or (
        (root / "config.toml").is_file() and (root / "layouts").is_dir()
    ):
        return "hugo", "static"
    if (root / "_config.yml").is_file():
        return "jekyll", "assets"
    page = static_page(root)
    if page is None:
        return "unknown", None
    if (root / "public").is_dir():
        return "static", "public"
    return "static", page or "."


BASE_VALUE = re.compile(r"(?:/[A-Za-z0-9._~-]+)*/?")


def base_path(root: Path, name: str) -> str | None:
    """A string-literal base (Astro, Vite) or basePath (Next.js) from the config."""
    key = BASE_KEY.get(name)
    if key is None:
        return None
    for config in sorted(root.glob(f"{name}.config.*")):
        text = read_text(config)
        match = re.search(rf"""\b{key}\s*:\s*['"](/[^'"]*)['"]""", text or "")
        if match:
            value = match.group(1)
            # The value ends up in markup and in a JSON clip list; same rule as
            # series.py's --base, so anything else counts as no base path.
            if not BASE_VALUE.fullmatch(value):
                return None
            return value if value.endswith("/") else value + "/"
    return None


def excerpt(lines: list[str], line: int) -> str:
    chunk = lines[line - 1 : line - 1 + EXCERPT_LINES]
    return "\n".join(ln.rstrip("\r")[:EXCERPT_WIDTH] for ln in chunk)


def score(path: Path, text: str) -> tuple[int, int] | None:
    """(score, line) of a hero candidate; None when the file has no hero and no h1."""
    lines = text.split("\n")
    hero_line = next(
        (
            i + 1
            for i, ln in enumerate(lines)
            if any(HERO_WORD.search(m.group(0)) for m in HERO.finditer(ln))
        ),
        None,
    )
    h1_line = next((i + 1 for i, ln in enumerate(lines) if H1.search(ln)), None)
    line = hero_line or h1_line
    if line is None:
        return None
    total = (
        (3 if hero_line else 0)
        + (2 if path.stem.lower() in ("index", "page", "hero") else 0)
        + (1 if h1_line else 0)
        + (1 if CTA.search(text) else 0)
    )
    return total, line


def candidates(root: Path, name: str) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    for path in site_files(root):
        text = read_text(path)
        if text is None or "\x00" in text:
            continue
        ranked = score(path, text)
        if ranked is None:
            continue
        kind = KINDS[path.suffix]
        if kind == "html" and name in ("hugo", "jekyll"):
            kind = "template"
        found.append(
            {
                "file": path.relative_to(root).as_posix(),
                "line": ranked[1],
                "kind": kind,
                "score": ranked[0],
                "excerpt": excerpt(text.split("\n"), ranked[1]),
            }
        )
    found.sort(key=lambda c: (-c["score"], c["file"].count("/"), c["file"]))
    return found[:3]


def detect(root: Path) -> dict[str, Any]:
    name, static_dir = framework(root)
    return {
        "schema_version": SCHEMA_VERSION,
        "root": str(root),
        "framework": name,
        "static_dir": static_dir,
        "base_path": base_path(root, name),
        "candidates": candidates(root, name),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--root", required=True, help="project root (absolute folder)")
    args = parser.parse_args(argv)
    root = Path(args.root)
    if not root.is_absolute() or not root.is_dir():
        print(
            f"detect_site: not an absolute existing folder: {args.root}",
            file=sys.stderr,
        )
        return 2
    print(json.dumps(detect(root), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
