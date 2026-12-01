---
phase: 06-readme-and-pre-publish-scrub
plan: 01
subsystem: release
tags: [leak-scan, privacy, bash, git-grep, ruff]

requires:
  - phase: 01-plugin-skeleton-standalone-assets-spikes
    provides: scripts/leak-scan.sh, leak-patterns.txt, leak-allow.txt, leak-guard CI workflow
provides:
  - identity-term pass (private terms file, username, home folder, host names, git email, foreign Tart VM names), never allowlisted
  - generic host-name skip, so a local run on the owner's Mac prints clean
  - --history [<rev>...] mode over file contents and commit metadata
  - .claude/ scanned and scrubbed; .planning still excluded until plan 06-03
  - whole-tree `ruff format --check .` green
  - untracked terms file, scrub map and scrub applier (staged in the session scratchpad, see below)
affects: [06-02, 06-03, 06-04]

actuals:
  tokens: 13000
  tasks: 3
  commits: 5

tech-stack:
  added: []
  patterns:
    - "Tree scan is one `git grep --untracked` per pass over a shared pathspec; --history reuses it per commit"
    - "Tests build every private-looking value from pieces and isolate git config with GIT_CONFIG_GLOBAL=/dev/null; stub hostname, scutil and tart on PATH"

key-files:
  created:
    - .planning/phases/06-readme-and-pre-publish-scrub/06-01-SUMMARY.md
  modified:
    - scripts/leak-scan.sh
    - scripts/leak-patterns.txt
    - scripts/leak-allow.txt
    - tests/test_leak_scan.py
    - tests/test_vm_helpers.py
    - .claude/CLAUDE.md

key-decisions:
  - "Default terms-file path is <git-common-dir>/info/leak-terms (not --git-dir), so every worktree of the repo reads the one shared file"
  - "An explicitly set LEAK_TERMS_FILE that does not exist exits 2 (a typo must not print clean); a missing default file in local mode is a stderr note"
  - "Tree mode switched from grep per file to one git grep --untracked per pass, the same engine --history uses"

requirements-completed: [REL-02]

duration: 45min
completed: 2026-11-30
status: complete
plan_head_before: 1a39593865fdb2f2c690af6c15569736c966c788
plan_head_after: 2e91b9a
commits: 5
---

# Phase 6 Plan 01: Leak-scan identity terms and history mode Summary

**`scripts/leak-scan.sh` now flags the owner's identity terms (private terms file, username, host names, git email, foreign Tart VM names) without any of them being tracked, scans commit history including metadata, prints clean on the owner's Mac, and covers `.claude/`.**

## Performance

- **Duration:** about 45 min
- **Completed:** 2026-11-30
- **Tasks:** 3
- **Files modified:** 14 (6 scan/test/config files, 8 `.planning` docs reformatted)

## Accomplishments

- Identity-term pass after the pattern pass: case-sensitive username and home folder name; case-insensitive terms-file lines, host names (hostname, scutil LocalHostName and ComputerName), non-allowlisted `git config user.email` values and local Tart VM names outside `brag-plus-(golden|run)-*`. Matches bypass the allowlist. Unreadable terms file exits 2.
- Generic host names (Mac, MacBook-*, iMac, localhost, under 4 chars) are skipped with `leak-scan: note: skipped generic host name ...`; this was the cause of the false local failure.
- `--history [<rev>...]` (default all refs) scans file contents of each commit over the same pathspec plus author, committer and message; hits print as `<short>:<path>:<line>:<match>` or `<short>:commit-metadata:<match>`; clean prints `leak-scan: clean (history, N commits)`. Unknown arguments print usage and exit 2.
- Dev-path pattern now needs a name character after `dev/` (`~/dev/<project>` passes); allowlist gains exactly the GitHub noreply address form.
- `.claude/CLAUDE.md` scrubbed with the scrub map (9 replacements: local paths to `~/dev/<reference-a>` / `~/dev/<reference-b>`, the second reference's product name to "Reference B"); `.claude` removed from the scan exclusions.
- `ruff format` applied to the Python blocks of the eight listed `.planning` docs; a script check confirmed every line outside fenced Python blocks is byte-identical.
- Tests: `tests/test_leak_scan.py` grew from 7 to 21 tests; the one assertion in `tests/test_vm_helpers.py` that spelled a private project name was deleted (its purpose is now covered by the terms pass over every scanned file).

## Task Commits

1. **Task 1 (tracer): identity-term pass** - `41533e1` (test, RED), `9e4f981` (feat, GREEN)
2. **Task 2: git email, Tart VM names, --history, dev-path pattern, noreply allow** - `fea0a64` (test, RED), `e27d3dd` (feat, GREEN)
3. **Task 3: scrub .claude/CLAUDE.md, scan .claude, format gate** - `2e91b9a` (chore)

## Private files (untracked, never committed)

- Terms file: 13 lines (project names and their stems, the checkout folder name, and the owner's VM names as found in the docs). No email in it.
- Scrub map: 21 `found<TAB>replacement` entries per the D-06 table (checkout path to relative/`<repo>`, home path to `$HOME` or `~/dev`, Reference A/B spellings, `<other-project>`, `<owner-vm-1>`..`<owner-vm-5>`). No entry shorter than 5 characters; no bare username.
- Scrub applier: standard-library Python, longest entry first, alnum-edge boundaries, rewrites only changed files, prints `path: N replacements`. Self-tested on a sample (second run makes no changes).
- **Location:** the worktree sandbox refused writes outside the worktree, so all three files are in the session scratchpad (`.../scratchpad/pinfo/{leak-terms,scrub-map,scrub-apply.py}`), not yet in `<git-common-dir>/info/`. The orchestrator must copy them there before plan 06-03 (see the hand-off report).

## History scan of the current repo (Task 2 requirement)

- `bash scripts/leak-scan.sh --history` (all refs): 317 commits, exit 1, 164 s. Exit 1 is expected: every old commit carries the owner's non-noreply author email in its metadata, and old snapshots still hold unscrubbed files. D-01 replaces this history.

## Gates (final)

| Gate | Result |
|------|--------|
| `bash scripts/leak-scan.sh` (terms file set, stub tart) | `leak-scan: clean` (exit 0) |
| `ruff check --select E,F,W,I,B,UP,ANN --target-version py310 .` | All checks passed |
| `ruff format --check .` | 219 files already formatted |
| `mypy --strict skills/brag-plus/scripts/*.py tests/*.py` | no issues in 66 files |
| full unit suite (`unittest discover -s tests`) | 934 tests OK in 632 s (exit 0) |
| `claude plugin validate . --strict` | Validation passed |
| `shellcheck scripts/leak-scan.sh` | clean |

## Decisions Made

See `key-decisions` above.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Private files could not be written to the shared git dir**
- **Found during:** Task 1, step 1
- **Issue:** The worktree sandbox blocks writes outside the worktree, so `<git-common-dir>/info/` was not writable from this agent.
- **Fix:** Built the terms file, map and applier in the session scratchpad; every scan run here pointed `LEAK_TERMS_FILE` at that copy. The scanner's default path is the shared one, so once copied no flag is needed.
- **Committed in:** none (untracked by design)

**2. [Rule 1 - Bug avoided] Default terms path uses `--git-common-dir`**
- **Found during:** Task 1
- **Issue:** The plan says `<git-dir>/info/leak-terms`; in a linked worktree `--git-dir` is the per-worktree dir, so the scan would miss the shared file.
- **Fix:** `git rev-parse --git-common-dir` (identical in a normal checkout).
- **Committed in:** `9e4f981`

**3. [Dispatch instruction] No tart commands run by this agent**
- **Issue:** The dispatch forbade tart commands; the plan's step 1 read `tart list --source local --quiet`, and the scanner itself calls it in local mode.
- **Fix:** VM names for the terms file came from the tracked docs instead. Every local scan run here (gates and the full unit suite) had a stub `tart` that prints nothing first on PATH. The scanner's tart branch is covered by a unit test with a stub. The real `tart list` has not been checked against the terms file.

**4. [Rule 3 - Blocking] One E501 in the new tests**
- **Fix:** shortened a comment. **Committed in:** `2e91b9a`

**Total deviations:** 4. **Impact:** no scope change; the private files need one copy step.

## Issues Encountered

None beyond the deviations.

## User Setup Required

None.

## Next Phase Readiness

- Plan 06-03 needs the three private files in `<git-common-dir>/info/` (copy from the scratchpad), then removes the `.planning` exclusion.
- Plan 06-04 can run `--history` on the new root commit; with a noreply author and the Claude co-author trailer, metadata passes.

---
*Phase: 06-readme-and-pre-publish-scrub*
*Completed: 2026-11-30*
