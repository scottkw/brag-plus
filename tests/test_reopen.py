"""End-to-end tests for reopen.py over runs built through manifest.py."""

import contextlib
import hashlib
import importlib.util
import io
import json
import tempfile
import unittest
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import Any, cast

SCRIPTS = Path(__file__).resolve().parent.parent / "skills" / "brag-plus" / "scripts"


def _load(name: str) -> ModuleType:
    path = SCRIPTS / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"{name}_under_test", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {name}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


manifest_main = cast(Callable[[list[str] | None], int], _load("manifest").main)
reopen_main = cast(Callable[[list[str] | None], int], _load("reopen").main)

SHAPE_STAGES = ("compose", "render", "encode", "review", "deliver")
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
# (stage, artifact paths) in the order SKILL.md records them
STAGES: list[tuple[str, list[str]]] = [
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
FILES: dict[str, bytes] = {
    "facts.md": b"F1. A fact.\n",
    "plan.md": b"plan\n",
    "storyboard.md": b"storyboard\n",
    "cues.json": json.dumps(CUES).encode(),
    "voice/C1.wav": b"wav1",
    "voice/C2.wav": b"wav2",
    "voice/durations.json": b'{"voice": "am_puck"}',
    "timing.json": json.dumps(
        {"scenes": [{"id": "S1", "composition": "scene-s1", "start": 0, "end": 5}]}
    ).encode(),
    "captions.vtt": b"WEBVTT\n",
    "bed-lane.json": b"{}",
    "comp/index.html": b'<div data-composition-id="scene-s1" data-duration="5"></div>',
    "comp/compositions/scene-s1.html": b"<div>1</div>",
    "render/master.mp4": b"master",
    "encode/web.mp4": b"web",
    "encode/encode.json": b"{}",
    "review/review.txt": b"PASS",
    "deliver/x.json": b"{}",
}
SCHEMA_1_DOC: dict[str, Any] = {
    "schema_version": 1,
    "slug": "tidy",
    "created": "2026-11-20",
    "interview": {
        **{k: v for k, v in INTERVIEW.items() if k not in ("formats", "voice")},
        "format": "16:9",
        "voice": {"provider": "kokoro", "voice": "am_puck", "speed": 0.95},
    },
    "resolved": None,
    "stages": [
        {"name": "facts", "status": "done", "note": None, "artifacts": []},
        {"name": "deliver", "status": "done", "note": None, "artifacts": []},
    ],
}


def quiet(main: Callable[[list[str] | None], int], *argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = main(list(argv))
        except SystemExit as exc:
            code = cast(int, exc.code)
    return code, out.getvalue(), err.getvalue()


class ReopenTracerTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name).resolve()

    def write_interview(self, **changes: object) -> Path:
        path = self.root / "answers.json"
        path.write_text(json.dumps({**INTERVIEW, **changes}))
        return path

    def record(
        self, run: Path, name: str, *artifacts: str, shape: str = "16:9"
    ) -> None:
        argv = ["stage", "--run", str(run), "--name", name, "--status", "done"]
        if name in SHAPE_STAGES:
            argv += ["--shape", shape]
        for rel in artifacts:
            argv += ["--artifact", rel]
        code, _, err = quiet(manifest_main, *argv)
        self.assertEqual(code, 0, err)

    def finished_run(self) -> Path:
        code, out, err = quiet(
            manifest_main,
            *["init", "--root", str(self.root), "--date", "2026-11-29"],
            *["--answers-file", str(self.write_interview())],
        )
        self.assertEqual(code, 0, err)
        run = Path(out.strip())
        for rel, data in FILES.items():
            (run / rel).parent.mkdir(parents=True, exist_ok=True)
            (run / rel).write_bytes(data)
        for name, artifacts in STAGES:
            self.record(run, name, *artifacts)
        return run

    def plan(self, run: Path) -> list[dict[str, Any]]:
        code, out, err = quiet(reopen_main, "plan", "--run", str(run), "--json")
        self.assertEqual(code, 0, err)
        return cast("list[dict[str, Any]]", json.loads(out))

    @staticmethod
    def states(rows: list[dict[str, Any]]) -> dict[tuple[str, str | None], str]:
        return {(r["name"], r["shape"]): r["state"] for r in rows}

    def test_a_finished_run_is_fresh_everywhere(self) -> None:
        rows = self.plan(self.finished_run())
        self.assertEqual(len(rows), 11)  # six shared stages and compose..deliver once
        self.assertEqual({r["state"] for r in rows}, {"fresh"})
        self.assertEqual([r["action"] for r in rows], [""] * 11)

    def test_adding_9x16_makes_exactly_its_five_stages_missing(self) -> None:
        run = self.finished_run()
        code, _, err = quiet(
            manifest_main,
            *["interview", "--run", str(run)],
            *["--answers-file", str(self.write_interview(formats=["16:9", "9:16"]))],
        )
        self.assertEqual(code, 0, err)
        states = self.states(self.plan(run))
        new = {k for k, v in states.items() if v == "missing"}
        self.assertEqual(new, {(n, "9:16") for n in SHAPE_STAGES})
        self.assertEqual({v for k, v in states.items() if k not in new}, {"fresh"})

    def test_every_listed_shape_has_a_full_row_set(self) -> None:
        run = self.finished_run()
        quiet(
            manifest_main,
            *["interview", "--run", str(run)],
            *["--answers-file", str(self.write_interview(formats=["9:16", "1:1"]))],
        )
        rows = self.plan(run)
        for shape in ("9:16", "1:1"):
            names = [r["name"] for r in rows if r["shape"] == shape]
            self.assertEqual(names, list(SHAPE_STAGES))
        # the old 16:9 records stay, reported as dropped and never deleted
        dropped = [r for r in rows if r["state"] == "dropped"]
        self.assertEqual(len(dropped), 5)
        self.assertTrue((run / "deliver" / "x.json").exists())

    def test_a_changed_input_is_stale_with_its_reason_and_downstream_follows(
        self,
    ) -> None:
        run = self.finished_run()
        (run / "voice" / "durations.json").write_bytes(b'{"voice": "am_michael"}')
        rows = {r["name"]: r for r in self.plan(run)}
        self.assertEqual(rows["voice"]["modified"], ["voice/durations.json"])
        self.assertEqual(rows["voice"]["state"], "fresh")  # its own inputs did not move
        self.assertEqual(rows["timing"]["state"], "stale")
        self.assertEqual(rows["timing"]["reasons"], ["file:voice/durations.json"])
        self.assertEqual(rows["compose"]["state"], "stale")
        self.assertIn("upstream: review@16:9", rows["deliver"]["reasons"])
        self.assertEqual(rows["facts"]["state"], "fresh")

    def test_schema_1_run_opens_as_schema_3_with_unknown_stages(self) -> None:
        run = self.root / "old"
        run.mkdir()
        (run / "run.json").write_text(json.dumps(SCHEMA_1_DOC))
        code, out, err = quiet(manifest_main, "show", "--run", str(run))
        self.assertEqual(code, 0, err)
        doc = json.loads(out)
        self.assertEqual(doc["schema_version"], 3)
        self.assertEqual(doc["interview"]["formats"], ["16:9"])
        states = self.states(self.plan(run))
        self.assertEqual(states[("facts", None)], "unknown")
        self.assertEqual(states[("deliver", "16:9")], "unknown")
        self.assertEqual(states[("plan", None)], "missing")

    def test_exit_codes(self) -> None:
        empty = self.root / "empty"
        empty.mkdir()
        self.assertEqual(quiet(reopen_main, "plan", "--run", str(empty))[0], 3)
        (empty / "run.json").write_text("{nope")
        self.assertEqual(quiet(reopen_main, "plan", "--run", str(empty))[0], 1)
        self.assertEqual(quiet(reopen_main, "plan", "--run", "relative")[0], 2)
        self.assertEqual(quiet(reopen_main)[0], 2)

    def test_table_output_lists_every_stage(self) -> None:
        run = self.finished_run()
        code, out, _ = quiet(reopen_main, "plan", "--run", str(run))
        self.assertEqual(code, 0)
        lines = out.splitlines()
        self.assertEqual(len(lines), 12)
        self.assertTrue(lines[0].startswith("stage"))
        self.assertIn("deliver", lines[-1])

    def test_recording_hashes_match_a_recomputation(self) -> None:
        run = self.finished_run()
        doc = json.loads((run / "run.json").read_text())
        facts = doc["stages"][0]
        digest = hashlib.sha256(FILES["facts.md"]).hexdigest()
        self.assertEqual(facts["inputs"], {"file:facts.md": digest})

    def plan_text(self, run: Path) -> str:
        return " ".join(f"{r['name']}={r['state']}" for r in self.plan(run))

    def downgrade(self, run: Path) -> None:
        """Rewrite a finished run's run.json the way Phase 2 wrote it (schema 1)."""
        doc = json.loads((run / "run.json").read_text())
        iv = doc["interview"]
        iv["format"] = iv.pop("formats")[0]
        del iv["voice"]["model"]
        for key in ("elevenlabs", "series_clip", "wiring", "leaks"):
            del doc[key]
        for st in doc["stages"]:
            for key in ("shape", "inputs", "input_hash"):
                del st[key]
        doc["schema_version"] = 1
        (run / "run.json").write_text(json.dumps(doc))

    def test_open_baselines_an_intact_phase_2_run_and_plan_is_then_fresh(self) -> None:
        run = self.finished_run()
        self.downgrade(run)
        self.assertIn("facts=unknown", self.plan_text(run))
        code, out, err = quiet(reopen_main, "open", "--run", str(run))
        self.assertEqual(code, 0, err)
        self.assertEqual(out.count("baselined"), 11)
        self.assertIn("baseline ok", out)
        self.assertEqual({r["state"] for r in self.plan(run)}, {"fresh"})
        self.assertEqual(
            json.loads((run / "run.json").read_text())["schema_version"], 3
        )

    def test_open_leaves_a_changed_artifact_and_what_follows_it_unknown(self) -> None:
        run = self.finished_run()
        self.downgrade(run)
        (run / "storyboard.md").write_bytes(b"edited after the run\n")
        code, out, _ = quiet(reopen_main, "open", "--run", str(run))
        self.assertEqual(code, 0)
        self.assertRegex(
            out, r"storyboard +unknown: artifact changed on disk: storyboard\.md"
        )
        self.assertIn("cues", out)
        self.assertIn("upstream storyboard is unknown", out)
        states = self.states(self.plan(run))
        self.assertEqual(states[("facts", None)], "fresh")
        self.assertEqual(states[("storyboard", None)], "unknown")
        self.assertEqual(states[("deliver", "16:9")], "unknown")  # follows its upstream

    def test_open_refuses_a_voice_that_is_not_the_recorded_choice(self) -> None:
        run = self.finished_run()
        self.downgrade(run)
        doc = json.loads((run / "run.json").read_text())
        doc["interview"]["voice"]["voice"] = "bm_george"
        (run / "run.json").write_text(json.dumps(doc))
        code, out, _ = quiet(reopen_main, "open", "--run", str(run))
        self.assertEqual(code, 0)
        self.assertIn("voice", out)
        self.assertIn("voice on disk is kokoro:am_puck", out)
        states = self.states(self.plan(run))
        self.assertEqual(states[("voice", None)], "unknown")
        self.assertEqual(states[("timing", None)], "unknown")

    def test_open_is_idempotent_and_keeps_existing_baselines(self) -> None:
        run = self.finished_run()
        code, out, _ = quiet(reopen_main, "open", "--run", str(run))
        self.assertEqual(code, 0)
        self.assertEqual(out.count("kept"), 11)

    def make_listed_run(self, date: str, topic: str, **changes: object) -> Path:
        code, out, err = quiet(
            manifest_main,
            *["init", "--root", str(self.root), "--date", date],
            *["--answers-file", str(self.write_interview(topic=topic, **changes))],
        )
        self.assertEqual(code, 0, err)
        return Path(out.strip())

    def test_list_is_newest_first_and_shows_series_and_unreadable_runs(self) -> None:
        self.make_listed_run("2026-11-01", "Zeta")
        self.make_listed_run("2026-11-20", "Beta", formats=["16:9", "9:16"])
        parent = self.make_listed_run("2026-11-20", "Alpha", series=True)
        (parent / "series.json").write_text(json.dumps({"clips": [{}, {}, {}]}))
        broken = self.root / "brag-plus-runs" / "2026-11-05-broken"
        broken.mkdir()
        (broken / "run.json").write_text("{nope")
        code, out, err = quiet(reopen_main, "list", "--root", str(self.root))
        self.assertEqual(code, 0, err)
        lines = out.splitlines()[1:]
        self.assertEqual(
            [line.split()[1] for line in lines], ["alpha", "beta", "broken", "zeta"]
        )
        self.assertIn("yes, 3 clips", lines[0])
        self.assertIn("16:9,9:16", lines[1])
        self.assertIn("kokoro:am_puck", lines[1])
        self.assertIn("unreadable: run.json: not valid JSON", lines[2])
        self.assertEqual(quiet(reopen_main, "list", "--root", "relative")[0], 2)

    def test_a_corrupt_series_json_does_not_stop_the_listing(self) -> None:
        self.make_listed_run("2026-11-01", "Good")
        for n, text in enumerate(("{nope", "[1, 2]", '"x"', "null"), start=2):
            bad = self.make_listed_run(f"2026-11-0{n}", f"Bad{n}", series=True)
            (bad / "series.json").write_text(text)
        code, out, err = quiet(reopen_main, "list", "--root", str(self.root))
        self.assertEqual((code, err), (0, ""))
        lines = out.splitlines()[1:]
        self.assertEqual(len(lines), 5)
        self.assertEqual(out.count("series.json unreadable"), 4)

    def test_list_with_no_runs_prints_only_the_header(self) -> None:
        code, out, _ = quiet(reopen_main, "list", "--root", str(self.root))
        self.assertEqual(code, 0)
        self.assertEqual(len(out.splitlines()), 1)

    def test_a_re_delivery_never_replaces_the_delivered_file(self) -> None:
        run = self.finished_run()
        delivered = (run / "deliver" / "x.json").read_bytes()
        write_plan = self.plan(run)
        # plan and open only read; a stale deliver row still leaves deliver/ alone
        (run / "voice" / "durations.json").write_bytes(b'{"voice": "x"}')
        code, out, _ = quiet(reopen_main, "plan", "--run", str(run))
        self.assertEqual(code, 0)
        self.assertIn("new revision (.rN)", out)
        self.assertEqual((run / "deliver" / "x.json").read_bytes(), delivered)
        self.assertEqual(len(write_plan), 11)


if __name__ == "__main__":
    unittest.main()
