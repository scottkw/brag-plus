#!/usr/bin/env python3
"""VM mode grant tracker: records the grants a VM shoot needs and when they are due.

  vm_grants.py status --data D [--json] [--golden NAME]
      Read-only. The host Screen Recording grant for RecordWindow (with its
      re-confirmation due date and days left) and the guest Accessibility grant of
      each recorded golden (or just NAME). Exit 0 when everything is in order, 4 when
      a grant is missing, past due or due within 3 days (the steps are printed).
      --json prints {"rows": [...]} with the host row first.
  vm_grants.py request --data D
      Launch RecordWindow with --request-access through `open` and read its report.
      ok: record the host grant. denied: print the steps, open the Screen Recording
      pane, exit 3. Run it right before every golden step and take.
  vm_grants.py record-guest --data D --golden NAME
      Record that Accessibility works in that golden (called by golden setup after
      `demo-input check` exits 0 there).

The skill never switches a grant on: the user does, and this script only shows the
steps and checks the result. State: D/vm/grants.json, written atomically; a file with
an unknown key or a bad date is an error (exit 1), never repaired.
The host due date is granted_on plus 30 days, or an earlier replayd hint date read from
~/Library/Group Containers/group.com.apple.replayd/ScreenCaptureApprovals.plist
(kScreenCapturePrivacyHintDate for the recorder's bundle id); an absent or unreadable
plist falls back to the 30-day policy and status says so. A request that finds the
recorder granted while the host grant is due or past due counts as the user's
re-confirmation and restarts the 30 days.
Test-only: the hidden --today option is the clock and BRAG_PLUS_REPLAYD_PLIST points the
hint read at a fixture.
Exit codes: 0 ok, 1 invalid grants.json, 2 usage, 3 manual step needed, 4 grant missing
or due. Standard library only; needs `open`.
"""

import argparse
import json
import os
import plistlib
import re
import subprocess
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any
from xml.parsers.expat import ExpatError

BUNDLE_ID = "dev.bragplus.RecordWindow"
HOST = "host-screen-recording"
GUEST = "guest-accessibility"
POLICY_DAYS = 30
DUE_SOON_DAYS = 3
REQUEST_TIMEOUT = 120
PLIST_ENV = "BRAG_PLUS_REPLAYD_PLIST"
HINT_KEY = "kScreenCapturePrivacyHintDate"
PANE_URL = (
    "x-apple.systempreferences:com.apple.preference.security?Privacy_ScreenCapture"
)
GRANT_KEYS = {"what", "scope", "subject", "granted_on", "next_due", "due_source"}
SCOPES = {HOST: "host", GUEST: "guest"}
DUE_SOURCES = {"30-day policy", "replayd hint", None}
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")

STEPS = """\
Screen Recording needs your confirmation for RecordWindow. Steps:
  1. Open System Settings, Privacy and Security, Screen and System Audio Recording.
  2. Turn on RecordWindow (never the terminal app).
  3. If macOS offers Quit and Reopen, choose Later.
  4. macOS asks again about once a month (this tracker counts 30 days; it may ask
     sooner or later); then confirm the same switch.
  5. Run `vm_grants.py request` to check it.
"""
GUEST_STEPS = """\
Accessibility is not recorded for {name}. Golden setup asks you once, inside that
golden, to turn on sshd-keygen-wrapper under Privacy and Security, Device Control
and Data Access (Accessibility before macOS 27), then records it with
`vm_grants.py record-guest`.
"""


class Stop(Exception):
    """End the run with an exit code; the message goes to stderr."""

    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code


def parse_date(value: Any, where: str) -> date:  # noqa: ANN401 - any JSON value
    if not isinstance(value, str) or not DATE_RE.match(value):
        raise Stop(1, f"grants.json: {where} is not a YYYY-MM-DD date: {value!r}")
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise Stop(1, f"grants.json: {where} is not a real date: {value!r}") from None


def validate(data: Any) -> dict[str, Any]:  # noqa: ANN401 - any JSON value
    if not isinstance(data, dict) or set(data) != {"schema_version", "grants"}:
        raise Stop(1, "grants.json: expected exactly schema_version and grants")
    if data["schema_version"] != 1 or not isinstance(data["grants"], list):
        raise Stop(1, "grants.json: schema_version must be 1 and grants a list")
    for n, g in enumerate(data["grants"]):
        if not isinstance(g, dict) or set(g) != GRANT_KEYS:
            raise Stop(
                1, f"grants.json: grant {n} must have exactly {sorted(GRANT_KEYS)}"
            )
        if SCOPES.get(g["what"]) != g["scope"] or not isinstance(g["subject"], str):
            raise Stop(1, f"grants.json: grant {n} has a bad what, scope or subject")
        parse_date(g["granted_on"], f"grant {n} granted_on")
        if g["next_due"] is not None:
            parse_date(g["next_due"], f"grant {n} next_due")
        if g["due_source"] not in DUE_SOURCES:
            raise Stop(1, f"grants.json: grant {n} has a bad due_source")
    checked: dict[str, Any] = data
    return checked


def load(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"schema_version": 1, "grants": []}
    try:
        return validate(json.loads(path.read_text(encoding="utf-8")))
    except json.JSONDecodeError as e:
        raise Stop(1, f"grants.json: not valid JSON ({e})") from None


def save(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".new")
    tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def find(data: dict[str, Any], what: str, subject: str) -> dict[str, Any] | None:
    for g in data["grants"]:
        if g["what"] == what and g["subject"] == subject:
            found: dict[str, Any] = g
            return found
    return None


def read_hint() -> tuple[date | None, str | None]:
    """The replayd hint date for the recorder, and why there is none when unreadable."""
    default = "~/Library/Group Containers/group.com.apple.replayd"
    path = Path(
        os.environ.get(PLIST_ENV)
        or Path(default + "/ScreenCaptureApprovals.plist").expanduser()
    )
    try:
        doc = plistlib.loads(path.read_bytes())
    except FileNotFoundError:
        return None, "absent"
    except (OSError, ValueError, ExpatError):
        return None, "unreadable"
    entry = doc.get(BUNDLE_ID) if isinstance(doc, dict) else None
    hint = entry.get(HINT_KEY) if isinstance(entry, dict) else None
    return (hint.date() if isinstance(hint, datetime) else None), None


def effective_due(granted: date) -> tuple[date, str, str | None]:
    """next_due, its source and the hint problem, if any."""
    policy = granted + timedelta(days=POLICY_DAYS)
    hint, problem = read_hint()
    if hint is not None and granted <= hint < policy:
        return hint, "replayd hint", problem
    return policy, "30-day policy", problem


def host_state(days_left: int) -> str:
    if days_left < 0:
        return "past-due"
    return "due" if days_left <= DUE_SOON_DAYS else "ok"


def make_rows(
    data: dict[str, Any], golden: str | None, today: date
) -> tuple[list[dict[str, Any]], list[str]]:
    """Rows (host first) and the notes status prints under them."""
    notes: list[str] = []
    host = find(data, HOST, BUNDLE_ID)
    row: dict[str, Any] = {
        "what": HOST,
        "scope": "host",
        "subject": BUNDLE_ID,
        "state": "missing",
        "granted_on": None,
        "next_due": None,
        "days_left": None,
    }
    if host is not None:
        granted = date.fromisoformat(host["granted_on"])
        due, source, problem = effective_due(granted)
        days_left = (due - today).days
        row.update(
            state=host_state(days_left),
            granted_on=host["granted_on"],
            next_due=due.isoformat(),
            days_left=days_left,
        )
        notes.append(f"due source: {source}")
        if problem is not None:
            notes.append(
                f"note: the replayd approvals file is {problem}; "
                f"using the {POLICY_DAYS}-day policy"
            )
    rows = [row]
    guests = [g["subject"] for g in data["grants"] if g["what"] == GUEST]
    for name in [golden] if golden is not None else guests:
        g = find(data, GUEST, name)
        rows.append(
            {
                "what": GUEST,
                "scope": "guest",
                "subject": name,
                "state": "ok" if g is not None else "missing",
                "granted_on": g["granted_on"] if g is not None else None,
                "next_due": None,
                "days_left": None,
            }
        )
    return rows, notes


def describe(row: dict[str, Any], notes: list[str]) -> str:
    if row["what"] == GUEST:
        if row["state"] == "missing":
            return f"Accessibility in {row['subject']}: not recorded"
        return f"Accessibility in {row['subject']}: ok, granted {row['granted_on']}"
    if row["state"] == "missing":
        return "Screen Recording (RecordWindow): not granted yet"
    left, due = row["days_left"], row["next_due"]
    source = notes[0].removeprefix("due source: ")
    when = f"past due since {due}" if left < 0 else f"due {due} ({left} days left)"
    return (
        f"Screen Recording (RecordWindow): {row['state']}, "
        f"granted {row['granted_on']}, re-confirmation {when}, {source}"
    )


def cmd_status(data_dir: Path, as_json: bool, golden: str | None, today: date) -> int:
    rows, notes = make_rows(load(data_dir / "vm" / "grants.json"), golden, today)
    bad = [r for r in rows if r["state"] != "ok"]
    if as_json:
        print(json.dumps({"rows": rows}, indent=2))
        return 4 if bad else 0
    for r in rows:
        print(describe(r, notes))
    for line in notes[1:]:
        print(line)
    if rows[0]["state"] != "ok":
        print()
        print(STEPS, end="")
    for r in rows[1:]:
        if r["state"] != "ok":
            print()
            print(GUEST_STEPS.format(name=r["subject"]), end="")
    return 4 if bad else 0


def cmd_request(data_dir: Path, today: date) -> int:
    vm = data_dir / "vm"
    app = vm / "helpers" / "RecordWindow.app"
    if not app.is_dir():
        raise Stop(3, f"RecordWindow is not built ({app}); build the recorder first")
    path = vm / "grants.json"
    data = load(path)  # an invalid file stops here, before the recorder starts
    report = vm / "access.json"
    report.unlink(missing_ok=True)
    cmd = ["open", "-g", "-n", "-W", str(app)]
    cmd += ["--args", "--request-access", "--report", str(report)]
    try:
        subprocess.run(cmd, check=False, timeout=REQUEST_TIMEOUT)
    except subprocess.TimeoutExpired:
        raise Stop(3, "the recorder did not answer in time") from None
    if not report.exists():
        raise Stop(3, "the recorder did not start: no report was written")
    try:
        status = json.loads(report.read_text(encoding="utf-8")).get("status")
    except (json.JSONDecodeError, AttributeError):
        raise Stop(3, "the recorder did not start: its report is unreadable") from None
    if status == "denied":
        subprocess.run(["open", PANE_URL], check=False, timeout=30)
        print(STEPS, end="")
        return 3
    if status != "ok":
        raise Stop(3, f"the recorder reported {status!r}")
    host = find(data, HOST, BUNDLE_ID)
    if host is None:
        host = {
            "what": HOST,
            "scope": "host",
            "subject": BUNDLE_ID,
            "granted_on": today.isoformat(),
            "next_due": None,
            "due_source": None,
        }
        data["grants"].insert(0, host)
    else:
        due = effective_due(date.fromisoformat(host["granted_on"]))[0]
        if host_state((due - today).days) != "ok":
            host["granted_on"] = today.isoformat()  # the user re-confirmed
    due, source, _ = effective_due(date.fromisoformat(host["granted_on"]))
    host["next_due"], host["due_source"] = due.isoformat(), source
    save(path, data)
    print(f"Screen Recording is granted to RecordWindow (next confirmation {due}).")
    return 0


def cmd_record_guest(data_dir: Path, golden: str, today: date) -> int:
    path = data_dir / "vm" / "grants.json"
    data = load(path)
    row = find(data, GUEST, golden)
    if row is None:
        row = {
            "what": GUEST,
            "scope": "guest",
            "subject": golden,
            "granted_on": today.isoformat(),
            "next_due": None,
            "due_source": None,
        }
        data["grants"].append(row)
    row["granted_on"] = today.isoformat()
    save(path, data)
    print(f"Accessibility recorded for {golden}.")
    return 0


def golden_name(value: str) -> str:
    if not NAME_RE.match(value):
        raise argparse.ArgumentTypeError(f"not a golden name: {value!r}")
    return value


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="vm_grants.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("status", "request", "record-guest"):
        p = sub.add_parser(name)
        p.add_argument("--data", required=True, type=Path)
        p.add_argument("--today", type=date.fromisoformat, help=argparse.SUPPRESS)
        if name != "request":
            p.add_argument(
                "--golden", type=golden_name, required=name == "record-guest"
            )
        if name == "status":
            p.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    today: date = args.today or date.today()
    try:
        if args.cmd == "status":
            return cmd_status(args.data, args.json, args.golden, today)
        if args.cmd == "request":
            return cmd_request(args.data, today)
        return cmd_record_guest(args.data, args.golden, today)
    except Stop as e:
        print(f"vm_grants.py: {e}", file=sys.stderr)
        return e.code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
