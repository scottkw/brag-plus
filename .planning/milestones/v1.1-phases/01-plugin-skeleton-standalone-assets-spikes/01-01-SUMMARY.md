---
phase: 01-plugin-skeleton-standalone-assets-spikes
plan: 01
subsystem: packaging
tags: [claude-code-plugin, marketplace, skill, license, leak-guard, ci]
requires: []
provides:
  - "Installable plugin brag-plus@brag-plus at repo root (MIT, author scottkw, no email)"
  - "Router skill /brag-plus reading its own references/planning.md"
  - "scripts/clean-install-test.sh (staged, --source OWNER/REPO, --live)"
  - "LICENSE, CREDITS.md, README.md skeleton, .gitattributes"
  - "Leak guard: scripts/leak-scan.sh plus .github/workflows/leak-guard.yml"
affects: [01-04, 01-05, 01-07]
tech-stack:
  added: []
  patterns: ["router SKILL.md plus references", "throwaway CLAUDE_CONFIG_DIR install test", "jq-only JSON assertions"]
key-files:
  created:
    - .claude-plugin/plugin.json
    - .claude-plugin/marketplace.json
    - skills/brag-plus/SKILL.md
    - skills/brag-plus/references/planning.md
    - scripts/clean-install-test.sh
    - LICENSE
    - CREDITS.md
    - README.md
    - .gitattributes
    - scripts/leak-scan.sh
    - scripts/leak-patterns.txt
    - scripts/leak-allow.txt
    - .github/workflows/leak-guard.yml
  modified: []
key-decisions:
  - "CI does not install the Claude CLI to run validate (npm package flagged SUS with a postinstall script in the legitimacy audit). validate --strict runs locally and inside clean-install-test.sh, so CI installs no package."
  - "Staging for the install test excludes .claude/worktrees so a main-repo run never copies nested worktrees."
status: complete
commits: 3
plan_head_before: 340fd02f633af36ac6c69ddd8246ca31910525da
plan_head_after: b9899f7
duration: ~25 min
completed: 2026-11-28
actuals:
  tokens: 9000
  tasks: 3
  commits: 3
---

# Phase 1 Plan 01: Plugin skeleton and leak guard Summary

An installable MIT plugin `brag-plus@brag-plus` whose bare `/brag-plus` starts a router skill that reads its own planning guidance, proven by a throwaway-profile install test and a live bare-command check, plus a local and CI leak guard.

`commits` counts the three task commits. The SUMMARY metadata commit follows them.

## Verification results

- `claude plugin validate . --strict`: passed. The advisory directory checks (ICON_MISSING; README_MISSING before Task 2) do not change the result.
- `bash scripts/clean-install-test.sh`: `clean-install: OK ["brag-plus:brag-plus"]`, run again after all commits.
- `bash scripts/clean-install-test.sh --live`: `live: OK`. The init event listed `brag-plus:brag-plus` with no /brag skill, the skill read `skills/brag-plus/references/planning.md`, and no tool call touched another plugin's files. The bare form worked, so no `commands/` shim was needed.
- `bash scripts/leak-scan.sh`: `leak-scan: clean`. An injected macOS home-folder path in an untracked file made it fail.
- `shellcheck scripts/*.sh`: clean. The workflow YAML parses, and a grep finds no `pull_request_target` or `github.event`.
- `actions/checkout` v7.0.1 resolved to 3d3c42e5aac5ba805825da76410c181273ba90b1, matching the plan.

## Always-on token cost

`claude plugin details brag-plus@brag-plus` reports always-on about 81 tokens per session (skill about 80) and about 390 tokens on invoke.

## Owner requirement added during execution

The coordinator asked for the README Install section to carry both the manual commands (`claude plugin marketplace add scottkw/brag-plus`, `claude plugin install brag-plus@brag-plus`) and a fenced copy-paste prompt that has Claude Code install the plugin and confirm `/brag-plus` is available. Both are in `README.md`. Nothing else changed.

## Deviations from Plan

None. The plan executed as written. The `.claude/worktrees` exclusion in the staging pathspec is a small safeguard inside the planned script (Rule 2), not a change in behavior.

## Known Stubs

None. The README and SKILL.md say plainly that rendering, voice-over, captions and delivery are not in this version, which is intentional and covered by later phases.

## Threat Flags

None beyond the plan's threat model.

## Notes for later plans

- `leak-scan.sh` excludes `.planning` and `.claude` until Phase 6 (T-01-34, accepted).
- Plan 01-05 appends the asset-manifest step to the workflow and the asset sections to CREDITS.md. Plan 01-07 sets the `LEAK_EXTRA_REGEX` repository secret and runs `clean-install-test.sh --source scottkw/brag-plus` after the push.
- The workflow YAML was not executed on a runner; only its scan script was run locally.

## Self-Check: PASSED

All 13 plan files exist and the three task commits are in history (cf69126, 644e866, b9899f7). STATE.md and ROADMAP.md were not touched.
