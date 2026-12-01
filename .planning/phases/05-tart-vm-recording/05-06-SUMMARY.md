---
phase: 05-tart-vm-recording
plan: 06
subsystem: vm-recording
tags: [harness, run-record, staleness, preflight, install, tart, stdlib-python, bash-3.2]
status: complete

requires:
  - phase: 05-tart-vm-recording
    provides: vm_takes.py and vm_footage.py (05-03), vm_compose.py (05-04), tartw.sh, build-helpers.sh status, vm_grants.py status and request (05-01, 05-02)
provides:
  - scripts/vm-pipeline-test.sh (offline leg; ends "vm-pipeline: OK")
  - record stage in manifest.py and stages.py (vm only), vm inputs for timing and compose
  - six VM rows in tools.json with preflight detection and install methods
  - references/setup.md VM section
affects: [05-07 session runner (hands a take to this same post path, adds --session to the harness), 05-08 SKILL.md stage records and routing]

actuals:
  tokens: 36000
  tasks: 3
  commits: 3
plan_head_before: 23042f743f77423426402940adb1ce3009166fa3
plan_head_after: 138f5d3620bb0b656f4c514875209670a843a60a

tech-stack:
  added: []
  patterns:
    - "record is an ordinary null-shape stage; its mode gating lives only in required(), so validation never refuses recorded data"
    - "VM files enter timing and compose inputs only when visual_mode is vm, so Phase 2 to 4 hashes are unchanged"
    - "preflight rows read state through the scripts that own it (tartw.sh, build-helpers.sh status, vm_grants.py status), never a second implementation"
    - "install tests run against a copy of the skill scripts with build-helpers.sh and vm_grants.py stubbed; tart and xcode tools are PATH stubs"

key-files:
  created:
    - scripts/vm-pipeline-test.sh
  modified:
    - skills/brag-plus/scripts/manifest.py
    - skills/brag-plus/scripts/stages.py
    - skills/brag-plus/scripts/preflight.sh
    - skills/brag-plus/scripts/install.sh
    - skills/brag-plus/assets/tools.json
    - skills/brag-plus/references/setup.md
    - tests/test_stages.py
    - tests/test_manifest.py
    - tests/test_setup_scripts.py

key-decisions:
  - "The tart version is read through tartw.sh version (read-only), not a direct tart call, so VM-08 (one door to tart) has no exception; the plan allowed one direct call, none is needed"
  - "A Tart that exists is never touched by install.sh tart whatever its version: exit 3 with the manual note. The grep guard (brew upgrade, tart upgrade) stays at 0 and a test fails if the branch is removed"
  - "vm-helpers is one row and one install.sh call (recorder then driver), so the user gives one confirmation for it, the second after the identity's"
  - "vm-screen-recording treats a host grant that is due as ok (date in the detail); past-due and absent are missing"
  - "The harness widens the fixture's moving block to 480 px in memory (vm_fixture.BLOCK) because the 80 px block does not move the frame's mean luma by the sync gate's 0.2 on a 2560 px frame; the gate itself is untouched"

patterns-established:
  - "Harness records stages through manifest.py and ends with reopen.py plan: 17 rows, all fresh"

requirements-completed: [VM-02, VM-05, VM-06, VM-07, SETUP-04, VM-01]

duration: about 2h
completed: 2026-11-30
---

# Phase 5 Plan 06: VM post harness, record stage and VM tool rows Summary

**An offline harness takes a synthetic recorded take through every VM post step and the existing review, privacy-scan and deliver gates in 16:9 and 9:16, run.json learns a vm-only record stage with exact staleness, and the tools stage offers the six VM rows one at a time without ever upgrading Tart.**

Owner decision OD-1 applied: no VM, signing identity, helper build, grant or awake-display recording was made. The take is synthetic (ffmpeg, `tests/vm_fixture.py`); the rows are tested with stubs.

## Accomplishments

- `scripts/vm-pipeline-test.sh`: real Kokoro voice, Whisper word timings and HyperFrames 0.9.104 delivery renders over a 2560x1440 synthetic footage. Steps: `vm_takes.py new`, `frames`, stand-in verdict, `verdict`; `vm_footage.py normalize` (405 frames, sync gap 0.05 s, probe ok); `vm_compose.py align`; `timing.py vtt` and `lanes`; per shape `vm_compose.py compose`, intro copied from the tidy-run fixture, `scaffold.py`, `shape_guard.py comp` and `layout`, `hf.sh check`, render, `encode.py`, `review.py frames`, `frame_scan.py scan` (exit 0, `hits == []`), stand-in review, `review.py gate`, `deliver.py` (six files: `vm-demo` and `vm-demo-9x16`). Every stage is recorded with `manifest.py stage`; `manifest.py show` validates, `reopen.py plan` reports 17 rows all fresh, and `vm_takes.py report` says take 1 of 3. 16:9 draws one keycap ("Save" from a cmd+s) and one zoom; 9:16 prints that the zoom is not drawn and uses the focus panel. Run twice: both passed (about 3 minutes).
- `record` stage: after `voice`, null shape, required only for `visual_mode` vm. Inputs `vm/vm.json` and `vm/scene.sh`. In vm mode `timing` and `compose` also hash `vm/footage.json` and `vm/anchors.json`. A new accepted take, an anchors change or a scene.sh edit therefore makes exactly the stages after it stale; a voice change leaves record fresh. Plain actions name `session.sh`, `vm_footage.py`, `vm_compose.py align` and `vm_compose.py compose`. No STAGE_VERSION bumped.
- Tool rows: `tart` (min 2.41.0, numeric compare, never upgraded), `xcode-tools` (`xcode-select -p` before `xcrun`, which is never called when the first fails), `macos-guest-image` (exact name in `tartw.sh list --format json`), `vm-signing-identity` and `vm-helpers` (from `build-helpers.sh status`), `vm-screen-recording` (host row of `vm_grants.py status --json`). Install methods `tart-image`, `vm-identity`, `vm-helpers`, `vm-grant` plus a tap-form brew formula regex (`owner/tap/name`; `../evil`, `a/b/c/d`, `a/b` refused).
- `references/setup.md`: VM rows table with sizes, image about 30 to 35 GB named as the largest item, identity and helpers as separate confirmations, grants switched on by the user, never-upgrade rule.

## Task Commits

1. Task 1 (tracer): `646eb32` feat(05-06): offline VM pipeline harness and the record stage
2. Task 2: `efdf3af` test(05-06): record stage staleness and compatibility
3. Task 3: `138f5d3` feat(05-06): VM tool rows, read-only detection, one-at-a-time installs

## Verification

- `bash scripts/vm-pipeline-test.sh`: last line `vm-pipeline: OK` (twice). The tracer feedback gate (re-run of the verify end to end) passed before Task 2 and 3 began.
- `test_stages.py` 29 tests, `test_manifest.py` 40, `test_reopen.py` 16, `test_setup_scripts.py` 69; full unit suite 840 tests OK.
- `ruff check --select E,F,W,I,B,UP,ANN`, `ruff format --check`, `mypy --strict` (62 files): clean. `shellcheck` over `install.sh`, `preflight.sh`, `vm-pipeline-test.sh`, `hf.sh`, `fixture-pipeline-test.sh`: clean. `bash scripts/leak-scan.sh`: clean.
- Acceptance greps: `"id": "tart"` 1, `"needed_for": ["vm"]` 6, `tart-image)` 1, `vm_grants.py` in preflight 2, `vm` in setup.md 13, `brew upgrade|tart upgrade` in install.sh 0, `"record"` in test_stages 20, `vm/footage.json` and `vm/anchors.json` and `vm/scene.sh` in stages.py 1 each, `frame_scan.py` and `deliver.py` in the harness 2 each.
- Mutation checks: emptying `VM_FOOTAGE_FILES` fails 2 stage tests; making the Tart refusal in `install.sh` unreachable fails `test_an_installed_tart_is_never_upgraded` (2 subtests). Both reverted.
- The venv named in the plan's verify commands is not in the worktree; the main checkout's venv binaries were used by absolute path, as dispatched.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] The sync gate did not see the fixture's motion on a 2560 px take**
- **Found during:** Task 1 (first harness run: gap 1.383 s outside 0 to 0.3)
- **Issue:** `vm_fixture.make_take` draws an 80 px moving block; on a 2560x1468 frame that shifts the mean luma by under the gate's 0.2, so motion was detected 1.4 s late. A smaller take (as in the unit tests) would pass but is narrower than the 1920 px canvas, so no zoom could be drawn.
- **Fix:** the harness sets `vm_fixture.BLOCK = 480` in memory before `make_take` (no fixture or gate change). Sync gap is then 0.05 s.
- **Files modified:** scripts/vm-pipeline-test.sh
- **Commit:** 646eb32

### Interpretation choices (not deviations from a stated rule)

- **Tart version read:** the plan describes `tart --version` as the one allowed direct tart call; the preflight row calls `tartw.sh version` instead (same read-only effect, no VM-08 exception). The plan's test wording (a stub `tart --version`) holds either way.
- **Task 2 tests-first:** the stage changes (`required`, `inputs_for`, `action_for`) were implemented in Task 1 because the tracer needed the record stage to record and show; Task 2's tests therefore passed on first run (one test of mine was wrong and fixed). Sensitivity was confirmed by the mutation check above. Task 3's tests were written after the code in the same sitting, also confirmed by mutation.
- **Preflight on this Mac:** one manual `preflight.sh --mode vm` run against the real data dir called the real `tart --version` and `tart list --format json` (read-only, through tartw.sh) and reported the cached guest image as pulled, so the owner's Tart state was read but nothing was created, changed or recorded, and no VM was started. All later checks used PATH stubs. The `vm-signing-identity` row read the absent keychain file only.
- **Harness has 17 stage rows, not the 16 of the mockup harness:** the extra row is `record`.

## Known Stubs

None. The harness's `vm/scene.sh` is a documented placeholder (the offline leg never runs a scene) and its verdict and review files are labelled harness stand-ins.

## Known Gaps for Later Plans

- The recording itself (SCK helper, guest driver, a real VFR take, the guest/host clock offset against the sync gate) is not exercised by this plan or this phase's harness; OD-1 accepts that on prior Reference B and Reference A use. 05-07's stub-session leg and the owner's live smoke test cover what can be covered.
- `references/vm-golden.md` is cited by setup.md for the guest Accessibility step; it is created by 05-05 and was not present in this worktree when setup.md was written.
- `vm-screen-recording` ok depends on the host clock for "due"; the tests use the real clock with dates relative to today.
- A `tart list` that fails (for example tart present but its home unreadable) shows the image as missing; the row cannot distinguish "not pulled" from "cannot read".

## Threat Flags

None. The new surface is install data to fixed commands (T-05-23: formula regex with the tap form, image validated by `tartw.sh`'s catalog regex, no sudo or pipe-to-shell, tested), Tart never upgraded (T-05-24, guarded by grep and test), VM files hashed into record, timing and compose (T-05-25, tested), and a temp-folder harness with a clean `frame_scan.py scan` before delivery (T-05-26).

## Self-Check: PASSED

- Files present: scripts/vm-pipeline-test.sh, manifest.py, stages.py, preflight.sh, install.sh, tools.json, setup.md, test_stages.py, test_manifest.py, test_setup_scripts.py.
- Commits present on the branch: 646eb32, efdf3af, 138f5d3.
