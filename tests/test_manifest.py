"""Tests for manifest.py (standard library only)."""

import contextlib
import hashlib
import importlib.util
import io
import json
import os
import tempfile
import unittest
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast

SCRIPT = (
    Path(__file__).resolve().parent.parent
    / "skills"
    / "brag-plus"
    / "scripts"
    / "manifest.py"
)


def _load_main() -> Callable[[list[str] | None], int]:
    spec = importlib.util.spec_from_file_location("manifest", SCRIPT)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {SCRIPT}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return cast(Callable[[list[str] | None], int], module.main)


main = _load_main()

GOOD_INTERVIEW: dict[str, Any] = {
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

KOKORO_VOICE: dict[str, Any] = {"provider": "kokoro", "voice": "x", "speed": 1}
ELEVEN_VOICE: dict[str, Any] = {"provider": "elevenlabs", "voice": "x", "speed": 1}
STAGE_FACTS: dict[str, Any] = {
    "name": "facts", "shape": None, "status": "done", "note": None,
    "artifacts": [], "inputs": None, "input_hash": None,
}  # fmt: skip
ELEVEN: dict[str, Any] = {
    "tier": "starter", "status": "active", "commercial": "commercial",
    "commercial_ack": None, "chars_before": 0, "chars_after": None,
}  # fmt: skip
CLIP: dict[str, Any] = {"index": 1, "id": "intro-clip"}
WIRING: dict[str, Any] = {
    "target": "site/index.html", "plan_id": "a" * 64, "base_sha256": "b" * 64,
    "applied_sha256": "c" * 64, "copied": ["public/x.mp4"],
}  # fmt: skip

LEAK: dict[str, Any] = {
    "shape": "16:9", "encode_sha256": "a" * 64, "hit": "L01", "kind": "email",
    "excerpt": "op\u2026om (15 chars)", "text_sha256": "b" * 64, "choice": "accept",
    "decided": "2026-11-29",
}  # fmt: skip

# A Phase 2 (schema 1) document, as the harness and SKILL.md wrote it.
SCHEMA_1_DOC: dict[str, Any] = {
    "schema_version": 1,
    "slug": "tidy",
    "created": "2026-11-20",
    "interview": {
        "topic": "Tidy", "tone": "default", "tone_words": None,
        "visual_mode": "mockup",
        "voice": {"provider": "kokoro", "voice": "am_puck", "speed": 0.95},
        "length_s": 30, "format": "9:16", "series": False, "site_url": None,
    },
    "resolved": None,
    "stages": [
        {"name": "facts", "status": "done", "note": None, "artifacts": []},
        {"name": "deliver", "status": "done", "note": "x", "artifacts": []},
    ],
}  # fmt: skip

PREFLIGHT = (
    "data_dir\t{data}\n"
    "id\tstatus\tsize\tlabel\tdetail\n"
    "platform\tok\t-\tmacOS on Apple Silicon\tDarwin arm64\n"
    "ffmpeg\tmissing\tabout 80 MB\tffmpeg\tnot found\n"
    "summary\tmissing=1\n"
)


def run_cli(*argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = main(list(argv))
        except SystemExit as exc:
            code = cast(int, exc.code)
    return code, out.getvalue(), err.getvalue()


class ManifestTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name).resolve()

    def answers_file(self, payload: object = None, **changes: object) -> Path:
        path = self.root / "answers.json"
        data = {**GOOD_INTERVIEW, **changes} if payload is None else payload
        path.write_text(json.dumps(data))
        return path

    def init_run(self, topic: str = "Tidy", date: str = "2026-11-29") -> Path:
        code, out, err = run_cli(
            *["init", "--root", str(self.root), "--date", date],
            *["--answers-file", str(self.answers_file(topic=topic))],
        )
        self.assertEqual(code, 0, err)
        return Path(out.strip())

    def read(self, run: Path) -> dict[str, Any]:
        return cast(dict[str, Any], json.loads((run / "run.json").read_text()))

    def interview(self, run: Path, **changes: object) -> int:
        path = self.answers_file(**changes)
        return run_cli("interview", "--run", str(run), "--answers-file", str(path))[0]

    def test_init_creates_run_folder_and_document(self) -> None:
        run = self.init_run("Tidy's Today View!")
        self.assertEqual(
            run, self.root / "brag-plus-runs" / "2026-11-29-tidy-s-today-view"
        )
        self.assertEqual(
            self.read(run),
            {
                "schema_version": 3,
                "slug": "tidy-s-today-view",
                "created": "2026-11-29",
                "interview": {**GOOD_INTERVIEW, "topic": "Tidy's Today View!"},
                "resolved": None,
                "elevenlabs": None,
                "series_clip": None,
                "wiring": None,
                "leaks": [],
                "stages": [],
            },
        )

    def test_the_runs_folder_ignores_everything_in_git(self) -> None:
        """WR-04: leaks.json holds matched secrets and shots/ unmasked captures."""
        run = self.init_run()
        ignore = run.parent / ".gitignore"
        self.assertEqual(ignore.read_text(), "*\n")
        ignore.write_text("*\n!keep\n")  # a user's edit survives the next init
        self.init_run()
        self.assertEqual(ignore.read_text(), "*\n!keep\n")

    def test_shell_hostile_text_survives_because_it_never_meets_a_shell(self) -> None:
        topic = 'Acme\'s $(touch x) `id` "dash"'
        run = self.init_run(topic)
        self.assertEqual(self.read(run)["interview"]["topic"], topic)
        self.assertEqual(self.interview(run, tone="freeform", tone_words="it's `x`"), 0)
        self.assertEqual(self.read(run)["interview"]["tone_words"], "it's `x`")

    def test_answers_file_is_consumed_on_success_and_kept_on_failure(self) -> None:
        path = self.answers_file(site_url="https://example.com/app")
        code, out, _ = run_cli(
            "init", "--root", str(self.root), "--answers-file", str(path)
        )
        self.assertEqual(code, 0)
        self.assertFalse(path.exists())  # run.json is the only file with the address
        bad = self.answers_file(length_s=0)
        run = Path(out.strip())
        code, _, _ = run_cli("interview", "--run", str(run), "--answers-file", str(bad))
        self.assertEqual(code, 1)
        self.assertTrue(bad.exists())

    def test_init_with_bad_answers_creates_no_folder(self) -> None:
        for path in (self.answers_file(length_s=0), self.answers_file(["x"])):
            code, _, _ = run_cli(
                "init", "--root", str(self.root), "--answers-file", str(path)
            )
            self.assertEqual(code, 1)
        self.assertFalse((self.root / "brag-plus-runs").exists())

    def test_command_line_no_longer_takes_answers_or_topic(self) -> None:
        for argv in (
            ["init", "--root", str(self.root), "--topic", "T"],
            ["interview", "--run", str(self.init_run()), "--json", "{}"],
        ):
            self.assertEqual(run_cli(*argv)[0], 2)

    def test_init_twice_takes_next_free_folder(self) -> None:
        first = self.init_run()
        second = self.init_run()
        third = self.init_run()
        self.assertEqual(second.name, first.name + "-2")
        self.assertEqual(third.name, first.name + "-3")

    def test_init_rejects_empty_slug_and_traversal(self) -> None:
        path = self.answers_file(topic="!!! ???")
        code, _, _ = run_cli(
            "init", "--root", str(self.root), "--answers-file", str(path)
        )
        self.assertEqual(code, 1)
        run = self.init_run("../x/../../etc")
        self.assertEqual(run.parent, self.root / "brag-plus-runs")
        slug = self.read(run)["slug"]
        self.assertNotIn("/", slug)
        self.assertNotIn("..", slug)
        self.assertEqual(slug, "x-etc")

    def test_slug_is_capped_at_40_without_trailing_hyphen(self) -> None:
        run = self.init_run("a" * 39 + " bbbbbb")
        self.assertEqual(self.read(run)["slug"], "a" * 39)

    def test_init_rejects_bad_date_and_relative_root(self) -> None:
        path = self.answers_file()
        code, _, _ = run_cli(
            *["init", "--root", str(self.root), "--answers-file", str(path)],
            *["--date", "29-11-2026"],
        )
        self.assertEqual(code, 1)
        code, _, _ = run_cli("init", "--root", "relative", "--answers-file", str(path))
        self.assertEqual(code, 2)

    def test_interview_records_all_answers(self) -> None:
        run = self.init_run()
        self.assertEqual(self.interview(run, series=True, formats=["9:16", "1:1"]), 0)
        doc = self.read(run)
        self.assertEqual(doc["interview"]["series"], True)
        self.assertEqual(doc["interview"]["formats"], ["9:16", "1:1"])
        self.assertEqual(doc["interview"]["voice"]["voice"], "am_puck")

    def test_interview_accepts_long_length_freeform_and_site(self) -> None:
        run = self.init_run()
        code = self.interview(
            run,
            length_s=600,
            tone="freeform",
            tone_words="calm and a bit dry",
            site_url="https://example.com/app",
            visual_mode="vm",
        )
        self.assertEqual(code, 0)
        self.assertEqual(self.read(run)["interview"]["length_s"], 600)

    def test_interview_rejects_bad_answers_and_keeps_file(self) -> None:
        run = self.init_run()
        before = (run / "run.json").read_bytes()
        bad: list[dict[str, Any]] = [
            {"length_s": 0},
            {"length_s": True},
            {"length_s": float("nan")},
            {"formats": ["4:3"]},
            {"formats": []},
            {"formats": "16:9"},
            {"formats": ["16:9", "9:16", "16:9"]},
            {"format": "16:9"},
            {"site_url": "http://example.com"},
            {"site_url": "https://user:pw@example.com"},
            {"site_url": "https://"},
            {"tone": "loud"},
            {"tone": "freeform", "tone_words": None},
            {"tone": "default", "tone_words": "x"},
            {"visual_mode": "gif"},
            {"series": "yes"},
            {"topic": ""},
            {"voice": {"provider": "kokoro", "voice": "am_puck"}},
            {"voice": {"provider": "polly", "voice": "x", "speed": 1, "model": None}},
            {"voice": {"provider": "kokoro", "voice": "x", "speed": 0, "model": None}},
            {
                "voice": {
                    "provider": "kokoro",
                    "voice": "x",
                    "speed": 1,
                    "model": None,
                    "extra": 1,
                }
            },
            {"voice": {**KOKORO_VOICE, "model": "eleven_v4"}},
            {"voice": {**ELEVEN_VOICE, "model": None}},
            {"voice": {"provider": "elevenlabs", "voice": "x", "speed": 1}},
            {"voice": {**ELEVEN_VOICE, "model": "v9"}},
        ]
        for changes in bad:
            with self.subTest(changes=changes):
                self.assertEqual(self.interview(run, **changes), 1)
                self.assertEqual((run / "run.json").read_bytes(), before)

    def test_interview_rejects_missing_and_extra_keys(self) -> None:
        run = self.init_run()
        before = (run / "run.json").read_bytes()
        missing = {k: v for k, v in GOOD_INTERVIEW.items() if k != "formats"}
        extra = {**GOOD_INTERVIEW, "mood": "x"}
        for payload in (missing, extra, ["not", "an", "object"]):
            path = self.answers_file(payload)
            code, _, _ = run_cli(
                "interview", "--run", str(run), "--answers-file", str(path)
            )
            self.assertEqual(code, 1)
        path.write_text("{nope")
        code, _, _ = run_cli(
            "interview", "--run", str(run), "--answers-file", str(path)
        )
        self.assertEqual(code, 1)
        self.assertEqual((run / "run.json").read_bytes(), before)

    def test_resolved_parses_preflight_tsv(self) -> None:
        run = self.init_run()
        data = self.root / "data"
        data.mkdir()
        tsv = self.root / "preflight.tsv"
        tsv.write_text(PREFLIGHT.format(data=data))
        code, _, err = run_cli(
            "resolved", "--run", str(run), "--data", str(data), "--preflight", str(tsv)
        )
        self.assertEqual(code, 0, err)
        self.assertEqual(
            self.read(run)["resolved"],
            {
                "data_dir": str(data),
                "tools": {
                    "platform": {"status": "ok", "detail": "Darwin arm64"},
                    "ffmpeg": {"status": "missing", "detail": "not found"},
                },
            },
        )

    def test_resolved_rejects_malformed_tsv(self) -> None:
        run = self.init_run()
        data = self.root / "data"
        data.mkdir()
        other = self.root / "other"
        other.mkdir()
        cases = {
            "wrong data dir": PREFLIGHT.format(data=other),
            "bad status": PREFLIGHT.format(data=data).replace("\tok\t", "\tfine\t"),
            "short row": PREFLIGHT.format(data=data).replace("\tnot found", ""),
            "no header": PREFLIGHT.format(data=data).replace(
                "id\tstatus\tsize\tlabel\tdetail\n", ""
            ),
            "duplicate id": PREFLIGHT.format(data=data).replace("ffmpeg", "platform"),
        }
        for name, text in cases.items():
            with self.subTest(name):
                tsv = self.root / "bad.tsv"
                tsv.write_text(text)
                code, _, _ = run_cli(
                    "resolved",
                    "--run",
                    str(run),
                    "--data",
                    str(data),
                    "--preflight",
                    str(tsv),
                )
                self.assertEqual(code, 1)
        self.assertIsNone(self.read(run)["resolved"])

    def test_stage_records_artifact_checksum_and_replaces(self) -> None:
        run = self.init_run()
        (run / "facts.md").write_bytes(b"F1. A fact. (README.md)\n")
        code, _, err = run_cli(
            "stage", "--run", str(run), "--name", "facts", "--status", "done",
            "--artifact", "facts.md", "--note", "repo only",
        )  # fmt: skip
        self.assertEqual(code, 0, err)
        stage = self.read(run)["stages"][0]
        self.assertEqual(stage["name"], "facts")
        self.assertEqual(stage["note"], "repo only")
        self.assertEqual(
            stage["artifacts"],
            [
                {
                    "path": "facts.md",
                    "sha256": hashlib.sha256(b"F1. A fact. (README.md)\n").hexdigest(),
                    "bytes": 24,
                }
            ],
        )
        run_cli("stage", "--run", str(run), "--name", "plan", "--status", "done")
        code, _, _ = run_cli(
            "stage", "--run", str(run), "--name", "facts", "--status", "failed"
        )
        self.assertEqual(code, 0)
        stages = self.read(run)["stages"]
        self.assertEqual([s["name"] for s in stages], ["facts", "plan"])
        self.assertEqual(stages[0]["status"], "failed")
        self.assertEqual(stages[0]["artifacts"], [])

    def test_stage_refuses_artifacts_outside_run(self) -> None:
        run = self.init_run()
        (self.root / "outside.txt").write_text("secret")
        (run / "link.txt").symlink_to(self.root / "outside.txt")
        (run / "sub").mkdir()
        (run / "sub" / "ok.txt").write_text("fine")
        before = (run / "run.json").read_bytes()
        for rel in (
            "../../outside.txt",
            "link.txt",
            "/etc/hosts",
            "missing.txt",
            "sub",
        ):
            with self.subTest(rel):
                code, _, _ = run_cli(
                    "stage", "--run", str(run), "--name", "voice",
                    "--status", "done", "--artifact", rel,
                )  # fmt: skip
                self.assertEqual(code, 1)
                self.assertEqual((run / "run.json").read_bytes(), before)
        code, _, _ = run_cli(
            "stage", "--run", str(run), "--name", "voice", "--status", "done",
            "--artifact", "sub/../sub/ok.txt",
        )  # fmt: skip
        self.assertEqual(code, 0)
        self.assertEqual(
            self.read(run)["stages"][0]["artifacts"][0]["path"], "sub/ok.txt"
        )

    def test_stage_rejects_unknown_name_and_status(self) -> None:
        run = self.init_run()
        code, _, _ = run_cli(
            "stage", "--run", str(run), "--name", "party", "--status", "done"
        )
        self.assertEqual(code, 1)
        code, _, _ = run_cli(
            "stage", "--run", str(run), "--name", "facts", "--status", "meh"
        )
        self.assertEqual(code, 2)

    def stage(self, run: Path, *argv: str) -> int:
        return run_cli("stage", "--run", str(run), *argv)[0]

    def test_per_shape_stage_defaults_to_16_9_and_is_unique_by_name_and_shape(
        self,
    ) -> None:
        run = self.init_run()
        # The Phase 2 command line: no --shape, and no encode record to read.
        self.assertEqual(self.stage(run, "--name", "deliver", "--status", "done"), 0)
        self.assertEqual(self.read(run)["stages"][0]["shape"], "16:9")
        self.assertEqual(
            self.stage(run, "--name", "deliver", "--shape", "9:16", "--status", "done"),
            0,
        )
        self.assertEqual(
            self.stage(
                run, "--name", "deliver", "--status", "failed", "--note", "again"
            ),
            0,
        )
        stages = self.read(run)["stages"]
        self.assertEqual(
            [(s["name"], s["shape"], s["status"]) for s in stages],
            [("deliver", "16:9", "failed"), ("deliver", "9:16", "done")],
        )
        self.assertEqual(self.stage(run, "--name", "facts", "--status", "done"), 0)
        self.assertIsNone(self.read(run)["stages"][-1]["shape"])

    def test_shape_and_input_flags_are_refused_where_they_do_not_apply(self) -> None:
        run = self.init_run()
        (run / "a.txt").write_text("a")
        before = (run / "run.json").read_bytes()
        for argv in (
            ["--name", "facts", "--status", "done", "--shape", "16:9"],
            ["--name", "voice", "--status", "done", "--shape", "9:16"],
            ["--name", "render", "--status", "done", "--input", "a.txt"],
            ["--name", "facts", "--status", "done", "--input", "a.txt"],
            ["--name", "render", "--status", "done", "--shape", "4:3"],
        ):
            with self.subTest(argv=argv):
                self.assertEqual(self.stage(run, *argv), 2)
        self.assertEqual((run / "run.json").read_bytes(), before)

    def test_done_stage_stores_inputs_and_hash_other_statuses_store_null(self) -> None:
        run = self.init_run()
        (run / "facts.md").write_bytes(b"F1. x\n")
        self.stage(run, "--name", "facts", "--status", "done", "--artifact", "facts.md")
        done = self.read(run)["stages"][0]
        self.assertEqual(
            done["inputs"], {"file:facts.md": hashlib.sha256(b"F1. x\n").hexdigest()}
        )
        self.assertRegex(done["input_hash"], r"^[0-9a-f]{64}$")
        self.stage(run, "--name", "facts", "--status", "failed")
        failed = self.read(run)["stages"][0]
        self.assertEqual((failed["inputs"], failed["input_hash"]), (None, None))

    def test_player_and_wiring_record_their_input_files(self) -> None:
        run = self.init_run()
        (run / "deliver").mkdir()
        (run / "deliver" / "a.mp4").write_bytes(b"v")
        code = self.stage(
            run, "--name", "player", "--shape", "1:1", "--status", "done",
            "--input", "deliver/a.mp4",
        )  # fmt: skip
        self.assertEqual(code, 0)
        stage = self.read(run)["stages"][0]
        self.assertEqual(list(stage["inputs"]), ["file:deliver/a.mp4"])
        for bad in ("../x", "missing.mp4", "/etc/hosts"):
            with self.subTest(bad):
                code = self.stage(
                    run, "--name", "wiring", "--status", "done", "--input", bad
                )
                self.assertEqual(code, 1)

    def test_record_stage_hashes_the_vm_files_and_takes_no_shape(self) -> None:
        run = self.init_run()  # a mockup run: a record is never refused for the mode
        (run / "vm").mkdir()
        for name, data in (
            ("vm.json", b"{}"),
            ("scene.sh", b"#!/bin/sh\n"),
            ("footage.json", b"{}"),
            ("takes.jsonl", b"{}\n"),
        ):
            (run / "vm" / name).write_bytes(data)
        code = self.stage(
            run,
            *["--name", "record", "--status", "done"],
            *["--artifact", "vm/footage.json", "--artifact", "vm/takes.jsonl"],
        )
        self.assertEqual(code, 0)
        stage = self.read(run)["stages"][0]
        self.assertEqual((stage["name"], stage["shape"]), ("record", None))
        self.assertEqual(
            sorted(stage["inputs"]), ["file:vm/scene.sh", "file:vm/vm.json"]
        )
        self.assertEqual(len(stage["artifacts"]), 2)
        self.assertEqual(
            self.stage(run, "--name", "record", "--status", "done", "--shape", "16:9"),
            2,
        )
        self.assertEqual(run_cli("show", "--run", str(run))[0], 0)

    def test_duplicate_name_shape_and_half_set_inputs_are_invalid(self) -> None:
        run = self.init_run()
        one = {**STAGE_FACTS, "name": "render", "shape": "16:9"}
        broken: list[dict[str, Any]] = [
            {"stages": [one, dict(one)]},
            {"stages": [{**STAGE_FACTS, "shape": "16:9"}]},
            {"stages": [{**one, "shape": None}]},
            {"stages": [{**one, "inputs": {"file:x": "absent"}}]},
            {"stages": [{**one, "input_hash": "a" * 64}]},
            {"stages": [{**one, "inputs": {"": "x"}, "input_hash": "a" * 64}]},
        ]
        for changes in broken:
            with self.subTest(changes=changes):
                (run / "run.json").write_text(json.dumps({**self.read(run), **changes}))
                self.assertEqual(run_cli("show", "--run", str(run))[0], 1)

    def test_new_blocks_validate(self) -> None:
        run = self.init_run()
        doc = self.read(run)
        good = {**doc, "elevenlabs": ELEVEN, "series_clip": CLIP, "wiring": WIRING}
        (run / "run.json").write_text(json.dumps(good))
        self.assertEqual(run_cli("show", "--run", str(run))[0], 0)
        bad: list[dict[str, Any]] = [
            {"elevenlabs": {**ELEVEN, "commercial": "yes"}},
            {"elevenlabs": {**ELEVEN, "commercial_ack": "ok"}},
            {"elevenlabs": {**ELEVEN, "chars_before": -1}},
            {"elevenlabs": {**ELEVEN, "tier": ""}},
            {"series_clip": {**CLIP, "index": 0}},
            {"series_clip": {**CLIP, "index": True}},
            {"series_clip": {**CLIP, "id": "Intro"}},
            {"series_clip": {**CLIP, "id": "a" * 25}},
            {"wiring": {**WIRING, "target": "/etc/hosts"}},
            {"wiring": {**WIRING, "target": "../x.html"}},
            {"wiring": {**WIRING, "plan_id": "xyz"}},
            {"wiring": {**WIRING, "copied": "x"}},
        ]
        for changes in bad:
            with self.subTest(changes=changes):
                (run / "run.json").write_text(json.dumps({**good, **changes}))
                self.assertEqual(run_cli("show", "--run", str(run))[0], 1)

    def test_leaks_records_validate(self) -> None:
        run = self.init_run()
        good = {
            **self.read(run),
            "leaks": [LEAK, {**LEAK, "hit": "L102", "kind": "ip"}],
        }
        (run / "run.json").write_text(json.dumps(good))
        self.assertEqual(run_cli("show", "--run", str(run))[0], 0)
        bad: list[Any] = [
            None,
            {},
            [{**LEAK, "shape": "4:3"}],
            [{**LEAK, "encode_sha256": "xyz"}],
            [{**LEAK, "text_sha256": "A" * 64}],
            [{**LEAK, "hit": "L1"}],
            [{**LEAK, "hit": "L1000"}],
            [{**LEAK, "kind": "secret"}],
            [{**LEAK, "excerpt": ""}],
            [{**LEAK, "excerpt": "x" * 49}],
            [{**LEAK, "choice": "maybe"}],
            [{**LEAK, "decided": "29-11-2026"}],
            [{**LEAK, "extra": 1}],
            [{k: v for k, v in LEAK.items() if k != "kind"}],
            [LEAK, dict(LEAK)],
        ]
        for leaks in bad:
            with self.subTest(leaks=leaks):
                (run / "run.json").write_text(json.dumps({**good, "leaks": leaks}))
                self.assertEqual(run_cli("show", "--run", str(run))[0], 1)

    def test_a_decision_per_encode_shape_and_hit_may_repeat_across_them(self) -> None:
        run = self.init_run()
        many = [
            LEAK,
            {**LEAK, "encode_sha256": "c" * 64},
            {**LEAK, "shape": "9:16"},
            {**LEAK, "hit": "L02"},
        ]
        (run / "run.json").write_text(json.dumps({**self.read(run), "leaks": many}))
        self.assertEqual(run_cli("show", "--run", str(run))[0], 0)

    def test_schema_2_document_reads_as_schema_3_and_the_next_write_stores_it(
        self,
    ) -> None:
        run = self.init_run()
        old = self.read(run)
        del old["leaks"]
        old["schema_version"] = 2
        (run / "run.json").write_text(json.dumps(old))
        code, out, err = run_cli("show", "--run", str(run))
        self.assertEqual(code, 0, err)
        shown = json.loads(out)
        self.assertEqual((shown["schema_version"], shown["leaks"]), (3, []))
        self.assertEqual(self.read(run)["schema_version"], 2)  # show wrote nothing
        self.assertEqual(self.stage(run, "--name", "plan", "--status", "skipped"), 0)
        self.assertEqual(self.read(run)["schema_version"], 3)
        self.assertEqual(self.read(run)["leaks"], [])

    def test_schema_2_with_bad_data_is_not_repaired(self) -> None:
        run = self.init_run()
        old = self.read(run)
        del old["leaks"]
        old["schema_version"] = 2
        old["slug"] = "Not A Slug"
        (run / "run.json").write_text(json.dumps(old))
        self.assertEqual(run_cli("show", "--run", str(run))[0], 1)

    def test_schema_4_is_refused(self) -> None:
        run = self.init_run()
        (run / "run.json").write_text(
            json.dumps({**self.read(run), "schema_version": 4})
        )
        self.assertEqual(run_cli("show", "--run", str(run))[0], 1)

    def schema_1_run(self, doc: object = None) -> Path:
        run = self.root / "old"
        run.mkdir(exist_ok=True)
        (run / "run.json").write_text(json.dumps(SCHEMA_1_DOC if doc is None else doc))
        return run

    def test_schema_1_document_reads_as_schema_3_and_the_next_write_stores_it(
        self,
    ) -> None:
        run = self.schema_1_run()
        code, out, err = run_cli("show", "--run", str(run))
        self.assertEqual(code, 0, err)
        doc = json.loads(out)
        self.assertEqual(doc["schema_version"], 3)
        self.assertEqual(doc["leaks"], [])
        self.assertEqual(doc["interview"]["formats"], ["9:16"])
        self.assertNotIn("format", doc["interview"])
        self.assertIsNone(doc["interview"]["voice"]["model"])
        self.assertEqual(
            (doc["elevenlabs"], doc["series_clip"], doc["wiring"]), (None, None, None)
        )
        facts, deliver = doc["stages"]
        self.assertEqual((facts["shape"], deliver["shape"]), (None, "16:9"))
        for st in doc["stages"]:
            self.assertEqual((st["inputs"], st["input_hash"]), (None, None))
        self.assertEqual(self.read(run)["schema_version"], 1)  # show wrote nothing
        self.assertEqual(self.stage(run, "--name", "plan", "--status", "skipped"), 0)
        self.assertEqual(self.read(run)["schema_version"], 3)

    def test_schema_1_elevenlabs_voice_migrates_to_the_v4_model(self) -> None:
        old = json.loads(json.dumps(SCHEMA_1_DOC))
        old["interview"]["voice"]["provider"] = "elevenlabs"
        code, out, _ = run_cli("show", "--run", str(self.schema_1_run(old)))
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["interview"]["voice"]["model"], "eleven_v4")

    def test_schema_1_with_bad_data_still_fails_validation(self) -> None:
        edits: list[Callable[[dict[str, Any]], None]] = [
            lambda d: d.update(extra=1),
            lambda d: d["interview"].update(format="4:3"),
            lambda d: d["interview"].update(mood="x"),
            lambda d: d["interview"]["voice"].update(speed=0),
            lambda d: d["stages"][0].update(x=1),
            lambda d: d["stages"][0].update(name="party"),
            lambda d: d["stages"].append(dict(d["stages"][1])),
            lambda d: d.update(interview="nope"),
            lambda d: d.update(stages="nope"),
        ]
        for edit in edits:
            old = json.loads(json.dumps(SCHEMA_1_DOC))
            edit(old)
            with self.subTest():
                run = self.schema_1_run(old)
                self.assertEqual(run_cli("show", "--run", str(run))[0], 1)

    def test_schema_1_answers_file_with_format_is_accepted(self) -> None:
        legacy = {k: v for k, v in GOOD_INTERVIEW.items() if k != "formats"}
        legacy["format"] = "9:16"
        legacy["voice"] = {"provider": "kokoro", "voice": "am_puck", "speed": 0.95}
        path = self.answers_file(legacy)
        code, out, err = run_cli(
            "init", "--root", str(self.root), "--answers-file", str(path)
        )
        self.assertEqual(code, 0, err)
        interview = self.read(Path(out.strip()))["interview"]
        self.assertEqual(interview["formats"], ["9:16"])
        self.assertIsNone(interview["voice"]["model"])
        # a new-style answers file that forgot voice.model is not repaired
        forgot = {**GOOD_INTERVIEW, "voice": legacy["voice"]}
        path = self.answers_file(forgot)
        code, _, _ = run_cli(
            "init", "--root", str(self.root), "--answers-file", str(path)
        )
        self.assertEqual(code, 1)

    def test_show_prints_the_document(self) -> None:
        run = self.init_run()
        code, out, _ = run_cli("show", "--run", str(run))
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out), self.read(run))

    def test_hand_edited_unknown_key_breaks_every_subcommand(self) -> None:
        run = self.init_run()
        doc = self.read(run)
        locations: list[Callable[[dict[str, Any]], None]] = [
            lambda d: d.update(extra=1),
            lambda d: d.update(stages=[{**STAGE_FACTS, "x": 1}]),
            lambda d: d.update(elevenlabs={**ELEVEN, "x": 1}),
            lambda d: d.update(series_clip={**CLIP, "x": 1}),
            lambda d: d.update(wiring={**WIRING, "x": 1}),
        ]  # fmt: skip
        for edit in locations:
            broken = json.loads(json.dumps(doc))
            edit(broken)
            (run / "run.json").write_text(json.dumps(broken))
            data = self.root / "data"
            data.mkdir(exist_ok=True)
            tsv = self.root / "p.tsv"
            tsv.write_text(PREFLIGHT.format(data=data))
            commands = [
                ["show", "--run", str(run)],
                ["interview", "--run", str(run), "--answers-file",
                 str(self.answers_file())],
                ["resolved", "--run", str(run), "--data", str(data),
                 "--preflight", str(tsv)],
                ["stage", "--run", str(run), "--name", "facts", "--status", "done"],
            ]  # fmt: skip
            for argv in commands:
                with self.subTest(argv=argv[0]):
                    self.assertEqual(run_cli(*argv)[0], 1)

    def test_interview_unknown_key_inside_stored_document_is_rejected(self) -> None:
        run = self.init_run()
        self.interview(run)
        doc = self.read(run)
        doc["interview"]["mood"] = "x"
        (run / "run.json").write_text(json.dumps(doc))
        self.assertEqual(run_cli("show", "--run", str(run))[0], 1)

    def test_missing_run_json_exits_3(self) -> None:
        empty = self.root / "empty"
        empty.mkdir()
        self.assertEqual(run_cli("show", "--run", str(empty))[0], 3)

    def test_written_file_is_world_readable(self) -> None:
        run = self.init_run()
        self.assertEqual(os.stat(run / "run.json").st_mode & 0o777, 0o644)


if __name__ == "__main__":
    unittest.main()
