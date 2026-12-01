"""Tests for vm_compose.py: alignment, overlays, zoom and the rendered pixels.

The fast tests need nothing but ffmpeg (they build synthetic footage and logs). The
render tests need the maintainer data dir (HyperFrames, Chrome) and skip with the reason
when it is not ready; they render synthetic footage, so no VM, recorder or display is
involved, and they read the rendered frames pixel by pixel.
"""

import contextlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import ModuleType
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import footage_fixture as fx  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
SKILL = REPO / "skills" / "brag-plus"
SCRIPTS = SKILL / "scripts"
DATA = Path(
    os.environ.get(
        "BRAG_PLUS_DATA", Path.home() / ".claude/plugins/data/brag-plus-inline"
    )
)
INTRO = 2.0
CANVAS = {"16:9": (1920, 1080), "9:16": (1080, 1920), "1:1": (1080, 1080)}
COMP = {"16:9": "comp", "9:16": "comp-9x16", "1:1": "comp-1x1"}


def load_script(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        f"{name}_under_test", SCRIPTS / f"{name}.py"
    )
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


vm = load_script("vm_compose")
timing = load_script("timing")
shots = vm.shots


def run_cli(*argv: str) -> tuple[int, str]:
    """vm_compose.main with its stderr captured: (exit code, stderr text)."""
    err = io.StringIO()
    with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
        code = int(vm.main(list(argv)))
    return code, err.getvalue()


def read(path: Path) -> Any:  # noqa: ANN401 - any JSON document
    return json.loads(path.read_text(encoding="utf-8"))


UNIT: dict[str, Any] = {
    "first_frame_wall": 1000.0,
    "head": 0.5,
    "tail": 1.0,
    "trim_in": 1.0,
    "trim_out": 6.0,
    "scale": 2,
    "offset": [10, 20],
    "width": 2560,
    "height": 1440,
}


def at(trim_time: float, **fields: Any) -> dict[str, Any]:  # noqa: ANN401
    """A logged event trim_time seconds after first_frame_wall."""
    return {"wall": UNIT["first_frame_wall"] + trim_time, **fields}


class Mapping(unittest.TestCase):
    def test_trim_in_maps_to_intro_plus_head(self) -> None:
        when, x, y = vm.map_event(UNIT, at(UNIT["trim_in"]), 2.5)
        self.assertAlmostEqual(when, 2.5 + 0.5, places=6)
        self.assertIsNone(x)
        self.assertIsNone(y)

    def test_guest_origin_maps_to_minus_offset(self) -> None:
        _, x, y = vm.map_event(UNIT, at(3.0, x=0, y=0), 2.5)
        self.assertEqual((x, y), (-10, -20))
        _, x, y = vm.map_event(UNIT, at(3.0, x=100, y=50), 2.5)
        self.assertEqual((x, y), (190, 80))


class Keycaps(unittest.TestCase):
    def press(
        self, name: str, flags: int, labels: dict[str, str] | None = None
    ) -> str | None:
        event = at(3.0, ev="key_down", key=1, name=name, flags=flags)
        text = vm.keycap_text(event, labels or {})
        return str(text) if text is not None else None

    def test_command_s(self) -> None:
        self.assertEqual(self.press("s", 0x100000), "⌘S")

    def test_modifier_order_is_control_option_shift_command(self) -> None:
        flags = 0x40000 | 0x80000 | 0x20000 | 0x100000
        self.assertEqual(self.press("period", flags), "⌃⌥⇧⌘.")

    def test_fn_shows_fn(self) -> None:
        self.assertEqual(self.press("left", 0x800000), "fn ←")

    def test_bare_listed_keys_show_a_glyph_and_letters_do_not(self) -> None:
        for name in ("return", "escape", "tab", "left", "space", "delete"):
            self.assertTrue(self.press(name, 0), name)
        self.assertIsNone(self.press("a", 0))
        self.assertIsNone(self.press("period", 0))

    def test_unknown_flag_bit_stops_the_build_naming_the_event(self) -> None:
        with self.assertRaises(shots.Stop) as caught:
            self.press("s", 0x1)
        self.assertEqual(caught.exception.code, 1)
        self.assertIn("key_down 's'", str(caught.exception))
        self.assertIn("0x1", str(caught.exception))
        with self.assertRaises(shots.Stop):
            self.press("s", 0x100000 | 0x10000)  # caps lock is not a drawn modifier

    def test_label_replaces_the_text(self) -> None:
        self.assertEqual(self.press("s", 0x100000, {"cmd+s": "Save"}), "Save")
        self.assertEqual(self.press("s", 0x100000, {"cmd+o": "Open"}), "⌘S")

    def test_one_pill_at_a_time_and_none_outside_the_window(self) -> None:
        events = [
            at(0.0, ev="key_down", name="k", flags=0x100000),  # before trim_in (1.0)
            at(3.0, ev="key_down", name="s", flags=0x100000),
            at(3.5, ev="key_down", name="p", flags=0x100000),
            at(7.5, ev="key_down", name="q", flags=0x100000),  # after trim_out (6.0)
            at(4.5, ev="type", text="secret"),
            at(4.6, ev="key_down", name="a", flags=0),
        ]
        pills = vm.keycaps(UNIT, events, {}, 2.5, 20.0)
        self.assertEqual([p["text"] for p in pills], ["⌘S", "⌘P"])
        first, second = pills
        self.assertAlmostEqual(first["end"], second["start"], places=6)  # replaced
        self.assertAlmostEqual(second["end"] - second["start"], 1.2, places=6)


class Cursor(unittest.TestCase):
    def test_before_trim_in_collapses_equal_times_keep_the_last_and_late_ones_drop(
        self,
    ) -> None:
        events = [
            at(0.2, ev="move", x=1, y=1),
            at(0.8, ev="move", x=5, y=5),  # last at or before trim_in (1.0)
            at(1.0, ev="move", x=6, y=6),
            at(2.0, ev="move", x=10, y=10),
            at(2.0, ev="drag", x=11, y=11),  # same time: the last one stays
            at(3.0, ev="up", x=20, y=20),
            at(6.5, ev="move", x=99, y=99),  # after trim_out (6.0)
        ]
        samples = vm.cursor_samples(UNIT, events, 2.5)
        self.assertEqual(len(samples), 3)
        self.assertAlmostEqual(samples[0][0], 3.0, places=6)  # intro + head
        self.assertEqual(samples[0][1:], (2 * 6 - 10, 2 * 6 - 20))
        self.assertEqual(samples[1][1:], (2 * 11 - 10, 2 * 11 - 20))
        self.assertEqual(samples[2][1:], (2 * 20 - 10, 2 * 20 - 20))

    def test_no_pointer_events_means_no_cursor_layer(self) -> None:
        keys = [at(2.0, ev="key_down", name="s", flags=0x100000)]
        self.assertEqual(vm.cursor_samples(UNIT, keys, 2.5), [])
        late = [at(7.5, ev="move", x=1, y=1)]
        self.assertEqual(vm.cursor_samples(UNIT, late, 2.5), [])

    def test_position_is_held_before_the_first_sample_and_linear_between(self) -> None:
        samples = [(3.0, 0.0, 0.0), (5.0, 100.0, 50.0)]
        self.assertEqual(vm.cursor_at(samples, 1.0), (0.0, 0.0))
        self.assertEqual(vm.cursor_at(samples, 4.0), (50.0, 25.0))
        self.assertEqual(vm.cursor_at(samples, 9.0), (100.0, 50.0))


class Zoom(unittest.TestCase):
    windows = {
        "a": (10.0, 14.0),
        "b": (13.0, 16.0),
        "c": (20.0, 21.5),
        "d": (30.0, None),
    }
    canvas = (1920, 1080)

    def zoom(self, beats: dict[str, Any]) -> list[dict[str, Any]]:
        cfg = {k: {"zoom": 1, **v} for k, v in beats.items()}
        return list(vm.zoom_segments(UNIT, cfg, self.windows, self.canvas))

    def test_scale_three_is_capped_at_the_native_pixel_ceiling(self) -> None:
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            [segment] = self.zoom({"a": {"zoom": 3, "focus": [0.4, 0.4, 0.2, 0.2]}})
        self.assertAlmostEqual(segment["scale"], 2560 / 1920)
        self.assertTrue(segment["capped"])
        self.assertIn("capped", err.getvalue())

    def test_focus_at_the_right_edge_clamps_so_no_edge_shows(self) -> None:
        [segment] = self.zoom({"a": {"zoom": 1.25, "focus": [0.9, 0.4, 0.1, 0.2]}})
        self.assertEqual(
            segment["x"], 1920 * (1 - 1.25)
        )  # the right edge of the footage
        self.assertLessEqual(segment["y"], 0)
        self.assertGreaterEqual(segment["y"], 1080 * (1 - 1.25))
        [left] = self.zoom({"a": {"zoom": 1.25, "focus": [0.0, 0.0, 0.1, 0.1]}})
        self.assertEqual((left["x"], left["y"]), (0, 0))

    def test_zoom_one_means_no_segment(self) -> None:
        self.assertEqual(
            self.zoom({"a": {"zoom": 1, "focus": [0.4, 0.4, 0.2, 0.2]}}), []
        )

    def test_overlapping_segments_fail(self) -> None:
        both = {"zoom": 1.2, "focus": [0.4, 0.4, 0.2, 0.2]}
        with self.assertRaises(shots.Stop) as caught:
            self.zoom({"a": both, "b": both})
        self.assertIn("overlap", str(caught.exception))

    def test_a_segment_under_two_tweens_long_fails(self) -> None:
        with self.assertRaises(shots.Stop) as caught:
            self.zoom({"c": {"zoom": 1.2, "focus": [0.4, 0.4, 0.2, 0.2]}})  # 1.5 s
        self.assertIn("shorter", str(caught.exception))

    def test_a_beat_without_beat_end_or_log_entry_fails(self) -> None:
        both = {"zoom": 1.2, "focus": [0.4, 0.4, 0.2, 0.2]}
        for name, why in (("d", "beat_end"), ("missing", "beats.jsonl")):
            with self.assertRaises(shots.Stop) as caught:
                self.zoom({name: both})
            self.assertIn(why, str(caught.exception))


class RunCase(unittest.TestCase):
    """A run folder built from the synthetic fixture, copied fresh for each test."""

    base: Path
    _tmp: tempfile.TemporaryDirectory[str]

    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory()
        cls.base = Path(cls._tmp.name) / "base"
        cls.base.mkdir()
        fx.make_footage(cls.base)

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()

    def setUp(self) -> None:
        self._dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._dir.cleanup)
        self.run_dir = Path(self._dir.name) / "run"
        shutil.copytree(self.base, self.run_dir)

    def anchors(self, **changes: Any) -> dict[str, Any]:  # noqa: ANN401
        doc: dict[str, Any] = read(self.run_dir / "vm" / "anchors.json")
        doc.update(changes)
        (self.run_dir / "vm" / "anchors.json").write_text(
            json.dumps(doc), encoding="utf-8"
        )
        return doc

    def cue(self, cue_id: str, anchor: str, offset: float) -> None:
        doc = read(self.run_dir / "vm" / "anchors.json")
        doc["cues"][cue_id] = {"anchor": anchor, "offset": offset}
        self.anchors(cues=doc["cues"])

    def align(self) -> tuple[int, str]:
        return run_cli("align", "--run", str(self.run_dir), "--intro", str(INTRO))


class Align(RunCase):
    def test_align_writes_the_phase_2_schema_footage_led(self) -> None:
        self.assertEqual(self.align(), (0, ""))
        doc = read(self.run_dir / "timing.json")
        cues = read(self.run_dir / "cues.json")["cues"]
        durations = {
            c["id"]: c["duration"]
            for c in read(self.run_dir / "voice" / "durations.json")["cues"]
        }
        words = {c["id"]: read(timing.words_path(self.run_dir, c["id"])) for c in cues}
        wanted = timing.place_cues(cues, durations, words, INTRO, 9.0)
        self.assertEqual(set(doc), set(wanted))
        self.assertEqual(set(doc["cues"][0]), set(wanted["cues"][0]))
        self.assertEqual(set(doc["scenes"][0]), set(wanted["scenes"][0]))
        self.assertEqual(set(doc["drift"]), set(wanted["drift"]))
        self.assertEqual(
            set(doc["drift"]["per_scene"][0]), set(wanted["drift"]["per_scene"][0])
        )
        self.assertEqual(doc["video_end"], 9.0)  # intro 2.0 + 7.0 s of footage
        self.assertEqual(
            [c["start"] for c in doc["cues"]], [3.5, 6.0]
        )  # beat open + 0.2, key_down 1 + 0.1
        self.assertEqual(
            [(s["start"], s["end"]) for s in doc["scenes"]], [(2.0, 5.7), (5.7, 9.0)]
        )

    def test_timing_py_vtt_and_lanes_read_it_unchanged(self) -> None:
        self.assertEqual(self.align()[0], 0)
        for argv in (["vtt"], ["lanes", "--bed", "0.3", "--duck", "0.1"]):
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(
                    timing.main([*argv[:1], "--run", str(self.run_dir), *argv[1:]]), 0
                )

    def test_missing_beat_fails_naming_it(self) -> None:
        self.cue("C1", "beat:ghost", 0.2)
        code, err = self.align()
        self.assertEqual(code, 1)
        self.assertIn("beat:ghost", err)

    def test_nth_event_beyond_the_window_fails_naming_the_count(self) -> None:
        self.cue("C1", "down:3", 0.0)
        code, err = self.align()
        self.assertEqual(code, 1)
        self.assertIn("down:3", err)
        self.assertIn("only 1 down", err)

    def test_a_cue_missing_from_anchors_fails(self) -> None:
        doc = read(self.run_dir / "vm" / "anchors.json")
        del doc["cues"]["C2"]
        self.anchors(cues=doc["cues"])
        code, err = self.align()
        self.assertEqual(code, 2)
        self.assertIn("C2", err)

    def test_first_cue_before_intro_plus_lead_fails(self) -> None:
        self.cue("C1", "start", 0.1)
        code, err = self.align()
        self.assertEqual(code, 1)
        self.assertIn("C1", err)
        self.assertIn("offset", err)

    def test_two_cues_too_close_fail_with_the_fix_order(self) -> None:
        self.cue("C2", "beat:open", 1.9)  # starts 0.2 s after C1 ends (3.5 + 1.5 = 5.0)
        code, err = self.align()
        self.assertEqual(code, 1)
        self.assertIn("C2", err)
        self.assertIn("fix order", err)
        self.assertIn("never retimed", err)

    def test_last_cue_ending_too_near_the_footage_end_fails(self) -> None:
        self.cue("C2", "start", 5.3)  # starts 7.3, ends 8.7: 0.3 s before 9.0
        code, err = self.align()
        self.assertEqual(code, 1)
        self.assertIn("C2", err)
        self.assertIn("need 0.5", err)

    def test_last_cue_inside_the_bed_fade_out_fails_here_not_in_lanes(self) -> None:
        self.cue(
            "C2", "start", 4.6
        )  # ends 8.0: past the 0.5 s margin but 1.0 s before the end
        code, err = self.align()
        self.assertEqual(code, 1)
        self.assertIn("music bed fades out", err)

    def test_invalid_anchors_exit_two(self) -> None:
        for change, why in (
            ({"surprise": 1}, "unknown key"),
            (
                {
                    "cues": {
                        "C1": {"anchor": "start", "offset": -3},
                        "C2": {"anchor": "key_down:1", "offset": 0.1},
                    }
                },
                "before 0",
            ),
            ({"beats": {"open": {"focus": [0.8, 0.8, 0.5, 0.5]}}}, "inside 0 to 1"),
            ({"beats": {"open": {"zoom": 1.5}}}, "needs a focus"),
            ({"keycaps": {"labels": {"cmd+s": "<b>x</b>"}}}, "text must match"),
            ({"keycaps": {"labels": {"hyper+s": "Save"}}}, "not a chord"),
            ({"keycaps": {"position": "left"}}, "top or bottom"),
        ):
            with self.subTest(why):
                doc = read(self.base / "vm" / "anchors.json")
                doc.update(change)
                (self.run_dir / "vm" / "anchors.json").write_text(
                    json.dumps(doc), encoding="utf-8"
                )
                code, err = self.align()
                self.assertEqual(code, 2, err)
                self.assertIn(why, err)

    def test_missing_inputs_exit_three(self) -> None:
        (self.run_dir / "vm" / "anchors.json").unlink()
        self.assertEqual(self.align()[0], 3)

    def test_a_changed_log_is_refused(self) -> None:
        log = self.run_dir / "vm" / "takes" / "01" / "input.jsonl"
        log.write_text(
            log.read_text(encoding="utf-8") + json.dumps(fx.move(2.0, 1, 1)) + "\n",
            encoding="utf-8",
        )
        code, err = self.align()
        self.assertEqual(code, 1)
        self.assertIn("sha256", err)


class Compose(RunCase):
    def compose(self, shape: str = "16:9") -> tuple[int, str]:
        return run_cli("compose", "--run", str(self.run_dir), "--shape", shape)

    def aligned(self) -> None:
        self.assertEqual(self.align()[0], 0)

    def test_compose_writes_scenes_assets_and_the_layout(self) -> None:
        self.aligned()
        self.assertEqual(self.compose(), (0, ""))
        comp = self.run_dir / "comp"
        for name in ("scene-s1", "scene-s2"):
            text = (comp / "compositions" / f"{name}.html").read_text(encoding="utf-8")
            self.assertIn("Generated by vm_compose.py", text)
            self.assertIn("data-media-start", text)
        self.assertTrue((comp / "assets" / "footage" / "footage.mp4").is_file())
        self.assertTrue((comp / "assets" / "footage" / "cursor.svg").is_file())
        layout = read(comp / "vm-layout.json")
        s1, s2 = layout["scenes"]
        self.assertEqual((s1["media_start"], s2["media_start"]), (0.0, 3.7))
        self.assertEqual([k["text"] for k in s2["keycaps"]], ["Save", "⇧⌘."])
        self.assertEqual(s1["keycaps"], [])
        self.assertEqual(len(s2["zoom"]), 1)
        self.assertGreater(s1["cursor_samples"], 2)

    def test_typed_text_never_becomes_a_pill_and_labels_are_escaped(self) -> None:
        self.aligned()
        self.assertEqual(self.compose()[0], 0)
        html = "".join(
            p.read_text(encoding="utf-8")
            for p in (self.run_dir / "comp" / "compositions").glob("scene-*.html")
        )
        self.assertNotIn("hello", html)  # the fixture types "hello"
        self.assertNotIn(">A<", html)  # a bare letter key_down
        self.assertNotIn("⌘K", html)  # before trim_in
        self.assertNotIn("⌘Q", html)  # after trim_out

    def test_an_unknown_key_flag_in_the_log_stops_the_build(self) -> None:
        events = [*fx.default_events(), fx.key_down(5.2, "s", 0x100000 | 0x1)]
        fx.make_footage(self.run_dir, events=events)
        self.aligned()
        code, err = self.compose()
        self.assertEqual(code, 1)
        self.assertIn("unknown flag bits 0x1", err)
        self.assertFalse(
            (self.run_dir / "comp" / "compositions").exists()
        )  # nothing written

    def test_a_changed_footage_file_is_refused(self) -> None:
        self.aligned()
        with (self.run_dir / "vm" / "footage.mp4").open("ab") as handle:
            handle.write(b"x")
        code, err = self.compose()
        self.assertEqual(code, 1)
        self.assertIn("normalize again", err)

    def test_a_zoom_crossing_a_scene_boundary_is_refused(self) -> None:
        beats = [
            {**b, "wall": fx.FFW + 3.1}
            if (b["ev"], b["name"]) == ("beat", "save")
            else b
            for b in fx.default_beats()
        ]
        fx.make_footage(
            self.run_dir, beats=beats
        )  # scene S2 starts 5.7; beat save at 5.6
        self.aligned()
        code, err = self.compose()
        self.assertEqual(code, 1)
        self.assertIn("crosses a boundary", err)

    def test_a_short_or_overlapping_zoom_is_refused(self) -> None:
        short = [
            {**b, "wall": fx.FFW + 4.5}
            if (b["ev"], b["name"]) == ("beat_end", "save")
            else b
            for b in fx.default_beats()
        ]
        fx.make_footage(self.run_dir, beats=short)
        self.aligned()
        code, err = self.compose()
        self.assertEqual(code, 1)
        self.assertIn("shorter", err)

    def test_zoom_is_not_drawn_in_the_vertical_shapes(self) -> None:
        self.aligned()
        code, err = self.compose("9:16")
        self.assertEqual(code, 0)
        self.assertIn("zoom is not drawn in 9:16", err)
        layout = read(self.run_dir / "comp-9x16" / "vm-layout.json")
        self.assertEqual(layout["zoom_ignored"], ["save"])
        self.assertTrue(all(s["zoom"] == [] for s in layout["scenes"]))

    def test_a_tiny_focus_rectangle_falls_back_to_the_context_panel_alone(self) -> None:
        anchors = fx.default_anchors()
        anchors["beats"]["save"] = {
            "focus": [0.6, 0.45, 0.2, 0.2]
        }  # 512 source px, panel is 768
        fx.make_footage(self.run_dir, anchors=anchors)
        self.aligned()
        self.assertEqual(self.compose("9:16")[0], 0)
        s1, s2 = read(self.run_dir / "comp-9x16" / "vm-layout.json")["scenes"]
        self.assertFalse(s1["focus_fallback"])
        self.assertTrue(s2["focus_fallback"])
        self.assertEqual([p["role"] for p in s1["panels"]], ["context", "focus"])
        self.assertEqual([p["role"] for p in s2["panels"]], ["context"])

    def test_no_centre_crop_to_nine_sixteenths_is_ever_built(self) -> None:
        text = (SCRIPTS / "vm_compose.py").read_text(encoding="utf-8")
        self.assertNotIn("crop=", text)


# ---- rendered pixels ---------------------------------------------------------------


def render_ready() -> str | None:
    """None when the maintainer data dir can render, else the reason to skip."""
    if shutil.which("ffmpeg") is None or shutil.which("jq") is None:
        return "ffmpeg and jq are needed"
    if not (DATA / "hf" / "node_modules" / ".bin" / "hyperframes").is_file():
        return f"HyperFrames is not installed in {DATA}"
    done = subprocess.run(
        [
            "bash",
            str(SCRIPTS / "preflight.sh"),
            "--data",
            str(DATA),
            "--skill",
            str(SKILL),
            "--mode",
            "mockup",
            "--voice",
            "kokoro",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if done.stdout.splitlines()[-1:] != ["summary\tmissing=0"]:
        return "preflight reports missing tools"
    return None


SKIP = render_ready()

INTRO_HTML = """<template>
  <style>
    #root { position: absolute; inset: 0; background: #e6e6ec; }
    #intro-bar { position: absolute; left: 700px; top: 20px; width: 200px;
                 height: 20px; background: #c0c0cc; }
  </style>
  <div id="root" data-composition-id="intro" data-width="%d" data-height="%d">
    <div id="intro-bar"></div>
  </div>
  <script>
    const tl = gsap.timeline({ paused: true });
    tl.fromTo("#intro-bar", { x: 0 }, { x: 40, duration: 1, ease: "none" }, 0);
    window.__timelines["intro"] = tl;
  </script>
</template>
"""


def hf(*args: str) -> "subprocess.CompletedProcess[str]":
    return subprocess.run(
        ["bash", str(SCRIPTS / "hf.sh"), "--data", str(DATA), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def py_script(name: str, *args: str) -> "subprocess.CompletedProcess[str]":
    return subprocess.run(
        [sys.executable, "-I", str(SCRIPTS / name), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def gray_frames(video: Path, numbers: list[int]) -> list[bytes]:
    """Raw 8-bit gray canvas frames by frame number (exact, not time-seeked)."""
    pick = "+".join(f"eq(n\\,{n})" for n in sorted(numbers))
    out = subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            str(video),
            "-vf",
            f"select={pick}",
            "-fps_mode",
            "passthrough",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "gray",
            "-",
        ],
        capture_output=True,
        check=True,
    ).stdout
    size = len(out) // len(numbers)
    return [out[i * size : (i + 1) * size] for i in range(len(numbers))]


def frame_number(seconds: float) -> int:
    return round(seconds * 30)


def dark_pixels(
    frame: bytes, width: int, box: tuple[int, int, int, int], below: int = 50
) -> list[tuple[int, int]]:
    left, top, bw, bh = box
    height = len(frame) // width
    return [
        (x, y)
        for y in range(max(0, top), min(height, top + bh))
        for x in range(max(0, left), min(width, left + bw))
        if frame[y * width + x] < below
    ]


def cursor_tip(
    frame: bytes, width: int, expect: tuple[float, float], below: int = 50
) -> tuple[int, int] | None:
    """The arrow's tip: the dark pixel nearest the top left of a box at the point."""
    found = dark_pixels(
        frame, width, (round(expect[0]) - 8, round(expect[1]) - 8, 40, 56), below
    )
    return min(found, key=lambda p: (p[0] + p[1], p[0])) if found else None


def marker_centre(
    frame: bytes, width: int, expect: tuple[float, float], reach: int
) -> tuple[float, float] | None:
    found = dark_pixels(
        frame,
        width,
        (round(expect[0]) - reach, round(expect[1]) - reach, 2 * reach, 2 * reach),
    )
    if not found:
        return None
    return sum(p[0] for p in found) / len(found), sum(p[1] for p in found) / len(found)


def footage_px(
    footage: dict[str, Any], guest: tuple[float, float]
) -> tuple[float, float]:
    _, x, y = vm.map_event(
        footage,
        {"wall": footage["first_frame_wall"], "x": guest[0], "y": guest[1]},
        INTRO,
    )
    return float(x), float(y)


def ocr_lines(png: Path) -> list[dict[str, Any]]:
    out = subprocess.run(
        ["osascript", "-l", "JavaScript", str(SCRIPTS / "ocr.js"), str(png)],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return list(json.loads(out)[0]["lines"])


class Built:
    """One shape built from the fixture: compose, scaffold, gates, draft render."""

    def __init__(
        self,
        shape: str,
        root: Path,
        anchors: dict[str, Any] | None = None,
        end: float | None = None,
    ) -> None:
        self.shape = shape
        self.run = root / f"run-{shape.replace(':', 'x')}"
        self.run.mkdir()
        self.footage = fx.make_footage(self.run, anchors=anchors)
        self.canvas = CANVAS[shape]
        self.comp = self.run / COMP[shape]
        self.master = self.run / "master.mp4"
        assert run_cli("align", "--run", str(self.run), "--intro", str(INTRO))[0] == 0
        (self.comp / "compositions").mkdir(parents=True, exist_ok=True)
        (self.comp / "compositions" / "intro.html").write_text(
            INTRO_HTML % self.canvas, encoding="utf-8"
        )
        code, err = run_cli("compose", "--run", str(self.run), "--shape", shape)
        assert code == 0, err
        self.layout = read(self.comp / "vm-layout.json")
        done = py_script(
            "scaffold.py",
            "--skill",
            str(SKILL),
            "--data",
            str(DATA),
            "--run",
            str(self.run),
            "--no-music",
            "--shape",
            shape,
        )
        assert done.returncode == 0, done.stderr
        done = py_script(
            "shape_guard.py", "comp", "--run", str(self.run), "--shape", shape
        )
        assert done.returncode == 0, done.stderr
        done = hf("check", "--json", str(self.comp))
        (self.run / "check.json").write_text(done.stdout, encoding="utf-8")
        report = json.loads(done.stdout)
        assert report["ok"] is True and report["lint"]["errorCount"] == 0, report[
            "lint"
        ]
        assert report["browserSkipped"] is False
        done = py_script(
            "shape_guard.py",
            "layout",
            "--shape",
            shape,
            "--check-json",
            str(self.run / "check.json"),
        )
        assert done.returncode == 0, done.stderr
        extra = ["--end", str(end)] if end else []
        done = hf(
            "render",
            "--quiet",
            "--fps",
            "30",
            "--quality",
            "draft",
            "--video-frame-format",
            "png",
            *extra,
            "-o",
            str(self.master),
            str(self.comp),
        )
        assert done.returncode == 0, done.stdout[-400:] + done.stderr[-400:]

    def frames(self, *seconds: float) -> list[bytes]:
        return gray_frames(self.master, [frame_number(s) for s in seconds])

    def png(self, seconds: float, name: str) -> Path:
        out = self.run / f"{name}.png"
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-y",
                "-i",
                str(self.master),
                "-vf",
                f"select=eq(n\\,{frame_number(seconds)})",
                "-frames:v",
                "1",
                str(out),
            ],
            check=True,
        )
        return out


@unittest.skipIf(SKIP, SKIP or "")
class Tracer16x9(unittest.TestCase):
    """The tracer: synthetic footage and logs to a rendered 16:9 video, in pixels."""

    built: Built
    _tmp: tempfile.TemporaryDirectory[str]
    measured: dict[str, Any] = {}

    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory()
        cls.built = Built("16:9", Path(cls._tmp.name))

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()
        print(
            f"\nvm_compose tracer measured: {json.dumps(cls.measured, sort_keys=True)}",
            file=sys.stderr,
        )

    def test_cursor_sits_on_the_mapped_pointer_at_two_pauses(self) -> None:
        k = 1920 / self.built.footage["width"]
        for label, guest, when in (("A", fx.PAUSE_A, 3.0), ("B", fx.PAUSE_B, 5.0)):
            fpx = footage_px(self.built.footage, guest)
            expect = (fpx[0] * k, fpx[1] * k)
            [frame] = self.built.frames(when)
            tip = cursor_tip(frame, 1920, expect)
            self.assertIsNotNone(tip, f"no cursor near pause {label}")
            assert tip is not None
            off = (tip[0] - expect[0], tip[1] - expect[1])
            self.measured[f"cursor_{label}_offset_px"] = [
                round(off[0], 1),
                round(off[1], 1),
            ]
            self.assertLessEqual(
                max(abs(off[0]), abs(off[1])), 6, f"pause {label}: {off}"
            )

    def test_no_cursor_before_the_footage_starts(self) -> None:
        k = 1920 / self.built.footage["width"]
        fpx = footage_px(self.built.footage, fx.PAUSE_A)
        [frame] = self.built.frames(1.0)  # the intro
        near = (round(fpx[0] * k) - 8, round(fpx[1] * k) - 8, 40, 56)
        self.assertEqual(dark_pixels(frame, 1920, near), [])

    def test_the_keycap_pill_reads_save_above_the_caption_band(self) -> None:
        png = self.built.png(6.2, "keycap")  # cmd+s pressed at 5.9, replaced at 6.5
        lines = [ln for ln in ocr_lines(png) if "Save" in ln["text"]]
        self.assertTrue(lines, "Vision did not read Save")
        x, y, w, h = lines[0]["box"]
        self.measured["keycap_box"] = [x, y, w, h]
        self.assertLess(y + h, 0.8 * 1080)  # above the bottom 20 percent
        self.assertTrue(
            756 <= y + h / 2 <= 840 and abs(x + w / 2 - 960) < 200, lines[0]
        )

    def test_the_save_zoom_shows_the_marker_at_the_clamped_scaled_position(
        self,
    ) -> None:
        s2 = self.built.layout["scenes"][1]
        [zoom] = s2["zoom"]
        hold = s2["hold_at"]
        focus = fx.SAVE_FOCUS
        scale = 1.25
        cx, cy = (focus[0] + focus[2] / 2) * 1920, (focus[1] + focus[3] / 2) * 1080
        zx = min(
            max(960 - scale * cx, 1920 * (1 - scale)), 0
        )  # the reference clamp, written again here
        zy = min(max(540 - scale * cy, 1080 * (1 - scale)), 0)
        self.assertAlmostEqual(zoom["x"], zx, places=2)
        self.assertAlmostEqual(zoom["y"], zy, places=2)
        mx, my, mw, mh = fx.MARKER
        k = 1920 / self.built.footage["width"]
        expect = (zx + scale * (mx + mw / 2) * k, zy + scale * (my + mh / 2) * k)
        [frame] = self.built.frames(hold)
        found = marker_centre(frame, 1920, expect, 90)
        self.assertIsNotNone(found, "no marker near the expected position")
        assert found is not None
        off = (found[0] - expect[0], found[1] - expect[1])
        self.measured["zoom_marker_offset_px"] = [round(off[0], 1), round(off[1], 1)]
        self.assertLessEqual(
            max(abs(off[0]), abs(off[1])), 6, f"zoomed marker off by {off}"
        )
        [flat] = self.built.frames(
            4.0
        )  # before the zoom: the marker is at its fitted place
        plain = marker_centre(flat, 1920, ((mx + mw / 2) * k, (my + mh / 2) * k), 90)
        assert plain is not None
        self.assertGreater(abs(plain[0] - found[0]) + abs(plain[1] - found[1]), 100)

    def test_no_jump_across_the_scene_boundary(self) -> None:
        scenes = self.built.layout["scenes"]
        boundary = frame_number(scenes[1]["start"])
        before, after = gray_frames(self.built.master, [boundary - 1, boundary])
        far = [frame_number(t) for t in (3.0, 4.0, 8.0)]
        own = max(mad(*gray_frames(self.built.master, [n, n + 1])) for n in far)
        jump = mad(before, after)
        self.measured["boundary_mad"] = round(jump, 4)
        self.measured["frame_to_frame_mad"] = round(own, 4)
        self.assertLessEqual(jump, 2 * own, f"boundary difference {jump} against {own}")


def mad(a: bytes, b: bytes) -> float:
    return sum(abs(x - y) for x, y in zip(a, b, strict=True)) / len(a)


@unittest.skipIf(SKIP, SKIP or "")
class Vertical(unittest.TestCase):
    """9:16 and 1:1: whole frame plus focus, cursor in both, a tiny focus falls back."""

    _tmp: tempfile.TemporaryDirectory[str]
    tall: Built
    square: Built
    measured: dict[str, Any] = {}

    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory()
        root = Path(cls._tmp.name)
        cls.tall = Built("9:16", root)
        cls.square = Built("1:1", root)

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()
        print(
            f"\nvm_compose vertical: {json.dumps(cls.measured, sort_keys=True)}",
            file=sys.stderr,
        )

    def expect_tip(
        self, built: Built, panel: dict[str, Any], guest: tuple[float, float]
    ) -> tuple[float, float]:
        """Canvas point of a guest point: panel origin, wrapper view, then the fit."""
        px, py = footage_px(built.footage, guest)
        view, box = panel["view"], panel["box"]
        return (
            box[0] + view["x"] + view["scale"] * panel["fit"] * px,
            box[1] + view["y"] + view["scale"] * panel["fit"] * py,
        )

    def test_9x16_cursor_in_both_panels_and_nothing_cropped(self) -> None:
        built = self.tall
        s1 = built.layout["scenes"][0]
        self.assertEqual([p["role"] for p in s1["panels"]], ["context", "focus"])
        [frame] = built.frames(3.0)  # pause A, the opening focus view
        for panel in s1["panels"]:
            expect = self.expect_tip(built, panel, fx.PAUSE_A)
            tip = cursor_tip(frame, 1080, expect, 70)
            self.assertIsNotNone(tip, f"no cursor in the {panel['role']} panel")
            assert tip is not None
            off = (tip[0] - expect[0], tip[1] - expect[1])
            self.measured[f"9x16_{panel['role']}_cursor_offset_px"] = [
                round(off[0], 1),
                round(off[1], 1),
            ]
            self.assertLessEqual(
                max(abs(off[0]), abs(off[1])), 6, f"{panel['role']}: {off}"
            )
        context = s1["panels"][0]
        self.assertAlmostEqual(
            context["box"][2] / built.footage["width"], context["fit"], places=5
        )
        # the context panel holds the whole frame: the marker sits at its fitted place
        mx, my, mw, mh = fx.MARKER
        fit = context["fit"]
        at_marker = (
            context["box"][0] + (mx + mw / 2) * fit,
            context["box"][1] + (my + mh / 2) * fit,
        )
        self.assertIsNotNone(marker_centre(frame, 1080, at_marker, 14))

    def test_9x16_focus_panel_shows_the_marker_at_the_expected_scale(self) -> None:
        built = self.tall
        s2 = built.layout["scenes"][1]
        focus = s2["panels"][-1]
        view = shots.pan(
            built.footage["width"],
            built.footage["height"],
            tuple(focus["box"]),
            fx.SAVE_FOCUS,
        )
        mx, my, mw, mh = fx.MARKER
        box = focus["box"]
        expect = (
            box[0] + view["x"] + view["scale"] * (mx + mw / 2),
            box[1] + view["y"] + view["scale"] * (my + mh / 2),
        )
        [frame] = built.frames(7.0)  # the pan to the save focus ended at 6.6
        found = marker_centre(frame, 1080, expect, 60)
        self.assertIsNotNone(found)
        assert found is not None
        off = (found[0] - expect[0], found[1] - expect[1])
        self.measured["9x16_focus_marker_offset_px"] = [
            round(off[0], 1),
            round(off[1], 1),
        ]
        self.assertLessEqual(max(abs(off[0]), abs(off[1])), 6, f"{off}")
        self.assertLess(view["scale"], 1.0000001)  # never upscaled past source pixels

    def test_9x16_keycap_sits_in_the_safe_band(self) -> None:
        png = self.tall.png(6.2, "tall-keycap")
        lines = [ln for ln in ocr_lines(png) if "Save" in ln["text"]]
        self.assertTrue(lines)
        x, y, w, h = lines[0]["box"]
        self.assertTrue(
            120 <= x and x + w <= 888 and 288 <= y and y + h <= 1248, lines[0]
        )

    def test_1x1_has_one_focus_panel_and_the_cursor_follows(self) -> None:
        built = self.square
        s1 = built.layout["scenes"][0]
        self.assertEqual([p["role"] for p in s1["panels"]], ["focus"])
        [frame] = built.frames(3.0)
        panel = s1["panels"][0]
        expect = self.expect_tip(built, panel, fx.PAUSE_A)
        tip = cursor_tip(frame, 1080, expect, 70)
        self.assertIsNotNone(tip)
        assert tip is not None
        off = (tip[0] - expect[0], tip[1] - expect[1])
        self.measured["1x1_cursor_offset_px"] = [round(off[0], 1), round(off[1], 1)]
        self.assertLessEqual(max(abs(off[0]), abs(off[1])), 6, f"{off}")

    def test_a_tiny_focus_rectangle_renders_the_context_panel_alone(self) -> None:
        anchors = fx.default_anchors()
        anchors["beats"]["save"] = {"focus": [0.6, 0.45, 0.2, 0.2]}
        anchors["keycaps"]["position"] = (
            "top"  # keep the pill out of the empty focus area
        )
        with tempfile.TemporaryDirectory() as tmp:
            built = Built("9:16", Path(tmp), anchors=anchors, end=7.5)
            s2 = built.layout["scenes"][1]
            self.assertTrue(s2["focus_fallback"])
            self.assertEqual([p["role"] for p in s2["panels"]], ["context"])
            [frame] = built.frames(7.0)
            focus_area = {
                frame[y * 1080 + x]
                for y in range(760, 1230, 6)
                for x in range(130, 880, 6)
            }
            self.assertEqual(
                len(focus_area), 1, "the focus area holds more than the backdrop"
            )
            box = s2["panels"][0]["box"]
            context = {
                frame[y * 1080 + x]
                for y in range(box[1] + 4, box[1] + box[3] - 4, 3)
                for x in range(box[0] + 4, box[0] + box[2] - 4, 3)
            }
            self.assertGreater(len(context), 3, "the context panel is empty")


if __name__ == "__main__":
    unittest.main()
