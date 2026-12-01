"""Tests for review.py on a synthetic encode (ffmpeg lavfi)."""

import contextlib
import importlib.util
import io
import json
import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from types import ModuleType
from typing import Any

SCRIPT = (
    Path(__file__).resolve().parent.parent
    / "skills"
    / "brag-plus"
    / "scripts"
    / "review.py"
)


def load_module() -> ModuleType:
    spec = importlib.util.spec_from_file_location("review_under_test", SCRIPT)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {SCRIPT}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rev = load_module()


def load_frame_scan() -> ModuleType:
    script = SCRIPT.parent / "frame_scan.py"
    spec = importlib.util.spec_from_file_location("frame_scan_for_review_tests", script)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {script}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


fs = load_frame_scan()
mf = fs.manifest
HIT: dict[str, Any] = {
    "id": "L01",
    "kind": "email",
    "text": "ops@example.com",
    "text_sha256": "0" * 64,
    "where": [{"image": "frames/f-000000.png", "time": 0.0, "box": [1, 2, 3, 4]}],
    "crop": "leaks/L01.png",
}


def leak_record(
    sha: str, choice: str, hit: dict[str, Any] = HIT, shape: str = "16:9"
) -> dict[str, Any]:
    """The run.json record frame_scan.py decide would write for this hit."""
    return {
        "shape": shape,
        "encode_sha256": sha,
        "hit": hit["id"],
        "kind": hit["kind"],
        "excerpt": "op\u2026om (15 chars)",
        "text_sha256": hit["text_sha256"],
        "choice": choice,
        "decided": "2026-11-29",
    }


def write_run_json(run_dir: Path, records: list[dict[str, Any]]) -> None:
    mf.write_doc(
        run_dir,
        {
            "schema_version": mf.SCHEMA_VERSION,
            "slug": "tidy",
            "created": "2026-11-29",
            "interview": None,
            "resolved": None,
            "elevenlabs": None,
            "series_clip": None,
            "wiring": None,
            "leaks": records,
            "stages": [],
        },
    )


def write_leaks(
    run_dir: Path, sha: str, hits: list[dict[str, Any]] | None = None
) -> Path:
    """A leaks.json for the 16:9 run, as a complete scan of this encode would write."""
    leaks = run_dir / "review" / "leaks.json"
    leaks.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "engine": "apple-vision",
                "shape": "16:9",
                "encode_sha256": sha,
                "scan_fps": 2,
                "scanned": {
                    "frames": fs.expected_frames(run_dir),
                    "assets": fs.comp_rasters(run_dir),
                },
                "hits": hits or [],
            }
        )
    )
    return leaks


# 4 s video: black until 1.5 s, then a dark background with a white title bar until
# 3.0 s, then colour bars.
FILTER = (
    "drawbox=c=black:t=fill:w=iw:h=ih:enable='lt(t,1.5)',"
    "drawbox=x=0:y=0:w=iw:h=ih:c=0x101010:t=fill:enable='between(t,1.5,3)',"
    "drawbox=x=400:y=400:w=1000:h=120:c=white:t=fill:enable='between(t,1.5,3)'"
)
TIMING: dict[str, Any] = {
    "cues": [
        {"id": "C1", "start": 0.5, "end": 1.5},
        {"id": "C2", "start": 1.7, "end": 2.9},
        {"id": "C3", "start": 3.0, "end": 3.8},
    ],
    "scenes": [
        {"id": "S1", "start": 0.0, "end": 1.6},
        {"id": "S2", "start": 1.6, "end": 3.0},
        {"id": "S3", "start": 3.0, "end": 4.0},
    ],
}
# Milliseconds of every rule point for TIMING and poster 3.5, hand-computed:
# cues (start-0.2, start+0.3, middle, end-0.2), scene edges +-0.2, 0.0, poster, end-0.1.
EXPECTED_MS = {
    0,
    3500,
    3900,
    300,
    800,
    1000,
    1300,
    1500,
    2000,
    2300,
    2700,
    2800,
    3300,
    3400,
    3600,
    200,
    1400,
    1800,
    3200,
    3800,
}


def ffmpeg(*args: str) -> None:
    subprocess.run(
        ["ffmpeg", "-nostdin", "-hide_banner", "-v", "error", "-y", *args], check=True
    )


def image_size(path: Path) -> tuple[int, int]:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=width,height"]
        + ["-of", "csv=p=0", str(path)],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    width, height = out.strip().split(",")
    return int(width), int(height)


def run_main(argv: list[str]) -> tuple[int, str]:
    err = io.StringIO()
    with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
        code = rev.main(argv)
    return int(code), err.getvalue()


class FrameTests(unittest.TestCase):
    tmp: tempfile.TemporaryDirectory[str]
    run_dir: Path

    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = tempfile.TemporaryDirectory()
        cls.run_dir = Path(cls.tmp.name)
        (cls.run_dir / "encode").mkdir()
        web = cls.run_dir / "encode" / "web.mp4"
        ffmpeg(
            *["-f", "lavfi", "-i", "smptehdbars=size=1920x1080:rate=30:duration=4"],
            *["-vf", FILTER, "-pix_fmt", "yuv420p", str(web)],
        )
        (cls.run_dir / "timing.json").write_text(json.dumps(TIMING))
        (cls.run_dir / "encode" / "encode.json").write_text(
            json.dumps({"duration": 4.0, "poster_at": 3.5, "sha256": "x"})
        )
        code, err = run_main(["frames", "--run", str(cls.run_dir)])
        if code != 0:
            raise RuntimeError(err)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.tmp.cleanup()

    @property
    def review_dir(self) -> Path:
        return self.run_dir / "review"

    def test_frame_set_is_every_rule_point_and_nothing_else(self) -> None:
        names = {p.name for p in (self.review_dir / "frames").glob("*.png")}
        self.assertEqual(names, {f"f-{ms:06d}.png" for ms in EXPECTED_MS})

    def test_frames_are_full_size_and_required_lists_everything(self) -> None:
        required = (self.review_dir / "required.txt").read_text().split()
        self.assertEqual(len(required), len(EXPECTED_MS) + 1)
        self.assertIn("sheet-1.png", required)
        for name in required:
            path = rev.image_path(self.review_dir, name)
            self.assertTrue(path.is_file(), name)
        self.assertEqual(
            image_size(self.review_dir / "frames" / "f-002000.png"), (1920, 1080)
        )

    def test_blank_flags_black_but_not_a_dark_title_frame(self) -> None:
        blank = json.loads((self.review_dir / "blank.json").read_text())
        self.assertEqual(blank["threshold"], rev.BLANK_RANGE)
        frames = blank["frames"]
        self.assertTrue(frames["f-000300.png"]["blank"])
        self.assertTrue(frames["f-001300.png"]["blank"])
        self.assertFalse(frames["f-002000.png"]["blank"])  # dark background and title
        self.assertFalse(frames["f-003300.png"]["blank"])
        self.assertGreater(frames["f-002000.png"]["range"], 100)

    def test_frame_indices_rules(self) -> None:
        indices = rev.frame_indices(TIMING, 3.5, 4.0)
        self.assertEqual(indices, sorted(set(indices)))
        # scene start 0.0 minus 0.2 and the end plus 0.2 fall outside and are dropped
        self.assertTrue(all(0 <= i <= 119 for i in indices))
        # a cue point outside the video is an error, not silently dropped
        bad = {"cues": [{"id": "C", "start": 3.9, "end": 4.5}], "scenes": []}
        with self.assertRaises(ValueError):
            rev.frame_indices(bad, 1.0, 4.0)

    def test_contact_sheets_hold_at_most_sixty_tiles(self) -> None:
        self.assertEqual(rev.sheet_plan(4.0), [(0.0, 4.0)])
        self.assertEqual(rev.sheet_plan(30.0), [(0.0, 30.0)])
        plan = rev.sheet_plan(70.0)
        self.assertEqual([round(s) for s, _ in plan], [0, 30, 60])
        self.assertAlmostEqual(sum(length for _, length in plan), 70.0)


class GateTests(unittest.TestCase):
    tmp: tempfile.TemporaryDirectory[str]
    run_dir: Path
    good: str

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.run_dir = Path(self.tmp.name)
        self.review_dir = review = self.run_dir / "review"
        (review / "frames").mkdir(parents=True)
        (self.run_dir / "encode").mkdir()
        self.web = self.run_dir / "encode" / "web.mp4"
        self.web.write_bytes(b"encode")
        self.encode_json = self.run_dir / "encode" / "encode.json"
        self.encode_json.write_text(
            json.dumps(
                {
                    "duration": 4.0,
                    "poster_at": 3.5,
                    "sha256": rev.sha256_file(self.web),
                }
            )
        )
        self.timing_json = self.run_dir / "timing.json"
        self.timing_json.write_text(json.dumps(TIMING))
        self.names = rev.required_names(
            TIMING, json.loads(self.encode_json.read_text())
        )
        for name in self.names:
            (
                review / name if name.startswith("sheet") else review / "frames" / name
            ).write_bytes(b"png")
        self.required = review / "required.txt"
        self.required.write_text("".join(f"{n}\n" for n in self.names))
        self.blank_json = review / "blank.json"
        self.write_blank([])
        self.good = (
            f"encode_sha256: {rev.sha256_file(self.web)}\n"
            + "".join(f"viewed: {n}\n" for n in self.names)
            + "dialogs: ok\nleaks: ok\nblank: ok\nstory: ok\nverdict: PASS\n"
        )
        self.review_txt = review / "review.txt"
        self.review_txt.write_text(self.good)
        self.leaks_json = write_leaks(self.run_dir, rev.sha256_file(self.web))
        now = time.time()
        os.utime(self.timing_json, (now - 40, now - 40))
        os.utime(self.web, (now - 30, now - 30))
        os.utime(self.leaks_json, (now - 20, now - 20))
        os.utime(self.required, (now - 20, now - 20))
        os.utime(self.blank_json, (now - 20, now - 20))
        os.utime(self.review_txt, (now - 10, now - 10))

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def write_blank(self, flagged: list[str]) -> None:
        frames = {
            n: {"range": 0 if n in flagged else 200, "blank": n in flagged}
            for n in self.names
            if n.startswith("f-")
        }
        self.blank_json.write_text(json.dumps({"frames": frames}))

    def reasons(self) -> list[str]:
        return list(rev.gate_reasons(self.run_dir))

    def assert_refused(self, fragment: str) -> None:
        reasons = self.reasons()
        self.assertTrue(any(fragment in r for r in reasons), reasons)
        code, err = run_main(["gate", "--run", str(self.run_dir)])
        self.assertEqual(code, 1)
        self.assertIn(fragment, err)

    def touch(self, path: Path, offset: float) -> None:
        now = time.time()
        os.utime(path, (now + offset, now + offset))

    def test_complete_review_passes(self) -> None:
        self.assertEqual(self.reasons(), [])
        self.assertEqual(run_main(["gate", "--run", str(self.run_dir)]), (0, ""))

    def test_missing_review_refuses(self) -> None:
        self.review_txt.unlink()
        self.assert_refused("missing")

    def test_review_older_than_the_encode_refuses(self) -> None:
        self.touch(self.review_txt, -60)
        self.assert_refused("not newer than the encode")

    def test_symlinked_review_refuses(self) -> None:
        other = self.run_dir / "elsewhere.txt"
        other.write_text(self.good)
        self.review_txt.unlink()
        self.review_txt.symlink_to(other)
        self.assert_refused("symlink")

    def test_other_encodes_sha_refuses(self) -> None:
        self.review_txt.write_text(
            self.good.replace("encode_sha256: ", "encode_sha256: 0")
        )
        self.assert_refused("different encode")

    def test_one_missing_viewed_line_refuses(self) -> None:
        line = f"viewed: {self.names[-1]}\n"
        self.review_txt.write_text(self.good.replace(line, ""))
        self.assert_refused(f"not viewed: {self.names[-1]}")

    def test_leaks_issue_refuses(self) -> None:
        self.review_txt.write_text(self.good.replace("leaks: ok", "leaks: issue"))
        self.assert_refused("leaks: ok")

    def test_missing_story_line_refuses(self) -> None:
        self.review_txt.write_text(self.good.replace("story: ok\n", ""))
        self.assert_refused("story: ok")

    def test_fail_verdict_refuses(self) -> None:
        self.review_txt.write_text(self.good.replace("PASS", "FAIL"))
        self.assert_refused("verdict is not PASS")

    def test_required_image_missing_on_disk_refuses(self) -> None:
        (self.review_dir / "sheet-1.png").unlink()
        self.assert_refused("does not exist: sheet-1.png")

    def test_required_older_than_the_encode_refuses(self) -> None:
        self.touch(self.required, -90)
        self.assert_refused("required.txt is older")

    def test_traversal_in_required_refuses(self) -> None:
        self.required.write_text("../../etc/passwd\n")
        self.touch(self.required, -20)
        self.assert_refused("invalid image")

    def test_every_reason_is_listed(self) -> None:
        self.review_txt.write_text(
            self.good.replace("PASS", "FAIL").replace("story: ok\n", "")
        )
        reasons = self.reasons()
        self.assertEqual(len(reasons), 2, reasons)

    # CR-01 reproductions: each was a PASS before the gate was bound to the encode.

    def test_shortened_required_txt_refuses(self) -> None:
        """Dropping the per-beat frames from required.txt must not lower the bar."""
        self.required.write_text("sheet-1.png\n")
        self.touch(self.required, -20)
        self.review_txt.write_text(
            self.good.replace("".join(f"viewed: {n}\n" for n in self.names[1:]), "")
        )
        self.assert_refused("required.txt differs from the images this encode needs")

    def test_missing_encode_json_refuses(self) -> None:
        self.encode_json.unlink()
        self.assert_refused("encode.json is missing")

    def test_replaced_web_mp4_refuses(self) -> None:
        """A hand-swapped MP4 skips encode.py's gates; encode.json's sha256 shows it."""
        self.web.write_bytes(b"not what encode.py verified")
        self.touch(self.web, -30)
        self.review_txt.write_text(
            self.good.replace(
                self.good.splitlines()[0],
                f"encode_sha256: {rev.sha256_file(self.web)}",
            )
        )
        self.assert_refused("differs from the file encode.py verified")

    def test_required_touched_after_review_refuses(self) -> None:
        self.touch(self.required, -5)
        os.utime(self.review_txt, (time.time() - 10, time.time() - 10))
        self.assert_refused("review.txt is not newer than required.txt")

    def test_stale_timing_refuses(self) -> None:
        self.touch(self.timing_json, -5)
        self.assert_refused("timing.json is newer than the encode")

    def test_missing_timing_refuses(self) -> None:
        self.timing_json.unlink()
        self.assert_refused("cannot recompute required.txt")

    def test_missing_or_partial_blank_json_refuses(self) -> None:
        self.blank_json.write_text(json.dumps({"frames": {"f-000000.png": {}}}))
        self.touch(self.blank_json, -20)
        self.assert_refused("blank.json does not list exactly")
        self.blank_json.unlink()
        self.assert_refused("blank.json is missing")

    def test_flagged_blank_frame_needs_an_acknowledgement(self) -> None:
        flagged = next(n for n in self.names if n.startswith("f-"))
        self.write_blank([flagged])
        self.touch(self.blank_json, -20)
        self.assert_refused(f"blank frame not acknowledged: {flagged}")
        self.review_txt.write_text(self.good + f"blank_ack: {flagged}\n")
        self.touch(self.review_txt, -10)
        self.assertEqual(self.reasons(), [])

    def test_blank_json_newer_than_review_refuses(self) -> None:
        self.write_blank([])
        self.touch(self.blank_json, -5)
        self.assert_refused("review.txt is not newer than blank.json")

    def to_shape(self, text: str | None = None) -> None:
        """Turn the 16:9 run folders into the 9:16 ones (renames keep mtimes)."""
        self.run_dir.joinpath("encode").rename(self.run_dir / "encode-9x16")
        self.review_dir.rename(self.run_dir / "review-9x16")
        if text is not None:
            (self.run_dir / "review-9x16" / "review.txt").write_text(text)
            self.touch(self.run_dir / "review-9x16" / "review.txt", -10)

    def shape_gate(self, shape: str = "9:16") -> tuple[int, str]:
        return run_main(["gate", "--run", str(self.run_dir), "--shape", shape])

    def test_9x16_gate_refuses_a_review_without_the_crop_line(self) -> None:
        self.to_shape()
        code, err = self.shape_gate()
        self.assertEqual(code, 1)
        self.assertIn("crop: ok", err)

    def test_9x16_gate_accepts_the_crop_line(self) -> None:
        self.to_shape(self.good.replace("verdict:", "crop: ok\nverdict:"))
        self.assertEqual(self.shape_gate(), (0, ""))

    def test_1x1_gate_also_needs_the_crop_line(self) -> None:
        self.run_dir.joinpath("encode").rename(self.run_dir / "encode-1x1")
        self.review_dir.rename(self.run_dir / "review-1x1")
        code, err = self.shape_gate("1:1")
        self.assertEqual(code, 1)
        self.assertIn("crop: ok", err)

    def test_crop_issue_refuses(self) -> None:
        self.to_shape(self.good.replace("verdict:", "crop: issue\nverdict:"))
        code, err = self.shape_gate()
        self.assertEqual(code, 1)
        self.assertIn("crop: ok", err)

    def test_16x9_gate_needs_no_crop_line(self) -> None:
        self.assertNotIn("crop", self.good)
        self.assertEqual(self.reasons(), [])

    def test_a_shape_gate_does_not_read_the_landscape_folders(self) -> None:
        code, err = self.shape_gate()
        self.assertEqual(code, 3)
        self.assertIn("encode-9x16", err)

    # DELIV-07: the privacy scan gate. leaks.json is bound to the encode; every hit
    # needs exactly one leak_decision line, and only accept stands on this encode.

    def set_leaks(self, hits: list[dict[str, Any]] | None = None) -> None:
        write_leaks(self.run_dir, rev.sha256_file(self.web), hits)
        self.touch(self.leaks_json, -20)

    def decide(self, *lines: str) -> None:
        self.review_txt.write_text(self.good + "".join(f"{x}\n" for x in lines))

    def one_hit(self) -> None:
        self.set_leaks([HIT])

    def record(self, *choices: str, hits: list[dict[str, Any]] | None = None) -> None:
        """run.json records for this encode, one per hit with the given choices."""
        sha = rev.sha256_file(self.web)
        write_run_json(
            self.run_dir,
            [
                leak_record(sha, c, h)
                for c, h in zip(choices, hits or [HIT], strict=True)
            ],
        )

    def test_missing_leaks_json_refuses(self) -> None:
        self.leaks_json.unlink()
        self.assert_refused("leaks.json is missing")

    def test_unreadable_leaks_json_refuses(self) -> None:
        self.leaks_json.write_text("not json")
        self.touch(self.leaks_json, -20)
        self.assert_refused("leaks.json is missing or unreadable")

    def test_unknown_engine_refuses(self) -> None:
        data = json.loads(self.leaks_json.read_text())
        data["engine"] = "guess"
        self.leaks_json.write_text(json.dumps(data))
        self.touch(self.leaks_json, -20)
        self.assert_refused("unknown engine")

    def test_leaks_json_of_another_encode_refuses(self) -> None:
        write_leaks(self.run_dir, "0" * 64)
        self.touch(self.leaks_json, -20)
        self.assert_refused("names another encode")

    def test_leaks_json_older_than_the_encode_refuses(self) -> None:
        self.touch(self.leaks_json, -60)
        self.assert_refused("leaks.json is older than the encode")

    def test_a_scan_that_skipped_a_frame_refuses(self) -> None:
        data = json.loads(self.leaks_json.read_text())
        data["scanned"]["frames"].pop()
        self.leaks_json.write_text(json.dumps(data))
        self.touch(self.leaks_json, -20)
        self.assert_refused("other frames than this encode needs")

    def test_a_composition_image_added_after_the_scan_refuses(self) -> None:
        images = self.run_dir / "comp" / "assets" / "images"
        images.mkdir(parents=True)
        (images / "late.png").write_bytes(b"png")
        self.assert_refused("composition images changed since the scan")

    def test_a_composition_image_changed_after_the_scan_refuses(self) -> None:
        images = self.run_dir / "comp" / "assets" / "images"
        images.mkdir(parents=True)
        (images / "badge.png").write_bytes(b"png")
        self.set_leaks()  # scanned.assets now names it ...
        (images / "badge.png").write_bytes(b"another png")  # ... but the bytes changed
        self.assert_refused("composition images changed since the scan")

    def test_review_not_newer_than_leaks_json_refuses(self) -> None:
        self.touch(self.leaks_json, -5)
        self.assert_refused("review.txt is not newer than leaks.json")

    def test_a_hit_without_a_decision_refuses(self) -> None:
        self.one_hit()
        self.assert_refused("an undecided leak hit: L01")

    def test_accepting_the_one_hit_passes(self) -> None:
        self.one_hit()
        self.decide("leak_decision: L01 accept")
        self.record("accept")
        self.assertEqual(self.reasons(), [])
        self.assertEqual(run_main(["gate", "--run", str(self.run_dir)]), (0, ""))

    def test_a_review_line_without_a_run_json_record_refuses(self) -> None:
        self.one_hit()
        self.decide("leak_decision: L01 accept")
        write_run_json(self.run_dir, [])
        self.assert_refused("hit L01 has no decision recorded in run.json")

    def test_a_missing_run_json_refuses_when_there_are_hits(self) -> None:
        self.one_hit()
        self.decide("leak_decision: L01 accept")
        self.assert_refused("run.json is missing or invalid")

    def test_run_json_and_review_txt_must_agree(self) -> None:
        self.one_hit()
        self.decide("leak_decision: L01 accept")
        self.record("mask")
        self.assert_refused("review.txt says accept but run.json says mask")

    def test_a_record_for_another_encode_or_text_does_not_count(self) -> None:
        self.one_hit()
        self.decide("leak_decision: L01 accept")
        write_run_json(self.run_dir, [leak_record("1" * 64, "accept")])
        self.assert_refused("hit L01 has no decision recorded in run.json")
        other = {**HIT, "text_sha256": "2" * 64}
        sha = rev.sha256_file(self.web)
        write_run_json(self.run_dir, [leak_record(sha, "accept", other)])
        self.assert_refused("hit L01 has no decision recorded in run.json")
        write_run_json(self.run_dir, [leak_record(sha, "accept", shape="9:16")])
        self.assert_refused("hit L01 has no decision recorded in run.json")

    def test_two_decisions_for_one_hit_refuse(self) -> None:
        self.one_hit()
        self.decide("leak_decision: L01 accept", "leak_decision: L01 accept")
        self.assert_refused("2 leak_decision lines")

    def test_a_decision_for_an_unknown_hit_refuses(self) -> None:
        self.one_hit()
        self.decide("leak_decision: L01 accept", "leak_decision: L09 accept")
        self.assert_refused("unknown hit: L09")

    def test_malformed_decisions_refuse(self) -> None:
        self.one_hit()
        for bad in (
            "leak_decision: L01",
            "leak_decision: L01 maybe",
            "leak_decision: L01 accept now",
        ):
            self.decide(bad)
            self.assert_refused("malformed leak_decision")

    def test_mask_and_recapture_refuse_with_a_rebuild_instruction(self) -> None:
        self.one_hit()
        for choice in ("mask", "recapture"):
            self.decide(f"leak_decision: L01 {choice}")
            self.assert_refused(f"hit L01 is marked {choice}")
            self.assert_refused("rebuild from compose")

    def test_every_hit_needs_its_own_decision(self) -> None:
        second = {**HIT, "id": "L02", "text": "ops2@example.com"}
        self.set_leaks([HIT, second])
        self.decide("leak_decision: L01 accept")
        self.assert_refused("an undecided leak hit: L02")
        self.decide("leak_decision: L01 accept", "leak_decision: L02 accept")
        self.record("accept", "accept", hits=[HIT, second])
        self.assertEqual(self.reasons(), [])

    def test_a_decision_line_without_any_hit_is_refused(self) -> None:
        self.decide("leak_decision: L01 accept")
        self.assert_refused("unknown hit: L01")

    def test_timing_bug_is_a_message_not_a_traceback(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        run = Path(tmp.name)
        (run / "encode").mkdir()
        (run / "encode" / "web.mp4").write_bytes(b"x")
        (run / "encode" / "encode.json").write_text(
            json.dumps({"duration": 1.0, "poster_at": 0.5, "sha256": "x"})
        )
        bad = {"cues": [{"id": "C", "start": 5.0, "end": 6.0}], "scenes": []}
        (run / "timing.json").write_text(json.dumps(bad))
        code, err = run_main(["frames", "--run", str(run)])
        self.assertEqual(code, 1)
        self.assertIn("fall outside the encode", err)


if __name__ == "__main__":
    unittest.main()
