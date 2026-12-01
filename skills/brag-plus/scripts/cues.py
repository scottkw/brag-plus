#!/usr/bin/env python3
"""Extract narration cues from storyboard.md and check them against facts.md.

Writes RUN/cues.json. Exit codes: 0 ok, 1 validation failure (reasons on stderr),
2 usage, 3 missing input. Standard library only.

Errors (exit 1): a cue that cites no fact or a fact missing from facts.md; spoken text
holding brackets, fact IDs, a URL, a domain name or an email; on-screen text holding a
URL, domain name or email; a cue over 84 characters or empty; a scene starting inside
the 0 to 2.5 s intro, overlapping the previous scene, or ending before it starts; a
repeated scene ID (ignoring case), a scene ID outside A-Z a-z 0-9 _ - or over 32
characters, a scene table without a Start - End column. Warnings (stderr, still exit
0): a cue too long for its scene at --cps, or total narration well over the budget.
There is no maximum video length.
"""

import argparse
import json
import os
import re
import sys
import tempfile
import unicodedata
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1
MAX_CUE_CHARS = 84
INTRO_END = 2.5
BUDGET_SLACK = (
    1.2  # total narration may pass cps x narration window by 20% before a warning
)
EPS = 1e-9
# A scene id becomes a file name (compositions/scene-<id>.html), a regex source and an
# HTML attribute value downstream, so it is limited to safe characters and a length.
SCENE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,31}")
FACT_LINE = re.compile(r"^F(\d+)\.", re.MULTILINE)
FACT_ID = re.compile(r"^F\d+$")
TIMES = re.compile(r"(\d+(?:\.\d+)?)\s*[-–]\s*(\d+(?:\.\d+)?)")
QUOTED = re.compile(r"^\s*[\"“]([^\"”]*)[\"”](.*)$", re.DOTALL)
BRACKETS = re.compile(r"[\[\]{}<>]")
FACT_TOKEN = re.compile(r"\bF\d+\b")
URL = re.compile(r"https?://|www\.", re.IGNORECASE)
# A word, a dot, two or more letters ("tidy.app", "Node.js"); "Drag. Done." has a space.
DOMAIN = re.compile(r"[A-Za-z0-9-]+\.[A-Za-z]{2,}")
EMAIL = re.compile(r"[^\s@]+@[^\s@]+")
IPV4 = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b")
# "localhost:3000", "tidy:8080"; the host starts with a letter so clock times ("10:30")
# and "Step 3:30" style text do not match.
HOST_PORT = re.compile(r"\b[A-Za-z][\w-]*:\d{2,5}\b")
LOCALHOST = re.compile(r"\blocalhost\b", re.IGNORECASE)


def abs_dir(value: str) -> Path:
    path = Path(value)
    if not path.is_absolute() or not path.is_dir():
        raise argparse.ArgumentTypeError(f"not an absolute existing directory: {value}")
    return path


def write_json(path: Path, data: object) -> None:
    text = json.dumps(data, indent=2, sort_keys=True) + "\n"
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(text)
    os.chmod(tmp, 0o644)  # mkstemp makes 0600; deliverables must be readable
    os.replace(tmp, path)


def table_cells(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def parse_rows(storyboard: str) -> list[dict[str, str]]:
    """Return one dict per scene row, keyed by lowercased header name."""
    header: list[str] | None = None
    rows: list[dict[str, str]] = []
    for line in storyboard.splitlines():
        if not line.lstrip().startswith("|"):
            if header is not None and rows:
                break
            continue
        cells = table_cells(line)
        lowered = [c.lower() for c in cells]
        if header is None:
            if "scene id" in lowered and "narration cue" in lowered:
                if not any(c.startswith("start") for c in lowered):
                    raise ValueError("scene table has no 'Start - End' column")
                header = lowered
            continue
        if all(re.fullmatch(r":?-+:?", c) for c in cells if c):
            continue
        if len(cells) != len(header):
            raise ValueError(
                f"row has {len(cells)} cells, header has {len(header)}: {line}"
            )
        rows.append(dict(zip(header, cells, strict=True)))
    if header is None:
        raise ValueError("no scene table with 'Scene ID' and 'Narration cue' columns")
    return rows


def normalize(text: str) -> str:
    """NFKC (fullwidth letters and dots become ASCII), the ideographic full stop as a
    dot, and no invisible format characters (zero-width spaces and joiners)."""
    folded = unicodedata.normalize("NFKC", text).replace("\u3002", ".")
    return "".join(c for c in folded if unicodedata.category(c) != "Cf")


def leaks(text: str) -> list[str]:
    """Name each URL, domain, IP, host:port or email in text (none spoken or shown)."""
    text = normalize(text)
    found = []
    if URL.search(text):
        found.append("a URL")
    if EMAIL.search(text):
        found.append("an email address")
    if DOMAIN.search(text):
        found.append("a domain name")
    if IPV4.search(text):
        found.append("an IP address")
    if HOST_PORT.search(text) or LOCALHOST.search(text):
        found.append("a host name or port")
    return found


# Spans for the frame privacy scan (leak_matches). Priority is list order.
TOKEN_SPANS = re.compile(
    r"ghp_[A-Za-z0-9]{36}"
    r"|github_pat_[A-Za-z0-9_]{20,}"
    r"|(?<![A-Za-z0-9])sk-[A-Za-z0-9_-]{16,}"
    r"|sk_[0-9a-f]{32,}"
    r"|AKIA[A-Z0-9]{16}"
    r"|xox[baprs]-[A-Za-z0-9-]{10,}"
    r"|eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+"
    r"|Bearer [A-Za-z0-9._~+/=-]{16,}"
    r"|[A-Za-z0-9+/]{40,}"
    r"|[0-9a-fA-F]{32,}"
)
URL_SPAN = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)
PATH_SPANS = re.compile(
    r"/(?:Users|home)/[A-Za-z0-9._-]+(?:/\S*)?"
    r"|[A-Za-z]:\\Users\\\S*"
    r"|(?:~|\$HOME|\$\{HOME\})/\S+"
)
HOST_SPANS = (
    re.compile(r"(?:[A-Za-z0-9-]+\.)+(?:local|lan|internal|home\.arpa)\b"),
    re.compile(r"\b(?:[A-Za-z0-9-]+\.)*[A-Za-z][\w-]*:\d{2,5}\b"),
    LOCALHOST,
)
DOMAIN_SPAN = re.compile(r"(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,}")
# Kinds in priority order; a span overlapping an already kept one is dropped.
KINDS: tuple[tuple[str, tuple[re.Pattern[str], ...]], ...] = (
    ("token", (TOKEN_SPANS,)),
    ("email", (EMAIL,)),
    ("url", (URL_SPAN,)),
    ("path", (PATH_SPANS,)),
    ("ip", (IPV4,)),
    ("host", HOST_SPANS),
    ("domain", (DOMAIN_SPAN,)),
)
TRIM_LEFT = "([{<\"'"
TRIM_RIGHT = ".,;:!?)]}>\"'"


def leak_matches(text: str) -> list[tuple[str, int, int]]:
    """(kind, start, end) of each sensitive-looking span of normalize(text), in text
    order and never overlapping. Unlike leaks(), says where, and also finds tokens and
    home-folder paths. Quotes and sentence punctuation around a match are trimmed."""
    text = normalize(text)
    kept: list[tuple[str, int, int]] = []
    for kind, patterns in KINDS:
        found = []
        for pattern in patterns:
            for m in pattern.finditer(text):
                start, end = m.start(), m.end()
                if kind in ("email", "url", "path"):
                    while start < end and text[start] in TRIM_LEFT:
                        start += 1
                    while end > start and text[end - 1] in TRIM_RIGHT:
                        end -= 1
                if start < end:
                    found.append((start, end))
        for start, end in sorted(found, key=lambda s: (s[0] - s[1], s[0])):
            if not any(start < e and s < end for _, s, e in kept):
                kept.append((kind, start, end))
    return sorted(kept, key=lambda k: k[1])


def spoken_problems(text: str) -> list[str]:
    found = []
    if BRACKETS.search(text):
        found.append("a bracket, brace or angle bracket")
    if FACT_TOKEN.search(text):
        found.append("a fact ID")
    return found + leaks(text)


def build_cues(storyboard: str, facts: str) -> tuple[list[dict[str, Any]], list[str]]:
    known = {f"F{n}" for n in FACT_LINE.findall(facts)}
    problems: list[str] = []
    cues: list[dict[str, Any]] = []
    seen: set[str] = set()
    for row in parse_rows(storyboard):
        scene = row["scene id"]
        label = f"scene {scene}"
        if not SCENE_ID.fullmatch(scene):
            problems.append(f"{label}: scene id must match {SCENE_ID.pattern}")
        if scene.lower() in seen:  # compositions are named from the lowercased id
            problems.append(f"{label}: scene id repeated")
        seen.add(scene.lower())
        times = TIMES.search(next(v for k, v in row.items() if k.startswith("start")))
        quoted = QUOTED.match(row["narration cue"])
        if times is None or quoted is None:
            problems.append(
                f"{label}: needs a 'start - end' time and a quoted narration cue"
            )
            continue
        text, rest = quoted.group(1).strip(), quoted.group(2)
        start, end = float(times.group(1)), float(times.group(2))
        if not text:
            problems.append(f"{label}: cue is empty")
        for what in spoken_problems(text):
            problems.append(f"{label}: spoken text holds {what}")
        on_screen = row.get("on-screen text", "").strip('"“” ')
        for what in leaks(on_screen):
            problems.append(f"{label}: on-screen text holds {what}")
        if start < INTRO_END - EPS:
            problems.append(
                f"{label}: starts at {start}, inside the 0 to {INTRO_END} s intro"
            )
        if end <= start:
            problems.append(f"{label}: ends at {end}, not after its start {start}")
        if cues and start < cues[-1]["target_end"] - EPS:
            problems.append(
                f"{label}: starts at {start}, before the previous scene ends "
                f"at {cues[-1]['target_end']}"
            )
        ids = [
            i.strip()
            for group in re.findall(r"\[([^\]]*)\]", rest)
            for i in group.split(",")
        ]
        if len(text) > MAX_CUE_CHARS:
            problems.append(
                f"{label}: cue is {len(text)} characters, limit {MAX_CUE_CHARS}"
            )
        if not ids or not all(FACT_ID.match(i) for i in ids):
            problems.append(f"{label}: cue must cite fact IDs such as [F1]")
        for missing in sorted(set(ids) - known):
            problems.append(f"{label}: cites {missing}, which is not in facts.md")
        cues.append(
            {
                "id": f"C{len(cues) + 1}",
                "scene": scene,
                "text": text,
                "facts": ids,
                "target_start": start,
                "target_end": end,
                "on_screen": on_screen,
            }
        )
    if not cues:
        problems.append("storyboard has no scene rows")
    return cues, problems


def fit_warnings(cues: list[dict[str, Any]], cps: float) -> list[str]:
    warnings = []
    for cue in cues:
        window = cue["target_end"] - cue["target_start"]
        need = len(cue["text"]) / cps
        if need > window:
            warnings.append(
                f"scene {cue['scene']}: cue needs about {need:.1f} s at {cps:g} "
                f"characters per second, scene lasts {window:.1f} s"
            )
    if cues:
        chars = sum(len(c["text"]) for c in cues)
        budget = cps * (cues[-1]["target_end"] - INTRO_END)
        if chars > budget * BUDGET_SLACK:
            warnings.append(
                f"total narration is {chars} characters, budget is about {budget:.0f}"
            )
    return warnings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=abs_dir, required=True)
    parser.add_argument("--cps", type=float, required=True)
    args = parser.parse_args(argv)
    if args.cps <= 0:
        print("cues: --cps must be greater than 0", file=sys.stderr)
        return 2
    try:
        storyboard = (args.run / "storyboard.md").read_text(encoding="utf-8")
        facts = (args.run / "facts.md").read_text(encoding="utf-8")
    except OSError as exc:
        print(f"cues: {exc}", file=sys.stderr)
        return 3
    try:
        cues, problems = build_cues(storyboard, facts)
    except ValueError as exc:
        print(f"cues: {exc}", file=sys.stderr)
        return 1
    if problems:
        print("\n".join(f"cues: {p}" for p in problems), file=sys.stderr)
        return 1
    for warning in fit_warnings(cues, args.cps):
        print(f"cues: warning: {warning}", file=sys.stderr)
    write_json(
        args.run / "cues.json",
        {"schema_version": SCHEMA_VERSION, "cps": args.cps, "cues": cues},
    )
    print(f"cues: {len(cues)} cues written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
