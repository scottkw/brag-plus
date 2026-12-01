---
phase: 01-plugin-skeleton-standalone-assets-spikes
plan: 03
subsystem: assets
tags: [music, cc-by, provenance, license, audio]
requires: ["01-04"]
provides:
  - "Five CC BY 4.0 music tracks (Sascha Ende, Happy Beats & Business Moves Vol. 1, 9, 10, 11, 12) in skills/brag-plus/assets/music/"
  - "skills/brag-plus/assets/sources.json: five music provenance records (schemaVersion 1)"
  - ".planning/research/ende-license.md: S3 license evidence, interpretation, residual risk, verdict"
  - "references/audio.md: five-row music table keyed by upbeat/default, bright, cinematic/calm, alternate"
affects: [01-05, 01-07]
tech-stack:
  added: []
  patterns: ["tags in sources.json (via manifest.json) pick the music slot, not filenames"]
key-files:
  created:
    - skills/brag-plus/assets/music/happy-beats-business-moves-vol-1-by-ende-dot-app.mp3
    - skills/brag-plus/assets/music/happy-beats-business-moves-vol-9-by-ende-dot-app.mp3
    - skills/brag-plus/assets/music/happy-beats-business-moves-vol-10-by-ende-dot-app.mp3
    - skills/brag-plus/assets/music/happy-beats-business-moves-vol-11-by-ende-dot-app.mp3
    - skills/brag-plus/assets/music/happy-beats-business-moves-vol-12-by-ende-dot-app.mp3
    - skills/brag-plus/assets/sources.json
    - .planning/research/ende-license.md
  modified:
    - skills/brag-plus/references/audio.md
key-decisions:
  - "Kept /brag's original descriptive filenames; roles live in sources.json tags"
  - "Vol. 9 is the cinematic/calm track: measured lowest treble share (-18.7 dB), matching the plan-time measurement"
  - "Credits always attribute and always say Edited (CC BY 4.0 s1(a): music synced to moving image is Adapted Material)"
requirements-completed: [PKG-05, PKG-04]
status: complete
commits: 2
plan_head_before: 99502a58ef38a052f6e609a69c05f6067c45fed4
plan_head_after: a806c0350aec3730b319509147d3f8115426a752
actuals:
  tokens: 9000
  tasks: 2
  commits: 2
duration: ~15 min
completed: 2026-11-29
---

# Phase 1 Plan 03: Bundled CC BY music Summary

**Five Sascha Ende CC BY 4.0 tracks copied byte for byte from /brag's bundle (13,027,392 bytes), with per-track provenance, measured slot roles, license evidence and a five-track audio guide.**

## What was done

- Task 1 (28ca431): ffprobe check (format mp3, one mp3 audio stream, all at least 59.99 s), `cp` plus `cmp -s` against the source, format tags dumped, roles measured, `sources.json` and `ende-license.md` written.
- Task 2 (a806c03): `audio.md` music table replaced with five rows; alternate-track rule and run-time "never read another plugin's audio" rule added. Presets, Mix, SFX map and Credits sections untouched; tones.md, gotchas.md, storyboard.md and SKILL.md unchanged.

## Measurement

Method: for the first 60 s of each file, treble share = mean_volume from `ffmpeg -nostats -t 60 -i FILE -af highpass=f=3000,volumedetect -f null -` minus mean_volume from the same command with `-af volumedetect`. The most negative value has the least treble energy and is the mellowest. Loudness from `-af ebur128` over the same 60 s. (Proxy rationale: ffmpeg has no tempo detector and the masters sit within 1.4 LU of each other.)

| Vol. | Size (bytes) | Duration | Full-band mean (dB) | Above 3 kHz mean (dB) | Treble share (dB) | Integrated LUFS | LRA (LU) | Role / tags |
|------|--------------|----------|---------------------|-----------------------|-------------------|-----------------|----------|-------------|
| 1 | 3,936,384 | 2:44 | -17.1 | -33.2 | -16.1 | -15.2 | 2.4 | bright (upbeat, bright) |
| 9 | 2,728,512 | 1:54 | -15.1 | -33.8 | **-18.7** | -13.8 | 4.4 | cinematic/calm (cinematic, calm) |
| 10 | 1,441,152 | 1:00 | -16.1 | -31.5 | -15.4 | -14.6 | 2.2 | alternate (upbeat, alternate) |
| 11 | 2,103,552 | 1:28 | -16.1 | -32.7 | -16.6 | -14.4 | 2.5 | alternate (upbeat, alternate) |
| 12 | 2,817,792 | 1:58 | -16.2 | -31.6 | -15.4 | -14.7 | 4.8 | default (upbeat, default) |

Among the three candidates (9, 10, 11), Vol. 9 is mellowest (-18.7 vs -16.6 and -15.4), the same result as at plan time; every number reproduced the plan's Interfaces table. Default = Vol. 12 and bright = Vol. 1 are by owner decision and speed/length, not measurement. Total music size 13,027,392 bytes (limit 15,000,000). All sha256 values match the plan table and are recorded in full in `ende-license.md`.

Format tags: empty for all five files (no ID3 metadata), so no personal data and no embedded notice to retain.

## Deviations from Plan

**1. [Rule 3 - Blocking] CC BY legal code fetched with curl, not WebFetch**
- **Found during:** Task 1 step 5(b)
- **Issue:** WebFetch is not available to this executor.
- **Fix:** Fetched https://creativecommons.org/licenses/by/4.0/legalcode.en with curl (public page, no personal data sent) and quoted s1(a) and s3(a)(1) from the downloaded text; the file is noted in ende-license.md.
- **Files modified:** .planning/research/ende-license.md
- **Commit:** 28ca431

Otherwise the plan executed as written.

## Verification

- ffprobe codec check: all five mp3. `cmp -s` against source: all five identical; folder holds exactly 5 files; total 13,027,392 bytes.
- sources.json jq contract check and bright-tag check: true.
- ende-license.md: 1 Verdict line, `/Users/` count 0; mentions Adapted Material and legalcode.
- audio.md names exactly five music paths, each present with one source record; zero `(upbeat|bright|cinematic).mp3` references under skills/; referenced reference files all exist; tones.md, gotchas.md, storyboard.md, SKILL.md unchanged.
- `scripts/leak-scan.sh`: clean. `claude plugin validate . --strict`: passed. `scripts/clean-install-test.sh`: OK.

## Known Stubs

None.

## Threat Flags

None. The ende.app license page was not read (Cloudflare challenge); recorded as residual risk for the Phase 6 browser check.

## Self-Check: PASSED

All eight files exist; commits 28ca431 and a806c03 are ancestors of HEAD.
