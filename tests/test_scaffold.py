"""Tests for scaffold.py (standard library only; needs ffprobe for the SFX case)."""

import contextlib
import hashlib
import importlib.util
import io
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parent.parent
SKILL = REPO / "skills" / "brag-plus"
SCRIPT = SKILL / "scripts" / "scaffold.py"
MUSIC = "music/happy-beats-business-moves-vol-12-by-ende-dot-app.mp3"
SFX = "sfx/kenney-interface-sounds/drop_001.ogg"
SFX2 = "sfx/kenney-interface-sounds/select_008.ogg"
GSAP_REL = Path(
    "hf/node_modules/hyperframes/dist/vendor/npm/gsap@3.14.2/dist/gsap.min.js"
)
LANE = {
    "version": 1,
    "lanes": [{"target": "volume", "points": [{"t": 0, "v": 0}, {"t": 2.5, "v": 0.3}]}],
}


def load_module() -> Any:  # noqa: ANN401 - the module's attributes are set by tests
    spec = importlib.util.spec_from_file_location("scaffold_under_test", SCRIPT)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {SCRIPT}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def composition(comp_id: str, key: str | None = None) -> str:
    return (
        f'<template><div id="root" data-composition-id="{comp_id}"></div>'
        f'<script>window.__timelines["{key or comp_id}"] = gsap.timeline();</script>'
        "</template>"
    )


def ffprobe_length(path: Path) -> float:
    out = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=nw=1:nk=1",
            str(path),
        ],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    return float(out)


class ScaffoldTests(unittest.TestCase):
    def setUp(self) -> None:
        self.module = load_module()
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        root = Path(self._tmp.name)
        self.run_dir = root / "run"
        self.data = root / "data"
        gsap = self.data / GSAP_REL
        gsap.parent.mkdir(parents=True)
        gsap.write_bytes(b"// fake gsap\n")
        self.module.GSAP_SHA256 = hashlib.sha256(gsap.read_bytes()).hexdigest()

        (self.run_dir / "voice").mkdir(parents=True)
        timing: dict[str, Any] = {
            "video_end": 12.0,
            "cues": [
                {"id": "C1", "start": 2.65},
                {"id": "C2", "start": 5.0},
                {"id": "C3", "start": 8.0},
            ],
            "scenes": [
                {"composition": "scene-s1", "start": 2.5, "end": 5.0},
                {"composition": "scene-s2", "start": 5.0, "end": 8.0},
                {"composition": "scene-s3", "start": 8.0, "end": 12.0},
            ],
        }
        (self.run_dir / "timing.json").write_text(json.dumps(timing))
        durations = {
            "cues": [{"id": c["id"], "duration": 1.23456} for c in timing["cues"]]
        }
        (self.run_dir / "voice" / "durations.json").write_text(json.dumps(durations))
        for cue in timing["cues"]:
            (self.run_dir / "voice" / f"{cue['id']}.wav").write_bytes(
                b"RIFF" + cue["id"].encode()
            )
        (self.run_dir / "bed-lane.json").write_text(json.dumps(LANE))
        comps = self.run_dir / "comp" / "compositions"
        comps.mkdir(parents=True)
        for comp_id in ("intro", "scene-s1", "scene-s2", "scene-s3"):
            (comps / f"{comp_id}.html").write_text(composition(comp_id))

    def scaffold(
        self,
        *extra: str,
        skill: Path = SKILL,
        sfx: list[dict[str, object]] | None = None,
    ) -> tuple[int, str]:
        args = [
            "--skill",
            str(skill),
            "--data",
            str(self.data),
            "--run",
            str(self.run_dir),
            *extra,
        ]
        if sfx is not None:
            sfx_path = self.run_dir / "sfx.json"
            sfx_path.write_text(json.dumps(sfx))
            args += ["--sfx", str(sfx_path)]
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            code = int(self.module.main(args))
        return code, err.getvalue()

    def index(self) -> str:
        return (self.run_dir / "comp" / "index.html").read_text(encoding="utf-8")

    def tampered_skill(self, rel: str) -> Path:
        skill = Path(self._tmp.name) / "skill"
        for name in ("manifest.json", "composition/index.skeleton.html", rel):
            dest = skill / "assets" / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(SKILL / "assets" / name, dest)
        (skill / "assets" / rel).write_bytes(b"not the bundled bytes")
        (skill / "scripts").mkdir()
        shutil.copyfile(SKILL / "scripts" / "cues.py", skill / "scripts" / "cues.py")
        return skill

    def test_root_hosts_and_voice_clips(self) -> None:
        code, err = self.scaffold("--no-music")
        self.assertEqual(code, 0, err)
        page = self.index()
        self.assertIn('data-composition-id="main"', page)
        self.assertRegex(page, r'data-start="0"\s+data-duration="12.0"')
        for comp_id, start, dur in (
            ("scene-s1", "2.5", "2.5"),
            ("scene-s2", "5.0", "3.0"),
            ("scene-s3", "8.0", "4.0"),
        ):
            self.assertRegex(
                page,
                rf'data-composition-src="compositions/{comp_id}.html" '
                rf'data-start="{start}" data-duration="{dur}"',
            )
        self.assertEqual(len(re.findall(r'id="vo-c\d"', page)), 3)
        # 1.23456 s rounds up to the millisecond.
        self.assertEqual(page.count('data-duration="1.235"'), 3)
        self.assertTrue((self.run_dir / "comp" / "assets" / "vo" / "C1.wav").is_file())
        self.assertTrue(
            (self.run_dir / "comp" / "assets" / "vendor" / "gsap.min.js").is_file()
        )

    def test_bed_is_looping_ducked_clip(self) -> None:
        code, err = self.scaffold("--music", MUSIC)
        self.assertEqual(code, 0, err)
        page = self.index()
        bed = re.search(r'<audio id="bed"[^>]*></audio>', page)
        assert bed is not None
        tag = bed.group(0)
        self.assertIn(" loop ", tag)
        self.assertIn('data-volume="1"', tag)
        match = re.search(r"data-automation='([^']*)'", tag)
        assert match is not None
        self.assertEqual(json.loads(match.group(1)), LANE)
        self.assertTrue(
            (self.run_dir / "comp" / "assets" / "music" / Path(MUSIC).name).is_file()
        )

    def test_no_music_needs_no_lane_and_writes_no_bed(self) -> None:
        (self.run_dir / "bed-lane.json").unlink()
        code, err = self.scaffold("--no-music")
        self.assertEqual(code, 0, err)
        self.assertNotIn('id="bed"', self.index())

    def test_music_without_lane_exits_3(self) -> None:
        (self.run_dir / "bed-lane.json").unlink()
        code, err = self.scaffold("--music", MUSIC)
        self.assertEqual(code, 3)
        self.assertIn("bed-lane.json", err)

    def test_sfx_length_comes_from_ffprobe(self) -> None:
        code, err = self.scaffold(
            "--no-music", sfx=[{"file": SFX, "at": 9.0, "volume": 0.4}]
        )
        self.assertEqual(code, 0, err)
        match = re.search(
            r'<audio id="sfx-1"[^>]*data-duration="([0-9.]+)"', self.index()
        )
        assert match is not None
        self.assertAlmostEqual(
            float(match.group(1)), ffprobe_length(SKILL / "assets" / SFX), delta=0.0011
        )
        self.assertIn('data-start="9.0"', self.index())

    def test_sfx_outside_manifest_exits_1(self) -> None:
        code, err = self.scaffold(
            "--no-music", sfx=[{"file": "sfx/other/boom.ogg", "at": 9.0, "volume": 0.4}]
        )
        self.assertEqual(code, 1)
        self.assertIn("sfx/other/boom.ogg", err)

    def test_music_that_is_an_sfx_record_exits_1(self) -> None:
        code, err = self.scaffold("--music", SFX)
        self.assertEqual(code, 1)
        self.assertIn(SFX, err)

    def test_sfx_that_is_a_music_record_exits_1(self) -> None:
        code, err = self.scaffold(
            "--no-music", sfx=[{"file": MUSIC, "at": 9.0, "volume": 0.4}]
        )
        self.assertEqual(code, 1)
        self.assertIn(MUSIC, err)

    def test_sfx_timing_and_volume_bounds_exit_1(self) -> None:
        bad = [(12.0, 0.4), (-0.1, 0.4), (9.0, 0), (9.0, 1.5)]
        for at, volume in bad:
            with self.subTest(at=at, volume=volume):
                code, _ = self.scaffold(
                    "--no-music", sfx=[{"file": SFX, "at": at, "volume": volume}]
                )
                self.assertEqual(code, 1)

    def test_altered_music_bytes_exit_1(self) -> None:
        code, err = self.scaffold("--music", MUSIC, skill=self.tampered_skill(MUSIC))
        self.assertEqual(code, 1)
        self.assertIn(MUSIC, err)
        self.assertFalse((self.run_dir / "comp" / "assets" / "music").exists())

    def test_altered_sfx_bytes_exit_1(self) -> None:
        code, err = self.scaffold(
            "--no-music",
            skill=self.tampered_skill(SFX2),
            sfx=[{"file": SFX2, "at": 9.0, "volume": 0.4}],
        )
        self.assertEqual(code, 1)
        self.assertIn(SFX2, err)

    def test_composition_id_that_is_not_a_safe_name_exits_1(self) -> None:
        path = self.run_dir / "timing.json"
        doc = json.loads(path.read_text())
        doc["scenes"][0]["composition"] = 'scene-../../x/s 1" onload="'
        path.write_text(json.dumps(doc))
        code, err = self.scaffold("--no-music")
        self.assertEqual(code, 1)
        self.assertIn("composition id(s) outside", err)
        self.assertFalse((self.run_dir / "comp" / "index.html").exists())

    def test_cue_id_that_is_not_a_safe_name_exits_1(self) -> None:
        path = self.run_dir / "timing.json"
        doc = json.loads(path.read_text())
        doc["cues"][0]["id"] = "../../../escape"
        path.write_text(json.dumps(doc))
        code, err = self.scaffold("--no-music")
        self.assertEqual(code, 1)
        self.assertIn("cue id(s) outside", err)
        self.assertFalse((self.run_dir / "comp" / "index.html").exists())
        self.assertFalse((self.run_dir / "comp" / "assets").exists())

    def test_url_domain_ip_or_email_in_visible_text_exits_1(self) -> None:
        comps = self.run_dir / "comp" / "compositions"
        good = (comps / "scene-s2.html").read_text()
        cases = {
            "domain": "<p>Visit tidy.app</p>",
            "url": "<p>https://tidy</p>",
            "ip": "<p>10.0.0.5</p>",
            "host and port": "<p>localhost:3000</p>",
            "email": "<p>me@example.com</p>",
            "fullwidth dot": "<p>tidy\uff0eapp</p>",
            "alt text": '<img alt="tidy.app" src="x.png">',
            "placeholder": '<input placeholder="me@example.com">',
        }
        for name, markup in cases.items():
            with self.subTest(name):
                bad = good.replace("</template>", markup + "</template>")
                (comps / "scene-s2.html").write_text(bad)
                code, err = self.scaffold("--no-music")
                self.assertEqual(code, 1, err)
                self.assertIn("scene-s2.html: visible text holds", err)
                self.assertFalse((self.run_dir / "comp" / "index.html").exists())

    def test_scripts_styles_and_link_targets_are_not_visible_text(self) -> None:
        comps = self.run_dir / "comp" / "compositions"
        path = comps / "scene-s2.html"
        extra = (
            "<style>.a { background: url(https://tidy.app/x.png) }</style>"
            '<script>fetch("https://tidy.app")</script>'
            '<a href="https://tidy.app">Open</a><p>Drag. Done.</p>'
        )
        path.write_text(path.read_text().replace("</template>", extra + "</template>"))
        self.assertEqual(self.scaffold("--no-music")[0], 0)

    def test_two_missing_scene_files_are_both_named(self) -> None:
        comps = self.run_dir / "comp" / "compositions"
        (comps / "scene-s1.html").unlink()
        (comps / "scene-s3.html").unlink()
        code, err = self.scaffold("--no-music")
        self.assertEqual(code, 3)
        self.assertIn("scene-s1.html", err)
        self.assertIn("scene-s3.html", err)

    def test_timeline_key_differing_from_composition_id_exits_1(self) -> None:
        bad = self.run_dir / "comp" / "compositions" / "scene-s2.html"
        bad.write_text(composition("scene-s2", key="scene-s9"))
        code, err = self.scaffold("--no-music")
        self.assertEqual(code, 1)
        self.assertIn("scene-s2.html", err)
        self.assertNotIn("scene-s1.html", err)

    def test_gsap_pin_mismatch_exits_1(self) -> None:
        self.module.GSAP_SHA256 = "0" * 64
        code, err = self.scaffold("--no-music")
        self.assertEqual(code, 1)
        self.assertIn("GSAP", err)
        self.assertFalse((self.run_dir / "comp" / "index.html").exists())

    def test_rescaffold_keeps_hand_written_files_and_replaces_vo(self) -> None:
        self.assertEqual(self.scaffold("--no-music")[0], 0)
        assets = self.run_dir / "comp" / "assets"
        (assets / "fonts").mkdir()
        (assets / "fonts" / "brand.woff2").write_bytes(b"font")
        (assets / "vo" / "stale.wav").write_bytes(b"old")
        scene = self.run_dir / "comp" / "compositions" / "scene-s1.html"
        scene.write_text(composition("scene-s1") + "<!-- edited -->")
        self.assertEqual(self.scaffold("--no-music")[0], 0)
        self.assertEqual((assets / "fonts" / "brand.woff2").read_bytes(), b"font")
        self.assertIn("<!-- edited -->", scene.read_text())
        self.assertFalse((assets / "vo" / "stale.wav").exists())
        self.assertTrue((assets / "vo" / "C1.wav").is_file())

    def test_dropping_music_on_rescaffold_removes_the_old_track(self) -> None:
        self.assertEqual(self.scaffold("--music", MUSIC)[0], 0)
        self.assertEqual(self.scaffold("--no-music")[0], 0)
        self.assertFalse((self.run_dir / "comp" / "assets" / "music").exists())


if __name__ == "__main__":
    unittest.main()
