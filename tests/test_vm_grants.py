"""Tests for vm_grants.py: due dates, replayd hint, request, guest rows, validation.

Owner decision OD-1: no real grant is requested or read. `open` is a stub first on PATH
(it writes the report the recorder would write), DATA and HOME are temp directories, the
clock is the hidden --today option, and BRAG_PLUS_REPLAYD_PLIST (test-only) points the
replayd approvals read at a fixture instead of the real system file.
"""

import json
import plistlib
import re
import stat
import subprocess
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / "skills" / "brag-plus" / "scripts" / "vm_grants.py"
BUNDLE_ID = "dev.bragplus.RecordWindow"
HINT_KEY = "kScreenCapturePrivacyHintDate"
TODAY = date(2026, 12, 15)
PANE = "x-apple.systempreferences:com.apple.preference.security?Privacy_ScreenCapture"

OPEN_STUB = """#!/bin/sh
echo "open $*" >> "$STUB_LOG"
r=""
while [ $# -gt 0 ]; do
  if [ "$1" = --report ]; then r=${2:-}; fi
  shift
done
if [ -n "$r" ] && [ "${STUB_OPEN_STATUS:-ok}" != none ]; then
  printf '{"status": "%s"}\\n' "${STUB_OPEN_STATUS:-ok}" > "$r"
fi
exit 0
"""


def iso(d: date) -> str:
    return d.isoformat()


class GrantsCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        root = Path(self._tmp.name).resolve()
        self.bin = root / "bin"
        self.data = root / "data"
        self.home = root / "home"
        for d in (self.bin, self.data, self.home):
            d.mkdir()
        self.log = root / "stub.log"
        self.plist = root / "approvals.plist"
        stub = self.bin / "open"
        stub.write_text(OPEN_STUB, encoding="utf-8")
        stub.chmod(stub.stat().st_mode | stat.S_IXUSR)
        self.env_extra: dict[str, str] = {}

    @property
    def grants_path(self) -> Path:
        return self.data / "vm" / "grants.json"

    def run_cli(
        self, *args: str, today: date = TODAY
    ) -> subprocess.CompletedProcess[str]:
        env = {
            "PATH": f"{self.bin}:/usr/bin:/bin",
            "HOME": str(self.home),
            "STUB_LOG": str(self.log),
            "BRAG_PLUS_REPLAYD_PLIST": str(self.plist),
        }
        env.update(self.env_extra)
        return subprocess.run(
            [
                sys.executable,
                "-I",
                str(SCRIPT),
                *args,
                "--data",
                str(self.data),
                "--today",
                iso(today),
            ],
            cwd=self.home,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )

    def write_grants(self, grants: list[dict[str, Any]]) -> None:
        self.grants_path.parent.mkdir(parents=True, exist_ok=True)
        doc = {"schema_version": 1, "grants": grants}
        self.grants_path.write_text(json.dumps(doc), encoding="utf-8")

    def host_grant(self, granted_on: date) -> dict[str, Any]:
        return {
            "what": "host-screen-recording",
            "scope": "host",
            "subject": BUNDLE_ID,
            "granted_on": iso(granted_on),
            "next_due": None,
            "due_source": None,
        }

    def read_grants(self) -> list[dict[str, Any]]:
        doc = json.loads(self.grants_path.read_text(encoding="utf-8"))
        rows: list[dict[str, Any]] = doc["grants"]
        return rows

    def host_row(self, *extra: str) -> dict[str, Any]:
        res = self.run_cli("status", "--json", *extra)
        rows: list[dict[str, Any]] = json.loads(res.stdout)["rows"]
        return rows[0]

    def write_replayd(self, hint: datetime | None) -> None:
        entry: dict[str, Any] = {} if hint is None else {HINT_KEY: hint}
        self.plist.write_bytes(plistlib.dumps({BUNDLE_ID: entry}))

    def opened(self) -> list[str]:
        if not self.log.exists():
            return []
        return self.log.read_text(encoding="utf-8").splitlines()

    def make_app(self) -> None:
        (self.data / "vm" / "helpers" / "RecordWindow.app").mkdir(parents=True)


class StatusTests(GrantsCase):
    def test_no_grants_file_means_host_missing_with_steps(self) -> None:
        res = self.run_cli("status")
        self.assertEqual(res.returncode, 4)
        self.assertIn("RecordWindow", res.stdout)
        self.assertIn("Later", res.stdout)
        self.assertFalse(self.grants_path.exists())
        row = self.host_row()
        self.assertEqual(row["state"], "missing")
        self.assertIsNone(row["granted_on"])

    def test_due_date_boundaries(self) -> None:
        cases = [
            (0, 30, "ok", 0),
            (26, 4, "ok", 0),
            (27, 3, "due", 4),
            (28, 2, "due", 4),
            (30, 0, "due", 4),
            (31, -1, "past-due", 4),
        ]
        for age, left, state, code in cases:
            with self.subTest(age=age):
                self.write_grants([self.host_grant(TODAY - timedelta(days=age))])
                row = self.host_row()
                self.assertEqual(row["days_left"], left)
                self.assertEqual(row["state"], state)
                self.assertEqual(row["next_due"], iso(TODAY - timedelta(days=age - 30)))
                self.assertEqual(self.run_cli("status").returncode, code)

    def test_fresh_grant_text_shows_dates_and_days_left(self) -> None:
        self.write_grants([self.host_grant(TODAY)])
        res = self.run_cli("status")
        self.assertEqual(res.returncode, 0)
        self.assertIn(f"granted {iso(TODAY)}", res.stdout)
        self.assertIn("30 days left", res.stdout)
        self.assertIn("30-day policy", res.stdout)

    def test_past_due_text_says_so_and_prints_steps(self) -> None:
        self.write_grants([self.host_grant(TODAY - timedelta(days=40))])
        res = self.run_cli("status")
        self.assertEqual(res.returncode, 4)
        self.assertIn("past due", res.stdout)
        self.assertIn("Turn on RecordWindow", res.stdout)

    def test_earlier_replayd_hint_becomes_the_due_date(self) -> None:
        self.write_grants([self.host_grant(TODAY)])
        hint = TODAY + timedelta(days=10)
        self.write_replayd(datetime(hint.year, hint.month, hint.day, 8, 30))
        row = self.host_row()
        self.assertEqual(row["next_due"], iso(hint))
        self.assertEqual(row["days_left"], 10)
        self.assertIn("replayd hint", self.run_cli("status").stdout)

    def test_later_or_stale_hint_keeps_the_policy_date(self) -> None:
        self.write_grants([self.host_grant(TODAY)])
        policy = iso(TODAY + timedelta(days=30))
        for hint in (TODAY + timedelta(days=90), TODAY - timedelta(days=5)):
            with self.subTest(hint=iso(hint)):
                self.write_replayd(datetime(hint.year, hint.month, hint.day))
                self.assertEqual(self.host_row()["next_due"], policy)
                self.assertIn("30-day policy", self.run_cli("status").stdout)

    def test_unreadable_or_absent_plist_falls_back_and_says_so(self) -> None:
        self.write_grants([self.host_grant(TODAY)])
        policy = iso(TODAY + timedelta(days=30))
        self.plist.write_bytes(b"not a plist")
        res = self.run_cli("status")
        self.assertEqual(self.host_row()["next_due"], policy)
        self.assertIn("unreadable", res.stdout)
        self.plist.unlink()
        res = self.run_cli("status")
        self.assertIn("absent", res.stdout)
        self.assertIn("30-day policy", res.stdout)

    def test_json_shape_has_the_host_row_first(self) -> None:
        self.write_grants(
            [
                {
                    "what": "guest-accessibility",
                    "scope": "guest",
                    "subject": "brag-plus-golden-a",
                    "granted_on": "2026-11-01",
                    "next_due": None,
                    "due_source": None,
                },
                self.host_grant(TODAY),
            ]
        )
        rows = json.loads(self.run_cli("status", "--json").stdout)["rows"]
        keys = [
            "what",
            "scope",
            "subject",
            "state",
            "granted_on",
            "next_due",
            "days_left",
        ]
        self.assertEqual([sorted(r) for r in rows], [sorted(keys)] * 2)
        self.assertEqual(rows[0]["what"], "host-screen-recording")
        self.assertEqual(rows[1]["what"], "guest-accessibility")
        self.assertEqual(rows[1]["state"], "ok")
        self.assertIsNone(rows[1]["days_left"])

    def test_bad_grants_files_exit_1_without_repair(self) -> None:
        good = self.host_grant(TODAY)
        bad_docs: list[Any] = [
            {"schema_version": 1, "grants": [{**good, "extra": 1}]},
            {"schema_version": 1, "grants": [{**good, "granted_on": "15/12/2026"}]},
            {"schema_version": 1, "grants": [{**good, "next_due": "soon"}]},
            {"schema_version": 2, "grants": []},
            {"schema_version": 1, "grants": [], "note": "x"},
            {"schema_version": 1, "grants": [{**good, "what": "other"}]},
        ]
        for doc in bad_docs:
            with self.subTest(doc=doc):
                self.grants_path.parent.mkdir(parents=True, exist_ok=True)
                text = json.dumps(doc)
                self.grants_path.write_text(text, encoding="utf-8")
                res = self.run_cli("status")
                self.assertEqual(res.returncode, 1)
                self.assertIn("grants.json", res.stderr)
                self.assertEqual(self.grants_path.read_text(encoding="utf-8"), text)
        self.grants_path.write_text("{not json", encoding="utf-8")
        self.assertEqual(self.run_cli("status").returncode, 1)


class RequestTests(GrantsCase):
    def test_ok_records_granted_on_once(self) -> None:
        self.make_app()
        self.assertEqual(self.run_cli("request").returncode, 0)
        rows = self.read_grants()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["granted_on"], iso(TODAY))
        self.assertEqual(rows[0]["next_due"], iso(TODAY + timedelta(days=30)))
        self.assertEqual(rows[0]["due_source"], "30-day policy")
        again = self.run_cli("request", today=TODAY + timedelta(days=5))
        self.assertEqual(again.returncode, 0)
        self.assertEqual(self.read_grants()[0]["granted_on"], iso(TODAY))
        command = self.opened()[0]
        self.assertIn("-g -n -W", command)
        self.assertIn("--args --request-access --report ", command)
        self.assertRegex(command, r"--report /\S+/vm/access\.json$")

    def test_ok_when_due_means_the_user_reconfirmed(self) -> None:
        self.make_app()
        self.write_grants([self.host_grant(TODAY - timedelta(days=29))])
        self.assertEqual(self.run_cli("request").returncode, 0)
        self.assertEqual(self.read_grants()[0]["granted_on"], iso(TODAY))
        self.assertEqual(self.host_row()["days_left"], 30)

    def test_denied_prints_steps_opens_the_pane_and_changes_nothing(self) -> None:
        self.make_app()
        self.env_extra["STUB_OPEN_STATUS"] = "denied"
        self.write_grants([])
        before = self.grants_path.read_text(encoding="utf-8")
        res = self.run_cli("request")
        self.assertEqual(res.returncode, 3)
        for text in (
            "RecordWindow",
            "never the terminal",
            "Later",
            "about once a month",
        ):
            self.assertIn(text, res.stdout)
        self.assertEqual(self.opened()[-1], f"open {PANE}")
        self.assertEqual(self.grants_path.read_text(encoding="utf-8"), before)

    def test_no_report_is_exit_3_never_a_silent_ok(self) -> None:
        self.make_app()
        self.env_extra["STUB_OPEN_STATUS"] = "none"
        res = self.run_cli("request")
        self.assertEqual(res.returncode, 3)
        self.assertIn("did not start", res.stderr)
        self.assertFalse(self.grants_path.exists())

    def test_unbuilt_recorder_is_exit_3(self) -> None:
        res = self.run_cli("request")
        self.assertEqual(res.returncode, 3)
        self.assertIn("not built", res.stderr)
        self.assertEqual(self.opened(), [])

    def test_other_recorder_status_is_exit_3(self) -> None:
        self.make_app()
        self.env_extra["STUB_OPEN_STATUS"] = "error"
        res = self.run_cli("request")
        self.assertEqual(res.returncode, 3)
        self.assertFalse(self.grants_path.exists())


class GuestTests(GrantsCase):
    def test_record_guest_adds_then_refreshes_with_no_due_date(self) -> None:
        name = "brag-plus-golden-demo"
        self.assertEqual(self.run_cli("status", "--golden", name).returncode, 4)
        self.assertEqual(self.run_cli("record-guest", "--golden", name).returncode, 0)
        later = TODAY + timedelta(days=9)
        self.assertEqual(
            self.run_cli("record-guest", "--golden", name, today=later).returncode, 0
        )
        rows = self.read_grants()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["what"], "guest-accessibility")
        self.assertEqual(rows[0]["scope"], "guest")
        self.assertEqual(rows[0]["subject"], name)
        self.assertEqual(rows[0]["granted_on"], iso(later))
        self.assertIsNone(rows[0]["next_due"])
        self.assertIsNone(rows[0]["due_source"])

    def test_status_golden_needs_that_golden_and_the_host(self) -> None:
        name = "brag-plus-golden-demo"
        self.write_grants([self.host_grant(TODAY)])
        self.assertEqual(self.run_cli("status").returncode, 0)
        self.assertEqual(self.run_cli("status", "--golden", name).returncode, 4)
        self.run_cli("record-guest", "--golden", name)
        self.assertEqual(self.run_cli("status", "--golden", name).returncode, 0)
        other = self.run_cli("status", "--golden", "brag-plus-golden-other")
        self.assertEqual(other.returncode, 4)
        self.assertIn("brag-plus-golden-other", other.stdout)

    def test_record_guest_rejects_a_bad_name(self) -> None:
        res = self.run_cli("record-guest", "--golden", "../x")
        self.assertEqual(res.returncode, 2)
        self.assertFalse(self.grants_path.exists())


class SourceRuleTests(unittest.TestCase):
    def test_tracker_never_writes_a_permission_itself(self) -> None:
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"TCC\.db|tccutil (grant|insert)", text))
        self.assertIn("ScreenCaptureApprovals", text)


if __name__ == "__main__":
    unittest.main()
