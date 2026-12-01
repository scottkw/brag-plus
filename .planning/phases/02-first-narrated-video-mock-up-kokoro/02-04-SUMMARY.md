---
phase: 02-first-narrated-video-mock-up-kokoro
plan: 04
subsystem: voice
tags: [kokoro, whisper, webvtt, ducking, placement, sha256-pin]
requires:
  - phase: 02-first-narrated-video-mock-up-kokoro
    provides: frozen synth.py and timing.py CLIs and file schemas (plan 01)
provides:
  - hash-checked serial Kokoro synthesis with byte-stable single-cue --only
  - timing.py check-words (advisory mispronunciation flag) and pure place, vtt and lanes functions
  - 50 new unit tests (14 synth, 36 timing)
  - full stage-5 guide references/voice.md
affects: [02-05, 02-06, 02-07]
tech-stack:
  added: []
  patterns: [pure functions over parsed JSON with thin CLI wrappers, stub hf.sh for argv assertions, seeded property tests]
key-files:
  created: [tests/test_synth.py, tests/test_timing.py]
  modified: [skills/brag-plus/scripts/synth.py, skills/brag-plus/scripts/timing.py, skills/brag-plus/references/voice.md]
key-decisions:
  - "Both Kokoro pins live in synth.py; check_models runs before the Kokoro object exists and exits 3 naming the setup stage."
  - "check-words is advisory: it always exits 0 and flags a cue when its word error rate is above 0.3."
  - "Clause boundaries win over balance when wrapping a caption, so a cue can wrap lopsided (17 and 40 characters) rather than mid-clause."
patterns-established:
  - "Re-voicing one cue never rewrites another cue's WAV, durations.json entry or phonemes line."
requirements-completed: [VOICE-01, VOICE-05, VOICE-06, VOICE-07]
duration: ~1 h
completed: 2026-11-29
status: complete
actuals:
  tokens: 14700
  tasks: 3
  commits: 3
plan_head_before: 024b6649415018cab17721724d12b773689f52d7
plan_head_after: 50788fb699ba2a95079280a426ecffb1b904e6ba
---

# Phase 2 Plan 04: Voice clock hardening Summary

**Kokoro synthesis now refuses an unverified model and re-voices a single cue with every other cue byte-identical; per-cue Whisper timings get a mispronunciation flag; placement, WebVTT and ducking lanes are tested pure functions.**

`commits` counts the three task commits; the SUMMARY commit follows `plan_head_after`.

## What was built

- Task 1 (692680b): `synth.py` with sha256 pins for both Kokoro files (checked before Kokoro is created, exit 3 naming the setup stage), an ffmpeg argument-list helper, merge helpers for `durations.json` and `phonemes.txt`, and `--only`. 14 tests, no Kokoro needed.
- Task 2 (66c4f8c): `timing.py` gains `check-words`, a stale-transcript guard in `transcribe`, pure `place_cues`, `vtt_text`, `wrap` and `lane_points`, and level validation for `lanes`. 36 tests including seeded property tests over 25 generated timing sets.
- Task 3 (50788fb): `references/voice.md` rewritten as the seven-part stage guide, with the per-tone bed and duck table from `tones.md`.

## --only byte-stability result (kept harness run)

Recorded every WAV, `durations.json` and `phonemes.txt` sha256, ran `synth.py --only C1` with the data-dir venv python, then recorded again:

- C2.wav sha256 unchanged (`63626b61...e8c8`); C2's durations.json entry unchanged.
- `durations.json` and `phonemes.txt` were byte-identical in full (diff empty), which also means C1 re-synthesized to the same bytes (`000ad774...31ce`) on this host. Kokoro was deterministic here; the guarantee the code gives is only that other cues are never touched, and it does not rely on C1 being reproducible.

## Measured times (fixture, this host)

- Synth per cue, three runs: C1 3.1, 9.5 s and 15.3 s (`--only`, warm), C2 2.1 s and 4.7 s. Large variance with machine load; plan on about 5 to 15 s per cue.
- Transcribe: 16.7 s for one cue (C1, whole command including Whisper model load); the first call in a run is the slow one.
- Word-check scores on the fixture: C1 wer 0.0, C2 wer 0.0, 0 of 2 flagged. Heard text matched the script exactly.
- Frozen outputs unchanged on re-run: `captions.vtt` and `bed-lane.json` identical; `timing.json` differs only by the additive `target_end`, `cue_end` and `overrun` fields in `drift.per_scene`.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Plan's unittest command cannot import `tests` under `-I`**
- **Found during:** Task 1 RED run
- **Issue:** `python -I -m unittest tests.test_synth` fails with `No module named 'tests'`: `-I` drops the working directory and `tests/` has no `__init__.py`. The same is true of the 02-01 tests.
- **Fix:** Ran `venv/bin/python -I -m unittest discover -s tests -p test_synth.py` (and `-p test_timing.py`, and plain `discover -s tests`), which inserts the test dir itself. No code change. Later plans' verify lines using `-I -m unittest tests.X` will need the same substitution (or drop `-I`).

**2. [Rule 1 - Bug] `--only` with an unknown cue id exited 2, plan says 1**
- **Fix:** exits 1 (before any model check, so it needs no models). Frozen exit-code table otherwise unchanged.

**3. [Rule 2 - Missing critical] Guards around `--only`**
- Exits 1 when `--voice` or `--speed` differ from the existing `durations.json` (otherwise the file would claim one voice for a mix); exits 3 when there is no earlier full run to merge into (the old code crashed with a traceback). `transcribe` deletes a cue's old `transcript.json` before the call so a stale file cannot pass for a result.

### Additions inside the frozen contracts (optional, no meaning changed)

- `synth.py` prints a per-cue `took` time line; `timing.py check-words` and `place` print advisory lines (flagged cues, overruns).
- `drift.per_scene` entries gain `target_end`, `cue_end`, `overrun` (the contract's three fields are untouched). Consumers 02-05 and 02-06 can ignore them.
- `lanes` rejects levels outside `0 <= duck <= bed <= 1`.
- `place` validates cue ids against `durations.json` before it loads any word file, so a mismatch exits 1, not 3.

### Interpretation notes

- "Value equals the bed level at the end of the intro" cannot hold literally when cue 1 starts at intro + 0.15, because the 0.25 s duck ramp begins at intro - 0.10 (02-01 behavior, kept). The test asserts: a point at the bed level exists at or before the intro end, and the interpolated value at the intro end is exactly bed when cue 1 starts at least 0.25 s after the intro.
- voice.md says the voice and speed come from `plan.md` (default am_puck, 0.95): there is no `run.json` anywhere in the skill, so the plan text's "run.json's interview" was not used.

## Verification

- `unittest discover -s tests` under `-I`: 77 tests OK (27 existing plus 50 new); timing tests alone: 36 (acceptance wanted at least 15).
- ruff (E,F,W,I,B,UP,ANN, py310) clean and `ruff format --check` clean; `mypy --strict` clean on all scripts and tests; `build_assets_manifest.py --check` OK (30 assets); `claude plugin validate . --strict` passed; `bash scripts/leak-scan.sh` clean.
- `bash scripts/fixture-pipeline-test.sh` last line `fixture-pipeline: OK`, run after the timing.py change (the voice.md change touches nothing the harness reads).
- Acceptance greps: both pins in synth.py, `--no-runtime-install` and `check-words` in timing.py, `check-words` and `byte for byte` in voice.md, `shell=True` absent (tested).

## Auth gates

None.

## Known Stubs

None.

## Threat Flags

None beyond the plan's threat model. T-02-19 (pins checked before load, tested), T-02-20 (flag always in argv, asserted in tests), T-02-21 (VTT escapes `& < >`, text from cues.json only, tested), T-02-22 (argument lists only, tested).

## Notes for the owner and later plans

- 02-05 and 02-06: `-I -m unittest tests.<module>` does not work (see deviation 1); use `discover -s tests -p <file>`.
- A cue whose only valid wrap is at a clause can wrap lopsided; that follows the stated rule. Reword the line if it looks awkward.
- The whole-suite maintainer venv in this worktree (`venv/`, Python 3.15.2) is git-ignored.

## Self-Check: PASSED

- Files exist: both test files, synth.py, timing.py, voice.md.
- Commits 692680b, 66c4f8c and 50788fb are ancestors of HEAD.
