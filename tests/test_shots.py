"""Tests for shots.py and capture_web.cjs's address guard (no browser, no data dir)."""

import contextlib
import importlib.util
import io
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
import unittest
from collections.abc import Callable
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parent.parent
SKILL = REPO / "skills" / "brag-plus"
SCRIPT = SKILL / "scripts" / "shots.py"
CAPTURE = SKILL / "scripts" / "capture_web.cjs"

TIMING = {
    "video_end": 12.37,
    "scenes": [
        {"id": "S1", "composition": "scene-s1", "start": 2.35, "end": 7.0},
        {"id": "S2", "composition": "scene-s2", "start": 7.0, "end": 12.37},
    ],
    "cues": [
        {"id": "C1", "scene": "S1", "start": 2.85, "duration": 3.0, "end": 5.85},
        {"id": "C2", "scene": "S2", "start": 7.5, "duration": 3.07, "end": 10.57},
    ],
}
PUBLIC = ["93.184.216.34"]


def load_module() -> Any:  # noqa: ANN401 - the module's attributes are set by tests
    spec = importlib.util.spec_from_file_location("shots_under_test", SCRIPT)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {SCRIPT}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


shots = load_module()


def make_png(path: Path, width: int, height: int) -> None:
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"testsrc=size={width}x{height}:rate=1",
            "-frames:v",
            "1",
            str(path),
        ],
        check=True,
    )


def raw_rgb(path: Path) -> bytes:
    return subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            str(path),
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-",
        ],
        check=True,
        capture_output=True,
    ).stdout


def resolver_for(addresses: list[str]) -> Any:  # noqa: ANN401
    return lambda host, port: addresses


class Runs(unittest.TestCase):
    still_2x: Path
    small: Path
    tmp: tempfile.TemporaryDirectory[str]

    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = tempfile.TemporaryDirectory()
        cls.still_2x = Path(cls.tmp.name) / "source.png"
        make_png(cls.still_2x, 2880, 1800)
        cls.small = Path(cls.tmp.name) / "small.png"
        make_png(cls.small, 1440, 900)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.tmp.cleanup()

    def setUp(self) -> None:
        self._dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._dir.cleanup)
        self.run_dir = Path(self._dir.name) / "run"
        (self.run_dir / "shots").mkdir(parents=True)
        self.data = Path(self._dir.name) / "data"
        pkg = self.data / "pw" / "node_modules" / "playwright"
        pkg.mkdir(parents=True)
        (pkg / "package.json").write_text('{"version": "1.65.1"}')
        (self.run_dir / "timing.json").write_text(json.dumps(TIMING))

    def write_web(self, **overrides: Any) -> None:  # noqa: ANN401
        spec: dict[str, Any] = {
            "base_url": "http://127.0.0.1:5173/",
            "viewport": [1440, 900],
            "color_scheme": "light",
            "shots": [
                {"name": "today", "path": "/", "wait_for": "#tasks li", "mask": []}
            ],
        }
        spec.update(overrides)
        (self.run_dir / "shots" / "web.json").write_text(json.dumps(spec))

    def web(
        self,
        resolver: Callable[[str, int], list[str]] | None = None,
        capture: Callable[[Path], "subprocess.CompletedProcess[str]"] | None = None,
        only: str | None = None,
    ) -> int:
        kwargs = {"capture": capture} if capture else {}
        try:
            return int(
                shots.web(
                    self.run_dir,
                    self.data,
                    only,
                    resolver or resolver_for(["127.0.0.1"]),
                    **kwargs,
                )
            )
        except shots.Stop as err:
            return int(err.code)

    def record(self, name: str = "today", source: Path | None = None) -> None:
        tmp = self.run_dir / "shots" / f".in-{name}.png"
        shutil.copyfile(source or self.still_2x, tmp)
        shots.record_shot(self.run_dir, name, tmp, "web", 2)

    def write_plan(self, scenes: list[dict[str, Any]], **top: Any) -> None:  # noqa: ANN401
        plan = {"schema_version": 1, "backdrop": "#14151b", "scenes": scenes}
        plan.update(top)
        (self.run_dir / "shots" / "plan.json").write_text(json.dumps(plan))

    def scene(self, scene: str = "S1", **extra: Any) -> dict[str, Any]:  # noqa: ANN401
        entry: dict[str, Any] = {
            "scene": scene,
            "shot": "today",
            "from": [0, 0, 1, 1],
            "to": [0.1667, 0.0333, 0.6667, 0.6],
            "ease": "power2.inOut",
        }
        entry.update(extra)
        return entry

    def compose(self, shape: str = "16:9") -> tuple[int, str]:
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            try:
                return int(shots.compose(self.run_dir, shape)), err.getvalue()
            except shots.Stop as stop:
                return int(stop.code), f"{err.getvalue()}{stop}"


class AddressVetting(Runs):
    def test_http_on_a_public_host_is_refused(self) -> None:
        with self.assertRaises(shots.Stop) as raised:
            shots.vet_origin("http://example.com/", resolver_for(PUBLIC))
        self.assertEqual(raised.exception.code, 4)

    def test_http_loopback_is_accepted_and_keeps_its_port(self) -> None:
        origin = shots.vet_origin("http://127.0.0.1:5173/", resolver_for(["127.0.0.1"]))
        self.assertEqual(origin, "http://127.0.0.1:5173")

    def test_localhost_resolving_off_loopback_is_refused(self) -> None:
        with self.assertRaises(shots.Stop) as raised:
            shots.vet_origin("http://localhost:3000/", resolver_for(["10.0.0.5"]))
        self.assertEqual(raised.exception.code, 4)

    def test_https_to_a_non_public_address_is_refused(self) -> None:
        for address in ("10.0.0.5", "169.254.169.254", "::1"):
            with self.subTest(address=address), self.assertRaises(shots.Stop) as raised:
                shots.vet_origin("https://example.com/", resolver_for([address]))
            self.assertEqual(raised.exception.code, 4)

    def test_https_with_one_internal_address_among_public_ones_is_refused(self) -> None:
        with self.assertRaises(shots.Stop) as raised:
            shots.vet_origin(
                "https://example.com/", resolver_for([*PUBLIC, "10.0.0.5"])
            )
        self.assertEqual(raised.exception.code, 4)

    def test_https_to_a_public_address_is_accepted(self) -> None:
        origin = shots.vet_origin("https://Example.com/", resolver_for(PUBLIC))
        self.assertEqual(origin, "https://example.com")

    def test_userinfo_and_other_schemes_are_a_usage_error(self) -> None:
        for url in (
            "https://user:secret@example.com/",
            "file:///etc/passwd",
            "data:text/html,hello",
            "javascript:alert(1)",
            "https://example.com/app",
        ):
            with self.subTest(url=url), self.assertRaises(shots.Stop) as raised:
                shots.vet_origin(url, resolver_for(PUBLIC))
            self.assertEqual(raised.exception.code, 2)

    def test_a_path_cannot_change_the_host(self) -> None:
        for path in ("//evil.example/", "/\\evil.example", "evil", "/a b", "/é"):
            with self.subTest(path=path):
                self.write_web(
                    shots=[
                        {"name": "today", "path": path, "wait_for": None, "mask": []}
                    ]
                )
                with self.assertRaises(shots.Stop) as raised:
                    shots.load_web(self.run_dir)
                self.assertEqual(raised.exception.code, 2)

    def test_spec_limits_are_enforced(self) -> None:
        good: dict[str, Any] = {"name": "a", "path": "/", "wait_for": None, "mask": []}
        cases: list[dict[str, Any]] = [
            {"viewport": [319, 900]},
            {"viewport": [1440, 2161]},
            {"viewport": [3841, 900]},
            {"shots": []},
            {"shots": [{**good, "name": f"s{i}"} for i in range(21)]},
            {"shots": [{**good, "name": "Bad_Name"}]},
            {"shots": [good, good]},
            {"shots": [{**good, "wait_for": "x" * 201}]},
            {"shots": [{**good, "mask": [".a"] * 21}]},
            {"color_scheme": "sepia"},
        ]
        for case in cases:
            with self.subTest(case=str(case)[:60]):
                self.write_web(**case)
                with self.assertRaises(shots.Stop) as raised:
                    shots.load_web(self.run_dir)
                self.assertEqual(raised.exception.code, 2)


class WebCapture(Runs):
    def capturing(
        self, source: Path | None = None, returncode: int = 0, stderr: str = ""
    ) -> Any:  # noqa: ANN401
        seen: list[dict[str, Any]] = []

        def capture(job: Path) -> "subprocess.CompletedProcess[str]":
            mode = stat.S_IMODE(os.stat(job).st_mode)
            doc = json.loads(job.read_text())
            seen.append({"mode": mode, "job": doc})
            if returncode == 0:
                shutil.copyfile(source or self.still_2x, doc["out"])
            return subprocess.CompletedProcess([], returncode, "", stderr)

        capture.seen = seen  # type: ignore[attr-defined]
        return capture

    def test_capture_records_the_shot_and_removes_its_temporary_files(self) -> None:
        self.write_web()
        capture = self.capturing()
        self.assertEqual(self.web(capture=capture), 0)
        job = capture.seen[0]
        self.assertEqual(job["mode"], 0o600)
        self.assertEqual(job["job"]["scale"], 2)
        self.assertEqual(job["job"]["origin"], "http://127.0.0.1:5173")
        self.assertEqual(job["job"]["url"], "http://127.0.0.1:5173/")
        index = shots.load_index(self.run_dir)
        record = index["shots"][0]
        self.assertEqual(
            (record["name"], record["width"], record["height"]), ("today", 2880, 1800)
        )
        self.assertEqual((record["source"], record["scale"]), ("web", 2))
        self.assertNotIn("127.0.0.1", json.dumps(index))
        self.assertEqual(
            sorted(p.name for p in (self.run_dir / "shots").iterdir()),
            ["shots.json", "today.png", "web.json"],
        )

    def test_a_named_https_host_is_pinned_to_its_vetted_address(self) -> None:
        self.write_web(base_url="https://example.com/")
        capture = self.capturing()
        resolver = resolver_for(["2606:4700::1", *PUBLIC])
        self.assertEqual(self.web(resolver=resolver, capture=capture), 0)
        self.assertEqual(capture.seen[0]["job"]["pin_address"], PUBLIC[0])
        self.assertEqual(shots.vet_target("https://1.2.3.4/", resolver)[1], None)
        loopback = shots.vet_target("http://localhost:3000/", resolver_for(["::1"]))
        self.assertEqual(loopback, ("http://localhost:3000", None))

    def test_the_job_carries_no_saved_session(self) -> None:
        self.write_web()
        capture = self.capturing()
        self.web(capture=capture)
        self.assertFalse(
            {"storage_state", "cookies", "user_data_dir"} & set(capture.seen[0]["job"])
        )
        self.assertNotIn("storageState", CAPTURE.read_text())

    def test_wrong_viewport_size_is_a_capture_failure(self) -> None:
        self.write_web()
        self.assertEqual(self.web(capture=self.capturing(self.small)), 1)
        self.assertEqual(shots.load_index(self.run_dir)["shots"], [])

    def test_failed_capture_writes_no_png(self) -> None:
        self.write_web()
        self.assertEqual(
            self.web(capture=self.capturing(returncode=1, stderr="boom\n")), 1
        )
        self.assertEqual(
            sorted(p.name for p in (self.run_dir / "shots").iterdir()), ["web.json"]
        )

    def test_missing_browser_is_exit_3(self) -> None:
        self.write_web()
        capture = self.capturing(
            returncode=1, stderr="capture_web: playwright-browser missing\n"
        )
        self.assertEqual(self.web(capture=capture), 3)

    def test_missing_playwright_is_exit_3(self) -> None:
        self.write_web()
        (self.data / "pw" / "node_modules" / "playwright" / "package.json").write_text(
            '{"version": "1.0.0"}'
        )
        self.assertEqual(self.web(capture=self.capturing()), 3)

    def test_full_page_taller_than_the_limit_is_refused(self) -> None:
        tall = Path(self._dir.name) / "tall.png"
        make_png(tall, 2880, 10002)
        self.write_web(
            shots=[
                {
                    "name": "long",
                    "path": "/",
                    "wait_for": None,
                    "mask": [],
                    "full_page": True,
                }
            ]
        )
        self.assertEqual(self.web(capture=self.capturing(tall)), 1)

    def test_a_refused_address_stops_before_any_capture(self) -> None:
        self.write_web(base_url="https://example.com/")
        capture = self.capturing()
        self.assertEqual(
            self.web(resolver=resolver_for(["10.0.0.5"]), capture=capture), 4
        )
        self.assertEqual(capture.seen, [])

    def test_record_shot_refuses_a_bad_name_and_a_png_outside_the_run(self) -> None:
        inside = self.run_dir / "shots" / ".in.png"
        shutil.copyfile(self.small, inside)
        with self.assertRaises(shots.Stop):
            shots.record_shot(self.run_dir, "../evil", inside, "web", 2)
        with self.assertRaises(shots.Stop):
            shots.record_shot(self.run_dir, "ok", self.small, "web", 2)

    def test_png_size_reads_the_header(self) -> None:
        self.assertEqual(shots.png_size(self.small), (1440, 900))

    def test_capture_script_aborts_names_that_resolve_to_internal_addresses(
        self,
    ) -> None:
        node = shutil.which("node")
        if node is None:
            self.skipTest("node is not installed")
        script = (
            "const c = require(process.argv[1]);"
            "const lookup = (...list) => async () =>"
            " list.map((address) => ({ address }));"
            "(async () => { console.log(JSON.stringify(["
            "await c.hostRefused('evil.example', lookup('127.0.0.1')),"
            "await c.hostRefused('ok.example', lookup('93.184.216.34')),"
            "await c.hostRefused('mixed.example', lookup('8.8.8.8', '10.0.0.5')),"
            "await c.hostRefused('gone.example', async () => { throw new Error(); }),"
            "await c.hostRefused('169.254.169.254', lookup())])); })();"
        )
        out = subprocess.run(
            [node, "-e", script, str(CAPTURE)],
            check=True,
            capture_output=True,
            text=True,
        ).stdout
        self.assertEqual(json.loads(out), [True, False, True, True, True])

    def node_json(self, body: str) -> Any:  # noqa: ANN401
        node = shutil.which("node")
        if node is None:
            self.skipTest("node is not installed")
        script = f"const c = require(process.argv[1]); (async () => {{ {body} }})();"
        out = subprocess.run(
            [node, "-e", script, str(CAPTURE)],
            check=True,
            capture_output=True,
            text=True,
        ).stdout
        return json.loads(out)

    def test_ipv6_tunnels_to_embedded_ipv4_are_refused(self) -> None:
        """6to4 (2002::/16) and Teredo (2001::/32) can carry a private IPv4 address."""
        got = self.node_json(
            "console.log(JSON.stringify(["
            "'2002:7f00:1::', '2002:c0a8:101::1', '2001::1', "
            "'2001:0:4136:e378:8000:63bf:3fff:fdd2', '2001:db8::1', '::1', 'fe80::1',"
            "'2606:4700:4700::1111', '2a00:1450:4001::200e'"
            "].map(c.addressRefused)));"
        )
        self.assertEqual(got, [True] * 7 + [False] * 2)

    def test_a_loopback_page_still_cannot_reach_metadata_or_the_lan(self) -> None:
        got = self.node_json(
            "const lookup = (...a) => async () => a.map((address) => ({ address }));"
            "console.log(JSON.stringify(["
            "await c.requestRefused('http://127.0.0.1:5173/a', true),"
            "await c.requestRefused('http://localhost:5173/a', true),"
            "await c.requestRefused('http://169.254.169.254/latest', true),"
            "await c.requestRefused('http://192.168.1.1/', true),"
            "await c.requestRefused('http://[fd00::1]/', true),"
            "await c.requestRefused('https://cdn.example/x.js', true,"
            " lookup('93.184.216.34')),"
            "await c.requestRefused('https://cdn.example/x.js', true,"
            " lookup('10.0.0.5')),"
            "await c.requestRefused('http://127.0.0.1:5173/a', false),"
            "await c.requestRefused('data:text/plain,hi', false)]));"
        )
        self.assertEqual(
            got, [False, False, True, True, True, False, True, True, False]
        )

    def test_websockets_open_only_loopback_to_loopback(self) -> None:
        got = self.node_json(
            "const run = (loop, url) => { const log = [];"
            " c.webSocketHandler(loop)({ url: () => url,"
            "  connectToServer: () => log.push('connect'),"
            "  close: (o) => log.push('close ' + o.code) }); return log; };"
            "console.log(JSON.stringify(["
            "run(true, 'ws://127.0.0.1:5173/hmr'),"
            "run(true, 'wss://evil.example/x'),"
            "run(true, 'ws://169.254.169.254/'),"
            "run(false, 'ws://127.0.0.1:5173/hmr'),"
            "run(false, 'wss://example.com/live')]));"
        )
        self.assertEqual(
            got,
            [
                ["connect"],
                ["close 1008"],
                ["close 1008"],
                ["close 1008"],
                ["close 1008"],
            ],
        )

    def test_a_mask_selector_that_matches_nothing_is_reported(self) -> None:
        got = self.node_json(
            "const page = { locator: (s) =>"
            " ({ count: async () => (s === '.ok' ? 2 : 0) }) };"
            "console.log(JSON.stringify(["
            "await c.unmatched(page, ['.ok', '.avtar', '#gone']),"
            "await c.unmatched(page, [])]));"
        )
        self.assertEqual(got, [[".avtar", "#gone"], []])

    def test_chromium_is_pinned_to_the_vetted_address(self) -> None:
        got = self.node_json(
            "console.log(JSON.stringify(["
            "c.pinArgs('https://example.com', '93.184.216.34'),"
            "c.pinArgs('https://example.com', '2606:4700::1'),"
            "c.pinArgs('https://example.com', null)]));"
        )
        self.assertEqual(
            got,
            [
                ["--host-resolver-rules=MAP example.com 93.184.216.34"],
                ["--host-resolver-rules=MAP example.com [2606:4700::1]"],
                [],
            ],
        )


class PanMath(unittest.TestCase):
    def test_whole_shot_on_16_9_is_scale_0_6_centred(self) -> None:
        view = shots.pan(2880, 1800, (0, 0, 1920, 1080), [0, 0, 1, 1])
        self.assertEqual(
            (view["scale"], view["x"], view["y"], view["clamped"]),
            (0.6, 96.0, 0.0, False),
        )

    def test_a_panel_sized_rectangle_is_scale_1(self) -> None:
        view = shots.pan(2880, 1800, (0, 0, 1920, 1080), [0.2, 0.2, 1920 / 2880, 0.6])
        self.assertEqual((view["scale"], view["clamped"]), (1.0, False))

    def test_a_smaller_rectangle_is_held_at_scale_1_and_flagged(self) -> None:
        view = shots.pan(
            2880, 1800, (0, 0, 1920, 1080), [0.4, 0.4, 960 / 2880, 540 / 1800]
        )
        self.assertEqual((view["scale"], view["clamped"]), (1.0, True))

    def test_a_rectangle_at_the_edge_keeps_the_image_covering_the_panel(self) -> None:
        view = shots.pan(2880, 1800, (0, 0, 1920, 1080), [0.7, 0.7, 0.3, 0.3])
        self.assertEqual((view["scale"], view["x"], view["y"]), (1.0, -960.0, -720.0))
        corner = shots.pan(2880, 1800, (0, 0, 1920, 1080), [0, 0, 0.2, 0.2])
        self.assertEqual((corner["x"], corner["y"]), (0.0, 0.0))


class Compose(Runs):
    def setUp(self) -> None:
        super().setUp()
        self.record()
        self.comp = self.run_dir / "comp"
        (self.comp / "compositions").mkdir(parents=True)

    def layout(self) -> dict[str, Any]:
        doc: dict[str, Any] = json.loads((self.comp / "shots-layout.json").read_text())
        return doc

    def test_16_9_writes_one_focus_panel_per_scene(self) -> None:
        self.write_plan([self.scene("S1"), self.scene("S2")])
        self.assertEqual(self.compose()[0], 0)
        first = self.layout()["scenes"][0]
        self.assertEqual(
            first["panels"], [{"role": "focus", "box": [0, 0, 1920, 1080]}]
        )
        self.assertEqual(first["from"]["scale"], 0.6)
        self.assertEqual(
            first["tween"], {"start": 0.5, "duration": 3.0, "ease": "power2.inOut"}
        )
        self.assertGreater(first["hold_at"], 5.85)
        self.assertLess(first["hold_at"], 7.0)
        self.assertTrue((self.comp / "assets" / "shots" / "today.png").is_file())

    def test_scene_files_fill_every_slot_and_tween_only_panels_and_wrappers(
        self,
    ) -> None:
        self.write_plan([self.scene("S1")])
        self.compose()
        text = (self.comp / "compositions" / "scene-s1.html").read_text()
        self.assertNotIn("$", text)
        self.assertIn('window.__timelines["scene-s1"] = tl;', text)
        self.assertIn('data-composition-id="scene-s1"', text)
        targets = set(re.findall(r'fromTo\("#([a-z0-9-]+)"', text))
        self.assertEqual(targets, {"s1-focus", "s1-pan"})
        self.assertIn('alt=""', text)

    def test_a_scene_not_in_the_plan_is_left_byte_identical(self) -> None:
        other = self.comp / "compositions" / "scene-s2.html"
        other.write_bytes(b"<template>hand written</template>")
        self.write_plan([self.scene("S1")])
        self.compose()
        self.assertEqual(other.read_bytes(), b"<template>hand written</template>")

    def test_a_small_rectangle_warns_and_marks_the_layout(self) -> None:
        self.write_plan([self.scene("S1", to=[0.4, 0.4, 0.2, 0.2])])
        code, err = self.compose()
        self.assertEqual(code, 0)
        self.assertIn("never upscaled", err)
        self.assertTrue(self.layout()["scenes"][0]["upscale_clamped"])

    def test_9_16_landscape_shot_stacks_a_context_and_a_focus_panel(self) -> None:
        self.comp = self.run_dir / "comp-9x16"
        self.write_plan([self.scene("S1")])
        self.assertEqual(self.compose("9:16")[0], 0)
        panels = self.layout()["scenes"][0]["panels"]
        self.assertEqual([p["role"] for p in panels], ["context", "focus"])
        for panel in panels:
            x, y, w, h = panel["box"]
            self.assertGreaterEqual(x, 120)
            self.assertLessEqual(x + w, 888)
            self.assertGreaterEqual(y, 288)
            self.assertLessEqual(y + h, 1248)
        context, focus = (p["box"] for p in panels)
        self.assertEqual(context, [120, 288, 768, 480])
        self.assertEqual(focus[1], context[1] + context[3] + 24)

    def test_9_16_portrait_shot_gets_one_focus_panel(self) -> None:
        portrait = Path(self._dir.name) / "portrait.png"
        make_png(portrait, 900, 1600)
        self.record("tall", portrait)
        self.comp = self.run_dir / "comp-9x16"
        self.write_plan([self.scene("S1", shot="tall", to=[0, 0, 1, 0.5])])
        self.assertEqual(self.compose("9:16")[0], 0)
        self.assertEqual(
            self.layout()["scenes"][0]["panels"],
            [{"role": "focus", "box": [120, 288, 768, 960]}],
        )

    def test_1_1_is_one_full_canvas_panel(self) -> None:
        self.comp = self.run_dir / "comp-1x1"
        self.write_plan([self.scene("S1")])
        self.assertEqual(self.compose("1:1")[0], 0)
        self.assertEqual(
            self.layout()["scenes"][0]["panels"],
            [{"role": "focus", "box": [0, 0, 1080, 1080]}],
        )

    def test_per_shape_replaces_from_and_to_for_that_shape_only(self) -> None:
        override = {"9:16": {"to": [0, 0, 0.5, 0.5]}}
        self.write_plan([self.scene("S1", per_shape=override)])
        self.compose()
        wide = self.layout()["scenes"][0]["to"]
        self.comp = self.run_dir / "comp-9x16"
        self.compose("9:16")
        tall = self.layout()["scenes"][0]
        self.assertEqual(
            wide["x"],
            shots.pan(2880, 1800, (0, 0, 1920, 1080), [0.1667, 0.0333, 0.6667, 0.6])[
                "x"
            ],
        )
        self.assertEqual(
            tall["to"]["scale"],
            shots.pan(2880, 1800, (120, 792, 768, 456), [0, 0, 0.5, 0.5])["scale"],
        )

    def test_plan_problems_are_refused_naming_the_field(self) -> None:
        cases = {
            "scenes[0].scene": self.scene("S9"),
            "scenes[0].shot": self.scene(shot="nope"),
            "scenes[0].from": {**self.scene(), "from": [0, 0, 1.2, 1]},
            "scenes[0].to": self.scene(to=[0.5, 0.5, 0.6, 0.6]),
            "scenes[0].ease": self.scene(ease='x"); evil(); ("'),
            "scenes[0].per_shape": self.scene(per_shape={"4:3": {}}),
        }
        for field, entry in cases.items():
            with self.subTest(field=field):
                self.write_plan([entry])
                code, message = self.compose()
                self.assertEqual(code, 2)
                self.assertIn(field, message)
        self.write_plan([self.scene()], backdrop="red; background: url(x)")
        code, message = self.compose()
        self.assertEqual((code, "backdrop" in message), (2, True))

    def test_a_changed_still_is_refused(self) -> None:
        (self.run_dir / "shots" / "today.png").write_bytes(self.small.read_bytes())
        self.write_plan([self.scene()])
        code, message = self.compose()
        self.assertEqual(code, 1)
        self.assertIn("capture it again", message)


class Mask(Runs):
    def test_blur_changes_the_box_and_nothing_else_and_records_it(self) -> None:
        self.record(source=self.small)
        before = self.run_dir / "before.png"
        shutil.copyfile(self.run_dir / "shots" / "today.png", before)
        old = shots.load_index(self.run_dir)["shots"][0]
        shots.mask(self.run_dir, "today", [100, 120, 200, 80])
        after = raw_rgb(self.run_dir / "shots" / "today.png")
        original = raw_rgb(before)
        self.assertEqual(len(after), len(original))
        changed = {
            i // 3
            for i, (a, b) in enumerate(zip(after, original, strict=True))
            if a != b
        }
        self.assertTrue(changed)
        for pixel in changed:
            x, y = pixel % 1440, pixel // 1440
            self.assertTrue(100 <= x < 300 and 120 <= y < 200, (x, y))
        record = shots.load_index(self.run_dir)["shots"][0]
        self.assertEqual(record["masks"], [[100, 120, 200, 80]])
        self.assertNotEqual(record["sha256"], old["sha256"])
        self.assertEqual(
            record["sha256"], shots.sha256_file(self.run_dir / "shots" / "today.png")
        )

    def edit_index(self, **changes: Any) -> None:  # noqa: ANN401
        path = self.run_dir / "shots" / "shots.json"
        index = json.loads(path.read_text())
        index["shots"][0].update(changes)
        path.write_text(json.dumps(index))

    def test_a_hand_edited_index_cannot_aim_compose_outside_shots(self) -> None:
        """compose takes an <img src> and a copy path from shots.json: check on read."""
        self.record()
        self.write_plan([self.scene()])
        self.assertEqual(self.compose()[0], 0)
        outside = self.run_dir / "secret.png"
        shutil.copyfile(self.small, outside)
        link = self.run_dir / "shots" / "link.png"
        link.symlink_to(outside)
        for changes in (
            {"file": "secret.png"},
            {"file": "shots/../secret.png"},
            {"file": "/etc/hosts"},
            {"name": 'x" onerror="y'},
            {"name": "today/../x", "file": "shots/today/../x.png"},
            {"name": "link", "file": "shots/link.png"},
        ):
            with self.subTest(changes=changes):
                (self.run_dir / "shots" / "shots.json").unlink()
                self.record()
                self.edit_index(**changes)
                code, err = self.compose()
                self.assertEqual(code, 2, err)
                self.assertIn("shots.json", err)

    def test_a_box_outside_the_image_is_refused(self) -> None:
        self.record(source=self.small)
        for box in ([1400, 0, 100, 10], [0, 0, 0, 10], [-1, 0, 10, 10]):
            with self.subTest(box=box), self.assertRaises(shots.Stop) as raised:
                shots.mask(self.run_dir, "today", box)
            self.assertEqual(raised.exception.code, 2)


class CaptureConsentTests(unittest.TestCase):
    """WR-05: capturing a target named in a model-written file is never pre-approved."""

    def test_only_the_file_reading_shots_commands_are_pre_approved(self) -> None:
        text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        rules = re.findall(r"^  - Bash\((.*)\)$", text, re.MULTILINE)
        shots = sorted(r.split("scripts/")[1] for r in rules if "shots.py" in r)
        self.assertEqual(shots, ["shots.py compose *", "shots.py mask *"])
        self.assertFalse([r for r in rules if "capture_mac.py" in r])


if __name__ == "__main__":
    unittest.main()
