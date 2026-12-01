---
phase: 01-plugin-skeleton-standalone-assets-spikes
plan: 07
subsystem: infra
tags: [spikes, verdicts, regression-gates, clean-install, leak-guard]
requires:
  - phase: 01-01
    provides: plugin skeleton, clean-install-test.sh, leak-scan, leak-guard workflow
  - phase: 01-02
    provides: S1 verdict, owner approvals for hyperframes, ruff and mypy
  - phase: 01-03
    provides: bundled music and ende-license.md evidence
  - phase: 01-05
    provides: SFX, asset manifest builder and tests
  - phase: 01-06
    provides: S2 verdict
provides:
  - "Final SPIKE-VERDICTS.md with S1, S2, S3 and a summary table naming the reading phase"
  - "Local regression pass over the final tree (all gates green)"
affects: [phase-2-composition, phase-5-linux-target, phase-verification]
tech-stack:
  added: ["ruff==0.17.6, mypy==2.4.1 and pinned closure in this worktree's git-ignored venv (wheel-only, approved in 01-02)"]
  patterns: ["cross-check of guidance filenames against manifest paths"]
key-files:
  created: []
  modified: [".planning/research/SPIKE-VERDICTS.md"]
key-decisions:
  - "S3 verdict recorded as CC BY 4.0, attribution plus edited-use statement in every credit; ende.app page unseen is residual risk for a browser check before the repo goes public"
requirements-completed: []
status: partial
commits: 1
plan_head_before: b5941c3c308464982411ef029b710f3732bedc09
plan_head_after: 895803ae16ef160dff2d3527adb6380f23c70980
actuals:
  tokens: 1600
  tasks: 1
  commits: 1
duration: 25min
completed: 2026-11-29
---

# Phase 1 Plan 07: Spike verdicts and local gates Summary

**Spike verdicts finished (S3 section plus a summary table) and every local regression gate passes on the final tree; the remote steps (secret, push, CI, GitHub-URL install) and the owner's interactive check are still open.**

This executor ran the LOCAL part only. The orchestrator owns the remote steps (see split below). The plan is not complete until those finish, so `status: partial` and `requirements-completed` is empty (PKG-01 closes only after the GitHub-URL install and the interactive check).

## Task status

| Task | Status | Commit |
|------|--------|--------|
| 1. Finish SPIKE-VERDICTS.md and run every local gate | Complete | 895803a |
| 2. Push, CI, GitHub-URL install, interactive check | ORCHESTRATOR-PENDING (Task 2 steps) and PENDING (human check) | none |

## Task 1 result

- Added `## S3 — ende.app license re-read` (date, what was read, what was not read and why, key terms, provenance, interpretation, link to `ende-license.md`, Verdict line matching `ende-license.md`).
- Inserted a summary table (Spike, Verdict, Read by) after the intro paragraph; S1 and S2 sections are unchanged.
- Acceptance: `## S3` count 1, `**Verdict:**` lines 3, `^| S1` rows 1.

### Local gates on the final tree (before the SPIKE-VERDICTS commit's tree, which differs only in that file)

| Gate | Result |
|------|--------|
| `claude plugin validate . --strict` | "Validation passed" (one advisory plugin-directory warning, ICON_MISSING, not a failure) |
| `bash scripts/leak-scan.sh` | `leak-scan: clean` |
| `build_assets_manifest.py --check` | `manifest: OK (30 assets)` |
| `python -I -m unittest discover -s tests` | 14 tests, OK |
| `ruff check --select E,F,W,I,B,UP,ANN --target-version py310` (builder and test) | All checks passed |
| `ruff format --check` | 2 files already formatted |
| `mypy --strict` (builder and test) | Success: no issues found in 2 source files |
| `.mypy_cache`, `.ruff_cache`, `venv/` untracked | none (`git ls-files -co --exclude-standard` empty for the caches; the tools write their own `.gitignore`) |
| `clean-install-test.sh --live` | `clean-install: OK ["brag-plus:brag-plus"]` and `live: OK` |
| Router integrity | all six `references/*.md` named in SKILL.md or a reference exist |
| SFX cross-check (audio.md, tones.md vs manifest) | 22 filename tokens checked, all present in the manifest |
| Music cross-check | `music in audio.md: 5 of 5`, all present in the manifest |

Venv: created `venv/` in this worktree (`python3 -m venv venv`, confirmed git-ignored) and installed exactly `ruff==0.17.6`, `mypy==2.4.1`, `typing_extensions==4.16.0`, `mypy_extensions==1.2.0`, `pathspec==1.1.1`, `librt==0.17.0`, `ast-serialize==0.13.1`, all with `--only-binary=:all:`. Nothing global. Owner approval quoted in 01-02: "hyperframes approved, ruff approved, mypy approved".

## Deviations from Plan

None - plan executed as written for the local part. No defects found, so no fixes were made.

Notes on 01-05 deviations: the cross-checks do not assume `archive_sha256` or kenney.nl downloads. They match SFX filenames against manifest `path` values only, so no adjustment was needed. SFX source records carry `note` instead of `archive_sha256` (01-05 approved deviation).

One invocation slip, not a defect: the first ruff and mypy run passed both file paths in a single zsh-unsplit variable and failed with "No such file"; rerun with literal paths passed.

## Split of remaining work

### ORCHESTRATOR-PENDING (run on main after merging this branch)

1. Confirm privacy: `gh api repos/scottkw/brag-plus --jq .private` must print `true`; otherwise STOP (T-01-30).
2. Set the secret from the local user and host, value never echoed, logged or written (T-01-31):
   `printf '(^|[^A-Za-z0-9])(%s|%s)([^A-Za-z0-9]|$)' "$USER" "$(hostname -s)" | gh secret set LEAK_EXTRA_REGEX --repo scottkw/brag-plus`
   then `gh secret list --repo scottkw/brag-plus` (the name only is recorded).
3. Push: `git push -u origin main`.
4. CI: `gh run list --repo scottkw/brag-plus --workflow leak-guard --branch main --limit 1 --json databaseId,headSha`; confirm `headSha == git rev-parse HEAD` (re-list until it appears), then `gh run watch RUN_ID --repo scottkw/brag-plus --exit-status`. On failure: `gh run view RUN_ID --repo scottkw/brag-plus --log-failed`, fix, commit, push, watch again, at most two rounds.
5. GitHub-URL install: `bash scripts/clean-install-test.sh --source scottkw/brag-plus` must print `clean-install: OK`.
6. Record in the phase record: pushed SHA, CI run URL and conclusion, install output (skill names only).

Plan verify commands for these: `test "$(gh api repos/scottkw/brag-plus --jq .private)" = true && test "$(git rev-parse HEAD)" = "$(git rev-parse origin/main)"`; `test "$(gh run list --repo scottkw/brag-plus --workflow leak-guard --branch main --limit 1 --json conclusion,headSha --jq '.[0].conclusion + " " + .[0].headSha')" = "success $(git rev-parse HEAD)"`; `gh secret list --repo scottkw/brag-plus --json name --jq '.[].name' | grep -qx LEAK_EXTRA_REGEX`.

### PENDING: owner human-check (phase-close gate)

In a terminal: export `CLAUDE_CONFIG_DIR` to a new empty temp directory, run `claude` and log in, then run `/plugin marketplace add scottkw/brag-plus` and `/plugin install brag-plus@brag-plus`, restart `claude` with the same `CLAUDE_CONFIG_DIR`, open `/plugin` to confirm no plugin named brag is installed, and type `/brag-plus`.
Expected: the brag-plus skill starts in the interactive UI and asks for topic, tone and length; `/brag` is not installed in that profile. If it fails, reopen 01-01 Task 1 step 6 (the `commands/brag-plus.md` shim) and rerun.

## Known Stubs

None.

## Threat Flags

None. No new network, auth or file-access surface; only a SPIKE-VERDICTS.md edit and a git-ignored local venv.

## Notes for the ship step

Run `/ponytail-review` on the phase diff before `/gsd-ship` (project CLAUDE.md). Before the repo goes public, check the ende.app license page in a browser (S3 residual risk).

## Self-Check: PASSED

- `.planning/research/SPIKE-VERDICTS.md` exists and contains `## S3`.
- Commit 895803a is an ancestor of HEAD.

## Orchestrator remote steps (2026-11-29)

- Repo visibility: `private=true` confirmed before push.
- Pushed `main` to private `scottkw/brag-plus` (owner-approved), HEAD 5f96dd7.
- CI (leak-guard run 46278574840): **not executed** — GitHub annotation: "The job was not started because recent account payments have failed or your spending limit needs to be increased." Account billing issue, owner action required; no code defect. The identical commands pass locally (leak-scan clean, JSON valid, manifest OK 30 assets, 14 tests OK).
- `LEAK_EXTRA_REGEX` secret: **not set** — it would send the machine username and hostname to GitHub; deferred to owner decision. CI runs the base patterns without it.
- GitHub-URL install: `bash scripts/clean-install-test.sh --source scottkw/brag-plus` → `clean-install: OK ["brag-plus:brag-plus"]`.
- Interactive check (performed by the orchestrator at the owner's request, 2026-11-29): tmux-driven Claude Code 2.1.332 TUI on the logged-in account with `--setting-sources project,local` (user plugins excluded) and `--plugin-dir` pointing at a fresh clone of github.com/scottkw/brag-plus. Typing `/brag` → "Unknown command: /brag" (/brag absent); slash menu listed only brag-plus; `/brag-plus` started the skill and asked topic / tone (7 presets + freeform) / length (default ~30 s). A brand-new profile needs browser OAuth login, so the marketplace-install half is covered by the headless `--source` test above. Result: PASS.
