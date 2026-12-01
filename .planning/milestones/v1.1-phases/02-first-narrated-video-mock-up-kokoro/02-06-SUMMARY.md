---
phase: 02-first-narrated-video-mock-up-kokoro
plan: 06
subsystem: pipeline
tags: [ffmpeg, loudnorm, metadata-strip, review-gate, webvtt, embed, cc-by]
requires:
  - phase: 02-first-narrated-video-mock-up-kokoro (plan 01)
    provides: frozen encode, review and deliver CLIs, file schemas, fixture harness
provides:
  - gated delivery encode with a corrective loudness pass, size and duration gates
  - dense beat frames, contact sheets and a sha-bound review gate with every refusal reason listed
  - revision-safe delivery with verified copies and an escaped, credited click-to-play snippet
  - full stage-7 and stage-8 guides
affects: [02-07]
tech-stack:
  added: []
  patterns: [tests load scripts with importlib (scripts never import each other), synthetic ffmpeg lavfi media, real gate subprocess from a temp skill dir]
key-files:
  created:
    - tests/test_encode.py
    - tests/test_review.py
    - tests/test_deliver.py
  modified:
    - skills/brag-plus/scripts/encode.py
    - skills/brag-plus/scripts/review.py
    - skills/brag-plus/scripts/deliver.py
    - skills/brag-plus/assets/embed.template.html
    - skills/brag-plus/references/review.md
    - skills/brag-plus/references/deliver.md
key-decisions:
  - "Review frames are named f-<ms, six digits>.png and contact sheets sheet-<n>.png (at most 60 tiles each); required.txt lists sheets first, then frames. The harness reads names from required.txt, so it is unaffected."
  - "The gate also refuses a required.txt older than the encode, so frames left over from a previous encode cannot satisfy a new review (same names, stale pixels)."
  - "blank.json stays advisory: the gate checks the reviewer's four lines, not the statistic. review.md tells the reviewer to resolve every flagged frame."
  - "Delivery names may not contain a double hyphen: the name is written into an HTML comment in the snippet."
requirements-completed: [DELIV-01, DELIV-02, DELIV-03, DELIV-04, DELIV-08]
duration: ~45 min
completed: 2026-11-29
status: complete
actuals:
  tokens: 17000
  tasks: 3
  commits: 3
plan_head_before: 024b6649415018cab17721724d12b773689f52d7
plan_head_after: 2bf11cc4d3e3c9d0a8ae6a0338feb2a85228befa
---

# Phase 2 Plan 06: Delivery hardening Summary

**The back of the pipeline now refuses to publish anything it has not measured and had looked at: loudness is measured on the final MP4 (one corrective pass, then a failure with both readings), every delivered file is byte-scanned and tag-checked, the review gate is bound to the encode's sha256 and lists all its refusal reasons, and delivery cannot bypass the gate or overwrite a revision.**

`commits` in the frontmatter counts the three task commits; the SUMMARY commit follows `plan_head_after`.

## What was built

- Task 1 (b2392ce): `encode.py` checks the master first (one h264 1920x1080 30/1 stream, one AAC stream, duration within 2 frames of `timing.json` video_end, else exit 1 before encoding), validates `--poster-at` in [0, duration) (exit 2), loudnorm targets are parameters, `loudness_ok` and `corrected_targets` implement the corrective pass (target shifted by the measured error, TP lowered by the overshoot), a second miss exits 1 with both measurements. `verify FILE [--expect-duration S]` adds the size cap and the duration check (one frame). A stale `encode.json` is removed before an encode so a failed run leaves no binding. 18 tests.
- Task 2 (72a3fab): `review.py frames` per the interface rules (cue start-0.2, start+0.3, midpoint, end-0.2; scene boundaries +-0.2; 0.0, poster, duration-0.1; whole frames, deduplicated; a cue point outside the video is an error, scene-boundary points outside it are dropped), sheets of at most 60 tiles. Gate adds: symlink refusal, required images must exist (and match a plain-name pattern, so `../` is refused), required.txt freshness. `deliver.py`: exclusive file creation, sha256 check of every copy against its source, clean exit 1 with a message instead of a traceback for credit or copy failures, JPEG fallback named in the snippet comment. Template reworded (no autoplay anywhere). 29 tests.
- Task 3 (2bf11cc): `review.md` and `deliver.md` rewritten as the full guides.

## Calibration and rationale

- **Blank threshold: luma range (YMAX - YMIN) below 10**, down from 12 in the tracer; the interface asked for 10 (RESEARCH A4). Observed on the Tidy fixture's 16 final-encode frames: ranges 217, 211, 0, 64, 208, 206, 206, 207, 136, 195, 216, 217, 213, 210, 213, 213. The one flagged frame (f-002433, t 2.433 s) is a flat colour (ymin = ymax = 34): the first moments of scene S1, where the background is up but no card has arrived yet. The next-lowest real frame is 64, so the threshold sits in a wide empty gap (0 to 64). On synthetic media a solid black stretch gives range 0 (flagged) and a dark 0x101010 background with a white title bar gives 235 - 16 (not flagged).
- **Size cap: 700,000 bytes per second of duration.** maxrate 5 Mbit/s is 625,000 B/s of video plus 128 kbit/s audio = 16,000 B/s, so 641,000 B/s worst sustained, about 9% margin. The VBV buffer (bufsize 10 Mbit) permits a start-up burst of up to 1.25 MB on top, which only matters for very short clips: a 2 s clip of detailed test pattern encoded to 1.59 MB and tripped the cap. Real UI content at CRF 22 sits far below maxrate (the fixture is 558,049 B over 12.4 s, 45,000 B/s). The test media is flat colour bars for that reason.
- **Test media:** all synthetic via ffmpeg lavfi: `smptehdbars` 1920x1080 30 fps 2 s with a 440 Hz sine and the three provenance layers stamped on (container tags `hyperframes_version` and `hyperframes_renderer` via `use_metadata_tags`, a `Lavc libx264` video stream tag, x264 SEI and the muxer's `Lavf` encoder tag) for encode; the same bars with drawbox black, dark and title segments (4 s) for review; byte strings standing in for media for deliver (the gate only hashes).
- **Corrective pass** is tested by mocking `measure_loudness` (first reading -19.0 / -0.8, then in window) and asserting the second `second_pass` receives I = -13.0 and TP = -3.7; the failure path asserts both readings appear in the message.

## Verification results

- `python -m unittest discover -s tests`: 74 tests OK (27 existing, 47 new: 18 encode, 18 review, 11 deliver).
- `ruff check --select E,F,W,I,B,UP,ANN --target-version py310` and `ruff format --check`: clean on skills, tests, scripts. `mypy --strict skills/brag-plus/scripts tests`: clean (13 files).
- `bash scripts/fixture-pipeline-test.sh`: last line `fixture-pipeline: OK` (run before the Task 3 docs; scripts unchanged since). Encode on the fixture: 558,049 B, -16.5 LUFS, -2.9 dBTP, posters 17,798 and 42,939 B; review produced 16 frames and one sheet.
- `build_assets_manifest.py --check` OK (30 assets), `claude plugin validate . --strict` passed, `bash scripts/leak-scan.sh` clean, no media files in the checkout.
- Plan acceptance greps: `filter_units=remove_types=6` 1, `faststart` 2, `encode_sha256` in review.py 3, `html.escape` in deliver.py 5, `autoplay` in the template 0, the Task 3 keyword loop passes.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Plan's unittest command cannot import `tests` under `-I`**
- **Found during:** Task 1 verification
- **Issue:** `python -I -m unittest tests.test_encode` fails with `ModuleNotFoundError: No module named 'tests'` on this host's Python 3.15 (`-I` drops the current directory from `sys.path`). The same applies to the earlier modules.
- **Fix:** ran `venv/bin/python -m unittest tests.test_X` and `venv/bin/python -m unittest discover -s tests` (no `-I`). Scripts themselves still run under `-I`. 02-07 should use the same form in its docs and checks.
- **Files modified:** none

**2. [Rule 1 - Bug] Review points: a stale frame set could satisfy a new review**
- **Found during:** Task 2 design
- **Issue:** frame names are stable across encodes (`f-<ms>.png`), so a reviewer who re-encoded and skipped `review.py frames` would still match every `viewed:` line against old images.
- **Fix:** gate refuses when `required.txt` is older than the encode. Harness flow (encode, frames, review.txt) is unaffected.
- **Files modified:** `skills/brag-plus/scripts/review.py`, tests

**3. [Rule 2 - Missing critical] Name could terminate the snippet's HTML comment**
- **Found during:** Task 2
- **Issue:** `--name a--b` would put `--` inside an HTML comment (invalid, and `-->` would end it early).
- **Fix:** `BASE_NAME` rejects a double hyphen (exit 2); tested.
- **Files modified:** `skills/brag-plus/scripts/deliver.py`, tests

### Notes

- The fixture's frame at 2.433 s is flagged blank (an empty S1 background for about 0.1 s after the intro). The gate does not block on it by design; the 02-01 review viewed the fixture frames without a frame there. A reviewer following review.md would note it as an accepted transition or ask for a card to enter sooner. The fixture is outside this plan's files and was left unchanged.
- Dense frames also changed the contact-sheet name (`sheet.png` to `sheet-1.png`); the 02-01 SUMMARY's frame list names the old files.
- Scene-boundary frames outside the video are dropped, but cue frames outside it raise: the first is geometry, the second means timing.json is wrong.

## Known Stubs

None.

## Threat Flags

None beyond the plan's threat model. Mitigations present: T-02-29 (tag allow-list and byte scan on MP4, WebP and JPEG, tested on a stamped master), T-02-30 (sha and mtime bound gate, viewed line per image, deliver runs the gate first and a refusal leaves `deliver/` byte-identical, both tested), T-02-31 (revision naming, exclusive creation, sha256 recorded), T-02-32 (`html.escape` on every value, parse test with an ampersand and quotes), T-02-33 (credit verbatim from the manifest, asserted), T-02-34 (review.md leaks check).

## Residual risks

- `required.txt` is a file the reviewer could in principle trim; the gate checks it is fresh and its names exist and are viewed, but does not recompute the expected frame set. A stricter gate would recompute frame times from `timing.json`.
- The leak check remains a human look until DELIV-07 (Phase 4).

## Self-Check: PASSED

- Files exist: all nine planned paths present and tracked.
- Commits exist: b2392ce, 72a3fab and 2bf11cc are ancestors of HEAD.
