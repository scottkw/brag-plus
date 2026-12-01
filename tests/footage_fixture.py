"""Synthetic normalized footage, logs, beats, voice and anchors for vm_compose tests.

make_footage writes a run folder as 05-03 (normalize) and 05-02 (driver) would leave it,
without a VM: a grey checker video with one dark marker square at a known footage pixel
and a drifting light stripe, footage.json, the take's input.jsonl and beats.jsonl,
cues, silent voice files, words and anchors. No guest, recorder or display is involved.
"""

import hashlib
import json
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

FFW = 1_700_000_000.0  # first_frame_wall: a fixed epoch second
HEAD, TAIL = 0.5, 1.0
SCALE = 2  # footage pixels per guest point
MARKER = (1700, 700, 80, 80)  # x, y, w, h in footage pixels (dark square)
PAUSE_A = (300, 200)  # guest points; the pointer rests here from 0.0 to 1.2 s
PAUSE_B = (1000, 500)  # and here from 1.8 to 5.0 s (trim time)
CUE_SECONDS = (
    1.5,
    1.4,
)  # C1 ends 1.6 s before C2's scene; C2 ends 1.6 s before the end
SAVE_FOCUS = [0.46, 0.28, 0.44, 0.5]
OPEN_FOCUS = [0.04, 0.05, 0.5, 0.55]

CMD, SHIFT = 0x100000, 0x20000

_cache: dict[tuple[float, tuple[int, int]], Path] = {}
_cache_dir = tempfile.TemporaryDirectory()


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path: Path, doc: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")


def ffmpeg(*args: str) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)


def footage_movie(seconds: float, size: tuple[int, int]) -> Path:
    """The synthetic video (built once per process): 30 fps, mid-grey checker, a dark
    marker square and a light stripe drifting right, so frames differ a little."""
    key = (seconds, size)
    if key not in _cache:
        w, h = size
        mx, my, mw, mh = MARKER
        out = Path(_cache_dir.name) / f"footage-{len(_cache)}.mp4"
        graph = (
            f"[0:v]drawgrid=w=128:h=128:t=64:c=0x6e6e6e@1,"
            f"drawbox=x={mx}:y={my}:w={mw}:h={mh}:color=0x141414@1:t=fill[bg];"
            f"[bg][1:v]overlay=x='mod(t*120,{w})':y=0:eval=frame,format=yuv420p"
        )
        ffmpeg(
            *["-f", "lavfi", "-i", f"color=c=0x969696:s={w}x{h}:r=30:d={seconds}"],
            *["-f", "lavfi", "-i", f"color=c=0xb4b4b4:s=40x{h}:r=30:d={seconds}"],
            *["-filter_complex", graph],
            *["-c:v", "libx264", "-preset", "veryfast", "-crf", "14", "-g", "30"],
            *["-bf", "0", "-pix_fmt", "yuv420p", "-colorspace", "bt709", str(out)],
        )
        _cache[key] = out
    return _cache[key]


def move(t: float, x: float, y: float) -> dict[str, Any]:
    return {"ev": "move", "wall": FFW + t, "mono_ns": 0, "x": x, "y": y, "flags": 0}


def key_down(t: float, name: str, flags: int) -> dict[str, Any]:
    return {
        "ev": "key_down",
        "wall": FFW + t,
        "mono_ns": 0,
        "key": 1,
        "name": name,
        "flags": flags,
    }


def default_events() -> list[dict[str, Any]]:
    """Trim time t (trim_in is 0): rest at A, glide to B, click, two chords, glide away.

    One cmd+k before the window and one cmd+q after it must produce nothing."""
    events = [key_down(-0.5, "k", CMD), move(-0.4, 200, 150), move(0.0, *PAUSE_A)]
    events.append(move(1.2, *PAUSE_A))
    for i in range(1, 7):  # glide A -> B, 0.1 s apart, ends at 1.8
        x = PAUSE_A[0] + (PAUSE_B[0] - PAUSE_A[0]) * i / 6
        y = PAUSE_A[1] + (PAUSE_B[1] - PAUSE_A[1]) * i / 6
        events.append(move(1.2 + 0.1 * i, x, y))
    events.append({**move(3.2, *PAUSE_B), "ev": "down"})
    events.append({**move(3.3, *PAUSE_B), "ev": "up"})
    events.append(key_down(3.4, "s", CMD))
    events.append({**key_down(3.45, "s", 0), "ev": "key_up"})
    events.append(key_down(4.0, "period", SHIFT | CMD))
    events.append(key_down(4.3, "a", 0))  # a bare letter: counted, never a pill
    events.append(
        {
            "ev": "type",
            "wall": FFW + 4.5,
            "mono_ns": 0,
            "text": "hello",
            "enter": False,
            "cps": 12,
        }
    )
    events.append(move(5.0, *PAUSE_B))
    for i in range(1, 5):
        events.append(move(5.0 + 0.1 * i, 1000 - 500 * i / 4, 500 + 200 * i / 4))
    events.append(key_down(5.8, "q", CMD))
    return events


def default_beats() -> list[dict[str, Any]]:
    return [
        {"ev": ev, "name": name, "wall": FFW + t}
        for ev, name, t in (
            ("beat", "open", 0.8),
            ("beat_end", "open", 3.0),
            ("beat", "save", 3.3),
            ("beat_end", "save", 5.4),
        )
    ]


def default_anchors() -> dict[str, Any]:
    return {
        "schema_version": 1,
        "cues": {
            "C1": {"anchor": "beat:open", "offset": 0.2},
            "C2": {"anchor": "key_down:1", "offset": 0.1},
        },
        "beats": {
            "open": {"focus": OPEN_FOCUS},
            "save": {"focus": SAVE_FOCUS, "zoom": 1.25},
        },
        "keycaps": {"position": "bottom", "labels": {"cmd+s": "Save"}},
    }


def write_voice(run: Path, durations: dict[str, float]) -> None:
    voice = run / "voice"
    records = []
    for cue_id, seconds in durations.items():
        wav = voice / f"{cue_id}.wav"
        wav.parent.mkdir(parents=True, exist_ok=True)
        ffmpeg(
            *["-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono", "-t", str(seconds)],
            *["-c:a", "pcm_s16le", str(wav)],
        )
        records.append({"id": cue_id, "duration": seconds, "sha256": sha256_file(wav)})
        words = [
            {"text": "Some", "start": 0.1, "end": 0.4},
            {"text": "words", "start": 0.5, "end": 0.9},
        ]
        write_json(voice / "words" / cue_id / "transcript.json", words)
    write_json(
        voice / "durations.json",
        {"schema_version": 1, "voice": "am_puck", "speed": 0.95, "cues": records},
    )


def make_footage(
    run: Path,
    *,
    seconds: float = 7.0,
    size: tuple[int, int] = (2560, 1440),
    events: list[dict[str, Any]] | None = None,
    beats: list[dict[str, Any]] | None = None,
    anchors: dict[str, Any] | None = None,
    trim_in: float = 0.0,
    cue_seconds: tuple[float, float] = CUE_SECONDS,
    length_s: float = 9.0,
) -> dict[str, Any]:
    """Write run/vm/*, cues.json, voice/ and run.json; returns footage.json."""
    movie = run / "vm" / "footage.mp4"
    movie.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(footage_movie(seconds, size), movie)
    take = run / "vm" / "takes" / "01"
    take.mkdir(parents=True, exist_ok=True)
    for name, rows in (
        ("input.jsonl", default_events() if events is None else events),
        ("beats.jsonl", default_beats() if beats is None else beats),
    ):
        (take / name).write_text(
            "".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8"
        )
    footage = {
        "schema_version": 1,
        "take": 1,
        "take_mov_sha256": "0" * 64,
        "input_sha256": sha256_file(take / "input.jsonl"),
        "beats_sha256": sha256_file(take / "beats.jsonl"),
        "footage": "vm/footage.mp4",
        "footage_sha256": sha256_file(movie),
        "fps": 30,
        "width": size[0],
        "height": size[1],
        "crop": [0, 0, size[0], size[1]],
        "scale": SCALE,
        "offset": [0, 0],
        "trim_in": trim_in,
        "trim_out": round(trim_in + seconds - HEAD - TAIL, 3),
        "head": HEAD,
        "tail": TAIL,
        "frames": round(seconds * 30),
        "first_frame_wall": FFW,
        "sync": {"event": "down", "n": 1, "max_gap": 0.5, "gap": 0.0},
    }
    write_json(run / "vm" / "footage.json", footage)
    write_json(
        run / "vm" / "anchors.json", default_anchors() if anchors is None else anchors
    )
    cues = [
        {
            "id": "C1",
            "scene": "S1",
            "text": "Open the file and pick a folder.",
            "target_start": 0,
            "target_end": 0,
        },
        {
            "id": "C2",
            "scene": "S2",
            "text": "Save it with one shortcut.",
            "target_start": 0,
            "target_end": 0,
        },
    ]
    write_json(run / "cues.json", {"schema_version": 1, "cues": cues})
    write_voice(run, {"C1": cue_seconds[0], "C2": cue_seconds[1]})
    write_json(run / "run.json", {"interview": {"length_s": length_s}})
    return footage
