"""Tests for frame_scan.py: leak kinds, grouping, crops, fail-closed scan."""

import contextlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "skills" / "brag-plus" / "scripts" / "frame_scan.py"
LEAKY = ROOT / "tests" / "fixtures" / "leak-frames" / "leaky.png"
BADGE = ROOT / "tests" / "fixtures" / "leak-frames" / "planted-badge.png"
DRAW_TEXT = ROOT / "tests" / "fixtures" / "draw-text.js"
HAVE_OCR = sys.platform == "darwin" and shutil.which("osascript") is not None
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
# What Apple Vision returned for leaky.png on the host that drew it (recorded).
LEAKY_LINES = [
    "Contact ops@example.com for access",
    "token ghp_Ab2Cd3Ef4Gh5Jk6Mn7Pq8Rs9TvWx2Yz3KmNp",
    "api.tidy-internal.dev:8443",
    "Node.js 22 ready",
    "Today Synced 10:30",
]
LEAKY_HITS = [
    ("email", "ops@example.com"),
    ("token", "ghp_Ab2Cd3Ef4Gh5Jk6Mn7Pq8Rs9TvWx2Yz3KmNp"),
    ("host", "api.tidy-internal.dev:8443"),
    ("domain", "Node.js"),
]


def load_module() -> ModuleType:
    spec = importlib.util.spec_from_file_location("frame_scan_under_test", SCRIPT)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {SCRIPT}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


fs = load_module()


def ffmpeg(*args: str) -> None:
    subprocess.run(
        ["ffmpeg", "-nostdin", "-hide_banner", "-v", "error", "-y", *args], check=True
    )


def quiet(func: Callable[..., int], *args: object) -> int:
    with (
        contextlib.redirect_stdout(io.StringIO()),
        contextlib.redirect_stderr(io.StringIO()),
    ):
        return func(*args)


class FindTests(unittest.TestCase):
    def spans(self, text: str, terms: list[str]) -> list[tuple[str, str]]:
        return [(k, text[s:e]) for k, s, e in fs.find(text, terms)]

    def test_personal_terms_match_case_insensitively_on_word_boundaries(self) -> None:
        text = "Signed in as ALEX-DEMO on Studio-Box today"
        got = self.spans(text, ["alex-demo", "Alex Demo", "studio-box"])
        self.assertEqual(got, [("personal", "ALEX-DEMO"), ("personal", "Studio-Box")])

    def test_a_term_does_not_match_inside_a_word(self) -> None:
        self.assertEqual(self.spans("token", ["oke"]), [])
        self.assertEqual(self.spans("a broken one", ["oke"]), [])

    def test_terms_under_three_characters_are_ignored(self) -> None:
        self.assertEqual(self.spans("xx marks the spot", ["xx", "ab"]), [])

    def test_the_longest_overlapping_term_wins(self) -> None:
        self.assertEqual(
            self.spans("Alex Demo", ["alex", "Alex Demo"]), [("personal", "Alex Demo")]
        )

    def test_personal_outranks_domain_but_not_email(self) -> None:
        self.assertEqual(
            self.spans("studio-box.example", ["studio-box"]),
            [("personal", "studio-box")],
        )
        self.assertEqual(
            self.spans("alex-demo@example.com", ["alex-demo"]),
            [("email", "alex-demo@example.com")],
        )

    def test_own_terms_come_from_the_login_name_host_and_full_name(self) -> None:
        gecos = mock.Mock(pw_gecos="Alex Demo,,,")
        with (
            mock.patch.object(fs.getpass, "getuser", return_value="alex-demo"),
            mock.patch.object(
                fs.os, "uname", return_value=mock.Mock(nodename="studio-box" + ".lan")
            ),
            mock.patch.object(fs.pwd, "getpwnam", return_value=gecos),
        ):
            self.assertEqual(
                fs.personal_terms(), ["alex-demo", "studio-box", "Alex Demo"]
            )
        with (
            mock.patch.object(fs.getpass, "getuser", return_value="ab"),
            mock.patch.object(fs.os, "uname", return_value=mock.Mock(nodename="x")),
            mock.patch.object(fs.pwd, "getpwnam", side_effect=KeyError),
        ):
            self.assertEqual(fs.personal_terms(), [])

    def test_ordinary_text_has_no_hits(self) -> None:
        for text in ("Drag. Done.", "Tuesday, 14 May", "10:30", "Step 3:30"):
            self.assertEqual(self.spans(text, []), [], text)


class MatchBoxTests(unittest.TestCase):
    """The box math over word boxes; no OCR. Words here are deliberately uneven."""

    # "iiii ops@example.com WWWW": narrow, then the match, then wide
    LINE = [100, 40, 400, 20]
    WORDS: list[tuple[int, int, list[int] | None]] = [
        (0, 4, [100, 40, 20, 20]),
        (5, 20, [130, 40, 200, 20]),
        (21, 25, [340, 40, 160, 20]),
    ]

    def test_the_box_is_the_matched_words_box_plus_pad(self) -> None:
        x, y, w, h = fs.match_box(self.LINE, self.WORDS, 5, 20, 4000, 4000)
        self.assertEqual(
            [x, y, w, h], [130 - fs.PAD, 40 - fs.PAD, 200 + 2 * fs.PAD, 20 + 2 * fs.PAD]
        )

    def test_a_match_inside_a_word_takes_the_whole_word(self) -> None:
        x, _, w, _ = fs.match_box(self.LINE, self.WORDS, 9, 12, 4000, 4000)
        self.assertEqual((x, x + w), (130 - fs.PAD, 330 + fs.PAD))

    def test_a_match_over_two_words_takes_both(self) -> None:
        x, _, w, _ = fs.match_box(self.LINE, self.WORDS, 3, 8, 4000, 4000)
        self.assertEqual((x, x + w), (100 - fs.PAD, 330 + fs.PAD))

    def test_no_word_boxes_or_a_missing_one_widens_to_the_whole_line(self) -> None:
        whole = [100 - fs.PAD, 40 - fs.PAD, 400 + 2 * fs.PAD, 20 + 2 * fs.PAD]
        self.assertEqual(fs.match_box(self.LINE, [], 5, 20, 4000, 4000), whole)
        gap = [(0, 4, None), (5, 20, [0, 0, 0, 0])]
        self.assertEqual(fs.match_box(self.LINE, gap, 2, 8, 4000, 4000), whole)

    def test_the_box_is_clamped_to_the_image(self) -> None:
        x, y, w, h = fs.match_box([0, 0, 100, 20], [], 0, 10, 100, 20)
        self.assertEqual([x, y, w, h], [0, 0, 100, 20])

    def test_line_text_joins_normalized_words_and_keeps_their_places(self) -> None:
        line = {
            "text": "ignored",
            "words": [
                {"text": "a\u200bb", "box": [1, 2, 3, 4]},
                {"text": "\u200b", "box": [9, 9, 9, 9]},
                {"text": "ops@example.com", "box": None},
            ],
        }
        text, spots = fs.line_text(line)
        self.assertEqual(text, "ab ops@example.com")
        self.assertEqual(spots, [(0, 2, [1, 2, 3, 4]), (3, 18, None)])
        self.assertEqual(fs.line_text({"text": "x\u200by"}), ("xy", []))


class RelaxedTokenTests(unittest.TestCase):
    def test_token_shaped_runs_are_found_and_plain_words_are_not(self) -> None:
        def runs(text: str) -> list[str]:
            return [text[s:e] for _, s, e in fs.relaxed_tokens(text, [])]

        self.assertEqual(
            runs("a sk-abcdefghijk/mnop1234567 b"), ["sk-abcdefghijk/mnop1234567"]
        )
        self.assertEqual(runs("x ghp_AbCdEfGhIjKl y"), ["ghp_AbCdEfGhIjKl"])  # prefix
        self.assertEqual(runs("a1b2c3d4e5f6g7"), ["a1b2c3d4e5f6g7"])  # letters + digits
        for plain in (
            "internationalization",
            "20260101123456",
            "short1",
            "Tuesday 14 May",
        ):
            self.assertEqual(runs(plain), [], plain)

    def test_a_span_an_exact_match_covers_is_not_repeated(self) -> None:
        text = "ghp_Ab2Cd3Ef4Gh5Jk6Mn7Pq8Rs9TvWx2Yz3KmNp"
        taken = fs.find(text, [])
        self.assertEqual(fs.relaxed_tokens(text, taken), [])


class RunOcrTests(unittest.TestCase):
    def test_a_missing_script_is_a_scan_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            png = Path(tmp) / "x.png"
            shutil.copy(BADGE, png)
            with mock.patch.object(fs, "OCR_JS", Path(tmp) / "missing-ocr.js"):
                with self.assertRaises(fs.ScanError):
                    fs.run_ocr([png])

    def test_a_non_zero_exit_or_wrong_answer_is_a_scan_error(self) -> None:
        png = Path("/nonexistent/one.png")
        for done in (
            subprocess.CompletedProcess([], 1, "", "boom"),
            subprocess.CompletedProcess([], 0, "not json", ""),
            subprocess.CompletedProcess([], 0, "[]", ""),
            subprocess.CompletedProcess([], 0, '[{"image": "other.png"}]', ""),
        ):
            with mock.patch.object(fs.subprocess, "run", return_value=done):
                with self.assertRaises(fs.ScanError, msg=done.stdout):
                    fs.run_ocr([png])

    def test_a_missing_osascript_is_a_scan_error(self) -> None:
        with mock.patch.object(fs.subprocess, "run", side_effect=FileNotFoundError):
            with self.assertRaises(fs.ScanError):
                fs.run_ocr([Path("/nonexistent/one.png")])

    @unittest.skipUnless(HAVE_OCR, "needs macOS osascript (Apple Vision)")
    def test_vision_reads_the_fixture_into_the_expected_hits(self) -> None:
        (record,) = fs.run_ocr([LEAKY])
        self.assertEqual([line["text"] for line in record["lines"]], LEAKY_LINES)
        got = [
            (kind, line["text"][s:e])
            for line in record["lines"]
            for kind, s, e in fs.find(line["text"], [])
        ]
        self.assertEqual(got, LEAKY_HITS)

    @unittest.skipUnless(HAVE_OCR, "needs macOS osascript (Apple Vision)")
    def test_a_blank_image_has_no_lines_and_no_hits(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            blank = Path(tmp) / "blank.png"
            ffmpeg(
                "-f",
                "lavfi",
                "-i",
                "color=c=white:s=320x180",
                "-frames:v",
                "1",
                str(blank),
            )
            (record,) = fs.run_ocr([blank])
        self.assertEqual(record["lines"], [])

    @unittest.skipUnless(HAVE_OCR, "needs macOS osascript (Apple Vision)")
    def test_the_hit_box_holds_the_whole_match_in_a_proportional_font(self) -> None:
        """CR-01: re-reading the box's crop yields the full match, prefix included."""
        for text in (
            "illicit tilt little fill: sk-abcdefghijklmnopqrstuvwx1234",
            "iiiiiii llll ghp_Ab2Cd3Ef4Gh5Jk6Mn7Pq8Rs9TvWx2Yz3KmNp",
        ):
            with self.subTest(text=text), tempfile.TemporaryDirectory() as tmp:
                png = Path(tmp) / "line.png"
                subprocess.run(
                    [
                        "osascript",
                        "-l",
                        "JavaScript",
                        str(DRAW_TEXT),
                        str(png),
                        "28",
                        text,
                    ],
                    check=True,
                )
                (record,) = fs.run_ocr([png])
                if not record["lines"]:
                    self.skipTest("Apple Vision read no text from the drawn line")
                (line,) = record["lines"]
                shown, words = fs.line_text(line)
                hits = [h for h in fs.find(shown, []) if h[0] == "token"]
                self.assertEqual(len(hits), 1, shown)
                kind, start, end = hits[0]
                x, y, w, h = fs.match_box(
                    line["box"], words, start, end, record["width"], record["height"]
                )
                crop = Path(tmp) / "crop.png"
                ffmpeg(
                    "-i",
                    str(png),
                    "-vf",
                    f"crop={w}:{h}:{x}:{y}",
                    "-frames:v",
                    "1",
                    str(crop),
                )
                (again,) = fs.run_ocr([crop])
                read = " ".join(ln["text"] for ln in again["lines"])
                self.assertIn(shown[start:end], read)


class ShapeInputTests(unittest.TestCase):
    def test_comp_rasters_lists_only_the_images_the_composition_ships(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp) / "run"
            assets = run / "comp" / "assets"
            for rel in (
                "images/a.PNG",
                "images/b.jpg",
                "images/notes.txt",
                "images/c.webp",
                "images/d.gif",
                "images/product/vendor/e.png",
                "images/music/f.jpg",
                "images/icon.svg",
                "vendor/v.png",
                "vo/v.png",
                "music/m.jpg",
                "sfx/s.png",
            ):
                (assets / rel).parent.mkdir(parents=True, exist_ok=True)
                (assets / rel).write_bytes(b"x")
            outside = Path(tmp) / "outside.png"
            outside.write_bytes(b"secret")
            (assets / "images" / "out.png").symlink_to(outside)
            got = fs.comp_rasters(run)
        self.assertEqual(
            sorted(got),
            [
                "assets/images/a.PNG",
                "assets/images/b.jpg",
                "assets/images/c.webp",
                "assets/images/d.gif",
                "assets/images/music/f.jpg",  # SKIP_DIRS apply to assets/'s top level
                "assets/images/product/vendor/e.png",
            ],
        )

    def test_no_assets_folder_is_no_images(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(fs.comp_rasters(Path(tmp)), {})


class SyntheticRun(unittest.TestCase):
    """A 4 s encode with real review frames; recognition is faked per image name."""

    tmp: tempfile.TemporaryDirectory[str]
    run_dir: Path
    review_dir: Path
    confidence = 1.0

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.run_dir = Path(self.tmp.name)
        encode = self.run_dir / "encode"
        encode.mkdir()
        web = encode / "web.mp4"
        ffmpeg(
            "-f", "lavfi", "-i", "color=c=0x202020:s=640x360:r=30:d=4",
            "-pix_fmt", "yuv420p", str(web),
        )  # fmt: skip
        (encode / "encode.json").write_text(
            json.dumps(
                {
                    "duration": 4.0,
                    "poster_at": 3.5,
                    "sha256": fs.review.sha256_file(web),
                }
            )
        )
        (self.run_dir / "timing.json").write_text(json.dumps(TIMING))
        quiet(fs.review.frames, self.run_dir)
        self.review_dir = self.run_dir / "review"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def plant_badge(self) -> None:
        images = self.run_dir / "comp" / "assets" / "images"
        images.mkdir(parents=True)
        shutil.copy(BADGE, images / "badge.png")

    def fake_ocr(
        self, texts: dict[str, str]
    ) -> Callable[[list[Path]], list[dict[str, Any]]]:
        """A run_ocr stand-in: image file name to the one line of text it holds."""

        def run_ocr(paths: list[Path]) -> list[dict[str, Any]]:
            out = []
            for path in paths:
                wide = path.name == "badge.png"
                lines = []
                if path.name in texts:
                    box = [28, 46, 358, 42] if wide else [100, 100, 300, 40]
                    words, at = [], 0
                    for word in texts[path.name].split(" "):
                        wbox = [box[0] + 10 * at, box[1], 10 * len(word), box[3]]
                        words.append({"text": word, "box": wbox})
                        at += len(word) + 1
                    lines.append(
                        {
                            "text": texts[path.name],
                            "confidence": self.confidence,
                            "box": box,
                            "words": words,
                        }
                    )
                size = (720, 120) if wide else (640, 360)
                out.append(
                    {
                        "image": str(path),
                        "width": size[0],
                        "height": size[1],
                        "lines": lines,
                    }
                )
            return out

        return run_ocr

    def scan(self, texts: dict[str, str], title: bool = True) -> int:
        """Scan with the title frame reading "Tidy" unless a test sets it (or opts out:
        a scan that reads no text at all is a failure)."""
        texts = {"f-000000.png": "Tidy", **texts} if title else texts
        with mock.patch.object(fs, "run_ocr", self.fake_ocr(texts)):
            return int(quiet(fs.scan, self.run_dir, "16:9", []))

    def leaks(self) -> dict[str, Any]:
        data: dict[str, Any] = json.loads((self.review_dir / "leaks.json").read_text())
        return data

    def test_expected_frames_are_the_beat_frames_and_a_two_fps_grid(self) -> None:
        names = fs.expected_frames(self.run_dir)
        self.assertEqual(names, sorted(set(names)))
        grid = [n for n in names if n.startswith("s-")]
        self.assertEqual(grid, [f"s-{k * 500:06d}.png" for k in range(8)])
        self.assertIn("f-000000.png", names)
        self.assertTrue(all(n.startswith(("f-", "s-")) for n in names))

    def test_a_clean_scan_exits_zero_and_binds_leaks_json_to_the_encode(self) -> None:
        self.assertEqual(self.scan({}), 0)
        data = self.leaks()
        self.assertEqual(data["hits"], [])
        self.assertEqual(
            set(data),
            {
                "schema_version",
                "engine",
                "shape",
                "encode_sha256",
                "scan_fps",
                "scanned",
                "hits",
            },
        )
        web = self.run_dir / "encode" / "web.mp4"
        self.assertEqual(data["encode_sha256"], fs.review.sha256_file(web))
        self.assertEqual(data["scanned"]["frames"], fs.expected_frames(self.run_dir))
        self.assertEqual(data["engine"], "apple-vision")

    def test_one_text_in_many_places_is_one_hit_numbered_by_first_appearance(
        self,
    ) -> None:
        self.plant_badge()
        texts = {
            "s-000500.png": "Mail ops@example.com now",
            "s-001000.png": "Mail ops@example.com now",
            "s-001500.png": "Mail ops@example.com now",
            "badge.png": "ops@example.com",
            "f-000000.png": "see https://demo.example.org/x",
        }
        self.assertEqual(self.scan(texts), 1)
        hits = self.leaks()["hits"]
        self.assertEqual([h["id"] for h in hits], ["L01", "L02"])
        self.assertEqual([h["kind"] for h in hits], ["url", "email"])
        self.assertEqual(hits[0]["text"], "https://demo.example.org/x")
        email = hits[1]
        self.assertEqual(email["text"], "ops@example.com")
        self.assertEqual(
            [w["image"] for w in email["where"]],
            [
                "scan/s-000500.png",
                "scan/s-001000.png",
                "scan/s-001500.png",
                "comp:assets/images/badge.png",
            ],
        )
        self.assertEqual([w["time"] for w in email["where"]], [0.5, 1.0, 1.5, None])
        self.assertEqual(len(email["text_sha256"]), 64)

    def test_every_hit_gets_a_crop_and_its_box_stays_inside_the_image(self) -> None:
        self.plant_badge()
        self.assertEqual(
            self.scan(
                {"s-000500.png": "ops@example.com", "badge.png": "ops@example.com"}
            ),
            1,
        )
        (hit,) = self.leaks()["hits"]
        crop = self.review_dir / hit["crop"]
        self.assertTrue(crop.is_file() and crop.stat().st_size > 0, hit["crop"])
        for where in hit["where"]:
            x, y, w, h = where["box"]
            width, height = (
                (720, 120) if where["image"].startswith("comp:") else (640, 360)
            )
            self.assertTrue(x >= 0 and y >= 0 and w > 0 and h > 0)
            self.assertTrue(x + w <= width and y + h <= height, where)

    def test_the_box_narrows_to_the_matched_span_of_the_line(self) -> None:
        self.assertEqual(self.scan({"s-000500.png": "xx ops@example.com xx"}), 1)
        (hit,) = self.leaks()["hits"]
        x, _, w, _ = hit["where"][0]["box"]
        self.assertGreater(x, 100)  # not the line's left edge
        self.assertLess(w, 200)  # the one word, not the whole line

    def test_stdout_names_a_hit_by_excerpt_never_by_its_text(self) -> None:
        texts = {"s-000500.png": f"mail {EMAIL} now"}
        out = io.StringIO()
        with (
            mock.patch.object(fs, "run_ocr", self.fake_ocr(texts)),
            contextlib.redirect_stdout(out),
        ):
            self.assertEqual(fs.scan(self.run_dir, "16:9", []), 1)
        self.assertNotIn(EMAIL, out.getvalue())
        self.assertIn("op\u2026om (15 chars)", out.getvalue())

    def test_a_scan_that_reads_no_text_anywhere_fails_closed(self) -> None:
        """CR-02: Vision answering with zero lines for every image is not clean."""
        (self.review_dir / "leaks.json").write_text("{}")
        self.assertEqual(self.scan({}, title=False), 2)
        self.assertFalse((self.review_dir / "leaks.json").exists())

    def test_a_misread_token_on_a_doubted_line_is_still_a_hit(self) -> None:
        """WR-06: sk-...k/mnop1234567 is 12 characters short of the exact pattern."""
        misread = "key sk-abcdefghijk/mnop1234567 here"
        self.assertEqual(self.scan({"s-000500.png": misread}), 0)  # sure line
        self.confidence = 0.3
        self.assertEqual(self.scan({"s-000500.png": misread}), 1)
        (hit,) = self.leaks()["hits"]
        self.assertEqual(
            (hit["kind"], hit["text"]), ("token", "sk-abcdefghijk/mnop1234567")
        )
        self.assertTrue(hit["where"][0]["low_confidence"])
        self.assertEqual(
            self.scan({"s-000500.png": "plain internationalization 20260101"}), 0
        )

    def test_scan_fails_closed_when_ocr_fails(self) -> None:
        """A broken recognizer raises, the scan exits 2, an old leaks.json is gone."""
        (self.review_dir / "leaks.json").write_text("{}")
        frame = self.review_dir / "frames" / "f-000000.png"
        with mock.patch.object(fs, "OCR_JS", Path("/nonexistent/ocr.js")):
            with self.assertRaises(fs.ScanError):
                fs.run_ocr([frame])
            code = int(quiet(fs.scan, self.run_dir, "16:9", []))
        self.assertEqual(code, 2)
        self.assertFalse((self.review_dir / "leaks.json").exists())

    def test_a_scan_error_after_a_good_scan_removes_it(self) -> None:
        self.assertEqual(self.scan({}), 0)
        self.assertTrue((self.review_dir / "leaks.json").is_file())
        with mock.patch.object(fs, "run_ocr", side_effect=fs.ScanError("boom")):
            code = int(quiet(fs.scan, self.run_dir, "16:9", []))
        self.assertEqual(code, 2)
        self.assertFalse((self.review_dir / "leaks.json").exists())

    def test_missing_input_exits_three(self) -> None:
        with tempfile.TemporaryDirectory() as empty:
            self.assertEqual(int(quiet(fs.scan, Path(empty), "16:9", [])), 3)
        (self.review_dir / "frames" / "f-000000.png").unlink()
        self.assertEqual(self.scan({}), 3)
        self.assertFalse((self.review_dir / "leaks.json").exists())

    def test_review_frames_older_than_the_encode_exit_three(self) -> None:
        later = time.time() + 5
        web = self.run_dir / "encode" / "web.mp4"
        os.utime(web, (later, later))
        self.assertEqual(self.scan({}), 3)


EMAIL = "ops@example.com"
TOKEN = "ghp_Ab2Cd3Ef4Gh5Jk6Mn7Pq8Rs9TvWx2Yz3KmNp"
NAME = "Kenny"


class DecideTests(unittest.TestCase):
    """decide: a hand-built leaks.json, web.mp4 and run.json; no OCR, no ffmpeg."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.run_dir = Path(self.tmp.name)
        (self.run_dir / "encode").mkdir()
        (self.run_dir / "review").mkdir()
        self.web = self.run_dir / "encode" / "web.mp4"
        self.web.write_bytes(b"encode")
        self.sha = fs.review.sha256_file(self.web)
        self.write_run_json([])
        self.write_leaks(self.sha)

    def write_run_json(self, records: list[dict[str, Any]]) -> None:
        fs.manifest.write_doc(
            self.run_dir,
            {
                "schema_version": fs.manifest.SCHEMA_VERSION,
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

    def write_leaks(self, sha: str) -> None:
        hits = [
            ("L01", "email", EMAIL),
            ("L02", "token", TOKEN),
            ("L03", "personal", NAME),
        ]
        (self.run_dir / "review" / "leaks.json").write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "engine": "apple-vision",
                    "shape": "16:9",
                    "encode_sha256": sha,
                    "scan_fps": 2,
                    "scanned": {"frames": [], "assets": {}},
                    "hits": [
                        {
                            "id": i,
                            "kind": k,
                            "text": t,
                            "text_sha256": fs.sha256_text(t),
                            "where": [],
                            "crop": f"leaks/{i}.png",
                        }
                        for i, k, t in hits
                    ],
                }
            )
        )

    def decide(self, *args: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = fs.main(["decide", "--run", str(self.run_dir), *args])
            except SystemExit as exc:  # argparse usage errors
                code = int(str(exc.code))
        return code, out.getvalue(), err.getvalue()

    def records(self) -> list[dict[str, Any]]:
        doc = json.loads((self.run_dir / "run.json").read_text())
        records: list[dict[str, Any]] = doc["leaks"]
        return records

    def test_one_record_per_hit_with_the_excerpt_rule_and_the_text_hash(self) -> None:
        code, out, err = self.decide(
            "--hit", "L01", "--hit", "L02", "--hit", "L03", "--choice", "accept"
        )
        self.assertEqual(code, 0, err)
        self.assertEqual(len(out.splitlines()), 3)
        by_hit = {r["hit"]: r for r in self.records()}
        self.assertEqual(by_hit["L01"]["excerpt"], "op\u2026om (15 chars)")
        self.assertEqual(by_hit["L03"]["excerpt"], "personal (5 chars)")
        self.assertEqual(by_hit["L02"]["text_sha256"], fs.sha256_text(TOKEN))
        for rec in by_hit.values():
            self.assertEqual(rec["shape"], "16:9")
            self.assertEqual(rec["encode_sha256"], self.sha)
            self.assertEqual(rec["choice"], "accept")
            self.assertRegex(rec["decided"], r"^\d{4}-\d{2}-\d{2}$")

    def test_run_json_and_stdout_never_hold_the_full_text(self) -> None:
        code, out, _ = self.decide(
            "--hit", "L01", "--hit", "L02", "--hit", "L03", "--choice", "mask"
        )
        self.assertEqual(code, 0)
        text = (self.run_dir / "run.json").read_text()
        for secret in (EMAIL, TOKEN, NAME):
            self.assertNotIn(secret, text)
            self.assertNotIn(secret, out)

    def test_deciding_again_replaces_and_an_earlier_encode_stays(self) -> None:
        self.assertEqual(self.decide("--hit", "L01", "--choice", "mask")[0], 0)
        self.assertEqual(self.decide("--hit", "L01", "--choice", "accept")[0], 0)
        self.assertEqual([r["choice"] for r in self.records()], ["accept"])
        old = {**self.records()[0], "encode_sha256": "1" * 64, "choice": "recapture"}
        self.write_run_json([old, *self.records()])
        self.assertEqual(self.decide("--hit", "L01", "--choice", "mask")[0], 0)
        self.assertEqual(
            sorted((r["encode_sha256"], r["choice"]) for r in self.records()),
            sorted([(self.sha, "mask"), ("1" * 64, "recapture")]),
        )

    def test_a_repeated_hit_id_is_one_record(self) -> None:
        code = self.decide("--hit", "L01", "--hit", "L01", "--choice", "accept")[0]
        self.assertEqual(code, 0)
        self.assertEqual(len(self.records()), 1)

    def test_no_leaks_json_exits_three(self) -> None:
        (self.run_dir / "review" / "leaks.json").unlink()
        self.assertEqual(self.decide("--hit", "L01", "--choice", "accept")[0], 3)
        self.assertEqual(self.records(), [])

    def test_no_run_json_exits_three(self) -> None:
        (self.run_dir / "run.json").unlink()
        self.assertEqual(self.decide("--hit", "L01", "--choice", "accept")[0], 3)

    def test_a_scan_of_another_encode_is_refused(self) -> None:
        self.write_leaks("2" * 64)
        code, _, err = self.decide("--hit", "L01", "--choice", "accept")
        self.assertEqual(code, 1)
        self.assertIn("scan again", err)
        self.assertEqual(self.records(), [])

    def test_an_unknown_hit_is_refused_and_nothing_is_written(self) -> None:
        code, _, err = self.decide("--hit", "L01", "--hit", "L09", "--choice", "accept")
        self.assertEqual(code, 1)
        self.assertIn("L09", err)
        self.assertEqual(self.records(), [])

    def test_an_unknown_choice_is_a_usage_error(self) -> None:
        self.assertEqual(self.decide("--hit", "L01", "--choice", "maybe")[0], 2)
        self.assertEqual(self.records(), [])

    def test_an_invalid_run_json_is_refused_not_a_crash(self) -> None:
        (self.run_dir / "run.json").write_text("{nope")
        self.assertEqual(self.decide("--hit", "L01", "--choice", "accept")[0], 1)


if __name__ == "__main__":
    unittest.main()
