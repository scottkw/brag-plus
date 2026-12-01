#!/usr/bin/env python3
"""Per-cue word timings, word check, cue placement, WebVTT captions and the bed lane.

Subcommands: transcribe, check-words, place, vtt, lanes. Voice is the clock: nothing is
retimed silently, drift is reported. place, vtt and lanes are pure functions over parsed
JSON with thin CLI wrappers. Exit codes: 0 ok, 1 failure, 2 usage, 3 missing input.
Standard library only.
"""

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1
FIRST_CUE_LEAD = 0.15  # first cue starts this long after the intro
SCENE_LEAD = 0.3  # a cue starts this long after its scene's target start
CUE_GAP = 0.25  # minimum silence between two cues
TAIL = 2.0  # video end = last cue end + this
SCENE_PRE_ROLL = 0.3  # a scene appears this long before its cue
RAMP = 0.25  # duck and recovery ramp length
FADE_OUT = 1.5
RECOVER_GAP = 1.0  # bed recovers between cues only when the gap is longer
MAX_POINTS = 512
CAPTION_LINE = 42
CAPTION_TAIL = 0.2
WER_THRESHOLD = 0.3  # flag a cue when more than this share of its words differ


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


def load(path: Path) -> Any:  # noqa: ANN401 - cue files are objects, word files are lists
    return json.loads(path.read_text(encoding="utf-8"))


def ms(value: float) -> float:
    return round(value, 3)


def words_path(run: Path, cue_id: str) -> Path:
    return run / "voice" / "words" / cue_id / "transcript.json"


def selected_cues(run: Path, only: str | None) -> list[dict[str, Any]]:
    cues: list[dict[str, Any]] = load(run / "cues.json")["cues"]
    return [c for c in cues if c["id"] == only] if only else cues


# transcribe -----------------------------------------------------------------


def transcribe_argv(skill: Path, data: Path, wav: Path, out_dir: Path) -> list[str]:
    return [
        "bash",
        str(skill / "scripts" / "hf.sh"),
        "--data",
        str(data),
        "transcribe",
        str(wav),
        "--engine",  # whisper stays the engine even if Parakeet gets installed
        "whisper",
        "--model",
        "small.en",
        # Without this, transcribe would brew-install whisper-cpp itself and
        # bypass the setup stage's consent (T-02-20).
        "--no-runtime-install",
        "--json",
        "-d",
        str(out_dir),
    ]


def transcribe(args: argparse.Namespace) -> int:
    cues = selected_cues(args.run, args.only)
    if not cues:
        print(f"timing: no cue {args.only}", file=sys.stderr)
        return 2
    for cue in cues:
        wav = args.run / "voice" / f"{cue['id']}.wav"
        if not wav.is_file():
            print(f"timing: missing {wav}", file=sys.stderr)
            return 3
        # One folder per cue: transcribe writes transcript.json into -d, and a
        # whole-track call would put every cue in one file.
        words = words_path(args.run, cue["id"])
        words.parent.mkdir(parents=True, exist_ok=True)
        words.unlink(missing_ok=True)  # a stale file must never pass for a result
        result = subprocess.run(
            transcribe_argv(args.skill, args.data, wav, words.parent),
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            print(result.stderr, file=sys.stderr)
            return 1
        found = load(words) if words.is_file() else []
        if not found:
            print(f"timing: no words in {words}", file=sys.stderr)
            return 1
        print(f"timing: {cue['id']} {len(found)} words")
    return 0


# check-words ----------------------------------------------------------------


def normalize_words(text: str) -> list[str]:
    """Lowercase, drop apostrophes, turn other punctuation into spaces."""
    return re.sub(r"[^a-z0-9]+", " ", re.sub(r"['’]", "", text.lower())).split()


def word_error_rate(ref: list[str], hyp: list[str]) -> float:
    """Word-level Levenshtein distance over the reference length."""
    row = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        prev, row[0] = row[0], i
        for j, h in enumerate(hyp, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (r != h))
    return row[-1] / max(1, len(ref))


def check_words(args: argparse.Namespace) -> int:
    report: list[dict[str, Any]] = []
    for cue in selected_cues(args.run, None):
        heard = " ".join(
            w["text"].strip() for w in load(words_path(args.run, cue["id"]))
        )
        wer = word_error_rate(normalize_words(cue["text"]), normalize_words(heard))
        report.append(
            {
                "id": cue["id"],
                "wer": round(wer, 3),
                "flagged": wer > WER_THRESHOLD,
                "heard": heard,
            }
        )
    write_json(
        args.run / "voice" / "word-check.json",
        {"schema_version": SCHEMA_VERSION, "threshold": WER_THRESHOLD, "cues": report},
    )
    flagged = [r for r in report if r["flagged"]]
    for r in flagged:
        print(f"timing: {r['id']} flagged, wer {r['wer']}, heard: {r['heard']}")
    print(f"timing: {len(flagged)} of {len(report)} cues flagged (advisory)")
    return 0


# place ----------------------------------------------------------------------


SCENE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,31}")  # as in cues.py


def check_ids(cues: list[dict[str, Any]], durations: dict[str, float]) -> None:
    ids = sorted(c["id"] for c in cues)
    if ids != sorted(durations):
        raise ValueError(
            f"cue ids differ: cues.json {ids}, durations.json {sorted(durations)}"
        )
    if bad := [c["scene"] for c in cues if not SCENE_ID.fullmatch(str(c["scene"]))]:
        raise ValueError(f"scene id(s) outside {SCENE_ID.pattern}: {bad}")


def place_cues(
    cues: list[dict[str, Any]],
    durations: dict[str, float],
    words: dict[str, list[dict[str, Any]]],
    intro: float,
    length: float,
) -> dict[str, Any]:
    check_ids(cues, durations)
    placed: list[dict[str, Any]] = []
    prev_end = 0.0
    for i, cue in enumerate(cues):
        if i == 0:
            start = intro + FIRST_CUE_LEAD
        else:
            start = max(cue["target_start"] + SCENE_LEAD, prev_end + CUE_GAP)
        end = start + durations[cue["id"]]
        placed.append(
            {
                "id": cue["id"],
                "scene": cue["scene"],
                "start": ms(start),
                "duration": ms(durations[cue["id"]]),
                "end": ms(end),
                "words": [
                    {
                        "text": w["text"],
                        "start": ms(start + w["start"]),
                        "end": ms(start + w["end"]),
                    }
                    for w in words[cue["id"]]
                ],
            }
        )
        prev_end = end
    video_end = ms(prev_end + TAIL)
    scenes: list[dict[str, Any]] = []
    for i, cue in enumerate(placed):
        nxt = (
            placed[i + 1]["start"] - SCENE_PRE_ROLL
            if i + 1 < len(placed)
            else video_end
        )
        scenes.append(
            {
                "id": cue["scene"],
                "composition": f"scene-{cue['scene'].lower()}",
                "start": ms(cue["start"] - SCENE_PRE_ROLL),
                "end": ms(nxt),
            }
        )
    return {
        "schema_version": SCHEMA_VERSION,
        "intro": intro,
        "requested_length": length,
        "video_end": video_end,
        "cues": placed,
        "scenes": scenes,
        "drift": {
            "video_end_minus_requested": ms(video_end - length),
            "per_scene": [
                {
                    "id": s["id"],
                    "target_start": c["target_start"],
                    "actual_start": s["start"],
                    "target_end": c["target_end"],  # the fields below are additive
                    "cue_end": p["end"],
                    "overrun": ms(max(0.0, p["end"] - c["target_end"])),
                }
                for s, c, p in zip(scenes, cues, placed, strict=True)
            ],
        },
    }


def place(args: argparse.Namespace) -> int:
    cues = load(args.run / "cues.json")["cues"]
    durations = {
        c["id"]: c["duration"]
        for c in load(args.run / "voice" / "durations.json")["cues"]
    }
    check_ids(cues, durations)
    words = {c["id"]: load(words_path(args.run, c["id"])) for c in cues}
    doc = place_cues(cues, durations, words, args.intro, args.length)
    write_json(args.run / "timing.json", doc)
    print(f"timing: video_end {doc['video_end']} (requested {args.length})")
    for row in doc["drift"]["per_scene"]:
        if row["overrun"] > 0:
            print(f"timing: {row['id']} cue ends {row['overrun']}s past its window")
    return 0


# vtt ------------------------------------------------------------------------


def vtt_time(t: float) -> str:
    total = round(t * 1000)
    h, rest = divmod(total, 3600000)
    m, rest = divmod(rest, 60000)
    sec, milli = divmod(rest, 1000)
    return f"{h:02d}:{m:02d}:{sec:02d}.{milli:03d}"


def wrap(text: str) -> list[str]:
    """One line if it fits, else two split near the middle, at a clause if possible."""
    if len(text) <= CAPTION_LINE:
        return [text]
    words = text.split()
    fits = [
        (abs(len(a) - len(b)), a.endswith((",", ";", ":", ".", "!", "?")), [a, b])
        for a, b in (
            (" ".join(words[:i]), " ".join(words[i:])) for i in range(1, len(words))
        )
        if len(a) <= CAPTION_LINE and len(b) <= CAPTION_LINE
    ]
    if not fits:
        raise ValueError(f"cannot wrap into two lines of {CAPTION_LINE}: {text}")
    clause = [f for f in fits if f[1]]
    return min(clause or fits, key=lambda f: f[0])[2]


def vtt_text(texts: dict[str, str], placed: list[dict[str, Any]]) -> str:
    blocks = ["WEBVTT"]
    for i, cue in enumerate(placed):
        end = cue["start"] + cue["duration"] + CAPTION_TAIL
        if i + 1 < len(placed):
            end = min(end, placed[i + 1]["start"])
        try:
            lines = wrap(texts[cue["id"]])
        except ValueError as exc:
            raise ValueError(
                f"{cue['id']}: {exc}; split the line in the storyboard"
            ) from exc
        lines = [
            ln.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            for ln in lines
        ]
        blocks.append(
            f"{vtt_time(cue['start'])} --> {vtt_time(end)}\n" + "\n".join(lines)
        )
    return "\n\n".join(blocks) + "\n"


def vtt(args: argparse.Namespace) -> int:
    texts = {c["id"]: c["text"] for c in load(args.run / "cues.json")["cues"]}
    placed = load(args.run / "timing.json")["cues"]
    (args.run / "captions.vtt").write_text(vtt_text(texts, placed), encoding="utf-8")
    print(f"timing: {len(placed)} caption cues")
    return 0


# lanes ----------------------------------------------------------------------


def lane_points(
    timing: dict[str, Any], bed: float, duck: float
) -> list[dict[str, float]]:
    cues = timing["cues"]
    video_end = timing["video_end"]
    first_ramp = cues[0]["start"] - RAMP
    points = [(0.0, 0.0), (min(timing["intro"], first_ramp - 0.05), bed)]
    for i, cue in enumerate(cues):
        if i == 0 or cue["start"] - cues[i - 1]["end"] > RECOVER_GAP:
            if i > 0:
                points.append((cues[i - 1]["end"] + RAMP, bed))
            points += [(cue["start"] - RAMP, bed), (cue["start"], duck)]
        points.append((cue["end"], duck))
    points += [(video_end - FADE_OUT, duck), (video_end, 0.0)]
    out = [{"t": ms(t), "v": ms(v)} for t, v in points]
    if len(out) > MAX_POINTS:
        raise ValueError(f"{len(out)} lane points, limit {MAX_POINTS}")
    if any(b["t"] <= a["t"] for a, b in zip(out, out[1:], strict=False)):
        raise ValueError("lane times are not strictly increasing")
    return out


def lanes(args: argparse.Namespace) -> int:
    if not 0.0 <= args.duck <= args.bed <= 1.0:
        raise ValueError("levels must satisfy 0 <= duck <= bed <= 1")
    points = lane_points(load(args.run / "timing.json"), args.bed, args.duck)
    write_json(
        args.run / "bed-lane.json",
        {"version": 1, "lanes": [{"target": "volume", "points": points}]},
    )
    print(f"timing: {len(points)} lane points")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    t = sub.add_parser("transcribe")
    t.add_argument("--data", type=abs_dir, required=True)
    t.add_argument("--skill", type=abs_dir, required=True)
    t.add_argument("--run", type=abs_dir, required=True)
    t.add_argument("--only")
    c = sub.add_parser("check-words")
    c.add_argument("--run", type=abs_dir, required=True)
    p = sub.add_parser("place")
    p.add_argument("--run", type=abs_dir, required=True)
    p.add_argument("--intro", type=float, required=True)
    p.add_argument("--length", type=float, required=True)
    v = sub.add_parser("vtt")
    v.add_argument("--run", type=abs_dir, required=True)
    ln = sub.add_parser("lanes")
    ln.add_argument("--run", type=abs_dir, required=True)
    ln.add_argument("--bed", type=float, required=True)
    ln.add_argument("--duck", type=float, required=True)
    args = parser.parse_args(argv)
    handlers = {
        "transcribe": transcribe,
        "check-words": check_words,
        "place": place,
        "vtt": vtt,
        "lanes": lanes,
    }
    try:
        return int(handlers[args.command](args))
    except (OSError, ValueError, KeyError) as exc:
        print(f"timing: {exc}", file=sys.stderr)
        return 3 if isinstance(exc, FileNotFoundError) else 1


if __name__ == "__main__":
    sys.exit(main())
