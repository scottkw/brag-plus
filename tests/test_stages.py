"""Tests for stages.py: the DAG, input hashes, stale rows and actions."""

import hashlib
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from types import ModuleType
from typing import Any

SCRIPTS = Path(__file__).resolve().parent.parent / "skills" / "brag-plus" / "scripts"


def _load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        f"{name}_stages_test", SCRIPTS / f"{name}.py"
    )
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {name}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


stages = _load("stages")
manifest = _load("manifest")

INTERVIEW: dict[str, Any] = {
    "topic": "Tidy",
    "tone": "default",
    "tone_words": None,
    "visual_mode": "mockup",
    "voice": {"provider": "kokoro", "voice": "am_puck", "speed": 0.95, "model": None},
    "length_s": 30,
    "formats": ["16:9"],
    "series": False,
    "site_url": None,
}
CUES = {
    "cues": [
        {"id": "C1", "scene": "S1", "text": "Drag a task."},
        {"id": "C2", "scene": "S2", "text": "It lands on today."},
    ]
}
TIMING = {
    "scenes": [
        {"id": "S1", "composition": "scene-s1", "start": 0.0, "end": 5.0},
        {"id": "S2", "composition": "scene-s2", "start": 5.0, "end": 10.0},
    ]
}
HOSTS = "".join(
    f'<div id="scene-s{n}" data-composition-id="scene-s{n}" '
    f'data-composition-src="compositions/scene-s{n}.html" data-start="{(n - 1) * 5}" '
    f'data-duration="5"></div>\n'
    for n in (1, 2)
)
FILES: dict[str, bytes] = {
    "facts.md": b"F1. A fact.\n",
    "plan.md": b"plan\n",
    "storyboard.md": b"storyboard\n",
    "cues.json": json.dumps(CUES).encode(),
    "voice/durations.json": b'{"voice": "am_puck", "cues": []}',
    "timing.json": json.dumps(TIMING).encode(),
    "captions.vtt": b"WEBVTT\n",
    "bed-lane.json": b"{}",
    "comp/index.html": HOSTS.encode(),
    "comp/compositions/scene-s1.html": b"<div>1</div>",
    "render/master.mp4": b"master",
    "encode/web.mp4": b"web",
    "encode/encode.json": json.dumps({"poster_at": 4.2}).encode(),
    "review/review.txt": b"PASS",
    "deliver/x.json": b"{}",
}
CHAIN: list[tuple[str, list[str]]] = [
    ("facts", ["facts.md"]),
    ("plan", ["plan.md"]),
    ("storyboard", ["storyboard.md"]),
    ("cues", ["cues.json"]),
    ("voice", ["voice/durations.json"]),
    ("timing", ["timing.json", "captions.vtt", "bed-lane.json"]),
    ("compose", ["comp/index.html"]),
    ("render", ["render/master.mp4"]),
    ("encode", ["encode/encode.json", "encode/web.mp4"]),
    ("review", ["review/review.txt"]),
    ("deliver", ["deliver/x.json"]),
]


CHAIN_NAMES = [name for name, _ in CHAIN]
VM_FILES: dict[str, bytes] = {
    "vm/vm.json": b'{"anchor": {"event": "down", "n": 1}}',
    "vm/scene.sh": b"#!/bin/sh\n",
    "vm/footage.json": b'{"take": 1}',
    "vm/takes.jsonl": b"{}\n",
    "vm/anchors.json": b'{"schema_version": 1}',
}


def write(run: Path, rel: str, data: bytes) -> None:
    (run / rel).parent.mkdir(parents=True, exist_ok=True)
    (run / rel).write_bytes(data)


class StageTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.run_dir = Path(self._tmp.name).resolve()
        self.doc: dict[str, Any] = {
            "schema_version": 3,
            "slug": "tidy",
            "created": "2026-11-29",
            "interview": json.loads(json.dumps(INTERVIEW)),
            "resolved": None,
            "elevenlabs": None,
            "series_clip": None,
            "wiring": None,
            "leaks": [],
            "stages": [],
        }
        for rel, data in FILES.items():
            write(self.run_dir, rel, data)
        for name, artifacts in CHAIN:
            self.record(name, artifacts)

    def record(
        self, name: str, artifacts: list[str], shape: str | None = None
    ) -> dict[str, Any]:
        if name in stages.PER_SHAPE and shape is None:
            shape = "16:9"
        inputs = stages.inputs_for(self.run_dir, self.doc, name, shape, [])
        rec: dict[str, Any] = {
            "name": name,
            "shape": shape,
            "status": "done",
            "note": None,
            "artifacts": [
                {
                    "path": rel,
                    "sha256": hashlib.sha256(
                        (self.run_dir / rel).read_bytes()
                    ).hexdigest(),
                    "bytes": 1,
                }
                for rel in artifacts
            ],
            "inputs": inputs,
            "input_hash": stages.input_hash(name, shape, inputs),
        }
        self.doc["stages"] = [
            s for s in self.doc["stages"] if (s["name"], s["shape"]) != (name, shape)
        ] + [rec]
        manifest.validate(self.doc)
        return rec

    def rows(self) -> dict[tuple[str, str | None], dict[str, Any]]:
        return {
            (r["name"], r["shape"]): r for r in stages.plan_rows(self.run_dir, self.doc)
        }

    def test_tables_cover_every_stage(self) -> None:
        self.assertEqual(set(stages.STAGE_VERSION), set(stages.ORDER))
        self.assertTrue(all(isinstance(v, int) for v in stages.STAGE_VERSION.values()))
        expected = [n for n in manifest.STAGE_NAMES if n not in ("interview", "tools")]
        self.assertEqual(list(stages.ORDER), expected)
        self.assertEqual(stages.PER_SHAPE, manifest.PER_SHAPE_STAGES)
        self.assertEqual(set(stages.UPSTREAM), set(stages.ORDER))
        for name, ups in stages.UPSTREAM.items():
            for up in ups:
                self.assertLess(stages.ORDER.index(up), stages.ORDER.index(name))

    def test_voice_change_invalidates_voice_and_everything_downstream(self) -> None:
        self.doc["interview"]["voice"]["voice"] = "am_michael"
        rows = self.rows()
        self.assertEqual(rows[("voice", None)]["state"], "stale")
        self.assertEqual(rows[("voice", None)]["reasons"], ["param:voice"])
        for name in ("timing", "compose", "render", "encode", "review", "deliver"):
            shape = "16:9" if name in stages.PER_SHAPE else None
            self.assertEqual(rows[(name, shape)]["state"], "stale", name)
        for name in ("facts", "plan", "storyboard", "cues"):
            self.assertEqual(rows[(name, None)]["state"], "fresh", name)

    def test_one_changed_line_names_its_cue_and_kokoro_redoes_only_that_cue(
        self,
    ) -> None:
        CUES2 = json.loads(json.dumps(CUES))
        CUES2["cues"][1]["text"] = "It lands on today, done."
        write(self.run_dir, "cues.json", json.dumps(CUES2).encode())
        voice = self.rows()[("voice", None)]
        self.assertEqual(voice["reasons"], ["cue:C2"])
        self.assertIn("synth.py --only C2", voice["action"])
        self.assertIn("timing.py transcribe --only C2", voice["action"])
        self.assertEqual(voice["modified"], [])
        self.assertEqual(self.rows()[("cues", None)]["modified"], ["cues.json"])

    def test_elevenlabs_changed_line_is_a_full_synth_the_cache_makes_cheap(
        self,
    ) -> None:
        self.doc["interview"]["voice"] = {
            "provider": "elevenlabs",
            "voice": "x",
            "speed": 1.0,
            "model": "eleven_v4",
        }
        self.record("voice", ["voice/durations.json"])
        CUES2 = json.loads(json.dumps(CUES))
        CUES2["cues"][0]["text"] = "Drag a task over."
        write(self.run_dir, "cues.json", json.dumps(CUES2).encode())
        voice = self.rows()[("voice", None)]
        self.assertEqual(voice["reasons"], ["cue:C1"])
        self.assertIn("eleven.py synth", voice["action"])
        self.assertNotIn("--only", voice["action"])

    def test_an_added_cue_is_a_full_kokoro_synth(self) -> None:
        CUES2 = json.loads(json.dumps(CUES))
        CUES2["cues"].append({"id": "C3", "scene": "S3", "text": "And done."})
        write(self.run_dir, "cues.json", json.dumps(CUES2).encode())
        voice = self.rows()[("voice", None)]
        self.assertEqual(voice["reasons"], ["cue:C3"])
        self.assertNotIn("--only", voice["action"])

    def test_compose_stale_from_timing_alone_is_a_rescaffold_with_flagged_scenes(
        self,
    ) -> None:
        longer = json.loads(json.dumps(TIMING))
        longer["scenes"][1]["end"] = 12.0  # scene 2: 5 s -> 7 s, over 15 percent
        longer["scenes"][0]["end"] = 5.2  # scene 1: 5 s -> 5.2 s, under
        write(self.run_dir, "timing.json", json.dumps(longer).encode())
        compose = self.rows()[("compose", "16:9")]
        self.assertEqual(compose["state"], "stale")
        self.assertIn("file:timing.json", compose["reasons"])
        self.assertTrue(compose["action"].startswith("re-scaffold"))
        self.assertIn("S2", compose["action"])
        self.assertNotIn("S1", compose["action"])

    def test_compose_stale_from_storyboard_says_author_the_changed_scenes(
        self,
    ) -> None:
        # the voice record still holds the old line for C2; cues.json now has a new one
        CUES2 = json.loads(json.dumps(CUES))
        CUES2["cues"][1]["text"] = "Changed line."
        write(self.run_dir, "cues.json", json.dumps(CUES2).encode())
        write(self.run_dir, "storyboard.md", b"storyboard, edited\n")
        compose = self.rows()[("compose", "16:9")]
        self.assertIn("file:storyboard.md", compose["reasons"])
        self.assertTrue(compose["action"].startswith("author"))
        self.assertIn("S2", compose["action"])
        self.assertIn("re-scaffold", compose["action"])

    def test_encode_review_deliver_actions_are_precise_and_never_destructive(
        self,
    ) -> None:
        write(self.run_dir, "render/master.mp4", b"a new master")
        rows = self.rows()
        self.assertIn("--poster-at 4.2", rows[("encode", "16:9")]["action"])
        self.assertIn("every frame", rows[("review", "16:9")]["action"])
        deliver = rows[("deliver", "16:9")]["action"]
        self.assertIn(".rN", deliver)
        for row in rows.values():
            low = row["action"].lower()
            for word in ("delete", "remove", "overwrite"):
                self.assertNotIn(word, low)

    def test_a_shape_removed_from_formats_is_dropped_never_deleted(self) -> None:
        self.doc["interview"]["formats"] = ["9:16"]
        rows = self.rows()
        self.assertEqual(rows[("compose", "16:9")]["state"], "dropped")
        self.assertEqual(rows[("compose", "9:16")]["state"], "missing")
        self.assertTrue((self.run_dir / "deliver" / "x.json").exists())
        self.assertEqual(
            [r["state"] for k, r in rows.items() if k[1] == "16:9"], ["dropped"] * 5
        )

    def test_a_modified_artifact_is_listed_and_staleness_follows_through_inputs(
        self,
    ) -> None:
        write(self.run_dir, "facts.md", b"F1. An edited fact.\n")
        rows = self.rows()
        self.assertEqual(rows[("facts", None)]["modified"], ["facts.md"])
        self.assertEqual(rows[("plan", None)]["reasons"], ["file:facts.md"])
        self.assertEqual(rows[("deliver", "16:9")]["state"], "stale")

    def test_an_unrecorded_upstream_shows_as_a_record_key_not_a_crash(self) -> None:
        self.doc["stages"] = [s for s in self.doc["stages"] if s["name"] != "encode"]
        inputs = stages.inputs_for(self.run_dir, self.doc, "deliver", "16:9", [])
        self.assertEqual(inputs["record:encode@16:9"], "absent")
        self.assertIn("file:captions.vtt", inputs)

    def test_input_hash_depends_on_stage_shape_version_and_inputs(self) -> None:
        base = stages.input_hash("render", "16:9", {"a": "b"})
        self.assertEqual(base, stages.input_hash("render", "16:9", {"a": "b"}))
        self.assertNotEqual(base, stages.input_hash("render", "9:16", {"a": "b"}))
        self.assertNotEqual(base, stages.input_hash("render", "16:9", {"a": "c"}))
        self.assertNotEqual(base, stages.input_hash("encode", "16:9", {"a": "b"}))
        stages.STAGE_VERSION["render"] += 1
        try:
            self.assertNotEqual(base, stages.input_hash("render", "16:9", {"a": "b"}))
            self.assertEqual(
                self.rows()[("render", "16:9")]["reasons"], ["stage version"]
            )
        finally:
            stages.STAGE_VERSION["render"] -= 1

    def test_a_review_recorded_before_the_privacy_scan_is_stale(self) -> None:
        self.assertEqual(stages.STAGE_VERSION["review"], 2)
        self.assertEqual(self.rows()[("review", "16:9")]["state"], "fresh")
        stages.STAGE_VERSION["review"] = 1
        try:
            self.record("review", ["review/review.txt"])
        finally:
            stages.STAGE_VERSION["review"] = 2
        rows = self.rows()
        self.assertEqual(rows[("review", "16:9")]["state"], "stale")
        self.assertEqual(rows[("review", "16:9")]["reasons"], ["stage version"])
        self.assertIn("frame_scan.py scan", rows[("review", "16:9")]["action"])
        self.assertEqual(rows[("deliver", "16:9")]["state"], "stale")
        self.assertEqual(rows[("encode", "16:9")]["state"], "fresh")

    def test_a_mockup_run_does_not_take_the_screenshot_files_as_compose_inputs(
        self,
    ) -> None:
        write(self.run_dir, "shots/plan.json", b"{}")
        inputs = stages.inputs_for(self.run_dir, self.doc, "compose", "16:9", [])
        self.assertFalse(any(k.startswith("file:shots/") for k in inputs))
        write(self.run_dir, "shots/plan.json", b'{"edited": true}')
        self.assertEqual(self.rows()[("compose", "16:9")]["state"], "fresh")

    def test_a_changed_screenshot_plan_re_runs_compose_and_everything_after(
        self,
    ) -> None:
        self.doc["interview"]["visual_mode"] = "screenshots"
        write(self.run_dir, "shots/shots.json", b"{}")
        write(self.run_dir, "shots/plan.json", b"{}")
        inputs = stages.inputs_for(self.run_dir, self.doc, "compose", "16:9", [])
        self.assertIn("file:shots/shots.json", inputs)
        self.assertIn("file:shots/plan.json", inputs)
        self.record("compose", ["comp/index.html"])
        self.assertEqual(self.rows()[("compose", "16:9")]["state"], "fresh")
        write(self.run_dir, "shots/plan.json", b'{"scenes": []}')
        rows = self.rows()
        self.assertEqual(rows[("compose", "16:9")]["state"], "stale")
        self.assertEqual(rows[("compose", "16:9")]["reasons"], ["file:shots/plan.json"])
        for name in ("render", "encode", "review", "deliver"):
            self.assertEqual(rows[(name, "16:9")]["state"], "stale", name)
        self.assertEqual(rows[("timing", None)]["state"], "fresh")

    def test_tree_hash_sees_scene_files_and_skips_hyperframes_state(self) -> None:
        before = stages.tree_hash(self.run_dir, "comp")
        write(self.run_dir, "comp/.hyperframes/cache.bin", b"noise")
        self.assertEqual(stages.tree_hash(self.run_dir, "comp"), before)
        write(self.run_dir, "comp/compositions/scene-s1.html", b"<div>edited</div>")
        self.assertNotEqual(stages.tree_hash(self.run_dir, "comp"), before)
        self.assertEqual(self.rows()[("render", "16:9")]["reasons"], ["tree:comp"])
        self.assertEqual(stages.tree_hash(self.run_dir, "nowhere"), "absent")

    def test_paths_outside_the_run_folder_are_refused(self) -> None:
        for rel in ("../outside.txt", "/etc/hosts"):
            with self.subTest(rel), self.assertRaises(ValueError):
                stages.file_hash(self.run_dir, rel)
        (self.run_dir / "link").symlink_to(self.run_dir.parent)
        with self.assertRaises(ValueError):
            stages.file_hash(self.run_dir, "link/x")
        with self.assertRaises(ValueError):
            stages.inputs_for(self.run_dir, self.doc, "wiring", None, ["../x"])

    def test_player_and_wiring_rows_follow_series_and_the_wiring_record(self) -> None:
        self.assertNotIn(("player", "16:9"), self.rows())
        self.assertNotIn(("wiring", None), self.rows())
        self.doc["interview"]["series"] = True
        self.assertEqual(self.rows()[("player", "16:9")]["state"], "missing")
        inputs = {"file:deliver/x.json": "absent"}
        self.doc["stages"].append(
            {
                "name": "wiring",
                "shape": None,
                "status": "done",
                "note": None,
                "artifacts": [],
                "inputs": inputs,
                "input_hash": stages.input_hash("wiring", None, inputs),
            }
        )
        wiring = self.rows()[("wiring", None)]
        self.assertEqual(wiring["state"], "stale")  # x.json exists now, was absent
        self.assertIn("wire_hero.py plan", wiring["action"])

    def test_a_series_parent_skips_the_stages_its_clip_runs_hold(self) -> None:
        self.doc["interview"]["series"] = True
        names = [name for name, _ in self.rows()]
        self.assertEqual(names, ["facts", "plan", "player"])
        self.doc["series_clip"] = {"index": 1, "id": "one"}  # a clip run
        self.doc["interview"]["series"] = False
        self.assertIn(("deliver", "16:9"), self.rows())

    def make_vm(self) -> None:
        """Turn the chain into a VM run: the record stage, then every stage after it
        re-recorded so the VM files are part of their inputs."""
        self.doc["interview"]["visual_mode"] = "vm"
        for rel, data in VM_FILES.items():
            write(self.run_dir, rel, data)
        self.record("record", ["vm/footage.json", "vm/takes.jsonl"])
        for name, artifacts in CHAIN[CHAIN_NAMES.index("timing") :]:
            self.record(name, artifacts)

    def downstream(self) -> list[tuple[str, str | None]]:
        return [
            (n, "16:9" if n in stages.PER_SHAPE else None)
            for n in ("timing", "compose", "render", "encode", "review", "deliver")
        ]

    def test_a_vm_run_lists_record_between_voice_and_timing_other_modes_do_not(
        self,
    ) -> None:
        for mode in ("mockup", "screenshots"):
            self.doc["interview"]["visual_mode"] = mode
            self.assertNotIn("record", [n for n, _ in stages.required(self.doc)])
        self.doc["interview"]["visual_mode"] = "vm"
        names = [n for n, _ in stages.required(self.doc)]
        self.assertEqual(names.index("record"), names.index("voice") + 1)
        self.assertEqual(names.index("timing"), names.index("record") + 1)
        self.assertEqual(stages.UPSTREAM["record"], ())
        self.assertIn("record", stages.UPSTREAM["timing"])

    def test_a_fully_recorded_vm_run_is_fresh(self) -> None:
        self.make_vm()
        self.assertEqual({r["state"] for r in self.rows().values()}, {"fresh"})

    def test_editing_scene_sh_makes_record_and_everything_after_it_stale(self) -> None:
        self.make_vm()
        write(self.run_dir, "vm/scene.sh", b"#!/bin/sh\necho changed\n")
        rows = self.rows()
        self.assertEqual(rows[("record", None)]["state"], "stale")
        self.assertEqual(rows[("record", None)]["reasons"], ["file:vm/scene.sh"])
        for ident in self.downstream():
            self.assertEqual(rows[ident]["state"], "stale", ident)
            self.assertEqual(rows[ident]["reasons"][0].split(":")[0], "upstream")
        for name in ("facts", "plan", "storyboard", "cues", "voice"):
            self.assertEqual(rows[(name, None)]["state"], "fresh", name)
        action = rows[("record", None)]["action"]
        self.assertIn("session.sh", action)
        self.assertIn("vm_footage.py", action)

    def test_a_new_accepted_take_makes_timing_and_compose_stale_not_record(
        self,
    ) -> None:
        self.make_vm()
        write(self.run_dir, "vm/footage.json", b'{"take": 2}')
        rows = self.rows()
        self.assertEqual(rows[("record", None)]["state"], "fresh")
        self.assertEqual(rows[("record", None)]["modified"], ["vm/footage.json"])
        self.assertEqual(rows[("timing", None)]["reasons"], ["file:vm/footage.json"])
        self.assertEqual(rows[("compose", "16:9")]["state"], "stale")
        for name in ("render", "encode", "review", "deliver"):
            self.assertEqual(rows[(name, "16:9")]["state"], "stale", name)
        self.assertIn("vm_compose.py align", rows[("timing", None)]["action"])
        self.assertIn("vm_compose.py compose", rows[("compose", "16:9")]["action"])

    def test_changing_the_anchors_makes_timing_and_compose_stale(self) -> None:
        self.make_vm()
        write(self.run_dir, "vm/anchors.json", b'{"schema_version": 1, "cues": {}}')
        rows = self.rows()
        self.assertEqual(rows[("record", None)]["state"], "fresh")
        self.assertEqual(rows[("timing", None)]["state"], "stale")
        self.assertIn("file:vm/anchors.json", rows[("timing", None)]["reasons"])
        self.assertEqual(rows[("compose", "16:9")]["state"], "stale")
        self.assertIn("file:vm/anchors.json", rows[("compose", "16:9")]["reasons"])

    def test_a_voice_change_leaves_record_fresh(self) -> None:
        self.make_vm()
        self.doc["interview"]["voice"]["voice"] = "am_michael"
        rows = self.rows()
        self.assertEqual(rows[("voice", None)]["state"], "stale")
        self.assertEqual(rows[("timing", None)]["state"], "stale")
        self.assertEqual(rows[("record", None)]["state"], "fresh")

    def test_other_modes_do_not_take_the_vm_files_as_inputs(self) -> None:
        for name, shape in (("timing", None), ("compose", "16:9")):
            inputs = stages.inputs_for(self.run_dir, self.doc, name, shape, [])
            self.assertFalse(any(k.startswith("file:vm/") for k in inputs), name)
        write(self.run_dir, "vm/anchors.json", b"{}")
        self.assertEqual({r["state"] for r in self.rows().values()}, {"fresh"})

    def test_a_vm_run_from_before_record_existed_opens_and_asks_for_the_stage(
        self,
    ) -> None:
        self.doc["interview"]["visual_mode"] = "vm"
        manifest.validate(self.doc)
        rows = self.rows()
        self.assertEqual(rows[("record", None)]["state"], "missing")
        self.assertIn("session.sh", rows[("record", None)]["action"])

    def test_a_record_stage_on_a_non_vm_run_validates_and_adds_no_row(self) -> None:
        self.record("record", ["facts.md"])
        manifest.validate(self.doc)
        self.assertNotIn(("record", None), self.rows())

    def test_a_series_clip_in_vm_mode_holds_a_record_stage_its_parent_does_not(
        self,
    ) -> None:
        self.doc["interview"]["visual_mode"] = "vm"
        self.doc["interview"]["series"] = True
        self.assertNotIn("record", [n for n, _ in stages.required(self.doc)])
        self.doc["series_clip"] = {"index": 1, "id": "one"}
        self.doc["interview"]["series"] = False
        self.assertIn("record", [n for n, _ in stages.required(self.doc)])
        self.assertIn("record", stages.CLIP_STAGES)


if __name__ == "__main__":
    unittest.main()
