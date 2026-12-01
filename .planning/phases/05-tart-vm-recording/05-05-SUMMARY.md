---
phase: 05-tart-vm-recording
plan: 05
subsystem: vm-recording
tags: [golden-vm, tart, ssh-hardening, release-install, codesign, resumable-steps, stub-guest]
requires:
  - phase: 05-tart-vm-recording
    provides: "05-01 tartw.sh, lib.sh, doctor.sh, vm_release.py; 05-02 build-helpers.sh, vm_grants.py, record-window and demo-input sources"
provides:
  - "golden.sh: plan, run, status, up, down, snapshot, di, finish, remove (15 resumable steps, exit 10/11/12 stops)"
  - "lib.sh: guest, guest_sh, guest_put, guest_get, gsvars, recorder_ready, rec_snapshot, rec_start, rec_stop"
  - "references/vm-golden.md: the guided flow Claude follows with the user"
  - "stub-guest test approach (stub ssh answering from a state file, mock release server) for 05-07 to reuse"
affects: [05-06, 05-07, 05-08]
tech-stack:
  added: []
  patterns:
    - "Guest scripts live in variables (read -r -d ''), never as heredocs inside $(...) (bash 3.2 mis-parses them); each carries a '# gs:<tag>' line the test stub answers by and reads its own state back as key=value lines"
    - "Stub guest: one Python file serves ssh, scp, ssh-keygen, ssh-keyscan, open and ffmpeg; a state.json plus a tiny guest file system; the stub enforces the pinned host key, key auth and the askpass password"
    - "A skill copy with a shim vm_release.py (real module, local mock API base) so golden.sh runs the real fetch without network"
key-files:
  created:
    - skills/brag-plus/scripts/vm/golden.sh
    - skills/brag-plus/references/vm-golden.md
    - tests/test_vm_golden.py
  modified:
    - skills/brag-plus/scripts/vm/lib.sh
    - skills/brag-plus/scripts/vm/check-guards.sh
key-decisions:
  - "Steps carry their own idempotent check; golden.json 'done' is a cache. The VM itself is not a once-only step: every later step calls ensure_up, which adopts our own lock, releases our own stale lock when the VM is stopped, and refuses a lock of any other purpose with exit 4 naming it."
  - "No sshd restart: macOS starts sshd per connection, so the 000-brag-plus.conf drop-in applies to the next login (the reference did the same); a kickstart -k would kill the very session doing the work. The proven refusal is the check."
  - "An app with no Team ID is refused (nothing to pin). A failed verification (codesign, Team ID pin, minimum macOS) removes the copy from /Applications."
  - "Do Not Disturb is left to the Claude-driven desktop-clicks step (scripted Focus clicks are fragile); the scripted step covers Software Update, widgets, Dock recents and the wallpaper."
  - "Wallpaper and the app's quit use NSWorkspace / NSRunningApplication through JXA run under launchctl asuser, so no Apple events and no Automation prompt (research A8, unverified live)."
requirements-completed: [VM-01, SETUP-04, VM-08]
duration: ~2h
completed: 2026-11-30
status: complete
actuals:
  tokens: 31900
  tasks: 3
  commits: 3
plan_head_before: 23042f743f77423426402940adb1ce3009166fa3
plan_head_after: 18e75aa1495100a8a9e4b3e7629799333663800b
---

# Phase 5 Plan 05: Golden VM builder Summary

**A resumable, idempotent golden builder: clone a cirruslabs vanilla image, lock SSH down to a per-golden key and prove it, give the guest a neutral Demo identity, install the app from its published release with two hash checks, a codesign check and a pinned Team ID, stop only where macOS forces a person (exit 10) or Claude must click (exit 12), all proven end to end against a stub guest.**

## OD-1 conformance (owner decision, binding)

No real tart, VM, SSH, keychain, signing, grant or display was used, and none of the owner's existing VMs was named or touched.

- Tests ran with a stub `tart`, `ssh`, `scp`, `ssh-keygen`, `ssh-keyscan`, `open` and `ffmpeg` first on PATH, a temp HOME, DATA and TMPDIR, and a stub `doctor.sh` (the real doctor reads the host). The release server is a local mock on 127.0.0.1 reached through a skill copy whose `vm_release.py` is a shim around the real module.
- `check-guards.sh` runs with its own stub tart and failing host stubs.
- Nothing was written under the maintainer data directory.

## What was built

- **golden.sh** (`plan`, `run`, `status`, `up`, `down`, `snapshot`, `di`, `finish`, `remove`). Steps, in order: preflight, clone, display, up, ssh-identity, identity, driver, grants-request, desktop-scripted, app-install, human-grants, grants-verify, desktop-clicks, app-first-run, finish. Each is recorded in `golden.json` after it completes; a second run skips finished steps (the stub log shows no second clone, key generation, bootstrap or install). Exit codes: 10 human stop (numbered steps, once per transition so `human_stops` is 1), 11 hash confirmation (trust on first use, then `--confirm-sha256`), 12 Claude-driven step (`--mark` records it), 4 doctor blocked or foreign lock, 3 helper not built, 2 usage or refusal.
- **SSH identity**: per-golden ed25519 key (0600 in a 0700 folder), the image's published default password used once through a one-time askpass script (`SSH_ASKPASS_REQUIRE=force`, removed afterwards, never logged or stored), regenerated guest host keys pinned in a private known_hosts with `HostKeyAlias`, `authorized_keys` reduced to the one key, `000-brag-plus.conf` with password and keyboard-interactive off, `sshd -t`, then a no-key login must fail with `Permission denied (publickey).` or the step fails.
- **Neutral identity**: ComputerName Demo, HostName and LocalHostName demo, account real name Demo, `~/.brag-plus-guest` marker holding the golden's name, short prompt; every value read back. From then on every guest call asserts the identity inside the same SSH session (exit 97).
- **App install**: `vm_release.py fetch` on the host (hash agreement), scp to a fixed guest file name, second hash in the guest, image opened only in the guest, one `.app` to `/Applications`, `lsregister`, then `codesign --verify --deep --strict`, Team ID, identifier, version and minimum macOS read in the guest and checked on the host; any failure removes the copy. Team ID and sha256 are pinned in `golden.json`; a later different Team ID stops the step.
- **lib.sh**: `guest` (argv quoted with `%q`, nothing eval'd), `guest_sh` (script on stdin), `guest_put`, `guest_get`, `gsvars` (safe-character allowlist for values sent into a guest script), `recorder_ready`, `rec_snapshot`, `rec_start`, `rec_stop`. `GUEST_GOLDEN` lets a run clone use its golden's key and host key.
- **vm-golden.md**: what to ask, `spec.json`, plan first, each exit and what to do, the exit-10 steps word for word, Claude-driven steps (snapshot, coordinates, di, mark), resume, status, removal and the shared image cache, honest time, and an explicit list of what is not verified live.

## Verification

- `tests/test_vm_golden.py`: 27 tests, all pass (stub guest). Covers the tracer (spec to exit 10, grants flipped, exit 12, two marks, exit 0, golden.json complete, one human stop, no delete, no pull, every tart call carries the no-prune variable), password never in a log, golden.json or DATA, resume after an interruption with the runner killed, second run after finish, plan read-only, unregistered name, ten spec refusals, changed spec, doctor block, mark refusal, missing helpers, three SSH hardening failures, five app-install failures plus exit 11 and a wrong confirm hash, base golden, foreign lock on run and on up, di/snapshot/down following the lock, status, remove (foreign refused, running refused, registered removed, image kept), recorder start and stop.
- `check-guards.sh` ends `check-guards: OK` with new cases l (plan read-only, refusals before any change), m (remove through the wrapper, never an image, di refused while down), n (no direct tart call, no Automation call in golden.sh).
- Full `unittest discover -s tests`: 829 tests, OK (about 6 minutes; test_vm_golden.py alone is about 2.5 minutes because each case drives golden.sh through many stub processes).
- ruff (E,F,W,I,B,UP,ANN), `ruff format --check`, `mypy --strict` clean; shellcheck clean on golden.sh, lib.sh, the other vm scripts, hf.sh and fixture-pipeline-test.sh; `scripts/leak-scan.sh` clean.
- Mutation checks (scratch copy outside the repo, nothing committed): dropping the `Permission denied (publickey).` check, the guest hash comparison, and the Team ID pin comparison each made the matching test fail.
- Acceptance greps: `SSH_ASKPASS_REQUIRE=force` 1, `Permission denied (publickey)` 1, `vm_release.py` 2, direct `tart (clone|run|stop|delete|set)` 0, `osascript -e|System Events` 0, `sshd-keygen-wrapper` 2, `partly manual` 1, `golden.sh remove` 1, `confirm-sha256` 2, `def test_` 27, `golden` in check-guards 3 or more.

## Task Commits

1. **Task 1 (tracer): golden builder end to end on a stub guest** - `6beafeb` (feat). The tracer gate (interactive, `human_verify_mode` end-of-phase, automated-only verify): the task's verify commands were re-run end to end after the slice and passed before Task 2.
2. **Task 2: refusals, wrapper-only proof, removal** - `7c8cdb2` (test)
3. **Task 3: vm-golden reference** - `18e75aa` (docs)

The refusal, resume and app-check tests (Task 2's behavior list) were written together with the tracer in one file and passed on first run, so Task 1's commit holds them; Task 2's commit adds the check-guards cases and the foreign-lock `up` test. The mutation checks are the evidence the tests bite.

## Deviations from Plan

### Plan points handled differently

- **Parent-process proof for "golden.sh never calls tart directly"**: after `exec`, a stub tart cannot see tartw.sh in its process tree (the wrapper replaces itself with tart), so the planned "parent is golden.sh" check cannot work. Replaced by: golden.sh contains no direct tart call and never sets the no-prune variable (static case n), and the existing proof that every tart call in the log carries it (only tartw.sh sets it) now covers golden.sh's calls.
- **No sshd restart** (plan text: "restart sshd"): macOS starts sshd per connection; `launchctl kickstart -k` would kill the session doing the work. The no-key refusal proof is what decides.
- **Do Not Disturb** moved to the Claude-driven `desktop-clicks` step (needs clicks; plan allows Automation-prompting items to move there). The golden's list of scripted settings is Software Update keys, widgets, Dock recents, wallpaper.
- **Software Update and App Store keys** that macOS keeps rewriting print a note and do not stop the step (the reference found `AutomaticCheckEnabled` cannot be held at 0 on 27.2); widgets and Dock recents must read back exactly.
- **An app with no Team ID is refused** (the plan pins the Team ID; nothing to pin on an unsigned or ad-hoc app).
- **Stale own lock**: a lock whose purpose is this golden, with the VM stopped, is released and the VM restarted. This is narrower than RULE 0's "leftover lock is a stop" because nothing is at risk (our VM, stopped); a lock of any other purpose is still exit 4 naming it. Needed for the "resume after the runner was killed" behavior.
- **One download folder per attempt** (`vm_release.py` requires a new `--out`), so an exit-11 attempt leaves a folder that the confirm run's success removes along with its own.
- **Quit and wallpaper helpers are JXA files written by golden.sh from its own text** and pushed to the guest, not repo files (the plan's file list has none).

### Auto-fixed Issues

**1. [Rule 1 - Bug] pipefail would have reported "image absent" after grep -q closed the pipe**
- **Found during:** Task 1, while writing the existence helpers
- **Issue:** `vm_local_names | grep -q` under `set -o pipefail` can return the writer's SIGPIPE status, reading as "VM absent".
- **Fix:** `vm_exists` and `vm_has_image` capture the list first and grep a here-string.
- **Commit:** `6beafeb`

**2. [Rule 3 - Blocking] bash 3.2 mis-parses heredocs inside `$(...)`**
- **Found during:** Task 1, before the first run (known bash 3.2 behavior; macOS ships it)
- **Fix:** every guest script is a variable defined with `read -r -d ''` at top level and sent through `send`; no heredoc sits in a command substitution.
- **Commit:** `6beafeb`

**3. [Rule 3 - Blocking] the stub `tart ip` needed `--wait`**
- **Found during:** Task 1, first test run
- **Fix:** the stub polls for a live runner when `--wait` is given, as the real command does.
- **Commit:** `6beafeb`

## Known Stubs

None. The stub binaries and the mock release server exist only inside tests/test_vm_golden.py and check-guards.sh.

## Threat Flags

None beyond the plan's register. T-05-16 (key, pinned host key, proven refusal, password through askpass only), T-05-17 (two hashes, guest-only mount, codesign, Team ID pin, minimum OS, permission reset), T-05-18 (privacy prompts are a human stop), T-05-19 (neutral identity, nothing copied but the app and wallpaper), T-05-21 (doctor blocks, a foreign VM is never stopped), T-05-22 (config sha256 recorded at finish) and T-05-SC (only the user-confirmed release download) are implemented and tested.

## Residual risk (not exercised, per OD-1)

First live exercise for a user's first golden, as the plan's flagged assumptions state: A3 (`sshd-keygen-wrapper` listed after the first input request), A7 (fresh MAC on clone; no `--random-mac` added), A8 (wallpaper through NSWorkspace under `launchctl asuser` with no prompt; JXA call shapes are unverified), A11 (the app's own update checks are not disabled by this script), A18 (timing), whether `NSRunningApplication.terminate` quits the app without an Automation prompt, the macOS 27.2 behavior of each desktop default, real `tart list`/`get` field names, `tart ip --wait` and `tart stop --timeout` flags, and the real doctor output when run from golden.sh (the tests stub doctor).

## Self-Check: PASSED

- Files present: golden.sh, lib.sh, check-guards.sh, vm-golden.md, test_vm_golden.py, this summary.
- Commits 6beafeb, 7c8cdb2, 18e75aa are ancestors of HEAD.
