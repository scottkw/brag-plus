#!/usr/bin/env python3
"""Assemble RUN/comp/index.html from timing.json and copy the media the render needs.

--shape S (default 16:9) picks the canvas and folder (comp, comp-9x16, comp-1x1). Never
touches <comp>/compositions/ or a <comp>/assets/ folder other than vo, music,
sfx and vendor (those four are replaced wholesale). Music and SFX must be bundled
manifest.json records of the right kind with matching sha256. Exit codes: 0 ok,
1 failure, 2 usage, 3 missing input or composition file. Standard library only.
"""

import argparse
import hashlib
import html
import importlib.util
import json
import math
import re
import shutil
import string
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path
from types import ModuleType
from typing import Any

GSAP = Path("hf/node_modules/hyperframes/dist/vendor/npm/gsap@3.14.2/dist/gsap.min.js")
GSAP_SHA256 = "c174bfce53a729418d57a8ad8625e7247c793a22fef8e2851e3cfa3de9cd8280"
# timing.py names a composition scene-<lowercased scene id>; it becomes a file name,
# a regex source and an HTML attribute value here, so refuse anything else.
COMPOSITION_ID = re.compile(r"scene-[a-z0-9][a-z0-9_-]{0,31}")
# A cue id names voice/<id>.wav and assets/vo/<id>.wav (same pattern as eleven.py).
CUE_ID = re.compile(r"[A-Za-z0-9_-]{1,32}")
SCENE_TRACK, VOICE_TRACK, BED_TRACK, SFX_TRACK = 1, 2, 3, 4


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


def load(path: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def num(value: float) -> str:
    return repr(round(value, 3))


def media_duration(path: Path) -> float:
    out = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=nw=1:nk=1",
            str(path),
        ],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    return float(out)


class Refusal(Exception):
    def __init__(self, message: str, code: int = 1) -> None:
        super().__init__(message)
        self.code = code


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def bundled_asset(skill: Path, rel: str, kind: str, records: dict[str, Any]) -> Path:
    """Resolve a manifest record of this kind (under SKILL/assets); verify its bytes."""
    record = records.get(rel)
    if record is None or record["kind"] != kind:
        raise Refusal(f"not a {kind} record in manifest.json: {rel}")
    path = skill / "assets" / rel
    if not path.is_file() or sha256(path) != record["sha256"]:
        raise Refusal(f"bundled file differs from its manifest.json record: {rel}")
    return path


VISIBLE_ATTRS = ("alt", "title", "placeholder", "aria-label", "value")


class VisibleText(HTMLParser):
    """Text a viewer can read in a composition: text nodes (script and style skipped)
    and the attributes browsers show. <template> content counts, as compositions are
    wrapped in one.

    shortcut: pieces are joined by newlines, so an address split across inline
    elements ("tidy" + "<b>.app</b>") is not seen; upgrade if a composition does that.
    """

    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._skip += tag in ("script", "style")
        self.parts += [v for k, v in attrs if k in VISIBLE_ATTRS and v]

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style"):
            self._skip = max(0, self._skip - 1)

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self.parts.append(data)


def check_visible_text(skill: Path, wanted: list[tuple[str, Path]]) -> None:
    """Refuse a composition whose visible text holds a URL, domain, IP or email."""
    spec = importlib.util.spec_from_file_location(
        "cues_for_scaffold", skill / "scripts" / "cues.py"
    )
    if spec is None or spec.loader is None:
        raise Refusal(f"cannot load {skill / 'scripts' / 'cues.py'}")
    cues = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cues)
    found = []
    for _, path in wanted:
        parser = VisibleText()
        parser.feed(path.read_text(encoding="utf-8"))
        parser.close()
        if what := cues.leaks("\n".join(parser.parts)):
            found.append(f"{path.name}: visible text holds {', '.join(what)}")
    if found:
        raise Refusal(
            "no URL, domain, IP address or email may be shown on screen:\n  "
            + "\n  ".join(found)
        )


def check_compositions(wanted: list[tuple[str, Path]]) -> None:
    """Every file exists (exit 3) and registers a timeline under its own id."""
    missing = [str(p) for _, p in wanted if not p.is_file()]
    if missing:
        raise Refusal("missing composition files:\n  " + "\n  ".join(missing), 3)
    bad = []
    for comp_id, path in wanted:
        text = path.read_text(encoding="utf-8")
        id_attr = re.search(
            rf"""data-composition-id=["']{re.escape(comp_id)}["']""", text
        )
        timeline = re.search(rf"""__timelines\[["']{re.escape(comp_id)}["']\]""", text)
        if not (id_attr and timeline):
            bad.append(
                f"{path}: needs data-composition-id and __timelines key '{comp_id}'"
            )
    if bad:
        raise Refusal("composition id and timeline key differ:\n  " + "\n  ".join(bad))


def check_sfx(entries: list[dict[str, Any]], video_end: float) -> None:
    for entry in entries:
        at, volume = entry.get("at"), entry.get("volume")
        if not isinstance(at, int | float) or not 0 <= at < video_end:
            raise Refusal(f"sfx at must be in [0, {video_end}): {entry}")
        if not isinstance(volume, int | float) or not 0 < volume <= 1:
            raise Refusal(f"sfx volume must be in (0, 1]: {entry}")


def el(tag: str, attrs: dict[str, str], extra: str = "") -> str:
    body = " ".join(f'{k}="{html.escape(v)}"' for k, v in attrs.items())
    return f"      <{tag} {body}{extra}></{tag}>"


def scene_hosts(timing: dict[str, Any], shape: dict[str, Any]) -> str:
    return "\n".join(
        el(
            "div",
            {
                "id": s["composition"],
                "data-composition-id": s["composition"],
                "data-composition-src": f"compositions/{s['composition']}.html",
                "data-start": num(s["start"]),
                "data-duration": num(s["end"] - s["start"]),
                "data-track-index": str(SCENE_TRACK),
                "data-width": str(shape["width"]),
                "data-height": str(shape["height"]),
            },
        )
        for s in timing["scenes"]
    )


def voice_clips(timing: dict[str, Any], durations: dict[str, float]) -> str:
    return "\n".join(
        el(
            "audio",
            {
                "id": f"vo-{c['id'].lower()}",
                "class": "clip",
                "data-start": num(c["start"]),
                "data-duration": num(math.ceil(durations[c["id"]] * 1000) / 1000),
                "data-track-index": str(VOICE_TRACK),
                "data-volume": "1",
                "src": f"assets/vo/{c['id']}.wav",
            },
        )
        for c in timing["cues"]
    )


def bed_clip(
    timing: dict[str, Any], lane: dict[str, Any] | None, music: Path | None
) -> str:
    if lane is None or music is None:
        return ""
    attrs = {
        "id": "bed",
        "class": "clip",
        "data-start": "0",
        "data-duration": num(timing["video_end"]),
        "data-track-index": str(BED_TRACK),
        "data-volume": "1",
        "src": f"assets/music/{music.name}",
    }
    # The lane JSON goes in a single-quoted attribute, as HyperFrames documents it.
    automation = json.dumps(lane, separators=(",", ":"))
    return el("audio", attrs, f" loop data-automation='{automation}'")


def build(args: argparse.Namespace) -> None:
    shape = shapes.get(args.shape)
    comp = shapes.paths(args.run, args.shape)["comp"]
    timing = load(args.run / "timing.json")
    durations = {
        c["id"]: c["duration"]
        for c in load(args.run / "voice" / "durations.json")["cues"]
    }
    if bad := [
        s["composition"]
        for s in timing["scenes"]
        if not COMPOSITION_ID.fullmatch(str(s["composition"]))
    ]:
        raise Refusal(f"composition id(s) outside {COMPOSITION_ID.pattern}: {bad}")
    if bad := [c["id"] for c in timing["cues"] if not CUE_ID.fullmatch(str(c["id"]))]:
        raise Refusal(f"cue id(s) outside {CUE_ID.pattern}: {bad}")
    wanted = [("intro", comp / "compositions" / "intro.html")] + [
        (s["composition"], comp / "compositions" / f"{s['composition']}.html")
        for s in timing["scenes"]
    ]
    check_compositions(wanted)
    check_visible_text(args.skill, wanted)

    records = {
        a["path"]: a for a in load(args.skill / "assets" / "manifest.json")["assets"]
    }
    music = (
        bundled_asset(args.skill, args.music, "music", records) if args.music else None
    )
    sfx_entries: list[dict[str, Any]] = (
        json.loads(args.sfx.read_text(encoding="utf-8")) if args.sfx else []
    )
    check_sfx(sfx_entries, timing["video_end"])
    sfx_files = [
        bundled_asset(args.skill, e["file"], "sfx", records) for e in sfx_entries
    ]
    lane_file = args.run / "bed-lane.json"
    if music and not lane_file.is_file():
        raise Refusal(f"missing {lane_file}; run timing.py lanes first", 3)
    lane = load(lane_file) if music else None

    gsap = args.data / GSAP
    if not gsap.is_file() or sha256(gsap) != GSAP_SHA256:
        raise Refusal(f"GSAP sha256 mismatch: {gsap}")

    # Everything is verified; from here on files are written. The four managed
    # folders are replaced wholesale; other assets/ subfolders (fonts/, images/) stay.
    for managed in ("vo", "music", "sfx", "vendor"):
        shutil.rmtree(comp / "assets" / managed, ignore_errors=True)

    def copy(src: Path, dest_rel: str) -> None:
        dest = comp / "assets" / dest_rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dest)

    copy(gsap, "vendor/gsap.min.js")
    for cue in timing["cues"]:
        copy(args.run / "voice" / f"{cue['id']}.wav", f"vo/{cue['id']}.wav")
    if music:
        copy(music, f"music/{music.name}")
    sfx_html = []
    for i, (entry, path) in enumerate(
        zip(sfx_entries, sfx_files, strict=True), start=1
    ):
        rel = Path(entry["file"]).relative_to("sfx")
        copy(path, f"sfx/{rel}")
        # The clip takes the file's own length, floored to the ms (never overruns it).
        length = math.floor(media_duration(path) * 1000) / 1000
        sfx_html.append(
            el(
                "audio",
                {
                    "id": f"sfx-{i}",
                    "class": "clip",
                    "data-start": num(entry["at"]),
                    "data-duration": num(length),
                    "data-track-index": str(SFX_TRACK),
                    "data-volume": num(entry["volume"]),
                    "src": f"assets/sfx/{rel.as_posix()}",
                },
            )
        )

    template = string.Template(
        (args.skill / "assets" / "composition" / "index.skeleton.html").read_text(
            encoding="utf-8"
        )
    )
    (comp / "index.html").write_text(
        template.substitute(
            width=shape["width"],
            height=shape["height"],
            video_end=num(timing["video_end"]),
            intro_end=num(timing["scenes"][0]["start"]),
            scene_hosts=scene_hosts(timing, shape),
            voice_clips=voice_clips(timing, durations),
            bed_clip=bed_clip(timing, lane, music),
            sfx_clips="\n".join(sfx_html),
        ),
        encoding="utf-8",
    )
    print(f"scaffold: wrote {comp / 'index.html'}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skill", type=abs_dir, required=True)
    parser.add_argument("--data", type=abs_dir, required=True)
    parser.add_argument("--run", type=abs_dir, required=True)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--music")
    group.add_argument("--no-music", action="store_true")
    parser.add_argument("--sfx", type=abs_file)
    parser.add_argument("--shape", choices=shapes.CHOICES, default="16:9")
    args = parser.parse_args(argv)
    try:
        build(args)
    except Refusal as err:
        print(f"scaffold: {err}", file=sys.stderr)
        return err.code
    return 0


if __name__ == "__main__":
    sys.exit(main())
