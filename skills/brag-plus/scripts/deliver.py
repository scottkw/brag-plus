#!/usr/bin/env python3
"""Gate, then copy the reviewed encode into RUN/deliver/ with posters and snippet.

--shape S (default 16:9) delivers that shape: it reads that shape's encode and review
folders, runs the gate for the same shape and names files <name><suffix> (<name>-9x16).
Runs review.py gate first; when it refuses, nothing is written. Then it re-runs
encode.py verify on the MP4 it ships, checks both posters against the hashes encode.py
recorded, refuses a caption file older than timing.json and scans the caption text for
URLs, domains, IPs and emails. The music and SFX credit is derived from the audio clips
comp/index.html actually plays; --music, --no-music and --sfx must agree with it or
delivery refuses. Never overwrites: the base name gets .r2, .r3 and so on.
Exit codes: 0 ok, 1 refusal or failure, 2 usage, 3 missing input. Standard library only.
"""

import argparse
import hashlib
import html
import importlib.util
import json
import os
import re
import shutil
import string
import subprocess
import sys
import tempfile
from pathlib import Path
from types import ModuleType
from typing import Any

SCHEMA_VERSION = 2
# No "--": the name lands inside an HTML comment in the snippet.
BASE_NAME = re.compile(r"(?!.*--)[A-Za-z0-9][A-Za-z0-9_-]*")
# src attributes of the audio clips scaffold.py writes (not data-src and the like).
COMPOSED_AUDIO = re.compile(r"""(?<![\w-])src=["']assets/(music|sfx)/([^"']+)["']""")
SUFFIXES = (".mp4", ".poster.webp", ".poster.jpg", ".vtt", ".embed.html", ".json")
# Page text beside the video, never in frames, narration or captions.
ELEVEN_CREDIT = "Voice: ElevenLabs (elevenlabs.io), non-commercial use"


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


def free_base(deliver: Path, base: str) -> str:
    candidate, n = base, 1
    while any((deliver / f"{candidate}{s}").exists() for s in SUFFIXES):
        n += 1
        candidate = f"{base}.r{n}"
    return candidate


def caption_leaks(skill: Path, vtt: Path) -> list[str]:
    """URL, domain, IP or email findings in the caption text (not header or times)."""
    spec = importlib.util.spec_from_file_location(
        "cues_for_deliver", skill / "scripts" / "cues.py"
    )
    if spec is None or spec.loader is None:
        raise ValueError(f"cannot load {skill / 'scripts' / 'cues.py'}")
    cues = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cues)
    lines = vtt.read_text(encoding="utf-8").splitlines()
    text = "\n".join(ln for ln in lines if ln != "WEBVTT" and "-->" not in ln)
    found: list[str] = cues.leaks(text)
    return found


def shipped_problems(
    skill: Path, run: Path, encode: dict[str, Any], shape: str = "16:9"
) -> list[str]:
    """Reasons the files about to ship are not the ones encode.py and timing.py made."""
    problems: list[str] = []
    encode_dir = shapes.paths(run, shape)["encode"]
    verify = subprocess.run(
        [
            sys.executable,
            "-I",
            str(skill / "scripts" / "encode.py"),
            "verify",
            str(encode_dir / "web.mp4"),
            "--expect-duration",
            str(encode["duration"]),
        ],
        capture_output=True,
        text=True,
    )
    if verify.returncode != 0:
        problems.append(f"encode.py verify refused the MP4:\n{verify.stderr.rstrip()}")
    for name, key in (
        ("poster.webp", "poster_webp_sha256"),
        ("poster.jpg", "poster_jpg_sha256"),
    ):
        if sha256_file(encode_dir / name) != encode.get(key):
            problems.append(f"{name} differs from the poster encode.py wrote")
    vtt, timing = run / "captions.vtt", run / "timing.json"
    if vtt.stat().st_mtime_ns < timing.stat().st_mtime_ns:
        problems.append("captions.vtt is older than timing.json (run timing.py vtt)")
    if leaks := caption_leaks(skill, vtt):
        problems.append(f"captions.vtt holds {', '.join(leaks)}")
    return problems


def composed_assets(run: Path, shape: str = "16:9") -> tuple[list[str], list[str]]:
    """Music and SFX manifest paths the shape's composition actually plays."""
    text = (shapes.paths(run, shape)["comp"] / "index.html").read_text(encoding="utf-8")
    found = [(kind, html.unescape(name)) for kind, name in COMPOSED_AUDIO.findall(text)]
    music = [f"music/{name}" for kind, name in found if kind == "music"]
    sfx = [f"sfx/{name}" for kind, name in found if kind == "sfx"]
    return music, sfx


def credits(skill: Path, music: list[str], sfx_files: list[str]) -> list[str]:
    """Attribution strings verbatim from manifest.json: track first, then SFX."""
    records = {
        a["path"]: a
        for a in json.loads((skill / "assets" / "manifest.json").read_text())["assets"]
    }
    out: list[str] = []
    for kind, paths in (("music", music), ("sfx", sfx_files)):
        for path in paths:
            if path not in records or records[path]["kind"] != kind:
                raise ValueError(f"not a {kind} asset in manifest.json: {path}")
            if records[path]["attribution"] not in out:
                out.append(records[path]["attribution"])
    return out


def composed_credits(
    skill: Path,
    run: Path,
    music_flag: str | None,
    sfx_flag: list[str],
    shape: str = "16:9",
) -> tuple[str | None, list[str]]:
    """The credit comes from what was composed; the CLI flags are only a cross-check."""
    music, sfx = composed_assets(run, shape)
    if len(music) > 1:
        raise ValueError(f"the composition plays {len(music)} music tracks: {music}")
    if music != ([music_flag] if music_flag else []):
        raise ValueError(
            f"the composition plays music {music or 'none'} but the command says "
            f"{music_flag or '--no-music'}"
        )
    if sorted(set(sfx)) != sorted(set(sfx_flag)):
        raise ValueError(
            f"the composition plays sound effects {sorted(set(sfx))} but the command "
            f"lists {sorted(set(sfx_flag))}"
        )
    return (music[0] if music else None), credits(skill, music, sfx)


def eleven_credit(skill: Path, run: Path) -> tuple[str | None, list[str]]:
    """(refusal reason or None, extra credit lines) for an ElevenLabs-voiced run.

    The provider comes from the audio's own record (voice/durations.json). Only a
    confirmed commercial plan ships without a word; a recorded non-commercial
    acknowledgement ships with a credit line; anything else is refused.
    """
    durations = run / "voice" / "durations.json"
    try:
        if not durations.is_file():
            return None, []
        provider = json.loads(durations.read_text(encoding="utf-8")).get("provider")
        if provider != "elevenlabs":
            return None, []
        spec = importlib.util.spec_from_file_location(
            "manifest_for_deliver", skill / "scripts" / "manifest.py"
        )
        if spec is None or spec.loader is None:
            raise ValueError("cannot load manifest.py")
        manifest = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(manifest)
        block = manifest.read_doc(run)["elevenlabs"]
    except Exception as exc:  # ManifestError is not a ValueError; refuse on any
        return f"cannot confirm the ElevenLabs plan: {exc}", []
    if block is not None and block["commercial"] == "commercial":
        return None, []
    if block is not None and block["commercial_ack"] == "non-commercial":
        return None, [ELEVEN_CREDIT]
    return (
        "the voice is ElevenLabs and the plan is not confirmed commercial; ask the "
        "user to switch to Kokoro or acknowledge non-commercial use "
        "(eleven.py ack --non-commercial)",
        [],
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skill", type=abs_dir, required=True)
    parser.add_argument("--run", type=abs_dir, required=True)
    parser.add_argument("--name", required=True)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--music")
    group.add_argument("--no-music", action="store_true")
    parser.add_argument("--sfx", type=abs_file)
    parser.add_argument("--shape", choices=shapes.CHOICES, default="16:9")
    args = parser.parse_args(argv)
    if not BASE_NAME.fullmatch(args.name):
        parser.error(f"--name must match {BASE_NAME.pattern}")

    run = args.run
    refusal, voice_credit = eleven_credit(args.skill, run)
    if refusal:
        print(f"deliver: refused, nothing delivered: {refusal}", file=sys.stderr)
        return 1
    shape = shapes.get(args.shape)
    folders = shapes.paths(run, args.shape)
    gate = subprocess.run(
        [
            sys.executable,
            "-I",
            str(args.skill / "scripts" / "review.py"),
            "gate",
            "--run",
            str(run),
            "--shape",
            args.shape,
        ],
        capture_output=True,
        text=True,
    )
    if gate.returncode != 0:
        print(
            f"deliver: review gate refused (exit {gate.returncode})\n{gate.stderr}",
            file=sys.stderr,
            end="",
        )
        return 1

    sources = {
        ".mp4": folders["encode"] / "web.mp4",
        ".poster.webp": folders["encode"] / "poster.webp",
        ".poster.jpg": folders["encode"] / "poster.jpg",
        ".vtt": run / "captions.vtt",
    }
    missing = [str(p) for p in sources.values() if not p.is_file()]
    if missing:
        print("deliver: missing " + ", ".join(missing), file=sys.stderr)
        return 3
    review_text = (folders["review"] / "review.txt").read_text(encoding="utf-8")
    reviewed = re.search(
        r"^encode_sha256:\s*([0-9a-f]{64})\s*$", review_text, re.MULTILINE
    )
    if reviewed is None:
        print("deliver: review.txt has no encode_sha256", file=sys.stderr)
        return 1

    try:
        encode = json.loads(
            (folders["encode"] / "encode.json").read_text(encoding="utf-8")
        )
        if problems := shipped_problems(args.skill, run, encode, args.shape):
            print(
                "deliver: refused, nothing delivered:\n"
                + "\n".join(f"deliver: {p}" for p in problems),
                file=sys.stderr,
            )
            return 1
    except (OSError, ValueError, KeyError) as exc:
        print(f"deliver: cannot check the shipped files: {exc!r}", file=sys.stderr)
        return 1
    try:
        sfx_entries: list[dict[str, Any]] = (
            json.loads(args.sfx.read_text()) if args.sfx else []
        )
        music, credit_lines = composed_credits(
            args.skill, run, args.music, [e["file"] for e in sfx_entries], args.shape
        )
        credit_lines += voice_credit
    except (OSError, ValueError, KeyError) as exc:
        print(f"deliver: cannot build the credits: {exc!r}", file=sys.stderr)
        return 1
    deliver = run / "deliver"
    deliver.mkdir(exist_ok=True)
    base = free_base(deliver, args.name + shape["suffix"])

    files: dict[str, dict[str, Any]] = {}
    written: list[Path] = []
    try:
        for suffix, src in sources.items():
            dest = deliver / f"{base}{suffix}"
            if dest.exists():
                raise FileExistsError(f"refusing to overwrite {dest}")
            shutil.copyfile(src, dest)
            written.append(dest)
            if sha256_file(dest) != sha256_file(src):
                raise ValueError(f"copy of {src.name} differs from its source")
        if sha256_file(deliver / f"{base}.mp4") != reviewed.group(1):
            raise ValueError("delivered MP4 differs from the reviewed encode")
        template = string.Template(
            (args.skill / "assets" / "embed.template.html").read_text(encoding="utf-8")
        )
        embed = deliver / f"{base}.embed.html"
        embed.write_text(
            template.substitute(
                poster=html.escape(f"{base}.poster.webp"),
                poster_jpg=html.escape(f"{base}.poster.jpg"),
                video=html.escape(f"{base}.mp4"),
                captions=html.escape(f"{base}.vtt"),
                credit=" ".join(html.escape(line) for line in credit_lines),
                width=shape["width"],
                height=shape["height"],
            ),
            encoding="utf-8",
        )
        written.append(embed)
        for path in written:
            files[path.name] = {
                "name": path.name,
                "sha256": sha256_file(path),
                "bytes": path.stat().st_size,
            }
        meta = deliver / f"{base}.json"
        written.append(meta)
        write_json(
            meta,
            {
                "schema_version": SCHEMA_VERSION,
                "base": base,
                "shape": args.shape,
                "files": files,
                "loudness": encode["loudness"],
                "review_sha256": sha256_file(folders["review"] / "review.txt"),
                "music": music,
                "credits": credit_lines,
            },
        )
    except (OSError, ValueError, KeyError) as exc:
        for path in written:  # leave nothing half-delivered
            path.unlink(missing_ok=True)
        print(f"deliver: failed, nothing delivered: {exc!r}", file=sys.stderr)
        return 1
    print(base)
    return 0


if __name__ == "__main__":
    sys.exit(main())
