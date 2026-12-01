"""Tests for capture_mac.py: window choice, grant detection, size and blank checks,
window-title privacy. Window lists are injected and screencapture is a stub on PATH; the
live test needs a macOS session where the fixture window can be listed."""

import contextlib
import importlib.util
import io
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
SKILL = REPO / "skills" / "brag-plus"
SCRIPT = SKILL / "scripts" / "capture_mac.py"
FIXTURE = REPO / "tests" / "fixtures" / "capture-window.js"
SECRET_TITLE = "Quarterly payroll - confidential"


def load_module() -> Any:  # noqa: ANN401 - the module's attributes are set by tests
    spec = importlib.util.spec_from_file_location("capture_mac_under_test", SCRIPT)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {SCRIPT}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


capture = load_module()


def window(
    wid: int,
    owner: str,
    name: str | None,
    pid: int = 500,
    layer: int = 0,
    bounds: tuple[int, int, int, int] = (100, 100, 320, 200),
) -> dict[str, Any]:
    return {
        "id": wid,
        "owner": owner,
        "pid": pid,
        "name": name,
        "layer": layer,
        "bounds": list(bounds),
    }


def make_png(path: Path, width: int, height: int, flat: bool = False) -> None:
    source = (
        f"color=c=gray:size={width}x{height}:rate=1"
        if flat
        else f"testsrc=size={width}x{height}:rate=1"
    )
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", source]
        + ["-frames:v", "1", str(path)],
        check=True,
    )


class Base(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="brag-capture-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.run_dir = self.tmp / "run"
        (self.run_dir / "shots").mkdir(parents=True)
        self.write_mac({"app": "Tidy", "title_contains": None})

    def write_mac(self, spec: Any) -> None:  # noqa: ANN401
        (self.run_dir / "shots" / "mac.json").write_text(json.dumps(spec))

    def stub_screencapture(
        self, png: Path | None, exit_code: int = 0, stderr: str = ""
    ) -> Path:
        """A screencapture on PATH that logs its arguments and writes png."""
        bin_dir = self.tmp / "bin"
        bin_dir.mkdir(exist_ok=True)
        args = self.tmp / "args.txt"
        body = '#!/bin/sh\nprintf "%s\\n" "$@" > "$ARGS_FILE"\n'
        if stderr:
            body += f'echo "{stderr}" >&2\n'
        if png is not None:
            body += 'for last; do :; done\ncp "$SRC_PNG" "$last"\n'
        body += f"exit {exit_code}\n"
        script = bin_dir / "screencapture"
        script.write_text(body)
        script.chmod(script.stat().st_mode | stat.S_IXUSR)
        env = {
            "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
            "ARGS_FILE": str(args),
            "SRC_PNG": str(png or ""),
        }
        patcher = mock.patch.dict(os.environ, env)
        patcher.start()
        self.addCleanup(patcher.stop)
        return args

    def shot(self, windows: list[dict[str, Any]], self_pid: int = 1) -> int:
        with contextlib.redirect_stdout(io.StringIO()):
            return int(capture.shot(self.run_dir, "win", lambda: (self_pid, windows)))

    def stop_code(self, windows: list[dict[str, Any]]) -> tuple[int, str]:
        with self.assertRaises(capture.Stop) as caught:
            self.shot(windows)
        return int(caught.exception.code), str(caught.exception)


GRANTED = window(1, "Finder", "Desktop")


class WindowChoice(unittest.TestCase):
    def test_owner_match_ignores_case(self) -> None:
        found = capture.choose_window([window(7, "TIDY", "A")], "tidy", None)
        self.assertEqual(found["id"], 7)

    def test_title_contains_filters(self) -> None:
        windows = [window(1, "Tidy", "Inbox"), window(2, "Tidy", "Settings")]
        self.assertEqual(capture.choose_window(windows, "Tidy", "Sett")["id"], 2)
        self.assertIsNone(capture.choose_window(windows, "Tidy", "Billing"))

    def test_frontmost_match_wins(self) -> None:
        windows = [window(9, "Tidy", "front"), window(3, "Tidy", "back")]
        self.assertEqual(capture.choose_window(windows, "Tidy", None)["id"], 9)

    def test_other_layers_and_zero_size_are_skipped(self) -> None:
        windows = [
            window(1, "Tidy", "menu", layer=25),
            window(2, "Tidy", "zero", bounds=(0, 0, 0, 0)),
            window(3, "Tidy", "real"),
        ]
        self.assertEqual(capture.choose_window(windows, "Tidy", None)["id"], 3)

    def test_other_apps_are_never_chosen(self) -> None:
        self.assertIsNone(
            capture.choose_window([window(1, "Mail", "Tidy")], "Tidy", None)
        )


class Grant(unittest.TestCase):
    def test_all_other_titles_null_is_not_granted(self) -> None:
        windows = [window(1, "Finder", None), window(2, "Tidy", None)]
        self.assertFalse(capture.grant_ok(1, windows))

    def test_one_readable_title_is_granted(self) -> None:
        self.assertTrue(capture.grant_ok(1, [window(1, "Tidy", None), GRANTED]))

    def test_the_scripts_own_windows_are_ignored(self) -> None:
        windows = [window(1, "osascript", "mine", pid=42), window(2, "Tidy", None)]
        self.assertFalse(capture.grant_ok(42, windows))


class Sizes(unittest.TestCase):
    def test_double_and_single_size_pass_with_their_scale(self) -> None:
        self.assertEqual(capture.check_size((640, 400), [0, 0, 320, 200]), 2)
        self.assertEqual(capture.check_size((320, 200), [0, 0, 320, 200]), 1)

    def test_two_pixels_of_slack(self) -> None:
        self.assertEqual(capture.check_size((642, 399), [0, 0, 320, 200]), 2)

    def test_slack_is_two_points_so_four_pixels_at_2x(self) -> None:
        # Window bounds 642x466 pt with a 1280x928 px -o capture (seen on macOS 27.2).
        self.assertEqual(capture.check_size((1280, 928), [0, 0, 642, 466]), 2)
        with self.assertRaises(capture.Stop):
            capture.check_size((1278, 926), [0, 0, 642, 466])

    def test_another_size_is_exit_1(self) -> None:
        with self.assertRaises(capture.Stop) as caught:
            capture.check_size((500, 400), [0, 0, 320, 200])
        self.assertEqual(caught.exception.code, 1)


class Shot(Base):
    def test_grant_missing_is_exit_4_with_steps(self) -> None:
        code, message = self.stop_code([window(2, "Tidy", None)])
        self.assertEqual(code, 4)
        self.assertIn("Screen and System Audio Recording", message)
        self.assertIn("Quit that app and open it again", message)

    def test_no_match_is_exit_5_with_app_names_only(self) -> None:
        windows = [GRANTED, window(2, "Mail", SECRET_TITLE)]
        code, message = self.stop_code(windows)
        self.assertEqual(code, 5)
        self.assertIn("Mail", message)
        self.assertNotIn(SECRET_TITLE, message)

    def test_capture_uses_the_window_id_and_no_region_flag(self) -> None:
        png = self.tmp / "src.png"
        make_png(png, 640, 400)
        args = self.stub_screencapture(png)
        self.assertEqual(self.shot([GRANTED, window(77, "Tidy", "Inbox")]), 0)
        got = args.read_text().splitlines()
        self.assertEqual(got[:5], ["-x", "-o", "-t", "png", "-l77"])
        self.assertEqual(len(got), 6)
        index = json.loads((self.run_dir / "shots" / "shots.json").read_text())
        entry = index["shots"][0]
        self.assertEqual(
            (entry["name"], entry["source"], entry["scale"], entry["window"]),
            ("win", "mac", 2, [320, 200]),
        )
        self.assertNotIn("Inbox", json.dumps(index))
        self.assertTrue((self.run_dir / "shots" / "win.png").is_file())
        self.assertEqual(
            [p.name for p in (self.run_dir / "shots").glob("capture-*")], []
        )

    def test_wrong_size_is_exit_1(self) -> None:
        png = self.tmp / "src.png"
        make_png(png, 500, 400)
        self.stub_screencapture(png)
        code, _ = self.stop_code([GRANTED, window(2, "Tidy", "A")])
        self.assertEqual(code, 1)

    def test_blank_capture_is_exit_4(self) -> None:
        png = self.tmp / "src.png"
        make_png(png, 640, 400, flat=True)
        self.stub_screencapture(png)
        code, message = self.stop_code([GRANTED, window(2, "Tidy", "A")])
        self.assertEqual(code, 4)
        self.assertIn("blank", message)
        self.assertFalse((self.run_dir / "shots" / "shots.json").exists())

    def test_screencapture_failure_is_exit_4_with_its_stderr(self) -> None:
        self.stub_screencapture(None, exit_code=1, stderr="could not create image")
        code, message = self.stop_code([GRANTED, window(2, "Tidy", "A")])
        self.assertEqual(code, 4)
        self.assertIn("could not create image", message)
        self.assertIn("System Settings", message)


class MacJson(Base):
    def code(self) -> int:
        with self.assertRaises(capture.Stop) as caught:
            capture.load_mac(self.run_dir)
        return int(caught.exception.code)

    def test_missing_file_is_exit_3(self) -> None:
        (self.run_dir / "shots" / "mac.json").unlink()
        self.assertEqual(self.code(), 3)

    def test_empty_or_long_app_is_exit_2(self) -> None:
        for app in ("", "x" * 81, 5, None):
            self.write_mac({"app": app, "title_contains": None})
            self.assertEqual(self.code(), 2, app)

    def test_title_contains_limits_and_unknown_keys_are_exit_2(self) -> None:
        for spec in (
            {"app": "Tidy", "title_contains": ""},
            {"app": "Tidy", "title_contains": "t" * 121},
            {"app": "Tidy", "title_contains": None, "region": [0, 0, 1, 1]},
        ):
            self.write_mac(spec)
            self.assertEqual(self.code(), 2, spec)

    def test_valid_spec_is_returned(self) -> None:
        self.write_mac({"app": "Tidy", "title_contains": "Inbox"})
        self.assertEqual(
            capture.load_mac(self.run_dir), {"app": "Tidy", "title_contains": "Inbox"}
        )


class Apps(unittest.TestCase):
    def test_sorted_unique_owner_names_and_no_titles(self) -> None:
        windows = [
            window(1, "Tidy", SECRET_TITLE),
            window(2, "Mail", "Inbox"),
            window(3, "Tidy", "Other"),
            window(4, "Dock", "x", layer=20),
        ]
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            capture.apps(lambda: (1, windows))
        self.assertEqual(out.getvalue(), "Mail\nTidy\n")


@unittest.skipUnless(sys.platform == "darwin", "needs macOS")
class Live(unittest.TestCase):
    def test_fixture_window_is_captured_and_read_by_vision(self) -> None:
        proc = subprocess.Popen(["osascript", "-l", "JavaScript", str(FIXTURE), "40"])
        self.addCleanup(proc.wait)
        self.addCleanup(proc.kill)
        listed = False
        for _ in range(50):
            _, windows = capture.list_windows()
            if any(w["name"] == "brag-plus capture test" for w in windows):
                listed = True
                break
            time.sleep(0.2)
        if not listed:
            self.skipTest("the fixture window is not listed with a readable title")
        tmp = Path(tempfile.mkdtemp(prefix="brag-capture-live-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        (tmp / "shots").mkdir()
        spec = {"app": "osascript", "title_contains": "brag-plus capture test"}
        (tmp / "shots" / "mac.json").write_text(json.dumps(spec))
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(capture.shot(tmp, "win"), 0)
        out = subprocess.run(
            ["osascript", "-l", "JavaScript", str(SKILL / "scripts" / "ocr.js")]
            + [str(tmp / "shots" / "win.png")],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        lines = [line["text"] for line in json.loads(out)[0]["lines"]]
        self.assertIn("Tidy capture fixture", lines)


if __name__ == "__main__":
    unittest.main()
