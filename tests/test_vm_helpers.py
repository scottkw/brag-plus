"""Stub-binary tests of build-helpers.sh and the vm_grants.py request flow.

Owner decision OD-1: nothing here touches this Mac's keychains, apps or grants.
Every external tool (xcode-select, xcrun, security, codesign, open, tccutil and
openssl through the BRAG_PLUS_OPENSSL override) is a stub first on PATH, HOME and
DATA are temp directories, and test_stubs_shadow_real_tools proves each name
resolves to its stub. Standard library only.
"""

import json
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SKILL = REPO / "skills" / "brag-plus"
BUILD = SKILL / "scripts" / "vm" / "build-helpers.sh"
GRANTS = SKILL / "scripts" / "vm_grants.py"
PATH_TAIL = "/usr/bin:/bin"
IDENTITY = "brag-plus RecordWindow"
BUNDLE_ID = "dev.bragplus.RecordWindow"

LOG = 'echo "$(basename "$0") $*" >> "$STUB_LOG"\n'
LEAF = (
    'designated => identifier "dev.bragplus.RecordWindow"'
    ' and certificate leaf = H"0123456789abcdef0123456789abcdef01234567"'
)
CDHASH = 'designated => cdhash H"0123456789012345678901234567890123456789"'
STUBS: dict[str, str] = {
    "xcode-select": LOG + '[ -z "${STUB_XCODE_FAIL:-}" ] || exit 2\necho /stub/xcode\n',
    "xcrun": LOG
    + "while [ $# -gt 0 ]; do\n"
    + '  if [ "$1" = -o ]; then : > "$2"; fi\n'
    + "  shift\ndone\n",
    "security": LOG
    + 'case "$1" in\n'
    + "list-keychains)\n"
    # `-d user -s KEYCHAIN...` sets the list: later queries print what was set.
    + '  if [ "${4:-}" = -s ]; then\n'
    + '    shift 4; : > "$STUB_STATE/lk_set"\n'
    + '    for k; do echo "    \\"$k\\"" >> "$STUB_STATE/lk_set"; done\n'
    + "    exit 0\n"
    + "  fi\n"
    + '  n=$(cat "$STUB_STATE/lk" 2>/dev/null || echo 0)\n'
    + '  echo $((n + 1)) > "$STUB_STATE/lk"\n'
    + '  if [ -f "$STUB_STATE/lk_set" ]; then cat "$STUB_STATE/lk_set"; exit 0; fi\n'
    + "  echo '    \"/stub/login\"'\n"
    + '  if [ -n "${STUB_KC_CHANGE:-}" ] && [ "$n" -ge 1 ]; then\n'
    + "    echo '    \"/stub/extra\"'\n"
    + "  fi ;;\n"
    + 'create-keychain) for last; do :; done; : > "$last" ;;\n'
    + 'import) : > "$STUB_STATE/imported" ;;\n'
    + 'set-key-partition-list) [ -z "${STUB_SPL_FAIL:-}" ] || exit 1 ;;\n'
    + 'find-identity) if [ -f "$STUB_STATE/imported" ]; then\n'
    + "    echo '  1) 0123 \"brag-plus RecordWindow\"'\n"
    + "  fi ;;\n"
    + 'delete-keychain) for last; do :; done; rm -f "$last" ;;\n'
    + "esac\nexit 0\n",
    "codesign": LOG
    + 'if [ "$1 $2" = "-d -r-" ]; then\n'
    + '  echo "Executable=/stub" >&2\n'
    + '  if [ "${STUB_CODESIGN_MODE:-leaf}" = cdhash ]; then echo \''
    + CDHASH
    + "' >&2\n"
    + "  else echo '"
    + LEAF
    + "' >&2; fi\nfi\nexit 0\n",
    "open": LOG
    + 'r=""\n'
    + "while [ $# -gt 0 ]; do\n"
    + '  if [ "$1" = --report ]; then r=${2:-}; fi\n'
    + "  shift\ndone\n"
    + 'if [ -n "$r" ] && [ "${STUB_OPEN_STATUS:-ok}" != none ]; then\n'
    + '  printf \'{"status": "%s"}\\n\' "${STUB_OPEN_STATUS:-ok}" > "$r"\nfi\nexit 0\n',
    "tccutil": LOG,
    "openssl": LOG
    + 'case "$1" in\n'
    + "rand) echo 00112233445566778899aabbccddeeff ;;\n"
    + "*) while [ $# -gt 0 ]; do\n"
    + '     case "$1" in -keyout | -out) : > "$2" ;; esac\n'
    + "     shift\n   done ;;\n"
    + "esac\nexit 0\n",
}


class HelperCase(unittest.TestCase):
    """A temp world: stub bin dir first on PATH, empty DATA, a private HOME."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        root = Path(self._tmp.name).resolve()
        self.bin = root / "bin"
        self.data = root / "data"
        self.home = root / "home"
        self.state = root / "state"
        self.logdir = root / "log"
        for d in (self.bin, self.data, self.home, self.state, self.logdir):
            d.mkdir()
        self.log = self.logdir / "stub.log"
        self.env_extra: dict[str, str] = {}
        for name, body in STUBS.items():
            path = self.bin / name
            path.write_text("#!/bin/sh\n" + body, encoding="utf-8")
            path.chmod(path.stat().st_mode | stat.S_IXUSR)

    def env(self) -> dict[str, str]:
        env = {
            "PATH": f"{self.bin}:{PATH_TAIL}",
            "HOME": str(self.home),
            "STUB_LOG": str(self.log),
            "STUB_STATE": str(self.state),
            "BRAG_PLUS_OPENSSL": str(self.bin / "openssl"),
        }
        env.update(self.env_extra)
        return env

    def logged(self) -> list[str]:
        return (
            self.log.read_text(encoding="utf-8").splitlines()
            if self.log.exists()
            else []
        )

    def build(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [
                "bash",
                str(BUILD),
                "--data",
                str(self.data),
                "--skill",
                str(SKILL),
                *args,
            ],
            cwd=self.home,
            env=self.env(),
            capture_output=True,
            text=True,
            check=False,
        )

    def grants(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-I", str(GRANTS), *args, "--data", str(self.data)],
            cwd=self.home,
            env=self.env(),
            capture_output=True,
            text=True,
            check=False,
        )

    def swiftc_calls(self) -> int:
        return sum(
            1 for line in self.logged() if line.startswith("xcrun") and "swiftc" in line
        )

    def status_rows(self) -> dict[str, str]:
        out = self.build("status").stdout.splitlines()
        return {line.split("\t")[0]: line.split("\t")[1] for line in out}

    def make_identity_and_recorder(self) -> None:
        self.assertEqual(self.build("identity").returncode, 0)
        done = self.build("recorder")
        self.assertEqual(done.returncode, 0, done.stderr)


class BuildHelpersTests(HelperCase):
    def test_stubs_shadow_real_tools(self) -> None:
        for name in STUBS:
            resolved = subprocess.run(
                ["sh", "-c", f"command -v {name}"],
                env=self.env(),
                capture_output=True,
                text=True,
                check=True,
            ).stdout.strip()
            self.assertEqual(resolved, str(self.bin / name), name)

    def test_tracer_identity_recorder_driver_status_and_grant(self) -> None:
        ident = self.build("identity")
        self.assertEqual(ident.returncode, 0, ident.stderr)
        self.assertEqual(ident.stdout.splitlines()[-1], f"identity: {IDENTITY}")
        rec = self.build("recorder")
        self.assertEqual(rec.returncode, 0, rec.stderr)
        app = self.data / "vm" / "helpers" / "RecordWindow.app"
        self.assertEqual(rec.stdout.splitlines()[-1], f"recorder: {app}")
        plist = (app / "Contents" / "Info.plist").read_text(encoding="utf-8")
        self.assertIn("<key>LSUIElement</key><true/>", plist)
        self.assertIn(f"<string>{BUNDLE_ID}</string>", plist)
        drv = self.build("driver")
        self.assertEqual(drv.returncode, 0, drv.stderr)
        self.assertEqual(
            drv.stdout.splitlines()[-1],
            f"driver: {self.data / 'vm' / 'helpers' / 'demo-input'}",
        )
        self.assertEqual(
            self.status_rows(), {"identity": "ok", "recorder": "ok", "driver": "ok"}
        )
        args = " ".join(self.logged())
        self.assertIn("-target arm64-apple-macos15.0", args)
        self.assertIn("-target arm64-apple-macos14.0", args)
        info = json.loads(
            (self.data / "vm" / "helpers" / "build.json").read_text(encoding="utf-8")
        )
        self.assertEqual(sorted(info), ["driver", "recorder"])
        self.assertIn("certificate leaf", info["recorder"]["designated"])

        req = self.grants("request")
        self.assertEqual(req.returncode, 0, req.stderr)
        rows = json.loads(
            (self.data / "vm" / "grants.json").read_text(encoding="utf-8")
        )["grants"]
        self.assertEqual(
            [(r["what"], r["subject"]) for r in rows],
            [("host-screen-recording", BUNDLE_ID)],
        )
        self.assertEqual(self.grants("status").returncode, 0)
        opened = [line for line in self.logged() if line.startswith("open ")]
        self.assertEqual(len(opened), 1)
        self.assertIn(f"-g -n -W {app} --args --request-access --report ", opened[0])

    def test_cdhash_requirement_fails_the_build(self) -> None:
        self.assertEqual(self.build("identity").returncode, 0)
        self.env_extra["STUB_CODESIGN_MODE"] = "cdhash"
        rec = self.build("recorder")
        self.assertEqual(rec.returncode, 1)
        self.assertIn("designated requirement", rec.stderr)
        self.assertNotIn("recorder:", rec.stdout)
        self.assertFalse((self.data / "vm" / "helpers" / "RecordWindow.app").exists())

    def test_recorder_without_identity_exits_4(self) -> None:
        rec = self.build("recorder")
        self.assertEqual(rec.returncode, 4)
        self.assertEqual(self.swiftc_calls(), 0)

    def test_changed_keychain_search_list_fails(self) -> None:
        self.assertEqual(self.build("identity").returncode, 0)
        (self.state / "lk").unlink()
        self.env_extra["STUB_KC_CHANGE"] = "1"
        rec = self.build("recorder")
        self.assertEqual(rec.returncode, 1)
        self.assertIn("search list changed", rec.stderr)
        # WR-09: the list is put back, not just reported.
        self.assertIn("security list-keychains -d user -s /stub/login", self.logged())
        after = subprocess.run(
            ["security", "list-keychains", "-d", "user"],
            env=self.env(),
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        self.assertEqual(after.split(), ['"/stub/login"'])

    def test_an_interrupted_step_still_puts_the_search_list_back(self) -> None:
        # create-keychain may add the keychain to the list; then the step dies.
        self.env_extra["STUB_KC_CHANGE"] = "1"
        self.env_extra["STUB_SPL_FAIL"] = "1"
        done = self.build("identity")
        self.assertEqual(done.returncode, 1)
        self.assertIn("security list-keychains -d user -s /stub/login", self.logged())

    def test_no_password_is_on_an_openssl_command_line(self) -> None:
        self.make_identity_and_recorder()
        for line in self.logged():
            if line.startswith("openssl"):
                self.assertNotIn("pass:", line)

    def test_unchanged_source_skips_the_build(self) -> None:
        self.make_identity_and_recorder()
        self.assertEqual(self.build("driver").returncode, 0)
        before = self.swiftc_calls()
        self.assertEqual(before, 2)
        again = self.build("recorder")
        self.assertEqual(again.returncode, 0)
        self.assertEqual(self.build("driver").returncode, 0)
        self.assertEqual(self.swiftc_calls(), before)
        self.assertEqual(again.stdout.splitlines()[-1].split(": ")[0], "recorder")

    def test_changed_source_is_stale_and_rebuilds(self) -> None:
        skill = Path(self._tmp.name) / "skill"
        (skill / "vm" / "swift").mkdir(parents=True)
        for name in ("record-window.swift", "demo-input.swift"):
            (skill / "vm" / "swift" / name).write_text("// one\n", encoding="utf-8")

        def run(*args: str) -> subprocess.CompletedProcess[str]:
            return subprocess.run(
                [
                    "bash",
                    str(BUILD),
                    "--data",
                    str(self.data),
                    "--skill",
                    str(skill),
                    *args,
                ],
                cwd=self.home,
                env=self.env(),
                capture_output=True,
                text=True,
                check=False,
            )

        self.assertEqual(run("identity").returncode, 0)
        self.assertEqual(run("recorder").returncode, 0)
        (skill / "vm" / "swift" / "record-window.swift").write_text(
            "// two\n", encoding="utf-8"
        )
        rows = {
            line.split("\t")[0]: line.split("\t")[1]
            for line in run("status").stdout.splitlines()
        }
        self.assertEqual(rows["recorder"], "stale")
        self.assertEqual(rows["driver"], "missing")
        self.assertEqual(run("recorder").returncode, 0)
        self.assertEqual(self.swiftc_calls(), 2)

    def test_xcode_tools_missing_exits_3_before_anything_else(self) -> None:
        self.env_extra["STUB_XCODE_FAIL"] = "1"
        for sub in ("identity", "recorder", "driver"):
            self.log.unlink(missing_ok=True)
            res = self.build(sub)
            self.assertEqual(res.returncode, 3, sub)
            self.assertEqual(self.logged(), ["xcode-select -p"], sub)
        self.assertFalse((self.data / "vm").exists())

    def test_only_the_dedicated_identity_and_keychain_sign(self) -> None:
        self.make_identity_and_recorder()
        signs = [line for line in self.logged() if line.startswith("codesign --force")]
        self.assertEqual(len(signs), 1)
        kc = str(self.data / "vm" / "signing") + "/"
        self.assertIn(f"--sign {IDENTITY} --identifier {BUNDLE_ID}", signs[0])
        self.assertIn(f"--keychain {kc}", signs[0])
        self.assertIn("--timestamp=none", signs[0])
        lists = [line for line in self.logged() if "list-keychains" in line]
        self.assertEqual(
            lists, ["security list-keychains -d user"] * 4
        )  # start and end of identity and recorder

    def test_status_is_read_only_and_password_is_never_printed(self) -> None:
        self.make_identity_and_recorder()
        pw = (
            (self.data / "vm" / "signing" / "recorder-pass")
            .read_text(encoding="utf-8")
            .strip()
        )
        self.assertEqual(pw, "00112233445566778899aabbccddeeff")
        signing = self.data / "vm" / "signing"
        self.assertEqual(stat.S_IMODE(signing.stat().st_mode), 0o700)
        self.assertEqual(
            stat.S_IMODE((signing / "recorder-pass").stat().st_mode), 0o600
        )
        for sub in ("identity", "recorder", "driver", "status"):
            res = self.build(sub)
            self.assertNotIn(pw, res.stdout + res.stderr)
        self.log.unlink()
        before = sorted(str(p) for p in self.data.rglob("*"))
        self.build("status")
        self.assertEqual(sorted(str(p) for p in self.data.rglob("*")), before)
        self.assertEqual(
            self.logged(),
            [f"security find-identity -p codesigning {signing}/" + self._kc_name()],
        )

    def _kc_name(self) -> str:
        return next(
            p.name
            for p in (self.data / "vm" / "signing").iterdir()
            if p.name != "recorder-pass"
        )

    def test_teardown_removes_helpers_identity_and_the_host_grant_row(self) -> None:
        self.make_identity_and_recorder()
        self.assertEqual(self.grants("request").returncode, 0)
        path = self.data / "vm" / "grants.json"
        doc = json.loads(path.read_text(encoding="utf-8"))
        doc["grants"].append(
            {
                "what": "guest-accessibility",
                "scope": "guest",
                "subject": "brag-plus-golden-test",
                "granted_on": "2026-11-01",
                "next_due": None,
                "due_source": None,
            }
        )
        path.write_text(json.dumps(doc), encoding="utf-8")
        res = self.build("teardown")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn(f"tccutil reset ScreenCapture {BUNDLE_ID}", self.logged())
        self.assertTrue(
            any(line.startswith("security delete-keychain") for line in self.logged())
        )
        self.assertFalse((self.data / "vm" / "helpers").exists())
        self.assertFalse((self.data / "vm" / "signing").exists())
        left = json.loads(path.read_text(encoding="utf-8"))["grants"]
        self.assertEqual([g["what"] for g in left], ["guest-accessibility"])
        self.assertEqual(self.status_rows()["identity"], "missing")

    def test_usage_errors_exit_2(self) -> None:
        bad = [
            ["--skill", str(SKILL), "status"],
            ["--data", "relative", "--skill", str(SKILL), "status"],
            ["--data", str(self.data), "--skill", str(SKILL)],
            ["--data", str(self.data), "--skill", str(SKILL), "frobnicate"],
            ["--data", str(self.data), "--skill", str(SKILL), "status", "extra"],
        ]
        for args in bad:
            res = subprocess.run(
                ["bash", str(BUILD), *args],
                cwd=self.home,
                env=self.env(),
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, 2, args)
        self.assertEqual(self.logged(), [])


SWIFT = SKILL / "vm" / "swift"
RECORDER_SRC = SWIFT / "record-window.swift"
DRIVER_SRC = SWIFT / "demo-input.swift"
TITLE_RULE = "^brag-plus-(golden|run)-[a-z0-9-]+$"


def xcode_tools_present() -> bool:
    if shutil.which("xcode-select") is None:
        return False
    return (
        subprocess.run(
            ["xcode-select", "-p"], capture_output=True, check=False
        ).returncode
        == 0
    )


class SwiftSourceTests(unittest.TestCase):
    """The two helpers are only typechecked here (OD-1): no binary, no signing."""

    @unittest.skipUnless(xcode_tools_present(), "Xcode command line tools not present")
    def test_swift_typecheck(self) -> None:
        for src, target in ((RECORDER_SRC, "macos15.0"), (DRIVER_SRC, "macos14.0")):
            res = subprocess.run(
                [
                    "xcrun",
                    "swiftc",
                    "-typecheck",
                    "-swift-version",
                    "5",
                    "-target",
                    f"arm64-apple-{target}",
                    str(src),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, f"{src.name}: {res.stderr}")

    def test_driver_guest_guard_precedes_every_event(self) -> None:
        text = DRIVER_SRC.read_text(encoding="utf-8")
        hv = text.index("guard insideVirtualMachine() else")
        name = text.index('guard computerName == "Demo" else')
        marker = text.index('.brag-plus-guest").path) else')
        self.assertLess(hv, name)
        self.assertLess(name, marker)
        self.assertIn("kern.hv_vmm_present", text)
        self.assertLess(marker, text.index("CGEvent("))
        self.assertLess(marker, text.index("CGEventSource("))
        self.assertLess(marker, text.index("CGPreflightPostEventAccess()"))

    def test_recorder_captures_only_the_one_tart_window(self) -> None:
        text = RECORDER_SRC.read_text(encoding="utf-8")
        self.assertIn(f'"{TITLE_RULE}"', text)
        self.assertIn("isTart($0.owningApplication) && $0.title == title", text)
        self.assertIn("matches.count == 1", text)
        self.assertIn("cfg.showsCursor = false", text)
        self.assertIn("desktopIndependentWindow", text)
        for forbidden in ("SCContentFilter(display", "excludingWindows", "sourceRect"):
            self.assertNotIn(forbidden, text)


if __name__ == "__main__":
    unittest.main()
