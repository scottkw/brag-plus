"""Tests for encode.py on synthetic media (ffmpeg lavfi; no HyperFrames or Kokoro)."""

import contextlib
import importlib.util
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import ModuleType
from typing import Any
from unittest import mock

SCRIPT = (
    Path(__file__).resolve().parent.parent
    / "skills"
    / "brag-plus"
    / "scripts"
    / "encode.py"
)


def load_module() -> ModuleType:
    spec = importlib.util.spec_from_file_location("encode_under_test", SCRIPT)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {SCRIPT}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


enc = load_module()


def ffmpeg(*args: str) -> None:
    subprocess.run(
        ["ffmpeg", "-nostdin", "-hide_banner", "-v", "error", "-y", *args],
        check=True,
    )


def make_master(path: Path, size: str = "1920x1080", seconds: int = 2) -> None:
    """A tagged master: container tags, Lavc stream tag, x264 SEI, Lavf encoder."""
    ffmpeg(
        "-f",
        "lavfi",
        "-i",
        # flat bars, not testsrc2: a 2 s clip's VBV burst would bust the size cap
        f"smptehdbars=size={size}:rate=30:duration={seconds}",
        "-f",
        "lavfi",
        "-i",
        f"sine=frequency=440:duration={seconds}",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-ar",
        "48000",
        "-movflags",
        "use_metadata_tags",  # lets mp4 carry arbitrary keys, as the engine's tags do
        "-metadata",
        "hyperframes_version=0.9.104",
        "-metadata",
        "hyperframes_renderer=chrome",
        "-metadata:s:v:0",
        "encoder=Lavc libx264",
        str(path),
    )


def make_master_frames(path: Path, frames: int) -> None:
    """An untagged-enough master of exactly `frames` video frames at 30 fps."""
    seconds = round(frames / 30, 6)
    ffmpeg(
        "-f", "lavfi", "-i", f"smptehdbars=size=1920x1080:rate=30:duration={seconds}",
        "-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}",
        "-frames:v", str(frames), "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k", "-ar", "48000", str(path),
    )  # fmt: skip


def probe_json(path: Path) -> dict[str, Any]:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json"]
        + [str(path)],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    data: dict[str, Any] = json.loads(out)
    return data


def run_main(argv: list[str]) -> tuple[int, str]:
    err = io.StringIO()
    with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
        code = enc.main(argv)
    return int(code), err.getvalue()


class EncodeTests(unittest.TestCase):
    tmp: tempfile.TemporaryDirectory[str]
    root: Path
    run_dir: Path

    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        cls.run_dir = cls.root / "run"
        (cls.run_dir / "render").mkdir(parents=True)
        make_master(cls.run_dir / "render" / "master.mp4")
        (cls.run_dir / "timing.json").write_text('{"video_end": 2.0}')
        code, err = run_main(["--run", str(cls.run_dir), "--poster-at", "1.0"])
        if code != 0:
            raise RuntimeError(f"fixture encode failed: {err}")

    @classmethod
    def tearDownClass(cls) -> None:
        cls.tmp.cleanup()

    @property
    def web(self) -> Path:
        return self.run_dir / "encode" / "web.mp4"

    def fresh_run(self, name: str) -> Path:
        run_dir = self.root / name
        (run_dir / "render").mkdir(parents=True)
        return run_dir

    def remux(self, name: str, *args: str) -> Path:
        out = self.root / name
        ffmpeg("-i", str(self.web), "-c", "copy", *args, str(out))
        return out

    def test_tagged_master_has_all_three_layers(self) -> None:
        master = self.run_dir / "render" / "master.mp4"
        info = probe_json(master)
        self.assertIn("hyperframes_version", info["format"]["tags"])
        self.assertIn("encoder", info["format"]["tags"])  # the Lavf muxer tag
        self.assertEqual(info["streams"][0]["tags"]["encoder"], "Lavc libx264")
        self.assertIn("x264", enc.scan_bytes(master))  # the SEI options string

    def test_web_mp4_passes_every_gate(self) -> None:
        report, problems = enc.verify(self.web, expect_duration=2.0)
        self.assertEqual(problems, [])
        self.assertEqual(report["streams"], [("h264", "video"), ("aac", "audio")])
        self.assertLess(report["atoms"].index("moov"), report["atoms"].index("mdat"))
        self.assertTrue(-18.0 <= report["integrated_lufs"] <= -14.0)
        self.assertLessEqual(report["true_peak_dbtp"], -1.5)

    def test_all_three_layers_removed(self) -> None:
        self.assertEqual(enc.scan_bytes(self.web), [])
        info = probe_json(self.web)
        keys = set(info["format"].get("tags", {}))
        for stream in info["streams"]:
            keys |= set(stream.get("tags", {}))
        self.assertLessEqual({k.lower() for k in keys}, enc.ALLOWED_TAGS)
        self.assertNotIn("encoder", keys)

    def test_streams_are_high_yuv420p_and_aac_48k(self) -> None:
        video, audio = probe_json(self.web)["streams"]
        self.assertEqual(
            (video["codec_name"], video["profile"], video["pix_fmt"]),
            ("h264", "High", "yuv420p"),
        )
        self.assertEqual((audio["codec_name"], audio["sample_rate"]), ("aac", "48000"))

    def test_posters(self) -> None:
        webp = self.run_dir / "encode" / "poster.webp"
        jpg = self.run_dir / "encode" / "poster.jpg"
        self.assertLessEqual(webp.stat().st_size, enc.POSTER_MAX_BYTES)
        for poster in (webp, jpg):
            self.assertEqual(enc.scan_bytes(poster), [])
            stream = probe_json(poster)["streams"][0]
            self.assertEqual((stream["width"], stream["height"]), (1920, 1080))

    def test_encode_json_matches_the_frozen_schema(self) -> None:
        data = json.loads((self.run_dir / "encode" / "encode.json").read_text())
        # The poster hashes are additive (CR-01): deliver.py binds the posters to them.
        self.assertEqual(
            sorted(data),
            [
                *["bytes", "duration", "loudness", "poster_at"],
                *[
                    "poster_jpg_sha256",
                    "poster_webp_sha256",
                    "schema_version",
                    "sha256",
                ],
            ],
        )
        self.assertEqual(data["sha256"], enc.sha256_file(self.web))
        for key, name in (
            ("poster_webp_sha256", "poster.webp"),
            ("poster_jpg_sha256", "poster.jpg"),
        ):
            self.assertEqual(data[key], enc.sha256_file(self.run_dir / "encode" / name))
        self.assertEqual(data["poster_at"], 1.0)

    def test_verify_fails_without_faststart(self) -> None:
        late = self.remux(
            "late.mp4", "-fflags", "+bitexact", "-map_metadata", "-1", "-movflags", "0"
        )
        _, problems = enc.verify(late)
        self.assertTrue(any("moov must precede mdat" in p for p in problems), problems)

    def test_verify_fails_on_a_comment_tag(self) -> None:
        tagged = self.remux(
            "tagged.mp4",
            "-fflags",
            "+bitexact",
            "-movflags",
            "+faststart",
            "-metadata",
            "comment=hello",
        )
        _, problems = enc.verify(tagged)
        self.assertTrue(any("allow-list" in p for p in problems), problems)

    def test_verify_fails_on_lavf_bytes(self) -> None:
        stamped = self.remux("stamped.mp4", "-movflags", "+faststart")
        self.assertIn("Lavf", enc.scan_bytes(stamped))
        _, problems = enc.verify(stamped)
        self.assertTrue(any("byte strings" in p for p in problems), problems)

    def test_verify_checks_duration_and_size_cap(self) -> None:
        _, problems = enc.verify(self.web, expect_duration=5.0)
        self.assertTrue(any("expected 5.000" in p for p in problems), problems)
        with mock.patch.object(enc, "MAX_BYTES_PER_SECOND", 1000):
            _, problems = enc.verify(self.web)
        self.assertTrue(any("per second" in p for p in problems), problems)

    def test_verify_cli_prints_a_report(self) -> None:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = enc.main(["verify", str(self.web), "--expect-duration", "2.0"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out.getvalue())["problems"], [])

    def test_wrong_size_master_exits_1_before_encoding(self) -> None:
        run_dir = self.fresh_run("small")
        make_master(run_dir / "render" / "master.mp4", size="1280x720")
        code, err = run_main(["--run", str(run_dir), "--poster-at", "0.5"])
        self.assertEqual(code, 1)
        self.assertIn("1280", err)
        self.assertFalse((run_dir / "encode" / "web.mp4").exists())

    def test_master_longer_than_timing_exits_1(self) -> None:
        run_dir = self.fresh_run("long")
        make_master(run_dir / "render" / "master.mp4")
        (run_dir / "timing.json").write_text('{"video_end": 1.0}')
        code, err = run_main(["--run", str(run_dir), "--poster-at", "0.5"])
        self.assertEqual(code, 1)
        self.assertIn("video_end", err)
        self.assertFalse((run_dir / "encode" / "web.mp4").exists())

    def test_a_master_one_frame_past_a_100_ms_multiple_passes_the_duration_gate(
        self,
    ) -> None:
        # loudnorm pads audio to the next 100 ms: 475 frames (15.8333 s) became 15.9 s,
        # 400 frames failed too, while 401 and 402 passed.
        for frames in (475, 400):
            run_dir = self.fresh_run(f"frames{frames}")
            make_master_frames(run_dir / "render" / "master.mp4", frames)
            (run_dir / "timing.json").write_text(f'{{"video_end": {frames / 30}}}')
            code, err = run_main(["--run", str(run_dir), "--poster-at", "0.5"])
            self.assertEqual(code, 0, f"{frames} frames: {err}")
            info = probe_json(run_dir / "encode" / "web.mp4")
            for stream in info["streams"]:
                self.assertAlmostEqual(
                    float(stream["duration"]), frames / 30, delta=1 / 30
                )

    def test_verify_compares_each_stream_and_the_audio_video_skew(self) -> None:
        _, problems = enc.verify(self.web, expect_duration=2.0)
        self.assertEqual(problems, [])
        _, problems = enc.verify(self.web, expect_duration=3.0)
        self.assertTrue(any("video stream" in p for p in problems), problems)
        long_audio = self.root / "long-audio.mp4"
        ffmpeg(
            "-i", str(self.web), "-af", "apad=pad_dur=0.5", "-c:v", "copy",
            "-c:a", "aac", "-b:a", "128k", "-ar", "48000",
            "-movflags", "+faststart", str(long_audio),
        )  # fmt: skip
        _, problems = enc.verify(long_audio, expect_duration=2.0)
        self.assertTrue(any("audio and video differ" in p for p in problems), problems)

    def test_missing_master_exits_3(self) -> None:
        run_dir = self.fresh_run("empty")
        self.assertEqual(run_main(["--run", str(run_dir), "--poster-at", "0.5"])[0], 3)

    def test_poster_time_outside_the_video_exits_2(self) -> None:
        for at in ("--poster-at=-0.5", "--poster-at=2.0", "--poster-at=9"):
            code, err = run_main(["--run", str(self.run_dir), at])
            self.assertEqual(code, 2, at)
            self.assertIn("--poster-at", err)

    def test_loudness_decision(self) -> None:
        self.assertTrue(enc.loudness_ok(-16.6, -2.9))
        self.assertFalse(enc.loudness_ok(-19.0, -2.9))
        self.assertFalse(enc.loudness_ok(-16.0, -0.8))
        shifted, tp = enc.corrected_targets((-16.0, -3.0), -19.0, -0.8)
        self.assertAlmostEqual(shifted, -13.0)
        self.assertAlmostEqual(tp, -3.7)

    def test_one_corrective_pass_then_success(self) -> None:
        run_dir = self.fresh_run("corrective")
        make_master(run_dir / "render" / "master.mp4")
        # first measurement misses, the re-encode measures in the window, verify agrees
        readings = [(-19.0, -0.8), (-16.5, -2.9), (-16.5, -2.9)]
        with (
            mock.patch.object(enc, "measure_loudness", side_effect=readings),
            mock.patch.object(enc, "second_pass", wraps=enc.second_pass) as spy,
        ):
            code, err = run_main(["--run", str(run_dir), "--poster-at", "1.0"])
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(spy.call_count, 2)
        self.assertAlmostEqual(spy.call_args_list[1].args[3], -13.0)
        self.assertAlmostEqual(spy.call_args_list[1].args[4], -3.7)

    def test_second_miss_fails_with_both_measurements(self) -> None:
        run_dir = self.fresh_run("failing")
        make_master(run_dir / "render" / "master.mp4")
        with mock.patch.object(
            enc, "measure_loudness", side_effect=[(-19.0, -5.0), (-19.5, -5.0)]
        ):
            code, err = run_main(["--run", str(run_dir), "--poster-at", "1.0"])
        self.assertEqual(code, 1)
        self.assertIn("-19.0", err)
        self.assertIn("-19.5", err)
        self.assertFalse((run_dir / "encode" / "encode.json").exists())

    def test_target_lufs_reaches_the_loudnorm_passes(self) -> None:
        run_dir = self.fresh_run("target")
        make_master(run_dir / "render" / "master.mp4")
        with (
            mock.patch.object(enc, "measure_loudness", side_effect=[(-17.2, -2.9)] * 2),
            mock.patch.object(enc, "second_pass", wraps=enc.second_pass) as spy,
        ):
            code, err = run_main(
                ["--run", str(run_dir), "--poster-at", "1.0", "--target-lufs", "-17.0"]
            )
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(spy.call_args_list[0].args[3], -17.0)

    def test_default_target_is_unchanged(self) -> None:
        run_dir = self.fresh_run("default-target")
        make_master(run_dir / "render" / "master.mp4")
        with (
            mock.patch.object(enc, "measure_loudness", side_effect=[(-16.2, -2.9)] * 2),
            mock.patch.object(enc, "second_pass", wraps=enc.second_pass) as spy,
        ):
            code, _ = run_main(["--run", str(run_dir), "--poster-at", "1.0"])
        self.assertEqual(code, 0)
        self.assertEqual(spy.call_args_list[0].args[3], -16.0)

    def test_target_lufs_outside_minus_18_to_minus_14_exits_2(self) -> None:
        for value in ("-13.9", "-18.1"):
            code, err = run_main(
                [
                    "--run",
                    str(self.run_dir),
                    "--poster-at",
                    "1.0",
                    f"--target-lufs={value}",
                ]
            )
            self.assertEqual(code, 2, value)
            self.assertIn("--target-lufs", err)

    def test_the_window_centres_on_the_target_inside_minus_18_to_minus_14(self) -> None:
        self.assertTrue(enc.loudness_ok(-14.5, -2.9))
        self.assertFalse(enc.loudness_ok(-14.5, -2.9, -17.0))  # window -18 to -15
        self.assertTrue(enc.loudness_ok(-17.9, -2.9, -17.0))
        self.assertFalse(
            enc.loudness_ok(-17.9, -2.9, -15.0)
        )  # window -17 to -13 kept at -14
        shifted, _ = enc.corrected_targets((-17.0, -3.0), -19.0, -0.8, -17.0)
        self.assertAlmostEqual(shifted, -15.0)


if __name__ == "__main__":
    unittest.main()
