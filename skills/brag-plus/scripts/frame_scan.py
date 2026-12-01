#!/usr/bin/env python3
"""Pre-delivery privacy scan: read the final encode's frames and the composition's
raster images with on-device text recognition and group what looks sensitive.

  frame_scan.py scan --run RUN [--shape S]
                               2 fps grid of <encode>/web.mp4 plus every review
                               frame and every raster image (PNG, JPEG, WebP, GIF, AVIF)
                               under the composition's assets/ (its top-level vendor,
                               vo, music and sfx folders excluded) go through Apple
                               Vision (ocr.js, this computer only). Writes
                               <review>/leaks.json bound to the encode's sha256,
                               <review>/scan/s-<ms>.png (the grid) and
                               <review>/leaks/<id>.png (a crop per hit). --shape
                               defaults to 16:9.

A line Vision reads with confidence below 0.5 also gets a relaxed token check (12 or
more key characters that start like a known token or mix letters and digits); such a
place carries "low_confidence": true.

leaks.json (schema_version 1): engine, shape, encode_sha256, scan_fps, scanned
{frames: sorted names, assets: {comp-relative path: sha256}}, hits [{id L01.., kind,
text, text_sha256, where [{image, time, box [x, y, w, h]}], crop}]. A where image is
relative to the review folder or `comp:` plus a path under the composition folder; one
string seen in many places is one hit. review.py gate (run by deliver.py) refuses until
leaks.json is bound to this encode and review.txt holds one `leak_decision: <id>
<accept|mask|recapture>` line per hit.

  frame_scan.py decide --run RUN [--shape S] --hit ID [--hit ID ...]
                               --choice accept|mask|recapture
                               Records the USER'S answer for each named hit of the
                               current scan in run.json (schema 3 `leaks`): shape, the
                               encode's sha256, hit id, kind, a short excerpt and the
                               sha256 of its text, never the text. Deciding a hit again
                               for the same encode replaces its record; records for
                               earlier encodes stay as history. Run it only after the
                               user answered: it is not a pre-approved command, so
                               approving it is the second consent.

The gate also cross-checks run.json: every hit of the current leaks.json needs a record
for this encode and this text hash whose choice equals the review.txt line.

Exit codes (scan): 0 no hits, 1 hits (one line per hit on stdout), 2 scanner failure (no
leaks.json is left behind: no scan, no delivery), 3 missing input (run review.py frames
first). Exit codes (decide): 0 recorded (one stdout line per hit), 1 refused (leaks.json
names another encode, unknown hit, invalid run.json), 2 usage, 3 missing leaks.json or
run.json. Standard library only; needs ffmpeg and osascript on PATH.
"""

import argparse
import getpass
import hashlib
import importlib.util
import json
import os
import pwd
import re
import subprocess
import sys
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from types import ModuleType
from typing import Any

SCHEMA_VERSION = 1
ENGINE = "apple-vision"
SCAN_FPS = 2
OCR_JS = Path(__file__).resolve().parent / "ocr.js"
OCR_BATCH = 40
# The first recognition after a boot loads macOS's text model (about half a minute).
OCR_TIMEOUT = 900
PAD = 12  # pixels added around a matched span, clamped to the image
SKIP_DIRS = frozenset({"vendor", "vo", "music", "sfx"})
# Raster formats Chromium draws and Vision can read (SVG is vector: the frames show it).
RASTER = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".avif")
CHOICES = ("accept", "mask", "recapture")
MAX_SHOWN = 6  # places named per hit on stdout; leaks.json lists them all
FFMPEG = ["ffmpeg", "-nostdin", "-hide_banner", "-v", "error", "-y"]
MIN_TERM = 3  # a personal term shorter than this would match inside ordinary words
# These kinds outrank a personal term; the rest (ip, host, domain) yield to it.
# A line Vision is unsure of (below this confidence) misreads a character now and then,
# which can defeat an exact token pattern. Such a line also gets a relaxed token check.
LOW_CONFIDENCE = 0.5
RELAXED_TOKEN = re.compile(r"[A-Za-z0-9+/_-]{12,}")
TOKEN_PREFIX = re.compile(r"(?:sk|ghp|gho|ghs|ghu|github_pat|xox[baprs]|AKIA)[-_]|eyJ")
HIGHER = frozenset({"token", "email", "url", "path"})


class ScanError(Exception):
    """Text recognition or frame extraction failed: the scan must not pass."""


def load_sibling(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        f"brag_{name}", Path(__file__).resolve().parent / f"{name}.py"
    )
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {name}.py next to this script")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


review = load_sibling("review")
manifest = load_sibling("manifest")
shapes = load_sibling("shapes")
cues = load_sibling("cues")


def abs_dir(value: str) -> Path:
    path = Path(value)
    if not path.is_absolute() or not path.is_dir():
        raise argparse.ArgumentTypeError(f"not an absolute existing directory: {value}")
    return path


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _load(path: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def expected_frames(run: Path, shape: str = "16:9") -> list[str]:
    """Every frame name a complete scan covers: the review beat frames (f-) and the
    grid (s-), sorted. The one definition shared by scan and the review gate."""
    folders = shapes.paths(run, shape)
    timing = _load(run / "timing.json")
    encode = _load(folders["encode"] / "encode.json")
    names = {n for n in review.required_names(timing, encode) if n.startswith("f-")}
    last = int(encode["duration"] * review.FPS) - 1
    k = 0
    while (index := round(k / SCAN_FPS * review.FPS)) <= last:
        names.add("s-" + review.frame_name(index)[2:])
        k += 1
    return sorted(names)


def comp_rasters(run: Path, shape: str = "16:9") -> dict[str, str]:
    """Comp-relative path to sha256 of every raster image under the comp's assets/."""
    comp = shapes.paths(run, shape)["comp"]
    root = comp.resolve()
    found: dict[str, str] = {}
    for base, dirs, files in os.walk(comp / "assets"):
        top = base == str(comp / "assets")  # SKIP_DIRS only name assets/'s own folders
        dirs[:] = sorted(d for d in dirs if not (top and d in SKIP_DIRS))
        for name in sorted(files):
            path = Path(base) / name
            real = path.resolve()
            if path.suffix.lower() not in RASTER or not real.is_file():
                continue
            if root != real and root not in real.parents:
                continue  # a link out of the composition is not the composition's image
            found[path.relative_to(comp).as_posix()] = review.sha256_file(real)
    return found


def run_ocr(paths: list[Path]) -> list[dict[str, Any]]:
    """Recognize text in each image through ocr.js; any doubt raises ScanError."""
    records: list[dict[str, Any]] = []
    for start in range(0, len(paths), OCR_BATCH):
        batch = paths[start : start + OCR_BATCH]
        try:
            done = subprocess.run(
                ["osascript", "-l", "JavaScript", str(OCR_JS), *map(str, batch)],
                capture_output=True,
                text=True,
                timeout=OCR_TIMEOUT,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise ScanError(f"cannot run text recognition: {exc!r}") from exc
        if done.returncode != 0:
            raise ScanError(
                f"text recognition failed (exit {done.returncode}): "
                f"{done.stderr.strip()}"
            )
        try:
            got = json.loads(done.stdout)
        except ValueError as exc:
            raise ScanError(f"text recognition printed no JSON: {exc}") from exc
        if (
            not isinstance(got, list)
            or len(got) != len(batch)
            or any(
                not isinstance(r, dict) or r.get("image") != str(p)
                for r, p in zip(got, batch, strict=True)
            )
        ):
            raise ScanError("text recognition did not answer for every image")
        records += got
    return records


def personal_terms() -> list[str]:
    """This user's login, full name (when it has two words) and short host name."""
    login = getpass.getuser()
    terms = [login, os.uname().nodename.split(".")[0]]
    try:
        full = pwd.getpwnam(login).pw_gecos.split(",")[0].strip()
    except KeyError:
        full = ""
    if len(full.split()) >= 2:
        terms.append(full)
    return [t for t in terms if len(t) >= MIN_TERM]


def find(text: str, terms: Sequence[str] = ()) -> list[tuple[str, int, int]]:
    """(kind, start, end) over normalized text: cues.leak_matches plus personal terms
    (case-insensitive, whole words), which outrank ip, host and domain only."""
    spans = cues.leak_matches(text)
    own: list[tuple[str, int, int]] = []
    for term in terms:
        if len(term) < MIN_TERM:
            continue
        pattern = re.compile(
            rf"(?<![A-Za-z0-9]){re.escape(term)}(?![A-Za-z0-9])", re.IGNORECASE
        )
        own += [("personal", m.start(), m.end()) for m in pattern.finditer(text)]

    def clash(a: tuple[str, int, int], b: tuple[str, int, int]) -> bool:
        return a[1] < b[2] and b[1] < a[2]

    high = [s for s in spans if s[0] in HIGHER]
    kept: list[tuple[str, int, int]] = []
    for o in sorted(own, key=lambda k: (k[1] - k[2], k[1])):  # longest term first
        if not any(clash(o, other) for other in [*high, *kept]):
            kept.append(o)
    own = kept
    low = [s for s in spans if s[0] not in HIGHER and not any(clash(s, o) for o in own)]
    return sorted([*high, *own, *low], key=lambda k: k[1])


def relaxed_tokens(
    text: str, taken: Sequence[tuple[str, int, int]]
) -> list[tuple[str, int, int]]:
    """Token-shaped runs of a low-confidence line that no exact match covers: 12 or more
    key characters that start like a known token or mix letters and digits (so plain
    words and plain numbers are not flagged)."""
    found = []
    for m in RELAXED_TOKEN.finditer(text):
        piece = m.group()
        shaped = TOKEN_PREFIX.match(piece) or (
            any(c.isalpha() for c in piece) and any(c.isdigit() for c in piece)
        )
        if shaped and not any(m.start() < e and s < m.end() for _, s, e in taken):
            found.append(("token", m.start(), m.end()))
    return found


def line_text(
    line: dict[str, Any],
) -> tuple[str, list[tuple[int, int, list[int] | None]]]:
    """A recognized line's normalized text and, when ocr.js gave word boxes, where each
    word sits in that text as (start, end, box). The text is the words joined by one
    space, so a match can be tied to the words (and boxes) it covers."""
    words = line.get("words") or []
    if not words:
        return cues.normalize(str(line["text"])), []
    text = ""
    spots: list[tuple[int, int, list[int] | None]] = []
    for word in words:
        piece = cues.normalize(str(word["text"]))
        if not piece:
            continue
        text += " " if text else ""
        spots.append((len(text), len(text) + len(piece), word["box"]))
        text += piece
    return text, spots


def match_box(
    line_box: list[int],
    words: list[tuple[int, int, list[int] | None]],
    start: int,
    end: int,
    width: int,
    height: int,
) -> list[int]:
    """Where a match is: the union of Vision's boxes for the words it touches (a
    proportional font puts a span nowhere near its share of the line box, so the old
    linear estimate missed the start of tokens). The whole line's box when Vision gave
    no usable word box. Padded by PAD and clamped to the image."""
    touched = [b for s, e, b in words if s < end and start < e]
    boxes = [b for b in touched if b is not None and b[2] > 0 and b[3] > 0]
    if not touched or len(boxes) != len(touched):
        boxes = [line_box]
    x0 = max(0, min(b[0] for b in boxes) - PAD)
    y0 = max(0, min(b[1] for b in boxes) - PAD)
    x1 = min(width, max(b[0] + b[2] for b in boxes) + PAD)
    y1 = min(height, max(b[1] + b[3] for b in boxes) + PAD)
    return [x0, y0, max(1, x1 - x0), max(1, y1 - y0)]


def where_label(entry: dict[str, Any]) -> str:
    return f"{entry['time']:.3f}s" if entry["time"] is not None else entry["image"]


def extract_grid(video: Path, names: list[str], out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("*.png"):
        old.unlink()
    for name in names:
        if not name.startswith("s-"):
            continue
        index = round(int(name[2:8]) / 1000 * review.FPS)
        # Same as review.frames: -ss after -i, half a frame early, one frame.
        seek = max(0.0, (index - 0.5) / review.FPS)
        subprocess.run(
            [
                *FFMPEG,
                "-i",
                str(video),
                "-ss",
                f"{seek:.4f}",
                "-frames:v",
                "1",
                str(out_dir / name),
            ],
            check=True,
        )


def scan(run: Path, shape: str = "16:9", terms: Sequence[str] | None = None) -> int:
    folders = shapes.paths(run, shape)
    review_dir = folders["review"]
    video = folders["encode"] / "web.mp4"
    leaks_path = review_dir / "leaks.json"
    leaks_path.unlink(missing_ok=True)  # a failed scan must never leave a stale one
    try:
        names = expected_frames(run, shape)
        for needed in (video, review_dir / "required.txt"):
            if not needed.is_file():
                raise FileNotFoundError(needed)
    except FileNotFoundError as exc:
        print(
            f"frame_scan: missing input {exc}; run review.py frames first",
            file=sys.stderr,
        )
        return 3
    except (ValueError, KeyError, TypeError) as exc:
        print(
            f"frame_scan: cannot work out the frames to scan: {exc!r}", file=sys.stderr
        )
        return 2
    stale = [
        n
        for n in names
        if n.startswith("f-")
        and not (
            (review_dir / "frames" / n).is_file()
            and (review_dir / "frames" / n).stat().st_mtime_ns
            >= video.stat().st_mtime_ns
        )
    ]
    if stale:
        print(
            f"frame_scan: review frames missing or older than the encode "
            f"({stale[0]}...); "
            "run review.py frames first",
            file=sys.stderr,
        )
        return 3
    try:
        hits = _scan(run, shape, names, terms)
    except (
        ScanError,
        subprocess.CalledProcessError,
        OSError,
        ValueError,
        KeyError,
        TypeError,
    ) as exc:
        leaks_path.unlink(missing_ok=True)
        print(f"frame_scan: scan failed, nothing is cleared: {exc}", file=sys.stderr)
        return 2
    for hit in hits:  # the excerpt only: the full text stays out of the transcript
        places = [where_label(w) for w in hit["where"]]
        more = f" (+{len(places) - MAX_SHOWN} more)" if len(places) > MAX_SHOWN else ""
        what = excerpt(hit["kind"], hit["text"])
        print(
            f"frame_scan: {hit['id']} {hit['kind']} {what} at "
            f"{', '.join(places[:MAX_SHOWN])}{more}"
        )
    return 1 if hits else 0


def _scan(
    run: Path, shape: str, names: list[str], terms: Sequence[str] | None
) -> list[dict[str, Any]]:
    terms = personal_terms() if terms is None else terms
    folders = shapes.paths(run, shape)
    review_dir = folders["review"]
    video = folders["encode"] / "web.mp4"
    comp = folders["comp"]
    extract_grid(video, names, review_dir / "scan")
    rasters = comp_rasters(run, shape)
    images: list[tuple[str, Path, float | None]] = []
    for name in sorted(names, key=lambda n: (n[2:8], n)):
        folder = "frames" if name.startswith("f-") else "scan"
        images.append(
            (f"{folder}/{name}", review_dir / folder / name, int(name[2:8]) / 1000)
        )
    images += [(f"comp:{rel}", comp / rel, None) for rel in sorted(rasters)]
    records = run_ocr([path for _, path, _ in images])
    # Every video has a title or captions, so no text anywhere means recognition is
    # not working (a cold or failing Vision call), not that the video is clean.
    if not any(r["lines"] for r in records):
        raise ScanError("text recognition found no text in any image")
    grouped: dict[tuple[str, str], dict[str, Any]] = {}
    sizes: dict[str, tuple[Path, int, int]] = {}
    for (label, path, time), record in zip(images, records, strict=True):
        width, height = int(record["width"]), int(record["height"])
        sizes[label] = (path, width, height)
        for line in sorted(
            record["lines"], key=lambda ln: (ln["box"][1], ln["box"][0])
        ):
            text, words = line_text(line)
            exact = find(text, terms)
            relaxed = (
                relaxed_tokens(text, exact)
                if float(line["confidence"]) < LOW_CONFIDENCE
                else []
            )
            for kind, start, end in sorted([*exact, *relaxed], key=lambda k: k[1]):
                hit = grouped.setdefault(
                    (kind, text[start:end]),
                    {"kind": kind, "text": text[start:end], "where": []},
                )
                place: dict[str, Any] = {
                    "image": label,
                    "time": time,
                    "box": match_box(line["box"], words, start, end, width, height),
                }
                if (kind, start, end) in relaxed:
                    place["low_confidence"] = True  # a guess from a line Vision doubts
                hit["where"].append(place)
    hits = list(grouped.values())
    crops = review_dir / "leaks"
    crops.mkdir(exist_ok=True)
    for old in crops.glob("*.png"):
        old.unlink()
    for number, hit in enumerate(hits, start=1):
        hit["id"] = f"L{number:02d}"
        hit["text_sha256"] = sha256_text(hit["text"])
        hit["crop"] = f"leaks/{hit['id']}.png"
        first = hit["where"][0]
        path, _, _ = sizes[first["image"]]
        x, y, w, h = first["box"]
        subprocess.run(
            [
                *FFMPEG,
                "-i",
                str(path),
                "-vf",
                f"crop={w}:{h}:{x}:{y}",
                "-frames:v",
                "1",
                str(review_dir / hit["crop"]),
            ],
            check=True,
        )
    review.write_json(
        review_dir / "leaks.json",
        {
            "schema_version": SCHEMA_VERSION,
            "engine": ENGINE,
            "shape": shape,
            "encode_sha256": review.sha256_file(video),
            "scan_fps": SCAN_FPS,
            "scanned": {"frames": names, "assets": rasters},
            "hits": hits,
        },
    )
    return hits


def excerpt(kind: str, text: str) -> str:
    """What run.json keeps of a hit: enough to recognise it, never the text itself."""
    if len(text) >= 8:
        return f"{text[:2]}\u2026{text[-2:]} ({len(text)} chars)"
    return f"{kind} ({len(text)} chars)"


def decide(run: Path, shape: str, hit_ids: list[str], choice: str) -> int:
    leaks_path = shapes.paths(run, shape)["review"] / "leaks.json"
    video = shapes.paths(run, shape)["encode"] / "web.mp4"
    try:
        data = _load(leaks_path)
        hits = {h["id"]: h for h in data["hits"]}
        doc = manifest.read_doc(run)
        video_sha = review.sha256_file(video)
    except FileNotFoundError as exc:
        print(f"frame_scan: missing input {exc}", file=sys.stderr)
        return 3
    except (OSError, ValueError, KeyError, TypeError, manifest.ManifestError) as exc:
        print(f"frame_scan: cannot read the scan or run.json: {exc!r}", file=sys.stderr)
        return 1
    if data.get("encode_sha256") != video_sha:
        print(
            "frame_scan: leaks.json names another encode; run frame_scan.py scan again",
            file=sys.stderr,
        )
        return 1
    unknown = [i for i in hit_ids if i not in hits]
    if unknown:
        print(f"frame_scan: unknown hit {unknown[0]}", file=sys.stderr)
        return 1
    new = [
        {
            "shape": shape,
            "encode_sha256": video_sha,
            "hit": i,
            "kind": hits[i]["kind"],
            "excerpt": excerpt(hits[i]["kind"], hits[i]["text"]),
            "text_sha256": hits[i]["text_sha256"],
            "choice": choice,
            "decided": date.today().isoformat(),
        }
        for i in dict.fromkeys(hit_ids)
    ]
    mine = {(r["shape"], r["encode_sha256"], r["hit"]) for r in new}
    kept = [
        r
        for r in doc["leaks"]
        if (r["shape"], r["encode_sha256"], r["hit"]) not in mine
    ]
    doc["leaks"] = [*kept, *new]
    try:
        manifest.write_doc(run, doc)
    except manifest.ManifestError as exc:
        print(f"frame_scan: {exc}", file=sys.stderr)
        return 1
    for rec in new:
        print(f"frame_scan: {rec['hit']} {rec['kind']} {rec['excerpt']} -> {choice}")
    return 0


def _run_json_reasons(
    run: Path,
    shape: str,
    video_sha: str,
    hits: list[dict[str, Any]],
    chosen: dict[str, str],
) -> list[str]:
    """The run.json record of every hit must exist for this encode and agree."""
    try:
        records = manifest.read_doc(run)["leaks"]
    except (OSError, ValueError, manifest.ManifestError) as exc:
        return [f"run.json is missing or invalid, so no decision is on record ({exc})"]
    reasons: list[str] = []
    for hit in hits:
        hit_id = hit["id"]
        match = [
            r
            for r in records
            if (r["shape"], r["encode_sha256"], r["hit"], r["text_sha256"])
            == (shape, video_sha, hit_id, hit["text_sha256"])
        ]
        if not match:
            reasons.append(
                f"hit {hit_id} has no decision recorded in run.json "
                "(ask the user, then frame_scan.py decide)"
            )
        elif hit_id in chosen and chosen[hit_id] != match[0]["choice"]:
            reasons.append(
                f"hit {hit_id}: review.txt says {chosen[hit_id]} "
                f"but run.json says {match[0]['choice']}"
            )
    return reasons


def gate_reasons(
    run: Path, shape: str, video_sha: str, decision_lines: list[str], review: Path
) -> list[str]:
    """Why the privacy scan does not clear this encode (empty when it does)."""
    folders = shapes.paths(run, shape)
    leaks_path = folders["review"] / "leaks.json"
    video = folders["encode"] / "web.mp4"
    again = f"run frame_scan.py scan --run <run> --shape {shape}"
    try:
        data = _load(leaks_path)
        hits = data["hits"]
        ids = [h["id"] for h in hits]
        scanned = data["scanned"]
        mtime = leaks_path.stat().st_mtime_ns
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return [f"leaks.json is missing or unreadable ({exc!r}); {again}"]
    reasons: list[str] = []
    if data.get("schema_version") != SCHEMA_VERSION or data.get("engine") != ENGINE:
        reasons.append(f"leaks.json has an unknown engine or schema; {again}")
    if data.get("encode_sha256") != video_sha:
        reasons.append(f"leaks.json names another encode; {again}")
    if mtime < video.stat().st_mtime_ns:
        reasons.append(f"leaks.json is older than the encode; {again}")
    try:
        if scanned.get("frames") != expected_frames(run, shape):
            reasons.append(
                f"the scan covers other frames than this encode needs; {again}"
            )
        if scanned.get("assets") != comp_rasters(run, shape):
            reasons.append(f"composition images changed since the scan; {again}")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        reasons.append(f"cannot recompute what the scan must cover ({exc!r})")
    if review.stat().st_mtime_ns <= mtime:  # the parameter, not the module
        reasons.append(
            "review.txt is not newer than leaks.json (decide after the scan)"
        )
    decided: dict[str, list[str]] = {i: [] for i in ids}
    for line in decision_lines:
        parts = line.split()
        if len(parts) != 2 or parts[1] not in CHOICES:
            reasons.append(
                f"malformed leak_decision {line!r}: "
                "use '<hit id> accept|mask|recapture'"
            )
        elif parts[0] not in decided:
            reasons.append(f"leak_decision names an unknown hit: {parts[0]}")
        else:
            decided[parts[0]].append(parts[1])
    chosen = {i: c[0] for i, c in decided.items() if len(c) == 1}
    if hits:
        reasons += _run_json_reasons(run, shape, video_sha, hits, chosen)
    for hit_id, choices in decided.items():
        if not choices:
            reasons.append(
                f"an undecided leak hit: {hit_id} needs a leak_decision line"
            )
        elif len(choices) > 1:
            reasons.append(
                f"hit {hit_id} has {len(choices)} leak_decision lines, need exactly one"
            )
        elif choices[0] != "accept":
            reasons.append(
                f"hit {hit_id} is marked {choices[0]}: apply it, rebuild from "
                "compose, encode, "
                "run review.py frames and frame_scan.py scan, then review again"
            )
    return reasons


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    command = sub.add_parser("scan")
    command.add_argument("--run", type=abs_dir, required=True)
    command.add_argument("--shape", choices=shapes.CHOICES, default="16:9")
    decision = sub.add_parser("decide")
    decision.add_argument("--run", type=abs_dir, required=True)
    decision.add_argument("--shape", choices=shapes.CHOICES, default="16:9")
    decision.add_argument("--hit", action="append", required=True)
    decision.add_argument("--choice", choices=CHOICES, required=True)
    args = parser.parse_args(argv)
    if args.command == "decide":
        return decide(args.run, args.shape, args.hit, args.choice)
    return scan(args.run, args.shape)


if __name__ == "__main__":
    sys.exit(main())
