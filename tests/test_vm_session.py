"""Tests of session.sh, hold.sh and scene-lib.sh against stubs.

Owner decision OD-1: no real tart, VM, SSH, keychain, signing, grant or awake
display. tests/vm_session_stubs.py builds the sandbox: a stub tart, a stub guest
over ssh and scp, a stub recorder (open), a stub caffeinate and a stub doctor,
all first on PATH, with a temp HOME and DATA. Its event log holds every call in
order, so the cleanup order, the clone's lifecycle and the golden's safety are
checked from that log.
"""

import hashlib
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from collections.abc import Callable
from pathlib import Path
from typing import IO, Any

from vm_fixture import cli, write_verdict
from vm_session_stubs import CLONE, GOLDEN, REPO, Sandbox, install

SCENES = REPO / "skills" / "brag-plus" / "vm" / "scenes"
TWO_BEATS = """
scene_setup() { open_app com.apple.TextEdit 5; }
scene_beats() {
  beat one
  di click 100 100
  guard "the window is there" expect_window TextEdit
  beat_end one
  beat two
  di key cmd+s
  guard "the window is still there" expect_window TextEdit
  beat_end two
}
"""
LONG_SCENE = """
scene_setup() { settle 0; }
scene_beats() { beat long; di click 5 5; settle 60; beat_end long; }
"""
MUTATING = ("tart clone", "tart set", "tart run", "tart stop", "tart delete")


def child_signals() -> None:
    """A child must not inherit an ignored SIGINT, or its trap could never run."""
    signal.signal(signal.SIGINT, signal.SIG_DFL)


class SessionCase(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.box: Sandbox = install(Path(tmp.name), sys.executable)
        self.addCleanup(self.box.kill_runner)
        self.procs: list[subprocess.Popen[str]] = []
        self.addCleanup(self.reap)
        self.box.write_scene(TWO_BEATS)

    def reap(self) -> None:
        for proc in self.procs:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
        for pid_file in self.box.run.glob("vm/takes/*/rec.pid"):
            try:
                os.kill(int(pid_file.read_text()), signal.SIGKILL)
            except (ProcessLookupError, ValueError):
                pass

    def popen(
        self, *args: str, env: dict[str, str] | None = None
    ) -> subprocess.Popen[str]:
        # A file, not a pipe: an orphaned guest process must not hold the test open.
        out: IO[str] = (self.box.root / f"out{len(self.procs)}.txt").open("w")
        self.addCleanup(out.close)
        proc = subprocess.Popen(
            self.box.session_cmd(*args),
            env={**self.box.env, **(env or {})},
            stdout=out,
            stderr=subprocess.STDOUT,
            text=True,
            preexec_fn=child_signals,
        )  # fmt: skip
        self.procs.append(proc)
        return proc

    def output(self, proc: subprocess.Popen[str]) -> str:
        return (self.box.root / f"out{self.procs.index(proc)}.txt").read_text()

    def wait_for(
        self, check: Callable[[], bool], what: str, timeout: float = 40.0
    ) -> None:
        end = time.time() + timeout
        while time.time() < end:
            if check():
                return
            time.sleep(0.1)
        self.fail(f"timed out waiting for {what}")

    def take_dir(self, n: int = 1) -> Path:
        return self.box.run / "vm" / "takes" / f"{n:02d}"

    def session_txt(self, n: int = 1) -> dict[str, str]:
        lines = (self.take_dir(n) / "session.txt").read_text().splitlines()
        return dict(line.split("=", 1) for line in lines)

    def lock(self) -> Path:
        return self.box.data / "vm" / "locks" / "vm.lock"

    def tart_list(self) -> list[str]:
        return [
            line.split()[0]
            for line in (self.box.stub / "list").read_text().splitlines()
            if line
        ]

    def index(self, prefix: str) -> int:
        events = self.box.events()
        for i, line in enumerate(events):
            if line.startswith(prefix):
                return i
        self.fail(f"no event starts with {prefix!r} in {events}")

    def assert_no_mutation(self) -> None:
        for line in self.box.events():
            self.assertFalse(line.startswith(MUTATING), line)

    def assert_clean(self) -> None:
        self.assertFalse(self.lock().exists(), "the vm lock is still held")
        self.assertNotIn(CLONE, self.tart_list())

    def ledger_status(self, n: int = 1) -> str:
        report = cli("vm_takes.py", "report", "--run", self.box.run, "--json")
        takes: list[dict[str, Any]] = json.loads(report.stdout)["takes"]
        return str(next(t["status"] for t in takes if t["take"] == n))

    def judge(
        self, n: int = 1, verdict: str = "pass"
    ) -> subprocess.CompletedProcess[str]:
        if (self.take_dir(n) / "take.mov").exists():
            frames = cli(
                "vm_takes.py", "frames", "--run", self.box.run, "--take", str(n)
            )
            self.assertEqual(frames.returncode, 0, frames.stderr)
        write_verdict(self.take_dir(n), n, verdict=verdict, reasons="stand-in")
        return cli("vm_takes.py", "verdict", "--run", self.box.run, "--take", str(n))


class TracerTest(SessionCase):
    def test_a_two_beat_scene_becomes_a_take_in_a_clone_that_is_deleted(self) -> None:
        r = self.box.session()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        take = self.take_dir()
        for name in (
            "take.mov",
            "take.json",
            "input.jsonl",
            "beats.jsonl",
            "session.txt",
            "tart-run.log",
        ):
            self.assertTrue((take / name).is_file(), name)
        beats = [
            json.loads(line) for line in (take / "beats.jsonl").read_text().splitlines()
        ]
        self.assertEqual(
            [(b["ev"], b["name"]) for b in beats],
            [
                ("beat", "one"),
                ("beat_end", "one"),
                ("beat", "two"),
                ("beat_end", "two"),
            ],
        )
        self.assertEqual(sorted(b["wall"] for b in beats), [b["wall"] for b in beats])
        events = [
            json.loads(line)["ev"]
            for line in (take / "input.jsonl").read_text().splitlines()
        ]
        self.assertIn("down", events)
        self.assertIn("key_down", events)
        said = self.session_txt()
        self.assertEqual(
            (said["scene-exit"], said["clone-deleted"], said["guard"]), ("0", "yes", "")
        )
        self.assertRegex(said["golden-sha-before"], "^[0-9a-f]{64}$")
        self.assertEqual(said["golden-sha-before"], said["golden-sha-after"])
        # WR-10: the scene that ran is identified before the run and in session.txt.
        scene = (self.box.run / "vm" / "scene.sh").read_bytes()
        sha = hashlib.sha256(scene).hexdigest()
        self.assertEqual(said["scene-sha256"], sha)
        self.assertEqual(said["scene-lines"], str(scene.count(b"\n")))
        self.assertIn(f"sha256 {sha}, {said['scene-lines']} lines", r.stdout)
        # The clone's lifecycle, in order, and the golden is never run.
        order = [
            self.index(f"tart {sub} {CLONE}")
            for sub in ("set", "run", "stop", "delete")
        ]
        self.assertLess(self.index(f"tart clone {GOLDEN} {CLONE}"), order[0])
        self.assertEqual(order, sorted(order))
        self.assertFalse(
            [e for e in self.box.events() if e.startswith(f"tart run {GOLDEN}")]
        )
        self.assertTrue(all("NO_PRUNE=set" in e for e in self.box.tart_calls()))
        self.assertIn(f"open recorder record {CLONE}", self.box.events())
        self.assertIn("caffeinate -d -i", self.box.events())
        self.assert_clean()
        registry = json.loads((self.box.data / "vm" / "registry.json").read_text())
        self.assertEqual([v["name"] for v in registry["vms"]], [GOLDEN])
        # The ledger takes it from here: frames, a stand-in pass, then take 1 of 3.
        self.assertEqual(self.judge().returncode, 0)
        report = cli("vm_takes.py", "report", "--run", self.box.run)
        self.assertIn("take 1 of 3", report.stdout)

    def test_di_quotes_a_semicolon_so_the_guest_gets_one_argument(self) -> None:
        scene = "beat a; di type 'a;b $(true)'; beat_end a"
        self.box.write_scene(f"scene_setup() {{ :; }}\nscene_beats() {{ {scene}; }}\n")
        r = self.box.session()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        typed = [
            json.loads(e[4:])
            for e in self.box.events()
            if e.startswith("ssh ") and '"type"' in e
        ]
        self.assertEqual(typed, [["./demo/demo-input", "type", "a;b $(true)"]])


class FailureEdges(SessionCase):
    def test_sigint_cleans_up_in_order_and_a_second_one_is_ignored(self) -> None:
        self.box.write_scene(LONG_SCENE)
        (self.box.stub / "stop-delay").write_text("1.5")
        proc = self.popen(env={"BRAG_PLUS_TEST_SETTLE_SCALE": "1"})
        running = 'di ["click", "5", "5"]'
        self.wait_for(lambda: running in self.box.events(), "the scene to run")
        proc.send_signal(signal.SIGINT)
        self.wait_for(
            lambda: any(e.startswith("tart stop") for e in self.box.events()),
            "cleanup to reach tart stop",
        )
        # Further interrupts during cleanup must not abandon it (bash does not
        # re-enter a trap for the same signal, so TERM and HUP are what bite).
        for later in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            proc.send_signal(later)
        self.assertEqual(proc.wait(timeout=60), 130, self.output(proc))
        steps = [
            self.index(p)
            for p in (
                "recorder SIGINT",
                'ssh ["sync"]',
                f"tart stop {CLONE}",
                f"tart delete {CLONE}",
            )
        ]
        self.assertEqual(steps, sorted(steps))
        said = self.session_txt()
        self.assertEqual(
            (said["scene-exit"], said["clone-deleted"], said["guard"]),
            ("130", "yes", "interrupted"),
        )
        self.assertTrue(
            (self.take_dir() / "take.mov").is_file(),
            "the recorder was finalised before the VM stopped",
        )
        self.assert_clean()

    def test_a_guard_that_fails_in_beat_two_ends_the_take_with_75(self) -> None:
        failing = TWO_BEATS.replace(
            'guard "the window is still there" expect_window TextEdit',
            'guard "the Save sheet is open" expect_window Sheet',
        )
        self.box.write_scene(failing)
        r = self.box.session()
        self.assertEqual(r.returncode, 75, r.stdout + r.stderr)
        self.assertIn("guard: the Save sheet is open", r.stderr)
        said = self.session_txt()
        self.assertEqual(
            (said["scene-exit"], said["clone-deleted"], said["guard"]),
            ("75", "yes", "the Save sheet is open"),
        )
        self.assert_clean()
        self.assertEqual(self.judge().returncode, 1)
        self.assertEqual(self.ledger_status(), "aborted")
        ledger = (self.box.run / "vm" / "takes.jsonl").read_text()
        self.assertIn("the Save sheet is open", ledger)

    def test_a_denied_recorder_ends_the_take_with_3_and_the_grant_steps(self) -> None:
        self.box.set_state(record_status="denied")
        r = self.box.session()
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        both = r.stdout + r.stderr
        self.assertIn("Screen and System Audio Recording", both)
        self.assertIn("RecordWindow", both)
        said = self.session_txt()
        self.assertEqual((said["scene-exit"], said["clone-deleted"]), ("3", "yes"))
        self.assert_clean()
        self.assertEqual(self.judge().returncode, 1)
        self.assertEqual(self.ledger_status(), "aborted")

    def test_a_bad_beat_name_ends_the_take_with_scene_exit_2(self) -> None:
        self.box.write_scene(
            'scene_setup() { :; }\nscene_beats() { beat "Not Valid"; }\n'
        )
        r = self.box.session()
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertEqual(self.session_txt()["scene-exit"], "2")
        self.assert_clean()

    def test_the_budget_stops_before_any_clone(self) -> None:
        for _ in range(3):
            made = cli("vm_takes.py", "new", "--run", self.box.run)
            self.assertEqual(made.returncode, 0, made.stderr)
        r = self.box.session()
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn("budget", r.stderr)
        self.assertFalse([e for e in self.box.events() if e.startswith("tart clone")])
        self.assertFalse(self.lock().exists())

    def test_a_leftover_lock_is_a_rule_0_stop_naming_the_owner(self) -> None:
        self.lock().mkdir(parents=True)
        owner = "4242 session-someone-else 2026-11-30T00:00:00Z\n"
        (self.lock() / "owner").write_text(owner)
        r = self.box.session()
        self.assertEqual(r.returncode, 5, r.stdout + r.stderr)
        self.assertIn("4242", r.stderr)
        self.assertTrue(self.lock().is_dir(), "the lock was removed")
        self.assert_no_mutation()
        self.assertFalse((self.box.run / "vm" / "takes").exists())

    def test_a_leftover_registered_run_clone_is_a_rule_0_stop_naming_it(self) -> None:
        path = self.box.data / "vm" / "registry.json"
        registry = json.loads(path.read_text())
        registry["vms"].append(
            {
                "name": CLONE,
                "kind": "run",
                "source": GOLDEN,
                "status": "ok",
                "created": "2026-11-30T00:00:00Z",
            }
        )
        path.write_text(json.dumps(registry))
        with (self.box.stub / "list").open("a") as f:
            f.write(f"{CLONE} stopped\n")
        r = self.box.session()
        self.assertEqual(r.returncode, 5, r.stdout + r.stderr)
        self.assertIn(CLONE, r.stderr)
        self.assertIn(CLONE, self.tart_list(), "the clone was deleted")
        self.assert_no_mutation()
        self.assertFalse(self.lock().exists())

    def test_a_golden_that_changed_is_a_rule_0_stop_with_both_shas(self) -> None:
        (self.box.stub / "mutate-golden").write_text(GOLDEN)
        r = self.box.session()
        self.assertEqual(r.returncode, 5, r.stdout + r.stderr)
        self.assertIn("config sha256 changed", r.stderr)
        said = self.session_txt()
        self.assertNotEqual(said["golden-sha-before"], said["golden-sha-after"])
        self.assertEqual(said["clone-deleted"], "yes")
        self.assertFalse(self.lock().exists())

    def test_a_golden_that_drifted_since_finish_is_a_rule_0_stop(self) -> None:
        # T-05-22: the hash recorded at finish must match before anything is cloned.
        gj = self.box.data / "vm" / "goldens" / GOLDEN / "golden.json"
        recorded = json.loads(gj.read_text())
        for config_sha256 in ("0" * 64, None):
            gj.write_text(json.dumps({**recorded, "config_sha256": config_sha256}))
            r = self.box.session()
            self.assertEqual(r.returncode, 5, r.stdout + r.stderr)
            self.assertIn("RULE 0", r.stderr)
            self.assertRegex(r.stderr, "since it was finished|recorded at finish")
            self.assert_no_mutation()
            self.assertFalse(self.lock().exists())
            self.assertFalse(
                [e for e in self.box.events() if e.startswith("tart clone")]
            )

    def test_a_clone_that_cannot_be_deleted_is_never_retried(self) -> None:
        (self.box.stub / "fail-delete").write_text("")
        r = self.box.session()
        self.assertEqual(r.returncode, 5, r.stdout + r.stderr)
        self.assertEqual(self.session_txt()["clone-deleted"], "no")
        self.assertIn(CLONE, r.stderr)
        self.assertIn("inspect", r.stderr)
        deletes = [e for e in self.box.events() if e.startswith("tart delete")]
        self.assertEqual(len(deletes), 1)
        self.assertIn(CLONE, self.tart_list())

    def test_vm_json_naming_the_wrong_vm_is_refused_before_any_tart_call(self) -> None:
        for name in ("brag-plus-golden-other-27", "dev-vm", CLONE, "", "BRAG-PLUS-X"):
            with self.subTest(golden=name):
                self.box.write_vm(golden=name)
                r = self.box.session()
                self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
                self.assertEqual(self.box.events(), [])

    def test_a_blocked_doctor_stops_with_4_and_names_the_row(self) -> None:
        (self.box.stub / "doctor-block").write_text("")
        r = self.box.session()
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn("display", r.stderr)
        self.assert_no_mutation()

    def test_sigkill_leaves_lock_and_clone_and_the_next_session_stops(self) -> None:
        self.box.write_scene(LONG_SCENE)
        first = self.popen(env={"BRAG_PLUS_TEST_SETTLE_SCALE": "1"})
        self.wait_for(lambda: (self.take_dir() / "rec.pid").exists(), "the recorder")
        # A session that starts while the first still holds the lock names the holder.
        r = self.box.session()
        self.assertEqual(r.returncode, 5, r.stdout + r.stderr)
        self.assertIn(str(first.pid), r.stderr)
        first.kill()
        first.wait()
        r = self.box.session()
        self.assertEqual(r.returncode, 5, r.stdout + r.stderr)
        self.assertIn(str(first.pid), r.stderr)
        self.assertIn(CLONE, r.stderr)
        self.assertTrue(self.lock().is_dir())
        self.assertIn(CLONE, self.tart_list())
        deletes = [e for e in self.box.events() if e.startswith("tart delete")]
        self.assertEqual(deletes, [])


class HoldMode(SessionCase):
    def start_hold(self, *args: str) -> subprocess.Popen[str]:
        proc = self.popen("--hold", *args, env={"BRAG_PLUS_TEST_IDLE_UNIT_SECS": "1"})
        hold_json = self.box.run / "vm" / "hold.json"
        self.wait_for(
            lambda: hold_json.exists() or proc.poll() is not None, "hold.json"
        )
        self.assertIsNone(proc.poll(), self.output(proc))
        return proc

    def test_hold_commands_drive_the_held_clone_and_stop_cleans_up(self) -> None:
        proc = self.start_hold("--idle", "600")
        held = json.loads((self.box.run / "vm" / "hold.json").read_text())
        self.assertEqual((held["clone"], held["pid"]), (CLONE, proc.pid))
        self.assertFalse((self.box.run / "vm" / "takes").exists(), "no take in a hold")
        w = self.box.hold("windows")
        self.assertEqual(w.returncode, 0, w.stderr)
        self.assertEqual(json.loads(w.stdout)["windows"], [])
        d = self.box.hold("di", "click", "10", "20")
        self.assertEqual(d.returncode, 0, d.stderr)
        self.assertIn('di ["click", "10", "20"]', self.box.events())
        shot = self.box.root / "snap.png"
        s = self.box.hold("snapshot", str(shot))
        self.assertEqual(s.returncode, 0, s.stdout + s.stderr)
        self.assertTrue(shot.is_file())
        self.assertIn(f"open recorder snapshot {CLONE}", self.box.events())
        self.assertEqual(self.box.hold("di", "rm", "-rf").returncode, 2)
        stop = self.box.hold("stop", timeout=90)
        self.assertEqual(stop.returncode, 0, stop.stdout + stop.stderr)
        self.assertEqual(proc.wait(timeout=60), 0, self.output(proc))
        self.assert_clean()
        self.assertFalse((self.box.run / "vm" / "hold.json").exists())
        self.assertLess(
            self.index(f"tart stop {CLONE}"), self.index(f"tart delete {CLONE}")
        )
        self.assertEqual(
            self.box.hold("windows").returncode, 2, "a finished hold must refuse"
        )

    def test_hold_sh_refuses_another_run_folder_and_a_stale_hold_file(self) -> None:
        proc = self.start_hold("--idle", "600")
        other = self.box.root / "other-run"
        (other / "vm").mkdir(parents=True)
        r = self.box.hold("windows", run=other)
        self.assertEqual(r.returncode, 2, r.stderr)
        # A hold.json whose pid does not own the lock is stale.
        held = (self.box.run / "vm" / "hold.json").read_text()
        (other / "vm" / "hold.json").write_text(held.replace(str(proc.pid), "999999"))
        r = self.box.hold("windows", run=other)
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("does not own the vm lock", r.stderr)
        self.assertEqual(self.box.hold("stop", timeout=90).returncode, 0)
        proc.wait(timeout=60)

    def test_hold_sh_windows_first_form_refuses_smuggled_arguments(self) -> None:
        script = str(self.box.skill / "scripts" / "vm" / "hold.sh")
        head = [
            "bash",
            script,
            "windows",
            "--data",
            str(self.box.data),
            "--run",
            str(self.box.run),
        ]
        for extra in (
            ["di", "type", "x"],
            ["di", "type", "--enter", "windows"],
            ["stop"],
        ):
            r = subprocess.run(
                [*head, *extra],
                env=self.box.env,
                capture_output=True,
                text=True,
                timeout=60,
                check=False,
            )
            self.assertEqual(r.returncode, 2, (extra, r.stderr))
            self.assertIn("windows takes no arguments", r.stderr)
        for opt in ("--data", "--run"):
            r = subprocess.run(
                [*head, opt, "/elsewhere"],
                env=self.box.env,
                capture_output=True,
                text=True,
                timeout=60,
                check=False,
            )
            self.assertEqual(r.returncode, 2, (opt, r.stderr))
            self.assertIn(f"{opt} given twice", r.stderr)

    def test_an_idle_hold_times_out_and_cleans_up(self) -> None:
        proc = self.popen(
            "--hold", "--idle", "2", env={"BRAG_PLUS_TEST_IDLE_UNIT_SECS": "1"}
        )
        self.assertEqual(proc.wait(timeout=90), 0, self.output(proc))
        self.assertIn("idle timeout", self.output(proc))
        self.assert_clean()
        self.assertFalse((self.box.run / "vm" / "hold.json").exists())

    def test_a_leftover_after_a_killed_hold_is_still_a_rule_0_stop(self) -> None:
        proc = self.start_hold("--idle", "600")
        proc.kill()
        proc.wait()
        r = self.box.session("--hold")
        self.assertEqual(r.returncode, 5, r.stdout + r.stderr)
        self.assertIn(CLONE, r.stderr)


class ExemplarScenes(SessionCase):
    def record(self, name: str) -> tuple[list[str], list[list[str]]]:
        """Run an exemplar scene; return its beat names and its di calls."""
        self.box.write_scene((SCENES / f"{name}.sh").read_text())
        r = self.box.session()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assert_clean()
        lines = (self.take_dir() / "beats.jsonl").read_text().splitlines()
        beats = [json.loads(line) for line in lines]
        opened = [b["name"] for b in beats if b["ev"] == "beat"]
        self.assertEqual(opened, [b["name"] for b in beats if b["ev"] == "beat_end"])
        calls = [
            json.loads(e[3:])
            for e in self.box.events()
            if e.startswith("di ") and e != 'di ["check"]'
        ]
        return opened, calls

    def test_the_textedit_scene_types_makes_bold_and_saves(self) -> None:
        beats, calls = self.record("textedit")
        self.assertEqual(beats, ["type", "bold", "save"])
        # The stub opens a window with the app, as macOS 27 does, so no cmd+n is sent.
        self.assertEqual(
            [c[0] for c in calls],
            ["drag", "click", "type", "key", "key", "key", "type"],
        )
        self.assertEqual(
            [c[1] for c in calls if c[0] == "key"],
            ["cmd+a", "cmd+b", "cmd+s"],
        )
        # The click lands in the middle of the window the scene measured and moved.
        window = next(
            w for w in self.box.state()["windows"] if w["owner"] == "TextEdit"
        )
        x, y, w, h = window["bounds"]
        self.assertEqual(window["bounds"][:2], [160, 90])
        click = next(c for c in calls if c[0] == "click")
        self.assertEqual(
            (click[1], click[2]), (str(int(x + w / 2)), str(int(y + h / 2)))
        )

    def test_the_finder_scene_makes_a_folder_and_changes_the_view(self) -> None:
        beats, calls = self.record("finder")
        self.assertEqual(beats, ["new-folder", "view"])
        self.assertEqual([c[0] for c in calls], ["key", "type", "key"])
        self.assertEqual(
            [c[1] for c in calls if c[0] == "key"], ["shift+cmd+n", "cmd+2"]
        )


if __name__ == "__main__":
    unittest.main()
