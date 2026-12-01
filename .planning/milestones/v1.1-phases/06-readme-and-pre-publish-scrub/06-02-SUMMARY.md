---
phase: 06-readme-and-pre-publish-scrub
plan: 02
subsystem: docs
tags: [readme, credits, marketplace, rel-01]
status: complete
requires: ["06-01"]
provides: ["public README with nine sections", "marketplace description matching Safari-in-VM support"]
affects: ["06-04 fresh-clone checks read README and marketplace.json"]
tech-stack:
  added: []
  patterns: []
key-files:
  created: []
  modified:
    - README.md
    - .claude-plugin/marketplace.json
decisions:
  - "Earlier reference projects described generically as the author's two earlier hand-built video pipelines, never named (D-04, owner-confirmed 2026-11-30)"
  - "Audition described as 4 Kokoro voices plus up to 2 ElevenLabs voices (from references/voice.md), not the plan's '3 to 6'"
metrics:
  duration: ~15 min
  completed: 2026-11-30
actuals:
  tokens: 4500
  tasks: 2
  commits: 2
plan_head_before: 93a67e70e9cb2a23bd590e20c70fcf29bd0beb99
plan_head_after: f5ddc23
---

# Phase 6 Plan 02: README and marketplace sentence Summary

Rewrote README.md for a public audience in nine H2 sections (How it was built, What it does, How it works, Install, Use, Requirements, Limits and manual steps, Credits, License), with /brag and Shunit Haviv Hakimi credited in the first lines, and fixed the stale last sentence of the marketplace plugin description.

## Tasks

| Task | Name | Commit | Files |
|------|------|--------|-------|
| 1 | Tracer: README top and "How it was built" | 76d1958 | README.md |
| 2 | Remaining README sections and marketplace sentence | f5ddc23 | README.md, .claude-plugin/marketplace.json |

Tracer gate: Task 1's verify was re-run after commit and passed before Task 2 expanded the file.

## What changed

- "How it was built": Claude Code with the GSD workflow (linked to https://github.com/open-gsd/gsd-core, the URL `npm view @opengsd/gsd-core homepage` printed); the two earlier pipelines described by technique only; `.planning/` trail and squashed history (D-11).
- Old "Status" and per-version "What 0.x added" sections removed; their facts regrouped into What it does, How it works (pipeline, visual modes, voice, privacy scan) and Limits.
- Install blocks kept byte for byte; Requirements paragraph turned into bullets with facts unchanged.
- Limits state the one owner-present live smoke test (steps from 05-UAT.md), that post-processing of a real take was not run live, the macOS 27 guest switch location, Safari in the VM, no Linux VMs, ElevenLabs commercial-use limit and mock-server testing, square/series/re-open not run live, and the OCR limit.
- marketplace.json: last sentence now reads "A web app can be recorded in Safari inside the VM; Linux VMs come in a later version."

## Deviations from Plan

- **[Fact correction] Audition count.** The plan said 3 to 6 voices; `skills/brag-plus/references/voice.md` says 4 Kokoro plus up to 2 ElevenLabs, so the README says that (the plan says the files win).
- **[Environment] Tools path.** The worktree has no `venv/`; gates ran with the main checkout's venv tools. No code changed, so mypy and the full suite were not run; the doc-adjacent unit tests (test_skill_routing, test_manifest, test_wire_hero, test_cues) ran and passed.

## Verification

- Task 1 and Task 2 content gates: all expected counts met (H2 list exact, `Device Control and Data Access`, `smoke test`, `Safari`, `commercial`, `linux` present; `fully automated` absent; marketplace has `Safari`, old sentence gone; both install commands present once).
- `bash scripts/leak-scan.sh`: clean.
- `ruff check --select E,F,W,I,B,UP,ANN --target-version py310 .`: passed. `ruff format --check .`: 220 files already formatted.
- `claude plugin validate . --strict`: passed. `jq empty .claude-plugin/marketplace.json`: valid.

## Known Stubs

None.

## Self-Check: PASSED

- README.md and .claude-plugin/marketplace.json modified and committed (76d1958, f5ddc23 are ancestors of HEAD).
