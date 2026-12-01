#!/usr/bin/env python3
"""Compose gates per shape: the shape's own canvas, and one voice shared by all shapes.

  shape_guard.py comp --run RUN --shape S
      <comp>/index.html carries the shape's data-width and data-height on the root, the
      intro and every scene host; the root data-duration is timing.json video_end; every
      cue has exactly one vo-<id> clip at the cue start whose file is byte-identical to
      RUN/voice/<ID>.wav and to the durations.json record; every data-composition-src
      stays inside the comp folder. Every problem is printed, one line each:
      `shape_guard: <shape>: <element id or file>: <problem>`.
  shape_guard.py layout --shape S --check-json FILE
      FILE is `hf.sh check --json <comp>` output. `.ok` alone never passes: a lint
      error, browserSkipped, or any outside_safe_zone finding refuses.

Exit codes: 0 ok, 1 problems found, 2 usage, 3 missing input. Standard library only.
"""

import argparse
import hashlib
import importlib.util
import json
import sys
from html.parser import HTMLParser
from pathlib import Path
from types import ModuleType
from typing import Any

TOLERANCE = 0.0005
SAFE_ZONE_CODE = "outside_safe_zone"


def load_shapes() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "brag_shapes", Path(__file__).resolve().parent / "shapes.py"
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load shapes.py next to this script")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


shapes = load_shapes()


def abs_dir(value: str) -> Path:
    path = Path(value)
    if not path.is_absolute() or not path.is_dir():
        raise argparse.ArgumentTypeError(f"not an absolute existing directory: {value}")
    return path


def abs_path(value: str) -> Path:
    path = Path(value)
    if not path.is_absolute():
        raise argparse.ArgumentTypeError(f"not an absolute path: {value}")
    return path


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


class Elements(HTMLParser):
    """Every start tag's attributes, in document order."""

    def __init__(self) -> None:
        super().__init__()
        self.found: list[tuple[str, dict[str, str]]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.found.append((tag, {k: v or "" for k, v in attrs}))


def number(value: str | None) -> float | None:
    try:
        return float(value) if value is not None else None
    except ValueError:
        return None


def comp_problems(run: Path, shape_name: str) -> tuple[list[str], int]:
    """Problem lines (without the prefix) and how many voice clips matched."""
    shape = shapes.get(shape_name)
    comp = shapes.paths(run, shape_name)["comp"]
    size = f"{shape['width']}x{shape['height']}"
    timing = json.loads((run / "timing.json").read_text(encoding="utf-8"))
    records = {
        r["id"]: r
        for r in json.loads(
            (run / "voice" / "durations.json").read_text(encoding="utf-8")
        )["cues"]
    }
    parser = Elements()
    parser.feed((comp / "index.html").read_text(encoding="utf-8"))
    parser.close()
    by_id = {a["id"]: a for _, a in parser.found if "id" in a}
    problems: list[str] = []

    def canvas(label: str, attrs: dict[str, str]) -> None:
        found = f"{attrs.get('data-width')}x{attrs.get('data-height')}"
        if found != size:
            problems.append(f"{label}: canvas is {found}, this shape needs {size}")

    root = by_id.get("root")
    if root is None:
        problems.append("index.html: no element with id root")
    else:
        canvas("root", root)
        end = number(root.get("data-duration"))
        if end is None or abs(end - timing["video_end"]) > TOLERANCE:
            problems.append(
                f"root: data-duration {root.get('data-duration')} is not "
                f"timing.json video_end {timing['video_end']}"
            )
    hosts = [
        (a.get("id", "?"), a) for _, a in parser.found if "data-composition-src" in a
    ]
    wanted = ["intro", *(s["composition"] for s in timing["scenes"])]
    for name in wanted:
        if name not in dict(hosts):
            problems.append(f"{name}: no host element with data-composition-src")
    comp_real = comp.resolve()
    for label, attrs in hosts:
        canvas(label, attrs)
        target = (comp / attrs["data-composition-src"]).resolve()
        if comp_real not in target.parents:
            problems.append(
                f"{label}: data-composition-src {attrs['data-composition-src']!r} "
                f"resolves outside the comp folder"
            )
        elif not target.is_file():
            problems.append(f"{label}: composition file {target.name} does not exist")

    matched = 0
    for cue in timing["cues"]:
        cue_id: str = cue["id"]
        label = f"vo-{cue_id.lower()}"
        clips = [a for t, a in parser.found if t == "audio" and a.get("id") == label]
        if not clips:
            problems.append(f"{label}: no voice clip for cue {cue_id}")
            continue
        if len(clips) > 1:
            problems.append(
                f"{label}: {len(clips)} voice clip elements, need exactly 1"
            )
            continue
        clip = clips[0]
        start = number(clip.get("data-start"))
        if start is None or abs(start - cue["start"]) > TOLERANCE:
            problems.append(
                f"{label}: data-start {clip.get('data-start')} is not the cue start "
                f"{cue['start']} in timing.json"
            )
        if clip.get("src") != f"assets/vo/{cue_id}.wav":
            problems.append(
                f"{label}: src {clip.get('src')!r}, need assets/vo/{cue_id}.wav"
            )
            continue
        file = comp / "assets" / "vo" / f"{cue_id}.wav"
        voice = run / "voice" / f"{cue_id}.wav"
        if not file.is_file():
            problems.append(f"{label}: {file.name} is missing from the comp folder")
        elif sha256_file(file) != sha256_file(voice):
            problems.append(
                f"{label}: {file.name} differs in bytes from voice/{cue_id}.wav "
                f"(a regenerated voice? scaffold again)"
            )
        elif cue_id not in records or sha256_file(file) != records[cue_id]["sha256"]:
            problems.append(
                f"{label}: {file.name} differs from its durations.json sha256 "
                f"(durations.json describes another take)"
            )
        else:
            matched += 1
    return problems, matched


def comp_gate(run: Path, shape_name: str) -> int:
    try:
        problems, matched = comp_problems(run, shape_name)
    except FileNotFoundError as exc:
        print(f"shape_guard: missing input: {exc.filename or exc}", file=sys.stderr)
        return 3
    if problems:
        print(
            "\n".join(f"shape_guard: {shape_name}: {p}" for p in problems),
            file=sys.stderr,
        )
        return 1
    print(f"shape_guard: {shape_name} comp ok ({matched} voice clips byte-identical)")
    return 0


def layout_problems(doc: dict[str, Any]) -> list[str]:
    problems: list[str] = []
    if doc.get("ok") is not True:
        problems.append("check reports ok is not true")
    if doc.get("lint", {}).get("errorCount") != 0:
        problems.append("check reports lint errors")
    if doc.get("browserSkipped") is not False:
        problems.append("check reports browserSkipped: the layout audit did not run")
    for finding in doc.get("layout", {}).get("findings", []):
        if finding.get("code") == SAFE_ZONE_CODE:
            problems.append(
                f"{SAFE_ZONE_CODE}: {finding.get('selector', '?')}: "
                f"{finding.get('message', '')}"
            )
    return problems


def layout_gate(shape_name: str, check_json: Path) -> int:
    if not check_json.is_file():
        print(f"shape_guard: missing input: {check_json}", file=sys.stderr)
        return 3
    problems = layout_problems(json.loads(check_json.read_text(encoding="utf-8")))
    if problems:
        print(
            "\n".join(f"shape_guard: {shape_name}: {p}" for p in problems),
            file=sys.stderr,
        )
        return 1
    print(f"shape_guard: {shape_name} layout ok")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    comp = sub.add_parser("comp")
    comp.add_argument("--run", type=abs_dir, required=True)
    layout = sub.add_parser("layout")
    layout.add_argument("--check-json", type=abs_path, required=True)
    for command in (comp, layout):
        command.add_argument("--shape", choices=shapes.CHOICES, required=True)
    args = parser.parse_args(argv)
    if args.command == "comp":
        return comp_gate(args.run, args.shape)
    return layout_gate(args.shape, args.check_json)


if __name__ == "__main__":
    sys.exit(main())
