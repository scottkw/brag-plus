#!/usr/bin/env python3
"""Re-open a finished brag-plus run: say which stages a change makes stale.

  reopen.py list --root ROOT
                    the runs under ROOT/brag-plus-runs, newest first
  reopen.py open --run RUN
                    migrate a Phase 2 run and baseline it: record what fed each stage,
                    but only where every recorded artifact still matches its sha256 and
                    the voice on disk is the recorded voice; run this BEFORE any change
  reopen.py plan --run RUN [--json]
                    one row per required stage in DAG order: stage, shape, state
                    (fresh | stale | missing | unknown | dropped), reasons, artifacts
                    changed on disk, and the action that brings it up to date

run.json is only ever read through manifest.py (schema 1 migrates in memory) and written
through its write_doc. Exit codes: 0 ok, 1 invalid run.json, 2 usage, 3 run.json
missing.
Standard library only.
"""

import argparse
import importlib.util
import json
import re
import sys
from pathlib import Path
from types import ModuleType
from typing import Any


def _load(name: str) -> ModuleType:
    path = Path(__file__).resolve().parent / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"{name}_for_reopen", path)
    if spec is None or spec.loader is None:
        raise ValueError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


manifest = _load("manifest")
stages = _load("stages")


def abs_dir(value: str) -> Path:
    path = Path(value)
    if not path.is_absolute() or not path.is_dir():
        raise argparse.ArgumentTypeError(f"not an absolute existing directory: {value}")
    return path


def table_of(header: list[str], body: list[list[str]]) -> str:
    widths = [max(len(line[i]) for line in [header, *body]) for i in range(len(header))]
    return "\n".join(
        "  ".join(cell.ljust(widths[i]) for i, cell in enumerate(line)).rstrip()
        for line in [header, *body]
    )


def table(rows: list[dict[str, Any]]) -> str:
    header = ["stage", "shape", "state", "why", "changed on disk", "action"]
    body = [
        [
            r["name"],
            r["shape"] or "-",
            r["state"],
            "; ".join(r["reasons"]) or "-",
            ", ".join(r["modified"]) or "-",
            r["action"] or "-",
        ]
        for r in rows
    ]
    return table_of(header, body)


def baseline(run: Path, doc: dict[str, Any]) -> list[tuple[str, str]]:
    """Fill inputs and input_hash on done stages that have none, where that is safe.

    Returns (stage label, "baselined" | "kept" | "unknown: <reason>") in DAG order.
    """
    iv = doc["interview"]
    idents = stages.required(doc)
    unknown: set[tuple[str, str | None]] = set()
    out: list[tuple[str, str]] = []
    for name, shape in idents:
        label = name + (f"@{shape}" if shape else "")
        rec = stages.record(doc, name, shape)
        if rec is None or rec["status"] != "done":
            out.append((label, "not recorded as done"))
            continue
        if rec["input_hash"] is not None:
            out.append((label, "kept"))
            continue
        reason = None
        ups = [u for u in stages.upstream_of(name, shape, idents) if u in unknown]
        if name in stages.INPUT_STAGES:
            reason = "the files it was built from were not recorded"
        elif changed := stages.modified_artifacts(run, rec):
            reason = f"artifact changed on disk: {', '.join(changed)}"
        elif name == "voice" and (
            (disk := stages.voice_on_disk(run))
            != (iv["voice"]["provider"], iv["voice"]["voice"])
        ):
            on_disk = "missing" if disk is None else f"{disk[0]}:{disk[1]}"
            want = f"{iv['voice']['provider']}:{iv['voice']['voice']}"
            reason = f"voice on disk is {on_disk}, the recorded choice is {want}"
        elif ups:
            reason = "upstream " + ", ".join(u[0] for u in ups) + " is unknown"
        if reason is not None:
            unknown.add((name, shape))
            out.append((label, f"unknown: {reason}"))
            continue
        inputs = stages.inputs_for(run, doc, name, shape, [])
        rec["inputs"] = inputs
        rec["input_hash"] = stages.input_hash(name, shape, inputs)
        out.append((label, "baselined"))
    return out


def cmd_open(args: argparse.Namespace) -> int:
    doc = manifest.read_doc(args.run)
    results = baseline(args.run, doc)
    manifest.write_doc(args.run, doc)  # one write; also stores a migrated schema 2
    width = max((len(label) for label, _ in results), default=0)
    for label, verdict in results:
        print(f"{label.ljust(width)}  {verdict}")
    left = sum(v.startswith("unknown") for _, v in results)
    print(f"{left} stage(s) stay unknown and will be re-run" if left else "baseline ok")
    return 0


def run_row(run: Path) -> list[str]:
    try:
        doc = manifest.read_doc(run)
    except (manifest.ManifestError, ValueError, FileNotFoundError) as exc:
        dated = re.fullmatch(r"(\d{4}-\d{2}-\d{2})-(.+)", run.name)
        created, slug = dated.groups() if dated else ("-", run.name)
        return [created, slug, f"unreadable: {exc}", "-", "-", "-", str(run)]
    iv = doc["interview"]
    series = "-"
    if iv is not None:
        series = "yes" if iv["series"] else "no"
    parent = run / "series.json"
    if parent.is_file():
        try:
            clips = json.loads(parent.read_text(encoding="utf-8")).get("clips")
        except (
            OSError,
            ValueError,
            AttributeError,
        ):  # one bad run must not hide the rest
            clips = None
            series += " (series.json unreadable)"
        if isinstance(clips, list):
            series = f"yes, {len(clips)} clips"
    done = [
        s["name"]
        for s in doc["stages"]
        if s["status"] == "done" and s["name"] in stages.ORDER
    ]
    last = max(done, key=stages.ORDER.index, default="-")
    voice = "-" if iv is None else f"{iv['voice']['provider']}:{iv['voice']['voice']}"
    formats = "-" if iv is None else ",".join(iv["formats"])
    return [doc["created"], doc["slug"], formats, voice, series, last, str(run)]


def cmd_list(args: argparse.Namespace) -> int:
    runs = sorted((args.root / manifest.RUNS_DIR).glob("*/run.json"))
    rows = [run_row(path.parent) for path in runs]
    rows.sort(key=lambda r: r[1])
    rows.sort(key=lambda r: r[0], reverse=True)  # newest first, then by slug
    print(
        table_of(
            ["created", "slug", "formats", "voice", "series", "last stage", "path"],
            rows,
        )
    )
    return 0


def cmd_plan(args: argparse.Namespace) -> int:
    doc = manifest.read_doc(args.run)
    rows = stages.plan_rows(args.run, doc)
    if args.json:
        print(json.dumps(rows, indent=2, sort_keys=True))
    else:
        print(table(rows))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("list", help="runs under ROOT/brag-plus-runs, newest first")
    p.add_argument("--root", type=abs_dir, required=True)
    p.set_defaults(func=cmd_list)
    p = sub.add_parser(
        "open", help="migrate and baseline a Phase 2 run; run before applying a change"
    )
    p.add_argument("--run", type=abs_dir, required=True)
    p.set_defaults(func=cmd_open)
    p = sub.add_parser("plan", help="which stages are stale, and what to run for each")
    p.add_argument("--run", type=abs_dir, required=True)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_plan)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(args.func(args))
    except FileNotFoundError as exc:
        print(f"reopen: {exc}", file=sys.stderr)
        return 3
    except (manifest.ManifestError, ValueError, KeyError) as exc:
        print(f"reopen: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
