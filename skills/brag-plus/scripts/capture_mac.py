#!/usr/bin/env python3
"""Screenshot mode, macOS: capture one app window with screencapture and record it.

  capture_mac.py apps
      Owner names of the on-screen app windows, sorted, one per line. Never titles.
  capture_mac.py shot --run RUN --name NAME
      Read RUN/shots/mac.json ({"app": "Tidy", "title_contains": null}), pick the
      frontmost on-screen window of that app (owner name, case-insensitive; the title
      must contain title_contains when it is set), capture that window alone by its
      window id (no sound, no shadow), check the PNG is the window size at 1x or 2x and
      not blank, and record it in shots/shots.json with source mac.

Window titles are read in memory to match title_contains and to detect the Screen
Recording grant (another app's title is readable only when it is granted); they are
never printed or stored.

Exit codes: 0 ok, 1 failure (wrong capture size, tool error), 2 usage or invalid
mac.json, 3 missing input or tool, 4 Screen Recording not granted or blank capture,
5 no matching window. Standard library only; needs osascript, screencapture, ffmpeg.
"""

import argparse
import importlib.util
import json
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import Any

HERE = Path(__file__).resolve().parent
WINDOWS_JS = HERE / "windows.js"
LIST_TIMEOUT = 30
CAPTURE_TIMEOUT = 30
MIN_LUMA_RANGE = 10
SIZE_SLACK = 2  # points; window bounds can be 1 pt larger than the -o capture
APP_MAX, TITLE_MAX = 80, 120

GRANT_STEPS = """\
Screen Recording is not granted to the app that runs Claude Code. Steps:
  1. Open System Settings, Privacy and Security, Screen and System Audio Recording.
  2. Turn on the app that runs Claude Code (Terminal, iTerm, Warp or the Claude app).
  3. Quit that app and open it again; the grant applies only to a new start.
  4. macOS asks again after some weeks; then confirm the same switch again.
"""

Listing = tuple[int, list[dict[str, Any]]]
Lister = Callable[[], Listing]


class Stop(Exception):
    """End the run with an exit code; the message goes to stderr."""

    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code


def load_sibling(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(f"brag_{name}", HERE / f"{name}.py")
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {name}.py next to this script")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


shots = load_sibling("shots")
review = load_sibling("review")


def list_windows() -> Listing:
    """The script's own pid and the on-screen windows, front to back."""
    try:
        proc = subprocess.run(
            ["osascript", "-l", "JavaScript", str(WINDOWS_JS)],
            capture_output=True,
            text=True,
            timeout=LIST_TIMEOUT,
            check=False,
        )
    except FileNotFoundError as exc:
        raise Stop(3, "missing tool: osascript") from exc
    except subprocess.TimeoutExpired as exc:
        raise Stop(1, f"listing windows took longer than {LIST_TIMEOUT} s") from exc
    if proc.returncode != 0:
        raise Stop(1, f"listing windows failed: {proc.stderr.strip()[-200:]}")
    try:
        doc = json.loads(proc.stdout)
        return int(doc["self_pid"]), list(doc["windows"])
    except (ValueError, KeyError, TypeError) as exc:
        raise Stop(1, "windows.js printed something that is not a window list") from exc


def app_windows(windows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Layer-0 windows with a real size: the ones a user sees as app windows."""
    return [
        w
        for w in windows
        if w["layer"] == 0 and w["bounds"][2] > 0 and w["bounds"][3] > 0
    ]


def grant_ok(self_pid: int, windows: list[dict[str, Any]]) -> bool:
    """True when another process's window title is readable (else macOS hides it)."""
    return any(
        w["pid"] != self_pid and isinstance(w["name"], str) and w["name"] != ""
        for w in app_windows(windows)
    )


def choose_window(
    windows: list[dict[str, Any]], app: str, title_contains: str | None
) -> dict[str, Any] | None:
    """The frontmost matching window (the list is front to back), or None."""
    for w in app_windows(windows):
        if w["owner"].casefold() != app.casefold():
            continue
        if title_contains is not None and title_contains not in (w["name"] or ""):
            continue
        return w
    return None


def check_size(png: tuple[int, int], bounds: list[float]) -> int:
    """The scale (2 or 1) at which png equals the window bounds, within 2 pt."""
    for scale in (2, 1):
        if all(
            abs(have - round(want * scale)) <= SIZE_SLACK * scale
            for have, want in zip(png, bounds[2:], strict=True)
        ):
            return scale
    raise Stop(
        1,
        f"the capture is {png[0]}x{png[1]} px, not the window size "
        f"{round(bounds[2])}x{round(bounds[3])} at 1x or 2x",
    )


def load_mac(run: Path) -> dict[str, Any]:
    path = run / "shots" / "mac.json"
    if not path.is_file():
        raise Stop(3, f"missing shots/mac.json: {path}")
    try:
        spec = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise Stop(2, f"mac.json is not valid JSON: {exc}") from exc
    if not isinstance(spec, dict) or set(spec) - {"app", "title_contains"}:
        raise Stop(2, "mac.json: an object with app and title_contains only")
    app, title = spec.get("app"), spec.get("title_contains")
    if not isinstance(app, str) or not 1 <= len(app) <= APP_MAX:
        raise Stop(2, f"mac.json app: a string of 1 to {APP_MAX} characters")
    if title is not None and (
        not isinstance(title, str) or not 1 <= len(title) <= TITLE_MAX
    ):
        raise Stop(2, f"mac.json title_contains: null or 1 to {TITLE_MAX} characters")
    return {"app": app, "title_contains": title}


def apps(lister: Lister = list_windows) -> int:
    _, windows = lister()
    names = sorted({w["owner"] for w in app_windows(windows) if w["owner"]})
    print("\n".join(names))
    return 0


def screencapture(window_id: int, out: Path) -> None:
    """Window only: -l with the id, no sound (-x), no shadow (-o), PNG."""
    try:
        proc = subprocess.run(
            ["screencapture", "-x", "-o", "-t", "png", f"-l{window_id}", str(out)],
            capture_output=True,
            text=True,
            timeout=CAPTURE_TIMEOUT,
            check=False,
        )
    except FileNotFoundError as exc:
        raise Stop(3, "missing tool: screencapture") from exc
    except subprocess.TimeoutExpired as exc:
        raise Stop(1, f"screencapture took longer than {CAPTURE_TIMEOUT} s") from exc
    if proc.returncode != 0 or not out.is_file():
        raise Stop(
            4, f"screencapture failed: {proc.stderr.strip()[-200:]}\n{GRANT_STEPS}"
        )


def shot(run: Path, name: str, lister: Lister = list_windows) -> int:
    spec = load_mac(run)
    self_pid, windows = lister()
    if not grant_ok(self_pid, windows):
        raise Stop(4, GRANT_STEPS)
    window = choose_window(windows, spec["app"], spec["title_contains"])
    if window is None:
        names = sorted({w["owner"] for w in app_windows(windows) if w["owner"]})
        raise Stop(
            5,
            f"no on-screen window of {spec['app']} on this desktop; ask the user to "
            "open it here. Apps with windows: " + ", ".join(names),
        )
    out = (
        run / "shots" / f"capture-{name}.tmp.png"
    )  # screencapture refuses a dot-file name
    try:
        screencapture(window["id"], out)
        size = shots.png_size(out)
        scale = check_size(size, window["bounds"])
        try:
            low, high = review.luma_range(out)
        except (subprocess.CalledProcessError, ValueError) as exc:
            raise Stop(1, f"could not read the capture: {exc}") from exc
        if high - low < MIN_LUMA_RANGE:
            raise Stop(
                4, f"the capture is blank (Screen Recording may be off).\n{GRANT_STEPS}"
            )
        bounds = [round(window["bounds"][2]), round(window["bounds"][3])]
        shots.record_shot(run, name, out, "mac", scale, {"window": bounds})
    finally:
        out.unlink(missing_ok=True)
    print(f"capture_mac: {name} {size[0]}x{size[1]} px from {spec['app']}")
    return 0


def abs_dir(value: str) -> Path:
    path = Path(value)
    if not path.is_absolute() or not path.is_dir():
        raise argparse.ArgumentTypeError(f"not an absolute existing directory: {value}")
    return path


def shot_name(value: str) -> str:
    if not shots.SHOT_NAME.fullmatch(value):
        raise argparse.ArgumentTypeError(f"must match {shots.SHOT_NAME.pattern}")
    return value


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("apps")
    cmd_shot = sub.add_parser("shot")
    cmd_shot.add_argument("--run", type=abs_dir, required=True)
    cmd_shot.add_argument("--name", type=shot_name, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "apps":
            return apps()
        return shot(args.run, args.name)
    except (Stop, shots.Stop) as err:
        print(f"capture_mac: {err}", file=sys.stderr)
        return int(err.code)


if __name__ == "__main__":
    sys.exit(main())
