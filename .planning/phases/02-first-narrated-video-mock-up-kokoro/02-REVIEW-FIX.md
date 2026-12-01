---
phase: 02-first-narrated-video-mock-up-kokoro
fixed_at: 2026-11-29T00:00:00Z
review_path: .planning/phases/02-first-narrated-video-mock-up-kokoro/02-REVIEW.md
iteration: 1
findings_in_scope: 7
fixed: 7
skipped: 0
status: all_fixed
---

# Phase 2: Code Review Fix Report

**Fixed at:** 2026-11-29
**Source review:** .planning/phases/02-first-narrated-video-mock-up-kokoro/02-REVIEW.md
**Iteration:** 1

**Summary:**
- Findings in scope: 7 (CR-01, CR-02, WR-01 to WR-05)
- Fixed: 7
- Skipped: 0
- Also fixed on request: IN-02 (both parts), and the `ValueError` catch from IN-03 inside CR-01
- Not touched: IN-01 (necessity finding, out of scope for `critical_warning`)

Fixes were applied in the main checkout (no worktree), one commit per finding, in severity order. Verification ran in the main checkout. The logic-heavy fixes below are marked `fixed: requires human verification` because tier-1 and tier-2 checks do not prove the conditions are right; each has regression tests that reproduce the reviewer's exploit.

## Fixed Issues

### CR-01: Review gate and encode gate are not bound to the file that ships

**Status:** fixed: requires human verification
**Files modified:** `skills/brag-plus/scripts/review.py`, `skills/brag-plus/scripts/deliver.py`, `skills/brag-plus/scripts/encode.py`, `skills/brag-plus/references/review.md`, `skills/brag-plus/references/deliver.md`, `scripts/fixture-pipeline-test.sh`, `tests/test_review.py`, `tests/test_deliver.py`
**Commits:** 41961f9, 8178806 (follow-up: `tests/test_encode.py` frozen-schema test)
**Applied fix:**
- `review.py gate` requires `encode/encode.json` and its `sha256` equal to `web.mp4`. It recomputes `required.txt` through the same function `frames` uses (`required_names`) and refuses a different list. It enforces `review.txt` newer than `required.txt` and `blank.json`, refuses a `timing.json` newer than the encode, and requires a `blank_ack: <image>` line for every frame `blank.json` flags.
- `deliver.py` re-runs `encode.py verify` on the MP4 it ships, checks both posters against `poster_webp_sha256` and `poster_jpg_sha256` (two additive keys now in `encode.json`), refuses a `captions.vtt` older than `timing.json`, and scans the caption text with `cues.leaks`. Every refusal happens before anything is written.
- Regression tests: shortened `required.txt`, missing `encode.json`, swapped `web.mp4`, `required.txt` touched after `review.txt`, stale `timing.json`, partial or missing `blank.json`, unacknowledged blank frame, a garbage MP4 refused by the real `encode.py verify`, swapped poster, stale VTT, URL in the VTT.
- The fixture harness stand-in now writes `blank_ack` lines for flagged frames (the Tidy fixture flags one transition frame), and the full fixture pipeline passes with the stronger delivery.
- `encode.json` gained two keys. The frozen-schema test in `tests/test_encode.py` was updated to list them (additive, as 02-04 treated such additions).
- Also caught `ValueError` in `review.py main` (the IN-03 case), because the new `frames` self-check raises it.

**Residual limit:** `blank.json` and the review images are trusted as written (the gate checks `blank.json` lists exactly the required frames and is not older than the encode, but does not re-measure the PNGs). Replacing the PNGs by hand is still possible and is the same trust the `viewed:` lines have always carried.

### CR-02: Documented shell commands break on an apostrophe and allow injection from repo-derived text

**Status:** fixed
**Files modified:** `skills/brag-plus/scripts/manifest.py`, `skills/brag-plus/scripts/fetch_site.py`, `skills/brag-plus/references/planning.md`, `skills/brag-plus/SKILL.md`, `scripts/fixture-pipeline-test.sh`, `tests/test_manifest.py`, `tests/test_fetch_site.py`
**Commit:** 0df683a
**Applied fix:**
- `manifest.py init --root R --answers-file F` reads the interview object from a file, validates it, makes the run folder from its topic, records the answers, then deletes the file (`run.json` is the only file allowed to hold the site address). `interview --run R --answers-file F` re-records later. `--topic` and `--json` are removed, so the topic and tone words can no longer ride on a shell line.
- `fetch_site.py --run RUN` reads `site_url` from `run.json` and writes `RUN/site.txt`, so the site address is not typed on a command line either. `--url/--out` remain for the tests.
- `planning.md` and `SKILL.md` tell the agent to write the object with the Write tool and keep user and repo text off command lines. The pre-approved patterns in `allowed-tools` are unchanged (no bare `Bash`, no new tool added): the arguments are now paths and fixed words only. The Write tool is not newly pre-approved; it was never pre-approved for the other run files either.
- Tests include a topic containing `'`, `$(...)`, a backtick and a double quote surviving to `run.json`, file consumed on success and kept on failure, no folder created for bad answers, and the old flags exiting 2.

### WR-01: Pre-approved `hf.sh` sidesteps the per-tool install confirmation

**Status:** fixed
**Files modified:** `skills/brag-plus/scripts/hf.sh`, `skills/brag-plus/scripts/install.sh`, `skills/brag-plus/references/compose.md`, `skills/brag-plus/references/setup.md`, `tests/test_hf.py` (new)
**Commit:** f8a3a8e
**Applied fix:** `hf.sh` refuses `tts` and every `browser` subcommand except `path` unless `BRAG_PLUS_INSTALLING=1`, which only `install.sh` sets for its confirmed `chrome` step. `transcribe` always gets `--no-runtime-install` appended when absent. The prose in `setup.md` and `compose.md` now describes the enforced behaviour. `tests/test_hf.py` runs the real script against a stub binary.

**Residual limit:** an `export BRAG_PLUS_INSTALLING=1 && ...` command is not matched by the `bash .../hf.sh *` pre-approval, so it still prompts the user; the variable is a guard against the pre-approved form, not a security boundary against a user who approves such a command.

### WR-02: Deliver credits come from CLI flags, not from what was composed

**Status:** fixed: requires human verification
**Files modified:** `skills/brag-plus/scripts/deliver.py`, `skills/brag-plus/references/deliver.md`, `tests/test_deliver.py`
**Commit:** 5613c1b
**Applied fix:** instead of a new `credits-source.json`, `deliver.py` reads the audio clips `comp/index.html` plays (`src="assets/music/..."` and `assets/sfx/...`), builds the credit from those manifest records (kind checked), and uses `--music`, `--no-music` and `--sfx` only as a cross-check. A disagreement (the bed delivered with `--no-music`, another track, a missing or extra sound effect, a missing `comp/index.html`) refuses before writing, naming both sides. The `music` field in the delivery JSON also comes from the composition.

### WR-03: Scene IDs are never validated

**Status:** fixed
**Files modified:** `skills/brag-plus/scripts/cues.py`, `skills/brag-plus/scripts/timing.py`, `skills/brag-plus/scripts/scaffold.py`, `skills/brag-plus/references/storyboard.md`, `tests/test_cues.py`, `tests/test_timing.py`, `tests/test_scaffold.py`
**Commit:** 4a37b16
**Applied fix:** scene IDs must match `[A-Za-z0-9][A-Za-z0-9_-]{0,31}` in `cues.py` (the reviewer's pattern was narrower than the `C2-S1` series form the storyboard reference documents, so a looser one was used), and IDs that differ only in case count as repeats (compositions are named from the lowercased ID). `timing.place_cues` and `scaffold.build` re-check the ID and the `scene-<id>` composition name before use. A scene table with no `Start - End` column now raises a clean `ValueError` (exit 1 with a message) instead of `StopIteration`. Tests reproduce the reviewer's `../../x/S 1" onload="` ID at all three layers and the missing-column traceback.

### WR-04: No-URL rule has gaps, and nothing scans compositions or the final VTT

**Status:** fixed: requires human verification
**Files modified:** `skills/brag-plus/scripts/cues.py`, `skills/brag-plus/scripts/scaffold.py`, `skills/brag-plus/references/review.md`, `skills/brag-plus/references/storyboard.md`, `tests/test_cues.py`, `tests/test_scaffold.py`, `tests/test_deliver.py`
**Commit:** ea5435d
**Applied fix:** `cues.leaks` normalizes NFKC, maps the ideographic full stop to `.`, drops zero-width and other format characters, and adds IPv4, `host:port` (host starting with a letter, so `10:30` is not flagged) and `localhost`. `scaffold.py` refuses a composition whose visible text (text nodes plus `alt`, `title`, `placeholder`, `aria-label`, `value`; script and style skipped; `<template>` included) holds a leak, before writing `index.html`. `deliver.py` scans the VTT text with the same function (added under CR-01).

**Residual limits:** an address split across inline elements is not seen (marked with a `shortcut:` comment); text drawn in an image or built by script is only caught by the manual frame review. Names such as `report.pdf` or `Next.js` are flagged like any domain, in compositions as well as narration (the review accepted this trade-off).

### WR-05: `fetch_site.py` reports a normal page as "blocked" when its raw HTML head mentions captcha

**Status:** fixed
**Files modified:** `skills/brag-plus/scripts/fetch_site.py`, `tests/test_fetch_site.py`
**Commit:** 7dcdcfb
**Applied fix:** `blocked()` now receives the extracted visible text. `just a moment` and `attention required` count in its first 4000 characters; `captcha` counts only on a near-empty page (1000 characters or fewer). Status codes and `cf-mitigated` are unchanged. A page with a recaptcha script in its head is fetched; challenge pages and a short "complete the CAPTCHA" page still exit 3; a long page that mentions CAPTCHA is fetched.

### IN-02 (requested): `install.sh` prerequisite check fails open, venv deleted before success

**Status:** fixed
**Files modified:** `skills/brag-plus/scripts/install.sh`, `tests/test_setup_scripts.py`
**Commit:** b945054
**Applied fix:** `out=$(preflight "$REQUIRES") || fail "prerequisite check failed ..."` before `first_not_ok`, so an unknown required id stops the install. The venv branch moves the old environment to `venv.old` and the exit trap restores it on any failure or interrupt; it is deleted only after verification passes. (Installing into `venv.new` and renaming was rejected because venv entry-point shebangs bake in the path.) The unpinned HyperFrames transitive dependencies note in IN-02 is not addressed.

## Skipped Issues

None.

## Out of scope, left as is

- **IN-01** (`tts` allowlist has no caller, necessity finding): out of scope for `critical_warning`. WR-01 already refuses `tts` outside `install.sh`, so the allowlist entry is now inert; removing it is still the human's call.
- **IN-03**: only the `ValueError` catch in `review.py main` was applied (it was needed by CR-01's new `frames` self-check).

## Verification

Run in the main checkout (not a worktree), after the last fix commit:

- `venv/bin/python -I -m unittest discover -s tests`: 261 tests OK (210 before this pass).
- `ruff check` (E,F,W,I,B,UP,ANN, py310) and `ruff format --check` on `skills`, `scripts` and `tests`: clean.
- `mypy --strict skills tests`: no issues in 23 files.
- `shellcheck` on `skills/brag-plus/scripts/*.sh` and `scripts/*.sh`: clean.
- `claude plugin validate . --strict`: passed.
- `bash scripts/leak-scan.sh`: clean. `build_assets_manifest.py --check`: OK (30 assets). Tracked JSON files: valid.
- `bash scripts/fixture-pipeline-test.sh`: OK, end to end through render, encode, review frames, the new delivery checks, revision naming and the four gate refusals.
- `scripts/e2e-live-test.sh` was not run (instructed). Its prompt does not use the changed `manifest.py` flags, but a live run would exercise the new `init --answers-file` instructions in `planning.md`; that path is covered only by unit tests and the fixture harness so far.

---

_Fixed: 2026-11-29_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 1_
