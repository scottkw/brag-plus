#!/usr/bin/env python3
"""VM takes: the take ledger, review frames, the verdict, the budget, the report.

  vm_takes.py new --run RUN
      Start the next take: append a "started" ledger line, create RUN/vm/takes/NN, print
      its absolute path. Exit 4 when the take budget (3) is spent: ask the user.
  vm_takes.py extend --run RUN --budget N --reason-file FILE
      Raise the take budget to N (4 to 8) with the user's reason read from a file.
      extend must never be pre-approved: a take past the budget is the user's decision.
  vm_takes.py frames --run RUN --take N [--inset PX]
      Review frames for take N into its review/ folder: 2 fps frames at 900 and 390 px,
      contact sheets, every frame from 0.5 s before to 1.5 s after each logged key_down,
      down and drag event, one uncropped frame, a blank count, and required.txt, the
      files Claude must look at before writing verdict.txt.
  vm_takes.py verdict --run RUN --take N
      Record take N's final status from verdict.txt (written by Claude after looking at
      the frames) and the recorder and session records. Exit 0 pass, 1 fail or aborted.
  vm_takes.py report --run RUN [--json]
      The true take count from the ledger (every started take counts, aborted ones
      included) and the accepted take as "take N of M". Exit 3 when no take passed.
  vm_takes.py accepted --run RUN
      Print the accepted take's folder (the newest pass). Exit 3 when none.

The ledger RUN/vm/takes.jsonl is append-only and written only here; the report is
derived from it alone. Ledger lines with unknown keys or statuses stop every command
(exit 1); nothing is repaired. Library: accepted_take(run) -> Path, read_take_json,
crop_rect.

Exit codes: 0 ok, 1 failure (reasons on stderr), 2 usage, 3 missing input or no accepted
take, 4 take budget spent. Standard library only; needs ffmpeg and ffprobe on PATH.
"""

import argparse
import json
import math
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

INITIAL_BUDGET = 3
MAX_BUDGET = 8
REASON_MAX = 120
STATUSES = ("started", "pass", "fail", "aborted")
TAKE_KEYS = ("kind", "take", "status", "at", "reasons")
EXTEND_KEYS = ("kind", "budget", "at", "reason")
BLANK_YMAX = 40  # a 2 fps frame whose luma maximum is under this is blank
DENSE_BEFORE, DENSE_AFTER = 0.5, 1.5
DENSE_EVENTS = ("key_down", "down", "drag")
FFMPEG = ["ffmpeg", "-nostdin", "-hide_banner", "-v", "error"]
NUMBER_KEYS = (
    ("output_px", "w"),
    ("output_px", "h"),
    ("display_pt", "w"),
    ("display_pt", "h"),
    ("scale",),
    ("titlebar_px",),
    ("first_frame_wall",),
)


class Stop(Exception):
    """End the run with an exit code; the message goes to stderr."""

    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class Geometry:
    """take.json, validated: output size, content size (points x scale), title bar."""

    out_w: int
    out_h: int
    w: int
    h: int
    tb: int
    scale: float
    first_wall: float


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def take_dir(run: Path, number: int) -> Path:
    return run / "vm" / "takes" / f"{number:02d}"


def is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def is_number(value: object) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


# ledger


def ledger_path(run: Path) -> Path:
    return run / "vm" / "takes.jsonl"


def check_entry(obj: object, where: str) -> dict[str, Any]:
    if not isinstance(obj, dict):
        raise Stop(1, f"{where}: must be an object")
    kind = obj.get("kind")
    keys = {"take": TAKE_KEYS, "extend": EXTEND_KEYS}.get(str(kind))
    if keys is None or set(obj) != set(keys):
        raise Stop(1, f"{where}: unknown kind or keys {sorted(obj)} (no repair; stop)")
    if not isinstance(obj["at"], str):
        raise Stop(1, f"{where}: at must be a string")
    if kind == "take":
        if not is_int(obj["take"]) or obj["take"] < 1:
            raise Stop(1, f"{where}: take must be an integer >= 1")
        if obj["status"] not in STATUSES:
            raise Stop(
                1, f"{where}: unknown status {obj['status']!r} (no repair; stop)"
            )
        if obj["reasons"] is not None and not isinstance(obj["reasons"], str):
            raise Stop(1, f"{where}: reasons must be a string or null")
    elif not is_int(obj["budget"]) or not isinstance(obj["reason"], str):
        raise Stop(1, f"{where}: budget must be an integer and reason a string")
    return obj


def check_sequence(entries: list[dict[str, Any]]) -> None:
    started: set[int] = set()
    judged: set[int] = set()
    budget = INITIAL_BUDGET
    for index, entry in enumerate(entries, 1):
        where = f"takes.jsonl line {index}"
        if entry["kind"] == "extend":
            if not budget < entry["budget"] <= MAX_BUDGET:
                raise Stop(
                    1, f"{where}: budget {entry['budget']} is not above {budget}"
                )
            budget = entry["budget"]
        elif entry["status"] == "started":
            if entry["take"] != len(started) + 1:
                raise Stop(1, f"{where}: take {entry['take']} started out of order")
            started.add(entry["take"])
        elif entry["take"] not in started or entry["take"] in judged:
            raise Stop(
                1, f"{where}: take {entry['take']} has no open start (no repair; stop)"
            )
        else:
            judged.add(entry["take"])


def read_ledger(run: Path) -> list[dict[str, Any]]:
    path = ledger_path(run)
    if not path.is_file():
        return []
    entries = []
    for index, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        where = f"takes.jsonl line {index}"
        try:
            entries.append(check_entry(json.loads(line), where))
        except ValueError:
            raise Stop(1, f"{where}: not JSON (no repair; stop)") from None
    check_sequence(entries)
    return entries


def append_entry(run: Path, entry: dict[str, Any]) -> None:
    path = ledger_path(run)
    path.parent.mkdir(parents=True, exist_ok=True)
    # shortcut: no file lock, one agent writes the ledger; lock if takes run in parallel
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, sort_keys=True) + "\n")


def summarize(run: Path) -> dict[str, Any]:
    budget = INITIAL_BUDGET
    takes: dict[int, dict[str, Any]] = {}
    for entry in read_ledger(run):
        if entry["kind"] == "extend":
            budget = entry["budget"]
            continue
        number = entry["take"]
        if entry["status"] == "started":
            takes[number] = {"take": number, "status": "started", "reasons": None}
        else:
            takes[number].update(status=entry["status"], reasons=entry["reasons"])
    passes = [n for n, t in takes.items() if t["status"] == "pass"]
    return {
        "recorded": len(takes),
        "budget": budget,
        "accepted": max(passes) if passes else None,  # newest pass wins
        "takes": [takes[n] for n in sorted(takes)],
    }


def accepted_take(run: Path) -> Path:
    """The newest passed take's folder; Stop(3) when no take passed."""
    number = summarize(run)["accepted"]
    if number is None:
        raise Stop(3, "no accepted take: no take has a recorded pass in vm/takes.jsonl")
    return take_dir(run, number)


# take.json and the crop shared by frames and normalize


def read_take_json(directory: Path) -> Geometry:
    path = directory / "take.json"
    if not path.is_file():
        raise Stop(3, "missing take.json")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        raise Stop(1, "take.json is not JSON") from None
    if not isinstance(data, dict) or data.get("status") != "ok":
        status = data.get("status") if isinstance(data, dict) else None
        raise Stop(1, f"take.json status is {status!r}, not 'ok'")
    values: dict[tuple[str, ...], float] = {}
    for keys in NUMBER_KEYS:
        value: Any = data
        for key in keys:
            value = value.get(key) if isinstance(value, dict) else None
        if not is_number(value):
            raise Stop(1, f"take.json: {'.'.join(keys)} must be a number")
        values[keys] = value
    scale = values[("scale",)]
    geo = Geometry(
        out_w=int(values[("output_px", "w")]),
        out_h=int(values[("output_px", "h")]),
        w=math.floor(values[("display_pt", "w")] * scale + 1e-6),
        h=math.floor(values[("display_pt", "h")] * scale + 1e-6),
        tb=int(values[("titlebar_px",)]),
        scale=scale,
        first_wall=values[("first_frame_wall",)],
    )
    if scale <= 0 or geo.tb < 0 or geo.w <= 0 or geo.h <= 0:
        raise Stop(
            1, "take.json: scale, titlebar_px and the display size must be positive"
        )
    if geo.w > geo.out_w or geo.tb + geo.h > geo.out_h:
        raise Stop(1, "take.json: the content area does not fit inside output_px")
    # The display fills the window's width; a scale short of it would crop the footage.
    if geo.out_w - geo.w > 1:
        pts = int(values[("display_pt", "w")])
        raise Stop(
            1,
            f"take.json: scale {scale} x {pts} pt is {geo.w} px,"
            f" not the window's {geo.out_w} px width",
        )
    return geo


def crop_rect(geo: Geometry, inset: int) -> tuple[int, int, int, int]:
    """(x, y, w, h) in take.mov pixels: the content under the title bar, and with an
    even inset on every side a 16:9 box centred vertically (corners stay out)."""
    if inset < 0 or inset % 2 or inset * 4 > geo.w:
        raise Stop(
            2,
            f"--inset {inset} must be even, not negative, at most a quarter of {geo.w}",
        )
    if inset == 0:
        return (0, geo.tb, geo.w, geo.h)
    cw = geo.w - 2 * inset
    ch = cw * 9 // 16 // 2 * 2
    if ch > geo.h:
        raise Stop(
            2,
            f"--inset {inset} leaves a {cw}x{ch} box taller than the {geo.h} px "
            "content",
        )
    return (inset, geo.tb + (geo.h - ch) // 2, cw, ch)


def probe_mov(path: Path) -> tuple[int, int, float]:
    proc = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0"]
        + ["-show_entries", "stream=width,height", "-show_entries", "format=duration"]
        + ["-of", "json", str(path)],
        capture_output=True,
        text=True,
    )
    try:
        data = json.loads(proc.stdout)
        stream = data["streams"][0]
        return (
            int(stream["width"]),
            int(stream["height"]),
            float(data["format"]["duration"]),
        )
    except (ValueError, KeyError, IndexError):
        raise Stop(
            1, f"ffprobe cannot read {path}: {proc.stderr.strip()[-200:]}"
        ) from None


def read_events(path: Path) -> list[dict[str, Any]]:
    """input.jsonl, validated: one object per line, a string ev and a numeric wall."""
    events: list[dict[str, Any]] = []
    if not path.is_file():
        return events
    for index, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except ValueError:
            raise Stop(1, f"{path.name} line {index}: not JSON") from None
        if not isinstance(event, dict) or not isinstance(event.get("ev"), str):
            raise Stop(1, f"{path.name} line {index}: needs a string ev")
        if not is_number(event.get("wall")):
            raise Stop(1, f"{path.name} line {index}: needs a numeric wall")
        events.append(event)
    return events


# commands


def run_ffmpeg(args: list[str]) -> str:
    proc = subprocess.run(FFMPEG + args, capture_output=True, text=True)
    if proc.returncode != 0:
        raise Stop(1, f"ffmpeg failed: {proc.stderr.strip()[-300:]}")
    return proc.stdout


def cmd_new(run: Path) -> int:
    summary = summarize(run)
    if summary["recorded"] >= summary["budget"]:
        raise Stop(
            4,
            f"take budget of {summary['budget']} is spent ({summary['recorded']} "
            "takes recorded): ask the user whether to allow another take; never "
            "extend without them",
        )
    number = summary["recorded"] + 1
    directory = take_dir(run, number)
    try:
        directory.mkdir(parents=True)
    except FileExistsError:
        raise Stop(
            1, f"{directory} exists but the ledger has no such take: stop"
        ) from None
    append_entry(
        run,
        {
            "kind": "take",
            "take": number,
            "status": "started",
            "at": now(),
            "reasons": None,
        },
    )
    print(directory)
    return 0


def cmd_extend(run: Path, budget: int, reason_file: Path) -> int:
    current = summarize(run)["budget"]
    if not current < budget <= MAX_BUDGET:
        raise Stop(
            2,
            f"--budget must be above {current} and at most {MAX_BUDGET}, got {budget}",
        )
    try:
        reason = " ".join(reason_file.read_text(encoding="utf-8").split())
    except (OSError, UnicodeDecodeError):
        raise Stop(
            2, f"extend needs the user's reason in a readable file: {reason_file}"
        ) from None
    if not reason:
        raise Stop(2, "extend needs the user's reason: the reason file is empty")
    append_entry(
        run,
        {
            "kind": "extend",
            "budget": budget,
            "at": now(),
            "reason": reason[:REASON_MAX],
        },
    )
    print(f"take budget is now {budget}")
    return 0


def dense_windows(
    events: list[dict[str, Any]], first_wall: float
) -> list[tuple[float, float]]:
    spans = sorted(
        (max(0.0, t - DENSE_BEFORE), t + DENSE_AFTER)
        for t in (e["wall"] - first_wall for e in events if e["ev"] in DENSE_EVENTS)
        if t + DENSE_AFTER > 0
    )
    merged: list[tuple[float, float]] = []
    for start, end in spans:
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def cmd_frames(run: Path, number: int, inset: int) -> int:
    directory = take_dir(run, number)
    mov = directory / "take.mov"
    if not mov.is_file() or mov.stat().st_size == 0:
        raise Stop(3, f"missing {mov}")
    geo = read_take_json(directory)
    width, height, duration = probe_mov(mov)
    if (width, height) != (geo.out_w, geo.out_h):
        raise Stop(
            1, f"take.mov is {width}x{height}, take.json says {geo.out_w}x{geo.out_h}"
        )
    x, y, w, h = crop_rect(geo, inset)
    crop = f"crop={w}:{h}:{x}:{y}"
    review = directory / "review"
    shutil.rmtree(review, ignore_errors=True)
    for sub in ("900", "390", "dense"):
        (review / sub).mkdir(parents=True)
    middle = f"{duration / 2:.3f}"
    run_ffmpeg(
        ["-ss", middle, "-i", str(mov), "-frames:v", "1", str(review / "full.png")]
    )
    for px in (900, 390):
        run_ffmpeg(
            ["-i", str(mov), "-vf", f"{crop},fps=2,scale={px}:-2:flags=lanczos"]
            + [str(review / str(px) / "f_%04d.png")]
        )
    run_ffmpeg(
        ["-i", str(mov), "-vf", f"{crop},fps=2,scale=480:-2:flags=lanczos,tile=4x3"]
        + [str(review / "contact_%02d.png")]
    )
    windows = dense_windows(read_events(directory / "input.jsonl"), geo.first_wall)
    for index, (start, end) in enumerate(windows, 1):
        run_ffmpeg(
            ["-ss", f"{start:.3f}", "-t", f"{end - start:.3f}", "-i", str(mov)]
            + ["-vf", f"{crop},scale=900:-2:flags=lanczos"]
            + ["-fps_mode", "passthrough", "-enc_time_base", "demux"]
            + [str(review / "dense" / f"w{index}_%04d.png")]
        )
    ymax = run_ffmpeg(
        [
            "-i",
            str(mov),
            "-vf",
            f"{crop},fps=2,signalstats,metadata=print:key=lavfi.signalstats.YMAX:file=-",
        ]
        + ["-f", "null", "-"]
    )
    blank = sum(
        1 for m in re.finditer(r"YMAX=(\d+)", ymax) if int(m.group(1)) < BLANK_YMAX
    )

    def pngs(sub: str) -> list[str]:
        return sorted(
            p.relative_to(review).as_posix() for p in (review / sub).glob("*.png")
        )

    top = sorted(p.name for p in review.glob("*.png"))
    summary = [
        f"video: {width}x{height} {duration:.3f}s",
        f"frames_900: {len(pngs('900'))}",
        f"frames_390: {len(pngs('390'))}",
        f"dense_windows: {len(windows)}",
        f"dense_frames: {len(pngs('dense'))}",
        f"blank_frames: {blank}",
    ]
    (review / "frames.txt").write_text("\n".join(summary) + "\n", encoding="utf-8")
    # required.txt is written last: verdict.txt must be newer than it.
    required = top + pngs("900") + pngs("dense")
    (review / "required.txt").write_text("\n".join(required) + "\n", encoding="utf-8")
    print("\n".join(summary))
    if blank:
        print(
            f"warning: {blank} blank frames; the verdict cannot pass", file=sys.stderr
        )
    return 0


def parse_pairs(path: Path, separator: str) -> dict[str, str]:
    pairs: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        key, found, value = line.partition(separator)
        if found:
            pairs[key.strip().lower()] = value.strip()
    return pairs


def record_final(run: Path, number: int, status: str, reasons: str | None) -> int:
    append_entry(
        run,
        {
            "kind": "take",
            "take": number,
            "status": status,
            "at": now(),
            "reasons": reasons,
        },
    )
    label = f"take {number} recorded as {status}"
    print(label if reasons is None else f"{label}: {reasons}")
    return 0 if status == "pass" else 1


def recorder_problem(directory: Path) -> str | None:
    try:
        read_take_json(directory)
    except Stop as stop:
        return str(stop)
    return None


def cmd_verdict(run: Path, number: int) -> int:
    summary = summarize(run)
    entry = next((t for t in summary["takes"] if t["take"] == number), None)
    if entry is None:
        raise Stop(3, f"take {number} was never started in the ledger")
    if entry["status"] != "started":
        raise Stop(
            2,
            f"take {number} already has a final status ({entry['status']}): a "
            "take is judged once",
        )
    directory = take_dir(run, number)
    verdict_file, session_file = directory / "verdict.txt", directory / "session.txt"
    for needed in (verdict_file, session_file):
        if not needed.is_file():
            raise Stop(3, f"missing {needed}")
    required = directory / "review" / "required.txt"
    if required.is_file():
        if verdict_file.stat().st_mtime < required.stat().st_mtime:
            return record_final(
                run, number, "fail", "verdict written before the frames"
            )
    elif (directory / "take.mov").exists():
        raise Stop(
            3, f"no review frames for take {number}: run vm_takes.py frames first"
        )
    said = parse_pairs(verdict_file, ":")
    match = re.fullmatch(r"(\d+) of (\d+)", said.get("take", ""))
    if match is None or (int(match.group(1)), int(match.group(2))) != (
        number,
        summary["budget"],
    ):
        raise Stop(
            1,
            f"verdict.txt must say 'take: {number} of {summary['budget']}'; fix it",
        )
    if said.get("verdict") not in ("pass", "fail"):
        raise Stop(
            1, "verdict.txt must say 'verdict: pass' or 'verdict: fail'; fix the file"
        )
    session = parse_pairs(session_file, "=")
    code = session.get("scene-exit", "")
    if not re.fullmatch(r"-?\d+", code) or session.get("clone-deleted") not in (
        "yes",
        "no",
    ):
        raise Stop(1, "session.txt needs scene-exit=<int> and clone-deleted=yes|no")
    if int(code) != 0:
        guard = session.get("guard") or "no guard text"
        return record_final(run, number, "aborted", f"scene exited {code}: {guard}")
    if session["clone-deleted"] == "no":
        print(
            "clone-deleted=no: check for a leftover VM clone first (RULE 0)",
            file=sys.stderr,
        )
        return record_final(run, number, "aborted", "the clone was not deleted")
    # session.sh exits 5 on a golden change but scene-exit stays 0: gate the pair.
    before, after = session.get("golden-sha-before"), session.get("golden-sha-after")
    if not before or before != after:
        return record_final(
            run, number, "aborted", "the golden's config changed during the take"
        )
    problem = recorder_problem(directory)
    if problem is not None:
        return record_final(
            run, number, "aborted", f"recorder report not ok: {problem}"
        )
    reasons = [said["reasons"]] if said.get("reasons") else []
    failed = said["verdict"] == "fail"
    frames_txt = directory / "review" / "frames.txt"
    if not frames_txt.is_file():
        failed = True
        reasons.append("no review frames")
    blank = (
        int(parse_pairs(frames_txt, ":").get("blank_frames", "0"))
        if frames_txt.is_file()
        else 0
    )
    if blank:
        failed = True
        reasons.append(f"{blank} blank frames")
    for key, ok in (("dialogs", "none"), ("cursor", "ok")):
        if key in said and said[key] != ok:
            failed = True
            reasons.append(f"{key}: {said[key]}")
    if failed:
        return record_final(run, number, "fail", "; ".join(reasons) or "verdict: fail")
    return record_final(run, number, "pass", None)


def cmd_report(run: Path, as_json: bool) -> int:
    summary = summarize(run)
    accepted = summary["accepted"]
    if as_json:
        print(json.dumps(summary, indent=2, sort_keys=True))
        return 0 if accepted else 3
    head = f"takes: {summary['recorded']} recorded, "
    if accepted:
        print(
            f"{head}accepted take {accepted} (take {accepted} of {summary['budget']})"
        )
    else:
        print(f"{head}no accepted take")
    print(
        f"budget: {summary['budget']}"
        + (" (extended)" if summary["budget"] != INITIAL_BUDGET else "")
    )
    for take in summary["takes"]:
        reasons = f": {take['reasons']}" if take["reasons"] else ""
        print(f"take {take['take']}: {take['status']}{reasons}")
    return 0 if accepted else 3


def cmd_accepted(run: Path) -> int:
    print(accepted_take(run))
    return 0


def abs_dir(value: str) -> Path:
    path = Path(value)
    if not path.is_absolute() or not path.is_dir():
        raise argparse.ArgumentTypeError(f"not an absolute existing directory: {value}")
    return path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="VM take ledger, review frames, verdict, report."
    )
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("new", "extend", "frames", "verdict", "report", "accepted"):
        child = sub.add_parser(name)
        child.add_argument("--run", type=abs_dir, required=True)
        if name in ("frames", "verdict"):
            child.add_argument("--take", type=int, required=True)
        if name == "frames":
            child.add_argument("--inset", type=int, default=0)
        if name == "extend":
            child.add_argument("--budget", type=int, required=True)
            child.add_argument("--reason-file", type=Path, required=True)
        if name == "report":
            child.add_argument("--json", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "new":
            return cmd_new(args.run)
        if args.command == "extend":
            return cmd_extend(args.run, args.budget, args.reason_file)
        if args.command == "frames":
            return cmd_frames(args.run, args.take, args.inset)
        if args.command == "verdict":
            return cmd_verdict(args.run, args.take)
        if args.command == "report":
            return cmd_report(args.run, args.json)
        return cmd_accepted(args.run)
    except Stop as stop:
        print(f"vm_takes: {stop}", file=sys.stderr)
        return stop.code


if __name__ == "__main__":
    sys.exit(main())
