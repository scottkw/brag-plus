#!/usr/bin/env python3
"""VM footage: the accepted variable-frame-rate take becomes exact 30 fps footage.

  vm_footage.py normalize --run RUN --trim-in S --trim-out S
                          [--head S] [--tail S] [--inset PX]
      Work only on the ledger's accepted take (vm_takes.py). Crop the title bar using
      take.json, convert the WHOLE take to constant 30 fps before trimming (an input
      seek on a variable-rate take shifts start_time), trim, freeze the first frame for
      --head and the last for --tail, encode H.264 yuv420p bt709, gate the file with
      ffprobe, run the sync gate against the anchor in RUN/vm/vm.json, and write
      RUN/vm/footage.mp4 and RUN/vm/footage.json last.
  vm_footage.py probe --run RUN
      Re-check footage.json against footage.mp4: sha256 and the ffprobe gates.

Every time (trim in and out, head, tail) must be a whole number of frames at 30 fps
(within 1e-6 s); anything else is refused with the nearest valid values, never rounded.
Footage is never retimed or sped up to fit narration: cues move, the footage does not.
The sync gate finds the n-th logged anchor event after the first frame and the first
visible motion after it; the gap must be 0 to 0.3 s inclusive (a constant, not read from
vm.json, which refuses a max_gap key). A failure writes no
footage and means: investigate (RULE 0), never widen the gate.

Exit codes: 0 ok, 1 encode or gate failure, 2 usage or off-grid time, 3 missing input or
no accepted take, 5 sync gate failed. Standard library only; needs ffmpeg and ffprobe.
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

HERE = Path(__file__).resolve().parent
FPS = 30
GRID_TOL = 1e-6  # seconds
MOTION_YAVG = 0.2
MOTION_LOOKBACK = 0.2
ANCHOR_EVENTS = ("down", "up", "drag", "key_down", "move")
# Fixed here, never read from vm.json (Claude writes that file).
MAX_ANCHOR_GAP = 0.3
SCHEMA_VERSION = 1
FOOTAGE_KEYS = (
    "schema_version",
    "take",
    "take_mov_sha256",
    "input_sha256",
    "beats_sha256",
    "footage",
    "footage_sha256",
    "fps",
    "width",
    "height",
    "crop",
    "scale",
    "offset",
    "trim_in",
    "trim_out",
    "head",
    "tail",
    "frames",
    "first_frame_wall",
    "sync",
)


def load_sibling(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(f"brag_{name}", HERE / f"{name}.py")
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {name}.py next to this script")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


takes = load_sibling("vm_takes")
Stop = takes.Stop


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_json(path: Path, data: object) -> None:
    text = json.dumps(data, indent=2, sort_keys=True) + "\n"
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(text)
    os.chmod(tmp, 0o644)
    os.replace(tmp, path)


def seconds_text(value: float) -> str:
    text = f"{value:.6f}".rstrip("0")
    return text + "0" if text.endswith(".") else text


def to_frames(value: float, name: str) -> int:
    """Whole frames at 30 fps for `value` seconds, or Stop(2) with valid times."""
    if not math.isfinite(value):
        raise Stop(2, f"{name} must be a finite number of seconds")
    frames = round(value * FPS)
    if abs(value - frames / FPS) > GRID_TOL:
        low, high = math.floor(value * FPS), math.ceil(value * FPS)
        raise Stop(
            2,
            f"{name} {value} is not a whole number of frames at {FPS} fps; the "
            f"nearest valid values are {seconds_text(low / FPS)} and "
            f"{seconds_text(high / FPS)}",
        )
    return int(frames)


def check_times(
    trim_in: float, trim_out: float, head: float, tail: float
) -> tuple[int, int, int, int]:
    grid = [
        to_frames(v, n) for v, n in ((trim_in, "--trim-in"), (trim_out, "--trim-out"))
    ]
    grid += [to_frames(v, n) for v, n in ((head, "--head"), (tail, "--tail"))]
    t_in, t_out, head_f, tail_f = grid
    if t_in < 0 or head_f < 0 or tail_f < 0:
        raise Stop(2, "--trim-in, --head and --tail must not be negative")
    if t_out <= t_in:
        raise Stop(2, f"--trim-out ({trim_out}) must be after --trim-in ({trim_in})")
    return t_in, t_out, head_f, tail_f


def read_anchor(run: Path) -> tuple[str, int, float]:
    path = run / "vm" / "vm.json"
    if not path.is_file():
        raise Stop(3, f"missing {path}")
    try:
        anchor = json.loads(path.read_text(encoding="utf-8"))["anchor"]
        event, n = anchor["event"], anchor["n"]
    except (ValueError, KeyError, TypeError):
        raise Stop(2, f"{path} needs anchor {{event, n}}") from None
    if "max_gap" in anchor:
        raise Stop(
            2,
            f"{path}: anchor must not set max_gap; the sync tolerance is fixed at "
            f"{MAX_ANCHOR_GAP} s and a failed gate means investigate (RULE 0)",
        )
    if event not in ANCHOR_EVENTS or not takes.is_int(n) or n < 1:
        raise Stop(
            2,
            f"{path}: anchor event must be one of {list(ANCHOR_EVENTS)} and n an "
            "integer >= 1",
        )
    return str(event), int(n), MAX_ANCHOR_GAP


def motion_samples(
    mov: Path, crop: tuple[int, int, int, int]
) -> list[tuple[float, float]]:
    """(time, mean absolute luma change against the previous frame) for every frame."""
    x, y, w, h = crop
    chain = (
        f"crop={w}:{h}:{x}:{y},scale=320:180,format=gray,tblend=all_mode=difference,"
        "signalstats,metadata=print:key=lavfi.signalstats.YAVG:file=-"
    )
    out = takes.run_ffmpeg(
        [
            "-i",
            str(mov),
            "-vf",
            chain,
            "-fps_mode",
            "passthrough",
            "-enc_time_base",
            "demux",
        ]
        + ["-f", "null", "-"]
    )
    pattern = r"pts_time:(\S+)\s+lavfi\.signalstats\.YAVG=(\S+)"
    return [(float(t), float(v)) for t, v in re.findall(pattern, out)]


def sync_gate(
    mov: Path,
    crop: tuple[int, int, int, int],
    events: list[dict[str, Any]],
    first_wall: float,
    anchor: tuple[str, int, float],
) -> dict[str, Any]:
    event, n, max_gap = anchor
    found = [e for e in events if e["ev"] == event and e["wall"] > first_wall]
    if len(found) < n:
        raise Stop(
            5,
            f"sync gate: found {len(found)} {event} events after the first frame, "
            f"the anchor needs {n}: investigate before re-recording; the gate is "
            "never widened (RULE 0)",
        )
    at = found[n - 1]["wall"] - first_wall
    onset = next(
        (
            t
            for t, v in motion_samples(mov, crop)
            if t > at - MOTION_LOOKBACK and v > MOTION_YAVG
        ),
        None,
    )
    if onset is None:
        raise Stop(
            5,
            f"sync gate: no motion after {event} {n} at {at:.3f} s: investigate before "
            "re-recording; the gate is never widened (RULE 0)",
        )
    gap_ms = round((onset - at) * 1000)
    if not 0 <= gap_ms <= round(max_gap * 1000):
        raise Stop(
            5,
            f"sync gate: gap {gap_ms / 1000:.3f} s is outside 0 to {max_gap} s "
            f"({event} {n} at {at:.3f} s, motion at {onset:.3f} s): investigate "
            "before re-recording; the gate is never widened (RULE 0)",
        )
    return {"event": event, "n": n, "max_gap": max_gap, "gap": gap_ms / 1000}


def probe_footage(path: Path) -> dict[str, Any]:
    proc = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-count_frames",
            "-show_streams",
            "-of",
            "json",
            str(path),
        ],
        capture_output=True,
        text=True,
    )
    try:
        data: dict[str, Any] = json.loads(proc.stdout)
        return data
    except ValueError:
        raise Stop(
            1, f"ffprobe cannot read {path}: {proc.stderr.strip()[-200:]}"
        ) from None


def gate(path: Path, width: int, height: int, frames: int) -> None:
    streams = probe_footage(path).get("streams", [])
    video = [s for s in streams if s.get("codec_type") == "video"]
    if len(video) != 1 or len(video) != len(streams):
        raise Stop(1, "footage must hold exactly one video stream and no audio")
    stream = video[0]
    problems = []
    if stream.get("codec_name") != "h264" or stream.get("pix_fmt") != "yuv420p":
        problems.append(
            f"codec {stream.get('codec_name')} {stream.get('pix_fmt')}, "
            "want h264 yuv420p"
        )
    if (stream.get("width"), stream.get("height")) != (width, height):
        problems.append(
            f"size {stream.get('width')}x{stream.get('height')}, want {width}x{height}"
        )
    if (stream.get("r_frame_rate"), stream.get("avg_frame_rate")) != ("30/1", "30/1"):
        problems.append(
            f"rates {stream.get('r_frame_rate')} and "
            f"{stream.get('avg_frame_rate')}, want 30/1 for both"
        )
    start = stream.get("start_time")
    if start is None or abs(float(start)) > 1e-6:  # a missing field fails, never passes
        problems.append(f"start_time {start}, want 0")
    if stream.get("nb_read_frames") != str(frames):
        problems.append(f"{stream.get('nb_read_frames')} frames, want {frames}")
    if problems:
        raise Stop(1, "footage gate failed: " + "; ".join(problems))


def encode(
    mov: Path,
    out: Path,
    crop: tuple[int, int, int, int],
    t_in: int,
    t_out: int,
    head: int,
    tail: int,
) -> None:
    x, y, w, h = crop
    # The 1e-7 s nudge keeps the first kept frame and drops the first trimmed one when
    # the decimal text of n/30 rounds either way.
    start, end = (f"{max(n / FPS - 1e-7, 0):.9f}" for n in (t_in, t_out))
    chain = (
        f"crop={w}:{h}:{x}:{y},fps=30,trim=start={start}:end={end},setpts=PTS-STARTPTS,"
        f"tpad=start_mode=clone:start={head}:stop_mode=clone:stop={tail},format=yuv420p"
    )
    takes.run_ffmpeg(
        ["-y", "-i", str(mov), "-vf", chain, "-c:v", "libx264", "-preset", "medium"]
        + ["-crf", "14", "-g", "30", "-bf", "0", "-colorspace", "bt709"]
        + ["-color_primaries", "bt709", "-color_trc", "bt709", "-an", str(out)]
    )


def cmd_normalize(
    run: Path, trim_in: float, trim_out: float, head: float, tail: float, inset: int
) -> int:
    t_in, t_out, head_f, tail_f = check_times(trim_in, trim_out, head, tail)
    if inset < 0 or inset % 2:
        raise Stop(2, f"--inset {inset} must be an even, non-negative number of pixels")
    directory: Path = takes.accepted_take(run)
    mov = directory / "take.mov"
    for name in ("take.mov", "input.jsonl", "beats.jsonl"):
        if not (directory / name).is_file():
            raise Stop(3, f"missing {directory / name}")
    geo = takes.read_take_json(directory)
    width, height, duration = takes.probe_mov(mov)
    if (width, height) != (geo.out_w, geo.out_h):
        raise Stop(
            1, f"take.mov is {width}x{height}, take.json says {geo.out_w}x{geo.out_h}"
        )
    if t_out / FPS > duration + GRID_TOL:
        raise Stop(
            2, f"--trim-out {trim_out} is past the end of the take ({duration:.3f} s)"
        )
    anchor = read_anchor(run)
    crop = takes.crop_rect(geo, inset)
    if crop[2] % 2 or crop[3] % 2:
        raise Stop(
            1, f"the crop is {crop[2]}x{crop[3]}; H.264 yuv420p needs even sizes"
        )
    events = takes.read_events(directory / "input.jsonl")
    footage, report = run / "vm" / "footage.mp4", run / "vm" / "footage.json"
    # A failed run must not leave an earlier footage pair that looks current.
    footage.unlink(missing_ok=True)
    report.unlink(missing_ok=True)
    sync = sync_gate(mov, crop, events, geo.first_wall, anchor)
    frames = head_f + (t_out - t_in) + tail_f
    try:
        encode(mov, footage, crop, t_in, t_out, head_f, tail_f)
        gate(footage, crop[2], crop[3], frames)
    except Stop:
        footage.unlink(missing_ok=True)
        raise
    write_json(
        report,
        {
            "schema_version": SCHEMA_VERSION,
            "take": int(directory.name),
            "take_mov_sha256": sha256_file(mov),
            "input_sha256": sha256_file(directory / "input.jsonl"),
            "beats_sha256": sha256_file(directory / "beats.jsonl"),
            "footage": "vm/footage.mp4",
            "footage_sha256": sha256_file(footage),
            "fps": FPS,
            "width": crop[2],
            "height": crop[3],
            "crop": list(crop),
            "scale": geo.scale,
            "offset": [crop[0], crop[1] - geo.tb],
            "trim_in": t_in / FPS,
            "trim_out": t_out / FPS,
            "head": head_f / FPS,
            "tail": tail_f / FPS,
            "frames": frames,
            "first_frame_wall": geo.first_wall,
            "sync": sync,
        },
    )
    print(
        f"normalize: ok {footage} {crop[2]}x{crop[3]} {frames} frames, "
        f"sync gap {sync['gap']} s"
    )
    return 0


def cmd_probe(run: Path) -> int:
    report = run / "vm" / "footage.json"
    if not report.is_file():
        raise Stop(3, f"missing {report}")
    try:
        data = json.loads(report.read_text(encoding="utf-8"))
    except ValueError:
        raise Stop(1, f"{report} is not JSON") from None
    if not isinstance(data, dict) or set(data) != set(FOOTAGE_KEYS):
        raise Stop(1, f"{report} must have exactly the keys {list(FOOTAGE_KEYS)}")
    footage = run / "vm" / "footage.mp4"
    if not footage.is_file():
        raise Stop(3, f"missing {footage}")
    actual = sha256_file(footage)
    if actual != data["footage_sha256"]:
        raise Stop(
            1,
            f"footage_sha256 mismatch: footage.mp4 is {actual}, footage.json "
            f"says {data['footage_sha256']}",
        )
    gate(footage, data["width"], data["height"], data["frames"])
    print(f"probe: ok {data['width']}x{data['height']} {data['frames']} frames")
    return 0


def abs_dir(value: str) -> Path:
    path = Path(value)
    if not path.is_absolute() or not path.is_dir():
        raise argparse.ArgumentTypeError(f"not an absolute existing directory: {value}")
    return path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="VM footage: normalize the accepted take."
    )
    sub = parser.add_subparsers(dest="command", required=True)
    norm = sub.add_parser("normalize")
    norm.add_argument("--run", type=abs_dir, required=True)
    norm.add_argument("--trim-in", type=float, required=True)
    norm.add_argument("--trim-out", type=float, required=True)
    norm.add_argument("--head", type=float, default=0.0)
    norm.add_argument("--tail", type=float, default=0.0)
    norm.add_argument("--inset", type=int, default=0)
    sub.add_parser("probe").add_argument("--run", type=abs_dir, required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "normalize":
            return cmd_normalize(
                args.run, args.trim_in, args.trim_out, args.head, args.tail, args.inset
            )
        return cmd_probe(args.run)
    except Stop as stop:
        print(f"vm_footage: {stop}", file=sys.stderr)
        return int(stop.code)


if __name__ == "__main__":
    sys.exit(main())
