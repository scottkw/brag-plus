"""Tests for vm_takes.py: ledger, budget, review frames, verdict, report (no VM)."""

import importlib.util
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from typing import Any

from vm_fixture import (
    FIRST_WALL,
    SCRIPTS,
    cli,
    make_take,
    write_json,
    write_session,
    write_verdict,
)

SIZE = (640, 388)
OK_REPORT = {
    "status": "ok",
    "output_px": {"w": 640, "h": 388},
    "display_pt": {"w": 320, "h": 180},
    "scale": 2,
    "titlebar_px": 28,
    "first_frame_wall": FIRST_WALL,
}
SPEC = importlib.util.spec_from_file_location(
    "vm_takes_under_test", SCRIPTS / "vm_takes.py"
)
assert SPEC is not None and SPEC.loader is not None
takes = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(takes)


class TakesCase(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.run_dir = Path(tmp.name)
        self.ledger = self.run_dir / "vm" / "takes.jsonl"

    def vm_takes(self, command: str, *args: str) -> subprocess.CompletedProcess[str]:
        return cli("vm_takes.py", command, "--run", self.run_dir, *args)

    def new(self) -> Path:
        done = self.vm_takes("new")
        self.assertEqual(done.returncode, 0, done.stderr)
        return Path(done.stdout.strip())

    def media_take(self, **kwargs: Any) -> Path:  # noqa: ANN401 - forwarded to make_take
        """A new take holding a short synthetic recording and its review frames."""
        directory = self.new()
        options: dict[str, Any] = {"seconds": 3.0, "motion_at": 1.0, "anchor_at": 0.9}
        make_take(
            directory, titlebar_px=28, scale=2, size=SIZE, **{**options, **kwargs}
        )
        done = self.vm_takes("frames", "--take", str(int(directory.name)))
        self.assertEqual(done.returncode, 0, done.stderr)
        return directory

    def bare_take(self, verdict: str = "fail", scene_exit: int = 0) -> Path:
        """A new take with no recording: only the verdict and session records."""
        directory = self.new()
        write_verdict(directory, int(directory.name), verdict=verdict, reasons="x")
        write_session(directory, scene_exit=scene_exit, guard="")
        write_json(directory / "take.json", OK_REPORT)
        return directory

    def judge(self, directory: Path) -> subprocess.CompletedProcess[str]:
        return self.vm_takes("verdict", "--take", str(int(directory.name)))

    def ledger_lines(self) -> list[dict[str, Any]]:
        text = self.ledger.read_text().splitlines() if self.ledger.exists() else []
        return [json.loads(line) for line in text]

    def final_status(self, number: int) -> str | None:
        done = [
            e["status"]
            for e in self.ledger_lines()
            if e["kind"] == "take" and e["take"] == number and e["status"] != "started"
        ]
        return done[0] if done else None

    def reason_file(self, text: str) -> Path:
        path = self.run_dir / "reason.txt"
        path.write_text(text)
        return path


class BudgetTest(TakesCase):
    def test_the_fourth_take_is_refused_and_writes_no_ledger_line(self) -> None:
        names = [self.new().name for _ in range(3)]
        self.assertEqual(names, ["01", "02", "03"])
        done = self.vm_takes("new")
        self.assertEqual(done.returncode, 4, done.stderr)
        self.assertIn("take budget", done.stderr)
        self.assertIn("ask the user", done.stderr)
        self.assertEqual(len(self.ledger_lines()), 3)
        self.assertFalse((self.run_dir / "vm" / "takes" / "04").exists())

    def test_extend_allows_exactly_one_more_take(self) -> None:
        for _ in range(3):
            self.new()
        reason = self.reason_file("The user wants one more try at the drag beat.")
        done = self.vm_takes("extend", "--budget", "4", "--reason-file", str(reason))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.new().name, "04")
        self.assertEqual(self.vm_takes("new").returncode, 4)

    def test_extend_refusals_leave_the_ledger_alone(self) -> None:
        reason = self.reason_file("ok")
        empty = self.reason_file("  \n ")
        missing = str(self.run_dir / "none.txt")
        refused = [
            ("9", str(reason)),  # above the cap of 8
            ("3", str(reason)),  # not above the current budget
            ("4", missing),  # no reason file
        ]
        for budget, path in refused:
            with self.subTest(budget=budget, path=path):
                done = self.vm_takes(
                    "extend", "--budget", budget, "--reason-file", path
                )
                self.assertEqual(done.returncode, 2, done.stderr)
        done = self.vm_takes("extend", "--budget", "4", "--reason-file", str(empty))
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertEqual(self.vm_takes("extend", "--budget", "4").returncode, 2)
        self.assertEqual(self.ledger_lines(), [])
        self.vm_takes("extend", "--budget", "4", "--reason-file", str(reason))
        again = self.vm_takes("extend", "--budget", "4", "--reason-file", str(reason))
        self.assertEqual(again.returncode, 2, again.stderr)

    def test_the_reason_excerpt_is_at_most_120_characters(self) -> None:
        reason = self.reason_file("long reason\nwith lines " * 40)
        self.vm_takes("extend", "--budget", "5", "--reason-file", str(reason))
        (entry,) = self.ledger_lines()
        self.assertEqual(entry["kind"], "extend")
        self.assertEqual(len(entry["reason"]), 120)
        self.assertNotIn("\n", entry["reason"])

    def test_ledger_lines_with_unknown_keys_or_statuses_stop_every_command(
        self,
    ) -> None:
        self.ledger.parent.mkdir(parents=True)
        bad = [
            {
                "kind": "take",
                "take": 1,
                "status": "started",
                "at": "t",
                "reasons": None,
                "x": 1,
            },
            {"kind": "take", "take": 1, "status": "maybe", "at": "t", "reasons": None},
            {"kind": "other"},
        ]
        for entry in bad:
            with self.subTest(entry=entry):
                self.ledger.write_text(json.dumps(entry) + "\n")
                for command in ("new", "report", "accepted"):
                    self.assertEqual(self.vm_takes(command).returncode, 1, command)
        self.ledger.write_text("not json\n")
        self.assertEqual(self.vm_takes("report").returncode, 1)


class VerdictTest(TakesCase):
    def test_a_pass_is_recorded_when_every_record_agrees(self) -> None:
        directory = self.media_take()
        write_verdict(directory, 1)
        done = self.judge(directory)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.final_status(1), "pass")
        self.assertEqual(self.vm_takes("accepted").stdout.strip(), str(directory))

    def test_a_missing_verdict_file_is_exit_3(self) -> None:
        directory = self.media_take()
        self.assertEqual(self.judge(directory).returncode, 3)
        self.assertIsNone(self.final_status(1))

    def test_a_verdict_older_than_the_frames_is_recorded_as_fail(self) -> None:
        directory = self.media_take()
        write_verdict(directory, 1)
        required = directory / "review" / "required.txt"
        old = required.stat().st_mtime - 10
        os.utime(directory / "verdict.txt", (old, old))
        done = self.judge(directory)
        self.assertEqual(done.returncode, 1, done.stderr)
        self.assertEqual(self.final_status(1), "fail")
        self.assertIn("written before the frames", self.ledger_lines()[-1]["reasons"])

    def test_a_take_line_naming_another_take_or_budget_exits_1(self) -> None:
        directory = self.media_take()
        for number, budget in ((2, 3), (1, 4)):
            with self.subTest(number=number, budget=budget):
                write_verdict(directory, number, budget=budget)
                done = self.judge(directory)
                self.assertEqual(done.returncode, 1, done.stderr)
                self.assertIsNone(self.final_status(1))
        (directory / "verdict.txt").write_text("take: 1 of 3\nverdict: maybe\n")
        self.assertEqual(self.judge(directory).returncode, 1)

    def test_a_pass_with_a_blank_frame_is_recorded_as_fail(self) -> None:
        directory = self.media_take(blank_at=1.5)
        frames = (directory / "review" / "frames.txt").read_text()
        self.assertNotIn("blank_frames: 0", frames)
        write_verdict(directory, 1)
        self.assertEqual(self.judge(directory).returncode, 1)
        self.assertEqual(self.final_status(1), "fail")
        self.assertIn("blank", self.ledger_lines()[-1]["reasons"])

    def test_a_pass_that_names_a_dialog_is_recorded_as_fail(self) -> None:
        directory = self.media_take()
        write_verdict(directory, 1)
        text = (
            (directory / "verdict.txt")
            .read_text()
            .replace("dialogs: none", "dialogs: Tips")
        )
        (directory / "verdict.txt").write_text(text)
        self.assertEqual(self.judge(directory).returncode, 1)
        self.assertIn("dialogs: Tips", self.ledger_lines()[-1]["reasons"])

    def test_a_scene_that_exited_nonzero_is_aborted_with_the_guard_text(self) -> None:
        directory = self.media_take()
        write_verdict(directory, 1)
        write_session(directory, scene_exit=7, guard="window missing")
        self.assertEqual(self.judge(directory).returncode, 1)
        self.assertEqual(self.final_status(1), "aborted")
        self.assertIn("window missing", self.ledger_lines()[-1]["reasons"])

    def test_a_clone_that_was_not_deleted_is_aborted_and_says_to_check_for_it(
        self,
    ) -> None:
        directory = self.media_take()
        write_verdict(directory, 1)
        write_session(directory, clone_deleted="no")
        done = self.judge(directory)
        self.assertEqual(done.returncode, 1)
        self.assertEqual(self.final_status(1), "aborted")
        self.assertIn("leftover VM clone", done.stderr)
        self.assertIn("RULE 0", done.stderr)

    def test_a_golden_that_changed_during_the_take_is_aborted(self) -> None:
        # WR-06: scene-exit stays 0 when the golden changed; the sha pair gates.
        for before, after in (("a" * 64, "b" * 64), ("a" * 64, ""), ("", "")):
            self.setUp()  # a take is judged once: start a fresh run each time
            directory = self.media_take()
            write_verdict(directory, 1)
            write_session(directory, sha_before=before, sha_after=after)
            self.assertEqual(self.judge(directory).returncode, 1, (before, after))
            self.assertEqual(self.final_status(1), "aborted")
            self.assertIn("golden's config changed", self.ledger_lines()[-1]["reasons"])

    def test_a_recorder_report_that_is_not_ok_is_aborted(self) -> None:
        directory = self.media_take()
        write_verdict(directory, 1)
        path = directory / "take.json"
        data = json.loads(path.read_text())
        path.write_text(json.dumps({**data, "status": "window-lost"}))
        self.assertEqual(self.judge(directory).returncode, 1)
        self.assertEqual(self.final_status(1), "aborted")

    def test_a_host_scale_that_does_not_reach_the_window_width_is_aborted(
        self,
    ) -> None:
        # Live 2026-11-30: 1280 pt in a 3200 px window, reported with the host scale 2.
        directory = self.media_take()
        write_verdict(directory, 1)
        path = directory / "take.json"
        data = json.loads(path.read_text())
        path.write_text(json.dumps({**data, "scale": 1.5}))
        r = self.judge(directory)
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertEqual(self.final_status(1), "aborted")
        self.assertIn("not the window's 640 px", self.ledger_lines()[-1]["reasons"])

    def test_a_take_with_no_recording_is_aborted_without_a_path_in_the_ledger(
        self,
    ) -> None:
        directory = self.new()
        write_verdict(directory, 1, verdict="fail", reasons="guard tripped")
        write_session(directory)
        self.assertEqual(self.judge(directory).returncode, 1)
        self.assertEqual(self.final_status(1), "aborted")
        self.assertNotIn(str(self.run_dir), self.ledger.read_text())

    def test_a_take_is_judged_once(self) -> None:
        directory = self.media_take()
        write_verdict(directory, 1)
        self.assertEqual(self.judge(directory).returncode, 0)
        again = self.judge(directory)
        self.assertEqual(again.returncode, 2, again.stderr)
        self.assertEqual(
            len([e for e in self.ledger_lines() if e["status"] == "pass"]), 1
        )

    def test_a_take_that_was_never_started_is_exit_3(self) -> None:
        self.assertEqual(self.vm_takes("verdict", "--take", "1").returncode, 3)


class ReportTest(TakesCase):
    def test_two_failed_takes_and_a_pass_report_the_true_count(self) -> None:
        self.judge(self.bare_take("fail"))
        self.judge(self.bare_take("pass", scene_exit=3))
        directory = self.media_take()
        write_verdict(directory, 3)
        self.assertEqual(self.judge(directory).returncode, 0)
        done = self.vm_takes("report")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("takes: 3 recorded, accepted take 3 (take 3 of 3)", done.stdout)
        self.assertIn("take 1: fail", done.stdout)
        self.assertIn("take 2: aborted", done.stdout)
        data = json.loads(self.vm_takes("report", "--json").stdout)
        self.assertEqual(
            (data["recorded"], data["accepted"], data["budget"]), (3, 3, 3)
        )

    def test_an_extend_shows_the_new_budget(self) -> None:
        for _ in range(3):
            self.judge(self.bare_take("fail"))
        reason = self.reason_file("one more")
        self.vm_takes("extend", "--budget", "4", "--reason-file", str(reason))
        directory = self.media_take()
        write_verdict(directory, 4, budget=4)
        self.assertEqual(self.judge(directory).returncode, 0)
        done = self.vm_takes("report")
        self.assertIn("takes: 4 recorded, accepted take 4 (take 4 of 4)", done.stdout)
        self.assertIn("budget: 4 (extended)", done.stdout)

    def test_no_pass_exits_3_and_prints_each_failed_takes_reasons(self) -> None:
        first = self.bare_take("fail")
        (first / "verdict.txt").write_text(
            "take: 1 of 3\nverdict: fail\nreasons: beat two never appeared\n"
        )
        self.judge(first)
        self.new()  # started, never judged: still counted
        done = self.vm_takes("report")
        self.assertEqual(done.returncode, 3, done.stderr)
        self.assertIn("takes: 2 recorded, no accepted take", done.stdout)
        self.assertIn("beat two never appeared", done.stdout)
        self.assertIn("take 2: started", done.stdout)
        self.assertEqual(self.vm_takes("accepted").returncode, 3)
        self.assertEqual(self.vm_takes("report", "--json").returncode, 3)

    def test_the_newest_pass_is_the_accepted_take(self) -> None:
        one = self.media_take()
        write_verdict(one, 1)
        self.judge(one)
        two = self.media_take()
        write_verdict(two, 2)
        self.judge(two)
        self.assertEqual(self.vm_takes("accepted").stdout.strip(), str(two))


class FramesTest(TakesCase):
    def test_frames_cover_the_take_and_every_logged_event_window(self) -> None:
        directory = self.media_take(
            extra_events=[("key_down", 1.2), ("drag", 1.3)], anchor_at=0.9
        )
        review = directory / "review"
        count_900 = len(list((review / "900").glob("*.png")))
        self.assertEqual(count_900, 6)
        self.assertEqual(len(list((review / "390").glob("*.png"))), count_900)
        self.assertTrue((review / "contact_01.png").is_file())
        self.assertTrue(list((review / "dense").glob("w1_*.png")))
        self.assertFalse(list((review / "dense").glob("w2_*.png")))  # windows merged
        required = (review / "required.txt").read_text().splitlines()
        self.assertIn("contact_01.png", required)
        self.assertIn("900/f_0001.png", required)
        self.assertTrue(any(line.startswith("dense/w1_") for line in required))
        self.assertIn("blank_frames: 0", (review / "frames.txt").read_text())

    def test_frames_on_a_take_without_input_events_write_an_empty_dense_list(
        self,
    ) -> None:
        directory = self.new()
        make_take(
            directory, seconds=3.0, motion_at=1.0, anchor_at=0.9, titlebar_px=28,
            scale=2, size=SIZE,
        )  # fmt: skip
        (directory / "input.jsonl").write_text("")
        done = self.vm_takes("frames", "--take", "1")
        self.assertEqual(done.returncode, 0, done.stderr)
        review = directory / "review"
        self.assertEqual(list((review / "dense").glob("*.png")), [])
        self.assertTrue(list((review / "900").glob("*.png")))
        required = (review / "required.txt").read_text()
        self.assertNotIn("dense/", required)
        self.assertIn("dense_windows: 0", (review / "frames.txt").read_text())

    def test_dense_windows_merge_overlaps_and_skip_events_before_recording(
        self,
    ) -> None:
        def events(*offsets: float) -> list[dict[str, Any]]:
            return [{"ev": "down", "wall": FIRST_WALL + t} for t in offsets]

        merged = takes.dense_windows(events(5.0, 6.0, 20.0), FIRST_WALL)
        self.assertEqual(merged, [(4.5, 7.5), (19.5, 21.5)])
        self.assertEqual(takes.dense_windows(events(-3.0), FIRST_WALL), [])
        ((start, end),) = takes.dense_windows(events(0.2), FIRST_WALL)
        self.assertEqual((start, round(end, 3)), (0.0, 1.7))
        other = [{"ev": "move", "wall": FIRST_WALL + 5.0}]
        self.assertEqual(takes.dense_windows(other, FIRST_WALL), [])


if __name__ == "__main__":
    unittest.main()
