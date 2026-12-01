"""Synthetic VM takes for the vm_takes and vm_footage tests; no VM, recorder or display.

`make_take` builds what ScreenCaptureKit and the guest driver would leave in a take
folder: a variable-frame-rate take.mov (frames only while something changes), take.json,
input.jsonl, beats.jsonl and session.txt. The picture is a flat grey title-bar band over
a dark blue content area with a white block that starts moving at `motion_at`, so the
true motion onset is known to the frame. Needs ffmpeg and ffprobe. Standard
library only.
"""

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

SCRIPTS = Path(__file__).resolve().parent.parent / "skills" / "brag-plus" / "scripts"
FIRST_WALL = 1_700_000_000.0
BAND_GREY = 0x80
BLOCK = 80
BLANK_SECONDS = 0.5


def make_take(
    directory: Path,
    *,
    seconds: float,
    motion_at: float,
    anchor_at: float,
    titlebar_px: int,
    scale: float,
    size: tuple[int, int],
    drop_static: bool = True,
    blank_at: float | None = None,
    anchor_ev: str = "down",
    extra_events: list[tuple[str, float]] | None = None,
) -> Path:
    """Write a take into `directory` (created). `extra_events` are (ev, seconds after
    the first frame) pairs; a negative offset logs the event before recording began."""
    width, height = size
    directory.mkdir(parents=True, exist_ok=True)
    mov = directory / "take.mov"
    graph = (
        f"color=c=0x203060:s={width}x{height}:r=30:d={seconds},"
        f"drawbox=x=0:y=0:w=iw:h={titlebar_px}:color=0x808080:t=fill[bg];"
        f"color=c=white:s={BLOCK}x{BLOCK}:r=30:d={seconds}[blk];"
        f"[bg][blk]overlay=x='if(gte(t\\,{motion_at - 0.001})\\,"
        f"65+mod((t-{motion_at})*300\\,400)\\,50)':y={titlebar_px + 40}:eval=frame"
    )
    if blank_at is not None:
        graph += (
            ",drawbox=x=0:y=0:w=iw:h=ih:color=black:t=fill:"
            f"enable='between(t\\,{blank_at}\\,{blank_at + BLANK_SECONDS})'"
        )
    if drop_static:
        keep = f"eq(n\\,0)+gte(t\\,{motion_at - 0.001})"
        if blank_at is not None:
            keep += f"+between(t\\,{blank_at}\\,{blank_at + BLANK_SECONDS})"
        graph += f",select='{keep}'"
    subprocess.run(
        ["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i", graph]
        + ["-fps_mode", "vfr", "-c:v", "libx264", "-preset", "veryfast", "-crf", "14"]
        + ["-pix_fmt", "yuv420p", "-fflags", "+bitexact", "-flags", "+bitexact"]
        + [str(mov)],
        check=True,
    )
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0"]
        + ["-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", str(mov)],
        check=True,
        capture_output=True,
        text=True,
    )
    content_h = height - titlebar_px
    take_json: dict[str, Any] = {
        "status": "ok",
        "output_px": {"w": width, "h": height},
        "content_px": {"w": width, "h": content_h},
        "display_pt": {"w": width / scale, "h": content_h / scale},
        "scale": scale,
        "titlebar_px": titlebar_px,
        "first_frame_wall": FIRST_WALL,
        "last_frame_wall": FIRST_WALL + seconds,
        "frames": int(probe.stdout.strip()),
    }
    write_json(directory / "take.json", take_json)
    events = [(anchor_ev, anchor_at)] + [("move", anchor_at + 0.02 * i) for i in (1, 2)]
    events += extra_events or []
    lines = [event_line(ev, at) for ev, at in sorted(events, key=lambda e: e[1])]
    (directory / "input.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    beats = [
        {"ev": "beat", "name": "main", "wall": FIRST_WALL + anchor_at - 0.4},
        {"ev": "beat_end", "name": "main", "wall": FIRST_WALL + seconds - 0.2},
    ]
    (directory / "beats.jsonl").write_text(
        "".join(json.dumps(b) + "\n" for b in beats), encoding="utf-8"
    )
    write_session(directory)
    return directory


def event_line(ev: str, at: float) -> str:
    wall = FIRST_WALL + at
    event: dict[str, Any] = {
        "ev": ev,
        "wall": wall,
        "mono_ns": int(wall * 1e9) % 10**12,
    }
    if ev in ("key_down", "key_up"):
        event.update({"key": 0, "name": "a", "flags": 0})
    else:
        event.update({"x": 100.0, "y": 80.0, "flags": 0})
    return json.dumps(event)


def write_session(
    directory: Path,
    scene_exit: int = 0,
    clone_deleted: str = "yes",
    guard: str = "",
    sha_before: str = "a" * 64,
    sha_after: str = "a" * 64,
) -> None:
    (directory / "session.txt").write_text(
        f"scene-exit={scene_exit}\nclone-deleted={clone_deleted}\nguard={guard}\n"
        f"golden-sha-before={sha_before}\ngolden-sha-after={sha_after}\n",
        encoding="utf-8",
    )


def write_json(path: Path, data: object) -> None:
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def cli(script: str, *args: str | Path) -> subprocess.CompletedProcess[str]:
    """Run a script from skills/brag-plus/scripts the way the skill does (python -I)."""
    return subprocess.run(
        [sys.executable, "-I", str(SCRIPTS / script), *map(str, args)],
        capture_output=True,
        text=True,
    )


def write_vm_json(run: Path, event: str = "down", n: int = 1, **anchor: float) -> None:
    (run / "vm").mkdir(parents=True, exist_ok=True)
    write_json(run / "vm" / "vm.json", {"anchor": {"event": event, "n": n, **anchor}})


def write_verdict(
    take_dir: Path,
    number: int,
    budget: int = 3,
    verdict: str = "pass",
    reasons: str = "",
) -> None:
    (take_dir / "verdict.txt").write_text(
        f"take: {number} of {budget}\nverdict: {verdict}\ndialogs: none\n"
        f"beats: main visible\ncursor: ok\nreasons: {reasons}\n",
        encoding="utf-8",
    )
