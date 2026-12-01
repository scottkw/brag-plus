#!/usr/bin/env python3
"""Frame review for the final encode: extract frames, then gate on review.txt.

  review.py frames --run RUN [--shape S]
                               dense frames around every beat, contact sheets,
                               required.txt, blank.json (all from <encode>/web.mp4)
  review.py gate --run RUN [--shape S]
                               pass only when the encode is the one encode.py verified,
                               required.txt is what timing.json and encode.json
                               demand, review.txt is fresh, names the exact encode,
                               lists every image as viewed, acknowledges every blank
                               frame and says PASS; 9:16 and 1:1 also need `crop: ok`
                               (every beat re-laid-out for the shape, nothing cut at an
                               edge). It also needs frame_scan.py's leaks.json bound to
                               this encode (scanned after `frames`, before review.txt)
                               and one `leak_decision: <hit id> accept` line per hit;
                               mask or recapture means rebuild and scan again.
                               --shape defaults to 16:9: encode/ and review/.

Exit codes: 0 ok, 1 gate refusal (every reason on stderr), 2 usage, 3 missing input.
Standard library only; needs ffmpeg on PATH.
"""

import argparse
import hashlib
import importlib.util
import json
import math
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from types import ModuleType
from typing import Any

SCHEMA_VERSION = 1
FPS = 30
BEFORE_CUE = 0.2  # frames this long before a cue starts and before it ends
AFTER_CUE = 0.3  # and this long after it starts
AROUND_SCENE = 0.2  # frames on both sides of every scene boundary
TAIL = 0.1  # the last frame looked at is this far from the end
SHEET_FPS = 2
SHEET_COLUMNS = 6
SHEET_MAX_TILES = 60
SHEET_THUMB_WIDTH = 320
# A frame whose luma range (YMAX - YMIN) is below this is flagged blank. Calibrated on
# the Tidy fixture (02-06 SUMMARY): the sparsest real frame had a range far above it.
BLANK_RANGE = 10
CHECKLIST = ("dialogs: ok", "leaks: ok", "blank: ok", "story: ok")
CROP_LINE = "crop: ok"  # required for every shape except 16:9
KEYS = (
    "encode_sha256",
    "viewed",
    "dialogs",
    "leaks",
    "blank",
    "blank_ack",
    "leak_decision",
    "story",
    "crop",
    "verdict",
)
IMAGE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*\.png")
FFMPEG = ["ffmpeg", "-nostdin", "-hide_banner", "-v", "error", "-y"]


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


def write_json(path: Path, data: object) -> None:
    text = json.dumps(data, indent=2, sort_keys=True) + "\n"
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(text)
    os.chmod(tmp, 0o644)  # mkstemp makes 0600; deliverables must be readable
    os.replace(tmp, path)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def frame_indices(
    timing: dict[str, Any], poster_at: float, duration: float
) -> list[int]:
    """Whole-frame indices to look at, sorted and deduplicated.

    Per cue: start - 0.2 (when >= 0), start + 0.3, the midpoint, end - 0.2. At every
    scene boundary: plus and minus 0.2 (dropped when outside the video). Plus 0.0, the
    poster time and duration - 0.1. A cue point outside the video is a timing bug.
    """
    last = math.floor(duration * FPS) - 1
    strict: list[float] = [0.0, poster_at, duration - TAIL]
    loose: list[float] = []
    for cue in timing["cues"]:
        start, end = cue["start"], cue["end"]
        if start - BEFORE_CUE >= 0:
            strict.append(start - BEFORE_CUE)
        strict += [start + AFTER_CUE, (start + end) / 2, end - BEFORE_CUE]
    for scene in timing["scenes"]:
        for edge in (scene["start"], scene["end"]):
            loose += [edge - AROUND_SCENE, edge + AROUND_SCENE]
    picked = {round(t * FPS) for t in strict}
    if bad := [i for i in picked if not 0 <= i <= last]:
        raise ValueError(f"frame(s) {sorted(bad)} fall outside the encode (0..{last})")
    picked |= {i for i in (round(t * FPS) for t in loose) if 0 <= i <= last}
    return sorted(picked)


def frame_name(index: int) -> str:
    return f"f-{round(index / FPS * 1000):06d}.png"


def required_names(timing: dict[str, Any], encode: dict[str, Any]) -> list[str]:
    """Every image the review must look at: contact sheets first, then the beat frames.

    One code path for `frames` (which writes required.txt) and `gate` (which recomputes
    it), so a hand-shortened required.txt cannot drop frames from the review.
    """
    duration = encode["duration"]
    sheets = [f"sheet-{k}.png" for k in range(1, len(sheet_plan(duration)) + 1)]
    indices = frame_indices(timing, encode["poster_at"], duration)
    return sheets + [frame_name(i) for i in indices]


def sheet_plan(duration: float) -> list[tuple[float, float]]:
    """(start, length) in seconds for each contact sheet of at most 60 tiles."""
    span = SHEET_MAX_TILES / SHEET_FPS
    count = math.ceil(duration * SHEET_FPS / SHEET_MAX_TILES)
    return [(k * span, min(span, duration - k * span)) for k in range(count)]


def luma_range(png: Path) -> tuple[int, int]:
    out = subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-hide_banner",
            "-v",
            "error",
            "-i",
            str(png),
            "-vf",
            "signalstats,metadata=mode=print:file=-",
            "-f",
            "null",
            "-",
        ],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    ymin = re.search(r"lavfi\.signalstats\.YMIN=(\d+)", out)
    ymax = re.search(r"lavfi\.signalstats\.YMAX=(\d+)", out)
    if ymin is None or ymax is None:
        raise ValueError(f"no signalstats output for {png.name}")
    return int(ymin.group(1)), int(ymax.group(1))


def frames(run: Path, shape: str = "16:9") -> int:
    folders = shapes.paths(run, shape)
    video = folders["encode"] / "web.mp4"
    timing = json.loads((run / "timing.json").read_text(encoding="utf-8"))
    encode = json.loads((folders["encode"] / "encode.json").read_text(encoding="utf-8"))
    duration = encode["duration"]
    out_dir = folders["review"]
    frame_dir = out_dir / "frames"
    frame_dir.mkdir(parents=True, exist_ok=True)
    for old in [*frame_dir.glob("*.png"), *out_dir.glob("sheet*.png")]:
        old.unlink()
    names: list[str] = []
    blank: dict[str, Any] = {}
    for index in frame_indices(timing, encode["poster_at"], duration):
        name = frame_name(index)
        # -ss after -i decodes to the exact frame of the final encode; half a frame
        # early so float rounding never skips the wanted frame.
        seek = max(0.0, (index - 0.5) / FPS)
        subprocess.run(
            [
                *FFMPEG,
                "-i",
                str(video),
                "-ss",
                f"{seek:.4f}",
                "-frames:v",
                "1",
                str(frame_dir / name),
            ],
            check=True,
        )
        ymin, ymax = luma_range(frame_dir / name)
        blank[name] = {
            "ymin": ymin,
            "ymax": ymax,
            "range": ymax - ymin,
            "blank": ymax - ymin < BLANK_RANGE,
        }
        names.append(name)
    sheets: list[str] = []
    for k, (start, length) in enumerate(sheet_plan(duration), start=1):
        rows = math.ceil(math.ceil(length * SHEET_FPS) / SHEET_COLUMNS)
        sheets.append(f"sheet-{k}.png")
        subprocess.run(
            [
                *FFMPEG,
                "-ss",
                f"{start:.3f}",
                "-t",
                f"{length:.3f}",
                "-i",
                str(video),
                "-vf",
                f"fps={SHEET_FPS},scale={SHEET_THUMB_WIDTH}:-1,"
                f"tile={SHEET_COLUMNS}x{rows}",
                "-frames:v",
                "1",
                str(out_dir / sheets[-1]),
            ],
            check=True,
        )
    required = required_names(timing, encode)
    if required != [*sheets, *names]:
        raise ValueError("required.txt would differ from the extracted images")
    (out_dir / "required.txt").write_text(
        "".join(f"{n}\n" for n in required), encoding="utf-8"
    )
    write_json(
        out_dir / "blank.json",
        {"schema_version": SCHEMA_VERSION, "threshold": BLANK_RANGE, "frames": blank},
    )
    flagged = sorted(n for n, v in blank.items() if v["blank"])
    print(
        f"review: {len(names)} frames and {len(sheets)} contact sheet(s) in {out_dir}"
        + (f"; flagged blank: {', '.join(flagged)}" if flagged else "")
    )
    return 0


def image_path(review_dir: Path, name: str) -> Path:
    """Frames live in review/frames/, contact sheets in review/."""
    framed = review_dir / "frames" / name
    return framed if framed.is_file() else review_dir / name


def bound_reasons(
    run: Path, video: Path, video_sha: str, shape: str = "16:9"
) -> tuple[list[str], list[str]]:
    """Reasons the encode, timing and blank.json do not bind to the file, and the
    required.txt content that the encode and timing demand (empty on failure)."""
    folders = shapes.paths(run, shape)
    review_dir = folders["review"]
    reasons: list[str] = []
    try:
        encode = json.loads(
            (folders["encode"] / "encode.json").read_text(encoding="utf-8")
        )
        shipped = encode["sha256"]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return [
            f"{folders['encode'].name}/encode.json is missing or unreadable "
            f"({exc!r}); run encode.py"
        ], []
    if shipped != video_sha:
        reasons.append("web.mp4 differs from the file encode.py verified (encode.json)")
    try:
        timing = json.loads((run / "timing.json").read_text(encoding="utf-8"))
        expected = required_names(timing, encode)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        reasons.append(f"cannot recompute required.txt from timing.json ({exc!r})")
        return reasons, []
    if (run / "timing.json").stat().st_mtime_ns > video.stat().st_mtime_ns:
        reasons.append("timing.json is newer than the encode (render and encode again)")
    blank_json = review_dir / "blank.json"
    try:
        blank = json.loads(blank_json.read_text(encoding="utf-8"))["frames"]
        frames_only = sorted(n for n in expected if n.startswith("f-"))
        if sorted(blank) != frames_only:
            reasons.append("blank.json does not list exactly the required frames")
        if blank_json.stat().st_mtime_ns < video.stat().st_mtime_ns:
            reasons.append("blank.json is older than the encode (run review.py frames)")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        reasons.append(f"blank.json is missing or unreadable ({exc!r})")
    return reasons, expected


def gate_reasons(run: Path, shape: str = "16:9") -> list[str]:
    folders = shapes.paths(run, shape)
    review_dir = folders["review"]
    review = review_dir / "review.txt"
    video = folders["encode"] / "web.mp4"
    required_file = review_dir / "required.txt"
    if review.is_symlink():
        return [f"{review} is a symlink"]
    if not review.is_file():
        return [f"{review} is missing"]
    video_sha = sha256_file(video)
    reasons, expected = bound_reasons(run, video, video_sha, shape)
    encode_mtime = video.stat().st_mtime_ns
    if review.stat().st_mtime_ns <= encode_mtime:
        reasons.append("review.txt is not newer than the encode")
    values: dict[str, list[str]] = {k: [] for k in KEYS}
    for raw in review.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        key, sep, value = line.partition(":")
        if not sep or key not in values:
            reasons.append(f"unknown line in review.txt: {line!r}")
            continue
        values[key].append(value.strip())
    if values["encode_sha256"] != [video_sha]:
        reasons.append("encode_sha256 is missing or names a different encode")
    required: list[str] = []
    if required_file.is_file():
        required = required_file.read_text(encoding="utf-8").split()
        if required_file.stat().st_mtime_ns < encode_mtime:
            reasons.append(
                "required.txt is older than the encode (run review.py frames again)"
            )
        if review.stat().st_mtime_ns <= required_file.stat().st_mtime_ns:
            reasons.append("review.txt is not newer than required.txt")
        if expected and required != expected:
            reasons.append(
                "required.txt differs from the images this encode needs "
                "(run review.py frames again; never edit required.txt)"
            )
    if not required:
        reasons.append("required.txt is missing or empty (run review.py frames)")
    for name in required:
        if not IMAGE_NAME.fullmatch(name):
            reasons.append(f"required.txt names an invalid image: {name!r}")
        elif not image_path(review_dir, name).is_file():
            reasons.append(f"required image does not exist: {name}")
        if name not in values["viewed"]:
            reasons.append(f"not viewed: {name}")
    for item in (*CHECKLIST, *(() if shape == "16:9" else (CROP_LINE,))):
        key = item.split(":")[0]
        if values[key] != ["ok"]:
            reasons.append(f"checklist line '{item}' is missing or has another value")
    reasons += unacknowledged_blanks(review_dir, values["blank_ack"], review)
    # Loaded here, not at import: frame_scan.py loads this module, so a top-level load
    # in both directions would recurse.
    spec = importlib.util.spec_from_file_location(
        "brag_frame_scan", Path(__file__).resolve().parent / "frame_scan.py"
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load frame_scan.py next to this script")
    scanner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(scanner)
    reasons += scanner.gate_reasons(
        run, shape, video_sha, values["leak_decision"], review
    )
    if values["verdict"] != ["PASS"]:
        reasons.append(f"verdict is not PASS: {values['verdict']}")
    return reasons


def unacknowledged_blanks(
    review_dir: Path, acked: list[str], review: Path
) -> list[str]:
    """Each frame blank.json flags needs its own `blank_ack: <name>` line."""
    try:
        frames = json.loads((review_dir / "blank.json").read_text(encoding="utf-8"))[
            "frames"
        ]
        flagged = sorted(n for n, v in frames.items() if v["blank"])
    except (OSError, ValueError, KeyError, TypeError):
        return []  # bound_reasons already named the unreadable blank.json
    if review.stat().st_mtime_ns <= (review_dir / "blank.json").stat().st_mtime_ns:
        return ["review.txt is not newer than blank.json"]
    return [
        f"blank frame not acknowledged: {n} (look at it; if it is a brief transition "
        f"you accept, add 'blank_ack: {n}', otherwise fix it and review again)"
        for n in flagged
        if n not in acked
    ]


def gate(run: Path, shape: str = "16:9") -> int:
    web = shapes.paths(run, shape)["encode"] / "web.mp4"
    if not web.is_file():
        print(f"review: missing {web}", file=sys.stderr)
        return 3
    reasons = gate_reasons(run, shape)
    if reasons:
        print("\n".join(f"review gate: {r}" for r in reasons), file=sys.stderr)
        return 1
    print("review gate: PASS")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("frames", "gate"):
        command = sub.add_parser(name)
        command.add_argument("--run", type=abs_dir, required=True)
        command.add_argument("--shape", choices=shapes.CHOICES, default="16:9")
    args = parser.parse_args(argv)
    try:
        if args.command == "frames":
            return frames(args.run, args.shape)
        return gate(args.run, args.shape)
    except FileNotFoundError as exc:
        print(f"review: {exc}", file=sys.stderr)
        return 3
    except ValueError as exc:  # a cue frame outside the encode: a timing bug
        print(f"review: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
