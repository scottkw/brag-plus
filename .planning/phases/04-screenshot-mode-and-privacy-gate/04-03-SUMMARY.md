---
phase: 04-screenshot-mode-and-privacy-gate
plan: 03
subsystem: privacy-gate
tags: [run-json, schema-3, leak-decisions, stage-graph, deliv-07]
requires: [04-01, 04-02]
provides:
  - "run.json schema 3: validated `leaks` list, schema 1 and 2 migrate in memory"
  - "frame_scan.py decide: the only writer of leak records (excerpt and text hash, never the text)"
  - "frame_scan.gate_reasons cross-checks run.json against review.txt per hit"
  - "stages.py: review stage version 2; shots/shots.json and shots/plan.json feed compose in screenshot mode"
  - "series.py init: every clip run starts with leaks []"
affects: [04-04, 04-05, 05]
tech-stack:
  added: []
  patterns:
    - "second-consent command: decide stays out of SKILL.md pre-approved commands (04-05 guards it)"
    - "frame_scan loads manifest.py as a sibling module; manifest.py stays the one reader/writer of run.json"
key-files:
  created: []
  modified:
    - skills/brag-plus/scripts/manifest.py
    - skills/brag-plus/scripts/frame_scan.py
    - skills/brag-plus/scripts/stages.py
    - skills/brag-plus/scripts/series.py
    - skills/brag-plus/references/privacy-scan.md
    - scripts/fixture-pipeline-test.sh
    - tests/test_manifest.py
    - tests/test_frame_scan.py
    - tests/test_review.py
    - tests/test_stages.py
    - tests/test_series.py
    - tests/test_reopen.py
    - tests/test_deliver.py
    - tests/test_eleven.py
    - tests/test_wire_hero.py
    - tests/series_fixture.py
key-decisions:
  - "PD-3 as planned: first-class `leaks` list in run.json schema 3, bound to the encode sha256 and the hit's text hash"
  - "decide is the single writer of leak records; the gate cross-check lives inside frame_scan.gate_reasons so review.py is unchanged"
  - "run.json is only consulted when leaks.json has hits, so a clean scan needs no records"
  - "an earlier encode's decision stays as history and never counts for the current encode"
status: complete
metrics:
  duration: "about 1h30"
  completed: 2026-11-29
estimate:
  tokens: 78000
actuals:
  tokens: 70000
  tasks: 3
  commits: 3
plan_head_before: 7bbba51bfcfaa744b19bf61e7e05ff8219b605c7
plan_head_after: e8072052039534739e214185ed4e46b420782738
---

# Phase 4 Plan 03: Leak decisions in run.json Summary

**Each privacy-scan answer is now recorded by `frame_scan.py decide` in run.json (schema 3 `leaks`: excerpt and text hash, never the text), the gate needs that record and the review.txt line to agree for the exact encode, and the stage graph treats a pre-scan review as stale and a changed screenshot plan as a compose input.**

## What was built

- **manifest.py (schema 3):** `leaks` added to the top-level keys with `validate_leaks` (exact keys, shape, sha, `L[0-9]{2,3}` hit id, kind, excerpt of 1 to 48 characters, choice, date, unique by shape, encode and hit; `null` refused). `migrate()` takes schema 1 through the old steps and schema 2 directly, adding `leaks: []` on a copy; bad data is never repaired. `cmd_init` writes `leaks: []`.
- **frame_scan.py `decide`:** `--run --shape --hit ID [--hit ID ...] --choice accept|mask|recapture`. Exit 0 recorded, 1 refused (leaks.json bound to another encode, unknown hit, invalid run.json), 2 usage (argparse), 3 missing leaks.json or run.json. Re-deciding a hit for the same encode replaces its record; earlier encodes stay as history. Excerpt rule: 8 or more characters give first two, an ellipsis, last two and `(<n> chars)`; shorter text gives `<kind> (<n> chars)`. Nothing is written when any named hit is unknown.
- **Gate cross-check (inside `frame_scan.gate_reasons`, `review.py` untouched):** for each hit, a run.json record for this shape, this encode, this hit id and this text hash must exist (`hit L01 has no decision recorded in run.json (ask the user, then frame_scan.py decide)`) and its choice must equal the review.txt line (`hit L01: review.txt says accept but run.json says mask`). An unreadable run.json is a reason, not a crash.
- **stages.py:** `STAGE_VERSION["review"] = 2`; compose inputs gain `file:shots/shots.json` and `file:shots/plan.json` only when `interview.visual_mode` is `screenshots`; the review action text now names `frame_scan.py scan` and the per-hit decisions.
- **series.py:** each child run.json gets `leaks: []` even when the parent holds records.
- **privacy-scan.md:** new section 5 (record each answer with `decide`, second consent, never for an unanswered hit, run.json keeps only an excerpt and a hash); the review.txt section notes the cross-check.
- **Harness:** the planted 16:9 leg runs `decide --choice accept`, asserts exactly one accept/email record with the encode's sha256 and the hit's text hash, asserts `grep -c ops@example.com run.json` is 0, refuses a `mask` record against an `accept` review.txt, and the final `manifest.py show` check includes `(.leaks | length) == 1`.

## Verification (evidence)

- `bash scripts/fixture-pipeline-test.sh`: ends `fixture-pipeline: OK`; prints `refused run.json disagreeing with review.txt` among the refusals; the re-open leg finds every row fresh.
- `venv/bin/python -I -m unittest discover -s tests`: 583 tests OK (was 560 after the schema 3 update; new: 10 `DecideTests`, 5 gate cross-check tests, 4 leaks/migration tests plus subtests in `test_manifest.py`, 3 stage tests, 1 series test).
- ruff (E,F,W,I,B,UP,ANN), `ruff format --check`, `mypy --strict`, shellcheck, `bash scripts/leak-scan.sh`: clean.
- Acceptance greps all at or above their expected counts.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Existing fixtures built schema 2 run.json documents**
- **Found during:** Task 1 (first unittest run after raising `SCHEMA_VERSION`)
- **Issue:** `write_doc` validates strictly, so every test that builds a run.json with `"schema_version": 2` or with `manifest.SCHEMA_VERSION` and no `leaks` key failed (series_fixture, test_stages, test_wire_hero, test_deliver, test_eleven, test_manifest).
- **Fix:** added `"leaks": []` and schema 3 to those documents; `test_reopen.downgrade` also drops `leaks` when it rewrites a schema 1 run.
- **Files modified:** tests/series_fixture.py, tests/test_stages.py, tests/test_wire_hero.py, tests/test_deliver.py, tests/test_eleven.py, tests/test_manifest.py, tests/test_reopen.py
- **Commit:** 04568d0

**2. [Rule 3 - Blocking] The two 04-01 gate tests with a hit now need a run.json record**
- **Found during:** Task 1 (full unittest)
- **Issue:** `test_accepting_the_one_hit_passes` and `test_every_hit_needs_its_own_decision` failed because the gate now also requires the run.json record.
- **Fix:** added `record()`, `leak_record()` and `write_run_json()` helpers to `tests/test_review.py` and recorded the matching accept decisions; the plan's Task 2 gate cases (no record, disagreement, another encode, another text hash, another shape, run.json missing) are in the same file.
- **Commit:** 04568d0

### Notes

- The Task 1 commit (04568d0) contains the schema-3 fixture edits and the Task 2 manifest and review tests along with the code, because those tests could not be separated from the schema change without leaving the suite red. `tests/test_stages.py` and `tests/test_series.py` (new cases) land with Task 3 in e807205, so `test_stages.py` is red at 04568d0 only (its fixture doc was edited in Task 3's commit).
- Tests for Task 2 were written after the implementation rather than RED first; they ran green on the first or second pass (one test-side ordering assertion fixed). No defect was found in `frame_scan.py` or `manifest.py` by them.
- Scratchpad note for the orchestrator: other executors share the scratchpad directory, so harness logs were written under unique names.

## Known Stubs

None.

## Threat Flags

None beyond the plan's threat model. T-04-10 (decide is user-approved and bound to encode and text hash), T-04-11 (excerpt and hash only; harness greps run.json, `DecideTests` cover email, token and personal hits), T-04-12 (migration on a copy, no repair, schema 1, 2 and 4 paths tested) are in place.

## Notes for downstream plans

- 04-05 must keep `frame_scan.py decide` out of SKILL.md's pre-approved commands and add the guard grep; the second consent depends on it.
- `decide` is the single writer of `leaks` records; nothing else should append to that list.
- An accept never carries over to another encode: after a rebuild the same text is a new hit on a new encode and is asked about again.

## Self-Check: PASSED
