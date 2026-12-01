---
phase: 03-voice-choice-formats-and-series
plan: 02
subsystem: run-manifest
tags: [run-json, schema-2, migration, stage-hashes, reopen]

requires:
  - phase: 02-first-narrated-video-mock-up-kokoro
    provides: manifest.py schema 1, stage records, Tidy fixture harness
provides:
  - run.json schema 2 (contract C2) with migrate() for Phase 2 runs and answer files
  - manifest.py stage --shape and --input, with inputs and input_hash recorded for every done stage
  - stages.py (ORDER, UPSTREAM, STAGE_VERSION, inputs_for, input_hash, plan_rows)
  - reopen.py list, open and plan
  - references/reopen.md, the re-open conversation
affects: [03-03, 03-04, 03-05, 03-06]

actuals:
  tokens: 24000
  tasks: 2
  commits: 2
plan_head_before: ef487c92781bbfe3656d380ef2f083ee176bb188
plan_head_after: fa689fbbe93012a015107d9e966bfc569b2789ec

tech-stack:
  added: []
  patterns:
    - "Sibling script loaded by path (spec_from_file_location) so scripts run under python -I"
    - "Stage input hash = sha256 of canonical JSON of stage, explicit STAGE_VERSION, shape and inputs"
    - "Schema migration is in memory on read; the next write stores the new schema"

key-files:
  created:
    - skills/brag-plus/scripts/stages.py
    - skills/brag-plus/scripts/reopen.py
    - skills/brag-plus/references/reopen.md
    - tests/test_stages.py
    - tests/test_reopen.py
  modified:
    - skills/brag-plus/scripts/manifest.py
    - tests/test_manifest.py

key-decisions:
  - "Coarse Phase 2 stage names kept; per-shape stages are keyed by a shape field, unique by (name, shape)"
  - "interview.format is removed and replaced by interview.formats; migrate() converts old documents and old answer files, and never repairs bad data"
  - "A stage with any unknown or stale upstream is itself stale (plan) or unknown (open), so a baseline never trusts output downstream of a changed artifact"
  - "Re-scaffold replaces RESEARCH's retime.py: scaffold.py already rewrites every start and duration from timing.json and leaves scene files alone"
  - "inputs and input_hash are both set or both null (validated), so a half-recorded stage cannot pass as baselined"

patterns-established:
  - "Stale reasons are the changed input keys (file:, param:, cue:<ID>, tree:, record:) so an action can be chosen from them"

requirements-completed: [RUN-03]

status: complete
---

# Phase 3 Plan 02: Re-open and Schema 2 Summary

**run.json is now schema 2 with every key Phase 3 needs, Phase 2 runs open through an in-memory migration, and `reopen.py plan` lists only the stages a voice swap, a changed line or an added format actually touches, with the exact action for each.**

## Accomplishments
- `manifest.py` schema 2: `interview.formats` (non-empty, unique), `voice.model`, top-level `elevenlabs`, `series_clip` and `wiring` (null until used), stage `shape`, `inputs`, `input_hash`; `player` and `wiring` stage names; refusal of a repeated (name, shape). `migrate()` also covers schema-1 answer files, so the Phase 2 harness line (`"format":"16:9"`, no `--shape`) still works unchanged.
- `stages.py`: per-stage inputs table from the contract, `input_hash`, DAG upstream edges, stale rows with reasons, modified artifacts, and actions (re-scaffold vs author with scene ids, a 15 percent scene-duration flag, `synth.py --only <ID>` plus `timing.py transcribe --only <ID>` for one Kokoro line, a full `eleven.py synth` for ElevenLabs, encode with the poster time read from the shape's `encode.json`, review that always includes every frame, deliver as a new `.rN` revision).
- `reopen.py`: `plan` (table or `--json`), `open` (baselines a Phase 2 run only when every recorded artifact still matches its sha256 and the voice on disk is the recorded voice), `list` (newest first, unreadable runs shown with the reason, series parents show the clip count from `series.json`).
- Tracer proof: a finished 16:9 run re-opened with 9:16 added shows exactly the five 9:16 rows as missing and every other row fresh; a voice swap makes `voice` and everything downstream stale while facts, plan, storyboard and cues stay fresh.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] `_encode_action` and flagged-scene code crashed on thin fixture files**
- **Found during:** Task 2 tests
- **Issue:** an `encode.json` without `poster_at` raised KeyError and aborted the whole plan; the tracer fixture's `timing.json` had no scenes.
- **Fix:** the poster time falls back to a `<poster time>` placeholder when the key is absent (a hint, not data); the tracer fixture got a real one-scene `timing.json` and composition host. Real files always carry both.
- **Commit:** 4699d02

**2. [Rule 1 - Bug] list crashed on `interview` and `tools` stage names**
- **Issue:** `max(..., key=ORDER.index)` raised ValueError for stages outside the DAG.
- **Fix:** only stages in ORDER count toward "last stage". **Commit:** 4699d02

### Process notes
- Task commits are not split exactly along the plan's task boundary: `stages.py`, `reopen.py` and `test_reopen.py` landed complete (including Task 2's actions, `open` and `list`) in the first commit; the second commit holds `test_stages.py` and `reopen.md`. Each commit is self-consistent and green.
- TDD: `test_stages.py` was written alongside the action refinement and was not run red first; the behaviours were asserted before being relied on.

## Known Limitations (not stubs)
- A series parent run has `interview.series` true and the contract asks for compose..deliver rows for its formats, so `plan` on a parent shows those stages missing even though the clip child runs hold them. 03-04 and 03-06 decide whether the parent's plan should skip them; this plan followed contract C2 as written.
- The music track is not a recorded input of compose, so `plan` cannot see a music change until `scaffold.py` has rewritten the composition (render then goes stale through its tree hash). reopen.md says so.
- `references/planning.md`, `length-and-series.md` and `voice.md` still say `interview.format` and a Kokoro-only voice; 03-06 owns those edits. The `manifest.py` reader still accepts the old `format` answer key, so nothing breaks in the meantime.
- Not run: `scripts/fixture-pipeline-test.sh` (a full render). Its manifest calls (schema-1 answers file, `stage --name deliver` with no `--shape`) are covered by unit tests.

## Known Stubs
None.

## Threat Flags
None beyond the plan's register. T-03-05: every `--input` and recorded artifact path resolves (realpath) inside the run folder or is refused; `stages.py` hashes only through that check and skips symlinks that leave a hashed tree (tested, including a symlink). T-03-06: `migrate()` then full schema-2 validation; schema-1 documents with unknown keys, a bad shape or a repeated stage still fail (tested). T-03-07: `open` refuses to baseline a stage whose artifact changed, whose voice on disk differs, or whose upstream is unknown.

## Verification
- `venv/bin/python -I -m unittest discover -s tests`: 333 tests OK (manifest 33, stages 15, reopen 15 among them).
- ruff check (E,F,W,I,B,UP,ANN), ruff format --check and mypy --strict clean; shellcheck clean; `scripts/leak-scan.sh` clean.
- Acceptance greps: `SCHEMA_VERSION = 2`, `"formats"`, `"player"`, `def migrate`, `STAGE_VERSION`, `def cmd_plan`, `def cmd_open`/`def cmd_list`, `--only` in stages.py, "Add a format" and "never overwrit" in reopen.md all present; `def test_` count in test_stages.py is 15.

## Self-Check: PASSED
- Files exist: stages.py, reopen.py, reopen.md, test_stages.py, test_reopen.py (and the modified manifest.py, test_manifest.py).
- Commits 4699d02 and fa689fb are on main.
