---
phase: 05-tart-vm-recording
plan: 07
subsystem: vm-recording
tags: [session-runner, hold-mode, scene-lib, trap-cleanup, rule-0, stub-guest, harness, bash-3.2]
status: complete
requires:
  - phase: 05-tart-vm-recording
    provides: "05-01 tartw.sh, lib.sh, doctor.sh; 05-02 vm_grants.py, helpers; 05-03 vm_takes.py, vm_footage.py; 05-05 golden.sh and the guest, guest_sh, guest_put, guest_get, rec_start, rec_stop helpers; 05-06 vm-pipeline-test.sh offline leg and the record stage"
provides:
  - "session.sh: one take in a disposable clone of the registered golden, and --hold recon mode, both with a fixed-order trap cleanup"
  - "scene-lib.sh: guest, di, open_app, windows, expect_window, beat, beat_end, guard, settle"
  - "hold.sh: windows, di, snapshot, stop against a held clone"
  - "scenes/textedit.sh and scenes/finder.sh exemplar scenes; references/vm-scenes.md"
  - "tests/vm_session_stubs.py: a shared sandbox (stub tart, guest over ssh and scp, recorder, caffeinate, doctor)"
  - "scripts/vm-pipeline-test.sh --session: a stubbed session's take carried to a delivered video"
affects: [05-08 SKILL.md routing and allowed-tools (session.sh and hold.sh are never pre-approved)]
actuals:
  tokens: 24300
  tasks: 3
  commits: 3
plan_head_before: 0d318e3a84659da8f8deda62ff7d69de92a15ff3
plan_head_after: 891f11b2d407a9c440247fc442622a618b7e3d79
tech-stack:
  added: []
  patterns:
    - "The scene runs in a background subshell and the shell waits for it, so a trapped signal interrupts the wait (a foreground child would defer the trap)"
    - "scene-lib.sh is sourced only inside that subshell; its guest() (no VM argument) never replaces lib.sh's guest VM CMD"
    - "Leftover lock or run clone is checked before doctor, so it is a RULE 0 exit 5, and before vm_takes.py new, so a RULE 0 stop never spends a take"
    - "One stub event log (tart, ssh label, scp, recorder, caffeinate) orders the whole cleanup for assertions"
key-files:
  created:
    - skills/brag-plus/scripts/vm/session.sh
    - skills/brag-plus/scripts/vm/scene-lib.sh
    - skills/brag-plus/scripts/vm/hold.sh
    - skills/brag-plus/vm/scenes/textedit.sh
    - skills/brag-plus/vm/scenes/finder.sh
    - skills/brag-plus/references/vm-scenes.md
    - tests/test_vm_session.py
    - tests/vm_session_stubs.py
  modified:
    - skills/brag-plus/scripts/vm/lib.sh
    - skills/brag-plus/scripts/vm/golden.sh
    - skills/brag-plus/scripts/vm/check-guards.sh
    - scripts/vm-pipeline-test.sh
key-decisions:
  - "Order before any VM exists: argument and vm.json refusal (exit 2), leftover lock or registered run clone (exit 5), doctor (exit 4), helpers built (exit 3), grant request (exit 3), golden stopped plus its config sha256, the vm lock, vm_takes.py new (exit 4), clone"
  - "hold.sh stop writes RUN/vm/hold.stop and waits for the lock to go; it does not signal the hold, so the hold ends with exit 0 through the same cleanup"
  - "guard() writes its description to the take folder (guard.txt) so session.sh can put it in session.txt without parsing stderr"
  - "A recorder that reports denied maps to exit 3 and scene-exit=3 in session.txt, so vm_takes.py verdict records aborted with the reason"
requirements-completed: [VM-01, VM-02, VM-08]
duration: about 3h
completed: 2026-11-30
---
# Phase 5 Plan 07: Session Runner, Recon Hold, Scene Library and Stub Session Harness Summary

**A clone-per-take session runner with a fixed-order trap cleanup (recorder, sync, stop, wait, delete, confirm, sha check, lock), a recon hold, a bash scene library with beat markers and guards, two exemplar scenes and a plain-words-to-scene reference, all proven against stubs, with a stubbed take carried through every gate to a delivered 16:9 and 9:16 video.**

## OD-1 conformance (owner decision, binding)

No real tart, VM, SSH, keychain, signing, grant, recorder or awake display was used, and none of the owner's existing VMs was named or touched. Every test and the harness leg ran with a stub `tart`, `ssh`, `scp`, `open`, `caffeinate` and `doctor.sh` first on PATH, a temp HOME, a temp data dir and a copy of the skill scripts. `preflight.sh --mode vm` and every other command that reaches the real tart were not run. The one real thing the harness leg uses is ffmpeg, Kokoro, Whisper, HyperFrames and Chrome from the maintainer data dir (the same as the offline leg), to build and render the video.

## What was built

- **session.sh**: take mode and `--hold`. The take: clone of the registered golden to `brag-plus-run-<slug>`, display set, `tart run --no-audio --no-clipboard` in the background with all three streams redirected, `tart ip --wait`, console check, driver pushed and sha-checked, `windows.js` pushed, guest prep (input log truncated, NotificationCenter restarted in the guest only, display woken), `demo-input check`, `caffeinate -d -i` on the host, `scene_setup`, `rec_start`, `scene_beats`, `rec_stop`, `input.jsonl` pulled. Cleanup runs from `trap cleanup EXIT` with HUP, INT and TERM ignored from its first line: recorder SIGINT, guest sync, stop, wait for the run PID, delete, confirm gone, golden config sha256 compare, `session.txt`, lock release. Processes are stopped by PID (the scene's children through `pgrep -P`), never by name.
- **scene-lib.sh**: `guest`, `di` (allow-listed sub-commands, each argument `%q`-quoted), `open_app`, `windows`, `expect_window`, `beat` and `beat_end` (host clock via `jq now`, names `[a-z0-9-]{1,32}`), `guard` (exit 75), `settle`.
- **hold.sh**: `windows`, `di`, `snapshot`, `stop`; refuses (exit 2) unless `hold.json` exists, its pid owns the vm lock, and its clone is registered, is a run clone and is running; refreshes the heartbeat; the hold times out after `--idle` minutes (default 20).
- **Exemplar scenes**: TextEdit (type, bold, save; the window is measured with `windows`, moved by a title-bar drag and checked within 40 points) and Finder (new-folder, view); both shellcheck clean, a guard after every beat.
- **references/vm-scenes.md**: order of work, recon with the hold, measuring instead of assuming, vm.json and scene.sh, the function table, the exit-code table, judging a take, the retake ladder, the three-take budget with `vm_takes.py extend` only on the user's yes, and an explicit list of what is not verified live.
- **Stub sandbox (tests/vm_session_stubs.py)**: shared by the unit tests and the harness. The stub recorder writes a synthetic take timed from the real clock and from the events the stub driver logged, so a scene's own beats, input log and video agree.
- **Harness `--session`**: `session.sh` runs the TextEdit scene on the stubs; the take it leaves goes through vm_takes frames and verdict, normalize (trim computed from the real beats), align, compose, render, encode, scan, review gate and delivery in 16:9 and 9:16, then reopen finds 17 fresh stages and the report says "take 1 of 3".

## Verification

- `venv/bin/python -I -m unittest discover -s tests -p test_vm_session.py`: 20 tests OK (about 45 s). Tracer (two beats to a take, order of tart calls, no run of the golden, ledger takes it to take 1 of 3), `di` quoting a semicolon and `$(...)`, SIGINT then INT, TERM and HUP during a slow stop, guard 75 then verdict aborted, denied recorder 3 then verdict aborted, bad beat name, budget 4 before any clone, leftover lock 5, leftover run clone 5, changed golden 5 with both shas, failed delete 5 and never retried, five bad vm.json golden names refused before any tart call, blocked doctor 4, SIGKILL leftovers plus a concurrent session naming the holder, four hold tests (commands, refusals, idle timeout, leftover after a killed hold), both exemplar scenes.
- `bash scripts/vm-pipeline-test.sh --session`: last line `vm-pipeline: OK` (stub session, sync gap 0.067 s, 402 frames, both shapes delivered, 17 stages fresh). The offline leg without `--session` still ends `vm-pipeline: OK`.
- `check-guards.sh` ends `check-guards: OK` with new cases o (no direct tart call, no kill by name, no Automation prompt in session.sh, hold.sh, scene-lib.sh) and p (`di` quotes a semicolon so one argument reaches the guest, and an unknown sub-command is refused).
- ruff (E,F,W,I,B,UP,ANN), `ruff format --check`, `mypy --strict` over scripts and tests clean; shellcheck clean on every vm script, both scenes, hf.sh, fixture-pipeline-test.sh and vm-pipeline-test.sh; `scripts/leak-scan.sh` clean.
- Full `unittest discover -s tests`: 887 tests OK (about 5 minutes; 829 before this plan plus the 20 here and the 05-06 additions).
- Mutation checks (reverted, nothing committed): removing `trap '' HUP INT TERM` from cleanup fails the signal test (it did not at first, see Deviations); changing the clone run to `tw run "$GOLDEN"` fails the tracer.
- Acceptance greps: `trap cleanup EXIT` 1, `--no-clipboard` 1, `beats.jsonl` in scene-lib.sh 2, kill-by-name pattern 0, `def test_` 20, `hold.json` in hold.sh 2, `trap '' HUP INT TERM` 1, `scene_beats` and `vm_takes.py extend` in vm-scenes.md present, `guard ` in textedit.sh 7, `--session` in the harness 4.

## Task Commits

1. **Task 1 (tracer): session.sh, scene-lib.sh, shared lib.sh scripts, tests** - `17c5232` (feat). The tracer gate (interactive, `human_verify_mode` end-of-phase, automated-only verify): the unit test, shellcheck, check-guards and leak scan were re-run end to end after the slice and passed before Task 2.
2. **Task 2: edges and the recon hold** - `fecf2c9` (feat)
3. **Task 3: scenes, reference, harness leg** - `891f11b` (feat)

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] errexit was silently off inside the scene**
- **Found during:** Task 1 (the first `di` failure did not end the take; the session returned 0)
- **Issue:** the scene ran in a subshell started from a function that was called in an `||` list, and bash ignores `set -e` in that whole context, so a failed step did not stop the scene.
- **Fix:** `run_scene` is called plainly and reports through `scene_result`; the subshell starts with `set -e` and uses `;` between the sourced files and the function.
- **Commit:** `17c5232`

**2. [Rule 1 - Bug] the second-interrupt test did not bite**
- **Found during:** Task 2 mutation check (removing `trap '' HUP INT TERM` left the SIGINT test green)
- **Issue:** bash does not re-enter a trap for a signal whose handler is already running, so a second SIGINT could never abandon cleanup; the test proved nothing.
- **Fix:** the test sends INT, TERM and HUP during the slow stop; the mutation now fails it.
- **Commit:** `fecf2c9`

### Plan points handled differently

- **Order of the pre-checks**: the plan lists doctor, grant, `vm_takes.py new`, lock, leftover check. The leftover check runs first (before doctor), because doctor's own lock and leftovers rows would otherwise end it as exit 4 instead of the RULE 0 exit 5, and `vm_takes.py new` runs after the lock so a RULE 0 stop never spends one of the three takes. A second leftover check for this run's own clone name runs under the lock.
- **`--python PY`** was added (as in golden.sh) so the tests and the harness can run the Python scripts without a venv in DATA.
- **GS_READY moved** from golden.sh to lib.sh (identical text) so session.sh shares it; golden.sh's own copy was removed.
- **`guard` writes `guard.txt`** in the take folder (not parsed from stderr) and session.sh copies it into `session.txt`.
- **`hold.sh stop`** writes a stop file instead of signalling the hold, so a stop ends with exit 0 through the same cleanup.
- **The guest window list** runs under `launchctl asuser` with `sudo -n` (the same way golden.sh runs its other JXA helpers) so CoreGraphics can see the GUI session; the plan said a plain `osascript -l JavaScript`. Unverified live.
- **Accessibility not granted** (`demo-input check` not 0 in a take) ends the take with exit 3 and a message, since it is another manual grant.
- **Test-only knobs** (documented in the script headers): `BRAG_PLUS_TEST_SETTLE_SCALE` (scene-lib.sh), `BRAG_PLUS_TEST_IDLE_UNIT_SECS` (session.sh), and the existing `BRAG_PLUS_POLL_SECS`.
- **Stub open as a recorder**: the harness leg's take.mov and take.json are synthetic (ffmpeg, from tests/vm_fixture.py) but timed from the real clock and from the stub driver's logged events, not fixed constants.

## Known Stubs

None in shipped code. The stub tart, guest, recorder, caffeinate and doctor exist only in tests/vm_session_stubs.py.

## Threat Flags

None beyond the plan's register. T-05-27 (only brag-plus-run- clones of a registered golden through tartw.sh, golden never run, sha before and after, leftovers are RULE 0 stops, check-guards case o), T-05-28 (scene functions act only in the guest, `di` allow-list and `%q` quoting tested with a semicolon, session.sh never pre-approved, a note for 05-08), T-05-29 (fixed-order trap, later signals ignored, PIDs not names, background runs) and T-05-30 (recorder targets only the clone's window by title; the delivered video still goes through the Phase 4 scan, which the harness leg runs) are implemented and tested. One note for 05-08: scene.sh is Claude-authored bash that runs on the host as the user; it is not sandboxed beyond using scene-lib.sh by convention, so SKILL.md must keep `session.sh` and `hold.sh` out of `allowed-tools`.

## Residual risk (not exercised, per OD-1)

First live exercise for a user's first take (the plan's flagged assumptions): real Tart timing, a macOS VM slot being released after a stop (A10), `tart stop --timeout`, `tart ip --wait` and the real `tart get` JSON field names, dropped inputs in real takes, TextEdit and Finder shortcuts on macOS 27.2, the guest's NotificationCenter and Tips behavior, `lsappinfo` output and the window list under `launchctl asuser`, the real doctor output when session.sh calls it, and the Tart window being on the current Space. The host clock and the guest clock (A13) are both the real clock in the stubs, so the sync gate has not met a real offset.

## Self-Check: PASSED

- Files present: session.sh, scene-lib.sh, hold.sh, textedit.sh, finder.sh, vm-scenes.md, test_vm_session.py, vm_session_stubs.py.
- Commits 17c5232, fecf2c9, 891f11b are ancestors of HEAD.
