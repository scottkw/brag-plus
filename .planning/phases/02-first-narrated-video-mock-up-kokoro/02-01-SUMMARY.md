---
phase: 02-first-narrated-video-mock-up-kokoro
plan: 01
subsystem: pipeline
tags: [kokoro, hyperframes, ffmpeg, loudnorm, webvtt, review-gate, tracer]
requires:
  - phase: 01-plugin-skeleton-standalone-assets-spikes
    provides: bundled music and SFX manifest, leak scan, clean-install test, maintainer venv gates
provides:
  - frozen stage-script CLIs and file schemas (cues, synth, timing, scaffold, encode, review, deliver)
  - hf.sh wrapper for the pinned HyperFrames binary
  - hash-locked Kokoro requirements lock (20 packages)
  - maintainer data dir with Python 3.12 venv, HyperFrames 0.9.104 and three model files
  - fixture-pipeline-test.sh end-to-end harness and Tidy fixture
  - SKILL.md routed through voice, compose, render, review and delivery
affects: [02-02, 02-03, 02-04, 02-05, 02-06, 02-07]
tech-stack:
  added: [kokoro-onnx 0.6.1 (locked closure), hyperframes 0.9.104, GSAP 3.14.2 (copied from the HyperFrames package, not bundled)]
  patterns: [scripts run under python -I and never import each other, stdlib-only py310, absolute path arguments, atomic JSON writes, review gate bound to the encode sha256]
key-files:
  created:
    - mypy.ini
    - scripts/fixture-pipeline-test.sh
    - skills/brag-plus/assets/kokoro-requirements.lock
    - skills/brag-plus/assets/composition/index.skeleton.html
    - skills/brag-plus/assets/embed.template.html
    - skills/brag-plus/scripts/hf.sh
    - skills/brag-plus/scripts/cues.py
    - skills/brag-plus/scripts/synth.py
    - skills/brag-plus/scripts/timing.py
    - skills/brag-plus/scripts/scaffold.py
    - skills/brag-plus/scripts/encode.py
    - skills/brag-plus/scripts/review.py
    - skills/brag-plus/scripts/deliver.py
    - tests/fixtures/tidy-run/ (facts.md, storyboard.md, sfx.json, comp/compositions/{intro,scene-s1,scene-s2}.html)
    - skills/brag-plus/references/{setup,voice,compose,review,deliver}.md
  modified:
    - skills/brag-plus/SKILL.md
    - skills/brag-plus/references/planning.md
    - skills/brag-plus/references/storyboard.md
key-decisions:
  - "Frozen CLIs and schemas from the plan interfaces were implemented exactly; the only additions are optional (see Deviations)."
  - "Lane bed-up point is placed at min(intro, first duck ramp start - 0.05) so lane times stay strictly increasing when cue 1 starts inside the 2.5 s intro window."
  - "Review frames also include t=0 and an intro midpoint, not only the contract's cue, scene-midpoint and poster frames, so the title-at-frame-0 rule is reviewed."
  - "Loudness corrective re-encode (RESEARCH Pitfall 6) is not in the tracer; a missed window fails with the measured numbers. It is 02-06 work."
patterns-established:
  - "One script per stage, one function each; helpers (abs path types, write_json, sha256) are duplicated per script because -I forbids imports."
  - "Harness-only review.txt stand-in lives in scripts/, says in its own first line that it is not a review."
requirements-completed: [VOICE-01, VOICE-05, VOICE-06, VOICE-07, MOCK-01, DELIV-01, DELIV-02, DELIV-03, DELIV-04, DELIV-08, SETUP-03, PKG-02]
duration: ~1 h 10 min
completed: 2026-11-29
status: complete
actuals:
  tokens: 23700
  tasks: 2
  commits: 2
plan_head_before: 637f00d5b98d4c5985ec37165eea43c06e3a25fb
plan_head_after: 32588d0ca1d06d6c0618a0a4c7cfc061f3f0343b
---

# Phase 2 Plan 01: Pipeline tracer Summary

**One command turns the fictional Tidy storyboard into a Kokoro-narrated, HyperFrames-rendered, loudness-normalized, metadata-stripped MP4 with WebP and JPEG posters, WebVTT captions and an embed snippet, behind a review gate bound to the exact encode; `/brag-plus` now routes to that pipeline.**

`commits` in the frontmatter counts the two task commits; the SUMMARY commit follows `plan_head_after`.

## What was built

- Task 1 (commit 7dd28c9): maintainer data dir, hash lock, `mypy.ini`, `hf.sh`, seven stage scripts, composition skeleton, embed template, Tidy fixture, harness.
- Task 2 (commit 32588d0): SKILL.md resolved-paths block and eight-row stage table, five thin stage references, planning-only wording removed.

## Maintainer data dir

DATA = `$HOME/.claude/plugins/data/brag-plus-inline` (BRAG_PLUS_DATA unset). Layout: `venv/` (149 MB), `hf/` (110 MB), `hf-cache/` (1.0 GB including HyperFrames fonts and caches).

- venv: `uv venv --python 3.12` with `UV_PYTHON_DOWNLOADS=never`, CPython 3.12.16 (Homebrew interpreter), while `python3` on this host is 3.15.2. `DATA/venv/bin/python -I -c 'import sys,kokoro_onnx,soundfile; assert sys.version_info[:2] == (3, 12)'` exits 0. Installed with `--require-hashes --only-binary :all:`.
- Lock: `uv pip compile ... --python-version 3.12 --python-platform aarch64-apple-darwin --generate-hashes --only-binary :all:` resolved exactly the approved 20 packages (the plan's exact-pin-set check passes; no drift): attrs 26.1.0, cffi 2.1.1, cloudpickle 3.1.3, coloredlogs 15.0.1, dlinfo 2.0.0, espeakng-loader 0.2.4, flatbuffers 25.12.19, humanfriendly 10.0, joblib 1.6.0, kokoro-onnx 0.6.1, mpmath 1.3.0, numpy 2.5.5, onnxruntime 1.23.2, packaging 26.4, phonemizer 3.6.0, protobuf 7.36.2, pycparser 3.12, soundfile 0.14.0, sympy 1.14.0, typing-extensions 4.16.0. 238 hash lines. The header records no local path (it names `kokoro.in` and `kokoro.lock` only). Lock file sha256 `ae1c7c1f38b14c07b4418c8c9ce8194d7a51c3c464dd703307c2a3b71b683340`.
- HyperFrames: hand-written `DATA/hf/package.json` (`brag-plus-hyperframes`, private), `pnpm --dir DATA/hf add hyperframes@0.9.104 --ignore-scripts`; `hyperframes --version` prints `0.9.104` (and via `hf.sh`).
- Model files, all three placed by copying the copy already in HyperFrames' default cache after verifying its sha256 equals the pin (no download was needed):
  - `hf-cache/tts/models/kokoro-v1.0.onnx`, 325,532,387 B, sha256 `7d5df8ecf7d4b1878015a32686053fd0eebe2bc377234608764cc0ef3636a6c5`
  - `hf-cache/tts/voices/voices-v1.0.bin`, 28,214,398 B, sha256 `bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d`
  - `hf-cache/whisper/models/ggml-small.en.bin`, 487,614,201 B, sha256 `c6138d6d58ecc8322097e0f987c32f1be8bb0a18532a3f88f734d1bbf9c41e5d` (its 102-byte `.verified` marker was copied too)
  Hashes re-checked after copy.

## Measured results (fixture run)

- Voice: C1 3.217 s, C2 3.070 s (after atempo 1.07). Word timings: 10 and 11 words.
- Placement: C1 starts 2.65, C2 starts 7.30 (target 7.0 + 0.3), video_end 12.37. Scenes: S1 [2.35, 7.0), S2 [7.0, 12.37); intro host spans [0, 2.35).
- Drift report: video_end minus requested 12.0 = +0.37 s; per scene S1 target 2.5 vs actual 2.35, S2 target 7.0 vs actual 7.0. Nothing retimed.
- Lane: 11 points, bed 0.30 reached at 2.35, ducked to 0.10 over each cue, recovers 6.117 to 7.05 (gap 1.43 s > 1.0), stays ducked after the last cue, fade 10.87 to 12.37.
- `hf.sh check --json`: ok true, 0 lint errors, 0 warnings, browserSkipped false.
- Render (`--quality delivery`, 30 fps): 18 to 45 s across runs (first run included font fetch).
- Delivered MP4: 558,049 bytes, 12.4 s, one h264 High yuv420p and one AAC 48 kHz stream, moov before mdat, integrated loudness -16.5 LUFS, true peak -2.9 dBTP, tags only from the allow-list, none of x264, Lavf, Lavc, libx264, hyperframes anywhere in the MP4 or either poster.
- Posters: WebP 17,798 bytes (limit 150,000), JPEG 42,939 bytes.
- Captions: two cues, text verbatim, wrapped to two lines of at most 42 characters.
- Embed: exactly one `<track default kind="captions" srclang="en" label="English">`, no autoplay, credit = music `attribution` verbatim (HTML-escaped) plus the Kenney interface-sounds attribution.

## Frames viewed (every PNG in review/frames/ and the contact sheet, final run)

- `f0000000-first.png` (t 0): "Tidy" wordmark and tagline fully visible at frame 0, blue accent bar under the tagline just starting to grow.
- `f0001175-intro.png` (t 1.175): wordmark settled, tagline, accent bar at full width.
- `f0003050-cue-C1.png` (t 3.05): Today card with the first task fully in and the second task fading in.
- `f0004675-scene-S1.png` (t 4.675): Today card, all three tasks visible.
- `f0007700-cue-C2.png` (t 7.7): Today list with a gap where the dragged card belongs, the blue "Plan the weekly review" card tilted and flying in from the top right.
- `f0008500-poster.png` (t 8.5): the dragged card mid-slide over the list (poster time chosen by the plan; a settled frame such as 11 s would make a calmer thumbnail).
- `f0009685-scene-S2.png` (t 9.685): card settled in the list, green "Synced to your other devices" chip, "Drag. Done." caption below.
- `sheet.png` (2 fps, 25 tiles): intro for the first five tiles, S1 build-up, S2 drag and settle; nothing blank.
Nothing blank, no dialogs, no URLs or personal data. An earlier run showed the accent bar crossing the wordmark and S1 tasks arriving after the cue began; both were fixed in the fixture and re-viewed.

## Gate proof

The harness proves `deliver.py` exits non-zero and leaves `deliver/` byte-identical for each of: verdict FAIL, an `encode_sha256` naming another encode, a review older than the encode (web.mp4 touched), and a missing review.txt. It also proves a second delivery becomes `tidy-demo.r2` without touching `tidy-demo.*`.

## Verification results

- `bash scripts/fixture-pipeline-test.sh` last stdout line `fixture-pipeline: OK` (the plan's automated command, run to completion).
- ruff check (E,F,W,I,B,UP,ANN, py310) clean, ruff format --check clean, `mypy --strict` clean on all scripts and tests with `mypy.ini`, `unittest` 27 tests OK, shellcheck clean on `hf.sh` and the harness.
- `build_assets_manifest.py --check` OK (30 assets), `claude plugin validate . --strict` passed, `bash scripts/leak-scan.sh` clean, `bash scripts/clean-install-test.sh --live` printed `clean-install: OK` and `live: OK`.
- Acceptance greps: pin set exact, `HYPERFRAMES_NO_TELEMETRY=1` present, `shell=True` count 0, no media files tracked or untracked-not-ignored, SKILL.md is 71 lines, `Resolved paths for this run` present, `rendering, voice-over` count 0, `not in this version yet` count 0, `Nothing here renders` count 0.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Harness revision check matched the wrong files**
- Found during: first harness run
- Issue: `tidy-demo.*` also matched the `tidy-demo.r2.*` files after the second delivery, so the "second delivery did not touch tidy-demo" assertion compared different sets.
- Fix: compare an explicit list of the six `tidy-demo` files.
- Files modified: `scripts/fixture-pipeline-test.sh`

**2. [Rule 1 - Bug] Delivered JSON files were mode 0600**
- Found during: first harness run
- Issue: `write_json` uses `mkstemp`, which creates owner-only files, so `<base>.json` and the other schema files were unreadable to others.
- Fix: chmod 0644 before the atomic replace in every script's `write_json`.
- Files modified: cues, synth, timing, encode, review, deliver

**3. [Rule 2 - Missing critical] `transcribe` progress noise and failure handling**
- Found during: first harness run
- Issue: whisper progress JSON flooded stderr, and a failing transcribe would raise a bare traceback.
- Fix: capture output, print stderr and exit 1 only on failure.
- Files modified: `skills/brag-plus/scripts/timing.py`

### Additions inside the frozen contracts (optional, no meaning changed)

- `timing.py transcribe` also passes `--engine whisper` so the locked small.en choice cannot silently become Parakeet if a user installs it.
- `review.py frames` adds frames at t 0 and the intro midpoint.
- `encode.py` also byte-scans both posters for the forbidden strings.
- Harness gate check also requires `.browserSkipped == false`, and refuses on three extra stale or unbound review cases.
- `jq` added to the setup.md tools list because compose.md gates with it.
- Fixture composition tweaks after viewing (accent bar position, earlier task arrival in S1).

### Not done, deliberately

- No new unit tests. The plan lists none for this tracer and 02-04, 02-05 and 02-06 each own their script's tests; adding test files here would collide with those plans. The harness is this plan's end-to-end test. Coverage of the new scripts by unit tests is therefore 0 until wave 2.
- No loudness corrective re-encode (02-06).

## Auth gates

None.

## Issues and notes for the owner and later plans

- `.claude-plugin/plugin.json` and `marketplace.json` descriptions still say "Rendering, voice-over and delivery arrive in later versions." They were outside this plan's file list; 02-07's final pass or README work should update them.
- The credit line in the embed snippet is the manifest `attribution` verbatim, which includes URLs (the music author's site and the license page). The owner's no-URL rule is applied to narration, captions and on-screen text; the CC BY credit text is required verbatim by `audio.md`, so it was left unchanged. Flag if the owner wants it shortened.
- The harness poster time (8.5 s, from the plan) lands mid-motion; a settled time would make a better thumbnail.
- Render hygiene: HyperFrames creates `.hyperframes/` inside the composition dir; harness runs in a temp dir so nothing lands in the checkout.
- Whisper warm-up on the first transcribe call was fast here because the model was already cached.

## Known Stubs

None. The hand-written fixture compositions are intentional test inputs, not stubs.

## Threat Flags

None beyond the plan's threat model. `hf.sh` allowlists subcommands and sets the telemetry and update-check variables (T-02-01); no shell strings anywhere (T-02-02); metadata verifier on the delivered MP4 and byte scans of both posters (T-02-03); sha256 pins checked before placing models and before copying GSAP (T-02-04); neutral fixture, clean lock header, leak scan clean (T-02-05); harness stand-in says it is not a review (T-02-06); owner-approved lock installed wheels-only with hashes, HyperFrames with `--ignore-scripts`, data dir only (T-02-SC).

## Self-Check: PASSED

- Files exist: all 27 planned paths present (checked by the commit's file list), SUMMARY written.
- Commits exist: 7dd28c9 and 32588d0 are ancestors of HEAD.
