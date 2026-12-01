"""Tests for vm_footage.py on synthetic variable-frame-rate takes (no VM)."""

import contextlib
import importlib.util
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from vm_fixture import (
    BAND_GREY,
    FIRST_WALL,
    SCRIPTS,
    cli,
    make_take,
    write_verdict,
    write_vm_json,
)

SIZE = (640, 388)  # 28 px title bar over 640x360 content, 2x scale: 320x180 points
SECONDS = 6.0


def probe_stream(path: Path) -> dict[str, Any]:
    out = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-count_frames",
            "-select_streams",
            "v:0",
            "-show_streams",
        ]
        + ["-of", "json", str(path)],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    stream: dict[str, Any] = json.loads(out)["streams"][0]
    return stream


def first_row(path: Path, width: int) -> bytes:
    raw = subprocess.run(
        ["ffmpeg", "-nostdin", "-v", "error", "-i", str(path), "-frames:v", "1"]
        + ["-f", "rawvideo", "-pix_fmt", "gray", "-"],
        check=True,
        capture_output=True,
    ).stdout
    return raw[:width]


class FootageCase(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.run_dir = Path(tmp.name)
        self.vm = self.run_dir / "vm"

    def take(
        self,
        motion_at: float = 2.0,
        anchor_at: float = 1.95,
        accept: bool = True,
        **kwargs: Any,  # noqa: ANN401 - forwarded to make_take
    ) -> Path:
        """Allocate the next take, fill it with a synthetic one, pass it by default."""
        directory = Path(
            cli("vm_takes.py", "new", "--run", self.run_dir).stdout.strip()
        )
        make_take(
            directory,
            seconds=SECONDS,
            motion_at=motion_at,
            anchor_at=anchor_at,
            titlebar_px=28,
            scale=2,
            size=SIZE,
            **kwargs,
        )
        if accept:
            self.accept(directory)
        return directory

    def accept(self, directory: Path) -> None:
        number = int(directory.name)
        frames = cli(
            "vm_takes.py", "frames", "--run", self.run_dir, "--take", str(number)
        )
        self.assertEqual(frames.returncode, 0, frames.stderr)
        write_verdict(directory, number)
        verdict = cli(
            "vm_takes.py", "verdict", "--run", self.run_dir, "--take", str(number)
        )
        self.assertEqual(verdict.returncode, 0, verdict.stderr)

    def normalize(self, *args: str) -> subprocess.CompletedProcess[str]:
        return cli("vm_footage.py", "normalize", "--run", self.run_dir, *args)

    def go(
        self, trim_out: str = "4.0", *extra: str
    ) -> subprocess.CompletedProcess[str]:
        return self.normalize("--trim-in", "1.0", "--trim-out", trim_out, *extra)

    def footage_json(self) -> dict[str, Any]:
        data: dict[str, Any] = json.loads((self.vm / "footage.json").read_text())
        return data


class TracerTest(FootageCase):
    def test_take_to_reviewed_frames_to_gated_30fps_footage(self) -> None:
        write_vm_json(self.run_dir)
        directory = self.take()
        review = directory / "review"
        self.assertTrue((review / "required.txt").is_file())
        self.assertTrue((review / "contact_01.png").is_file())
        self.assertEqual(len(list((review / "900").glob("*.png"))), 12)
        self.assertTrue(any((review / "dense").glob("*.png")))

        done = self.normalize(
            "--trim-in", "1.0", "--trim-out", "4.0", "--head", "0.5", "--tail", "1.0"
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        data = self.footage_json()
        self.assertGreaterEqual(data["sync"]["gap"], 0)
        self.assertLessEqual(data["sync"]["gap"], 0.1)
        self.assertEqual(data["frames"], 135)
        self.assertEqual((data["take"], data["width"], data["height"]), (1, 640, 360))
        self.assertEqual(data["offset"], [0, 0])
        self.assertEqual(data["first_frame_wall"], FIRST_WALL)

        stream = probe_stream(self.vm / "footage.mp4")
        self.assertEqual(
            (stream["r_frame_rate"], stream["avg_frame_rate"]), ("30/1", "30/1")
        )
        self.assertEqual(float(stream["start_time"]), 0)
        self.assertEqual(stream["nb_read_frames"], "135")
        # The title bar band is cropped away: the top row is the content colour.
        top = first_row(self.vm / "footage.mp4", 640)
        self.assertLess(max(top[:8]), BAND_GREY - 20)
        self.assertEqual(
            cli("vm_footage.py", "probe", "--run", self.run_dir).returncode, 0
        )


class FrameGridTest(FootageCase):
    def test_a_frame_within_tolerance_passes(self) -> None:
        write_vm_json(self.run_dir)
        self.take()
        done = self.normalize("--trim-in", "1.0333333", "--trim-out", "4.0")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.footage_json()["frames"], 89)  # frames 31 to 119

    def test_an_off_grid_time_is_refused_with_the_nearest_valid_values(self) -> None:
        for flag, value in (
            ("--trim-in", "1.02"),
            ("--trim-out", "4.02"),
            ("--head", "0.51"),
            ("--tail", "0.02"),
        ):
            with self.subTest(flag=flag):
                base = {"--trim-in": "1.0", "--trim-out": "4.0"}
                args = {**base, flag: value}
                done = self.normalize(*[a for kv in args.items() for a in kv])
                self.assertEqual(done.returncode, 2, done.stderr)
                self.assertIn(flag, done.stderr)
                self.assertFalse((self.vm / "footage.mp4").exists())
        done = self.normalize("--trim-in", "1.02", "--trim-out", "4.0")
        self.assertIn("1.0 and 1.033333", done.stderr)

    def test_negative_and_misordered_times_are_refused(self) -> None:
        write_vm_json(self.run_dir)
        self.take()
        cases = [
            ["--trim-in", "1.0", "--trim-out", "4.0", "--head=-0.5"],
            ["--trim-in", "1.0", "--trim-out", "4.0", "--tail=-1.0"],
            ["--trim-in", "-1.0", "--trim-out", "4.0"],
            ["--trim-in", "4.0", "--trim-out", "4.0"],
            ["--trim-in", "4.0", "--trim-out", "1.0"],
            ["--trim-in", "1.0", "--trim-out", "6.5"],  # the take ends at 6.0 s
        ]
        for args in cases:
            with self.subTest(args=args):
                self.assertEqual(self.normalize(*args).returncode, 2)

    def test_inset_must_be_even_and_at_most_a_quarter_of_the_width(self) -> None:
        write_vm_json(self.run_dir)
        self.take()
        for inset in ("3", "162", "-2"):
            with self.subTest(inset=inset):
                done = self.normalize(
                    "--trim-in", "1.0", "--trim-out", "2.0", f"--inset={inset}"
                )
                self.assertEqual(done.returncode, 2, done.stderr)
        done = self.normalize("--trim-in", "1.0", "--trim-out", "2.0", "--inset", "40")
        self.assertEqual(done.returncode, 0, done.stderr)
        data = self.footage_json()
        self.assertEqual(data["crop"], [40, 28 + 23, 560, 314])
        self.assertEqual((data["width"], data["height"]), (560, 314))
        # footage px = scale * guest point - offset
        self.assertEqual(data["offset"], [40, 23])


class SyncGateTest(FootageCase):
    def anchored(
        self, anchor_at: float, n: int = 1
    ) -> subprocess.CompletedProcess[str]:
        write_vm_json(self.run_dir, n=n)
        self.take(motion_at=2.0, anchor_at=anchor_at)
        return self.go()

    def test_a_gap_equal_to_max_gap_passes(self) -> None:
        done = self.anchored(1.7)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.footage_json()["sync"]["gap"], 0.3)

    def test_a_gap_just_over_max_gap_fails_and_writes_no_footage(self) -> None:
        done = self.anchored(1.69)
        self.assertEqual(done.returncode, 5, done.stderr)
        self.assertIn("never widened", done.stderr)
        self.assertIn("investigate", done.stderr)
        self.assertFalse((self.vm / "footage.json").exists())
        self.assertFalse((self.vm / "footage.mp4").exists())

    def test_motion_before_the_event_is_a_negative_gap(self) -> None:
        done = self.anchored(2.05)
        self.assertEqual(done.returncode, 5, done.stderr)
        self.assertIn("-0.050", done.stderr)
        self.assertFalse((self.vm / "footage.json").exists())

    def test_too_few_anchor_events_names_the_count_found(self) -> None:
        done = self.anchored(1.95, n=2)
        self.assertEqual(done.returncode, 5, done.stderr)
        self.assertIn("found 1 down events", done.stderr)

    def test_events_before_the_first_frame_do_not_count(self) -> None:
        write_vm_json(self.run_dir, n=1)
        self.take(extra_events=[("down", -1.0)])
        done = self.go()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.footage_json()["sync"]["gap"], 0.05)

    def test_a_failed_run_removes_the_footage_of_an_earlier_run(self) -> None:
        write_vm_json(self.run_dir)
        self.take()
        self.assertEqual(self.go().returncode, 0)
        self.take(motion_at=2.0, anchor_at=1.0)  # a gap of 1.0 s fails the gate
        self.assertEqual(self.go().returncode, 5)
        self.assertFalse((self.vm / "footage.json").exists())
        self.assertFalse((self.vm / "footage.mp4").exists())


class InputGateTest(FootageCase):
    def edit_take_json(self, directory: Path, **changes: object) -> None:
        path = directory / "take.json"
        data = json.loads(path.read_text())
        for key, value in changes.items():
            node = data
            *parents, last = key.split(".")
            for part in parents:
                node = node[part]
            if value is None:
                del node[last]
            else:
                node[last] = value
        path.write_text(json.dumps(data))

    def test_take_json_with_a_bad_key_is_refused_naming_the_key(self) -> None:
        write_vm_json(self.run_dir)
        directory = self.take()
        good = (directory / "take.json").read_text()
        cases: list[tuple[str, object]] = [
            ("scale", None),
            ("titlebar_px", None),
            ("display_pt.w", None),
            ("first_frame_wall", "soon"),
            ("output_px.h", True),
            ("status", "failed"),
        ]
        for key, value in cases:
            with self.subTest(key=key):
                self.edit_take_json(directory, **{key: value})
                done = self.go()
                self.assertEqual(done.returncode, 1, done.stderr)
                self.assertIn(key.split(".")[-1], done.stderr)
                self.assertFalse((self.vm / "footage.mp4").exists())
                (directory / "take.json").write_text(good)

    def test_no_accepted_take_is_exit_3(self) -> None:
        write_vm_json(self.run_dir)
        self.assertEqual(self.go().returncode, 3)
        self.take(accept=False)
        done = self.go()
        self.assertEqual(done.returncode, 3, done.stderr)
        self.assertIn("no accepted take", done.stderr)

    def test_the_newest_pass_wins_over_a_later_failure(self) -> None:
        write_vm_json(self.run_dir)
        self.take()
        failed = self.take(accept=False)
        cli("vm_takes.py", "frames", "--run", self.run_dir, "--take", "2")
        write_verdict(failed, 2, verdict="fail", reasons="beat missing")
        self.assertEqual(
            cli(
                "vm_takes.py", "verdict", "--run", self.run_dir, "--take", "2"
            ).returncode,
            1,
        )
        self.assertEqual(self.go().returncode, 0)
        self.assertEqual(self.footage_json()["take"], 1)
        self.take()
        self.assertEqual(self.go().returncode, 0)
        self.assertEqual(self.footage_json()["take"], 3)

    def test_missing_anchor_config_is_refused(self) -> None:
        self.take()
        done = self.go()
        self.assertEqual(done.returncode, 3, done.stderr)
        write_vm_json(self.run_dir, max_gap=2.0)
        self.assertEqual(self.go().returncode, 2)

    def test_the_sync_tolerance_cannot_be_widened_from_vm_json(self) -> None:
        # WR-07: a failed gate is not fixable by editing the Claude-written vm.json.
        self.take(
            motion_at=2.0, anchor_at=1.5
        )  # a gap of 0.5 s: over the 0.3 s constant
        write_vm_json(self.run_dir)
        self.assertEqual(self.go().returncode, 5)
        write_vm_json(self.run_dir, max_gap=1.0)
        done = self.go()
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertIn("must not set max_gap", done.stderr)
        self.assertFalse((self.vm / "footage.json").exists())


class ProbeTest(FootageCase):
    def test_a_changed_footage_file_fails_the_probe_naming_the_sha(self) -> None:
        write_vm_json(self.run_dir)
        self.take()
        self.assertEqual(self.go("2.0").returncode, 0)
        self.assertEqual(
            cli("vm_footage.py", "probe", "--run", self.run_dir).returncode, 0
        )
        with (self.vm / "footage.mp4").open("ab") as handle:
            handle.write(b"x")
        done = cli("vm_footage.py", "probe", "--run", self.run_dir)
        self.assertEqual(done.returncode, 1, done.stderr)
        self.assertIn("sha256 mismatch", done.stderr)

    def test_a_gate_failure_deletes_the_partial_footage(self) -> None:
        write_vm_json(self.run_dir)
        self.take()
        spec = importlib.util.spec_from_file_location(
            "vm_footage_under_test", SCRIPTS / "vm_footage.py"
        )
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        wrong = {"streams": [{"codec_type": "video", "nb_read_frames": "1"}]}
        quiet = io.StringIO()
        with (
            mock.patch.object(module, "probe_footage", return_value=wrong),
            contextlib.redirect_stderr(quiet),
        ):
            code = module.main(
                [
                    "normalize",
                    "--run",
                    str(self.run_dir),
                    "--trim-in",
                    "1.0",
                    "--trim-out",
                    "2.0",
                ]
            )
        self.assertEqual(code, 1)
        self.assertFalse((self.vm / "footage.mp4").exists())
        self.assertFalse((self.vm / "footage.json").exists())


class GateStartTimeTest(unittest.TestCase):
    def gate_with(self, **stream: str) -> int:
        spec = importlib.util.spec_from_file_location(
            "vm_footage_gate", SCRIPTS / "vm_footage.py"
        )
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        good = {
            "codec_type": "video",
            "codec_name": "h264",
            "pix_fmt": "yuv420p",
            "width": 1280,
            "height": 720,
            "r_frame_rate": "30/1",
            "avg_frame_rate": "30/1",
            "nb_read_frames": "90",
            "start_time": "0.000000",
        }
        good.update(stream)
        good = {k: v for k, v in good.items() if v != "DROP"}
        with mock.patch.object(
            module, "probe_footage", return_value={"streams": [good]}
        ):
            try:
                module.gate(Path("footage.mp4"), 1280, 720, 90)
            except module.Stop as stop:
                self.assertIn("start_time", str(stop.args) + str(vars(stop)))
                return 1
        return 0

    def test_a_stream_with_no_start_time_fails_the_gate(self) -> None:
        # WR-12: a missing start_time used to compare as nan and pass.
        self.assertEqual(self.gate_with(), 0)
        self.assertEqual(self.gate_with(start_time="DROP"), 1)
        self.assertEqual(self.gate_with(start_time="0.5"), 1)


class NoRetimeTest(unittest.TestCase):
    def test_the_script_never_retimes_footage(self) -> None:
        source = (SCRIPTS / "vm_footage.py").read_text()
        self.assertNotRegex(source, r"atempo|setpts=[0-9.]*\*PTS")


if __name__ == "__main__":
    unittest.main()
