#!/usr/bin/env python3
"""Screenshot mode: capture web pages, record stills, compose pan/zoom scenes.

  shots.py web --run RUN --data DATA [--only NAME]
      Capture every page in RUN/shots/web.json from a fresh Playwright context (no
      stored session, device scale factor 2) and record each PNG in shots/shots.json.
      http is accepted for loopback hosts only; https only when every resolved address
      is public. Sensitive fields and the spec's masks are painted over.
  shots.py mask --run RUN --shot NAME --box X,Y,W,H
      Blur a pixel box of a still in place (source pixels); records the box and the
      new sha256 in shots/shots.json.
  shots.py compose --run RUN [--shape S]
      Write one scene composition per RUN/shots/plan.json entry from the
      scene-shot skeleton: GSAP moves one wrapper div from the scene's from rectangle
      to its to rectangle across the narration cue, never the img, never past 1:1.

Library: SHOT_NAME, png_size, load_index, record_shot (04-04 writes macOS shots too).

Exit codes: 0 ok, 1 capture or compose failure, 2 usage or invalid spec, 3 missing
input or tool, 4 refused address. Standard library only.
"""

import argparse
import hashlib
import importlib.util
import ipaddress
import json
import os
import re
import shutil
import string
import struct
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import Any
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
CAPTURE = HERE / "capture_web.cjs"
SKELETON = HERE.parent / "assets" / "composition" / "scene-shot.skeleton.html"
PLAYWRIGHT_VERSION = "1.65.1"
CAPTURE_TIMEOUT = 120
SCALE = 2
MAX_FULL_PAGE_PIXELS = 10000
SCHEMA_VERSION = 1
SHOT_NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,39}")
# Starts with one "/", no backslash, no control or non-ASCII character: appended to the
# vetted origin it cannot change the host.
PAGE_PATH = re.compile(r"/(?!/)[!-\[\]-~]*")
BACKDROP = re.compile(r"#[0-9a-fA-F]{6}")
# Values land in generated JavaScript, so the ease list is closed.
EASES = (
    "none",
    "sine.inOut",
    "power1.inOut",
    "power2.inOut",
    "power3.inOut",
    "power1.out",
    "power2.out",
    "power3.out",
)
EPS = 1e-6
FADE = 0.3

Resolver = Callable[[str, int], list[str]]
Capture = Callable[[Path], "subprocess.CompletedProcess[str]"]


def load_module(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(f"brag_{name}", HERE / f"{name}.py")
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {name}.py next to this script")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


scaffold = load_module("scaffold")
fetch = load_module("fetch_site")
shapes = scaffold.shapes


class Stop(Exception):
    """End the run with an exit code; the message goes to stderr."""

    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code


def read_json(path: Path, label: str) -> dict[str, Any]:
    if not path.is_file():
        raise Stop(3, f"missing {label}: {path}")
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise Stop(2, f"{label} is not valid JSON: {exc}") from exc
    if not isinstance(doc, dict):
        raise Stop(2, f"{label} must hold a JSON object")
    return doc


def write_json(path: Path, doc: dict[str, Any]) -> None:
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def png_size(path: Path) -> tuple[int, int]:
    """Width and height from the IHDR chunk."""
    with path.open("rb") as handle:
        head = handle.read(24)
    if len(head) < 24 or head[:8] != b"\x89PNG\r\n\x1a\n" or head[12:16] != b"IHDR":
        raise Stop(1, f"not a PNG: {path.name}")
    width, height = struct.unpack(">II", head[16:24])
    return int(width), int(height)


def load_index(run: Path) -> dict[str, Any]:
    path = run / "shots" / "shots.json"
    if not path.is_file():
        return {"schema_version": SCHEMA_VERSION, "shots": []}
    index = read_json(path, "shots/shots.json")
    if index.get("schema_version") != SCHEMA_VERSION or not isinstance(
        index.get("shots"), list
    ):
        raise Stop(2, "shots/shots.json: unknown schema")
    folder = (run / "shots").resolve()
    for entry in index["shots"]:
        # compose copies entry["file"] and writes entry["name"] into an <img src>: a
        # hand-edited index must not point either one outside the run's shots/ folder.
        name = entry.get("name") if isinstance(entry, dict) else None
        if not isinstance(name, str) or not SHOT_NAME.fullmatch(name):
            raise Stop(2, f"shots/shots.json: a shot name outside {SHOT_NAME.pattern}")
        if entry.get("file") != f"shots/{name}.png":
            raise Stop(2, f"shots/shots.json: {name}: file must be shots/{name}.png")
        if (run / entry["file"]).resolve().parent != folder:
            raise Stop(2, f"shots/shots.json: {name}: file resolves outside shots/")
    return index


def record_shot(
    run: Path,
    name: str,
    png: Path,
    source: str,
    scale: int,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Move png to shots/<name>.png and record it in shots/shots.json (both atomic)."""
    if not SHOT_NAME.fullmatch(name):
        raise Stop(2, f"shot name {name!r} is outside {SHOT_NAME.pattern}")
    if run.resolve() not in png.resolve().parents:
        raise Stop(2, f"{png} is outside the run folder")
    width, height = png_size(png)
    dest = run / "shots" / f"{name}.png"
    digest = sha256_file(png)
    if png.resolve() != dest.resolve():
        os.replace(png, dest)
    entry: dict[str, Any] = {
        "name": name,
        "file": f"shots/{name}.png",
        "sha256": digest,
        "width": width,
        "height": height,
        "source": source,
        "scale": scale,
        "masks": [],
        "captured": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    entry.update(extra or {})
    index = load_index(run)
    index["shots"] = [s for s in index["shots"] if s["name"] != name] + [entry]
    write_json(run / "shots" / "shots.json", index)
    return entry


# ---- web capture -------------------------------------------------------------------


def invalid(field: str, why: str) -> Stop:
    return Stop(2, f"web.json {field}: {why}")


def is_int(value: Any) -> bool:  # noqa: ANN401 - any JSON value
    return isinstance(value, int) and not isinstance(value, bool)


def selectors(value: Any, field: str, limit: int) -> list[str]:  # noqa: ANN401
    if (
        not isinstance(value, list)
        or len(value) > limit
        or not all(isinstance(v, str) and 0 < len(v) <= 200 for v in value)
    ):
        raise invalid(field, f"at most {limit} selectors of 1 to 200 characters")
    return value


def load_web(run: Path) -> dict[str, Any]:
    """Read and validate shots/web.json (the only file that holds the address)."""
    spec = read_json(run / "shots" / "web.json", "shots/web.json")
    if not isinstance(spec.get("base_url"), str):
        raise invalid("base_url", "a string")
    view = spec.get("viewport")
    if not (
        isinstance(view, list)
        and len(view) == 2
        and all(is_int(v) for v in view)
        and 320 <= view[0] <= 3840
        and 240 <= view[1] <= 2160
    ):
        raise invalid("viewport", "[width 320 to 3840, height 240 to 2160]")
    spec["color_scheme"] = spec.get("color_scheme", "light")
    if spec["color_scheme"] not in ("light", "dark"):
        raise invalid("color_scheme", "light or dark")
    shots = spec.get("shots")
    if not isinstance(shots, list) or not 1 <= len(shots) <= 20:
        raise invalid("shots", "a list of 1 to 20 shots")
    seen: set[str] = set()
    for i, shot in enumerate(shots):
        field = f"shots[{i}]"
        if not isinstance(shot, dict):
            raise invalid(field, "an object")
        name = shot.get("name")
        if not isinstance(name, str) or not SHOT_NAME.fullmatch(name):
            raise invalid(f"{field}.name", f"must match {SHOT_NAME.pattern}")
        if name in seen:
            raise invalid(f"{field}.name", f"{name!r} appears twice")
        seen.add(name)
        path = shot.get("path")
        if not isinstance(path, str) or not PAGE_PATH.fullmatch(path):
            raise invalid(f"{field}.path", 'starts with one "/" and has no backslash')
        wait_for = shot.get("wait_for")
        if wait_for is not None:
            selectors([wait_for], f"{field}.wait_for", 1)
        shot["mask"] = selectors(shot.get("mask", []), f"{field}.mask", 20)
        shot["full_page"] = shot.get("full_page", False)
        if not isinstance(shot["full_page"], bool):
            raise invalid(f"{field}.full_page", "true or false")
    return spec


def vet_origin(base_url: str, resolver: Resolver) -> str:
    """The origin to capture; Stop 2 for a malformed address, 4 for a refused one."""
    return vet_target(base_url, resolver)[0]


def vet_target(base_url: str, resolver: Resolver) -> tuple[str, str | None]:
    """The origin to capture and the vetted address Chromium must use for a named
    https host (None for loopback and literal addresses, which need no lookup)."""
    try:
        parts = urlsplit(base_url)
        port = parts.port
    except ValueError as exc:
        raise Stop(2, f"base_url: {exc}") from exc
    if parts.scheme not in ("http", "https"):
        raise Stop(2, "base_url: only http (loopback hosts) and https are accepted")
    if "@" in parts.netloc:
        raise Stop(2, "base_url: a user name or password is refused")
    host = parts.hostname
    if not host:
        raise Stop(2, "base_url: no host")
    if parts.path not in ("", "/") or parts.query or parts.fragment:
        raise Stop(
            2, "base_url: no path, query or fragment; put the page in shots[].path"
        )
    default = 80 if parts.scheme == "http" else 443
    if parts.scheme == "http":
        literal = host == "localhost"
        try:
            ipaddress.ip_address(host)
            literal = True
        except ValueError:
            pass
        if not literal:
            raise Stop(4, f"refused {host}: http is accepted for loopback hosts only")
    try:
        addresses = resolver(host, port or default)
    except (
        Exception
    ) as exc:  # the injected resolver and fetch_site's Stop both end here
        code = getattr(exc, "code", 1)
        raise Stop(code if isinstance(code, int) else 1, f"base_url: {exc}") from exc
    for address in addresses:
        if parts.scheme == "http":
            if not ipaddress.ip_address(address.split("%", 1)[0]).is_loopback:
                raise Stop(4, f"refused address {address}: http is for loopback only")
        elif fetch.address_refused(address):
            raise Stop(4, f"refused address {address}: not a public address")
    shown = f"[{host}]" if ":" in host else host
    origin = f"{parts.scheme}://{shown}" + (
        f":{port}" if port and port != default else ""
    )
    try:
        ipaddress.ip_address(host)
        named = False
    except ValueError:
        named = True
    pin = None
    if parts.scheme == "https" and named:
        pin = min(addresses, key=lambda a: ":" in a).split("%", 1)[0]  # IPv4 first
    return origin, pin


def run_capture(job: Path) -> "subprocess.CompletedProcess[str]":
    node = shutil.which("node")
    if node is None:
        raise Stop(3, "missing tool: node")
    try:
        return subprocess.run(
            [node, str(CAPTURE), str(job)],
            capture_output=True,
            text=True,
            timeout=CAPTURE_TIMEOUT,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise Stop(1, f"capture took longer than {CAPTURE_TIMEOUT} s") from exc


def playwright_dir(data: Path) -> Path:
    pw = data / "pw"
    try:
        found = json.loads(
            (pw / "node_modules" / "playwright" / "package.json").read_text(
                encoding="utf-8"
            )
        )["version"]
    except (OSError, KeyError, json.JSONDecodeError):
        found = None
    if found != PLAYWRIGHT_VERSION:
        raise Stop(3, f"missing tool: playwright {PLAYWRIGHT_VERSION} under {pw}")
    return pw


def check_size(shot: dict[str, Any], view: list[int], png: Path) -> None:
    width, height = png_size(png)
    want_w, want_h = view[0] * SCALE, view[1] * SCALE
    if shot["full_page"]:
        ok = width == want_w and want_h <= height <= MAX_FULL_PAGE_PIXELS
    else:
        ok = (width, height) == (want_w, want_h)
    if not ok:
        raise Stop(
            1,
            f"{shot['name']}: capture is {width}x{height}, expected {want_w}x{want_h}",
        )


def web(
    run: Path,
    data: Path,
    only: str | None,
    resolver: Resolver | None = None,
    capture: Capture = run_capture,
) -> int:
    spec = load_web(run)
    origin, pin = vet_target(spec["base_url"], resolver or fetch.resolve_host)
    chosen = [s for s in spec["shots"] if only in (None, s["name"])]
    if not chosen:
        raise Stop(2, f"--only {only}: no such shot in web.json")
    pw = playwright_dir(data)
    shots_dir = run / "shots"
    for shot in chosen:
        name = shot["name"]
        out = shots_dir / f".capture-{name}.png"
        job_path = shots_dir / f".capture-{name}.job.json"
        job = {
            "playwright_dir": str(pw),
            "url": origin + shot["path"],
            "origin": origin,
            "pin_address": pin,
            "viewport": spec["viewport"],
            "scale": SCALE,
            "color_scheme": spec["color_scheme"],
            "wait_for": shot["wait_for"],
            "mask": shot["mask"],
            "full_page": shot["full_page"],
            "out": str(out),
        }
        job_path.unlink(missing_ok=True)
        with os.fdopen(os.open(job_path, os.O_WRONLY | os.O_CREAT, 0o600), "w") as fh:
            json.dump(job, fh)
        try:
            proc = capture(job_path)
        finally:
            job_path.unlink(missing_ok=True)
        try:
            if proc.returncode != 0:
                if "playwright-browser missing" in proc.stderr:
                    raise Stop(
                        3, "missing tool: playwright-browser (Chromium headless shell)"
                    )
                tail = proc.stderr.strip().splitlines()[-1:] or ["no output"]
                raise Stop(1, f"capture of {name} failed: {tail[0]}")
            check_size(shot, spec["viewport"], out)
            entry = record_shot(run, name, out, "web", SCALE)
        finally:
            out.unlink(missing_ok=True)
        print(f"shots: captured {name} {entry['width']}x{entry['height']}")
    return 0


# ---- compose -----------------------------------------------------------------------


def fmt(value: float) -> str:
    return repr(round(value, 6))


def bad_plan(field: str, why: str, code: int = 2) -> Stop:
    return Stop(code, f"plan.json {field}: {why}")


def check_rect(value: Any, field: str) -> list[float]:  # noqa: ANN401
    ok = (
        isinstance(value, list)
        and len(value) == 4
        and all(isinstance(v, int | float) and not isinstance(v, bool) for v in value)
    )
    if not ok:
        raise bad_plan(field, "need [x, y, w, h] numbers")
    x, y, w, h = (float(v) for v in value)
    if x < 0 or y < 0 or w <= 0 or h <= 0 or x + w > 1 + EPS or y + h > 1 + EPS:
        raise bad_plan(field, "the rectangle must lie inside 0..1")
    return [x, y, w, h]


def check_scene_entry(
    run: Path,
    entry: Any,  # noqa: ANN401
    field: str,
    scene_ids: set[str],
    shots: dict[str, Any],
) -> None:
    if not isinstance(entry, dict):
        raise bad_plan(field, "an object")
    if entry.get("scene") not in scene_ids:
        raise bad_plan(
            f"{field}.scene", f"{entry.get('scene')!r} is not in timing.json"
        )
    record = shots.get(str(entry.get("shot")))
    if record is None:
        raise bad_plan(f"{field}.shot", f"{entry.get('shot')!r} is not in shots.json")
    still = run / record["file"]
    if not still.is_file() or sha256_file(still) != record["sha256"]:
        raise bad_plan(
            f"{field}.shot",
            f"{record['name']} changed since it was recorded; capture it again",
            1,
        )
    entry["ease"] = entry.get("ease", "power2.inOut")
    if entry["ease"] not in EASES:
        raise bad_plan(f"{field}.ease", f"{entry['ease']!r} is not one of {EASES}")
    for key in ("from", "to"):
        entry[key] = check_rect(entry.get(key), f"{field}.{key}")
    per_shape = entry.setdefault("per_shape", {})
    if not isinstance(per_shape, dict) or not set(per_shape) <= set(shapes.CHOICES):
        raise bad_plan(f"{field}.per_shape", f"keys must be among {shapes.CHOICES}")
    for shape_name, override in per_shape.items():
        where = f"{field}.per_shape.{shape_name}"
        if not isinstance(override, dict) or not set(override) <= {"from", "to"}:
            raise bad_plan(where, "only from and to are allowed")
        for key, rect in override.items():
            override[key] = check_rect(rect, f"{where}.{key}")


def load_plan(
    run: Path, timing: dict[str, Any], index: dict[str, Any]
) -> dict[str, Any]:
    """Read shots/plan.json; refuse anything that could reach generated HTML or JS."""
    plan = read_json(run / "shots" / "plan.json", "shots/plan.json")
    if plan.get("schema_version") != SCHEMA_VERSION:
        raise bad_plan("schema_version", f"must be {SCHEMA_VERSION}")
    backdrop = plan.get("backdrop")
    if not isinstance(backdrop, str) or not BACKDROP.fullmatch(backdrop):
        raise bad_plan("backdrop", "must be #rrggbb")
    entries = plan.get("scenes")
    if not isinstance(entries, list) or not entries:
        raise bad_plan("scenes", "a non-empty list")
    scene_ids = {s["id"] for s in timing["scenes"]}
    shots = {s["name"]: s for s in index["shots"]}
    for i, entry in enumerate(entries):
        check_scene_entry(run, entry, f"scenes[{i}]", scene_ids, shots)
    ids = [e["scene"] for e in entries]
    if len(set(ids)) != len(ids):
        raise bad_plan("scenes", "a scene appears twice")
    return plan


Box = tuple[int, int, int, int]


SAFE_X, SAFE_W, SAFE_TOP, SAFE_BOTTOM, GAP = 120, 768, 288, 1248, 24


def panels(shape_name: str, sw: int, sh: int) -> list[tuple[str, Box]]:
    """Roles and canvas boxes; the focus panel is always last.

    9:16 keeps both panels inside the platform safe band (x 120 to 888, y 288 to 1248):
    a landscape shot (4:3 or wider) gets the whole shot above a focus panel, anything
    narrower gets one focus panel. 16:9 and 1:1 use the whole canvas.
    """
    shape = shapes.get(shape_name)
    if shape_name != "9:16":
        return [("focus", (0, 0, shape["width"], shape["height"]))]
    if sh * 4 > sw * 3:
        return [("focus", (SAFE_X, SAFE_TOP, SAFE_W, SAFE_BOTTOM - SAFE_TOP))]
    context_h = round(SAFE_W * sh / sw)
    top = SAFE_TOP + context_h + GAP
    return [
        ("context", (SAFE_X, SAFE_TOP, SAFE_W, context_h)),
        ("focus", (SAFE_X, top, SAFE_W, SAFE_BOTTOM - top)),
    ]


def axis(position: float, panel: int, size: float) -> float:
    """Keep the image covering the panel along one axis, or centre it when smaller."""
    if size >= panel:
        return min(0.0, max(panel - size, position))
    return (panel - size) / 2


def pan(sw: int, sh: int, box: Box, rect: list[float]) -> dict[str, Any]:
    """Transform putting rect (source-normalized) in the panel; scale never above 1."""
    pw, ph = box[2], box[3]
    rx, ry, rw, rh = rect[0] * sw, rect[1] * sh, rect[2] * sw, rect[3] * sh
    wanted = min(pw / rw, ph / rh)
    scale = min(wanted, 1.0)
    x = axis(pw / 2 - scale * (rx + rw / 2), pw, scale * sw)
    y = axis(ph / 2 - scale * (ry + rh / 2), ph, scale * sh)
    return {
        "x": round(x, 3),
        "y": round(y, 3),
        "scale": round(scale, 6),
        "visible": [
            round(-x / scale, 1),
            round(-y / scale, 1),
            round(pw / scale, 1),
            round(ph / scale, 1),
        ],
        "clamped": wanted > 1 + EPS,
    }


def panel_html(prefix: str, role: str, box: Box, file: str, sw: int, sh: int) -> str:
    x, y, w, h = box
    # The context panel shows the whole shot, fixed; only the focus pan is tweened.
    pan_id = f"{prefix}-pan" if role == "focus" else f"{prefix}-{role}-pan"
    fixed = f"; transform: scale({fmt(w / sw)})" if role == "context" else ""
    return (
        f'    <div class="panel" id="{prefix}-{role}"'
        f' style="left: {x}px; top: {y}px; width: {w}px; height: {h}px">\n'
        f'      <div class="pan" id="{pan_id}"'
        f' style="width: {sw}px; height: {sh}px{fixed}">\n'
        f'        <img src="assets/shots/{file}" alt="" />\n'
        "      </div>\n"
        "    </div>"
    )


def tween_js(
    prefix: str,
    boxes: list[tuple[str, Box]],
    views: dict[str, dict[str, Any]],
    tween: dict[str, Any],
) -> str:
    """The scene timeline: panels fade in, one fromTo moves the pan wrapper."""
    fade = f'{{ opacity: 1, duration: {FADE}, ease: "none" }}'
    lines = [
        f'    tl.fromTo("#{prefix}-{role}", {{ opacity: 0 }}, {fade}, 0);'
        for role, _ in boxes
    ]

    def state(view: dict[str, Any], extra: str = "") -> str:
        return (
            f"{{ x: {fmt(view['x'])}, y: {fmt(view['y'])}, "
            f'scale: {fmt(view["scale"])}, transformOrigin: "0 0"{extra} }}'
        )

    extra = f', duration: {fmt(tween["duration"])}, ease: "{tween["ease"]}"'
    lines.append(
        f'    tl.fromTo("#{prefix}-pan", {state(views["from"])}, '
        f"{state(views['to'], extra)}, {fmt(tween['start'])});"
    )
    return "\n".join(lines)


def scene_window(timing: dict[str, Any], scene: dict[str, Any]) -> tuple[float, float]:
    cues = [c for c in timing["cues"] if c["scene"] == scene["id"]]
    if not cues:
        raise Stop(1, f"timing.json has no cue for scene {scene['id']}")
    return min(c["start"] for c in cues), max(c["end"] for c in cues)


def compose_scene(
    entry: dict[str, Any],
    scene: dict[str, Any],
    still: dict[str, Any],
    timing: dict[str, Any],
    shape_name: str,
    backdrop: str,
    template: string.Template,
) -> tuple[str, dict[str, Any]]:
    """The scene file text and its shots-layout.json record."""
    shape = shapes.get(shape_name)
    comp_id = str(scene["composition"])
    if not scaffold.COMPOSITION_ID.fullmatch(comp_id):
        raise Stop(1, f"composition id {comp_id!r} is not {scaffold.COMPOSITION_ID}")
    sw, sh = still["width"], still["height"]
    override = entry["per_shape"].get(shape_name, {})
    boxes = panels(shape_name, sw, sh)
    focus = boxes[-1][1]
    views = {
        "from": pan(sw, sh, focus, override.get("from", entry["from"])),
        "to": pan(sw, sh, focus, override.get("to", entry["to"])),
    }
    for label, view in views.items():
        if view["clamped"]:
            print(
                f"shots: {entry['scene']} {label}: the rectangle is smaller than the "
                "panel at full size; held at scale 1, never upscaled",
                file=sys.stderr,
            )
    cue_start, cue_end = scene_window(timing, scene)
    tween = {
        "start": round(cue_start - scene["start"], 3),
        "duration": round(cue_end - cue_start, 3),
        "ease": entry["ease"],
    }
    prefix = comp_id.removeprefix("scene-")
    file = Path(still["file"]).name
    text = template.substitute(
        comp_id=comp_id,
        width=shape["width"],
        height=shape["height"],
        backdrop=backdrop,
        panels="\n".join(panel_html(prefix, r, b, file, sw, sh) for r, b in boxes),
        timeline=tween_js(prefix, boxes, views, tween),
    )
    hold_at = (cue_end + scene["end"]) / 2 if scene["end"] > cue_end else cue_end
    keys = ("x", "y", "scale", "visible")
    record = {
        "scene": entry["scene"],
        "composition": comp_id,
        "shot": entry["shot"],
        "panels": [{"role": r, "box": list(b)} for r, b in boxes],
        "from": {k: views["from"][k] for k in keys},
        "to": {k: views["to"][k] for k in keys},
        "tween": tween,
        "hold_at": round(hold_at, 3),
        "upscale_clamped": any(v["clamped"] for v in views.values()),
    }
    return text, record


def compose(run: Path, shape_name: str) -> int:
    shape = shapes.get(shape_name)
    comp = shapes.paths(run, shape_name)["comp"]
    timing = read_json(run / "timing.json", "timing.json")
    index = load_index(run)
    plan = load_plan(run, timing, index)
    scenes = {s["id"]: s for s in timing["scenes"]}
    stills = {s["name"]: s for s in index["shots"]}
    template = string.Template(SKELETON.read_text(encoding="utf-8"))
    files: dict[Path, str] = {}
    layout: list[dict[str, Any]] = []
    for entry in plan["scenes"]:
        text, record = compose_scene(
            entry,
            scenes[entry["scene"]],
            stills[entry["shot"]],
            timing,
            shape_name,
            plan["backdrop"],
            template,
        )
        files[comp / "compositions" / f"{record['composition']}.html"] = text
        layout.append(record)
    (comp / "compositions").mkdir(parents=True, exist_ok=True)
    managed = comp / "assets" / "shots"
    shutil.rmtree(managed, ignore_errors=True)
    managed.mkdir(parents=True)
    for name in sorted({e["shot"] for e in plan["scenes"]}):
        shutil.copyfile(run / stills[name]["file"], managed / f"{name}.png")
    for path, text in files.items():
        path.write_text(text, encoding="utf-8")
    canvas = [shape["width"], shape["height"]]
    write_json(
        comp / "shots-layout.json",
        {
            "schema_version": SCHEMA_VERSION,
            "shape": shape_name,
            "canvas": canvas,
            "scenes": layout,
        },
    )
    for item in layout:
        print(
            f"shots: {item['scene']} -> compositions/{item['composition']}.html "
            f"({item['shot']}, {shape_name})"
        )
    return 0


def mask(run: Path, name: str, box: list[int]) -> int:
    """Blur a pixel box of a still in place; record the box and the new sha256."""
    record = next((s for s in load_index(run)["shots"] if s["name"] == name), None)
    if record is None:
        raise Stop(2, f"no shot {name!r} in shots.json")
    x, y, w, h = box
    if x < 0 or y < 0 or w <= 0 or h <= 0:
        raise Stop(2, f"box {box} must have x, y of 0 or more and a positive size")
    if x + w > record["width"] or y + h > record["height"]:
        size = f"{record['width']}x{record['height']}"
        raise Stop(2, f"box {box} lies outside the {size} still")
    if shutil.which("ffmpeg") is None:
        raise Stop(3, "missing tool: ffmpeg")
    tmp = run / "shots" / f".mask-{name}.png"
    radius = (min(w, h) - 1) // 2  # boxblur needs radius < half the smaller side
    graph = (
        f"[0:v]split[a][b];[b]crop={w}:{h}:{x}:{y},format=gbrp,"
        f"boxblur=luma_radius={radius}:luma_power=3[c];[a][c]overlay={x}:{y}:format=rgb"
    )
    proc = subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-i", str(run / record["file"])]
        + ["-filter_complex", graph, "-frames:v", "1", "-update", "1", str(tmp)],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        tmp.unlink(missing_ok=True)
        raise Stop(1, f"blur failed: {proc.stderr.strip()[-200:]}")
    keep = {"masks": [*record["masks"], box], "captured": record["captured"]}
    record_shot(run, name, tmp, record["source"], record["scale"], keep)
    print(f"shots: blurred {box} in {name}")
    return 0


def box_arg(value: str) -> list[int]:
    try:
        box = [int(part) for part in value.split(",")]
    except ValueError:
        box = []
    if len(box) != 4:
        raise argparse.ArgumentTypeError(f"not X,Y,W,H whole numbers: {value}")
    return box


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    cmd_web = sub.add_parser("web")
    cmd_web.add_argument("--run", type=scaffold.abs_dir, required=True)
    cmd_web.add_argument("--data", type=scaffold.abs_dir, required=True)
    cmd_web.add_argument("--only")
    cmd_compose = sub.add_parser("compose")
    cmd_compose.add_argument("--run", type=scaffold.abs_dir, required=True)
    cmd_compose.add_argument("--shape", choices=shapes.CHOICES, default="16:9")
    cmd_mask = sub.add_parser("mask")
    cmd_mask.add_argument("--run", type=scaffold.abs_dir, required=True)
    cmd_mask.add_argument("--shot", required=True)
    cmd_mask.add_argument(
        "--box", type=box_arg, required=True, help="X,Y,W,H in source pixels"
    )
    args = parser.parse_args(argv)
    try:
        if args.command == "web":
            return web(args.run, args.data, args.only)
        if args.command == "mask":
            return mask(args.run, args.shot, args.box)
        return compose(args.run, args.shape)
    except Stop as err:
        print(f"shots: {err}", file=sys.stderr)
        return err.code


if __name__ == "__main__":
    sys.exit(main())
