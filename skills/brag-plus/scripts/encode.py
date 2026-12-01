#!/usr/bin/env python3
"""Delivery encode: two-pass loudnorm, full metadata strip, faststart, posters, gates.

  encode.py --run RUN --poster-at T [--shape S] [--target-lufs X]
                                        the shape's master (16:9: RUN/render/master.mp4)
                                        -> its encode folder (16:9: RUN/encode/*)
  encode.py verify FILE.mp4 [--expect-duration S]
                                        run the gates alone, print a JSON report

Loudness is always measured on the final file (never assumed from the render). A miss
gets one corrective re-encode, then a failure that names both measurements.
--target-lufs X (default -16.0, -18.0 to -14.0) is for a series re-encode that matches
the other clips' loudness; the check window follows it.
Exit codes: 0 ok, 1 gate failure (reasons on stderr), 2 usage, 3 missing input.
Standard library only; needs ffmpeg, ffprobe and cwebp on PATH.
"""

import argparse
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from types import ModuleType
from typing import Any

SCHEMA_VERSION = 1
LUFS_WINDOW = (-18.0, -14.0)
MAX_TRUE_PEAK = -1.5
ALLOWED_TAGS = {
    "language",
    "handler_name",
    "major_brand",
    "minor_version",
    "compatible_brands",
}
FORBIDDEN_BYTES = (b"x264", b"Lavf", b"Lavc", b"libx264", b"hyperframes")
POSTER_MAX_BYTES = 150_000
FPS = 30
MAX_BYTES_PER_SECOND = 700_000  # maxrate 5M video + 128k audio = 641k B/s, plus margin
TARGET_LUFS = -16.0
TARGET_TP = -3.0
FFMPEG = ["ffmpeg", "-nostdin", "-hide_banner"]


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


def abs_file(value: str) -> Path:
    path = Path(value)
    if not path.is_absolute() or not path.is_file():
        raise argparse.ArgumentTypeError(f"not an absolute existing file: {value}")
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


def run(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, check=True, capture_output=True, text=True)


def probe(path: Path) -> dict[str, Any]:
    out = run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_streams",
            "-show_format",
            "-of",
            "json",
            str(path),
        ]
    ).stdout
    data: dict[str, Any] = json.loads(out)
    return data


def measure_loudness(path: Path) -> tuple[float, float]:
    """Integrated loudness (LUFS) and true peak (dBTP) of the file's audio."""
    err = run(
        [*FFMPEG, "-i", str(path), "-vn", "-af", "ebur128=peak=true", "-f", "null", "-"]
    ).stderr
    summary = err[err.rindex("Summary:") :]
    integrated = re.search(r"^\s+I:\s+(-?[\d.]+) LUFS", summary, re.MULTILINE)
    peak = re.search(r"True peak:\s*\n\s+Peak:\s+(-?[\d.]+) dBFS", summary)
    if integrated is None or peak is None:
        raise ValueError(f"cannot read loudness summary for {path}")
    return float(integrated.group(1)), float(peak.group(1))


def top_level_atoms(path: Path) -> list[str]:
    atoms: list[str] = []
    size_total = path.stat().st_size
    with path.open("rb") as handle:
        pos = 0
        while pos + 8 <= size_total:
            handle.seek(pos)
            header = handle.read(16)
            size = int.from_bytes(header[:4], "big")
            atoms.append(header[4:8].decode("latin-1"))
            if size == 1:
                size = int.from_bytes(header[8:16], "big")
            elif size == 0:
                break
            if size < 8:
                raise ValueError(f"bad atom size {size} at {pos}")
            pos += size
    return atoms


def scan_bytes(path: Path) -> list[str]:
    """Forbidden provenance strings found anywhere in the file."""
    found: set[str] = set()
    keep = max(len(p) for p in FORBIDDEN_BYTES) - 1
    tail = b""
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            window = tail + chunk
            found.update(p.decode() for p in FORBIDDEN_BYTES if p in window)
            tail = window[-keep:]
    return sorted(found)


def check_master(
    master: Path, timing: Path, width: int, height: int
) -> tuple[float, list[str]]:
    """Master duration and the reasons it is not a width x height H.264 + AAC render."""
    info = probe(master)
    duration = float(info["format"]["duration"])
    problems: list[str] = []
    video = [s for s in info["streams"] if s["codec_type"] == "video"]
    audio = [s for s in info["streams"] if s["codec_type"] == "audio"]
    if len(video) != 1 or len(audio) != 1:
        problems.append("master needs exactly one video and one audio stream")
    else:
        v, a = video[0], audio[0]
        found = (v["codec_name"], v["width"], v["height"], v["r_frame_rate"])
        if found != ("h264", width, height, f"{FPS}/1"):
            problems.append(
                f"master video is {found}, need h264 {width}x{height} {FPS}/1"
            )
        if a["codec_name"] != "aac":
            problems.append(f"master audio is {a['codec_name']}, need aac")
    if timing.is_file():
        video_end = float(json.loads(timing.read_text(encoding="utf-8"))["video_end"])
        if abs(duration - video_end) > 2 / FPS:
            problems.append(
                f"master is {duration:.3f} s but timing.json video_end is {video_end}"
            )
    return duration, problems


def loudness_ok(lufs: float, peak: float, target: float = TARGET_LUFS) -> bool:
    """In a 2 LU window around the target, kept inside LUFS_WINDOW, and a safe peak."""
    low = max(LUFS_WINDOW[0], target - 2.0)
    high = min(LUFS_WINDOW[1], target + 2.0)
    return low <= lufs <= high and peak <= MAX_TRUE_PEAK


def corrected_targets(
    targets: tuple[float, float],
    lufs: float,
    peak: float,
    target: float = TARGET_LUFS,
) -> tuple[float, float]:
    """Shift the loudness target by the measured error; lower TP by any overshoot."""
    shifted = targets[0] + (target - lufs)
    lowered = targets[1] - max(0.0, peak - MAX_TRUE_PEAK)
    return min(max(shifted, -70.0), -5.0), min(max(lowered, -9.0), 0.0)


def verify(
    path: Path, expect_duration: float | None = None
) -> tuple[dict[str, Any], list[str]]:
    info = probe(path)
    problems: list[str] = []
    video = [s for s in info["streams"] if s["codec_type"] == "video"]
    audio = [s for s in info["streams"] if s["codec_type"] == "audio"]
    if len(info["streams"]) != 2 or len(video) != 1 or len(audio) != 1:
        problems.append("expected exactly one video and one audio stream")
    else:
        v, a = video[0], audio[0]
        if (v["codec_name"], v.get("profile"), v["pix_fmt"]) != (
            "h264",
            "High",
            "yuv420p",
        ):
            problems.append(
                f"video is {v['codec_name']} {v.get('profile')} {v['pix_fmt']}"
            )
        if (a["codec_name"], int(a["sample_rate"])) != ("aac", 48000):
            problems.append(f"audio is {a['codec_name']} {a['sample_rate']} Hz")
    atoms = top_level_atoms(path)
    if (
        "moov" not in atoms
        or "mdat" not in atoms
        or atoms.index("moov") > atoms.index("mdat")
    ):
        problems.append(f"moov must precede mdat (atoms: {atoms})")
    lufs, peak = measure_loudness(path)
    if not LUFS_WINDOW[0] <= lufs <= LUFS_WINDOW[1]:
        problems.append(f"integrated loudness {lufs} LUFS outside {LUFS_WINDOW}")
    if peak > MAX_TRUE_PEAK:
        problems.append(f"true peak {peak} dBTP above {MAX_TRUE_PEAK}")
    duration = float(info["format"]["duration"])
    if path.stat().st_size > MAX_BYTES_PER_SECOND * duration:
        problems.append(
            f"{path.stat().st_size} bytes exceeds {MAX_BYTES_PER_SECOND} per second"
        )
    if expect_duration is not None and abs(duration - expect_duration) > 1 / FPS:
        problems.append(f"duration {duration:.3f} s, expected {expect_duration:.3f} s")
    if expect_duration is not None and len(video) == 1 and len(audio) == 1:
        # The container shows the longer stream: check each stream and the skew.
        v_len, a_len = (float(s["duration"]) for s in (video[0], audio[0]))
        if abs(v_len - expect_duration) > 1 / FPS:
            problems.append(
                f"video stream is {v_len:.3f} s, expected {expect_duration:.3f} s"
            )
        if abs(a_len - v_len) > 1 / FPS:
            problems.append(
                f"audio and video differ by {a_len - v_len:+.3f} s "
                f"(audio {a_len:.3f} s, video {v_len:.3f} s)"
            )
    tag_sets = [info.get("format", {}).get("tags", {})] + [
        s.get("tags", {}) for s in info["streams"]
    ]
    stray = sorted(
        {k for tags in tag_sets for k in tags if k.lower() not in ALLOWED_TAGS}
    )
    if stray:
        problems.append(f"tags outside the allow-list: {stray}")
    if hit := scan_bytes(path):
        problems.append(f"forbidden byte strings in file: {hit}")
    report = {
        "file": path.name,
        "streams": [(s["codec_name"], s["codec_type"]) for s in info["streams"]],
        "atoms": atoms,
        "integrated_lufs": lufs,
        "true_peak_dbtp": peak,
        "duration": duration,
        "problems": problems,
    }
    return report, problems


def first_pass(master: Path, target: float, tp: float) -> dict[str, str]:
    err = run(
        [
            *FFMPEG,
            "-i",
            str(master),
            "-vn",
            "-af",
            f"loudnorm=I={target}:TP={tp}:LRA=11:print_format=json",
            "-f",
            "null",
            "-",
        ]
    ).stderr
    block = re.findall(r"\{[^{}]*\}", err)[-1]
    measured: dict[str, str] = json.loads(block)
    for key in ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset"):
        float(measured[key])  # a missing or non-numeric value must crash
    return measured


def second_pass(
    master: Path,
    out: Path,
    m: dict[str, str],
    target: float,
    tp: float,
    duration: float,
) -> None:
    # loudnorm pads audio to the next 100 ms: cut it back to the master's length.
    loudnorm = (
        f"loudnorm=I={target}:TP={tp}:LRA=11:linear=true"
        f":measured_I={m['input_i']}:measured_TP={m['input_tp']}"
        f":measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}"
        f":offset={m['target_offset']}"
        f",atrim=end={duration:.6f}"
    )
    run(
        [
            *FFMPEG,
            "-v",
            "error",
            "-y",
            "-i",
            str(master),
            "-map",
            "0:v:0",
            "-map",
            "0:a:0",
            "-map_metadata",
            "-1",
            "-map_chapters",
            "-1",
            "-fflags",
            "+bitexact",
            "-flags:v",
            "+bitexact",
            "-flags:a",
            "+bitexact",
            "-c:v",
            "libx264",
            "-preset",
            "slow",
            "-crf",
            "22",
            "-maxrate",
            "5M",
            "-bufsize",
            "10M",
            "-profile:v",
            "high",
            "-pix_fmt",
            "yuv420p",
            "-g",
            "60",
            "-colorspace",
            "bt709",
            "-color_primaries",
            "bt709",
            "-color_trc",
            "bt709",
            "-bsf:v",
            "filter_units=remove_types=6",
            "-metadata:s:v:0",
            "encoder=",
            "-metadata:s:a:0",
            "encoder=",
            "-af",
            loudnorm,
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-ar",
            "48000",
            "-ac",
            "2",
            "-t",
            f"{duration:.6f}",
            "-movflags",
            "+faststart",
            str(out),
        ]
    )


def posters(video: Path, at: float, webp: Path, jpg: Path) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        png = Path(tmp) / "poster.png"
        # -ss after -i: the exact frame of the encode, not the nearest keyframe.
        run(
            [
                *FFMPEG,
                "-v",
                "error",
                "-y",
                "-i",
                str(video),
                "-ss",
                str(at),
                "-frames:v",
                "1",
                str(png),
            ]
        )
        for quality in range(80, 35, -5):
            run(["cwebp", "-quiet", "-q", str(quality), str(png), "-o", str(webp)])
            if webp.stat().st_size <= POSTER_MAX_BYTES:
                break
        else:
            raise ValueError(
                f"poster stays above {POSTER_MAX_BYTES} bytes at quality 40"
            )
    run(
        [
            *FFMPEG,
            "-v",
            "error",
            "-y",
            "-i",
            str(video),
            "-ss",
            str(at),
            "-frames:v",
            "1",
            "-fflags",
            "+bitexact",
            "-flags:v",
            "+bitexact",
            "-q:v",
            "3",
            str(jpg),
        ]
    )


def encode(
    run_dir: Path,
    poster_at: float,
    shape_name: str = "16:9",
    target_lufs: float = TARGET_LUFS,
) -> int:
    shape = shapes.get(shape_name)
    folders = shapes.paths(run_dir, shape_name)
    master = folders["master"]
    if not master.is_file():
        print(f"encode: missing {master}", file=sys.stderr)
        return 3
    duration, bad_master = check_master(
        master, run_dir / "timing.json", shape["width"], shape["height"]
    )
    if bad_master:
        print("\n".join(f"encode: {p}" for p in bad_master), file=sys.stderr)
        return 1
    if not 0 <= poster_at < duration:
        print(f"encode: --poster-at must be in [0, {duration:.3f})", file=sys.stderr)
        return 2
    out_dir = folders["encode"]
    out_dir.mkdir(exist_ok=True)
    (out_dir / "encode.json").unlink(missing_ok=True)  # never leave a stale binding
    web, webp, jpg = (
        out_dir / "web.mp4",
        out_dir / "poster.webp",
        out_dir / "poster.jpg",
    )
    targets = (target_lufs, TARGET_TP)
    first: tuple[float, float] | None = None
    for _ in range(2):
        second_pass(master, web, first_pass(master, *targets), *targets, duration)
        lufs, peak = measure_loudness(web)
        if loudness_ok(lufs, peak, target_lufs):
            break
        if first is not None:
            print(
                f"encode: loudness still outside the window after one corrective "
                f"pass: first {first[0]} LUFS / {first[1]} dBTP, "
                f"second {lufs} LUFS / {peak} dBTP",
                file=sys.stderr,
            )
            return 1
        first = (lufs, peak)
        targets = corrected_targets(targets, lufs, peak, target_lufs)
    posters(web, poster_at, webp, jpg)
    report, problems = verify(web, expect_duration=duration)
    for poster in (webp, jpg):
        if hit := scan_bytes(poster):
            problems.append(f"forbidden byte strings in {poster.name}: {hit}")
    if problems:
        print("\n".join(f"encode: {p}" for p in problems), file=sys.stderr)
        return 1
    write_json(
        out_dir / "encode.json",
        {
            "schema_version": SCHEMA_VERSION,
            "sha256": sha256_file(web),
            "bytes": web.stat().st_size,
            "duration": report["duration"],
            "loudness": {
                "integrated_lufs": report["integrated_lufs"],
                "true_peak_dbtp": report["true_peak_dbtp"],
            },
            "poster_at": poster_at,
            "poster_webp_sha256": sha256_file(webp),
            "poster_jpg_sha256": sha256_file(jpg),
        },
    )
    print(
        f"encode: {web.stat().st_size} bytes, {report['integrated_lufs']} LUFS, "
        f"{report['true_peak_dbtp']} dBTP, posters {webp.stat().st_size} (webp) "
        f"and {jpg.stat().st_size} (jpg) bytes"
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["verify"]:
        parser = argparse.ArgumentParser(prog="encode.py verify")
        parser.add_argument("file", type=abs_file)
        parser.add_argument("--expect-duration", type=float)
        args = parser.parse_args(argv[1:])
        report, problems = verify(args.file, args.expect_duration)
        print(json.dumps(report, indent=2, sort_keys=True))
        if problems:
            print("\n".join(f"verify: {p}" for p in problems), file=sys.stderr)
            return 1
        return 0
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=abs_dir, required=True)
    parser.add_argument("--poster-at", type=float, required=True)
    parser.add_argument("--shape", choices=shapes.CHOICES, default="16:9")
    parser.add_argument(
        "--target-lufs",
        type=float,
        default=TARGET_LUFS,
        help="integrated loudness to aim for, -18.0 to -14.0 (series re-encodes)",
    )
    args = parser.parse_args(argv)
    if not LUFS_WINDOW[0] <= args.target_lufs <= LUFS_WINDOW[1]:
        print(
            f"encode: --target-lufs must be in {LUFS_WINDOW}, got {args.target_lufs}",
            file=sys.stderr,
        )
        return 2
    return encode(args.run, args.poster_at, args.shape, args.target_lufs)


if __name__ == "__main__":
    sys.exit(main())
