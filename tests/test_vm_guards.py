"""Offline tests of the VM safety layer: check-guards.sh, doctor.sh, registry, lock.

Nothing here calls the real tart, boots a VM or needs an awake display: a stub tart
and stubbed host commands come first on PATH, HOME and DATA are temp dirs.
"""

import json
import re
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SKILL = REPO / "skills" / "brag-plus"
VM = SKILL / "scripts" / "vm"
CHECK_GUARDS = VM / "check-guards.sh"
DOCTOR = VM / "doctor.sh"
TARTW = VM / "tartw.sh"
LIB = VM / "lib.sh"

# Stub bodies; every stub logs to $STUB_LOG. The tart stub reads and edits the
# STUB_LIST file ("name state [os]" per line).
TART_STUB = r"""
echo "tart $* # NO_PRUNE=${TART_NO_AUTO_PRUNE+set}" >> "$STUB_LOG"
[ "${STUB_TART_FAIL:-}" != "${1:-}" ] || { echo "tart: stub failure" >&2; exit 1; }
entries() {
  jq -Rn '[inputs | select(length > 0) | split(" ") | {Name: .[0], State: .[1],
    OS: (.[2] // "darwin"),
    Source: (if (.[0] | startswith("ghcr.io")) then "OCI" else "local" end),
    Running: (.[1] == "running")}]' < "$STUB_LIST"
}
case "$1" in
  --version) echo 2.41.1 ;;
  list) entries ;;
  get) entries | jq -e --arg n "$2" \
    '.[] | select(.Name == $n and .Source == "local")' || exit 1 ;;
  clone) echo "$3 stopped" >> "$STUB_LIST" ;;
  delete) grep -vxF "$2 stopped" "$STUB_LIST" > "$STUB_LIST.new" || true
    mv "$STUB_LIST.new" "$STUB_LIST" ;;
esac
"""
XCODE_STUB = r"""
if [ "${STUB_XCODE_RC:-0}" = 0 ]; then echo /Library/Developer/CommandLineTools; fi
exit "${STUB_XCODE_RC:-0}"
"""
DF_STUB = r"""
printf 'Filesystem 1024-blocks Used Available Capacity Mounted on\n'
printf '/dev/disk1 1 1 %s 1%% /\n' "${STUB_DF_KIB:-209715200}"
"""
STUBS: dict[str, str] = {
    "tart": TART_STUB,
    "sw_vers": 'echo "${STUB_MACOS:-15.2}"\n',
    "xcode-select": XCODE_STUB,
    "df": DF_STUB,
    "osascript": 'echo "osascript $*" >> "$STUB_LOG"\necho "$STUB_DISPLAY"\n',
}
AWAKE = '{"main":1,"asleep":0,"locked":false,"onConsole":true}'
ASLEEP = '{"main":0,"asleep":1,"locked":false,"onConsole":true}'
UNKNOWN = '{"main":1,"asleep":0,"locked":null,"onConsole":null}'
LOCKED = '{"main":1,"asleep":0,"locked":true,"onConsole":true}'
DEFAULT_LIST = (
    "dev-vm stopped\nci-runner running\n"
    "ghcr.io/cirruslabs/macos-golden-gate-vanilla:27.2 stopped\n"
)
CHECKS = (
    "host",
    "tart",
    "tart-home",
    "xcode",
    "disk",
    "macos-vms",
    "memory",
    "display",
    "lock",
    "leftovers",
)


class Sandbox:
    """A temp HOME, DATA and stub bin dir; run() puts the stubs first on PATH."""

    def __init__(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.home = root / "home"
        self.data = root / "data"
        self.bin = root / "bin"
        self.log = root / "stub.log"
        self.list = root / "list"
        for d in (self.home, self.data, self.bin):
            d.mkdir()
        self.log.write_text("")
        self.list.write_text(DEFAULT_LIST)
        for name, body in STUBS.items():
            path = self.bin / name
            path.write_text("#!/bin/sh\n" + body)
            path.chmod(path.stat().st_mode | stat.S_IXUSR)

    def cleanup(self) -> None:
        self.tmp.cleanup()

    def set_list(self, text: str) -> None:
        self.list.write_text(text)

    def env(self, **extra: str) -> dict[str, str]:
        env = {
            "PATH": f"{self.bin}:/usr/bin:/bin",
            "HOME": str(self.home),
            "STUB_LOG": str(self.log),
            "STUB_LIST": str(self.list),
            "STUB_DISPLAY": AWAKE,
        }
        env.update(extra)
        return env

    def run(self, args: list[str], **extra: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            args,
            env=self.env(**extra),
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )

    def doctor(self, *flags: str, **extra: str) -> subprocess.CompletedProcess[str]:
        cmd = ["bash", str(DOCTOR), "--data", str(self.data), "--skill", str(SKILL)]
        return self.run([*cmd, *flags], **extra)

    def tartw(self, *args: str) -> subprocess.CompletedProcess[str]:
        return self.run(["bash", str(TARTW), "--data", str(self.data), *args])

    def lib(self, script: str) -> subprocess.CompletedProcess[str]:
        """Run bash code with lib.sh sourced and DATA set."""
        code = f'. "{LIB}"; vm_paths "{self.data}"; {script}'
        return self.run(["bash", "-c", code])

    def tart_calls(self) -> list[str]:
        return [x for x in self.log.read_text().splitlines() if x.startswith("tart ")]


def rows(out: str) -> dict[str, tuple[str, str]]:
    result: dict[str, tuple[str, str]] = {}
    for line in out.splitlines():
        parts = line.split("\t")
        if len(parts) == 3:
            result[parts[0]] = (parts[1], parts[2])
    return result


class CheckGuardsTest(unittest.TestCase):
    def test_check_guards_passes(self) -> None:
        proc = subprocess.run(
            ["bash", str(CHECK_GUARDS)],
            capture_output=True,
            text=True,
            timeout=300,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout.splitlines()[-1], "check-guards: OK")


class VmStateTest(unittest.TestCase):
    """WR-11: vm_state tells "not there" from "could not ask"."""

    def setUp(self) -> None:
        self.box = Sandbox()
        self.addCleanup(self.box.cleanup)
        self.box.set_list(DEFAULT_LIST + "brag-plus-run-x stopped\n")

    def state(self, name: str, **env: str) -> subprocess.CompletedProcess[str]:
        return self.box.run(
            [
                "bash",
                "-c",
                f'. "{LIB}"; vm_paths "{self.box.data}"; vm_state {name}',
            ],
            **env,
        )

    def test_present_missing_and_unreadable(self) -> None:
        got = self.state("brag-plus-run-x")
        self.assertEqual((got.returncode, got.stdout.strip()), (0, "stopped"))
        got = self.state("brag-plus-run-none")
        self.assertEqual((got.returncode, got.stdout.strip()), (0, "missing"))

    def test_a_tart_failure_is_an_error_not_missing(self) -> None:
        for failing in ("list", "get"):
            got = self.state("brag-plus-run-x", STUB_TART_FAIL=failing)
            self.assertNotEqual(got.returncode, 0, failing)
            self.assertEqual(got.stdout.strip(), "", failing)


class GuestSshOptionsTest(unittest.TestCase):
    """WR-03: guest ssh ignores the user's ssh config (no forwarding, no proxy)."""

    def test_guest_options_drop_the_user_config_and_every_forwarding_feature(
        self,
    ) -> None:
        box = Sandbox()
        self.addCleanup(box.cleanup)
        ssh_dir = box.data / "vm" / "goldens" / "g" / "ssh"
        ssh_dir.mkdir(parents=True)
        (ssh_dir / "id_ed25519").write_text("key\n")
        (ssh_dir / "known_hosts").write_text("g ssh-ed25519 AAAA\n")
        proc = box.lib(
            '_guest_opts g; printf "%s\\n" "${GOPTS[*]}"; '
            'ssh -G "${GOPTS[@]}" admin@10.0.0.1'
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        first, _, effective = proc.stdout.partition("\n")
        self.assertTrue(first.startswith("-F /dev/null "), first)
        got = {
            line.split(" ", 1)[0]: line.partition(" ")[2]
            for line in effective.splitlines()
        }
        self.assertEqual(got["forwardagent"], "no")
        self.assertEqual(got["forwardx11"], "no")
        self.assertEqual(got["clearallforwardings"], "yes")
        self.assertEqual(got["controlmaster"], "false")
        self.assertEqual(got["permitlocalcommand"], "no")
        self.assertNotIn("proxycommand", got)
        self.assertNotIn("proxyjump", got)

    def test_every_ssh_call_in_the_vm_scripts_is_hardened(self) -> None:
        for script in sorted((VM).glob("*.sh")):
            for number, line in enumerate(script.read_text().splitlines(), 1):
                code = line.split("#", 1)[0]
                if re.search(r"(^|[\s(])(ssh|scp) ", code) and "ssh-" not in code:
                    self.assertTrue(
                        "GOPTS" in code or "SSH_HARDEN" in code,
                        f"{script.name}:{number}: ssh without the hardened options",
                    )


class DoctorTest(unittest.TestCase):
    def setUp(self) -> None:
        self.box = Sandbox()
        self.addCleanup(self.box.cleanup)

    def test_all_rows_ok_on_a_healthy_stub_mac(self) -> None:
        proc = self.box.doctor(STUB_DISPLAY=AWAKE)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        got = rows(proc.stdout)
        for check in CHECKS:
            self.assertIn(check, got)
        self.assertEqual(got["tart"], ("ok", "2.41.1"))
        self.assertEqual(got["macos-vms"][0], "ok")
        self.assertEqual(got["display"][0], "ok")
        self.assertEqual(proc.stdout.splitlines()[-1], "summary\tblocking=0")

    def test_asleep_display_blocks(self) -> None:
        proc = self.box.doctor(STUB_DISPLAY=ASLEEP)
        self.assertEqual(proc.returncode, 4)
        self.assertEqual(rows(proc.stdout)["display"][0], "block")
        self.assertIn("asleep", rows(proc.stdout)["display"][1])
        self.assertEqual(proc.stdout.splitlines()[-1], "summary\tblocking=1")

    def test_locked_display_blocks(self) -> None:
        proc = self.box.doctor(STUB_DISPLAY=LOCKED)
        self.assertEqual(proc.returncode, 4)
        self.assertIn("locked", rows(proc.stdout)["display"][1])

    def test_an_unknown_session_state_blocks_instead_of_passing_as_awake(self) -> None:
        # WR-08: display.js reports null when it cannot read the session (ssh, sandbox).
        for stub in (UNKNOWN, '{"main":1,"asleep":0,"locked":false,"onConsole":null}'):
            proc = self.box.doctor(STUB_DISPLAY=stub)
            self.assertEqual(proc.returncode, 4, stub)
            row = rows(proc.stdout)["display"]
            self.assertEqual(row[0], "block", stub)
            self.assertNotIn("awake and unlocked", row[1])
            self.assertRegex(row[1], "unknown")

    def test_doctor_runs_display_js_from_its_own_folder_not_from_skill(self) -> None:
        # A pre-approved doctor call must not run a JXA file from a folder it names.
        evil = self.box.data.parent / "evil"
        (evil / "scripts").mkdir(parents=True)
        (evil / "scripts" / "display.js").write_text("// would run\n")
        cmd = ["bash", str(DOCTOR), "--data", str(self.box.data), "--skill", str(evil)]
        proc = self.box.run(cmd, STUB_DISPLAY=AWAKE)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        calls = [x for x in self.box.log.read_text().splitlines() if "osascript" in x]
        self.assertEqual(len(calls), 1, calls)
        self.assertNotIn(str(evil), calls[0])
        self.assertIn(str(VM / ".." / "display.js"), calls[0])

    def test_doctor_only_reads_through_tart(self) -> None:
        self.box.doctor(STUB_DISPLAY=AWAKE)
        calls = self.box.tart_calls()
        self.assertTrue(calls)
        for call in calls:
            self.assertRegex(call, r"^tart (--version|list|get)( |$)")

    def test_old_macos_and_missing_xcode_block(self) -> None:
        proc = self.box.doctor(STUB_MACOS="14.7", STUB_XCODE_RC="2")
        got = rows(proc.stdout)
        self.assertEqual(got["host"][0], "block")
        self.assertEqual(got["xcode"][0], "block")
        self.assertEqual(proc.returncode, 4)

    def test_two_running_macos_vms_block_and_are_named(self) -> None:
        self.box.set_list(
            "alpha running\nbeta running\ngamma running linux\n" + DEFAULT_LIST
        )
        proc = self.box.doctor(STUB_DISPLAY=AWAKE)
        got = rows(proc.stdout)["macos-vms"]
        self.assertEqual(got[0], "block")
        self.assertIn("alpha", got[1])
        self.assertIn("beta", got[1])
        self.assertNotIn("gamma", got[1])
        self.assertEqual(proc.returncode, 4)

    def test_low_disk_blocks_and_json_output(self) -> None:
        proc = self.box.doctor("--json", STUB_DF_KIB=str(10 * 1048576))
        self.assertEqual(proc.returncode, 4)
        parsed = json.loads(proc.stdout)
        self.assertEqual(parsed["blocking"], 1)
        disk = next(c for c in parsed["checks"] if c["check"] == "disk")
        self.assertEqual(disk["status"], "block")

    def test_usage_error(self) -> None:
        proc = self.box.run(["bash", str(DOCTOR), "--data", "relative"])
        self.assertEqual(proc.returncode, 2)


CATALOG = "ghcr.io/cirruslabs/macos-golden-gate-vanilla:27.2"
MUTATING = r"^tart (clone|run|set|stop|ip|delete|pull|prune|push|login|exec|rename)"


class WrapperTest(unittest.TestCase):
    def setUp(self) -> None:
        self.box = Sandbox()
        self.addCleanup(self.box.cleanup)

    def registry(self) -> list[dict[str, str]]:
        path = self.box.data / "vm" / "registry.json"
        if not path.exists():
            return []
        vms: list[dict[str, str]] = json.loads(path.read_text())["vms"]
        return vms

    def assert_refused(self, *args: str, why: str) -> None:
        self.box.log.write_text("")
        proc = self.box.tartw(*args)
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIn(why, proc.stderr)
        for call in self.box.tart_calls():
            self.assertNotRegex(call, MUTATING)

    def test_foreign_vm_is_refused_and_untouched(self) -> None:
        for name in ("dev-vm", "ci-runner", "Dev-VM", CATALOG):
            self.assert_refused("delete", name, why="delete target")
        self.assertEqual(self.box.list.read_text(), DEFAULT_LIST)

    def test_user_vm_with_a_valid_name_is_not_ours(self) -> None:
        self.box.set_list(DEFAULT_LIST + "brag-plus-golden-mine stopped\n")
        for sub in ("run", "set", "stop", "ip", "delete"):
            self.assert_refused(sub, "brag-plus-golden-mine", why="creation registry")

    def test_forbidden_flags_and_subcommands(self) -> None:
        self.assertEqual(
            self.box.tartw("clone", CATALOG, "brag-plus-run-t").returncode, 0
        )
        for flag in ("--vnc", "--vnc-experimental", "--no-graphics", "--stacked"):
            self.assert_refused("run", "brag-plus-run-t", flag, why=f"flag {flag}")
        for sub in (
            "prune",
            "push",
            "login",
            "exec",
            "rename",
            "suspend",
            "import",
            "export",
            "create",
        ):
            self.assert_refused(sub, "brag-plus-run-t", why=f"subcommand: {sub}")

    def test_clone_target_and_source_rules(self) -> None:
        accent = "brag-plus-run-é"
        cases = [
            (CATALOG, "dev-vm-2", "clone target"),
            (CATALOG, "BRAG-PLUS-RUN-X", "clone target"),
            (CATALOG, accent, "non-ASCII"),
            (CATALOG, "brag-plus-other-x", "clone target"),
            ("dev-vm", "brag-plus-run-y", "clone source"),
            ("ghcr.io/cirruslabs/ubuntu:latest", "brag-plus-run-y", "clone source"),
        ]
        for source, target, why in cases:
            self.assert_refused("clone", source, target, why=why)
        self.assertEqual(self.registry(), [])

    def test_existing_name_collides_in_any_case(self) -> None:
        self.box.set_list(DEFAULT_LIST + "Brag-Plus-Run-Case stopped\n")
        self.assert_refused(
            "clone", CATALOG, "brag-plus-run-case", why="already exists"
        )
        self.assertEqual(self.registry(), [])

    def test_clone_registers_ok_and_delete_removes_it(self) -> None:
        self.assertEqual(
            self.box.tartw("clone", CATALOG, "brag-plus-run-t").returncode, 0
        )
        entry = self.registry()[0]
        self.assertEqual(
            (entry["name"], entry["kind"], entry["status"], entry["source"]),
            ("brag-plus-run-t", "run", "ok", CATALOG),
        )
        self.assertEqual(self.box.tartw("delete", "brag-plus-run-t").returncode, 0)
        self.assertEqual(self.registry(), [])
        again = self.box.tartw("delete", "brag-plus-run-t")
        self.assertEqual(again.returncode, 0)
        self.assertIn("nothing to do", again.stdout)

    def test_failed_clone_leaves_a_pending_entry(self) -> None:
        self.box.tartw("clone", CATALOG, "brag-plus-run-t")
        failing = TART_STUB.replace(
            'clone) echo "$3 stopped" >> "$STUB_LIST" ;;', "clone) exit 1 ;;"
        )
        (self.box.bin / "tart").write_text("#!/bin/sh\n" + failing)
        proc = self.box.tartw("clone", CATALOG, "brag-plus-run-bad")
        self.assertEqual(proc.returncode, 1)
        status = {e["name"]: e["status"] for e in self.registry()}
        self.assertEqual(status["brag-plus-run-bad"], "pending")

    def test_every_forwarded_call_sets_no_auto_prune(self) -> None:
        self.box.tartw("clone", CATALOG, "brag-plus-run-t")
        self.box.tartw("delete", "brag-plus-run-t")
        calls = self.box.tart_calls()
        self.assertTrue(calls)
        for call in calls:
            self.assertIn("NO_PRUNE=set", call)


class RegistryAndLockTest(unittest.TestCase):
    def setUp(self) -> None:
        self.box = Sandbox()
        self.addCleanup(self.box.cleanup)

    def test_registry_names_are_unique_in_any_case(self) -> None:
        self.assertEqual(
            self.box.lib("registry_add_pending brag-plus-run-a run s").returncode, 0
        )
        dup = self.box.lib("registry_add_pending BRAG-PLUS-RUN-A run s")
        self.assertNotEqual(dup.returncode, 0)
        self.assertIn("already registered", dup.stderr)

    def test_second_removal_is_a_no_op(self) -> None:
        self.box.lib("registry_add_pending brag-plus-run-a run s")
        first = self.box.lib("registry_remove brag-plus-run-a")
        second = self.box.lib("registry_remove brag-plus-run-a")
        self.assertEqual((first.returncode, second.returncode), (0, 0))
        self.assertIn("not registered", second.stdout)

    def test_second_lock_acquire_names_the_first_owner(self) -> None:
        proc = self.box.lib(
            "vm_lock_acquire first-purpose; vm_lock_acquire second; echo rc=$?"
        )
        self.assertIn("first-purpose", proc.stderr)
        self.assertIn("rc=1", proc.stdout)

    def test_lock_and_run_clone_leftovers_block_doctor(self) -> None:
        self.box.lib("registry_add_pending brag-plus-run-left run s")
        self.box.set_list(DEFAULT_LIST + "brag-plus-run-left stopped\n")
        lock = self.box.data / "vm" / "locks" / "vm.lock"
        lock.mkdir(parents=True)
        (lock / "owner").write_text("4242 earlier-session 2026-01-01T00:00:00Z\n")
        proc = self.box.doctor()
        got = rows(proc.stdout)
        self.assertEqual(proc.returncode, 4)
        self.assertEqual(got["lock"][0], "block")
        self.assertIn("earlier-session", got["lock"][1])
        self.assertEqual(got["leftovers"][0], "block")
        self.assertIn("brag-plus-run-left", got["leftovers"][1])
        # Nothing was cleaned up automatically.
        self.assertTrue(lock.is_dir())
        self.assertIn("brag-plus-run-left stopped", self.box.list.read_text())
        self.assertFalse([c for c in self.box.tart_calls() if " delete" in c])


if __name__ == "__main__":
    unittest.main()
