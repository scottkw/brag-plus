---
phase: 05-tart-vm-recording
plan: 02
subsystem: vm-recording
tags: [swift, screencapturekit, cgevent, codesign, tcc, grants, stubs]
requires: []
provides:
  - "RecordWindow recorder source (single Tart window, aspect gate, snapshot mode, JSON report)"
  - "demo-input guest driver source (three-part guest guard, check, state, input.jsonl log)"
  - "build-helpers.sh: identity, recorder, driver, status, teardown"
  - "vm_grants.py: status, request, record-guest over $DATA/vm/grants.json"
  - "references/vm-grants.md"
affects: [05-05, 05-06, 05-07, 05-08]
tech-stack:
  added: []
  patterns:
    - "stub binaries first on PATH with a temp HOME and DATA (OD-1)"
    - "report JSON file instead of exit codes for open -W launches"
    - "swiftc -typecheck only; no binary, no signing"
key-files:
  created:
    - skills/brag-plus/vm/swift/record-window.swift
    - skills/brag-plus/vm/swift/demo-input.swift
    - skills/brag-plus/scripts/vm/build-helpers.sh
    - skills/brag-plus/scripts/vm_grants.py
    - skills/brag-plus/references/vm-grants.md
    - tests/test_vm_helpers.py
    - tests/test_vm_grants.py
  modified: []
key-decisions:
  - "A request that finds the recorder granted while the host grant is due or past due counts as the user's re-confirmation and restarts the 30 days; otherwise status would report past due forever."
  - "Test-only openssl override is BRAG_PLUS_OPENSSL (not OPENSSL) so a user's own OPENSSL variable can never redirect the build."
  - "Info.plist is written as a heredoc, not through PlistBuddy, so the stubbed run covers the whole build."
  - "teardown also drops the host-screen-recording row from grants.json (the recreated identity needs a fresh grant date); guest rows stay."
requirements-completed: [SETUP-04, VM-01]
duration: ~1h
completed: 2026-11-30
status: complete
actuals:
  tokens: 23350
  tasks: 3
  commits: 4
plan_head_before: 2af21d96bfa14ec21590b4d31dbba837eea667a2
plan_head_after: 30176c231d504d9eec374a46f2bced31c15b49ec
---

# Phase 5 Plan 02: Recorder, driver and grant tracker Summary

VM mode's two machine-local helpers (a ScreenCaptureKit window recorder that is stably signed per user, and a guest input driver that cannot post on the host), a build script with one subcommand per confirmation, and a grant tracker that says when Screen Recording re-confirmation is due, all proven against stub binaries and never run live on this Mac.

## OD-1 conformance (owner decision, binding)

Nothing in this plan ran the real `tart`, touched a VM, created a keychain or signing identity, built or signed a binary, requested a grant, or needed a display.

- `build-helpers.sh` and `vm_grants.py` were exercised only with stub `xcode-select`, `xcrun`, `security`, `codesign`, `open`, `tccutil` and `openssl` (through `BRAG_PLUS_OPENSSL`) first on PATH, a temp HOME and a temp DATA. `test_stubs_shadow_real_tools` asserts every one resolves to its stub.
- The Swift sources were checked with `xcrun swiftc -typecheck -swift-version 5` only (`-target arm64-apple-macos15.0` for the recorder, `arm64-apple-macos14.0` for the driver). Typecheck writes no binary and signs nothing. **The typecheck test RAN (it was not skipped): Xcode is present on this Mac, both files typecheck clean, and `test_swift_typecheck` reports `ok`.** On a Mac without Xcode tools the test skips with the reason "Xcode command line tools not present".
- The maintainer data dir's `vm` folder, before and after this plan:
  - before: `ls ~/.claude/plugins/data/brag-plus-inline/` showed `hf hf-cache pw venv`, and `.../vm` did not exist.
  - after: the same four entries, and `.../vm` still does not exist. Nothing was created by this plan.

## Tasks

| Task | Name | Commit |
|------|------|--------|
| 1 (tracer) | build-helpers.sh identity/recorder/driver/status/teardown, vm_grants.py request/status slice, stub tests | 242b6a7 |
| 2 | record-window.swift, demo-input.swift, typecheck and source-order tests | 6e7d496 |
| 3 (RED) | failing tests for the grant tracker | c1b0f5c |
| 3 (GREEN) | grant tracker rules, record-guest, vm-grants.md | 30176c2 |

## What was built

- **record-window.swift**: arguments parsed before AppKit is touched; `--request-access`, record (`--title --display --out --report [--seconds] [--pidfile]`) and `--snapshot` modes; the title must match `^brag-plus-(golden|run)-[a-z0-9-]+$` (whole-string match) and the window's owner must be tart, with exactly one on-screen match; cursor hidden; recorded at the window's real pixel size with `titlebar_px` and `content_px` reported; warning "output narrower than 1920 px"; report keys as in the interfaces block. Snapshot uses `SCScreenshotManager.captureImage` (one frame, PNG).
- **demo-input.swift**: guard order is hypervisor flag (`kern.hv_vmm_present` is 1), ComputerName is `Demo`, `~/.brag-plus-guest` exists, all before any event object exists (a test compares source positions). Every reference input-hygiene invariant is kept; `click` gained `--mods`; `check` (0 or 3, posts nothing) and `state` (held modifiers as JSON) are new; the reference's arrow-plus-fn quirk is dropped.
- **build-helpers.sh**: bash 3.2, shellcheck clean. `xcode-select -p` is the first call (exit 3 with nothing else logged). The recorder is signed with the dedicated identity from the dedicated keychain only, and the build fails unless `codesign -d -r-` shows `identifier "dev.bragplus.RecordWindow" and certificate leaf = H"<40 hex>"` (a cdhash line fails and removes the app). The keychain search list is recorded at the start and asserted unchanged at the end. Rebuilds happen only on a source sha256 change (`build.json`). The keychain password is never printed.
- **vm_grants.py**: `status` (read-only; days left; 3-day warning; replayd hint or the 30-day policy, with a note when the plist is absent or unreadable; `--json` host row first), `request`, `record-guest`. Invalid `grants.json` exits 1 without repair. The tracker has no code path that writes a permission.
- **vm-grants.md**: what is granted and why, the three separate confirmations, host and guest steps, what "due" means, the signing-key security note, teardown, and that VM mode is partly manual.

## Verification

- `tests/test_vm_helpers.py`: 15 tests (12 stub-based build/identity/status/teardown tests plus typecheck, guard-order and single-window source checks), all pass.
- `tests/test_vm_grants.py`: 19 tests, all pass (written first and seen red: 19 failures before the implementation).
- ruff (`E,F,W,I,B,UP,ANN`), `ruff format --check`, `mypy --strict`, `shellcheck` (build-helpers.sh, hf.sh, fixture-pipeline-test.sh) and `scripts/leak-scan.sh` are clean.
- Acceptance greps: `list-keychains` 3, `certificate leaf` 2, `Developer ID` 0, `showsCursor = false` 1, `kern.hv_vmm_present` 2, `<reference-b>` 0, `snapshot` 7, `ScreenCaptureApprovals` 2, `Later` 1, `teardown` 2, `TCC.db|tccutil (grant|insert)` in vm_grants.py 0.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing critical functionality] A re-confirmed grant could never leave "past due"**
- **Found during:** Task 3
- **Issue:** The behavior list says a second ok does not move `granted_on`, but taken literally the due date can then never advance after the user re-confirms the monthly prompt, so status would stay past due (exit 4) forever.
- **Fix:** `request` restarts the 30 days only when the existing host row is due or past due at the moment the recorder reports ok. A second ok while the grant is in order does not move it (tested both ways).
- **Files modified:** skills/brag-plus/scripts/vm_grants.py, tests/test_vm_grants.py
- **Commit:** 30176c2

**2. [Rule 2 - Missing critical functionality] teardown also removes the host grant record**
- **Found during:** Task 1
- **Issue:** Teardown resets the grant and deletes the identity, but a surviving host row would keep an old `granted_on` that the next request does not move.
- **Fix:** `teardown` deletes the `host-screen-recording` row with jq and keeps guest rows. Tested.
- **Files modified:** skills/brag-plus/scripts/vm/build-helpers.sh, tests/test_vm_helpers.py
- **Commit:** 242b6a7

### Other deliberate choices (not rule violations)

- The test-only override variable is `BRAG_PLUS_OPENSSL`, documented in the script header, instead of a bare `OPENSSL`.
- `-swift-version 5` is passed to the typecheck as well as to the build (the reference build flag; a Swift 6 default would reject the top-level globals).
- `identity` also runs the Xcode tools check first (the plan names it for the build subcommands; creating an identity that the next step cannot use is worse than stopping early).
- `wait_end` is still logged (the reference does; the interfaces block lists only `wait_start`).
- A replayd hint dated before `granted_on` is ignored as left over from an earlier cycle, so a fresh re-confirmation is not reported past due. Tested.
- The recorder's aspect gate is computed from the window width and the display aspect, so the title bar is the remainder and the effective rule is "title bar 16 to 80 pt" (the 1280x720 display in a 1600x928 window passes; a window that is too tall or too short for the aspect fails with geometry). The window's own title bar height cannot be measured from another app's window, so the "within 1 px" is by construction after rounding to a point.

## Residual risk (not exercised, per OD-1)

These are the first live exercise for a user's first run, as the plan's flagged assumptions state:

- The recorder's grant attribution through `open` on macOS 27 (research A1, A2) and the `SCScreenshotManager` snapshot path (new relative to the reference).
- `kern.hv_vmm_present` inside a Tart guest, and `CGEventSource` flags state over SSH (A12).
- `security create-keychain` and the search list: the man page says create-keychain adds to the search list, while the reference build asserted it unchanged on a live run. If a user's Mac differs, the first `identity` run fails with "the keychain search list changed" instead of silently altering it.
- Real `codesign` designated-requirement text for the self-signed identity (matched on the reference's exact form).

## Known Stubs

None. No placeholder data flows anywhere; the stub binaries are test fixtures only.

## Threat Flags

None beyond the plan's threat model (T-05-05 to T-05-08 mitigations are implemented: single window by regex and owner, three guest checks proven in source order, dedicated keychain with its own confirmation and teardown, grants never switched on by the skill).

## Self-Check: PASSED

- Files: record-window.swift, demo-input.swift, build-helpers.sh, vm_grants.py, vm-grants.md, test_vm_helpers.py, test_vm_grants.py all present.
- Commits 242b6a7, 6e7d496, c1b0f5c, 30176c2 are ancestors of HEAD.
