---
phase: 03-voice-choice-formats-and-series
plan: 01
subsystem: video-pipeline
tags: [shapes, 9x16, hyperframes, shape-guard, review-gate, delivery]

requires:
  - phase: 02-first-narrated-video-mock-up-kokoro
    provides: scaffold, encode, review and deliver scripts, Tidy fixture and harness
provides:
  - shapes.py, the one shape table (canvas and per-shape folders) with a --shape flag on scaffold, encode, review and deliver
  - 1080x1920 Tidy fixture composition and a harness that delivers 16:9 and 9:16 from one narration
  - shape_guard.py comp and layout gates
  - references/formats.md with the recorded-footage 9:16 decision for Phase 5
affects: [03-02, 03-04, 03-05, 03-06, phase-04, phase-05]

actuals:
  tokens: 18900
  tasks: 2
  commits: 2
plan_head_before: 031df6bc4a07fac124ea866676c27799e4325d3d
plan_head_after: 2f6d93db5c99ab636a8b6ddc48128cfd4be3dd60

tech-stack:
  added: []
  patterns:
    - "Sibling module loaded by path (spec_from_file_location) so scripts run under python -I"
    - "Shape is a row in one table; 16:9 keeps Phase 2's unsuffixed paths"

key-files:
  created:
    - skills/brag-plus/scripts/shapes.py
    - skills/brag-plus/scripts/shape_guard.py
    - skills/brag-plus/references/formats.md
    - tests/test_shape_guard.py
    - tests/fixtures/tidy-run/comp-9x16/compositions/intro.html
    - tests/fixtures/tidy-run/comp-9x16/compositions/scene-s1.html
    - tests/fixtures/tidy-run/comp-9x16/compositions/scene-s2.html
  modified:
    - skills/brag-plus/scripts/scaffold.py
    - skills/brag-plus/scripts/encode.py
    - skills/brag-plus/scripts/review.py
    - skills/brag-plus/scripts/deliver.py
    - skills/brag-plus/assets/composition/index.skeleton.html
    - skills/brag-plus/assets/embed.template.html
    - scripts/fixture-pipeline-test.sh
    - tests/test_review.py
    - tests/test_deliver.py

key-decisions:
  - "Safe-zone layout gate refuses any outside_safe_zone finding for every shape; check only emits it on a 9:16 canvas, so 1:1 stays advisory"
  - "Delivered <base>.json moves to schema_version 2 and carries the shape"
  - "gate_reasons, frames, bound_reasons, shipped_problems and composed_assets take a shape argument defaulting to 16:9, so Phase 2 callers and tests are unchanged"

patterns-established:
  - "Per-shape gate: shape_guard comp (canvas, voice bytes, paths), shape_guard layout (safe zone), review crop line"

requirements-completed: [RUN-05]

status: complete
---

# Phase 3 Plan 01: Shapes Summary

**One narration now drives a 16:9 and a purpose-built 1080x1920 Tidy cut through compose gate, render, encode, review and delivery (`tidy-demo-9x16.*`), with byte-identical voice files and a shape_guard that stops wrong canvases, regenerated voice and safe-zone hits.**

## Accomplishments
- `shapes.py` (frozen contract C1) and `--shape` on scaffold, encode, review frames/gate and deliver; every Phase 2 command line behaves as before.
- 9:16 Tidy scenes authored for the canvas (stacked card, type about 1.3x, content inside the safe band). The harness renders them to 1080x1920, checks `cmp` equality of every voice clip across `comp/`, `comp-9x16/` and `voice/`, and delivers `tidy-demo-9x16` with a 1080x1920 embed, one default track and `shape` 9:16, `schema_version` 2.
- Review gate requires `crop: ok` for 9:16 and 1:1; deliver passes `--shape` to the gate so one shape's review cannot pass another.
- `shape_guard.py comp` and `layout`, with 26 unit tests; `formats.md` records the relayout-not-crop policy for recorded footage.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Safe-zone gate caught the first 9:16 intro**
- **Found during:** Task 1 harness run
- **Issue:** The tagline and a task row sat below y 840 where TikTok's rail narrows the clear width to x 780; check reported `outside_safe_zone` while `.ok` was true (the Pitfall 5 case).
- **Fix:** Moved the intro block above y 840 (wordmark top 320, tagline 60 px) and set the scene 1 task type to 40 px. Verified by `check --json` and a snapshot contact sheet.
- **Files modified:** tests/fixtures/tidy-run/comp-9x16/compositions/intro.html, scene-s1.html
- **Commit:** 0325e77

**2. [Rule 3 - Blocking] test_deliver builds a fake skill folder**
- **Issue:** The copied review.py could not load sibling shapes.py.
- **Fix:** test_deliver copies shapes.py into the fake skill. **Commit:** 0325e77

**3. Task split note:** The harness's shape_guard lines are in the Task 2 commit (the Task 1 commit has the harness without them, so each commit is self-consistent).

## Known Stubs
None.

## Threat Flags
None. T-03-01 (realpath containment, tested including a symlink), T-03-02 and T-03-03 (per-shape gate bound to that shape's encode, crop line, --shape to the gate subprocess) and T-03-04 (suffix before free_base) are implemented; the harness delivered the 9:16 cut through the unchanged strip, poster scan and caption leak scan.

## Verification
- `bash scripts/fixture-pipeline-test.sh` ends `fixture-pipeline: OK`, with two `fixture-pipeline: deliver` lines (16:9 and 9:16).
- ruff, ruff format, mypy --strict clean; 293 unittest tests pass; shellcheck clean; leak scan clean; `claude plugin validate . --strict` passes.
- Not exercised: a 1:1 composition end to end (shapes table, scaffold and gates cover it by unit test only), and `hf.sh check` on a 1:1 canvas. The harness review is a stand-in, not a viewed review.

## Self-Check: PASSED
- Files exist: shapes.py, shape_guard.py, formats.md, test_shape_guard.py, three comp-9x16 fixtures.
- Commits 0325e77 and 2f6d93d are on main.
