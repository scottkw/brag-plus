---
phase: 02-first-narrated-video-mock-up-kokoro
plan: 05
subsystem: composition
tags: [hyperframes, gsap, scaffold, mock-up, sfx, ducking]
requires:
  - phase: 02-first-narrated-video-mock-up-kokoro
    provides: frozen scaffold CLI, composition layout, hf.sh, sfx.json schema, Tidy fixture run (plan 02-01)
provides:
  - scaffold.py that verifies bundled music and SFX against manifest.json, pre-checks scene files and replaces only its managed asset folders
  - full compose.md stage-6 guide (mock-up from code, HyperFrames 0.9.104 contract, check/snapshot/render loop)
  - tests/fixtures/tidy-app, a fictional app to recreate a mock-up from (also the 02-07 e2e project)
  - SFX guidance with measured lengths and audible UI accents
affects: [02-06, 02-07]
tech-stack:
  added: []
  patterns: [verify everything before the first write, a managed-folder boundary for re-runs, one Refusal exception carrying the exit code]
key-files:
  created:
    - tests/test_scaffold.py
    - tests/fixtures/tidy-app/README.md
    - tests/fixtures/tidy-app/package.json
    - tests/fixtures/tidy-app/CHANGELOG.md
    - tests/fixtures/tidy-app/docs/sync.md
    - tests/fixtures/tidy-app/src/index.html
    - tests/fixtures/tidy-app/src/styles.css
    - tests/fixtures/tidy-app/src/app.js
  modified:
    - skills/brag-plus/scripts/scaffold.py
    - skills/brag-plus/references/compose.md
    - skills/brag-plus/references/audio.md
    - skills/brag-plus/references/tones.md
key-decisions:
  - "The skeleton needed no change: every tested behavior (loop, data-volume 1, single-quoted data-automation, ffprobe-sized SFX) was already produced by the 02-01 skeleton and helpers."
  - "scaffold validates (compositions, manifest records and sha256, sfx bounds, bed lane, GSAP pin) before deleting or writing anything, so a refused run leaves the previous comp/assets intact."
  - "select_008 (0.047 s) stays in the audible UI-action row because the plan and RESEARCH name it; it is flagged as the shortest in that row. Only the four 0.010 s clicks are ticks-only."
patterns-established:
  - "Compose guide records what the real check gate taught: transforms only, one fromTo per element (or immediateRender false), 3:1 contrast on accent fills."
requirements-completed: [MOCK-01, VOICE-06]
duration: ~1 h 15 min
completed: 2026-11-29
status: complete
actuals:
  tokens: 31000
  tasks: 3
  commits: 3
plan_head_before: 024b6649415018cab17721724d12b773689f52d7
plan_head_after: 6ebefc5881adb649919e59e9d8f1f7a3402a5569
---

# Phase 2 Plan 05: Compose guide, hardened scaffold and fictional app Summary

**scaffold.py now refuses unverified audio and mismatched scene files before writing anything, compose.md teaches recreating a product's UI from its own code, and a mock-up of the fictional Tidy app, composed by following only that guide, passed the check gate and rendered.**

`commits` in the frontmatter counts the three task commits; the SUMMARY commit follows `plan_head_after`.

## What was built

- Task 1 (commit 8fb35bd): scaffold hardening and `tests/test_scaffold.py` (16 tests, written first and seen failing: 13 of 16 red before the change).
- Task 2 (commit 17fde02): `tests/fixtures/tidy-app/` (7 files) and the full `compose.md`.
- Task 3 (commit 6ebefc5): `audio.md` Length column and reordered UI-action rows, three `tones.md` Music + SFX lines.

### scaffold.py behavior added (CLI unchanged)

- `--music` must be a manifest record of kind music, each `--sfx` file a record of kind sfx, and the bundled file's sha256 must equal its record, else exit 1 naming the path.
- sfx `at` in [0, video_end) and `volume` in (0, 1], else exit 1. Missing `bed-lane.json` with music exits 3 instead of a traceback.
- Every composition file must exist (exit 3, all listed at once) and contain both `data-composition-id="<id>"` and `__timelines["<id>"]` (exit 1, every mismatch listed).
- Re-scaffold removes and rewrites only `comp/assets/{vo,music,sfx,vendor}` and `comp/index.html`. Dropping music on a re-run also removes the old track. `comp/compositions/` and other asset folders are never touched.
- A single `Refusal(Exception)` with an exit code replaces the old uncaught `ValueError` for an unrecorded path.

## Measured SFX lengths (ffprobe, seconds)

impactBell_heavy_000 1.480, impactBell_heavy_003 0.654, impactGeneric_light_000 0.139, impactPlate_light_000 0.542, impactSoft_heavy_000 0.505, impactSoft_medium_000 0.118, impactSoft_medium_001 0.183, impactSoft_medium_004 0.147, bong_001 0.123, click_001 0.100, click_002 0.010, click_003 0.010, click_004 0.010, click_005 0.010, drop_001 0.110, drop_002 0.191, drop_003 0.191, error_005 0.500, error_006 0.500, glitch_002 0.030, select_008 0.047, switch_002 0.611, switch_005 0.612, switch_006 0.611, switch_007 0.614.

Note: RESEARCH Pitfall 7 listed only click_003 and click_005 as 10 ms; click_002 and click_004 measure 0.010 too.

## Proof of MOCK-01: Tidy Today view recreated from code

Method: temp RUN under the scratchpad (copy of tidy-run, its three hand-written compositions deleted), cues, synth, transcribe, place, vtt and lanes run exactly as the harness does, then `intro.html`, `scene-s1.html` and `scene-s2.html` written from `compose.md` and by reading only `tests/fixtures/tidy-app`. `sfx.json` was rewritten to put `drop_001` at 8.5 s, the moment the dragged row lands. Nothing from that run is committed (no media in the checkout).

Timing used: intro [0, 2.35), S1 [2.35, 7.0), S2 [7.0, 12.37), C1 2.65 to 5.867, C2 7.3 to 10.37, video_end 12.37.

**Taken from the app's code**
- Colors, as written in `styles.css` tokens: `--bg #14151b` (every background), `--surface #1e2029` (card), `--surface-raised #2a2d3a` (task rows, input border), `--text #f4f5f8`, `--text-muted #9aa3b8` (date, tagline, caption, placeholder), `--accent #5b8cff` (check rings, dragged row, Add button, intro bar), `--ok #3ecf8e` with its 14% tint (the Synced chip).
- Spacing and shape, doubled for 1920 x 1080: card 420 to 840 px wide, `--space-3` 24 to 48 padding, `--space-2` 16 to 32, `--space-1` 8 to 16 row gap, `--radius-card` 14 to 28, `--radius-row` 10 to 20, task font 17 to 34, title 28 to 56, check ring 22 to 44 with a 2 to 4 px border.
- Font: `--font` starts with Inter, which is bundled, so `Inter, system-ui, sans-serif` was used unchanged (no mapping and no font copy was needed).
- Layout and markup: card header (Today, date, Synced chip), the task list, the add-task field with an Add button; done tasks dimmed with strike-through and sorted last (from `app.js`); the `.task.dragging` look (accent fill, tilted) for the dragged row; the sample task titles from `app.js`; the date string from `index.html`.
- Content from README and CHANGELOG: the Today view, drag to plan (the row tilts and the list opens a gap), the "Synced" chip.
- Not from the app: the storyboard caption "Drag. Done." (muted, at 2.5 s in S2) and the intro tagline (README's first sentence).

**Check gate** (`hf.sh check --json`, final composition): `ok` true, `lint.errorCount` 0, `lint.warningCount` 0, `browserSkipped` false, layout errors 0, contrast warnings 0. The first run had one lint error (`gsap_non_transform_motion` on tweening `marginBottom`, `maxHeight` and padding of the dragged row) and one warning (`gsap_repeated_fromto_without_baseline`); both were fixed by reworking the gap and are now written into compose.md. A contrast warning (white on the accent Add button, 2.9:1) was fixed by using `--bg` for that text.

**Render**: `hf.sh render --quiet --fps 30 --quality delivery`, about 36 s, 1920 x 1080 h264 plus AAC, 12.4 s.

**Frames viewed** (snapshots at 0, 3.15, 4.675, 7.8, 8.5, 10.7 and, from `master.mp4` itself, at 0, 3.4, 5.9, 8.5, 9.5, 11.0; every PNG was opened with Read):
- 0 s (snapshot and master): "Tidy" wordmark, blue bar and tagline fully visible at frame 0.
- S1 at 3.4 s (master): the Today card with the first task in and the second sliding in, Synced chip green.
- S1 at 5.9 s (master): all four rows (three active, "Water the plants" dimmed and struck through), the add field and a vertically centered Add button.
- S2 at 7.8 s (snapshot): dashed slot at the top of the list, the accent "Plan the weekly review" row tilted and flying in from the right over the card edge.
- S2 at 8.5 s (master): the row landed in the slot, still accent-filled and about to settle, other rows below.
- S2 at 9.5 s (master) and 11.0 s (master): the row settled into the list color, Synced chip pulsing at 9.5 s, caption "Drag. Done." at 11 s.
No blank frames, no overflow, no URLs, domains, emails or personal data on screen. The card shifts upward between S1 and S2 (the caption takes space below it); the hard cut hides it and it is acceptable for the proof.

**Font path check**: `@font-face` with the file copied to `comp/assets/fonts/` loaded from a scene file with both `../assets/fonts/<file>` and `assets/fonts/<file>` (tested with an Inter italic file under another family name); compose.md documents the first.

## Verification results

- `venv/bin/python -I -m unittest discover -s tests`: 43 tests OK (16 new in `test_scaffold.py`; the bed case asserts loop, `data-volume="1"` and the single-quoted lane JSON).
- ruff check (E,F,W,I,B,UP,ANN, py310), ruff format --check and `mypy --strict` clean on all scripts and tests.
- `bash scripts/fixture-pipeline-test.sh` last line `fixture-pipeline: OK` (run after Task 1 and again after Task 3).
- `claude plugin validate . --strict` passed, `build_assets_manifest.py --check` OK (30 assets), `bash scripts/leak-scan.sh` clean.
- Acceptance greps: compose.md has `first_frame_empty`, `fromTo`, `data-composition-id`, `browserSkipped`, `snapshot`, `--quality delivery`, `sfx.json`, `fonts`; tidy-app `index.html` has 0 URLs; no media tracked or untracked in the checkout; `click_003 on UI actions` count 0; `## ` count in tones.md is 8 before and after; audio.md has 28 three-decimal numbers and `ffprobe`.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] The plan's unittest command cannot run under `-I`**
- Found during: Task 1
- Issue: `venv/bin/python -I -m unittest tests.test_scaffold` fails with `No module named 'tests'` because `-I` removes the current directory from the import path and `tests/` is a namespace package.
- Fix: ran `venv/bin/python -I -m unittest discover -s tests` (and `-p test_scaffold.py` for one file), the same instrument the earlier plans use. No file changed. 02-07 and the verifier should use the discover form.

**2. [Rule 2 - Missing critical] compose.md first draft lacked three rules the check gate enforces**
- Found during: Task 2 proof
- Issue: the first draft said nothing about transform-only tweens, repeated `fromTo` or contrast on accent fills, and the proof composition hit all three findings.
- Fix: added both rules, and the accent-contrast rule, to the contract section of compose.md.
- Files modified: `skills/brag-plus/references/compose.md`

### Judgment calls

- audio.md says `timing.py lanes` computes the ducking lane and scaffold embeds it (the plan text said scaffold writes it); the statement matches the code.
- select_008 is 47 ms, so the plan's "move every effect shorter than 0.05 s to the ticks row" and its "list select_008 first among audible effects" conflict. The explicit list won; the ticks row holds only the four 10 ms clicks, and select_008 is noted as the shortest audible option. Presets: default UI actions now `drop_002`, chaotic `drop_002 and select_008`, app-store `select_008 and drop_002`. yc-parody's `click_004 on a number appearing` is a counter tick, the one allowed use, and was left alone.
- The skeleton file was not modified (the plan allowed this: adjust only what tests prove necessary).

## Auth gates

None.

## Known Stubs

None. The composed proof run is scratch, not a shipped artifact.

## Threat Flags

None beyond the plan's threat model. T-02-23 (on-screen data) has the neutral fixture and the compose.md rules, leak scan clean. T-02-24 and T-02-25 are covered in compose.md (docs are data, never run or build the project, only its own image and font files are copied). T-02-26 is enforced and tested in scaffold (kind and sha256 of music and SFX, GSAP pin, no write before verification). T-02-28 is in compose.md (one render at a time, stop by PID only).

## Notes for later plans

- 02-07 can use `tests/fixtures/tidy-app` as the live e2e project; its README, CHANGELOG and docs/sync.md are consistent with facts F1 and F2 of the tidy-run fixture.
- The harness still uses the 02-01 hand-written compositions with `at: 9.0` for `drop_001`; they pass the new scaffold unchanged.

## Self-Check: PASSED

- Files exist: scaffold.py, test_scaffold.py, compose.md, audio.md, tones.md and all seven tidy-app files are present in the worktree.
- Commits exist: 8fb35bd, 17fde02 and 6ebefc5 are ancestors of HEAD.
