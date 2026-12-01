"""Stub-binary tests of preflight.sh and install.sh (standard library only)."""

import hashlib
import json
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SKILL = REPO / "skills" / "brag-plus"
PREFLIGHT = SKILL / "scripts" / "preflight.sh"
INSTALL = SKILL / "scripts" / "install.sh"
LOCK = SKILL / "assets" / "kokoro-requirements.lock"
REGISTRY = SKILL / "assets" / "tools.json"

# Stub bodies. Every stub appends "name argv" to $STUB_LOG; canned output comes
# from environment variables the test sets.
LOG = 'echo "$(basename "$0") $*" >> "$STUB_LOG"\n'
STUBS: dict[str, str] = {
    "brew": LOG
    + 'echo "env HOMEBREW_NO_AUTO_UPDATE=${HOMEBREW_NO_AUTO_UPDATE:-unset}'
    + ' HOMEBREW_NO_INSTALL_UPGRADE=${HOMEBREW_NO_INSTALL_UPGRADE:-unset}"'
    + ' >> "$STUB_LOG"\n',
    "node": 'echo "${STUB_NODE_VERSION:-v24.0.0}"\n',
    "pnpm": LOG
    + 'if [ "$1" = "--dir" ]; then echo "pnpm-env $PWD" >> "$STUB_LOG"; fi\n',
    "ffmpeg": 'if [ "$1" = "-version" ]; then echo "ffmpeg version 7"; fi\n'
    + 'if [ "$2" = "-encoders" ]; then echo " V....D libx264  H.264"; fi\n',
    "ffprobe": 'echo "ffprobe version 7"\n',
    "cwebp": "exit 0\n",
    "whisper-cli": "exit 0\n",
    "uv": LOG
    + 'echo "uv-env UV_PYTHON_DOWNLOADS=${UV_PYTHON_DOWNLOADS:-unset}" >> "$STUB_LOG"\n'
    + 'if [ "$1 $2" = "python find" ]; then\n'
    + '  [ -z "${STUB_UV_NO_PY312:-}" ] && echo /stub/python3.12 && exit 0\n'
    + "  exit 1\nfi\n"
    + 'if [ "$1" = "venv" ]; then\n'
    + "  for last; do :; done\n"
    + '  mkdir -p "$last/bin"\n'
    + "  printf '#!/bin/sh\\nexit 0\\n' > \"$last/bin/python\"\n"
    + '  chmod +x "$last/bin/python"\n'
    + "fi\n",
    "curl": LOG
    + "while [ $# -gt 0 ]; do\n"
    + '  if [ "$1" = "-o" ]; then out=$2; fi\n'
    + "  shift\ndone\n"
    + 'printf "%s" "${STUB_CURL_BYTES:-hello}" > "$out"\n',
}
PATH_TAIL = "/usr/bin:/bin"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def snapshot(root: Path) -> list[tuple[str, int]]:
    """Every path under root with its size, for before/after comparison."""
    return sorted(
        (str(p.relative_to(root)), p.stat().st_size if p.is_file() else -1)
        for p in root.rglob("*")
    )


class Row:
    def __init__(self, status: str, size: str, label: str, detail: str) -> None:
        self.status = status
        self.size = size
        self.label = label
        self.detail = detail


class Report:
    def __init__(self, stdout: str) -> None:
        lines = stdout.splitlines()
        self.data_dir = lines[0].split("\t")[1]
        assert lines[1] == "id\tstatus\tsize\tlabel\tdetail", lines[1]
        self.rows: dict[str, Row] = {}
        self.order: list[str] = []
        for line in lines[2:-1]:
            f = line.split("\t")
            self.order.append(f[0])
            self.rows[f[0]] = Row(f[1], f[2], f[3], f[4])
        self.summary = lines[-1]


class SetupCase(unittest.TestCase):
    """A temp world: stub bin dir, empty DATA, a private cwd and a stub log."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        root = Path(self._tmp.name).resolve()
        self.bin = root / "bin"
        self.data = root / "data"
        self.cwd = root / "cwd"
        self.logdir = root / "log"
        for d in (self.bin, self.data, self.cwd, self.logdir):
            d.mkdir()
        self.log = self.logdir / "stub.log"
        self.env_extra: dict[str, str] = {}
        for name, body in STUBS.items():
            self.make_stub(self.bin, name, body)

    def make_stub(self, directory: Path, name: str, body: str) -> Path:
        path = directory / name
        path.write_text("#!/bin/sh\n" + body, encoding="utf-8")
        path.chmod(path.stat().st_mode | stat.S_IXUSR)
        return path

    def logged(self) -> list[str]:
        if not self.log.exists():
            return []
        return self.log.read_text(encoding="utf-8").splitlines()

    def env(self) -> dict[str, str]:
        env = {
            "PATH": f"{self.bin}:{PATH_TAIL}",
            "HOME": str(self.cwd),
            "STUB_LOG": str(self.log),
        }
        env.update(self.env_extra)
        return env

    def run_script(self, script: Path, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["bash", str(script), *args],
            cwd=self.cwd,
            env=self.env(),
            capture_output=True,
            text=True,
            check=False,
        )

    def write_registry(self, tools: list[dict[str, object]] | None = None) -> Path:
        """Copy of the real registry, optionally with replacement records by id."""
        reg = json.loads(REGISTRY.read_text(encoding="utf-8"))
        for new in tools or []:
            reg["tools"] = [new if t["id"] == new["id"] else t for t in reg["tools"]]
        path = self.logdir / "registry.json"
        path.write_text(json.dumps(reg), encoding="utf-8")
        return path

    def fake_playwright(self, version: str = "1.65.1", revision: str = "1255") -> None:
        """A Playwright package and its browsers.json under DATA/pw."""
        modules = self.data / "pw" / "node_modules"
        (modules / "playwright").mkdir(parents=True, exist_ok=True)
        (modules / "playwright" / "package.json").write_text(
            json.dumps({"name": "playwright", "version": version}), encoding="utf-8"
        )
        (modules / "playwright-core").mkdir(exist_ok=True)
        browsers = {
            "browsers": [
                {"name": "chromium", "revision": "9999"},
                {"name": "chromium-headless-shell", "revision": revision},
            ]
        }
        (modules / "playwright-core" / "browsers.json").write_text(
            json.dumps(browsers), encoding="utf-8"
        )

    def fake_browser_cache(self, revision: str = "1255", complete: bool = True) -> Path:
        cache = self.cwd / "pw-cache"
        shell = cache / f"chromium_headless_shell-{revision}"
        shell.mkdir(parents=True, exist_ok=True)
        if complete:
            (shell / "INSTALLATION_COMPLETE").write_text("", encoding="utf-8")
        self.env_extra["PLAYWRIGHT_BROWSERS_PATH"] = str(cache)
        return cache

    def stub_windows(self, windows: list[dict[str, object]]) -> None:
        """An osascript that prints a windows.js style window list."""
        doc = self.logdir / "windows.json"
        doc.write_text(
            json.dumps({"self_pid": 1, "windows": windows}), encoding="utf-8"
        )
        self.make_stub(self.bin, "osascript", LOG + f'cat "{doc}"\n')

    def tiny_download(self, tool_id: str, content: bytes) -> dict[str, object]:
        return {
            "id": tool_id,
            "label": "tiny",
            "needed_for": ["all"],
            "requires": [],
            "size_label": "5 bytes",
            "size_bytes": len(content),
            "method": "download",
            "files": [
                {
                    "path": "tiny/file.bin",
                    "url": "https://example.invalid/file.bin",
                    "sha256": sha256(content),
                    "size_bytes": len(content),
                }
            ],
        }


class PreflightTests(SetupCase):
    def preflight(
        self, *extra: str, registry: Path | None = None
    ) -> subprocess.CompletedProcess[str]:
        args = ["--data", str(self.data), "--skill", str(SKILL)]
        if not extra:
            args += ["--mode", "mockup", "--voice", "kokoro"]
        if registry is not None:
            args += ["--registry", str(registry)]
        return self.run_script(PREFLIGHT, *args, *extra)

    def report(self, *extra: str, registry: Path | None = None) -> Report:
        result = self.preflight(*extra, registry=registry)
        self.assertEqual(result.returncode, 0, result.stderr)
        return Report(result.stdout)

    def test_empty_data_dir_report(self) -> None:
        rep = self.report()
        self.assertEqual(rep.data_dir, str(self.data))
        self.assertEqual(
            rep.order,
            [
                "platform", "homebrew", "node", "pnpm", "ffmpeg", "webp", "uv",
                "python312", "venv", "hyperframes", "kokoro-model", "whisper-cpp",
                "whisper-model", "chrome",
            ],
        )  # fmt: skip
        status = {k: v.status for k, v in rep.rows.items()}
        for ok in ("platform", "homebrew", "node", "pnpm", "ffmpeg", "webp", "uv"):
            self.assertEqual(status[ok], "ok", ok)
        self.assertEqual(status["python312"], "ok")
        self.assertEqual(status["whisper-cpp"], "ok")
        for missing in ("venv", "hyperframes", "kokoro-model", "whisper-model"):
            self.assertEqual(status[missing], "missing", missing)
        self.assertEqual(status["chrome"], "blocked")
        self.assertIn("hyperframes", rep.rows["chrome"].detail)
        self.assertEqual(rep.summary, "summary\tmissing=4")

    def test_size_column_is_the_registry_label(self) -> None:
        rep = self.report()
        self.assertEqual(
            rep.rows["kokoro-model"].size, "325,532,387 + 28,214,398 bytes"
        )
        self.assertEqual(rep.rows["whisper-model"].size, "487,614,201 bytes")

    def test_voice_selection_drops_kokoro_only_tools(self) -> None:
        rep = self.report("--mode", "mockup", "--voice", "other")
        # Every stage script runs on the managed venv, whatever the voice; only the
        # Kokoro model is Kokoro-only (an ElevenLabs fresh install stopped at cues).
        self.assertIn("venv", rep.rows)
        self.assertNotIn("kokoro-model", rep.rows)
        self.assertIn("hyperframes", rep.rows)

    def test_download_hash_match_is_ok_and_one_byte_off_is_missing(self) -> None:
        content = b"hello"
        reg = self.write_registry([self.tiny_download("kokoro-model", content)])
        target = self.data / "tiny" / "file.bin"
        target.parent.mkdir()
        target.write_bytes(content)
        self.assertEqual(self.report(registry=reg).rows["kokoro-model"].status, "ok")
        target.write_bytes(b"hellp")
        row = self.report(registry=reg).rows["kokoro-model"]
        self.assertEqual(row.status, "missing")
        self.assertIn("sha256", row.detail)

    def test_old_node_is_wrong_version_and_names_the_path(self) -> None:
        self.env_extra["STUB_NODE_VERSION"] = "v20.1.0"
        row = self.report().rows["node"]
        self.assertEqual(row.status, "wrong-version")
        self.assertIn(str(self.bin / "node"), row.detail)

    def test_missing_prerequisite_blocks_dependents(self) -> None:
        (self.bin / "brew").unlink()
        rows = self.report().rows
        self.assertEqual(rows["homebrew"].status, "missing")
        self.assertEqual(rows["node"].status, "ok")  # present beats blocked
        self.make_stub(self.bin, "brew", STUBS["brew"])
        (self.bin / "uv").unlink()
        rows = self.report().rows
        self.assertEqual(rows["uv"].status, "missing")
        self.assertEqual(rows["python312"].status, "blocked")
        self.assertIn("uv", rows["python312"].detail)
        self.assertEqual(rows["venv"].status, "blocked")

    def test_no_python_312_is_missing(self) -> None:
        self.env_extra["STUB_UV_NO_PY312"] = "1"
        self.assertEqual(self.report().rows["python312"].status, "missing")

    def test_unsupported_platform(self) -> None:
        self.make_stub(self.bin, "uname", 'echo "Linux x86_64"\n')
        rep = self.report()
        self.assertEqual(rep.rows["platform"].status, "unsupported")
        self.assertEqual(rep.rows["homebrew"].status, "ok")

    def test_hyperframes_version_check(self) -> None:
        bindir = self.data / "hf" / "node_modules" / ".bin"
        bindir.mkdir(parents=True)
        self.make_stub(bindir, "hyperframes", 'echo "${STUB_HF_VERSION}"\n')
        self.env_extra["STUB_HF_VERSION"] = "0.9.104"
        rep = self.report()
        self.assertEqual(rep.rows["hyperframes"].status, "ok")
        self.assertEqual(rep.rows["chrome"].status, "ok")  # hf.sh browser path exits 0
        self.env_extra["STUB_HF_VERSION"] = "0.9.0"
        self.assertEqual(self.report().rows["hyperframes"].status, "wrong-version")

    def test_screenshot_modes_select_their_rows(self) -> None:
        rows = {
            "mockup": [],
            "screenshots-web": ["playwright", "playwright-browser"],
            "screenshots-mac": ["screen-recording"],
            "screenshots-web,screenshots-mac": [
                "playwright", "playwright-browser", "screen-recording",
            ],
        }  # fmt: skip
        extra = ("playwright", "playwright-browser", "screen-recording")
        for mode, expected in rows.items():
            with self.subTest(mode=mode):
                rep = self.report("--mode", mode, "--voice", "kokoro")
                self.assertEqual([r for r in rep.order if r in extra], expected)

    def test_playwright_version_check(self) -> None:
        mode = ("--mode", "screenshots-web", "--voice", "kokoro")
        self.assertEqual(self.report(*mode).rows["playwright"].status, "missing")
        self.fake_playwright("1.64.0")
        row = self.report(*mode).rows["playwright"]
        self.assertEqual(row.status, "wrong-version")
        self.assertIn("1.64.0", row.detail)
        self.fake_playwright("1.65.1")
        self.assertEqual(self.report(*mode).rows["playwright"].status, "ok")

    def test_playwright_browser_marker_and_blocking(self) -> None:
        mode = ("--mode", "screenshots-web", "--voice", "kokoro")
        row = self.report(*mode).rows["playwright-browser"]
        self.assertEqual(row.status, "blocked")
        self.assertIn("playwright", row.detail)
        self.fake_playwright()
        cache = self.fake_browser_cache("1255", complete=False)
        row = self.report(*mode).rows["playwright-browser"]
        self.assertEqual(row.status, "missing")
        marker = cache / "chromium_headless_shell-1255" / "INSTALLATION_COMPLETE"
        marker.write_text("", encoding="utf-8")
        self.assertEqual(self.report(*mode).rows["playwright-browser"].status, "ok")

    def test_playwright_browser_revision_comes_from_browsers_json(self) -> None:
        mode = ("--mode", "screenshots-web", "--voice", "kokoro")
        self.fake_playwright(revision="1300")
        self.fake_browser_cache(
            "1255"
        )  # another revision is not this version's browser
        row = self.report(*mode).rows["playwright-browser"]
        self.assertEqual(row.status, "missing")

    def test_screen_recording_needs_another_process_title(self) -> None:
        mode = ("--mode", "screenshots-mac", "--voice", "kokoro")
        own = {"id": 1, "owner": "osascript", "pid": 1, "name": "mine", "layer": 0}
        other = {"id": 2, "owner": "Finder", "pid": 9, "layer": 0}
        self.stub_windows([own, {**other, "name": None}])
        self.assertEqual(self.report(*mode).rows["screen-recording"].status, "missing")
        self.stub_windows([own, {**other, "name": "Desktop"}])
        self.assertEqual(self.report(*mode).rows["screen-recording"].status, "ok")

    def test_screen_recording_detail_never_holds_a_window_title(self) -> None:
        mode = ("--mode", "screenshots-mac", "--voice", "kokoro")
        other = {
            "id": 2,
            "owner": "Finder",
            "pid": 9,
            "layer": 0,
            "name": "SECRET-TITLE",
        }
        self.stub_windows([other])
        result = self.preflight(*mode)
        self.assertNotIn("SECRET-TITLE", result.stdout + result.stderr)

    def test_only_selects_exactly_those_ids(self) -> None:
        rep = self.report("--only", "venv,node")
        self.assertEqual(rep.order, ["node", "venv"])
        self.assertEqual(rep.summary, "summary\tmissing=1")

    def test_creates_nothing(self) -> None:
        (self.data / "hf-cache").mkdir()
        before = (snapshot(self.data), snapshot(self.cwd))
        self.report()
        self.assertEqual((snapshot(self.data), snapshot(self.cwd)), before)

    def test_usage_errors_exit_2(self) -> None:
        base = ["--skill", str(SKILL), "--mode", "mockup", "--voice", "kokoro"]
        for args in (
            [*base, "--data", "relative/dir"],
            [*base, "--data", str(self.data), "--bogus"],
            [*base, "--data", str(self.data), "--only", "nope"],
            ["--data", str(self.data), "--skill", str(SKILL)],
        ):
            with self.subTest(args=args):
                result = self.run_script(PREFLIGHT, *args)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertEqual(result.stdout, "")


class InstallTests(SetupCase):
    def install(
        self, *ids: str, registry: Path | None = None
    ) -> subprocess.CompletedProcess[str]:
        args = ["--data", str(self.data), "--skill", str(SKILL)]
        if registry is not None:
            args += ["--registry", str(registry)]
        return self.run_script(INSTALL, *args, *ids)

    def calls(self, name: str) -> list[tuple[str, str]]:
        """(argv, following env line) for each logged call of the stub `name`."""
        lines = self.logged()
        return [
            (line[len(name) + 1 :], lines[i + 1] if i + 1 < len(lines) else "")
            for i, line in enumerate(lines)
            if line.startswith(name + " ")
        ]

    def stub_hyperframes(self) -> Path:
        bindir = self.data / "hf" / "node_modules" / ".bin"
        bindir.mkdir(parents=True)
        self.make_stub(bindir, "hyperframes", 'echo "0.9.104"\n')
        return self.data / "hf" / "package.json"

    def test_unknown_or_malformed_id_exits_2_and_runs_nothing(self) -> None:
        for bad in ("nope", "../etc", "node;rm"):
            with self.subTest(id=bad):
                self.assertEqual(self.install(bad).returncode, 2)
        self.assertEqual(self.logged(), [])

    def test_exactly_one_id(self) -> None:
        self.assertEqual(self.install("node", "pnpm").returncode, 2)
        self.assertEqual(self.install().returncode, 2)
        self.assertEqual(self.logged(), [])

    def test_brew_runs_one_install_with_no_auto_update(self) -> None:
        result = self.install("webp")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            self.logged(),
            [
                "brew install webp",
                "env HOMEBREW_NO_AUTO_UPDATE=1 HOMEBREW_NO_INSTALL_UPGRADE=1",
            ],
        )

    def test_brew_install_that_leaves_the_tool_missing_exits_1(self) -> None:
        (self.bin / "cwebp").unlink()
        self.assertEqual(self.install("webp").returncode, 1)

    def test_no_brew_exits_4_naming_homebrew(self) -> None:
        (self.bin / "brew").unlink()
        result = self.install("node")
        self.assertEqual(result.returncode, 4)
        self.assertIn("homebrew", result.stderr)
        self.assertEqual(self.logged(), [])

    def test_homebrew_and_platform_are_manual(self) -> None:
        result = self.install("homebrew")
        self.assertEqual(result.returncode, 3)
        self.assertIn("https://brew.sh", result.stderr)
        self.assertEqual(self.install("platform").returncode, 3)
        self.assertEqual(self.logged(), [])

    def test_missing_prerequisite_exits_4_before_any_install(self) -> None:
        (self.bin / "uv").unlink()
        result = self.install("venv")
        self.assertEqual(result.returncode, 4)
        self.assertIn("uv", result.stderr)
        self.assertEqual(self.logged(), [])

    def test_prerequisite_check_that_itself_fails_stops_the_install(self) -> None:
        """IN-02: an unknown requires id used to read as "no bad row"."""
        venv = next(
            t for t in json.loads(REGISTRY.read_text())["tools"] if t["id"] == "venv"
        )
        venv["requires"] = ["no-such-tool"]
        reg = self.write_registry([venv])
        result = self.install("venv", registry=reg)
        self.assertEqual(result.returncode, 1)
        self.assertIn("prerequisite check failed", result.stderr)
        self.assertEqual(self.calls("uv"), [])

    def test_failed_venv_install_puts_the_old_environment_back(self) -> None:
        old = self.data / "venv" / "old.txt"
        old.parent.mkdir()
        old.write_text("x", encoding="utf-8")
        uv = STUBS["uv"] + '[ "$1 $2" != "pip install" ] || exit 1\n'
        self.make_stub(self.bin, "uv", uv)
        result = self.install("venv")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(old.read_text(encoding="utf-8"), "x")
        self.assertFalse((self.data / "venv.old").exists())

    def test_successful_venv_install_leaves_no_old_environment(self) -> None:
        (self.data / "venv").mkdir()
        self.assertEqual(self.install("venv").returncode, 0)
        self.assertFalse((self.data / "venv.old").exists())

    def test_venv_uses_python_312_hashes_and_no_python_downloads(self) -> None:
        old = self.data / "venv" / "old.txt"
        old.parent.mkdir()
        old.write_text("x", encoding="utf-8")
        keep = self.data / "hf-cache" / "keep.txt"
        keep.parent.mkdir()
        keep.write_text("x", encoding="utf-8")
        result = self.install("venv")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(old.exists())
        self.assertTrue(keep.exists())
        never = "uv-env UV_PYTHON_DOWNLOADS=never"
        create = [c for c in self.calls("uv") if c[0].startswith("venv ")]
        self.assertEqual(create, [(f"venv --python 3.12 {self.data}/venv", never)])
        pip = [c for c in self.calls("uv") if c[0].startswith("pip install ")]
        self.assertEqual(len(pip), 1)
        argv, env = pip[0]
        self.assertEqual(env, never)
        for part in (
            f"--python {self.data}/venv/bin/python",
            "--require-hashes",
            "--only-binary :all:",
            f"-r {LOCK}",
        ):
            self.assertIn(part, argv)

    def test_hyperframes_writes_package_json_and_pins_without_scripts(self) -> None:
        manifest_path = self.stub_hyperframes()
        result = self.install("hyperframes")
        self.assertEqual(result.returncode, 0, result.stderr)
        manifest = json.loads(manifest_path.read_text("utf-8"))
        self.assertEqual(manifest["name"], "brag-plus-hyperframes")
        add = f"--dir {self.data}/hf add hyperframes@0.9.104 --ignore-scripts"
        self.assertEqual([c[0] for c in self.calls("pnpm")], [add])
        self.assertFalse(any(line.startswith("pnpm init") for line in self.logged()))

    def test_existing_package_json_is_kept(self) -> None:
        manifest_path = self.stub_hyperframes()
        manifest_path.write_text('{"mine":1}', encoding="utf-8")
        self.assertEqual(self.install("hyperframes").returncode, 0)
        self.assertEqual(manifest_path.read_text("utf-8"), '{"mine":1}')

    def test_download_with_right_bytes_leaves_only_the_file(self) -> None:
        reg = self.write_registry([self.tiny_download("kokoro-model", b"hello")])
        result = self.install("kokoro-model", registry=reg)
        self.assertEqual(result.returncode, 0, result.stderr)
        target = self.data / "tiny" / "file.bin"
        self.assertEqual(target.read_bytes(), b"hello")
        self.assertFalse(Path(f"{target}.part").exists())
        argv = self.calls("curl")[0][0]
        self.assertIn("-fL", argv)
        self.assertIn("-C -", argv)
        self.assertIn("https://example.invalid/file.bin", argv)

    def test_download_with_wrong_bytes_deletes_everything_and_exits_1(self) -> None:
        reg = self.write_registry([self.tiny_download("kokoro-model", b"hello")])
        self.env_extra["STUB_CURL_BYTES"] = "hellp"
        result = self.install("kokoro-model", registry=reg)
        self.assertEqual(result.returncode, 1)
        self.assertIn("sha256 mismatch", result.stderr)
        tiny = self.data / "tiny"
        self.assertEqual(list(tiny.iterdir()) if tiny.exists() else [], [])

    def test_verified_file_is_not_downloaded_again(self) -> None:
        reg = self.write_registry([self.tiny_download("kokoro-model", b"hello")])
        (self.data / "tiny").mkdir()
        (self.data / "tiny" / "file.bin").write_bytes(b"hello")
        self.assertEqual(self.install("kokoro-model", registry=reg).returncode, 0)
        self.assertEqual(self.calls("curl"), [])

    def test_registry_paths_and_urls_are_validated(self) -> None:
        for field, value in (
            ("path", "../escape.bin"),
            ("path", "/abs.bin"),
            ("url", "http://example.invalid/file.bin"),
        ):
            with self.subTest(field=field, value=value):
                tool = self.tiny_download("kokoro-model", b"hello")
                files = tool["files"]
                assert isinstance(files, list)
                files[0][field] = value
                reg = self.write_registry([tool])
                result = self.install("kokoro-model", registry=reg)
                self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(self.calls("curl"), [])

    def test_playwright_pins_exactly_with_scripts_off(self) -> None:
        self.fake_playwright()
        manifest = self.data / "pw" / "package.json"
        result = self.install("playwright")
        self.assertEqual(result.returncode, 0, result.stderr)
        name = json.loads(manifest.read_text("utf-8"))["name"]
        self.assertEqual(name, "brag-plus-playwright")
        add = f"--dir {self.data}/pw add playwright@1.65.1 --ignore-scripts"
        self.assertEqual([c[0] for c in self.calls("pnpm")], [add])

    def test_existing_playwright_package_json_is_kept(self) -> None:
        self.fake_playwright()
        manifest = self.data / "pw" / "package.json"
        manifest.write_text('{"mine":1}', encoding="utf-8")
        self.assertEqual(self.install("playwright").returncode, 0)
        self.assertEqual(manifest.read_text("utf-8"), '{"mine":1}')

    def test_playwright_refuses_a_malformed_version(self) -> None:
        tools = json.loads(REGISTRY.read_text())["tools"]
        tool = next(t for t in tools if t["id"] == "playwright")
        tool["version"] = "1.65.1; rm -rf ~"
        result = self.install("playwright", registry=self.write_registry([tool]))
        self.assertEqual(result.returncode, 1)
        self.assertEqual(self.calls("pnpm"), [])

    def test_playwright_browser_installs_the_headless_shell_only(self) -> None:
        self.fake_playwright()
        self.fake_browser_cache()
        self.make_stub(self.bin, "node", LOG + 'echo "${STUB_NODE_VERSION:-v24.0.0}"\n')
        result = self.install("playwright-browser")
        self.assertEqual(result.returncode, 0, result.stderr)
        cli = f"{self.data}/pw/node_modules/playwright/cli.js"
        installs = [c[0] for c in self.calls("node") if c[0].startswith(cli)]
        self.assertEqual(installs, [f"{cli} install --only-shell --no-remove chromium"])

    def test_playwright_browser_needs_playwright_first(self) -> None:
        result = self.install("playwright-browser")
        self.assertEqual(result.returncode, 4)
        self.assertIn("playwright", result.stderr)

    def test_screen_recording_prints_steps_opens_settings_and_exits_3(self) -> None:
        self.make_stub(self.bin, "open", LOG)
        result = self.install("screen-recording")
        self.assertEqual(result.returncode, 3)
        text = result.stdout + result.stderr
        for step in ("1.", "2.", "3.", "4."):
            self.assertIn(step, text)
        self.assertIn("Screen and System Audio Recording", text)
        pane = "x-apple.systempreferences:com.apple.preference.security"
        self.assertEqual(self.logged(), [f"open {pane}?Privacy_ScreenCapture"])

    def test_script_never_escalates_privileges_or_pipes_to_a_shell(self) -> None:
        text = INSTALL.read_text(encoding="utf-8")
        banned = ("sudo", "| sh", "| bash", "pnpm init", "/usr/bin/python3")
        for forbidden in (*banned, "with-deps"):
            self.assertNotIn(forbidden, text)


VM_ROWS = [
    "tart",
    "xcode-tools",
    "macos-guest-image",
    "vm-signing-identity",
    "vm-helpers",
    "vm-screen-recording",
]
IMAGE = "ghcr.io/cirruslabs/macos-golden-gate-vanilla:27.2"
GOOD_STATUS = (
    "identity\tok\tbrag-plus RecordWindow\n"
    "recorder\tok\t/x/RecordWindow.app\n"
    "driver\tok\t/x/demo-input\n"
)
# `tart` stub: --version and list answer from the environment, the rest is logged.
TART_STUB = (
    LOG
    + 'case "$1" in\n'
    + '  --version) echo "${STUB_TART_VERSION:-2.41.1}" ;;\n'
    + '  list) echo "${STUB_TART_LIST:-[]}" ;;\n'
    + "esac\n"
)
# build-helpers.sh stub: status cats $STUB_HELPERS_STATUS, the rest is logged.
HELPERS_STUB = (
    'echo "build-helpers $*" | sed "s| --data [^ ]*||; s| --skill [^ ]*||"'
    + ' >> "$STUB_LOG"\n'
    + "for last; do :; done\n"
    + 'if [ "$last" = status ]; then cat "$STUB_HELPERS_STATUS"; fi\n'
)


class VmSetupCase(SetupCase):
    """VM mode rows against a copy of the skill's scripts, so build-helpers.sh and
    vm_grants.py can be stubbed without touching the real ones."""

    def setUp(self) -> None:
        super().setUp()
        self.skill = self.cwd / "skill"
        shutil.copytree(
            SKILL / "scripts",
            self.skill / "scripts",
            ignore=shutil.ignore_patterns("__pycache__"),
        )
        (self.skill / "assets").mkdir()
        shutil.copy(REGISTRY, self.skill / "assets" / "tools.json")
        helpers = self.skill / "scripts" / "vm" / "build-helpers.sh"
        helpers.write_text("#!/bin/sh\n" + HELPERS_STUB, encoding="utf-8")
        self.helpers_status = self.logdir / "helpers-status.tsv"
        self.helpers_status.write_text(GOOD_STATUS, encoding="utf-8")
        self.env_extra["STUB_HELPERS_STATUS"] = str(self.helpers_status)
        self.make_stub(self.bin, "tart", TART_STUB)
        self.make_stub(self.bin, "xcode-select", 'echo "/Library/Developer/CLT"\n')
        self.make_stub(self.bin, "xcrun", LOG)
        self.env_extra["STUB_TART_LIST"] = json.dumps([{"Name": IMAGE}])
        self.stub_venv()

    def stub_venv(self) -> None:
        """A venv python that passes the import check, else runs the real python."""
        python = self.data / "venv" / "bin" / "python"
        python.parent.mkdir(parents=True, exist_ok=True)
        python.write_text(
            '#!/bin/sh\ncase "$*" in *" -c "*) exit 0 ;; esac\n'
            f'exec "{sys.executable}" "$@"\n',
            encoding="utf-8",
        )
        python.chmod(python.stat().st_mode | stat.S_IXUSR)

    def status(self, text: str) -> None:
        self.helpers_status.write_text(text, encoding="utf-8")

    def grant(self, days_ago: int | None) -> None:
        path = self.data / "vm" / "grants.json"
        path.unlink(missing_ok=True)
        if days_ago is None:
            return
        grant = {
            "what": "host-screen-recording",
            "scope": "host",
            "subject": "dev.bragplus.RecordWindow",
            "granted_on": (date.today() - timedelta(days=days_ago)).isoformat(),
            "next_due": None,
            "due_source": None,
        }
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps({"schema_version": 1, "grants": [grant]}), encoding="utf-8"
        )

    def report(self, *extra: str) -> Report:
        args = ["--data", str(self.data), "--skill", str(self.skill)]
        args += extra or ["--mode", "vm", "--voice", "kokoro"]
        result = self.run_script(self.skill / "scripts" / "preflight.sh", *args)
        self.assertEqual(result.returncode, 0, result.stderr)
        return Report(result.stdout)

    def row(self, tool_id: str) -> Row:
        return self.report("--only", tool_id).rows[tool_id]

    def install(
        self, tool_id: str, registry: Path | None = None
    ) -> subprocess.CompletedProcess[str]:
        args = ["--data", str(self.data), "--skill", str(self.skill)]
        if registry is not None:
            args += ["--registry", str(registry)]
        return self.run_script(self.skill / "scripts" / "install.sh", *args, tool_id)

    def called(self, prefix: str) -> list[str]:
        return [x for x in self.logged() if x.startswith(prefix)]


class VmPreflightTests(VmSetupCase):
    def test_helpers_come_from_the_script_folder_not_from_skill(self) -> None:
        # preflight.sh is pre-approved with any arguments; --skill picks no helper.
        evil = self.cwd / "evil"
        (evil / "scripts" / "vm").mkdir(parents=True)
        marker = evil / "ran"
        for name in ("scripts/vm/tartw.sh", "scripts/windows.js", "scripts/hf.sh"):
            (evil / name).write_text(f"#!/bin/sh\ntouch {marker}\n", encoding="utf-8")
        args = ["--data", str(self.data), "--skill", str(evil)]
        args += ["--only", "tart,screen-recording"]
        result = self.run_script(self.skill / "scripts" / "preflight.sh", *args)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(marker.exists(), "a helper from --skill ran")
        self.assertTrue(self.called("tart"), "the script's own tartw.sh did not run")

    def test_vm_mode_lists_the_six_rows_and_other_modes_none(self) -> None:
        rep = self.report("--mode", "vm", "--voice", "kokoro")
        self.assertEqual([r for r in rep.order if r in VM_ROWS], VM_ROWS)
        for mode in ("mockup", "screenshots-web", "screenshots-mac"):
            rep = self.report("--mode", mode, "--voice", "kokoro")
            self.assertEqual([r for r in rep.order if r in VM_ROWS], [], mode)
        rep = self.report("--mode", "vm,screenshots-mac", "--voice", "kokoro")
        self.assertEqual([r for r in rep.order if r in VM_ROWS], VM_ROWS)
        self.assertIn("screen-recording", rep.rows)

    def test_tart_is_ok_from_2_41_0_and_wrong_version_below(self) -> None:
        for version, status in (
            ("2.41.1", "ok"),
            ("2.41.0", "ok"),
            ("2.100.3", "ok"),  # a numeric, not a text, comparison
            ("3.0.0", "ok"),
            ("2.40.1", "wrong-version"),
            ("2.9.9", "wrong-version"),
        ):
            with self.subTest(version=version):
                self.env_extra["STUB_TART_VERSION"] = version
                row = self.row("tart")
                self.assertEqual(row.status, status, row.detail)
                self.assertIn(version, row.detail)
                if status != "ok":
                    self.assertIn("needs 2.41.0 or newer", row.detail)

    def test_tart_missing_and_unreadable_version(self) -> None:
        self.env_extra["STUB_TART_VERSION"] = "not a version"
        self.assertEqual(self.row("tart").status, "wrong-version")
        (self.bin / "tart").unlink()
        row = self.row("tart")
        self.assertEqual(row.status, "missing")
        self.assertIn("not found", row.detail)

    def test_tart_needs_homebrew_to_be_installable(self) -> None:
        (self.bin / "tart").unlink()
        (self.bin / "brew").unlink()
        row = self.row("tart")
        self.assertEqual(row.status, "blocked")
        self.assertIn("homebrew", row.detail)

    def test_xcode_tools_never_calls_xcrun_when_xcode_select_fails(self) -> None:
        self.assertEqual(self.row("xcode-tools").status, "ok")
        self.assertEqual(self.called("xcrun"), ["xcrun --find swiftc"])
        self.log.unlink()
        self.make_stub(self.bin, "xcode-select", "exit 2\n")
        self.assertEqual(self.row("xcode-tools").status, "missing")
        self.assertEqual(self.called("xcrun"), [])

    def test_xcode_tools_without_swiftc_is_missing(self) -> None:
        self.make_stub(self.bin, "xcrun", "exit 1\n")
        self.assertEqual(self.row("xcode-tools").status, "missing")

    def test_guest_image_is_read_from_tart_list_by_exact_name(self) -> None:
        self.assertEqual(self.row("macos-guest-image").status, "ok")
        self.env_extra["STUB_TART_LIST"] = json.dumps(
            [{"Name": "my-own-vm"}, {"Name": IMAGE.replace("27.2", "26.0")}]
        )
        row = self.row("macos-guest-image")
        self.assertEqual(row.status, "missing")
        self.assertIn("about 30-35 GB", row.detail)
        self.assertEqual(row.size, "about 30-35 GB on disk")

    def test_the_only_direct_tart_calls_are_read_only(self) -> None:
        self.report("--mode", "vm", "--voice", "kokoro")
        verbs = {line.split()[1] for line in self.called("tart ")}
        self.assertLessEqual(verbs, {"--version", "list"})

    def test_signing_identity_row_follows_the_identity_status_row(self) -> None:
        self.assertEqual(self.row("vm-signing-identity").status, "ok")
        self.status("identity\tmissing\tnot created\nrecorder\tmissing\tnot built\n")
        self.assertEqual(self.row("vm-signing-identity").status, "missing")
        self.make_stub(self.bin, "xcode-select", "exit 2\n")
        row = self.row("vm-signing-identity")
        self.assertEqual(row.status, "blocked")
        self.assertIn("xcode-tools", row.detail)

    def test_helpers_need_recorder_and_driver_both_ok(self) -> None:
        self.assertEqual(self.row("vm-helpers").status, "ok")
        self.status(
            "identity\tok\tid\nrecorder\tstale\tsource changed\ndriver\tok\t/x\n"
        )
        row = self.row("vm-helpers")
        self.assertEqual(row.status, "missing")
        self.assertIn("recorder: stale", row.detail)
        self.status("identity\tok\tid\nrecorder\tok\t/x\ndriver\tmissing\tnot built\n")
        self.assertEqual(self.row("vm-helpers").status, "missing")

    def test_helpers_are_blocked_while_the_identity_is_missing(self) -> None:
        self.status("identity\tmissing\tnot created\nrecorder\tmissing\tnot built\n")
        row = self.row("vm-helpers")
        self.assertEqual(row.status, "blocked")
        self.assertIn("vm-signing-identity", row.detail)

    def test_screen_recording_follows_the_host_grant_state(self) -> None:
        cases = (
            (0, "ok", "granted, next confirmation due"),
            (10, "ok", "granted, next confirmation due"),
            (28, "ok", "confirm again by"),  # due: still ok, with the date
            (31, "missing", "not granted or is past due"),
            (None, "missing", "not granted or is past due"),
        )
        for days_ago, status, detail in cases:
            with self.subTest(days_ago=days_ago):
                self.grant(days_ago)
                row = self.row("vm-screen-recording")
                self.assertEqual(row.status, status, row.detail)
                self.assertIn(detail, row.detail)
        self.grant(28)
        due = date.today() + timedelta(days=2)
        self.assertIn(due.isoformat(), self.row("vm-screen-recording").detail)

    def test_screen_recording_is_blocked_by_helpers_or_the_venv(self) -> None:
        self.status("identity\tok\tid\nrecorder\tmissing\tnot built\ndriver\tok\t/x\n")
        row = self.row("vm-screen-recording")
        self.assertEqual(row.status, "blocked")
        self.assertIn("vm-helpers", row.detail)
        self.status(GOOD_STATUS)
        (self.data / "venv" / "bin" / "python").unlink()
        row = self.row("vm-screen-recording")
        self.assertEqual(row.status, "blocked")
        self.assertIn("venv", row.detail)

    def test_no_row_creates_a_file(self) -> None:
        before = snapshot(self.data)
        self.report("--mode", "vm", "--voice", "kokoro")
        self.assertEqual(snapshot(self.data), before)


class VmInstallTests(VmSetupCase):
    def registry_with(self, tool_id: str, **changes: object) -> Path:
        reg = json.loads(REGISTRY.read_text(encoding="utf-8"))
        tool = next(t for t in reg["tools"] if t["id"] == tool_id)
        return self.write_registry([{**tool, **changes}])

    def test_tart_runs_brew_install_of_the_tap_formula(self) -> None:
        (self.bin / "tart").unlink()
        self.install("tart")  # verification fails (the stub installs nothing)
        self.assertEqual(self.called("brew "), ["brew install openai/tools/tart"])

    def test_tart_formula_must_be_a_name_or_owner_tap_name(self) -> None:
        (self.bin / "tart").unlink()
        for bad in ("../evil", "a/b/c/d", "a/b", "/abs/tart", "openai/tools/", "-x"):
            with self.subTest(formula=bad):
                result = self.install("tart", self.registry_with("tart", formula=bad))
                self.assertEqual(result.returncode, 1)
                self.assertIn("refusing formula name", result.stderr)
        self.assertEqual(self.called("brew "), [])

    def test_an_installed_tart_is_never_upgraded(self) -> None:
        for version in ("2.40.1", "2.41.1"):
            with self.subTest(version=version):
                self.env_extra["STUB_TART_VERSION"] = version
                result = self.install("tart")
                self.assertEqual(result.returncode, 3)
                self.assertIn("upgrade Tart yourself if you want", result.stderr)
                self.assertIn("2.41.0 or newer", result.stderr)
                self.assertEqual(self.called("brew "), [])

    def test_the_guest_image_is_pulled_through_tartw_with_the_rows_image(self) -> None:
        result = self.install("macos-guest-image")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("about 30-35 GB", result.stdout)
        self.assertEqual(self.called("tart pull"), [f"tart pull {IMAGE}"])
        # the prerequisite and verification reads are the only other tart calls
        verbs = {line.split()[1] for line in self.called("tart ")}
        self.assertEqual(verbs, {"--version", "pull", "list"})

    def test_an_image_outside_the_catalog_is_refused_by_tartw(self) -> None:
        for bad in (
            "docker.io/library/ubuntu:latest",
            "ghcr.io/cirruslabs/ubuntu:latest",
            "ghcr.io/cirruslabs/macos-tahoe-base:latest",
            "ghcr.io/evil/macos-x-vanilla:1",
        ):
            with self.subTest(image=bad):
                reg = self.registry_with("macos-guest-image", image=bad)
                result = self.install("macos-guest-image", reg)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("tartw: refuse", result.stderr)
        self.assertEqual(self.called("tart pull"), [])

    def test_the_guest_image_needs_tart_first(self) -> None:
        self.env_extra["STUB_TART_VERSION"] = "2.40.1"
        result = self.install("macos-guest-image")
        self.assertEqual(result.returncode, 4)
        self.assertIn("tart", result.stderr)
        self.assertEqual(self.called("tart pull"), [])

    def test_the_signing_identity_runs_only_the_identity_subcommand(self) -> None:
        result = self.install("vm-signing-identity")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            self.called("build-helpers "),
            ["build-helpers identity", "build-helpers status"],
        )

    def test_the_helpers_build_recorder_then_driver_never_the_identity(self) -> None:
        result = self.install("vm-helpers")
        self.assertEqual(result.returncode, 0, result.stderr)
        built = [x for x in self.called("build-helpers ") if "status" not in x]
        self.assertEqual(built, ["build-helpers recorder", "build-helpers driver"])

    def test_the_helpers_wait_for_the_identity(self) -> None:
        self.status("identity\tmissing\tnot created\nrecorder\tmissing\tx\n")
        result = self.install("vm-helpers")
        self.assertEqual(result.returncode, 4)
        self.assertIn("vm-signing-identity", result.stderr)
        built = [x for x in self.called("build-helpers ") if "status" not in x]
        self.assertEqual(built, [])

    def test_xcode_tools_is_manual_and_names_where_to_get_it(self) -> None:
        self.make_stub(self.bin, "xcode-select", "exit 2\n")
        result = self.install("xcode-tools")
        self.assertEqual(result.returncode, 3)
        self.assertIn("https://developer.apple.com/xcode/resources/", result.stderr)

    def test_screen_recording_runs_the_request_and_passes_exit_3_through(self) -> None:
        stub = self.skill / "scripts" / "vm_grants.py"
        stub.write_text(
            "import os, sys\n"
            "line = 'vm_grants ' + ' '.join(sys.argv[1:]) + '\\n'\n"
            "open(os.environ['STUB_LOG'], 'a').write(line)\n"
            "sys.exit(int(os.environ['STUB_GRANT_RC']))\n",
            encoding="utf-8",
        )
        self.env_extra["STUB_GRANT_RC"] = "3"
        self.assertEqual(self.install("vm-screen-recording").returncode, 3)
        self.assertEqual(
            self.called("vm_grants request"), [f"vm_grants request --data {self.data}"]
        )
        self.env_extra["STUB_GRANT_RC"] = "1"
        self.assertEqual(self.install("vm-screen-recording").returncode, 1)

    def test_each_vm_row_has_its_own_method(self) -> None:
        tools = json.loads(REGISTRY.read_text(encoding="utf-8"))["tools"]
        methods = {t["id"]: t["method"] for t in tools if t["id"] in VM_ROWS}
        self.assertEqual(
            methods,
            {
                "tart": "brew",
                "xcode-tools": "manual",
                "macos-guest-image": "tart-image",
                "vm-signing-identity": "vm-identity",
                "vm-helpers": "vm-helpers",
                "vm-screen-recording": "vm-grant",
            },
        )

    def test_the_install_script_has_no_upgrade_path_and_no_privilege_use(self) -> None:
        text = INSTALL.read_text(encoding="utf-8")
        for forbidden in ("brew upgrade", "tart upgrade", "sudo", "| sh", "| bash"):
            self.assertNotIn(forbidden, text)


if __name__ == "__main__":
    unittest.main()
