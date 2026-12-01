---
phase: 06-readme-and-pre-publish-scrub
plan: 03
subsystem: release
tags: [scrub, privacy, leak-scan, planning-docs]

requires:
  - phase: 06-readme-and-pre-publish-scrub
    provides: "06-01: identity-term leak scan, untracked terms file, scrub map and applier"
provides:
  - every tracked .planning file free of home paths, dev paths to other local projects, username, host names, keychain file paths, email, owner VM names and private project names
  - scripts/leak-scan.sh scanning the whole tracked tree (no .planning or .claude exclusion)
  - REL-01 and Phase 6 success criterion 1 worded without the private project names (D-04)
affects: [06-04]

actuals:
  tokens: 82000    # chars/4 over the plan diff (git diff, default context)
  tasks: 3
  commits: 3

tech-stack:
  added: []
  patterns:
    - "Map-driven scrub (untracked map, boundary-aware applier) first, then hand fixes for what a map cannot express"
    - "Docs that quote leak patterns or invent example leaks describe them in words or point to scripts/leak-patterns.txt"

key-files:
  created:
    - .planning/phases/06-readme-and-pre-publish-scrub/06-03-SUMMARY.md
  modified:
    - scripts/leak-scan.sh
    - .planning/PROJECT.md
    - .planning/ROADMAP.md
    - .planning/REQUIREMENTS.md
    - .planning/STATE.md
    - ".planning/research/ (6 files)"
    - ".planning/phases/01-05 (47 files)"

key-decisions:
  - "The guest dscl example in 05-RESEARCH uses the same \"/Users/$(id -un)\" form the shipped golden.sh uses, instead of the literal guest user path"
  - "The 01-RESEARCH copy of the leak-pattern list became a one-paragraph description pointing at scripts/leak-patterns.txt"

requirements-completed: [REL-02]

duration: 20min
completed: 2026-11-30
status: complete
plan_head_before: 93a67e70e9cb2a23bd590e20c70fcf29bd0beb99
plan_head_after: 941cbb3
commits: 3
---

# Phase 6 Plan 03: Scrub .planning and scan the whole tree Summary

**Every tracked `.planning` doc is scrubbed to the D-06 placeholders (relative paths, `$HOME`, `~/dev/<project>`, Reference A / Reference B, `<owner-vm-N>`), and `scripts/leak-scan.sh` now scans every tracked file and prints clean locally and in CI mode.**

## Performance

- **Duration:** about 20 min (most of it the unit suite)
- **Completed:** 2026-11-30
- **Tasks:** 3
- **Files modified:** 58 (57 `.planning` docs, `scripts/leak-scan.sh`)

## Accomplishments

- Scrub map applied to 47 files: 353 replacements (18 in the four top-level docs, 335 across `.planning/research` and the phase 1-5 folders). The phase 6 folder was left out of the applier runs, as planned; the final scan covers it.
- 30 hand fixes:
  - Task 1 (4): REL-01, Phase 6 success criterion 1 and the PROJECT.md README requirement now say "the author's two earlier hand-built video pipelines" (D-04); a PROJECT.md dev-path example became `~/dev/<project>`.
  - Task 2 (13): quoted macOS home-path examples (planted test paths, `--dir` example, "never use ..." advice) reworded; one doubled placeholder (`<<reference-a>>`) fixed; a CI-runner path example reworded; the guest dscl example aligned with shipped `golden.sh`; two quoted pattern lists described in words.
  - Task 3 (13): the copied leak-pattern list in 01-RESEARCH replaced by a description pointing at `scripts/leak-patterns.txt`; invented example emails at short domains, Windows user-folder paths, a temp-folder path, `.local` file names, a lower-case username example and keychain file names described in plain words.
- `scripts/leak-scan.sh`: the `.planning` pathspec exclusion and its comment removed. The self-exclusions and audio exclusions stay.
- Spot-read diffs for every phase plus research PITFALLS, STACK, FEATURES, ARCHITECTURE and the phase 5 PATTERNS/RESEARCH docs: Reference A is consistently the HyperFrames 0.7.5 composition (Phase 1 spike), Reference B the recorder/synth/normalize/golden-VM source (Phases 2 and 5); the owner's five VMs read as `<owner-vm-1>` to `<owner-vm-5>`; table rows still line up.
- The pan-and-zoom effect named after a person was left as is (not the owner).

## Task Commits

1. **Task 1 (tracer): top-level docs** - `264f0f2` (docs)
2. **Task 2: map over research and phases 1-5** - `16359af` (docs)
3. **Task 3: scan .planning, residual hand fixes** - `941cbb3` (chore)

## Gates (final, on 941cbb3)

| Gate | Result |
|------|--------|
| `grep -c "':!.planning'" scripts/leak-scan.sh` | 0 |
| `bash scripts/leak-scan.sh` (shared terms file, tart stubbed to fail) | `leak-scan: clean` (exit 0); notes: generic host name skipped, tart list failed so VM names come from the terms file |
| `CI=1 bash scripts/leak-scan.sh` | `leak-scan: clean` (exit 0), with the expected `LEAK_EXTRA_REGEX` note |
| `CI=1 LEAK_TERMS_FILE=<terms> bash scripts/leak-scan.sh` | `leak-scan: clean` (exit 0) |
| Task 1 and Task 2 automated verifies (terms, home paths, dev paths over `.planning`) | OK |
| `ruff check --select E,F,W,I,B,UP,ANN --target-version py310 .` | All checks passed |
| `ruff format --check .` | 220 files already formatted |
| `mypy --strict skills/brag-plus/scripts/*.py tests/*.py` | no issues in 66 source files |
| full unit suite (`unittest discover -s tests`) | 934 tests OK in 597 s (exit 0, tart stubbed) |
| `claude plugin validate . --strict` | Validation passed |
| `shellcheck scripts/leak-scan.sh` | clean |

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Task 2's own verify needed some Task 3 hand fixes early**
- **Found during:** Task 2
- **Issue:** the Task 2 verify regex for absolute home paths also matches quoted `...` examples, so twelve quoted examples (ten home paths, two dev paths) had to be reworded in Task 2 rather than Task 3.
- **Fix:** reworded them in Task 2 (counted under Task 2 above).
- **Commit:** `16359af`

**2. [Process] No real `tart` call during the scan**
- **Found during:** Task 3
- **Issue:** the local scan runs a read-only `tart list`; this run was told not to run any tart command.
- **Fix:** every local scan and the unit suite ran with a stub `tart` (exit 1) first on PATH, so the scan took VM names from the terms file only (the owner's VM names are in it).
- **Commit:** none

**3. [Process] STATE.md / ROADMAP.md progress not advanced here**
- **Issue:** plan 06-02 runs in parallel and the orchestrator owns STATE.md.
- **Fix:** left the plan counter, metrics and requirement checkboxes to the orchestrator after merge; this plan only changed the one STATE.md line the map flagged.

## Known Stubs

None.

## Threat Flags

None. No new surface; the private terms, map and applier stayed untracked outside the worktree.

## Self-Check: PASSED

- Commits 264f0f2, 16359af, 941cbb3 are on HEAD; scripts/leak-scan.sh and this SUMMARY exist.
