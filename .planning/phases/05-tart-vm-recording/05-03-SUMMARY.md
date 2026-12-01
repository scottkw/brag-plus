---
phase: 05-tart-vm-recording
plan: 03
subsystem: vm-recording
tags: [ffmpeg, vfr, cfr, sync-gate, take-ledger, review-frames, stdlib-python]
status: complete

requires:
  - phase: 05-tart-vm-recording
    provides: take.json and input.jsonl key names (05-02), pinned in this plan's interfaces block; tests use synthetic files only
provides:
  - vm_takes.py (new, extend, frames, verdict, report, accepted; accepted_take library call)
  - vm_footage.py (normalize, probe; footage.json contract)
  - tests/vm_fixture.py make_take (synthetic VFR take generator) plus cli, write_vm_json, write_verdict helpers
affects: [05-04 vm_compose (reads footage.json), 05-06 stages and vm-pipeline harness, 05-07 session flow, 05-08 SKILL.md references]

actuals:
  tokens: 19100
  tasks: 3
  commits: 4
plan_head_before: 2af21d96bfa14ec21590b4d31dbba837eea667a2
plan_head_after: aed4637c249c1224d034044fef89d1472d7c2e9f

tech-stack:
  added: []
  patterns:
    - "CFR before trim: fps=30 over the whole take, then trim by frame-grid times, then tpad clone freezes"
    - "Single combined crop rect in take.mov pixels shared by frames and normalize (vm_takes.crop_rect)"
    - "Append-only strict ledger; report derived from the ledger alone"
    - "Sync gate runs before the encode, so a failed gate leaves no footage"

key-files:
  created:
    - skills/brag-plus/scripts/vm_takes.py
    - skills/brag-plus/scripts/vm_footage.py
    - tests/vm_fixture.py
    - tests/test_vm_takes.py
    - tests/test_vm_footage.py
  modified: []

key-decisions:
  - "Take count is the number of started ledger lines; aborted and unjudged takes count, so the report cannot hide a failed take"
  - "M in 'take N of M' is the current budget (3, or the extended value), validated against verdict.txt"
  - "Frame-grid tolerance is 1e-6 seconds (not frames) so 1.0333333 passes as 31/30 without float-edge luck"
  - "A verdict with take or verdict lines that do not match is exit 1 and NOT recorded (Claude fixes the file); a stale verdict, blank frames, a bad session or recorder report ARE recorded"
  - "Stale footage.json and footage.mp4 are deleted before any normalize work past argument validation, so a failed run never leaves a pair that looks current"

patterns-established:
  - "Synthetic VFR media: lavfi colour + moving overlay + select to drop static frames; known motion onset to the frame"
  - "Gate failures name the cause and say to investigate (RULE 0), never to widen"

requirements-completed: [VM-02]

duration: about 1h
completed: 2026-11-30
---

# Phase 5 Plan 03: Take Ledger, Review Frames and Gated 30 fps Footage Summary

**Stdlib take ledger with a 3-take budget plus a CFR-first normalizer with a frame-exact trim grid and an inclusive-ms sync gate, all proven on ffmpeg-generated variable-frame-rate takes (no VM).**

## Performance

- Tasks: 3 of 3
- Files: 5 created, 0 modified
- Test counts: 24 tests in test_vm_takes.py, 18 in test_vm_footage.py; full suite 677 tests OK

## Accomplishments

- `vm_takes.py`: `new` allocates takes 01 to 03 and refuses a 4th with exit 4 (no ledger line written); `extend` needs a reason file, goes to at most 8, keeps a 120-character excerpt, and the docstring says it must never be pre-approved; `frames` writes 2 fps frames at 900 and 390 px, contact sheets (4x3 tiles), full.png, merged dense windows from 0.5 s before to 1.5 s after each key_down, down and drag, a blank count (2 fps YMAX under 40) and `required.txt` (written last); `verdict` checks in order (already judged, files, stale verdict, take line, session, recorder report, blank count, dialogs and cursor) and writes exactly one final line; `report` and `accepted` derive from the ledger only.
- `vm_footage.py`: normalize on the accepted take only; every time is a whole number of 30 fps frames within 1e-6 s or exit 2 with the two nearest valid values; one ffmpeg run `crop, fps=30, trim, setpts=PTS-STARTPTS, tpad clone, format=yuv420p` (libx264 crf 14, -g 30, -bf 0, bt709, no audio); ffprobe gates (one h264 yuv420p video, 30/1 for both rates, start_time 0, exact frame count, no audio); sync gate with `tblend` YAVG onset; `footage.json` written last and atomically with sha256 of take.mov, input.jsonl, beats.jsonl and footage.mp4, crop, scale, offset, trims, freezes, frames, first_frame_wall and the sync result.
- `probe` re-checks footage.json against footage.mp4 (key set, sha, ffprobe gates).
- Measured on the tracer take (motion at 2.0 s, down at 1.95 s): gap 0.05 s, 135 frames for trim 1.0 to 4.0 with head 0.5 and tail 1.0, 30/1, start_time 0, title bar gone.

## Task Commits

1. Task 1 (tracer): `127e132` feat(05-03): synthetic VFR take to reviewed frames, verdict and gated 30 fps footage
2. Task 2: `ca123bd` test(05-03): normalize frame grid, sync gate boundaries, refusal paths
3. Task 3: `6d22ff9` test(05-03): take ledger budget boundary, extend, verdict refusals, honest report
4. Wording fix: `aed4637` docs(05-03): vm_takes module docstring says extend is never pre-approved

## Verification

- `unittest discover -s tests -p test_vm_footage.py`: 18 tests OK. `-p test_vm_takes.py`: 24 tests OK. Full suite: 677 tests OK.
- `ruff check --select E,F,W,I,B,UP,ANN --target-version py310`, `ruff format --check`, `mypy --strict` over scripts and tests: clean. `shellcheck hf.sh fixture-pipeline-test.sh`: clean. `bash scripts/leak-scan.sh`: clean.
- Acceptance greps: `fps=30` 1, `tblend` 1, `def make_take` 1, `atempo|setpts=N*PTS` 0, `def test_` 18 (>= 10) and 24 (>= 12), `take budget` 5.
- Mutation check on the prohibition: changing the inclusive gap bound `<=` to `<` fails the max_gap boundary test (gap 0.300 at max_gap 0.3), then reverted.
- The venv named in the plan's verify commands does not exist in the worktree; the main checkout's venv binaries (ruff, mypy, python) were used by absolute path, as the dispatch instructed.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] take.json problems put the absolute run path into the ledger reasons**
- **Found during:** Task 3 (report test output)
- **Issue:** an aborted take recorded "recorder report not ok: missing /full/path/take.json", leaking a local path into a file the report quotes
- **Fix:** read_take_json messages name only `take.json`; a test asserts the run path never appears in the ledger
- **Files modified:** skills/brag-plus/scripts/vm_takes.py, tests/test_vm_takes.py
- **Commit:** 6d22ff9

**2. [Rule 2 - Missing critical functionality] verdict pass must also respect dialogs and cursor, and a missing frames.txt**
- **Issue:** the plan's pass conditions did not cover a verdict.txt that says `verdict: pass` while `dialogs:` names a dialog or `cursor:` is not ok, nor a pass with no review frames at all; either would let a failed beat read as passed (the plan's prohibition)
- **Fix:** both record `fail` with the reason; covered by tests
- **Commit:** 127e132 and 6d22ff9

### Interpretation choices (not deviations from a stated rule)

- The sync gate runs before the encode (the plan lists it after the ffprobe gates). Result is the same files on success; on failure no footage.mp4 is left behind.
- Tasks 2 and 3 are `tdd="true"`, but the behaviours were already implemented when the tracer task was built, so their tests passed on first run rather than starting red. The boundary behaviour was confirmed sensitive by the mutation check above.
- `frames` always exits 0 and prints a warning when blank frames exist (the reference `frames.sh` exited 1); the blank count is enforced at `verdict`, where it records `fail`.

## Known Gaps for Later Plans

- A take aborted before any recording exists is finalised only through `verdict` with a hand-written verdict.txt (no take.mov means the stale-verdict check is skipped and the missing take.json records `aborted`). A dedicated "abort take N with reason" command was not specified and was not added; 05-07's session.sh may want one.
- Takes that never receive a verdict stay `started` in the report. They count toward the take total and the budget, which is the honest behaviour.
- The ledger has no file lock (marked `shortcut:` in code); fine while one agent writes it.
- Assumption A13 (guest and host clocks agree within the sync tolerance) is untested here by design: the fixture log shares the host clock. The first real take in 05-07 is where the gate meets a real clock offset; a repeated trip is a stop for investigation.
- A synthetic ffmpeg VFR mov stands in for a ScreenCaptureKit mov; the first real take runs the same code and gates.

## Known Stubs

None.

## Threat Flags

None. All new surface is local file parsing (take.json, input.jsonl, verdict.txt, session.txt, takes.jsonl) with strict key and type checks and list-form subprocess arguments (T-05-10, T-05-11 mitigated as planned).

## Self-Check: PASSED

- Files present: vm_takes.py, vm_footage.py, tests/vm_fixture.py, tests/test_vm_takes.py, tests/test_vm_footage.py.
- Commits present on the branch: 127e132, ca123bd, 6d22ff9, aed4637.
