"""Tests for shapes.py and shape_guard.py on hand-built runs (no render)."""

import contextlib
import hashlib
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path
from types import ModuleType
from typing import Any

SCRIPTS = Path(__file__).resolve().parent.parent / "skills" / "brag-plus" / "scripts"


def load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        f"{name}_under_test", SCRIPTS / f"{name}.py"
    )
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {name}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


shapes = load("shapes")
guard = load("shape_guard")

CUES: list[dict[str, Any]] = [
    {"id": "C1", "start": 0.5, "end": 2.0},
    {"id": "C2", "start": 3.0, "end": 5.0},
]
SCENES: list[dict[str, Any]] = [
    {"id": "S1", "composition": "scene-s1", "start": 2.5, "end": 4.0},
    {"id": "S2", "composition": "scene-s2", "start": 4.0, "end": 6.0},
]
VIDEO_END = 6.0


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def run_main(argv: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = guard.main(argv)
        except SystemExit as exc:  # argparse usage errors
            code = int(exc.code or 0)
    return code, out.getvalue(), err.getvalue()


def index_html(width: int, height: int, root_width: int | None = None) -> str:
    size = f'data-width="{width}" data-height="{height}"'
    hosts = "".join(
        f'<div id="{s["composition"]}" data-composition-id="{s["composition"]}" '
        f'data-composition-src="compositions/{s["composition"]}.html" '
        f'data-start="{s["start"]}" data-duration="{s["end"] - s["start"]}" '
        f"{size}></div>"
        for s in SCENES
    )
    clips = "".join(
        f'<audio id="vo-{c["id"].lower()}" class="clip" data-start="{c["start"]}" '
        f'data-duration="1.5" src="assets/vo/{c["id"]}.wav"></audio>'
        for c in CUES
    )
    root_size = f'data-width="{root_width or width}" data-height="{height}"'
    return (
        f'<html><body><div id="root" data-composition-id="main" data-start="0" '
        f'data-duration="{VIDEO_END}" {root_size}>'
        f'<div id="intro" data-composition-id="intro" '
        f'data-composition-src="compositions/intro.html" data-start="0" '
        f'data-duration="2.5" {size}></div>{hosts}{clips}</div></body></html>'
    )


class RunCase(unittest.TestCase):
    """A 9:16 run: voice/, durations.json, timing.json and a comp-9x16 folder."""

    shape = "9:16"

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.run_dir = Path(self.tmp.name)
        voice = self.run_dir / "voice"
        voice.mkdir()
        self.wavs = {c["id"]: b"RIFF" + c["id"].encode() * 8 for c in CUES}
        for cue_id, data in self.wavs.items():
            (voice / f"{cue_id}.wav").write_bytes(data)
        records = [
            {"id": i, "file": f"{i}.wav", "duration": 1.5, "sha256": sha(d)}
            for i, d in self.wavs.items()
        ]
        (voice / "durations.json").write_text(json.dumps({"cues": records}))
        (self.run_dir / "timing.json").write_text(
            json.dumps({"cues": CUES, "scenes": SCENES, "video_end": VIDEO_END})
        )
        self.comp = self.run_dir / shapes.get(self.shape)["comp"]
        (self.comp / "compositions").mkdir(parents=True)
        (self.comp / "assets" / "vo").mkdir(parents=True)
        for cue_id, data in self.wavs.items():
            (self.comp / "assets" / "vo" / f"{cue_id}.wav").write_bytes(data)
        for name in ("intro", "scene-s1", "scene-s2"):
            (self.comp / "compositions" / f"{name}.html").write_text(
                "<template></template>"
            )
        self.write_index(index_html(1080, 1920))

    def write_index(self, text: str) -> None:
        (self.comp / "index.html").write_text(text)

    def comp_check(self) -> tuple[int, str, str]:
        return run_main(["comp", "--run", str(self.run_dir), "--shape", self.shape])


class CompTests(RunCase):
    def test_comp_passes_on_a_good_run(self) -> None:
        code, out, err = self.comp_check()
        self.assertEqual((code, err), (0, ""))
        self.assertIn("9:16 comp ok (2 voice clips byte-identical)", out)

    def test_comp_fails_naming_the_clip_when_a_voice_byte_differs(self) -> None:
        clip = self.comp / "assets" / "vo" / "C1.wav"
        clip.write_bytes(clip.read_bytes() + b"\0")
        code, _, err = self.comp_check()
        self.assertEqual(code, 1)
        self.assertIn("shape_guard: 9:16: vo-c1:", err)
        self.assertIn("voice/C1.wav", err)

    def test_comp_fails_when_durations_json_names_other_bytes(self) -> None:
        path = self.run_dir / "voice" / "durations.json"
        doc = json.loads(path.read_text())
        doc["cues"][1]["sha256"] = sha(b"another take")
        path.write_text(json.dumps(doc))
        code, _, err = self.comp_check()
        self.assertEqual(code, 1)
        self.assertIn("vo-c2", err)
        self.assertIn("durations.json", err)

    def test_comp_fails_on_a_landscape_root(self) -> None:
        self.write_index(index_html(1080, 1920, root_width=1920))
        code, _, err = self.comp_check()
        self.assertEqual(code, 1)
        self.assertIn("shape_guard: 9:16: root:", err)
        self.assertIn("1080x1920", err)

    def test_comp_fails_on_a_landscape_scene_host(self) -> None:
        text = index_html(1080, 1920).replace(
            'id="scene-s2" data-composition-id="scene-s2" '
            'data-composition-src="compositions/scene-s2.html" data-start="4.0" '
            'data-duration="2.0" data-width="1080" data-height="1920"',
            'id="scene-s2" data-composition-id="scene-s2" '
            'data-composition-src="compositions/scene-s2.html" data-start="4.0" '
            'data-duration="2.0" data-width="1920" data-height="1080"',
        )
        self.assertIn('data-width="1920"', text)
        self.write_index(text)
        code, _, err = self.comp_check()
        self.assertEqual(code, 1)
        self.assertIn("scene-s2", err)

    def test_comp_fails_when_a_cue_has_no_voice_clip(self) -> None:
        text = index_html(1080, 1920)
        start = text.index('<audio id="vo-c2"')
        self.write_index(text[:start] + text[text.index("</audio>", start) + 8 :])
        code, _, err = self.comp_check()
        self.assertEqual(code, 1)
        self.assertIn("vo-c2", err)
        self.assertIn("no voice clip", err)

    def test_comp_fails_when_a_clip_start_differs_from_timing(self) -> None:
        self.write_index(
            index_html(1080, 1920).replace('data-start="3.0"', 'data-start="3.4"')
        )
        code, _, err = self.comp_check()
        self.assertEqual(code, 1)
        self.assertIn("vo-c2", err)
        self.assertIn("data-start", err)

    def test_comp_fails_when_the_root_duration_differs_from_video_end(self) -> None:
        self.write_index(
            index_html(1080, 1920).replace('data-duration="6.0"', 'data-duration="5.5"')
        )
        code, _, err = self.comp_check()
        self.assertEqual(code, 1)
        self.assertIn("video_end", err)

    def test_comp_fails_when_a_composition_src_leaves_the_comp_folder(self) -> None:
        outside = self.run_dir / "evil.html"
        outside.write_text("<template></template>")
        self.write_index(
            index_html(1080, 1920).replace("compositions/scene-s1.html", "../evil.html")
        )
        code, _, err = self.comp_check()
        self.assertEqual(code, 1)
        self.assertIn("scene-s1", err)
        self.assertIn("outside", err)

    def test_comp_fails_when_a_composition_src_is_a_symlink_out(self) -> None:
        outside = self.run_dir / "evil.html"
        outside.write_text("<template></template>")
        link = self.comp / "compositions" / "scene-s1.html"
        link.unlink()
        link.symlink_to(outside)
        code, _, err = self.comp_check()
        self.assertEqual(code, 1)
        self.assertIn("outside", err)

    def test_comp_reports_every_problem_not_just_the_first(self) -> None:
        clip = self.comp / "assets" / "vo" / "C1.wav"
        clip.write_bytes(b"changed")
        self.write_index(index_html(1080, 1920, root_width=1920))
        _, _, err = self.comp_check()
        self.assertIn("vo-c1", err)
        self.assertIn("root", err)

    def test_comp_missing_index_is_exit_3(self) -> None:
        (self.comp / "index.html").unlink()
        code, _, err = self.comp_check()
        self.assertEqual(code, 3)
        self.assertIn("index.html", err)

    def test_unknown_shape_is_a_usage_error(self) -> None:
        code, _, _ = run_main(["comp", "--run", str(self.run_dir), "--shape", "4:3"])
        self.assertEqual(code, 2)


class Square(RunCase):
    shape = "1:1"

    def test_square_run_passes_with_a_square_canvas(self) -> None:
        self.write_index(index_html(1080, 1080))
        code, out, err = self.comp_check()
        self.assertEqual((code, err), (0, ""))
        self.assertIn("1:1 comp ok", out)

    def test_square_run_refuses_a_portrait_canvas(self) -> None:
        code, _, err = self.comp_check()
        self.assertEqual(code, 1)
        self.assertIn("1080x1080", err)


class LayoutTests(unittest.TestCase):
    def check(self, doc: dict[str, Any] | None) -> tuple[int, str, str]:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "check.json"
        if doc is not None:
            path.write_text(json.dumps(doc))
        return run_main(["layout", "--shape", "9:16", "--check-json", str(path)])

    @staticmethod
    def doc(changes: dict[str, Any] | None = None) -> dict[str, Any]:
        base: dict[str, Any] = {
            "ok": True,
            "lint": {"errorCount": 0, "findings": []},
            "browserSkipped": False,
            "layout": {"findings": []},
        }
        base.update(changes or {})
        return base

    def test_clean_check_passes(self) -> None:
        self.assertEqual(self.check(self.doc())[0], 0)

    def test_safe_zone_warning_refuses_even_when_ok_is_true(self) -> None:
        finding = {
            "code": "outside_safe_zone",
            "severity": "warning",
            "selector": "#s2-hint",
            "message": "text sits under the reels caption bar",
        }
        code, _, err = self.check(self.doc({"layout": {"findings": [finding]}}))
        self.assertEqual(code, 1)
        self.assertIn("#s2-hint", err)
        self.assertIn("reels caption bar", err)

    def test_other_layout_warnings_do_not_refuse(self) -> None:
        other = {"code": "contrast_low", "severity": "warning"}
        self.assertEqual(self.check(self.doc({"layout": {"findings": [other]}}))[0], 0)

    def test_browser_skipped_refuses(self) -> None:
        code, _, err = self.check(self.doc({"browserSkipped": True}))
        self.assertEqual(code, 1)
        self.assertIn("browserSkipped", err)

    def test_lint_error_refuses(self) -> None:
        code, _, err = self.check(self.doc({"lint": {"errorCount": 1, "findings": []}}))
        self.assertEqual(code, 1)
        self.assertIn("lint", err)

    def test_not_ok_refuses(self) -> None:
        self.assertEqual(self.check(self.doc({"ok": False}))[0], 1)

    def test_missing_file_is_exit_3(self) -> None:
        self.assertEqual(self.check(None)[0], 3)


class ShapesTableTests(unittest.TestCase):
    def test_get_rejects_an_unknown_shape_naming_the_valid_ones(self) -> None:
        with self.assertRaises(ValueError) as caught:
            shapes.get("4:3")
        for name in ("16:9", "9:16", "1:1"):
            self.assertIn(name, str(caught.exception))

    def test_16x9_paths_are_phase_2_paths(self) -> None:
        run = Path("/r")
        self.assertEqual(
            shapes.paths(run, "16:9"),
            {
                "comp": run / "comp",
                "master": run / "render" / "master.mp4",
                "encode": run / "encode",
                "review": run / "review",
            },
        )

    def test_every_shape_has_every_entry_and_distinct_folders(self) -> None:
        run = Path("/r")
        seen: set[Path] = set()
        for name in shapes.CHOICES:
            row = shapes.get(name)
            for key in (
                "tag",
                "width",
                "height",
                "comp",
                "master",
                "encode",
                "review",
                "suffix",
            ):
                self.assertIn(key, row)
            folders = shapes.paths(run, name)
            self.assertEqual(set(folders), {"comp", "master", "encode", "review"})
            for path in folders.values():
                self.assertNotIn(path, seen)
                seen.add(path)

    def test_canvases(self) -> None:
        sizes = {
            n: (shapes.get(n)["width"], shapes.get(n)["height"]) for n in shapes.CHOICES
        }
        self.assertEqual(
            sizes, {"16:9": (1920, 1080), "9:16": (1080, 1920), "1:1": (1080, 1080)}
        )


if __name__ == "__main__":
    unittest.main()
