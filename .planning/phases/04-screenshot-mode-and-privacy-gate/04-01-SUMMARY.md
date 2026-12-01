---
phase: 04-screenshot-mode-and-privacy-gate
plan: 01
subsystem: privacy-gate
tags: [ocr, apple-vision, leak-scan, review-gate, deliv-07]
requires: []
provides:
  - "ocr.js (C-OCR): on-device text recognition with pixel boxes"
  - "frame_scan.py scan (C-SCAN): leaks.json (C-LEAKS) bound to the encode, crops, exit 0/1/2/3"
  - "frame_scan.gate_reasons, expected_frames, comp_rasters, personal_terms, find"
  - "cues.leak_matches: kind and span for token, email, url, path, ip, host, domain"
  - "review.txt key leak_decision: <hit id> accept|mask|recapture, enforced by review.py gate (so deliver.py)"
  - "references/privacy-scan.md"
affects: [04-02, 04-03, 04-04, 04-05]
tech-stack:
  added: []
  patterns:
    - "Apple Vision through osascript JXA; image paths are argv data"
    - "gate loads its sibling module lazily (review.py loads frame_scan.py inside gate_reasons) so the two never load each other at import"
    - "fail closed: scan deletes leaks.json first and exits 2 on any recognition or ffmpeg failure"
key-files:
  created:
    - skills/brag-plus/scripts/ocr.js
    - skills/brag-plus/scripts/frame_scan.py
    - skills/brag-plus/references/privacy-scan.md
    - tests/test_frame_scan.py
    - tests/fixtures/leak-frames/planted-badge.png
    - tests/fixtures/leak-frames/leaky.png
  modified:
    - skills/brag-plus/scripts/review.py
    - skills/brag-plus/scripts/cues.py
    - scripts/fixture-pipeline-test.sh
    - tests/test_cues.py
    - tests/test_review.py
    - tests/test_deliver.py
key-decisions:
  - "PD-1/PD-2 as planned: Apple Vision is the only engine, no attestation path replaces a scan"
  - "Personal terms (login, two-word full name, short host name) outrank ip/host/domain but not token/email/url/path; longest overlapping term wins"
  - "A hit's box is the matched span's share of the OCR line box, padded 12 px and clamped; the crop uses the same box"
status: complete
metrics:
  duration: "about 1h"
  completed: 2026-11-29
estimate:
  tokens: 90000
actuals:
  tokens: 85000
  tasks: 3
  commits: 3
plan_head_before: 0db40a7352577a54d7eef0c2fb5d3dfecf5ce099
plan_head_after: 5a041c50675037f53d265bcff1ba45612b1b61e6
---

# Phase 4 Plan 01: Privacy scan gate Summary

**On-device OCR scan of the final encode's frames and the composition's raster images, grouped into typed hits with crops, enforced at `review.py gate` so delivery needs a scan bound to this encode and one user decision per hit.**

## What was built

- `ocr.js` runs `VNRecognizeTextRequest` through `osascript -l JavaScript`, one JSON record per image argument with top-left pixel boxes. No network class, no file write. A missing image exits non-zero.
- `frame_scan.py scan` extracts a 2 fps grid from `web.mp4` (same half-frame-early seek as `review.frames`), reads the review beat frames, the grid and every PNG/JPEG under the shape's `comp/assets` (vendor, vo, music, sfx skipped, links out of the comp skipped), groups matches by (kind, text) and writes `leaks.json` atomically with crops under `<review>/leaks/`. Exit 0 clean, 1 hits, 2 scanner failure (leaks.json deleted first and never left behind), 3 missing or stale review frames.
- `frame_scan.gate_reasons` refuses: missing or unreadable leaks.json, unknown engine/schema, another encode's sha256, older than the encode, other frames or other composition images than the gate recomputes, review.txt not newer than leaks.json, and every decision defect (undecided, duplicate, unknown id, malformed, mask/recapture with a rebuild instruction). `review.py` adds `leak_decision` to `KEYS` and calls it; `deliver.py` is unchanged because it already refuses on any gate exit.
- `cues.leak_matches` returns non-overlapping (kind, start, end) spans in priority order token, email, url, path, ip, host, domain; `leaks()` is untouched. Personal terms are added in `frame_scan.find`.
- The fixture harness plants a raster badge (`ops@example.com`) in 16:9 scene s2 only: the scan exits 1 with one email hit found in frames and in `comp:assets/images/planted-badge.png`, three new refusals are printed (an undecided leak hit, a hit marked mask, a missing leak scan), and the unplanted 9:16 cut scans clean and delivers.
- `references/privacy-scan.md` is the guide for showing each hit (crop, first frame, matched text, where) and asking via AskUserQuestion.

## Verification (evidence)

- `bash scripts/fixture-pipeline-test.sh`: ends `fixture-pipeline: OK`, prints `refused an undecided leak hit`, `refused a hit marked mask`, `refused a missing leak scan` (run three times during the plan, last time after the final commit).
- `venv/bin/python -I -m unittest discover -s tests`: 524 tests OK (new: `test_frame_scan.py` 23 tests, 8 in `test_cues.py`, 17 gate cases in `test_review.py`).
- ruff (E,F,W,I,B,UP,ANN), `ruff format --check`, `mypy --strict`, shellcheck, `bash scripts/leak-scan.sh`: clean.
- Real Vision on the committed `leaky.png` is pinned by `test_vision_reads_the_fixture_into_the_expected_hits` (email, ghp_ token, host:port, domain; the clock line gives no hit).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Existing gate tests built runs with no leaks.json**
- **Found during:** Task 1 (full unittest after adding the gate reasons)
- **Issue:** `test_review.py` GateTests and `test_deliver.py` (which runs the real gate from a temp skill copy) failed because the new gate demands leaks.json. The plan's Task 3 mentions only new gate tests.
- **Fix:** both fixtures now write a clean leaks.json bound to their encode (older than review.txt, newer than the encode); `test_deliver.py` also copies `frame_scan.py` into its temp skill; one test that bumps the encode mtime also bumps leaks.json.
- **Files modified:** tests/test_review.py, tests/test_deliver.py
- **Commit:** ed40b7a

**2. [Rule 1 - Bug] The harness's existing `touch web.mp4` case would have refused for the wrong reason**
- **Found during:** Task 1 (harness design)
- **Issue:** after `touch encode/web.mp4` every derived file is older, so the new leak refusal cases placed after it would be refused for staleness, not for the named reason.
- **Fix:** the three leak refusal cases run before the encode is touched.
- **Files modified:** scripts/fixture-pipeline-test.sh
- **Commit:** ed40b7a

**3. [Rule 3 - Blocking] The local leak scan flags this machine's short host name**
- **Found during:** Task 1 and 2 (`bash scripts/leak-scan.sh`)
- **Issue:** the host-name word appeared in a docstring comment ("this Mac only") and in a test term, which the local-only host rule rejects.
- **Fix:** reworded to "this computer only"; test terms use made-up names.
- **Commit:** ed40b7a, 3549acb

**4. [Plan detail] Draw script**
- The fixture PNGs were drawn with JXA through osascript as the plan says, but `NSColor` and `NSGraphicsContext` instance drawing helpers are not exposed on this macOS 27 bridge; the throwaway script (kept outside the repo) fills with CoreGraphics and draws text with `drawAtPointWithAttributes`. Only the PNGs are committed.

TDD note: for Task 2 the `cues.leak_matches` implementation was written before its test file (both land in one commit); the tests were then run against it. No RED commit exists.

## Known Stubs

None.

## Threat Flags

None beyond the plan's threat model. The mitigations T-04-01 to T-04-04 are in place: guard greps (no network code, no `shell=True`, argument-list subprocess calls only) pass.

## Notes for downstream plans

- `leaks.json` holds matched secret text and the crops hold their pixels, inside the run folder. Treat the run folder as private until delivery.
- Unresolved edge from the plan stays: recognition can miss tiny, low-contrast or under-half-a-second text, so `leaks: ok` is still a human look.
- The first Vision call after boot can take about half a minute. This session measured about 0.3 s per image with the model already warm.
- 04-03 can call `frame_scan.gate_reasons` unchanged and add `decide`; the decision-line parser lives only in `gate_reasons`.

## Self-Check: PASSED
