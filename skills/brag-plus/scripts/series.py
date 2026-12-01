#!/usr/bin/env python3
"""Turn a parent run into clip runs, then ship the clips as one tabbed player.

  series.py init --run PARENT --clips-file FILE
        FILE is {"clips": [{"id", "title", "tab_label", "length_s"}]}: 2 to 8 clips.
        Makes PARENT/clips/NN-<id>/ (a schema-2 run each, with PARENT's facts.md)
        and PARENT/series.json. The clips file is deleted once the clips exist,
        but only when it sits directly inside PARENT; elsewhere it is left alone.
  series.py check --run PARENT --shape S
        Each clip's current delivery for S, its loudness, and the spread between clips.
  series.py player --skill SKILL --run PARENT --shape S [--base PATH]
        Runs check, then writes PARENT/deliver/series-<tag>[.rN]/ and prints its path.

A clip is a normal run, so every other script works on it unchanged. The player is
assets/player/player.js and player.css (copied byte for byte), the tabs markup
(series.html, every URL written as __BRAG_BASE__/<file> in series.json) and a JSON clip
list inside a script element of type application/json. Nothing is inline script or
style, so it works under script-src 'self'; style-src 'self'. Nothing is overwritten.
Exit codes: 0 ok, 1 refusal, 2 usage, 3 missing input. Standard library only.
"""

import argparse
import hashlib
import html
import importlib.util
import json
import math
import os
import re
import shutil
import statistics
import sys
import tempfile
from pathlib import Path
from types import ModuleType
from typing import Any

SCHEMA_VERSION = 1
TOKEN = "__BRAG_BASE__"
MIN_CLIPS, MAX_CLIPS = 2, 8
MAX_TITLE, MAX_LABEL = 60, 24
MAX_SPREAD_LU = 1.0  # [ASSUMED] clips of one series should not jump in loudness
MAX_TRUE_PEAK = -1.5
CLIP_DIR = re.compile(r"clips/\d{2}-[a-z0-9]+(?:-[a-z0-9]+)*")
# A path (/brag/slug/) or an https origin plus path; characters safe in HTML and JSON.
BASE_RE = re.compile(r"(?:https://[A-Za-z0-9.-]+)?(?:/[A-Za-z0-9._~-]+)*/?")
BASE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")  # a file name stem, no slash
DELIVERED = {
    "mp4": ".mp4",
    "poster_webp": ".poster.webp",
    "poster_jpg": ".poster.jpg",
    "vtt": ".vtt",
}


class Refusal(Exception):
    """A rule the input breaks; the message is printed and the exit code is 1."""


def load_sibling(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        f"{name}_for_series", Path(__file__).resolve().parent / f"{name}.py"
    )
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {name}.py next to this script")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


manifest = load_sibling("manifest")
shapes = load_sibling("shapes")
cues = load_sibling("cues")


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


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_json(path: Path, data: object) -> None:
    text = json.dumps(data, indent=2, sort_keys=True) + "\n"
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(text)
    os.chmod(tmp, 0o644)  # mkstemp makes 0600; deliverables must be readable
    os.replace(tmp, path)


def is_finite_positive(value: object) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
        and value > 0
    )


def text_problems(value: object, what: str, limit: int) -> list[str]:
    """Why a title or tab label cannot go into a page on the user's site."""
    if not isinstance(value, str) or not value.strip():
        return [f"{what}: must be a non-empty string"]
    problems: list[str] = []
    if len(value) > limit:
        problems.append(f"{what}: at most {limit} characters")
    if not value.isprintable():
        problems.append(f"{what}: no line breaks or control characters")
    if re.search(r"[<>{}]", value):
        problems.append(f"{what}: must not hold <, >, {{ or }}")
    if found := cues.leaks(value):
        problems.append(f"{what}: holds {', '.join(found)} (none shown anywhere)")
    return problems


def clip_problems(clip: object, where: str) -> list[str]:
    if not isinstance(clip, dict) or set(clip) != {
        "id",
        "title",
        "tab_label",
        "length_s",
    }:
        return [f"{where}: needs exactly id, title, tab_label and length_s"]
    problems: list[str] = []
    cid = clip["id"]
    if (
        not isinstance(cid, str)
        or not manifest.SLUG_RE.fullmatch(cid)
        or len(cid) > manifest.MAX_CLIP_ID
    ):
        problems.append(
            f"{where}.id: a-z, 0-9 and hyphens, up to {manifest.MAX_CLIP_ID} characters"
        )
    problems += text_problems(clip["title"], f"{where}.title", MAX_TITLE)
    problems += text_problems(clip["tab_label"], f"{where}.tab_label", MAX_LABEL)
    if not is_finite_positive(clip["length_s"]):
        problems.append(f"{where}.length_s: must be a finite number above 0")
    return problems


def read_clips_file(path: Path) -> list[dict[str, Any]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise Refusal(f"{path.name}: not valid JSON: {exc}") from exc
    if not isinstance(data, dict) or set(data) != {"clips"}:
        raise Refusal(f'{path.name}: must be {{"clips": [...]}}')
    clips = data["clips"]
    if not isinstance(clips, list) or not MIN_CLIPS <= len(clips) <= MAX_CLIPS:
        raise Refusal(f"{path.name}: needs {MIN_CLIPS} to {MAX_CLIPS} clips")
    problems: list[str] = []
    for i, clip in enumerate(clips, 1):
        problems += clip_problems(clip, f"clip {i}")
    if not problems:
        ids = [clip["id"] for clip in clips]
        if len(set(ids)) != len(ids):
            problems.append("clip ids must be unique")
    if problems:
        raise Refusal("\n".join(problems))
    return list(clips)


def cmd_init(args: argparse.Namespace) -> int:
    parent: Path = args.run
    doc = manifest.read_doc(parent)
    interview = doc["interview"]
    if interview is None or not interview["series"] or doc["series_clip"] is not None:
        raise Refusal("this run is not a series parent (interview.series is not true)")
    clips = read_clips_file(args.clips_file)
    facts = parent / "facts.md"
    if not facts.is_file():
        raise FileNotFoundError(f"no facts.md in {parent}")
    for leftover in (parent / "clips", parent / "series.json"):
        if leftover.exists():
            raise Refusal(
                f"{leftover.name} already exists; re-make a clip with reopen.py, "
                "never by running init again"
            )
    entries: list[dict[str, Any]] = []
    try:
        (parent / "clips").mkdir()
        for index, clip in enumerate(clips, 1):
            rel = f"clips/{index:02d}-{clip['id']}"
            folder = parent / rel
            folder.mkdir()
            child = json.loads(json.dumps(doc))  # a deep copy of the parent record
            # Cut the parent's part, not the clip id, so a long parent slug keeps
            # every child slug distinct.
            suffix = f"-{clip['id']}"
            child["slug"] = (
                doc["slug"][: manifest.MAX_SLUG - len(suffix)].strip("-") + suffix
            )
            child["interview"]["series"] = False
            child["interview"]["length_s"] = clip["length_s"]
            child["series_clip"] = {"index": index, "id": clip["id"]}
            child["wiring"] = None
            child["leaks"] = []  # a clip's privacy decisions are its own
            child["stages"] = []
            manifest.write_doc(folder, child)
            shutil.copyfile(facts, folder / "facts.md")
            entries.append(
                {
                    "index": index,
                    "id": clip["id"],
                    "title": clip["title"],
                    "tab_label": clip["tab_label"],
                    "dir": rel,
                }
            )
        write_json(
            parent / "series.json",
            {
                "schema_version": SCHEMA_VERSION,
                "slug": doc["slug"],
                "formats": interview["formats"],
                "clips": entries,
            },
        )
    except BaseException:
        shutil.rmtree(parent / "clips", ignore_errors=True)
        (parent / "series.json").unlink(missing_ok=True)
        raise
    # series.py is pre-approved: delete only the documented RUN/clips.json, never a
    # file elsewhere.
    if args.clips_file.resolve().parent == parent.resolve():
        args.clips_file.unlink()
    print("\n".join(str(parent / e["dir"]) for e in entries))
    return 0


def read_series(parent: Path) -> dict[str, Any]:
    """PARENT/series.json, re-validated: its text ends up in a public page."""
    path = parent / "series.json"
    if not path.is_file():
        raise FileNotFoundError(f"no series.json in {parent} (run series.py init)")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise Refusal(f"series.json: not valid JSON: {exc}") from exc
    keys = {"schema_version", "slug", "formats", "clips"}
    if not isinstance(data, dict) or set(data) != keys:
        raise Refusal("series.json: unexpected keys")
    problems: list[str] = []
    slug = data["slug"]
    if (
        not isinstance(slug, str)
        or not manifest.SLUG_RE.fullmatch(slug)
        or len(slug) > manifest.MAX_SLUG
    ):
        problems.append("series.json.slug: not a slug")
    formats = data["formats"]
    if (
        not isinstance(formats, list)
        or not formats
        or not all(isinstance(f, str) and f in shapes.CHOICES for f in formats)
    ):
        problems.append(f"series.json.formats: only {', '.join(shapes.CHOICES)}")
    if (
        not isinstance(data["clips"], list)
        or not MIN_CLIPS <= len(data["clips"]) <= MAX_CLIPS
    ):
        raise Refusal(f"series.json.clips: a list of {MIN_CLIPS} to {MAX_CLIPS} clips")
    for entry in data["clips"]:
        where = (
            f"series.json clip {entry.get('index') if isinstance(entry, dict) else '?'}"
        )
        if not isinstance(entry, dict) or set(entry) != {
            "index",
            "id",
            "title",
            "tab_label",
            "dir",
        }:
            problems.append(f"{where}: unexpected keys")
            continue
        problems += text_problems(entry["title"], f"{where}.title", MAX_TITLE)
        problems += text_problems(entry["tab_label"], f"{where}.tab_label", MAX_LABEL)
        if not isinstance(entry["id"], str) or not manifest.SLUG_RE.fullmatch(
            entry["id"]
        ):
            problems.append(f"{where}.id: not a clip id")
        if not isinstance(entry["dir"], str) or not CLIP_DIR.fullmatch(entry["dir"]):
            problems.append(f"{where}.dir: must be clips/NN-<id>")
    if problems:
        raise Refusal("\n".join(problems))
    result: dict[str, Any] = data
    return result


def find_stage(doc: dict[str, Any], name: str, shape: str) -> dict[str, Any] | None:
    for stage in doc["stages"]:
        if (stage["name"], stage["shape"]) == (name, shape):
            found: dict[str, Any] = stage
            return found
    return None


def read_delivery(
    parent: Path, entry: dict[str, Any], shape: str
) -> tuple[dict[str, Any] | None, list[str]]:
    """The clip's current delivery for `shape` from its own run.json, and its problems.

    Every delivered file is hashed against the deliver json, and that json against the
    artifact record, so a changed or swapped file is refused.
    """
    cid = entry["id"]
    clip_dir = (parent / entry["dir"]).resolve()
    if not clip_dir.is_relative_to((parent / "clips").resolve()):
        return None, [f"clip {cid}: folder is outside clips/"]
    try:
        doc = manifest.read_doc(clip_dir)
    except (manifest.ManifestError, FileNotFoundError) as exc:
        return None, [f"clip {cid}: {exc}"]
    stage = find_stage(doc, "deliver", shape)
    if stage is None or stage["status"] != "done":
        return None, [f"clip {cid}: no done deliver stage for {shape}"]
    records = [
        a for a in stage["artifacts"] if re.fullmatch(r"deliver/[^/]+\.json", a["path"])
    ]
    if len(records) != 1:
        return None, [f"clip {cid}: the deliver stage records no deliver json"]
    json_path = clip_dir / records[0]["path"]
    try:
        if sha256_file(json_path) != records[0]["sha256"]:
            return None, [f"clip {cid}: {json_path.name} changed since it was recorded"]
        meta = json.loads(json_path.read_text(encoding="utf-8"))
        base = meta["base"]
        if not isinstance(base, str) or not BASE_NAME.fullmatch(base):
            return None, [f"clip {cid}: {json_path.name} holds an unsafe base name"]
        files = meta["files"]
        lufs = float(meta["loudness"]["integrated_lufs"])
        peak = float(meta["loudness"]["true_peak_dbtp"])
        if meta["shape"] != shape:
            return None, [f"clip {cid}: {json_path.name} is for {meta['shape']}"]
        credits = [str(line) for line in meta["credits"]]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return None, [f"clip {cid}: cannot read {json_path.name}: {exc!r}"]
    names: dict[str, str] = {}
    problems: list[str] = []
    for kind, suffix in DELIVERED.items():
        name = f"{base}{suffix}"
        names[kind] = name
        try:
            if sha256_file(clip_dir / "deliver" / name) != files[name]["sha256"]:
                problems.append(f"clip {cid}: {name} differs from its deliver json")
        except (OSError, KeyError, TypeError):
            problems.append(f"clip {cid}: {name} is missing or not in the deliver json")
    if problems:
        return None, problems
    return {
        "id": cid,
        "dir": clip_dir,
        "json": json_path,
        "base": base,
        "names": names,
        "lufs": lufs,
        "peak": peak,
        "credits": credits,
        "doc": doc,
    }, []


def poster_at(clip_dir: Path, shape: str) -> str:
    try:
        encode_json = shapes.paths(clip_dir, shape)["encode"] / "encode.json"
        return str(json.loads(encode_json.read_text(encoding="utf-8"))["poster_at"])
    except (OSError, ValueError, KeyError):
        return "<poster time>"


def check(
    parent: Path, series: dict[str, Any], shape: str
) -> tuple[list[dict[str, Any]], list[str]]:
    """(each clip's delivery, problems); problems is empty when the set can ship."""
    found: list[dict[str, Any]] = []
    problems: list[str] = []
    for entry in series["clips"]:
        delivery, bad = read_delivery(parent, entry, shape)
        problems += bad
        if delivery is not None:
            found.append(delivery)
    if problems:
        return found, problems
    median = statistics.median(d["lufs"] for d in found)
    spread = max(d["lufs"] for d in found) - min(d["lufs"] for d in found)
    for d in found:
        if round(d["peak"], 3) > MAX_TRUE_PEAK:
            problems.append(
                f"clip {d['id']}: true peak {d['peak']} dBTP is above {MAX_TRUE_PEAK}"
            )
    if round(spread, 3) > MAX_SPREAD_LU:
        problems.append(
            f"loudness differs by {spread:.2f} LU between clips (at most "
            f"{MAX_SPREAD_LU} LU); the median is {median:.1f} LUFS"
        )
        for d in found:
            if abs(d["lufs"] - median) > MAX_SPREAD_LU / 2:
                problems.append(
                    f"clip {d['id']} is {d['lufs']} LUFS: run encode.py --run "
                    f"{d['dir']} --shape {shape} --poster-at "
                    f"{poster_at(d['dir'], shape)} --target-lufs {median:.1f}, then "
                    "view the new frames, review again and deliver again (a new "
                    "revision)"
                )
    return found, problems


def print_table(found: list[dict[str, Any]]) -> None:
    for d in found:
        print(f"{d['id']}\t{d['lufs']} LUFS\t{d['peak']} dBTP\t{d['base']}")


def cmd_check(args: argparse.Namespace) -> int:
    found, problems = check(args.run, read_series(args.run), args.shape)
    print_table(found)
    if problems:
        print("\n".join(f"series: {p}" for p in problems), file=sys.stderr)
        return 1
    return 0


def duration_text(seconds: float) -> str:
    whole = int(seconds)  # rounded down
    return f"{whole // 60}:{whole % 60:02d}"


def transcript_of(clip_dir: Path) -> str:
    data = json.loads((clip_dir / "cues.json").read_text(encoding="utf-8"))
    return " ".join(str(cue["text"]).strip() for cue in data["cues"])


def fragment(doc: dict[str, Any], base: str) -> str:
    """The tabs markup; URLs are `<base>/<file>`, or `<file>` when base is empty."""
    shape = shapes.get(doc["shape"])
    slug = doc["slug"]
    prefix = base.rstrip("/") + "/" if base else ""
    q = html.escape
    clips: list[dict[str, Any]] = doc["clips"]

    def url(name: str) -> str:
        return f"{TOKEN}/{name}"

    out = [
        f'<link rel="stylesheet" href="{url("player.css")}">',
        f'<section class="bp-series" data-bp-series data-shape="{q(shape["tag"])}" '
        'aria-label="Feature clips">',
        '<div class="bp-tabs" role="tablist" aria-label="Feature clips">',
    ]
    for i, clip in enumerate(clips):
        cid = q(clip["id"])
        out.append(
            f'<button type="button" role="tab" class="bp-tab" id="bp-{slug}-tab-{cid}" '
            f'data-clip="{cid}" aria-controls="bp-{slug}-panel-{cid}" '
            f'aria-selected="{"true" if i == 0 else "false"}" '
            f'tabindex="{0 if i == 0 else -1}">{q(clip["tab_label"])}</button>'
        )
    out.append("</div>")
    for i, clip in enumerate(clips):
        cid, hidden = q(clip["id"]), "" if i == 0 else " hidden"
        out.append(
            f'<div class="bp-panel" role="tabpanel" id="bp-{slug}-panel-{cid}" '
            f'aria-labelledby="bp-{slug}-tab-{cid}" tabindex="0"{hidden}>'
            f'<img class="bp-poster" alt="" '
            f'src="{q(url(clip["files"]["poster_webp"]))}" '
            f'width="{shape["width"]}" height="{shape["height"]}"></div>'
        )
    for i, clip in enumerate(clips):
        hidden = "" if i == 0 else " hidden"
        out.append(
            f'<details class="bp-transcript" data-clip="{q(clip["id"])}"{hidden}>'
            f"<summary>Transcript</summary><p>{q(clip['transcript'])}</p></details>"
        )
    listing = {
        c["id"]: {
            "captions": url(c["files"]["vtt"]),
            "duration": c["duration"],
            "poster": url(c["files"]["poster_webp"]),
            "src": url(c["files"]["mp4"]),
            "title": c["title"],
        }
        for c in clips
    }
    data = json.dumps(listing, sort_keys=True)
    for char, escape in (("<", "\\u003c"), (">", "\\u003e"), ("&", "\\u0026")):
        data = data.replace(char, escape)
    out.append(f'<script type="application/json" data-bp-clips>{data}</script>')
    links = " ".join(
        f'<a href="{q(url(c["files"]["mp4"]))}">{q(c["title"])}</a>' for c in clips
    )
    out.append(f"<noscript>{links}</noscript>")
    credit = " ".join(q(line) for line in doc["credits"])
    out.append(f'<p class="bp-credit">{credit}</p>')
    out.append("</section>")
    out.append(f'<script src="{url("player.js")}" defer></script>')
    return "\n".join(out).replace(TOKEN + "/", prefix) + "\n"


def preview_page(doc: dict[str, Any]) -> str:
    # The empty icon link stops a browser asking the server for /favicon.ico.
    return (
        '<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        '<link rel="icon" href="data:,">\n'
        f"<title>{html.escape(doc['slug'])} clips</title>\n</head>\n<body>\n"
        + fragment(doc, "")
        + "</body>\n</html>\n"
    )


def readme(doc: dict[str, Any]) -> str:
    return (
        f"Series player for {doc['slug']} ({doc['shape']})\n\n"
        "1. Copy every file in this folder except series.json, preview.html and "
        "README.txt to one static folder\n"
        f"   that your site serves at {doc['base']}\n"
        "2. Paste series.html where the clips should appear.\n"
        "3. Open preview.html from this folder (through any local web server) first: "
        "it plays the same player.\n\n"
        "The markup has no inline script and no inline style, so it works under "
        "script-src 'self'; style-src 'self'.\n"
        "React and JSX sites: put player.js and player.css in the public folder and "
        "render the same markup.\n"
        "Playback starts only when a viewer clicks, and captions are on by default.\n"
    )


def free_folder(deliver: Path, tag: str) -> Path:
    n = 1
    while True:
        folder = deliver / (f"series-{tag}" if n == 1 else f"series-{tag}.r{n}")
        try:
            folder.mkdir()
            return folder
        except FileExistsError:
            n += 1


def copy_checked(src: Path, dest: Path) -> None:
    if dest.exists():
        raise FileExistsError(f"refusing to overwrite {dest}")
    shutil.copyfile(src, dest)
    if sha256_file(dest) != sha256_file(src):
        raise ValueError(f"copy of {src.name} differs from its source")


def cmd_player(args: argparse.Namespace) -> int:
    parent, shape_name = args.run, args.shape
    if args.base is not None and not BASE_RE.fullmatch(args.base):
        raise Refusal("--base: a path such as /brag/demo/ (letters, digits, . _ ~ -)")
    series = read_series(parent)
    found, problems = check(parent, series, shape_name)
    if problems:
        print_table(found)
        raise Refusal("\n".join(problems))
    assets = args.skill / "assets" / "player"
    for name in ("player.js", "player.css"):
        if not (assets / name).is_file():
            raise FileNotFoundError(f"missing {assets / name}")
    shape = shapes.get(shape_name)
    slug = series["slug"]
    base = args.base if args.base is not None else f"/brag/{slug}/"
    credits: list[str] = []
    clips: list[dict[str, Any]] = []
    for entry, d in zip(series["clips"], found, strict=True):
        timing = json.loads((d["dir"] / "timing.json").read_text(encoding="utf-8"))
        for line in d["credits"]:
            if line not in credits:
                credits.append(line)
        clips.append(
            {
                "id": entry["id"],
                "title": entry["title"],
                "tab_label": entry["tab_label"],
                "duration": duration_text(float(timing["video_end"])),
                "transcript": transcript_of(d["dir"]),
                "files": d["names"],
            }
        )
    deliver = parent / "deliver"
    deliver.mkdir(exist_ok=True)
    folder = free_folder(deliver, shape["tag"])
    try:
        for name in ("player.js", "player.css"):
            copy_checked(assets / name, folder / name)
        for d in found:
            for name in d["names"].values():
                copy_checked(d["dir"] / "deliver" / name, folder / name)
        doc: dict[str, Any] = {
            "schema_version": SCHEMA_VERSION,
            "shape": shape_name,
            "tag": shape["tag"],
            "slug": slug,
            "base": base,
            "clips": clips,
            "credits": credits,
            "player_js_sha256": sha256_file(folder / "player.js"),
            "player_css_sha256": sha256_file(folder / "player.css"),
        }
        (folder / "series.html").write_text(fragment(doc, base), encoding="utf-8")
        (folder / "preview.html").write_text(preview_page(doc), encoding="utf-8")
        (folder / "README.txt").write_text(readme(doc), encoding="utf-8")
        doc["files"] = {
            p.name: sha256_file(p) for p in sorted(folder.iterdir()) if p.is_file()
        }
        doc["fragment"] = fragment(doc, TOKEN)
        write_json(folder / "series.json", doc)
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)  # leave nothing half-written
        raise
    print(folder)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("init", help="make the clip runs from a clips file")
    p.add_argument("--run", type=abs_dir, required=True)
    p.add_argument("--clips-file", type=abs_file, required=True)
    p.set_defaults(func=cmd_init)
    p = sub.add_parser("check", help="clip deliveries and loudness spread")
    p.add_argument("--run", type=abs_dir, required=True)
    p.add_argument("--shape", choices=shapes.CHOICES, required=True)
    p.set_defaults(func=cmd_check)
    p = sub.add_parser("player", help="write the series folder")
    p.add_argument("--skill", type=abs_dir, required=True)
    p.add_argument("--run", type=abs_dir, required=True)
    p.add_argument("--shape", choices=shapes.CHOICES, required=True)
    p.add_argument(
        "--base", help="where the site serves the files (default /brag/<slug>/)"
    )
    p.set_defaults(func=cmd_player)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(args.func(args))
    except FileNotFoundError as exc:
        print(f"series: {exc}", file=sys.stderr)
        return 3
    except (Refusal, manifest.ManifestError) as exc:
        print(f"series: {exc}", file=sys.stderr)
        return 1
    except (KeyError, ValueError, TypeError) as exc:
        # a recorded file with a missing or malformed field: explain, no traceback
        print(f"series: cannot read a recorded file ({exc!r})", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
