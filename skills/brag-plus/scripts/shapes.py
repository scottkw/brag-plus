"""The one shape table: canvas size and per-shape run-folder paths. No CLI.

Every per-shape script (scaffold, encode, review, deliver, shape_guard) loads this file
by path and reads its folders from here, so a shape is one row and never a literal size
or folder name in a script. 16:9 keeps Phase 2's unsuffixed paths (comp/, encode/,
review/, render/master.mp4, deliver/<name>.*) so earlier runs open unchanged.
Standard library only.
"""

from pathlib import Path
from typing import Any

SHAPES: dict[str, dict[str, Any]] = {
    "16:9": {
        "tag": "16x9",
        "width": 1920,
        "height": 1080,
        "comp": "comp",
        "master": "render/master.mp4",
        "encode": "encode",
        "review": "review",
        "suffix": "",
    },
    "9:16": {
        "tag": "9x16",
        "width": 1080,
        "height": 1920,
        "comp": "comp-9x16",
        "master": "render/master-9x16.mp4",
        "encode": "encode-9x16",
        "review": "review-9x16",
        "suffix": "-9x16",
    },
    "1:1": {
        "tag": "1x1",
        "width": 1080,
        "height": 1080,
        "comp": "comp-1x1",
        "master": "render/master-1x1.mp4",
        "encode": "encode-1x1",
        "review": "review-1x1",
        "suffix": "-1x1",
    },
}
CHOICES = tuple(SHAPES)


def get(name: str) -> dict[str, Any]:
    if name not in SHAPES:
        raise ValueError(f"unknown shape {name!r}; use one of {', '.join(CHOICES)}")
    return SHAPES[name]


def paths(run: Path, name: str) -> dict[str, Path]:
    shape = get(name)
    return {key: run / shape[key] for key in ("comp", "master", "encode", "review")}
