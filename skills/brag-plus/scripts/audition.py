#!/usr/bin/env python3
"""Audition 3 to 6 voices by ear, each speaking the video's real first line.

lineup  writes RUN/audition/lineup.json (4 Kokoro voices, plus up to 2 ElevenLabs
        premade voices when a key is set and RUN/voice/elevenlabs-voices.json exists)
        and prints the numbered list with the ElevenLabs character count and cost.
make    writes RUN/audition/NN-<provider>-<voice>.wav through the production
        synthesis paths (synth.py for Kokoro, eleven.py's cache-keyed path for
        ElevenLabs, so the picked voice's first cue is then a cache hit). ElevenLabs
        samples are only made with --approved-chars equal to the characters they bill.
play    plays each sample with afplay in order and always lists every path.
pick    records lineup entry N as interview.voice in run.json.

Exit codes: 0 ok, 1 refusal or failure, 2 usage, 3 missing input or model,
4 ElevenLabs not configured. Standard library only (Kokoro runs inside synth.py).
"""

import argparse
import importlib.util
import json
import shutil
import subprocess
import sys
import time
import wave
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import Any

SCHEMA_VERSION = 1
KOKORO_VOICES = ("am_puck", "am_michael", "bm_george", "af_heart")
KOKORO_SPEED = 0.95
ELEVEN_SPEED = 1.0
MAX_ELEVEN = 2
PLAY_TIMEOUT = 30


def load_sibling(name: str) -> ModuleType:
    path = Path(__file__).resolve().parent / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"{name}_for_audition", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


synth = load_sibling("synth")
eleven = load_sibling("eleven")


def abs_dir(value: str) -> Path:
    path = Path(value)
    if not path.is_absolute() or not path.is_dir():
        raise argparse.ArgumentTypeError(f"not an absolute existing directory: {value}")
    return path


def first_cue(run: Path) -> dict[str, Any]:
    path = run / "cues.json"
    if not path.is_file():
        raise FileNotFoundError(f"missing {path}")
    cues = json.loads(path.read_text(encoding="utf-8"))["cues"]
    first: dict[str, Any] = cues[0]
    return first


def is_narrator(voice: dict[str, Any]) -> bool:
    labels = voice["labels"]
    uses = [str(v).lower() for k, v in labels.items() if "use" in k.lower()]
    return labels.get("gender") == "male" and any("narrat" in u for u in uses)


def eleven_picks(run: Path) -> list[dict[str, Any]]:
    """Two voices from the listing: male narration voices first, else listing order."""
    path = run / "voice" / "elevenlabs-voices.json"
    voices: list[dict[str, Any]] = json.loads(path.read_text(encoding="utf-8"))[
        "voices"
    ]
    preferred = [v for v in voices if is_narrator(v)]
    rest = [v for v in voices if v not in preferred]
    return (preferred + rest)[:MAX_ELEVEN]


def current_voice(run: Path) -> dict[str, Any]:
    interview = eleven.read_run(run)["interview"]
    if interview is None:
        raise ValueError("run.json has no interview yet")
    voice: dict[str, Any] = interview["voice"]
    return voice


def build_lineup(run: Path) -> tuple[dict[str, Any], str | None]:
    """(lineup document, a note for the user or None)."""
    cue = first_cue(run)
    voice = current_voice(run)
    model = (
        voice["model"] if voice["provider"] == "elevenlabs" else eleven.DEFAULT_MODEL
    )
    entries: list[dict[str, Any]] = [
        {
            "provider": "kokoro",
            "voice": v,
            "name": v.split("_", 1)[1].title(),
            "model": None,
        }
        for v in KOKORO_VOICES
    ]
    note = None
    if eleven.api_key():
        if (run / "voice" / "elevenlabs-voices.json").is_file():
            entries += [
                {
                    "provider": "elevenlabs",
                    "voice": v["voice_id"],
                    "name": v["name"],
                    "model": model,
                }
                for v in eleven_picks(run)
            ]
        else:
            note = "run eleven.py voices first to add ElevenLabs voices to the lineup"
    for n, entry in enumerate(entries, start=1):
        entry["n"] = n
    lineup = {"schema_version": SCHEMA_VERSION, "line": cue["text"], "entries": entries}
    return lineup, note


def eleven_chars(data: Path, run: Path, lineup: dict[str, Any]) -> int:
    """Characters the lineup's ElevenLabs samples would bill (uncached ones only)."""
    cue = {"id": first_cue(run)["id"], "text": lineup["line"]}
    total = 0
    for entry in lineup["entries"]:
        if entry["provider"] != "elevenlabs":
            continue
        items = eleven.plan_cues(
            data / "cache" / "elevenlabs",
            run / "audition",
            [cue],
            entry["voice"],
            entry["model"],
            ELEVEN_SPEED,
            {},
        )
        total += eleven.billable(items)
    return total


def read_lineup(path: Path) -> dict[str, Any]:
    """lineup.json, re-validated: make and pick build paths and requests from it."""
    doc = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(doc, dict):
        raise ValueError(f"{path.name}: not a lineup")
    entries = doc.get("entries")
    if not isinstance(doc.get("line"), str) or not isinstance(entries, list):
        raise ValueError(f"{path.name}: not a lineup")
    for entry in entries:
        n = entry.get("n") if isinstance(entry, dict) else None
        if not isinstance(n, int) or isinstance(n, bool) or not 0 < n < 100:
            raise ValueError(f"{path.name}: an entry has no valid number")
        if entry.get("provider") == "kokoro":
            ok = entry.get("voice") in KOKORO_VOICES and entry.get("model") is None
        elif entry.get("provider") == "elevenlabs":
            voice = entry.get("voice")
            ok = (
                isinstance(voice, str)
                and eleven.VOICE_ID.fullmatch(voice) is not None
                and entry.get("model") in eleven.PRICE_MICRO
            )
        else:
            ok = False
        if not ok or not isinstance(entry.get("name"), str):
            raise ValueError(
                f"{path.name}: entry {n} holds a voice or model it may not"
            )
    result: dict[str, Any] = doc
    return result


def cmd_lineup(args: argparse.Namespace, make_client: Callable[[str], Any]) -> int:
    lineup, note = build_lineup(args.run)
    (args.run / "audition").mkdir(exist_ok=True)
    eleven.write_json(args.run / "audition" / "lineup.json", lineup)
    print(f'Line: "{lineup["line"]}"')
    for entry in lineup["entries"]:
        print(f"{entry['n']}. {entry['provider']} {entry['name']} ({entry['voice']})")
    chars = eleven_chars(args.data, args.run, lineup)
    if any(e["provider"] == "elevenlabs" for e in lineup["entries"]):
        model = next(e["model"] for e in lineup["entries"] if e["model"])
        print(
            f"ElevenLabs samples bill {chars} characters, about "
            f"{eleven.cost_usd(chars, model)} USD ({eleven.PRICE_NOTE})."
        )
    if note:
        print(f"Note: {note}")
    return 0


def kokoro_sample(
    data: Path, audition: Path, cue: dict[str, Any], entry: dict[str, Any], speed: float
) -> Path:
    tmp = audition / f"tmp-{entry['voice']}"
    tmp.mkdir(parents=True, exist_ok=True)
    synth.synthesize([cue], data, tmp, entry["voice"], speed)
    dest = audition / f"{entry['n']:02d}-kokoro-{entry['voice']}.wav"
    shutil.copyfile(tmp / f"{cue['id']}.wav", dest)
    shutil.rmtree(tmp)
    return dest


def eleven_sample(
    client: Any,  # noqa: ANN401
    data: Path,
    audition: Path,
    cue: dict[str, Any],
    entry: dict[str, Any],
) -> Path:
    eleven.check_voice_id(entry["voice"])
    tmp = audition / f"tmp-{entry['voice']}"
    eleven.synthesize_cues(
        client,
        data / "cache" / "elevenlabs",
        [cue],
        entry["voice"],
        entry["model"],
        ELEVEN_SPEED,
        tmp,
    )
    dest = audition / f"{entry['n']:02d}-elevenlabs-{entry['voice']}.wav"
    shutil.copyfile(tmp / f"{cue['id']}.wav", dest)
    shutil.rmtree(tmp)
    return dest


def cmd_make(args: argparse.Namespace, make_client: Callable[[str], Any]) -> int:
    audition = args.run / "audition"
    lineup_path = audition / "lineup.json"
    if not lineup_path.is_file():
        raise FileNotFoundError(f"missing {lineup_path}; run lineup first")
    lineup = read_lineup(lineup_path)
    cue = {"id": first_cue(args.run)["id"], "text": lineup["line"]}
    entries = lineup["entries"]
    wants_eleven = any(e["provider"] == "elevenlabs" for e in entries)
    paid = args.approved_chars is not None
    if paid:
        needed = eleven_chars(args.data, args.run, lineup)
        if needed != args.approved_chars:
            print(
                f"audition: refused, the ElevenLabs samples bill {needed} characters "
                f"but --approved-chars is {args.approved_chars}; nothing was made",
                file=sys.stderr,
            )
            return 1
        if needed and eleven.api_key() is None:
            print(eleven.NOT_CONFIGURED, file=sys.stderr)
            return 4
    problem = synth.check_models(args.data, synth.PINS)
    if problem:
        print(problem, file=sys.stderr)
        return 3
    voice = current_voice(args.run)
    speed = voice["speed"] if voice["provider"] == "kokoro" else KOKORO_SPEED
    key = eleven.api_key()
    client = make_client(key) if key and paid else None
    made: list[Path] = []
    for entry in entries:
        if entry["provider"] == "kokoro":
            made.append(kokoro_sample(args.data, audition, cue, entry, speed))
        elif paid:
            made.append(eleven_sample(client, args.data, audition, cue, entry))
    if wants_eleven and not paid:
        print("ElevenLabs samples skipped: not approved, Kokoro samples only")
    print("\n".join(str(p) for p in made))
    return 0


def samples(run: Path) -> list[Path]:
    return sorted((run / "audition").glob("[0-9][0-9]-*.wav"))


def wav_seconds(path: Path) -> float:
    with wave.open(str(path), "rb") as handle:
        return handle.getnframes() / handle.getframerate()


def played_aloud(path: Path) -> bool:
    """afplay exited 0 and took at least half the sample's length."""
    began = time.monotonic()
    try:
        done = subprocess.run(["afplay", str(path)], timeout=PLAY_TIMEOUT)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return done.returncode == 0 and time.monotonic() - began >= wav_seconds(path) / 2


def cmd_play(args: argparse.Namespace, make_client: Callable[[str], Any]) -> int:
    files = samples(args.run)
    if not files:
        raise FileNotFoundError(
            f"no samples in {args.run / 'audition'}; run make first"
        )
    for i, path in enumerate(files):
        n = int(path.name[:2])
        if played_aloud(path):
            print(f"played {n} {path}")
        else:
            print(f"could not play aloud: {n} {path}")
        if i < len(files) - 1:
            time.sleep(args.gap)
    print("samples:")
    for path in files:
        print(f"{int(path.name[:2])} {path}")
    return 0


def cmd_pick(args: argparse.Namespace, make_client: Callable[[str], Any]) -> int:
    lineup_path = args.run / "audition" / "lineup.json"
    if not lineup_path.is_file():
        raise FileNotFoundError(f"missing {lineup_path}; run lineup first")
    entries = read_lineup(lineup_path)["entries"]
    chosen = next((e for e in entries if e["n"] == args.n), None)
    if chosen is None:
        print(f"audition: no entry {args.n}; pick 1 to {len(entries)}", file=sys.stderr)
        return 1
    doc = eleven.read_run(args.run)
    interview = doc["interview"]
    if interview is None:
        print("audition: run.json has no interview yet", file=sys.stderr)
        return 1
    if chosen["provider"] == "kokoro":
        old = interview["voice"]
        speed = old["speed"] if old["provider"] == "kokoro" else KOKORO_SPEED
        interview["voice"] = {
            "provider": "kokoro",
            "voice": chosen["voice"],
            "speed": speed,
            "model": None,
        }
    else:
        interview["voice"] = {
            "provider": "elevenlabs",
            "voice": chosen["voice"],
            "speed": ELEVEN_SPEED,
            "model": chosen["model"],
        }
    eleven.write_run(args.run, doc)
    print(f"picked {chosen['n']}: {chosen['provider']} {chosen['name']}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("lineup", "make"):
        p = sub.add_parser(name)
        p.add_argument("--data", type=abs_dir, required=True)
        p.add_argument("--run", type=abs_dir, required=True)
        if name == "make":
            p.add_argument("--approved-chars", type=int)
    play = sub.add_parser("play")
    play.add_argument("--run", type=abs_dir, required=True)
    play.add_argument("--gap", type=float, default=0.5)
    pick = sub.add_parser("pick")
    pick.add_argument("--run", type=abs_dir, required=True)
    pick.add_argument("--n", type=int, required=True)
    return parser


COMMANDS = {
    "lineup": cmd_lineup,
    "make": cmd_make,
    "play": cmd_play,
    "pick": cmd_pick,
}


def main(
    argv: list[str] | None = None,
    client_factory: Callable[[str], Any] | None = None,
) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(COMMANDS[args.command](args, client_factory or eleven.Client))
    except FileNotFoundError as exc:
        print(f"audition: {exc}", file=sys.stderr)
        return 3
    except (
        eleven.ElevenError,
        ValueError,
        subprocess.CalledProcessError,
        OSError,
    ) as exc:
        print(f"audition: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
