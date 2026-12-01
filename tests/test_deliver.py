"""Tests for deliver.py; the real review gate runs as a subprocess from a temp skill."""

import contextlib
import hashlib
import html.parser
import importlib.util
import io
import json
import os
import shutil
import tempfile
import time
import unittest
from pathlib import Path
from types import ModuleType

SKILL_SRC = Path(__file__).resolve().parent.parent / "skills" / "brag-plus"
MUSIC = "music/happy-beats-business-moves-vol-12-by-ende-dot-app.mp3"
SFX = "sfx/kenney-interface-sounds/drop_001.ogg"
TIMING = {
    "cues": [{"id": "C1", "start": 0.5, "end": 1.5}],
    "scenes": [{"id": "S1", "start": 0.0, "end": 2.0}],
}
STUB_ENCODE = "import sys\nsys.exit(0)\n"  # stands in for `encode.py verify`


def load_module() -> ModuleType:
    script = SKILL_SRC / "scripts" / "deliver.py"
    spec = importlib.util.spec_from_file_location("deliver_under_test", script)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {script}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


dl = load_module()


def load_manifest() -> ModuleType:
    script = SKILL_SRC / "scripts" / "manifest.py"
    spec = importlib.util.spec_from_file_location("manifest_for_deliver_tests", script)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {script}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


manifest = load_manifest()


def load_review() -> ModuleType:
    script = SKILL_SRC / "scripts" / "review.py"
    spec = importlib.util.spec_from_file_location("review_for_deliver_tests", script)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {script}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rev = load_review()


def scan_frames(run_dir: Path) -> list[str]:
    """The frame names a complete scan of this run's encode covers."""
    script = SKILL_SRC / "scripts" / "frame_scan.py"
    spec = importlib.util.spec_from_file_location(
        "frame_scan_for_deliver_tests", script
    )
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {script}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    names: list[str] = module.expected_frames(run_dir)
    return names


class Snippet(html.parser.HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.tags: list[tuple[str, dict[str, str | None]]] = []
        self.caption = ""
        self.in_caption = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.tags.append((tag, dict(attrs)))
        self.in_caption = self.in_caption or tag == "figcaption"

    def handle_endtag(self, tag: str) -> None:
        self.in_caption = self.in_caption and tag != "figcaption"

    def handle_data(self, data: str) -> None:
        if self.in_caption:
            self.caption += data

    def only(self, tag: str) -> dict[str, str | None]:
        found = [a for t, a in self.tags if t == tag]
        assert len(found) == 1, (tag, found)
        return found[0]


def parse(path: Path) -> Snippet:
    parser = Snippet()
    parser.feed(path.read_text(encoding="utf-8"))
    return parser


def snapshot(folder: Path) -> dict[str, str]:
    return {
        str(p.relative_to(folder)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(folder.rglob("*"))
        if p.is_file()
    }


class DeliverTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.skill = root / "skill"
        (self.skill / "scripts").mkdir(parents=True)
        (self.skill / "assets").mkdir()
        shutil.copy(SKILL_SRC / "scripts" / "review.py", self.skill / "scripts")
        shutil.copy(SKILL_SRC / "scripts" / "cues.py", self.skill / "scripts")
        shutil.copy(SKILL_SRC / "scripts" / "frame_scan.py", self.skill / "scripts")
        shutil.copy(SKILL_SRC / "scripts" / "shapes.py", self.skill / "scripts")
        shutil.copy(SKILL_SRC / "scripts" / "manifest.py", self.skill / "scripts")
        (self.skill / "scripts" / "encode.py").write_text(STUB_ENCODE)
        for name in ("embed.template.html", "manifest.json"):
            shutil.copy(SKILL_SRC / "assets" / name, self.skill / "assets")
        self.run_dir = root / "run"
        review = self.run_dir / "review"
        (review / "frames").mkdir(parents=True)
        (self.run_dir / "encode").mkdir()
        self.web = self.run_dir / "encode" / "web.mp4"
        self.web.write_bytes(b"web mp4 bytes")
        self.webp = self.run_dir / "encode" / "poster.webp"
        self.webp.write_bytes(b"webp")
        self.jpg = self.run_dir / "encode" / "poster.jpg"
        self.jpg.write_bytes(b"jpg")
        self.vtt = self.run_dir / "captions.vtt"
        self.vtt.write_text("WEBVTT\n\n00:00:00.500 --> 00:00:01.500\nDrag. Done.\n")
        self.timing = self.run_dir / "timing.json"
        self.timing.write_text(json.dumps(TIMING))
        self.encode_json = self.run_dir / "encode" / "encode.json"
        encode = {
            "duration": 4.0,
            "poster_at": 3.5,
            "sha256": dl.sha256_file(self.web),
            "poster_webp_sha256": dl.sha256_file(self.webp),
            "poster_jpg_sha256": dl.sha256_file(self.jpg),
            "loudness": {"integrated_lufs": -16.4, "true_peak_dbtp": -2.8},
        }
        self.encode_json.write_text(json.dumps(encode))
        self.names = rev.required_names(TIMING, encode)
        for name in self.names:
            where = review if name.startswith("sheet") else review / "frames"
            (where / name).write_bytes(b"png")
        (review / "required.txt").write_text("".join(f"{n}\n" for n in self.names))
        (review / "blank.json").write_text(
            json.dumps(
                {
                    "frames": {
                        n: {"range": 200, "blank": False}
                        for n in self.names
                        if n.startswith("f-")
                    }
                }
            )
        )
        self.good = (
            f"encode_sha256: {encode['sha256']}\n"
            + "".join(f"viewed: {n}\n" for n in self.names)
            + "dialogs: ok\nleaks: ok\nblank: ok\nstory: ok\nverdict: PASS\n"
        )
        self.review_txt = review / "review.txt"
        self.review_txt.write_text(self.good)
        leaks = review / "leaks.json"
        leaks.write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "engine": "apple-vision",
                    "shape": "16:9",
                    "encode_sha256": encode["sha256"],
                    "scan_fps": 2,
                    "scanned": {"frames": scan_frames(self.run_dir), "assets": {}},
                    "hits": [],
                }
            )
        )
        now = time.time()
        os.utime(leaks, (now - 20, now - 20))
        os.utime(self.timing, (now - 40, now - 40))
        os.utime(self.web, (now - 30, now - 30))
        os.utime(review / "required.txt", (now - 20, now - 20))
        os.utime(review / "blank.json", (now - 20, now - 20))
        os.utime(self.review_txt, (now - 10, now - 10))
        self.compose(music=MUSIC, sfx=[SFX])
        self.sfx = self.run_dir / "sfx.json"
        self.sfx.write_text(json.dumps([{"file": SFX, "at": 1.0, "volume": 0.4}]))
        self.deliver_dir = self.run_dir / "deliver"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def compose(self, music: str | None, sfx: list[str]) -> None:
        """A comp/index.html that plays exactly this audio, as scaffold.py writes it."""
        clips = [("bed", music)] if music else []
        clips += [(f"sfx-{i}", f) for i, f in enumerate(sfx, start=1)]
        body = "".join(
            f'<audio id="{i}" class="clip" data-src="x" src="assets/{f}"></audio>\n'
            for i, f in clips
        )
        (self.run_dir / "comp").mkdir(exist_ok=True)
        (self.run_dir / "comp" / "index.html").write_text(
            '<script src="assets/vendor/gsap.min.js"></script>\n' + body
        )

    def deliver(self, *extra: str, name: str = "demo") -> tuple[int, str, str]:
        argv = ["--skill", str(self.skill), "--run", str(self.run_dir)]
        argv += ["--name", name, *extra]
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = int(dl.main(argv))
            except SystemExit as exc:
                code = int(exc.code) if isinstance(exc.code, int) else 1
        return code, out.getvalue().strip(), err.getvalue()

    def full(self, name: str = "demo") -> tuple[int, str, str]:
        return self.deliver("--music", MUSIC, "--sfx", str(self.sfx), name=name)

    def test_passing_gate_delivers_the_six_files(self) -> None:
        code, base, err = self.full()
        self.assertEqual((code, base, err), (0, "demo", ""))
        names = sorted(p.name for p in self.deliver_dir.iterdir())
        self.assertEqual(
            names,
            sorted(f"demo{s}" for s in dl.SUFFIXES),
        )
        reviewed = self.good.splitlines()[0].split(": ")[1]
        self.assertEqual(dl.sha256_file(self.deliver_dir / "demo.mp4"), reviewed)
        meta = json.loads((self.deliver_dir / "demo.json").read_text())
        self.assertEqual(set(meta["files"]), set(names) - {"demo.json"})
        for name, record in meta["files"].items():
            path = self.deliver_dir / name
            self.assertEqual(record["sha256"], dl.sha256_file(path))
            self.assertEqual(record["bytes"], path.stat().st_size)
        self.assertEqual(meta["loudness"]["integrated_lufs"], -16.4)
        self.assertEqual(meta["music"], MUSIC)
        self.assertEqual(len(meta["credits"]), 2)
        self.assertEqual(meta["review_sha256"], dl.sha256_file(self.review_txt))

    def refusals(self) -> list[tuple[str, str]]:
        sha_line = self.good.splitlines()[0]
        return [
            ("verdict FAIL", self.good.replace("PASS", "FAIL")),
            ("another sha", self.good.replace(sha_line, "encode_sha256: " + "0" * 64)),
            (
                "a viewed line missing",
                self.good.replace(f"viewed: {self.names[1]}\n", ""),
            ),
            ("leaks issue", self.good.replace("leaks: ok", "leaks: issue")),
        ]

    def test_refusing_gate_leaves_deliver_unchanged(self) -> None:
        self.assertEqual(self.full()[0], 0)  # something to compare against
        before = snapshot(self.deliver_dir)
        for label, text in self.refusals():
            self.review_txt.write_text(text)
            os.utime(self.review_txt, (time.time(), time.time()))
            code, _, err = self.full()
            self.assertEqual(code, 1, label)
            self.assertIn("review gate", err, label)
            self.assertEqual(snapshot(self.deliver_dir), before, label)
        self.review_txt.unlink()
        self.assertEqual(self.full()[0], 1)
        self.assertEqual(snapshot(self.deliver_dir), before)

    def test_refusal_does_not_even_create_deliver(self) -> None:
        self.review_txt.write_text(self.good.replace("PASS", "FAIL"))
        os.utime(self.review_txt, (time.time(), time.time()))
        self.assertEqual(self.full()[0], 1)
        self.assertFalse(self.deliver_dir.exists())

    def test_stale_review_refuses(self) -> None:
        now = time.time()
        os.utime(self.web, (now + 5, now + 5))  # the encode is newer than the review
        self.assertEqual(self.full()[0], 1)
        self.assertFalse(self.deliver_dir.exists())

    def test_revisions_never_overwrite(self) -> None:
        self.assertEqual(self.full()[1], "demo")
        first = snapshot(self.deliver_dir)
        code, base, _ = self.full()
        self.assertEqual((code, base), (0, "demo.r2"))
        self.assertEqual(
            {k: v for k, v in snapshot(self.deliver_dir).items() if k in first}, first
        )
        self.assertTrue((self.deliver_dir / "demo.r2.embed.html").is_file())
        code, base, _ = self.full()
        self.assertEqual((code, base), (0, "demo.r3"))
        self.assertEqual(
            {k: v for k, v in snapshot(self.deliver_dir).items() if k in first}, first
        )

    def test_snippet_structure(self) -> None:
        self.full()
        snippet = parse(self.deliver_dir / "demo.embed.html")
        video = snippet.only("video")
        self.assertEqual(video["poster"], "demo.poster.webp")
        for attr in ("controls", "playsinline"):
            self.assertIn(attr, video)
        self.assertEqual(video["preload"], "metadata")
        self.assertNotIn("autoplay", video)
        source = snippet.only("source")
        self.assertEqual((source["src"], source["type"]), ("demo.mp4", "video/mp4"))
        track = snippet.only("track")
        self.assertIn("default", track)
        self.assertEqual(
            (track["kind"], track["srclang"], track["label"], track["src"]),
            ("captions", "en", "English", "demo.vtt"),
        )
        raw = (self.deliver_dir / "demo.embed.html").read_text()
        self.assertNotIn("autoplay", raw.lower())
        self.assertIn("demo.poster.jpg", raw)  # the fallback comment
        self.assertIn("crossorigin", raw)

    def test_credit_is_verbatim_and_escaped(self) -> None:
        self.full()
        records = {
            a["path"]: a["attribution"]
            for a in json.loads((SKILL_SRC / "assets" / "manifest.json").read_text())[
                "assets"
            ]
        }
        snippet = parse(self.deliver_dir / "demo.embed.html")
        self.assertEqual(snippet.caption, records[MUSIC] + " " + records[SFX])
        raw = (self.deliver_dir / "demo.embed.html").read_text()
        self.assertIn("Happy Beats &amp; Business Moves", raw)
        self.assertIn("&quot;Happy Beats", raw)
        self.assertNotIn("Beats & Business", raw)

    def test_no_music_no_sfx_has_no_credit(self) -> None:
        self.compose(music=None, sfx=[])
        code, base, _ = self.deliver("--no-music")
        self.assertEqual((code, base), (0, "demo"))
        self.assertEqual(
            parse(self.deliver_dir / "demo.embed.html").caption.strip(), ""
        )
        meta = json.loads((self.deliver_dir / "demo.json").read_text())
        self.assertEqual((meta["credits"], meta["music"]), ([], None))

    def test_unknown_music_fails_cleanly_before_writing(self) -> None:
        self.compose(music="music/not-in-the-manifest.mp3", sfx=[])
        code, _, err = self.deliver("--music", "music/not-in-the-manifest.mp3")
        self.assertEqual(code, 1)
        self.assertIn("not a music asset", err)
        self.assertFalse(self.deliver_dir.exists())

    def test_name_cannot_break_out_of_the_snippet_comment(self) -> None:
        for bad in ("a--b", "x y", "../up", "-lead", 'q"uote'):
            code, _, _ = self.deliver("--no-music", name=bad)
            self.assertEqual(code, 2, bad)
        self.assertFalse(self.deliver_dir.exists())

    def refuses_without_writing(self, fragment: str, *flags: str) -> None:
        code, _, err = self.deliver(*(flags or ("--no-music",)))
        self.assertEqual(code, 1)
        self.assertIn(fragment, err)
        self.assertFalse(self.deliver_dir.exists())

    # CR-01 reproductions: delivery used to ship these without a word.

    def test_mp4_that_encode_py_would_refuse_is_not_shipped(self) -> None:
        """A hand-made web.mp4 skips the loudness, tag and byte checks unless re-run."""
        shutil.copy(SKILL_SRC / "scripts" / "encode.py", self.skill / "scripts")
        self.refuses_without_writing("encode.py verify refused the MP4")

    def test_missing_encode_json_is_not_shipped(self) -> None:
        self.encode_json.unlink()
        self.refuses_without_writing("review gate")

    def test_replaced_mp4_is_not_shipped(self) -> None:
        self.web.write_bytes(b"swapped after encode.py ran")
        os.utime(self.web, (time.time() - 30, time.time() - 30))
        self.refuses_without_writing("review gate")

    def test_replaced_poster_is_not_shipped(self) -> None:
        self.jpg.write_bytes(b"another jpg")
        self.refuses_without_writing("poster.jpg differs")

    def test_stale_captions_are_not_shipped(self) -> None:
        now = time.time()
        os.utime(self.timing, (now, now))
        os.utime(self.web, (now + 1, now + 1))  # keep the encode newer than timing
        os.utime(self.review_txt, (now + 2, now + 2))
        os.utime(self.run_dir / "review" / "required.txt", (now + 1, now + 1))
        os.utime(self.run_dir / "review" / "blank.json", (now + 1, now + 1))
        os.utime(self.run_dir / "review" / "leaks.json", (now + 1, now + 1))
        os.utime(self.vtt, (now - 5, now - 5))
        self.refuses_without_writing("captions.vtt is older than timing.json")

    def test_caption_url_is_not_shipped(self) -> None:
        self.vtt.write_text(
            "WEBVTT\n\n00:00:00.500 --> 00:00:01.500\nVisit tidy.app now\n"
        )
        self.refuses_without_writing("captions.vtt holds a domain name")

    # WR-02: the credit follows what was composed, whatever the flags say.

    def test_no_music_flag_on_a_video_with_the_bed_is_refused(self) -> None:
        self.refuses_without_writing("composition plays music", "--no-music")

    def test_another_track_flag_is_refused(self) -> None:
        other = "music/happy-beats-business-moves-vol-1-by-ende-dot-app.mp3"
        self.refuses_without_writing("composition plays music", "--music", other)

    def test_missing_or_extra_sfx_is_refused(self) -> None:
        self.refuses_without_writing("sound effects", "--music", MUSIC)
        self.compose(music=MUSIC, sfx=[])
        self.refuses_without_writing(
            "sound effects", "--music", MUSIC, "--sfx", str(self.sfx)
        )

    def test_credit_and_music_field_come_from_the_composition(self) -> None:
        self.assertEqual(self.full()[0], 0)
        meta = json.loads((self.deliver_dir / "demo.json").read_text())
        self.assertEqual(meta["music"], MUSIC)
        self.assertEqual(len(meta["credits"]), 2)

    def test_missing_composition_is_refused(self) -> None:
        (self.run_dir / "comp" / "index.html").unlink()
        self.refuses_without_writing("cannot build the credits", "--no-music")

    def test_caption_ip_and_host_port_are_not_shipped(self) -> None:
        for text in (
            "Our server is at 10.0.0.5",
            "Open localhost:3000",
            "tidy\uff0eapp",
        ):
            with self.subTest(text):
                self.vtt.write_text(
                    f"WEBVTT\n\n00:00:00.500 --> 00:00:01.500\n{text}\n"
                )
                self.refuses_without_writing("captions.vtt holds")

    def test_missing_poster_exits_3(self) -> None:
        (self.run_dir / "encode" / "poster.webp").unlink()
        self.assertEqual(self.deliver("--no-music")[0], 3)
        self.assertFalse(self.deliver_dir.exists())

    # ElevenLabs gate and credit (03-03)

    def eleven_run(
        self, commercial: str, ack: str | None, provider: str | None
    ) -> None:
        """voice/durations.json from `provider` and a run.json with that plan block."""
        voice = self.run_dir / "voice"
        voice.mkdir(exist_ok=True)
        doc: dict[str, object] = {"schema_version": 1, "cues": []}
        if provider:
            doc["provider"] = provider
        (voice / "durations.json").write_text(json.dumps(doc))
        manifest.write_doc(
            self.run_dir,
            {
                "schema_version": manifest.SCHEMA_VERSION,
                "slug": "tidy",
                "created": "2026-11-29",
                "interview": None,
                "resolved": None,
                "elevenlabs": {
                    "tier": "free",
                    "status": "free",
                    "commercial": commercial,
                    "commercial_ack": ack,
                    "chars_before": None,
                    "chars_after": None,
                },
                "series_clip": None,
                "wiring": None,
                "leaks": [],
                "stages": [],
            },
        )

    def test_unconfirmed_elevenlabs_voice_is_refused(self) -> None:
        for commercial in ("not_commercial", "unknown"):
            with self.subTest(commercial):
                self.eleven_run(commercial, None, "elevenlabs")
                self.refuses_without_writing("ElevenLabs", "--no-music")

    def test_elevenlabs_voice_without_run_json_is_refused(self) -> None:
        self.eleven_run("commercial", None, "elevenlabs")
        (self.run_dir / "run.json").unlink()
        self.refuses_without_writing("cannot confirm the ElevenLabs plan")

    def test_acknowledged_elevenlabs_voice_ships_with_the_credit_line(self) -> None:
        self.eleven_run("not_commercial", "non-commercial", "elevenlabs")
        code, base, err = self.full()
        self.assertEqual((code, err), (0, ""), base)
        meta = json.loads((self.deliver_dir / "demo.json").read_text())
        self.assertEqual(meta["credits"][-1], dl.ELEVEN_CREDIT)
        self.assertIn(
            dl.ELEVEN_CREDIT, parse(self.deliver_dir / "demo.embed.html").caption
        )
        self.assertEqual(len(meta["credits"]), 3)

    def test_commercial_elevenlabs_voice_ships_with_no_extra_line(self) -> None:
        self.eleven_run("commercial", None, "elevenlabs")
        self.assertEqual(self.full()[0], 0)
        meta = json.loads((self.deliver_dir / "demo.json").read_text())
        self.assertEqual(len(meta["credits"]), 2)

    def test_kokoro_runs_are_unchanged(self) -> None:
        for provider in (None, "kokoro"):
            with self.subTest(provider):
                self.eleven_run("not_commercial", None, provider)
                code, _, err = self.full(name=f"k-{provider}")
                self.assertEqual((code, err), (0, ""))
        no_run_json = self.run_dir / "run.json"
        no_run_json.unlink()
        self.assertEqual(self.full(name="k-none")[0], 0)  # no run.json at all


if __name__ == "__main__":
    unittest.main()
