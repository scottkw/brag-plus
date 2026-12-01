#!/usr/bin/env python3
"""Build or check assets/manifest.json (sha256, size, license per audio file).

Build mode writes the manifest; --check rebuilds it in memory and compares. Every
problem is an error (exit 1); there are no silent defaults. Standard library only.
"""

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1
ASSET_FOLDERS = ("music", "sfx")
ASSET_EXTENSIONS = (".mp3", ".ogg", ".wav")
ALLOWED_LICENSES = ("CC-BY-4.0", "CC0-1.0")
LICENSE_FILE = "License.txt"
# The only hidden name tolerated; any other hidden file or directory is an error.
IGNORED_JUNK = (".DS_Store",)
STRING_KEYS = (
    "match",
    "kind",
    "title",
    "author",
    "license",
    "license_url",
    "source_url",
    "attribution",
    "downloaded",
)
REQUIRED_KEYS = (*STRING_KEYS, "modified", "tags")
# Dropped from the manifest: match is lookup-only; archive_sha256 is zip provenance.
SOURCE_ONLY_KEYS = ("match", "archive_sha256")


class ManifestError(Exception):
    def __init__(self, problems: list[str]) -> None:
        super().__init__("; ".join(problems))
        self.problems = problems


def load_json(path: Path) -> object:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ManifestError([f"cannot read {path.name}: {exc}"]) from exc


def load_sources(assets_dir: Path) -> list[dict[str, Any]]:
    data = load_json(assets_dir / "sources.json")
    if not isinstance(data, dict) or data.get("schemaVersion") != SCHEMA_VERSION:
        raise ManifestError(["sources.json: schemaVersion must be 1"])
    sources = data.get("sources")
    if not isinstance(sources, list):
        raise ManifestError(["sources.json: 'sources' must be an array"])
    problems: list[str] = []
    for i, rec in enumerate(sources):
        label = f"sources.json record {i}"
        if not isinstance(rec, dict):
            problems.append(f"{label}: not an object")
            continue
        label = f"{label} ({rec.get('match')})"
        for key in REQUIRED_KEYS:
            if key not in rec:
                problems.append(f"{label}: missing key '{key}'")
        for key in STRING_KEYS:
            if key in rec and not (isinstance(rec[key], str) and rec[key]):
                problems.append(f"{label}: '{key}' must be a non-empty string")
        if "modified" in rec and not isinstance(rec["modified"], bool):
            problems.append(f"{label}: 'modified' must be a boolean")
        tags = rec.get("tags")
        if "tags" in rec and not (
            isinstance(tags, list) and all(isinstance(t, str) for t in tags)
        ):
            problems.append(f"{label}: 'tags' must be an array of strings")
        if rec.get("license") not in ALLOWED_LICENSES:
            problems.append(
                f"{label}: license {rec.get('license')!r} not in {ALLOWED_LICENSES}"
            )
        if rec.get("kind") not in ASSET_FOLDERS:
            problems.append(f"{label}: kind {rec.get('kind')!r} not in {ASSET_FOLDERS}")
    if problems:
        raise ManifestError(problems)
    return sources


def collect_assets(assets_dir: Path) -> list[str]:
    """POSIX paths (relative to assets_dir) of audio files under music/ and sfx/."""
    paths: list[str] = []
    problems: list[str] = []
    for folder in ASSET_FOLDERS:
        root = assets_dir / folder
        if root.is_symlink() or not root.is_dir():
            problems.append(f"{folder}/: must be a real directory")
            continue
        if folder == "sfx":
            problems.extend(
                f"sfx/{pack.name}/: missing {LICENSE_FILE}"
                for pack in sorted(root.iterdir())
                if pack.is_dir()
                and not pack.name.startswith(".")
                and not (pack / LICENSE_FILE).is_file()
            )
        for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
            here = Path(dirpath)
            kept: list[str] = []
            for d in sorted(dirnames):
                rel = (here / d).relative_to(assets_dir).as_posix()
                if (here / d).is_symlink():
                    problems.append(f"{rel}: symlinks are not allowed")
                elif d.startswith("."):
                    problems.append(f"{rel}: hidden directories are not allowed")
                else:
                    kept.append(d)
            dirnames[:] = kept
            for name in sorted(filenames):
                full = here / name
                rel = full.relative_to(assets_dir).as_posix()
                if full.is_symlink():
                    problems.append(f"{rel}: symlinks are not allowed")
                elif name in IGNORED_JUNK or name == LICENSE_FILE:
                    continue
                elif name.startswith("."):
                    problems.append(f"{rel}: hidden files are not allowed")
                elif not name.endswith(ASSET_EXTENSIONS):
                    problems.append(f"{rel}: extension not in {ASSET_EXTENSIONS}")
                else:
                    paths.append(rel)
    if problems:
        raise ManifestError(problems)
    return sorted(paths)


def find_record(rel: str, sources: list[dict[str, Any]]) -> dict[str, Any]:
    """Exact match wins, else the longest directory prefix; ties are errors."""
    exact = [r for r in sources if r["match"] == rel]
    candidates = exact or [
        r for r in sources if r["match"].endswith("/") and rel.startswith(r["match"])
    ]
    if not candidates:
        raise ManifestError([f"{rel}: no source record in sources.json"])
    longest = max(len(r["match"]) for r in candidates)
    best = [r for r in candidates if len(r["match"]) == longest]
    if len(best) > 1:
        raise ManifestError(
            [f"{rel}: ambiguous source records for match {best[0]['match']!r}"]
        )
    return best[0]


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_manifest(assets_dir: Path) -> dict[str, Any]:
    sources = load_sources(assets_dir)
    problems: list[str] = []
    used: set[str] = set()
    assets: list[dict[str, Any]] = []
    for rel in collect_assets(assets_dir):
        try:
            rec = find_record(rel, sources)
        except ManifestError as exc:
            problems.extend(exc.problems)
            continue
        used.add(rec["match"])
        folder = rel.split("/", 1)[0]
        if rec["kind"] != folder:
            problems.append(
                f"{rel}: record kind {rec['kind']!r} differs from folder {folder!r}"
            )
            continue
        entry = {k: v for k, v in rec.items() if k not in SOURCE_ONLY_KEYS}
        full = assets_dir / rel
        entry.update(path=rel, sha256=sha256_of(full), bytes=full.stat().st_size)
        assets.append(entry)
    problems.extend(
        f"source record matches no file: {r['match']}"
        for r in sources
        if r["match"] not in used
    )
    if problems:
        raise ManifestError(problems)
    return {"schemaVersion": SCHEMA_VERSION, "assets": assets}


def serialize(manifest: dict[str, Any]) -> str:
    return json.dumps(manifest, sort_keys=True, indent=2) + "\n"


def check(assets_dir: Path, expected: dict[str, Any]) -> int:
    actual = load_json(assets_dir / "manifest.json")
    if not isinstance(actual, dict) or not isinstance(actual.get("assets"), list):
        raise ManifestError(
            ["manifest.json: not a manifest object with an 'assets' array"]
        )
    bad = [
        f"manifest.json: assets[{i}] must be an object with a string 'path'"
        for i, a in enumerate(actual["assets"])
        if not (isinstance(a, dict) and isinstance(a.get("path"), str))
    ]
    if bad:
        raise ManifestError(bad)
    have: dict[str, dict[str, Any]] = {}
    lines: list[str] = []
    for a in actual["assets"]:
        if a["path"] in have:
            lines.append(f"DUPLICATE {a['path']}")
        have[a["path"]] = a
    lines = sorted(set(lines))
    lines += [f"UNEXPECTED top-level key {k}" for k in actual if k not in expected]
    want = {a["path"]: a for a in expected["assets"]}
    lines += [f"MISSING {p}" for p in want if p not in have]
    lines += [f"STALE {p}" for p in have if p not in want]
    lines += [f"MISMATCH {p}" for p in want if p in have and have[p] != want[p]]
    if actual.get("schemaVersion") != SCHEMA_VERSION:
        lines.append("MISMATCH schemaVersion")
    if lines:
        print("\n".join(sorted(lines)))
        print(f"manifest: FAILED ({len(lines)} problems); rebuild the manifest")
        return 1
    print(f"manifest: OK ({len(want)} assets)")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check", action="store_true", help="verify manifest.json, write nothing"
    )
    parser.add_argument(
        "--assets-dir",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "assets",
        help="assets folder holding music/, sfx/, sources.json, manifest.json",
    )
    args = parser.parse_args(argv)
    assets_dir: Path = args.assets_dir
    try:
        manifest = build_manifest(assets_dir)
        if args.check:
            return check(assets_dir, manifest)
        (assets_dir / "manifest.json").write_text(serialize(manifest), encoding="utf-8")
    except ManifestError as exc:
        for problem in exc.problems:
            print(f"ERROR: {problem}", file=sys.stderr)
        return 1
    print(f"manifest: wrote {len(manifest['assets'])} assets")
    return 0


if __name__ == "__main__":
    sys.exit(main())
