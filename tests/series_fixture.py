"""Builds a delivered two-clip series on disk for test_series.py and the browser test.

`build(root)` makes a parent run (series true), runs series.py init for two clips, then
gives each clip a small delivered set (3 s h264 + aac video, WebP and JPEG posters, a
two-cue VTT, cues.json, timing.json, a deliver json) and records its deliver stage
through manifest.py, as the real flow does. Needs ffmpeg and cwebp. Standard library
only; runs under `python3 -I tests/series_fixture.py DIR`, which prints the parent run.
"""

import contextlib
import hashlib
import importlib.util
import io
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from types import ModuleType
from typing import Any

SKILL = Path(__file__).resolve().parent.parent / "skills" / "brag-plus"
CLIPS: list[dict[str, Any]] = [
    {"id": "one", "title": "Drag files in", "tab_label": "Drag", "length_s": 3},
    {"id": "two", "title": "Find them again", "tab_label": "Find", "length_s": 3},
]
_media: dict[str, bytes] = {}


def load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        f"{name}_for_fixture", SKILL / "scripts" / f"{name}.py"
    )
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


manifest = load("manifest")
series = load("series")


def media() -> dict[str, bytes]:
    """One small delivered set, made once per process and copied for every clip."""
    if _media:
        return _media
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        ffmpeg = ["ffmpeg", "-nostdin", "-hide_banner", "-v", "error", "-y"]
        subprocess.run(
            [
                *ffmpeg,
                *("-f", "lavfi", "-i", "smptebars=size=320x180:rate=30:duration=3"),
                *("-f", "lavfi", "-i", "sine=frequency=440:duration=3"),
                *("-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac"),
                *("-movflags", "+faststart", str(folder / "a.mp4")),
            ],
            check=True,
        )
        subprocess.run(
            [
                *ffmpeg,
                "-i",
                str(folder / "a.mp4"),
                "-frames:v",
                "1",
                str(folder / "p.png"),
            ],
            check=True,
        )
        subprocess.run(
            [
                "cwebp",
                "-quiet",
                "-q",
                "70",
                str(folder / "p.png"),
                "-o",
                str(folder / "p.webp"),
            ],
            check=True,
        )
        subprocess.run(
            [*ffmpeg, "-i", str(folder / "p.png"), "-q:v", "3", str(folder / "p.jpg")],
            check=True,
        )
        for key, name in (("mp4", "a.mp4"), ("webp", "p.webp"), ("jpg", "p.jpg")):
            _media[key] = (folder / name).read_bytes()
    return _media


def deliver_clip(
    clip: Path,
    cid: str,
    lufs: float,
    peak: float,
    shape: str = "16:9",
    credits: list[str] | None = None,
) -> str:
    """Write one clip's delivered set and record its deliver stage; returns the base."""
    base = f"demo-{cid}"
    deliver = clip / "deliver"
    deliver.mkdir(exist_ok=True)
    data = media()
    vtt = (
        "WEBVTT\n\n00:00:00.500 --> 00:00:01.500\nFirst line.\n\n"
        "00:00:01.600 --> 00:00:02.800\nSecond line.\n"
    )
    contents = {
        f"{base}.mp4": data["mp4"],
        f"{base}.poster.webp": data["webp"],
        f"{base}.poster.jpg": data["jpg"],
        f"{base}.vtt": vtt.encode(),
    }
    files: dict[str, Any] = {}
    for name, body in contents.items():
        (deliver / name).write_bytes(body)
        files[name] = {
            "name": name,
            "sha256": hashlib.sha256(body).hexdigest(),
            "bytes": len(body),
        }
    (deliver / f"{base}.json").write_text(
        json.dumps(
            {
                "schema_version": 2,
                "base": base,
                "shape": shape,
                "files": files,
                "loudness": {"integrated_lufs": lufs, "true_peak_dbtp": peak},
                "review_sha256": "0" * 64,
                "music": None,
                "credits": credits or [],
            },
            indent=2,
            sort_keys=True,
        )
        + "\n"
    )
    cues = {
        "cues": [
            {"id": "c1", "text": "First line."},
            {"id": "c2", "text": "Second line."},
        ]
    }
    (clip / "cues.json").write_text(json.dumps(cues))
    (clip / "timing.json").write_text(json.dumps({"video_end": 3.4}))
    code = manifest.main(
        [
            "stage",
            *("--run", str(clip)),
            *("--name", "deliver"),
            *("--status", "done"),
            *("--shape", shape),
            *("--artifact", f"deliver/{base}.json"),
            *("--artifact", f"deliver/{base}.mp4"),
        ]
    )
    if code != 0:
        raise RuntimeError(f"manifest.py stage exited {code}")
    return base


def parent_run(root: Path, shape: str = "16:9") -> Path:
    """A series parent with facts.md and no clips yet."""
    run = root / "parent"
    run.mkdir()
    manifest.write_doc(
        run,
        {
            "schema_version": 3,
            "slug": "demo",
            "created": "2026-01-01",
            "interview": {
                "topic": "Demo",
                "tone": "default",
                "tone_words": None,
                "visual_mode": "mockup",
                "voice": {
                    "provider": "kokoro",
                    "voice": "am_puck",
                    "speed": 0.95,
                    "model": None,
                },
                "length_s": 60,
                "formats": [shape],
                "series": True,
                "site_url": None,
            },
            "resolved": None,
            "elevenlabs": None,
            "series_clip": None,
            "wiring": None,
            "leaks": [],
            "stages": [],
        },
    )
    (run / "facts.md").write_text("F1. The product files things.\n")
    return run


def init_clips(run: Path, clips: list[dict[str, Any]] | None = None) -> list[Path]:
    """Run `series.py init`; returns the clip folders in tab order."""
    clips_file = run.parent / "clips.json"
    clips_file.write_text(json.dumps({"clips": clips or CLIPS}))
    with contextlib.redirect_stdout(io.StringIO()):
        code = series.main(["init", "--run", str(run), "--clips-file", str(clips_file)])
    if code != 0:
        raise RuntimeError(f"series.py init exited {code}")
    entries = json.loads((run / "series.json").read_text())["clips"]
    return [run / e["dir"] for e in entries]


def specs(count: int) -> list[dict[str, Any]]:
    extra = [
        {"id": f"c{n}", "title": f"Clip {n}", "tab_label": f"C{n}", "length_s": 3}
        for n in range(3, count + 1)
    ]
    return [*CLIPS, *extra][:count]


def build(
    root: Path,
    loudness: tuple[float, ...] = (-16.2, -16.6),
    peaks: tuple[float, ...] | None = None,
    shape: str = "16:9",
    credits: list[str] | None = None,
) -> Path:
    """A parent run whose clips (one per loudness value) are delivered for `shape`."""
    peaks = peaks or (-2.6,) * len(loudness)
    run = parent_run(root, shape)
    clips = specs(len(loudness))
    for clip, lufs, peak, spec in zip(
        init_clips(run, clips), loudness, peaks, clips, strict=True
    ):
        deliver_clip(clip, spec["id"], lufs, peak, shape, credits)
    return run


if __name__ == "__main__":
    target = Path(sys.argv[1])
    print(build(target))
