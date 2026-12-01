#!/usr/bin/env python3
"""Synthesize one narration wav per cue with Kokoro (offline), then speed it up.

Run with the data dir's venv python (kokoro_onnx and soundfile live there only).
Writes RUN/voice/<id>.wav (mono 48 kHz), durations.json and phonemes.txt. Both Kokoro
files are checked against their sha256 pins before Kokoro is created. `--only ID`
redoes one cue and leaves every other file and entry byte for byte as it was.
Exit codes: 0 ok, 1 failure, 2 usage, 3 missing or unverified model file, missing input.
"""

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1
ATEMPO = 1.07
SAMPLE_RATE = 48000
MODEL = Path("hf-cache/tts/models/kokoro-v1.0.onnx")
VOICES = Path("hf-cache/tts/voices/voices-v1.0.bin")
# Pins from the 02-01 data dir contract (kokoro-onnx release model-files-v1.0).
PINS = {
    MODEL: "7d5df8ecf7d4b1878015a32686053fd0eebe2bc377234608764cc0ef3636a6c5",
    VOICES: "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d",
}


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
        while chunk := handle.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def check_models(data: Path, pins: dict[Path, str]) -> str | None:
    """Return a message when a pinned file is missing or differs, else None."""
    for rel, pin in pins.items():
        path = data / rel
        if not path.is_file():
            return f"synth: missing {path}; run the setup stage"
        if sha256_file(path) != pin:
            return f"synth: sha256 of {path} differs from the pin; run the setup stage"
    return None


def atempo_args(raw: Path, out: Path) -> list[str]:
    return [
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-y",
        "-i",
        str(raw),
        "-af",
        f"atempo={ATEMPO},aresample={SAMPLE_RATE}",
        "-ac",
        "1",
        "-ar",
        str(SAMPLE_RATE),
        str(out),
    ]


def merge_records(
    old: list[dict[str, Any]], new: list[dict[str, Any]], order: list[str]
) -> list[dict[str, Any]]:
    """Replace the entries named in `new`, keep the rest as they were, in cue order."""
    by_id = {r["id"]: r for r in old}
    by_id.update({r["id"]: r for r in new})
    return [by_id[i] for i in order if i in by_id]


def merge_phonemes(old: str, new: dict[str, str], order: list[str]) -> str:
    lines = dict(ln.split("\t", 1) for ln in old.split("\n") if "\t" in ln)
    lines.update(new)
    return "".join(f"{i}\t{lines[i]}\n" for i in order if i in lines)


def durations_doc(
    voice: str, speed: float, records: list[dict[str, Any]]
) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "voice": voice,
        "speed": speed,
        "atempo": ATEMPO,
        "sample_rate": SAMPLE_RATE,
        "cues": records,
    }


def synthesize(
    cues: list[dict[str, Any]], data: Path, voice_dir: Path, voice: str, speed: float
) -> tuple[list[dict[str, Any]], dict[str, str]]:
    # Imported here so the module loads (and --help works) without the venv packages.
    import soundfile
    from kokoro_onnx import Kokoro
    from kokoro_onnx.tokenizer import Tokenizer

    kokoro = Kokoro(str(data / MODEL), str(data / VOICES))  # one load per process
    tokenizer = Tokenizer()
    records: list[dict[str, Any]] = []
    phonemes: dict[str, str] = {}
    with tempfile.TemporaryDirectory() as tmp:
        for cue in cues:  # serial: one cue at a time
            cue_id, text = cue["id"], cue["text"]
            began = time.monotonic()
            raw = Path(tmp) / f"{cue_id}.wav"
            out = voice_dir / f"{cue_id}.wav"
            samples, rate = kokoro.create(text, voice=voice, speed=speed, lang="en-us")
            soundfile.write(str(raw), samples, rate)
            subprocess.run(atempo_args(raw, out), check=True)
            # Measured after atempo: this is the length the composition must use.
            frames = soundfile.info(str(out)).frames
            records.append(
                {
                    "id": cue_id,
                    "file": f"voice/{cue_id}.wav",
                    "duration": round(frames / SAMPLE_RATE, 6),
                    "sha256": sha256_file(out),
                }
            )
            phonemes[cue_id] = tokenizer.phonemize(text, "en-us")
            print(f"synth: {cue_id} took {time.monotonic() - began:.1f}s")
    return records, phonemes


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=abs_dir, required=True)
    parser.add_argument("--run", type=abs_dir, required=True)
    parser.add_argument("--voice", required=True)
    parser.add_argument("--speed", type=float, required=True)
    parser.add_argument("--only", help="re-synthesize this cue id only")
    args = parser.parse_args(argv)
    cues_path = args.run / "cues.json"
    if not cues_path.is_file():
        print(f"synth: missing {cues_path}", file=sys.stderr)
        return 3
    all_cues = json.loads(cues_path.read_text(encoding="utf-8"))["cues"]
    order = [c["id"] for c in all_cues]
    cues = [c for c in all_cues if c["id"] == args.only] if args.only else all_cues
    if not cues:
        print(f"synth: no cue {args.only} in {cues_path}", file=sys.stderr)
        return 1
    problem = check_models(args.data, PINS)
    if problem:
        print(problem, file=sys.stderr)
        return 3
    voice_dir = args.run / "voice"
    durations_path = voice_dir / "durations.json"
    phonemes_path = voice_dir / "phonemes.txt"
    old_records: list[dict[str, Any]] = []
    old_phonemes = ""
    if args.only:  # keep the other cues' records when redoing one
        if not (durations_path.is_file() and phonemes_path.is_file()):
            print("synth: --only needs a full synth run first", file=sys.stderr)
            return 3
        old = json.loads(durations_path.read_text(encoding="utf-8"))
        if (old["voice"], old["speed"]) != (args.voice, args.speed):
            print(
                "synth: --only must use the voice and speed of the full run",
                file=sys.stderr,
            )
            return 1
        old_records = old["cues"]
        old_phonemes = phonemes_path.read_text(encoding="utf-8")
    voice_dir.mkdir(exist_ok=True)
    records, phonemes = synthesize(cues, args.data, voice_dir, args.voice, args.speed)
    merged = merge_records(old_records, records, order)
    write_json(durations_path, durations_doc(args.voice, args.speed, merged))
    phonemes_path.write_text(
        merge_phonemes(old_phonemes, phonemes, order), encoding="utf-8"
    )
    for rec in records:
        print(f"synth: {rec['id']} {rec['duration']:.3f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
