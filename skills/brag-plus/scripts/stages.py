"""Stage DAG for a brag-plus run: what feeds each stage, and which stages are stale.

Pure functions over the parsed run.json plus small file-hash helpers; no CLI.
manifest.py calls `inputs_for` and `input_hash` when it records a done stage;
reopen.py calls `plan_rows`. Standard library only.

An input key is `file:<relpath>` (sha256 of the file, or "absent"), `param:<name>`
(sha256 of the canonical JSON of the value), `cue:<ID>` (sha256 of that cue's text),
`tree:<relpath>` (sha256 over the sorted relpath and sha256 of every file under a
folder, skipping `.hyperframes`) or `record:<name>@<shape>` ("absent": the upstream
stage that names the file was never recorded). Paths of per-shape files come from the
artifacts the upstream stage recorded, never from the shape table, so this module
stands alone.
"""

import hashlib
import json
import re
from pathlib import Path
from typing import Any

ORDER = (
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
PER_SHAPE = ("compose", "render", "encode", "review", "deliver", "player")
INPUT_STAGES = ("player", "wiring")  # inputs are the files they were built from
UPSTREAM: dict[str, tuple[str, ...]] = {
    "facts": (),
    "plan": ("facts",),
    "storyboard": ("plan", "facts"),
    "cues": ("storyboard",),
    "voice": ("cues",),
    "record": (),
    "timing": ("voice", "cues", "record"),
    "compose": ("timing", "storyboard"),
    "render": ("compose",),
    "encode": ("render",),
    "review": ("encode",),
    "deliver": ("review", "encode", "timing"),
    "player": ("deliver",),
    "wiring": ("deliver", "player"),
}
# Built in each clip run of a series, never in the parent run (series.py init).
CLIP_STAGES = ORDER[ORDER.index("storyboard") : ORDER.index("player")]
# Bump a stage's number when its script's behaviour changes, so recorded runs go stale.
# review is 2: a review recorded before the privacy scan is not a finished review.
STAGE_VERSION: dict[str, int] = {**{name: 1 for name in ORDER}, "review": 2}
ABSENT = "absent"
SKIPPED_FOLDERS = (".hyperframes",)
SCENE_DRIFT = (
    0.15  # advice only: a scene this much longer or shorter wants a second look
)
HOST_TAG = re.compile(r"<div\b[^>]*>")
ATTRIBUTE = re.compile(r'([\w:-]+)="([^"]*)"')
VM_RECORD_FILES = ("vm/vm.json", "vm/scene.sh")
VM_FOOTAGE_FILES = ("vm/footage.json", "vm/anchors.json")
PLAIN_ACTIONS = {
    "facts": "author facts.md",
    "plan": "author plan.md",
    "storyboard": "author storyboard.md",
    "cues": "run cues.py",
    "record": "session.sh takes (vm-scenes.md), vm_takes.py frames and verdict per "
    "take, then vm_footage.py normalize",
    "timing": "run timing.py check-words, place, vtt and lanes",
    "render": "render with hf.sh render (compose.md)",
    "review": "review.py frames, frame_scan.py scan and a decision with the user for "
    "every hit, look at every frame and contact sheet, write review.txt, then "
    "review.py gate",
    "player": "series.py player (a new series-<tag> folder)",
    "wiring": "wire_hero.py plan, then ask the user again before any apply",
}

Ident = tuple[str, str | None]  # (stage name, shape)


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _canonical(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def _inside(run: Path, rel: str) -> Path:
    root = run.resolve()
    target = (root / rel).resolve()  # follows symlinks, so an escape lands outside root
    if not target.is_relative_to(root):
        raise ValueError(f"{rel}: resolves outside the run folder")
    return target


def file_hash(run: Path, rel: str) -> str:
    target = _inside(run, rel)
    return _digest(target.read_bytes()) if target.is_file() else ABSENT


def tree_hash(run: Path, rel: str) -> str:
    base = _inside(run, rel)
    if not base.is_dir():
        return ABSENT
    entries: list[list[str]] = []
    for path in sorted(base.rglob("*")):
        inner = path.relative_to(base)
        resolved = path.resolve()
        if (
            not path.is_file()
            or not resolved.is_relative_to(base)
            or any(part in SKIPPED_FOLDERS for part in inner.parts)
        ):
            continue
        entries.append([inner.as_posix(), _digest(resolved.read_bytes())])
    return _digest(_canonical(entries).encode())


def record(doc: dict[str, Any], name: str, shape: str | None) -> dict[str, Any] | None:
    for stage in doc["stages"]:
        if (stage["name"], stage["shape"]) == (name, shape):
            return stage  # type: ignore[no-any-return]
    return None


def recorded_path(
    doc: dict[str, Any], name: str, shape: str | None, basename: str | None = None
) -> str | None:
    """A recorded artifact of a done stage: the one named `basename`, else the first."""
    rec = record(doc, name, shape)
    if rec is None or rec["status"] != "done":
        return None
    for art in rec["artifacts"]:
        if basename is None or Path(art["path"]).name == basename:
            return str(art["path"])
    return None


def is_vm(doc: dict[str, Any]) -> bool:
    return bool((doc["interview"] or {}).get("visual_mode") == "vm")


def _need_interview(doc: dict[str, Any], name: str) -> dict[str, Any]:
    if doc["interview"] is None:
        raise ValueError(f"stage {name}: record the interview first")
    return doc["interview"]  # type: ignore[no-any-return]


def inputs_for(
    run: Path,
    doc: dict[str, Any],
    name: str,
    shape: str | None,
    extra: list[str] | tuple[str, ...] = (),
) -> dict[str, str]:
    """Everything that feeds `name` (at `shape`) right now, as key to hash."""
    if name not in ORDER:
        raise ValueError(f"no stage called {name}")
    out: dict[str, str] = {}

    def file(rel: str) -> None:
        out[f"file:{rel}"] = file_hash(run, rel)

    def param(key: str, value: object) -> None:
        out[f"param:{key}"] = _digest(_canonical(value).encode())

    def upstream_file(stage: str, basename: str | None) -> str | None:
        path = recorded_path(doc, stage, shape, basename)
        if path is None:
            out[f"record:{stage}@{shape}"] = ABSENT
        else:
            file(path)
        return path

    if name == "facts":
        file("facts.md")
    elif name == "plan":
        iv = _need_interview(doc, name)
        file("facts.md")
        for key in ("tone", "tone_words", "length_s", "series"):
            param(key, iv[key])
    elif name == "storyboard":
        file("plan.md")
        file("facts.md")
    elif name == "cues":
        file("storyboard.md")
        file("facts.md")
    elif name == "voice":
        voice = _need_interview(doc, name)["voice"]
        for key in ("provider", "voice", "speed", "model"):
            param(key, voice[key])
        if file_hash(run, "cues.json") == ABSENT:
            file("cues.json")
        else:
            cues = json.loads((run / "cues.json").read_text(encoding="utf-8"))["cues"]
            for cue in cues:
                out[f"cue:{cue['id']}"] = _digest(cue["text"].encode())
    elif name == "record":
        for rel in VM_RECORD_FILES:
            file(rel)
    elif name == "timing":
        iv = _need_interview(doc, name)
        for rel in ("voice/durations.json", "cues.json"):
            file(rel)
        param("length_s", iv["length_s"])
        param("tone", iv["tone"])
        if is_vm(doc):
            for rel in VM_FOOTAGE_FILES:
                file(rel)  # a new accepted take or anchor file re-places the cues
    elif name == "compose":
        param("shape", shape)
        for rel in ("timing.json", "bed-lane.json", "voice/durations.json"):
            file(rel)
        file("storyboard.md")
        if is_vm(doc):
            for rel in VM_FOOTAGE_FILES:
                file(rel)  # the overlays are drawn from the take's logs and anchors
        if (doc["interview"] or {}).get("visual_mode") == "screenshots":
            for rel in ("shots/shots.json", "shots/plan.json"):
                file(rel)  # a changed screenshot plan re-scaffolds the composition
    elif name == "render":
        path = recorded_path(doc, "compose", shape, "index.html")
        if path is None:
            out[f"record:compose@{shape}"] = ABSENT
        else:
            folder = Path(path).parent.as_posix()
            out[f"tree:{folder}"] = tree_hash(run, folder)
    elif name == "encode":
        upstream_file("render", None)
    elif name == "review":
        upstream_file("encode", "web.mp4")
    elif name == "deliver":
        upstream_file("encode", "web.mp4")
        upstream_file("review", "review.txt")
        file("captions.vtt")
    else:  # player, wiring
        for rel in extra:
            file(rel)
    return out


def input_hash(name: str, shape: str | None, inputs: dict[str, str]) -> str:
    return _digest(
        _canonical(
            {
                "stage": name,
                "version": STAGE_VERSION[name],
                "shape": shape,
                "inputs": inputs,
            }
        ).encode()
    )


def required(doc: dict[str, Any]) -> list[Ident]:
    """Every stage this run needs, in DAG order (per-shape stages once per format)."""
    iv = doc["interview"]
    if iv is None:
        raise ValueError("run.json has no interview yet")
    idents: list[Ident] = []
    # A series parent holds facts, plan and the player; each clip run holds the rest.
    parent = iv["series"] and doc["series_clip"] is None
    for name in ORDER:
        if name == "player" and not iv["series"]:
            continue
        if parent and name in CLIP_STAGES:
            continue
        if name == "wiring" and record(doc, "wiring", None) is None:
            continue
        if name == "record" and not is_vm(doc):
            continue
        if name in PER_SHAPE:
            idents += [(name, shape) for shape in iv["formats"]]
        else:
            idents.append((name, None))
    return idents


def upstream_of(name: str, shape: str | None, idents: list[Ident]) -> list[Ident]:
    found: list[Ident] = []
    for up in UPSTREAM[name]:
        if up not in PER_SHAPE:
            found.append((up, None))
        elif name in PER_SHAPE:
            found.append((up, shape))
        else:  # wiring depends on every shape's deliver and player
            found += [i for i in idents if i[0] == up]
    return [i for i in found if i in idents]


def modified_artifacts(run: Path, rec: dict[str, Any]) -> list[str]:
    return [
        art["path"]
        for art in rec["artifacts"]
        if file_hash(run, art["path"]) != art["sha256"]
    ]


def _judge(
    run: Path, doc: dict[str, Any], name: str, shape: str | None
) -> tuple[str, list[str], list[str]]:
    """State from this stage's own record and files: (state, reasons, modified)."""
    rec = record(doc, name, shape)
    if rec is None:
        return "missing", ["not recorded"], []
    modified = modified_artifacts(run, rec)
    if rec["status"] != "done":
        return "missing", [f"recorded as {rec['status']}"], modified
    if rec["input_hash"] is None:
        return "unknown", ["no recorded inputs"], modified
    extra = (
        [k[5:] for k in rec["inputs"] if k.startswith("file:")]
        if name in INPUT_STAGES
        else []
    )
    now = inputs_for(run, doc, name, shape, extra)
    if input_hash(name, shape, now) == rec["input_hash"]:
        return "fresh", [], modified
    old = rec["inputs"]
    changed = sorted(k for k in old.keys() | now.keys() if old.get(k) != now.get(k))
    return "stale", changed or ["stage version"], modified


def _cues(run: Path) -> list[dict[str, Any]]:
    path = run / "cues.json"
    if not path.is_file():
        return []
    return json.loads(path.read_text(encoding="utf-8"))["cues"]  # type: ignore[no-any-return]


def _recorded_cue_hashes(doc: dict[str, Any]) -> dict[str, str]:
    rec = record(doc, "voice", None)
    inputs = rec["inputs"] if rec and rec["inputs"] else {}
    return {k[4:]: v for k, v in inputs.items() if k.startswith("cue:")}


def changed_scenes(run: Path, doc: dict[str, Any]) -> list[str]:
    """Scene ids whose cue text differs from the text the voice stage synthesized."""
    old = _recorded_cue_hashes(doc)
    scenes = (
        c["scene"]
        for c in _cues(run)
        if old.get(c["id"]) != _digest(c["text"].encode())
    )
    return list(dict.fromkeys(scenes))


def flagged_scenes(run: Path, doc: dict[str, Any], shape: str | None) -> list[str]:
    """Scenes whose timing.json duration is over SCENE_DRIFT off the composition's."""
    index = recorded_path(doc, "compose", shape, "index.html")
    timing = run / "timing.json"
    if index is None or not timing.is_file():
        return []
    hosts: dict[str, float] = {}
    for tag in HOST_TAG.findall(_inside(run, index).read_text(encoding="utf-8")):
        attrs = dict(ATTRIBUTE.findall(tag))
        if "data-composition-id" in attrs and "data-duration" in attrs:
            hosts[attrs["data-composition-id"]] = float(attrs["data-duration"])
    flagged = []
    for scene in json.loads(timing.read_text(encoding="utf-8"))["scenes"]:
        old = hosts.get(scene["composition"])
        new = scene["end"] - scene["start"]
        if old is None or old <= 0 or abs(new - old) / old > SCENE_DRIFT:
            flagged.append(scene["id"])
    return flagged


def voice_on_disk(run: Path) -> tuple[str, str] | None:
    """(provider, voice) that voice/durations.json says made the clips, if present."""
    path = run / "voice" / "durations.json"
    if not path.is_file():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    return str(data.get("provider", "kokoro")), str(data["voice"])


def _voice_action(run: Path, doc: dict[str, Any], reasons: list[str]) -> str:
    if doc["interview"]["voice"]["provider"] == "elevenlabs":
        return (
            "eleven.py synth for all cues (cached cues cost nothing: show the fresh "
            "character count and cost first, then timing.py transcribe)"
        )
    wanted = [r[4:] for r in reasons if r.startswith("cue:")]
    rec = record(doc, "voice", None)
    old = set(_recorded_cue_hashes(doc))
    same_cues = {c["id"] for c in _cues(run)} == old
    if rec and wanted and len(wanted) == len(reasons) and same_cues:
        return "; ".join(
            f"synth.py --only {i} (same voice and speed), then timing.py transcribe "
            f"--only {i}"
            for i in wanted
        )
    return "synth.py for all cues, then timing.py transcribe"


def _compose_action(
    run: Path, doc: dict[str, Any], shape: str | None, state: str, reasons: list[str]
) -> str:
    if state != "stale":
        return (
            f"author the scene files for {shape} (formats.md), "
            f"scaffold.py --shape {shape}, then the check gate"
        )
    if "file:storyboard.md" in reasons:
        scenes = ", ".join(changed_scenes(run, doc)) or "the scenes the edit touches"
        return f"author the scene files for {scenes}, then re-scaffold"
    action = (
        "re-scaffold (scaffold.py rewrites the timing; scene files stay as they are)"
    )
    if flagged := flagged_scenes(run, doc, shape):
        pct = round(SCENE_DRIFT * 100)
        action += (
            f"; look again at scenes {', '.join(flagged)} "
            f"(duration moved over {pct} percent)"
        )
    return action


def _encode_action(run: Path, doc: dict[str, Any], shape: str | None) -> str:
    at = "<poster time>"
    path = recorded_path(doc, "encode", shape, "encode.json")
    if path is not None and (found := _inside(run, path)).is_file():
        at = str(json.loads(found.read_text(encoding="utf-8")).get("poster_at", at))
    return f"encode.py --shape {shape} --poster-at {at}"


def action_for(
    run: Path,
    doc: dict[str, Any],
    name: str,
    shape: str | None,
    state: str,
    reasons: list[str],
) -> str:
    if state == "fresh":
        return ""
    if name == "voice":
        return _voice_action(run, doc, reasons)
    if name == "timing" and is_vm(doc):
        return "vm_compose.py align, then timing.py vtt and lanes"
    if name == "compose" and is_vm(doc):
        return (
            f"vm_compose.py compose --shape {shape}, scaffold.py --shape {shape}, "
            "then the check gate"
        )
    if name == "compose":
        return _compose_action(run, doc, shape, state, reasons)
    if name == "encode":
        return _encode_action(run, doc, shape)
    if name == "deliver":
        return (
            f"deliver.py --shape {shape}: writes a new revision (.rN) and leaves "
            "earlier deliveries as they are"
        )
    return PLAIN_ACTIONS[name]


def plan_rows(run: Path, doc: dict[str, Any]) -> list[dict[str, Any]]:
    idents = required(doc)
    rows: dict[Ident, dict[str, Any]] = {}
    for name, shape in idents:
        state, reasons, modified = _judge(run, doc, name, shape)
        if state == "fresh":
            bad = [
                f"upstream: {u}" + (f"@{s}" if s else "")
                for u, s in upstream_of(name, shape, idents)
                if rows[(u, s)]["state"] in ("stale", "unknown")
            ]
            if bad:
                state, reasons = "stale", bad
        rows[(name, shape)] = {
            "name": name,
            "shape": shape,
            "state": state,
            "reasons": reasons,
            "modified": modified,
            "action": action_for(run, doc, name, shape, state, reasons),
        }
    result = list(rows.values())
    formats = doc["interview"]["formats"]
    for rec in doc["stages"]:
        if rec["name"] in PER_SHAPE and rec["shape"] not in formats:
            result.append(
                {
                    "name": rec["name"],
                    "shape": rec["shape"],
                    "state": "dropped",
                    "reasons": ["shape is no longer in formats"],
                    "modified": [],
                    "action": "none (files are kept)",
                }
            )
    return result
