---
phase: 05-tart-vm-recording
plan: 01
subsystem: infra
tags: [tart, vm-safety, bash, allowlist, registry, sha256, stub-tests]

requires:
  - phase: 01-foundation
    provides: spike tartw.sh wrapper pattern (.planning/research/spikes/tartw.sh) and the bash 3.2 TSV script style
provides:
  - tartw.sh, the only door to tart: name regex plus creation registry, flag and subcommand allowlist, TART_NO_AUTO_PRUNE=1 on every call
  - lib.sh paths, registry helpers, atomic vm lock, vm_state and leftover detection
  - doctor.sh read-only VM-mode host preflight (10 rows, exit 4 on any blocking row)
  - display.js awake/locked/console probe (JXA)
  - check-guards.sh offline stub-tart proof of every refusal (ends check-guards: OK)
  - vm_release.py fetch, a release downloader that accepts an asset only on hash agreement
affects: [05-02, 05-03, 05-04, 05-05, 05-06, 05-07, 05-08]

actuals:
  tokens: 18800
  tasks: 3
  commits: 3
plan_head_before: 2af21d96bfa14ec21590b4d31dbba837eea667a2
plan_head_after: f3332eeb8f21f962e6dcbf79f77b841e695c61bd

tech-stack:
  added: []
  patterns:
    - "Allowlist wrapper plus creation registry: a regex alone cannot prove the skill made a VM"
    - "Stub PATH method: stub tart and host commands first on PATH, temp HOME and DATA, resolve-to-stub assertion before any case"
    - "Leftover lock or run clone is a stop with names, never auto-cleaned (RULE 0)"

key-files:
  created:
    - skills/brag-plus/scripts/vm/tartw.sh
    - skills/brag-plus/scripts/vm/lib.sh
    - skills/brag-plus/scripts/vm/doctor.sh
    - skills/brag-plus/scripts/vm/check-guards.sh
    - skills/brag-plus/scripts/display.js
    - skills/brag-plus/scripts/vm_release.py
    - tests/test_vm_guards.py
    - tests/test_vm_release.py
  modified: []

key-decisions:
  - "delete of a regex-valid name that is neither registered nor present is a no-op exit 0 (second delete is idempotent); present but unregistered is a refusal"
  - "clone also refuses when the real folder under the Tart home exists, because APFS folds case and Unicode there and tart list may not show it"
  - "vm_lock_release only releases a lock whose owner pid is the caller's, so one script can never free another session's lock"
  - "--confirm-sha256 that differs from the computed hash is always a mismatch (exit 1), even when published hashes agree"
  - "sources for a trust-on-first-use accept is [confirm] with tofu true"

patterns-established:
  - "Every tart call is TART_NO_AUTO_PRUNE=1 tart ... with an argument array, never a built string"
  - "Registry written pending before the clone, ok after, removed only after tart delete succeeded"

requirements-completed: [VM-08, VM-01]

duration: 62min
completed: 2026-11-30
status: complete
---

# Phase 5 Plan 01: VM safety layer Summary

**One allowlist door to tart (name regex plus creation registry, no prune, no OCI delete), a read-only VM doctor with an awake-display probe, an offline stub-tart guard suite, and a release downloader that trusts an asset only when every published sha256 agrees.**

## Performance

- **Duration:** about 62 min
- **Tasks:** 3 (1 tracer, 2 TDD-style auto)
- **Files created:** 8, modified: 0

## Accomplishments

- tartw.sh: `version | list | get | owned | pull | clone | set | run | stop | ip | delete`. Names `^brag-plus-(golden|run)-[a-z0-9-]+$`; run, set, stop, ip and delete also need a registry entry, so a user's own `brag-plus-golden-x` is refused. Clone refuses an existing target (case-insensitive, on disk, under TART_HOME), any non-printable-ASCII argument, and any source outside the cirruslabs macOS vanilla catalog or a registered golden that is `ok`. The spike's OCI delete exception was not carried over; nothing deletes a cached image.
- Registry lifecycle: pending before the clone, ok after, entry removed only after `tart delete` succeeded; a failed clone leaves the pending entry (still ours for cleanup); a second removal or delete prints a clear message and exits 0.
- lib.sh: paths from `--data` only (HOME and TART_HOME the sole inherited variables), short registry lock plus atomic mv, atomic `mkdir` vm lock with an owner file, `vm_leftovers`.
- doctor.sh rows: host, xcode, tart, tart-home, disk, macos-vms, memory, display, lock, leftovers; `--json` option; only `version`, `list`, `get` reach tart.
- display.js ran on this Mac and printed `{"main":1,"asleep":0,"locked":false,"onConsole":true}` (read-only probe, no tart, no VM).
- vm_release.py: stdlib only, fresh 0700 folder, https only including redirects, exact asset name, size cap and exact size match, agreement across digest, sidecar, spec hash and pin, exit 11 plus `--confirm-sha256` for trust on first use.

## Task Commits

1. **Task 1 (tracer): wrapper, lib, doctor, display.js, guard suite, doctor tests** - `4e00192` (feat)
2. **Task 2: full refusal matrix, registry idempotency, collisions, lock and leftover stops** - `d80ef8f` (test)
3. **Task 3: vm_release.py and tests** - `f3332ee` (feat)

Tracer gate (interactive, `human_verify_mode` end-of-phase, automated-only verify): the task's `<verify>` commands were re-run end to end after the commit of the slice and passed before Task 2 started.

## Verification

- `bash skills/brag-plus/scripts/vm/check-guards.sh` ends `check-guards: OK` (cases a to k plus the NO_PRUNE and foreign-VMs-only-read proof).
- `tests/test_vm_guards.py` 21 tests, `tests/test_vm_release.py` 16 tests, all green; full `unittest discover -s tests` green (677 tests); ruff (E,F,W,I,B,UP,ANN), ruff format, `mypy --strict` clean; shellcheck clean on the four new bash files plus hf.sh and fixture-pipeline-test.sh; `scripts/leak-scan.sh` clean.
- Mutation checks (done in a scratch copy, nothing committed): removing the registry check on delete, the forbidden-flag case, `TART_NO_AUTO_PRUNE=1`, the owner check on run/set/stop/ip, the `-i` on the collision check, the non-ASCII refusal, and the lock `mkdir` each made check-guards.sh fail with the matching case name.
- Per OD-1 nothing called the real tart, booted or listed a VM, touched a keychain, or built a binary. The only host command run outside a stub was the read-only `osascript` display probe the plan's own verify step requires.

## Decisions Made

See frontmatter `key-decisions`.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Fail-open collision check in the first wrapper draft**
- **Found during:** Task 1, while writing `name_exists`
- **Issue:** a `refuse` inside a pipeline or `$(...)` only exits that subshell, so an unreadable `tart list` would have read as "name absent" and allowed a clone.
- **Fix:** `name_exists` captures the list with `|| refuse` in the main shell, so an unreadable list is a refusal.
- **Files modified:** skills/brag-plus/scripts/vm/tartw.sh
- **Commit:** `4e00192`

**2. [Rule 3 - Blocking] display.js `isNil` call**
- **Found during:** Task 1, first run of the probe
- **Issue:** the CFDictionary returned by `CGSessionCopyCurrentDictionary` has no `isNil` in JXA.
- **Fix:** cast and deep-unwrap inside try/catch; null fields when no session dictionary exists.
- **Commit:** `4e00192`

### Plan points handled differently

- The interfaces block lists ten doctor checks while the truth and the task text say "eight rows". Doctor prints all ten (tart-home and memory are the two extra); tests assert the ten.
- Task 2 is marked tdd, but no wrapper or lib change was needed afterwards: Task 1 already enforced every rule the Task 2 cases cover, so the new cases passed on first run. The mutation checks above are the evidence that the cases bite.
- Verification used the maintainer venv by absolute path (`venv/bin/...`) because the worktree has no venv, as the dispatch said.
- Additions beyond the plan, all fail-closed and small: wrapper `--data` shape check (exit 2), the on-disk existence check on clone, owner-pid check on `vm_lock_release`, `--json` on doctor, `owned` output.

## Known Stubs

None. (Stub binaries exist only inside the tests and check-guards.sh.)

## Threat Flags

None. T-05-01 to T-05-04 are mitigated as planned; no new network endpoint or trust boundary beyond the planned GitHub API fetch.

## Known Limits

- `list` and `get` forward their flags unchecked (both are read-only in tart). `run` flags other than the three refused ones are forwarded.
- A SIGKILL leaves the vm lock and run clone; the next start stops naming them (backstop truth), and a stale registry lock directory (killed mid-write) needs a human to remove it after a 10 s wait.
- vm_release.py trust limit is stated in its docstring: a hash on the same release page does not defend against a compromised release; pin and Team ID (05-05) cover that.
- Not run live against the real tart or GitHub by owner decision OD-1: real `tart list --format json` field names (`Name`, `Source`, `State`, `Running`) and `tart get` field `OS` follow the plan and research, and are only exercised against the stub.

## Self-Check: PASSED
