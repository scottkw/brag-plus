#!/usr/bin/env python3
"""Create and update RUN/run.json, the single record of one brag-plus run.

run.json schema (schema_version 3; reopen.py and stages.py read it from here):

    {
      "schema_version": 3,
      "slug": str,                  # a-z, 0-9, hyphen; at most 40 chars
      "created": "YYYY-MM-DD",
      "interview": null | {
        "topic": str,
        "tone": default|polished|yc-parody|chaotic|deadpan|cinematic|app-store|freeform,
        "tone_words": str (tone is freeform) | null,
        "visual_mode": mockup|screenshots|vm,
        "voice": {"provider": kokoro|elevenlabs, "voice": str, "speed": number > 0,
                  "model": null (kokoro) | eleven_v4 | eleven_multilingual_v2},
        "length_s": number > 0 (no upper bound),
        "formats": non-empty list of unique "16:9"|"9:16"|"1:1" (first is built first),
        "series": bool,
        "site_url": https URL without userinfo | null   # the only place a URL lives
      },
      "resolved": null | {"data_dir": str,
                          "tools": {id: {"status": str, "detail": str}}},
      "elevenlabs": null | {"tier", "status", "commercial", "commercial_ack",
                            "chars_before", "chars_after"},
      "series_clip": null | {"index": int >= 1, "id": slug of at most 24 chars},
      "wiring": null | {"target": RELPATH, "plan_id", "base_sha256",
                        "applied_sha256", "copied": [RELPATH, ...]},
      "leaks": [{"shape": "16:9"|"9:16"|"1:1", "encode_sha256": hex, "hit": "L01",
                 "kind": token|email|url|path|personal|ip|host|domain,
                 "excerpt": str (1 to 48 chars, never the full text),
                 "text_sha256": hex, "choice": accept|mask|recapture,
                 "decided": "YYYY-MM-DD"}],   # written only by frame_scan.py decide
      "stages": [{"name": str, "shape": null | "16:9"|"9:16"|"1:1",
                  "status": done|failed|skipped, "note": str | null,
                  "artifacts": [{"path": RELPATH, "sha256": hex, "bytes": int}],
                  "inputs": null | {key: sha256 or "absent"}, "input_hash": hex | null}]
    }

A leaks record is unique by (shape, encode_sha256, hit); a decision for an earlier
encode stays as history. The list may be empty, never null.

A stage is unique by (name, shape); compose, render, encode, review, deliver and player
carry a shape, every other stage carries null. `record` (Phase 5, the VM take stage) is
required only when interview.visual_mode is vm; a record on any other run still
validates. For a done stage, `inputs` and
`input_hash` come from stages.py: what fed the stage, so reopen.py can tell what is
stale.

Schema 1 (Phase 2) documents and interview answer files still open: `migrate()` turns
`format: X` into `formats: [X]`, adds `voice.model`, the three null blocks, and each
stage's `shape` (16:9 for per-shape names), `inputs` and `input_hash` (null), in memory;
the next write stores the current schema. Schema 2 documents gain `leaks: []` the same
way (schema 3, Phase 4).

The interview object is read from a file (`--answers-file`), never from the command
line: topic, tone words and the site address are user or repo text, and text on a shell
line can break the quoting or run as a command. The file is deleted once run.json holds
the answers, because run.json is the only file allowed to hold the site address.

Every read and write validates the whole document; unknown keys anywhere are an
error. Writes are atomic. Exit codes: 0 ok, 1 invalid data (reason on stderr),
2 usage, 3 run.json missing. Standard library only.
"""

import argparse
import hashlib
import importlib.util
import json
import math
import os
import re
import sys
import tempfile
from datetime import date
from pathlib import Path
from types import ModuleType
from typing import Any, cast
from urllib.parse import urlsplit

SCHEMA_VERSION = 3
RUNS_DIR = "brag-plus-runs"
MAX_SLUG = 40
TONES = (
    "default",
    "polished",
    "yc-parody",
    "chaotic",
    "deadpan",
    "cinematic",
    "app-store",
    "freeform",
)
VISUAL_MODES = ("mockup", "screenshots", "vm")
PROVIDERS = ("kokoro", "elevenlabs")
FORMATS = ("16:9", "9:16", "1:1")
STAGE_NAMES = (
    "interview",
    "tools",
    "facts",
    "plan",
    "storyboard",
    "cues",
    "voice",
    "record",
    "timing",
    "compose",
    "render",
    "encode",
    "review",
    "deliver",
    "player",
    "wiring",
)
PER_SHAPE_STAGES = ("compose", "render", "encode", "review", "deliver", "player")
INPUT_STAGES = ("player", "wiring")  # stages whose inputs are given with --input
STAGE_STATUSES = ("done", "failed", "skipped")
TOOL_STATUSES = ("ok", "missing", "wrong-version", "blocked", "unsupported")
INTERVIEW_KEYS = (
    "topic",
    "tone",
    "tone_words",
    "visual_mode",
    "voice",
    "length_s",
    "formats",
    "series",
    "site_url",
)
ELEVEN_MODELS = ("eleven_v4", "eleven_multilingual_v2")
COMMERCIAL = ("commercial", "not_commercial", "unknown")
TOP_KEYS = (
    "schema_version",
    "slug",
    "created",
    "interview",
    "resolved",
    "elevenlabs",
    "series_clip",
    "wiring",
    "leaks",
    "stages",
)
LEAK_KINDS = ("token", "email", "url", "path", "personal", "ip", "host", "domain")
LEAK_CHOICES = ("accept", "mask", "recapture")
MAX_EXCERPT = 48
HIT_RE = re.compile(r"L[0-9]{2,3}")
SLUG_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
MAX_CLIP_ID = 24
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
SHA_RE = re.compile(r"[0-9a-f]{64}")


class ManifestError(Exception):
    """Invalid or unwritable data; the message is printed and the exit code is 1."""


class UsageError(ManifestError):
    """A flag combination the parser cannot reject; the exit code is 2."""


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


def make_slug(topic: str) -> str:
    slug = re.sub(r"-+", "-", re.sub(r"[^a-z0-9-]", "-", topic.lower())).strip("-")
    return slug[:MAX_SLUG].strip("-")


def _exact_keys(obj: object, keys: tuple[str, ...], where: str) -> dict[str, Any]:
    if not isinstance(obj, dict):
        raise ManifestError(f"{where}: must be an object")
    if set(obj) != set(keys):
        missing = sorted(set(keys) - set(obj))
        extra = sorted(set(obj) - set(keys))
        raise ManifestError(f"{where}: missing keys {missing}, unknown keys {extra}")
    return obj


def _string(value: object, where: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ManifestError(f"{where}: must be a non-empty string")
    return value


def _choice(value: object, options: tuple[str, ...], where: str) -> str:
    if not isinstance(value, str) or value not in options:
        raise ManifestError(f"{where}: must be one of {list(options)}")
    return value


def _positive(value: object, where: str) -> None:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or value <= 0
    ):
        raise ManifestError(f"{where}: must be a finite number greater than 0")


def _site_url(value: object) -> None:
    if value is None:
        return
    text = _string(value, "interview.site_url")
    parts = urlsplit(text)
    if parts.scheme != "https" or not parts.hostname or "@" in parts.netloc:
        raise ManifestError("interview.site_url: must be an https URL without userinfo")


def validate_interview(obj: object) -> None:
    iv = _exact_keys(obj, INTERVIEW_KEYS, "interview")
    _string(iv["topic"], "interview.topic")
    tone = _choice(iv["tone"], TONES, "interview.tone")
    if tone == "freeform":
        _string(iv["tone_words"], "interview.tone_words")
    elif iv["tone_words"] is not None:
        raise ManifestError(
            "interview.tone_words: must be null unless tone is freeform"
        )
    _choice(iv["visual_mode"], VISUAL_MODES, "interview.visual_mode")
    voice = _exact_keys(
        iv["voice"], ("provider", "voice", "speed", "model"), "interview.voice"
    )
    provider = _choice(voice["provider"], PROVIDERS, "interview.voice.provider")
    _string(voice["voice"], "interview.voice.voice")
    _positive(voice["speed"], "interview.voice.speed")
    if provider == "kokoro":
        if voice["model"] is not None:
            raise ManifestError("interview.voice.model: must be null for kokoro")
    else:
        _choice(voice["model"], ELEVEN_MODELS, "interview.voice.model")
    _positive(iv["length_s"], "interview.length_s")
    formats = iv["formats"]
    if not isinstance(formats, list) or not formats:
        raise ManifestError("interview.formats: must be a non-empty list")
    for shape in formats:
        _choice(shape, FORMATS, "interview.formats[]")
    if len(set(formats)) != len(formats):
        raise ManifestError("interview.formats: shapes must not repeat")
    if not isinstance(iv["series"], bool):
        raise ManifestError("interview.series: must be true or false")
    _site_url(iv["site_url"])


def validate_resolved(obj: object) -> None:
    res = _exact_keys(obj, ("data_dir", "tools"), "resolved")
    _string(res["data_dir"], "resolved.data_dir")
    if not isinstance(res["tools"], dict):
        raise ManifestError("resolved.tools: must be an object")
    for tool_id, rec in res["tools"].items():
        where = f"resolved.tools.{tool_id}"
        _string(tool_id, where)
        rec = _exact_keys(rec, ("status", "detail"), where)
        _choice(rec["status"], TOOL_STATUSES, f"{where}.status")
        if not isinstance(rec["detail"], str):
            raise ManifestError(f"{where}.detail: must be a string")


def _count(value: object, where: str) -> None:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise ManifestError(f"{where}: must be a non-negative integer")


def _sha(value: object, where: str) -> None:
    if not isinstance(value, str) or not SHA_RE.fullmatch(value):
        raise ManifestError(f"{where}: must be 64 lowercase hex characters")


def validate_elevenlabs(obj: object) -> None:
    keys = (
        *("tier", "status", "commercial", "commercial_ack"),
        *("chars_before", "chars_after"),
    )
    el = _exact_keys(obj, keys, "elevenlabs")
    _string(el["tier"], "elevenlabs.tier")
    _string(el["status"], "elevenlabs.status")
    _choice(el["commercial"], COMMERCIAL, "elevenlabs.commercial")
    if el["commercial_ack"] not in (None, "non-commercial"):
        raise ManifestError("elevenlabs.commercial_ack: must be null or non-commercial")
    for key in ("chars_before", "chars_after"):
        if el[key] is not None:
            _count(el[key], f"elevenlabs.{key}")


def validate_series_clip(obj: object) -> None:
    clip = _exact_keys(obj, ("index", "id"), "series_clip")
    if (
        not isinstance(clip["index"], int)
        or isinstance(clip["index"], bool)
        or clip["index"] < 1
    ):
        raise ManifestError("series_clip.index: must be an integer of at least 1")
    cid = clip["id"]
    if not isinstance(cid, str) or not SLUG_RE.fullmatch(cid) or len(cid) > MAX_CLIP_ID:
        raise ManifestError(
            f"series_clip.id: must be a-z, 0-9, hyphens, up to {MAX_CLIP_ID} characters"
        )


def _relative(value: object, where: str) -> None:
    text = _string(value, where)
    if text.startswith("/") or ".." in Path(text).parts:
        raise ManifestError(f"{where}: must be a relative path without '..'")


def validate_wiring(obj: object) -> None:
    keys = ("target", "plan_id", "base_sha256", "applied_sha256", "copied")
    wiring = _exact_keys(obj, keys, "wiring")
    _relative(wiring["target"], "wiring.target")
    for key in ("plan_id", "base_sha256", "applied_sha256"):
        _sha(wiring[key], f"wiring.{key}")
    if not isinstance(wiring["copied"], list):
        raise ManifestError("wiring.copied: must be an array")
    for item in wiring["copied"]:
        _string(item, "wiring.copied[]")


def validate_leaks(obj: object) -> None:
    if not isinstance(obj, list):
        raise ManifestError("leaks: must be an array")
    keys = (
        *("shape", "encode_sha256", "hit", "kind", "excerpt"),
        *("text_sha256", "choice", "decided"),
    )
    seen: set[tuple[str, str, str]] = set()
    for i, rec in enumerate(obj):
        where = f"leaks[{i}]"
        rec = _exact_keys(rec, keys, where)
        shape = _choice(rec["shape"], FORMATS, f"{where}.shape")
        _sha(rec["encode_sha256"], f"{where}.encode_sha256")
        hit = rec["hit"]
        if not isinstance(hit, str) or not HIT_RE.fullmatch(hit):
            raise ManifestError(f"{where}.hit: must look like L01")
        _choice(rec["kind"], LEAK_KINDS, f"{where}.kind")
        excerpt = _string(rec["excerpt"], f"{where}.excerpt")
        if len(excerpt) > MAX_EXCERPT:
            raise ManifestError(f"{where}.excerpt: at most {MAX_EXCERPT} characters")
        _sha(rec["text_sha256"], f"{where}.text_sha256")
        _choice(rec["choice"], LEAK_CHOICES, f"{where}.choice")
        if not isinstance(rec["decided"], str) or not DATE_RE.fullmatch(rec["decided"]):
            raise ManifestError(f"{where}.decided: must be YYYY-MM-DD")
        ident = (shape, rec["encode_sha256"], hit)
        if ident in seen:
            raise ManifestError(f"{where}: {hit} is decided twice for one encode")
        seen.add(ident)


def validate_stage(obj: object, index: int) -> None:
    where = f"stages[{index}]"
    keys = ("name", "shape", "status", "note", "artifacts", "inputs", "input_hash")
    st = _exact_keys(obj, keys, where)
    name = _choice(st["name"], STAGE_NAMES, f"{where}.name")
    if name in PER_SHAPE_STAGES:
        _choice(st["shape"], FORMATS, f"{where}.shape")
    elif st["shape"] is not None:
        raise ManifestError(f"{where}.shape: must be null for {name}")
    _choice(st["status"], STAGE_STATUSES, f"{where}.status")
    if st["note"] is not None and not isinstance(st["note"], str):
        raise ManifestError(f"{where}.note: must be a string or null")
    if not isinstance(st["artifacts"], list):
        raise ManifestError(f"{where}.artifacts: must be an array")
    for j, art in enumerate(st["artifacts"]):
        w = f"{where}.artifacts[{j}]"
        art = _exact_keys(art, ("path", "sha256", "bytes"), w)
        _string(art["path"], f"{w}.path")
        _sha(art["sha256"], f"{w}.sha256")
        _count(art["bytes"], f"{w}.bytes")
    inputs = st["inputs"]
    if inputs is not None:
        if not isinstance(inputs, dict):
            raise ManifestError(f"{where}.inputs: must be an object or null")
        for key, value in inputs.items():
            _string(key, f"{where}.inputs key")
            _string(value, f"{where}.inputs.{key}")
    if st["input_hash"] is not None:
        _sha(st["input_hash"], f"{where}.input_hash")
    if (inputs is None) != (st["input_hash"] is None):
        raise ManifestError(f"{where}: inputs and input_hash are both set or both null")


def validate(doc: object) -> dict[str, Any]:
    top = _exact_keys(doc, TOP_KEYS, "run.json")
    if top["schema_version"] != SCHEMA_VERSION or isinstance(
        top["schema_version"], bool
    ):
        raise ManifestError(f"schema_version: must be {SCHEMA_VERSION}")
    slug = top["slug"]
    if not isinstance(slug, str) or not SLUG_RE.fullmatch(slug) or len(slug) > MAX_SLUG:
        raise ManifestError("slug: must be a-z, 0-9 and hyphens, at most 40 characters")
    if not isinstance(top["created"], str) or not DATE_RE.fullmatch(top["created"]):
        raise ManifestError("created: must be YYYY-MM-DD")
    if top["interview"] is not None:
        validate_interview(top["interview"])
    if top["resolved"] is not None:
        validate_resolved(top["resolved"])
    for key, check in (
        ("elevenlabs", validate_elevenlabs),
        ("series_clip", validate_series_clip),
        ("wiring", validate_wiring),
    ):
        if top[key] is not None:
            check(top[key])
    validate_leaks(top["leaks"])
    if not isinstance(top["stages"], list):
        raise ManifestError("stages: must be an array")
    seen: set[tuple[str, str | None]] = set()
    for i, stage in enumerate(top["stages"]):
        validate_stage(stage, i)
        ident = (stage["name"], stage["shape"])
        if ident in seen:
            raise ManifestError(f"stages[{i}]: {ident[0]}@{ident[1]} is recorded twice")
        seen.add(ident)
    return top


def write_doc(run: Path, doc: dict[str, Any]) -> None:
    validate(doc)
    path = run / "run.json"
    text = json.dumps(doc, indent=2, sort_keys=True) + "\n"
    fd, tmp = tempfile.mkstemp(dir=run, prefix="run.json", suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(text)
    os.chmod(tmp, 0o644)  # mkstemp makes 0600
    os.replace(tmp, path)


def _migrate_interview(iv: object) -> None:
    """Schema 1 to 2 for an interview object, in place; bad data is left to validate."""
    if not isinstance(iv, dict):
        return
    if "format" in iv and "formats" not in iv:
        iv["formats"] = [iv.pop("format")]
    voice = iv.get("voice")
    if isinstance(voice, dict) and "model" not in voice:
        voice["model"] = "eleven_v4" if voice.get("provider") == "elevenlabs" else None


def migrate(doc: object) -> object:
    """A schema 1 or 2 document as schema 3 (a copy); anything else is returned as is.

    Never repairs: a document with bad data still fails validate().
    """
    if not isinstance(doc, dict) or type(doc.get("schema_version")) is not int:
        return doc
    if doc["schema_version"] not in (1, 2):
        return doc
    out = cast("dict[str, Any]", json.loads(json.dumps(doc)))
    if out["schema_version"] == 1:
        _migrate_interview(out.get("interview"))
        for key in ("elevenlabs", "series_clip", "wiring"):
            out.setdefault(key, None)
        if isinstance(out.get("stages"), list):
            for st in out["stages"]:
                if isinstance(st, dict):
                    per_shape = st.get("name") in PER_SHAPE_STAGES
                    st.setdefault("shape", "16:9" if per_shape else None)
                    st.setdefault("inputs", None)
                    st.setdefault("input_hash", None)
    out["schema_version"] = SCHEMA_VERSION
    out.setdefault("leaks", [])
    return out


def read_doc(run: Path) -> dict[str, Any]:
    try:
        text = (run / "run.json").read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"no run.json in {run}") from exc
    try:
        return validate(migrate(json.loads(text)))
    except ValueError as exc:  # json.JSONDecodeError
        raise ManifestError(f"run.json: not valid JSON: {exc}") from exc


def read_answers(path: Path) -> dict[str, Any]:
    """The validated interview object from a file; the caller deletes the file."""
    try:
        answers = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:  # json.JSONDecodeError and UnicodeDecodeError
        raise ManifestError(f"{path.name}: not valid JSON: {exc}") from exc
    if isinstance(answers, dict) and "format" in answers and "formats" not in answers:
        _migrate_interview(answers)  # a schema-1 answers file
    validate_interview(answers)
    return cast("dict[str, Any]", answers)


def cmd_init(args: argparse.Namespace) -> int:
    if not DATE_RE.fullmatch(args.date):
        raise ManifestError(f"--date: must be YYYY-MM-DD, got {args.date}")
    try:
        date.fromisoformat(args.date)
    except ValueError as exc:
        raise ManifestError(f"--date: {exc}") from exc
    answers = read_answers(args.answers_file)
    slug = make_slug(answers["topic"])
    if not slug:
        raise ManifestError("topic has no letters or digits to make a folder name from")
    runs = args.root / RUNS_DIR
    runs.mkdir(exist_ok=True)
    # Runs hold unmasked screenshots and the scan's matched text: keep them out of git.
    ignore = runs / ".gitignore"
    if not ignore.exists():
        ignore.write_text("*\n", encoding="utf-8")
    base = f"{args.date}-{slug}"
    n = 1
    while True:
        run = runs / (base if n == 1 else f"{base}-{n}")
        try:
            run.mkdir()
            break
        except FileExistsError:
            n += 1
    write_doc(
        run,
        {
            "schema_version": SCHEMA_VERSION,
            "slug": slug,
            "created": args.date,
            "interview": answers,
            "resolved": None,
            "elevenlabs": None,
            "series_clip": None,
            "wiring": None,
            "leaks": [],
            "stages": [],
        },
    )
    args.answers_file.unlink()
    print(run)
    return 0


def cmd_interview(args: argparse.Namespace) -> int:
    doc = read_doc(args.run)
    doc["interview"] = read_answers(args.answers_file)
    write_doc(args.run, doc)
    args.answers_file.unlink()
    return 0


def parse_preflight(text: str, data: Path) -> dict[str, dict[str, str]]:
    """Parse the preflight.sh TSV: data_dir line, header, tool rows, summary line."""
    lines = text.splitlines()
    if len(lines) < 3 or not lines[0].startswith("data_dir\t"):
        raise ManifestError("preflight: first line must be 'data_dir<TAB><path>'")
    if os.path.normpath(lines[0].split("\t", 1)[1]) != os.path.normpath(str(data)):
        raise ManifestError("preflight: data_dir line does not match --data")
    if lines[1].split("\t") != ["id", "status", "size", "label", "detail"]:
        raise ManifestError("preflight: second line must be the id/status/... header")
    if not lines[-1].startswith("summary\t"):
        raise ManifestError("preflight: last line must be the summary line")
    tools: dict[str, dict[str, str]] = {}
    for line in lines[2:-1]:
        cells = line.split("\t")
        if len(cells) != 5:
            raise ManifestError(f"preflight: row needs 5 columns: {line!r}")
        if cells[0] in tools:
            raise ManifestError(f"preflight: tool id repeated: {cells[0]}")
        tools[cells[0]] = {"status": cells[1], "detail": cells[4]}
    return tools


def cmd_resolved(args: argparse.Namespace) -> int:
    doc = read_doc(args.run)
    tools = parse_preflight(args.preflight.read_text(encoding="utf-8"), args.data)
    doc["resolved"] = {"data_dir": str(args.data), "tools": tools}
    write_doc(args.run, doc)
    return 0


def artifact_record(run: Path, rel: str) -> dict[str, Any]:
    root = run.resolve()
    target = (root / rel).resolve()  # follows symlinks, so an escape lands outside root
    if not target.is_relative_to(root):
        raise ManifestError(f"artifact {rel}: resolves outside the run folder")
    if not target.is_file():
        raise ManifestError(f"artifact {rel}: not an existing file")
    data = target.read_bytes()
    return {
        "path": target.relative_to(root).as_posix(),
        "sha256": hashlib.sha256(data).hexdigest(),
        "bytes": len(data),
    }


def _load_stages() -> ModuleType:
    path = Path(__file__).resolve().parent / "stages.py"
    spec = importlib.util.spec_from_file_location("stages_for_manifest", path)
    if spec is None or spec.loader is None:
        raise ManifestError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def cmd_stage(args: argparse.Namespace) -> int:
    doc = read_doc(args.run)
    per_shape = args.name in PER_SHAPE_STAGES
    if args.shape is not None and not per_shape:
        raise UsageError(f"--shape: {args.name} is not a per-shape stage")
    if args.input and args.name not in INPUT_STAGES:
        raise UsageError(f"--input: only {' and '.join(INPUT_STAGES)} take inputs")
    shape = (args.shape or "16:9") if per_shape else None
    record: dict[str, Any] = {
        "name": args.name,
        "shape": shape,
        "status": args.status,
        "note": args.note,
        "artifacts": [artifact_record(args.run, rel) for rel in args.artifact],
        "inputs": None,
        "input_hash": None,
    }
    stages_mod = _load_stages() if args.status == "done" else None
    if stages_mod is not None and args.name in stages_mod.ORDER:
        extra = [artifact_record(args.run, rel)["path"] for rel in args.input]
        try:
            inputs = stages_mod.inputs_for(args.run, doc, args.name, shape, extra)
        except ValueError as exc:
            raise ManifestError(str(exc)) from exc
        record["inputs"] = inputs
        record["input_hash"] = stages_mod.input_hash(args.name, shape, inputs)
    stages: list[dict[str, Any]] = doc["stages"]
    for i, old in enumerate(stages):
        if (old["name"], old["shape"]) == (args.name, shape):
            stages[i] = record
            break
    else:
        stages.append(record)
    write_doc(args.run, doc)
    return 0


def cmd_show(args: argparse.Namespace) -> int:
    print(json.dumps(read_doc(args.run), indent=2, sort_keys=True))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser(
        "init", help="create the run folder and run.json from an interview file"
    )
    p.add_argument("--root", type=abs_dir, required=True)
    p.add_argument("--answers-file", type=abs_file, required=True)
    p.add_argument("--date", default=date.today().isoformat())
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("interview", help="record the answers in an interview file")
    p.add_argument("--run", type=abs_dir, required=True)
    p.add_argument("--answers-file", type=abs_file, required=True)
    p.set_defaults(func=cmd_interview)

    p = sub.add_parser("resolved", help="record tool status from a preflight TSV")
    p.add_argument("--run", type=abs_dir, required=True)
    p.add_argument("--data", type=abs_dir, required=True)
    p.add_argument("--preflight", type=abs_file, required=True)
    p.set_defaults(func=cmd_resolved)

    p = sub.add_parser("stage", help="record a finished stage and its artifacts")
    p.add_argument("--run", type=abs_dir, required=True)
    p.add_argument("--name", required=True)
    p.add_argument("--status", choices=STAGE_STATUSES, required=True)
    p.add_argument("--artifact", action="append", default=[])
    p.add_argument("--shape", choices=FORMATS, help="per-shape stages; default 16:9")
    p.add_argument(
        "--input", action="append", default=[], help="player and wiring: a source file"
    )
    p.add_argument("--note")
    p.set_defaults(func=cmd_stage)

    p = sub.add_parser("show", help="print the validated run.json")
    p.add_argument("--run", type=abs_dir, required=True)
    p.set_defaults(func=cmd_show)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(args.func(args))
    except FileNotFoundError as exc:
        print(f"manifest: {exc}", file=sys.stderr)
        return 3
    except UsageError as exc:
        print(f"manifest: {exc}", file=sys.stderr)
        return 2
    except ManifestError as exc:
        print(f"manifest: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
