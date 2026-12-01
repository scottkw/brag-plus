---
phase: 01-plugin-skeleton-standalone-assets-spikes
plan: 05
subsystem: assets
tags: [audio, sfx, cc0, manifest, sha256, credits, ci]
requires: ["01-01", "01-02", "01-03"]
provides:
  - "25 CC0 Kenney sound effects bundled under skills/brag-plus/assets/sfx/ with a License.txt per pack"
  - "skills/brag-plus/scripts/build_assets_manifest.py: stdlib manifest builder with --check"
  - "skills/brag-plus/assets/manifest.json: sha256, bytes, license and source for all 30 audio files"
  - "leak-guard CI runs the manifest check and the builder tests on every push"
  - "CREDITS.md lists every bundled track and sound effect with its license"
affects: [01-07]
tech-stack:
  added: ["ruff==0.17.6 and mypy==2.4.1 (local, git-ignored project venv only)"]
  patterns: ["sources.json records merged into manifest.json by exact path or longest directory prefix", "manifest --check as a tamper gate in CI"]
key-files:
  created:
    - skills/brag-plus/scripts/build_assets_manifest.py
    - tests/test_build_assets_manifest.py
    - skills/brag-plus/assets/manifest.json
    - skills/brag-plus/assets/sfx/kenney-interface-sounds/ (17 .ogg + License.txt)
    - skills/brag-plus/assets/sfx/kenney-impact-sounds/ (8 .ogg + License.txt)
  modified:
    - skills/brag-plus/assets/sources.json
    - skills/brag-plus/references/audio.md
    - skills/brag-plus/references/tones.md
    - .github/workflows/leak-guard.yml
    - .gitignore
    - CREDITS.md
key-decisions:
  - "SFX sourced from /brag's bundled Kenney files (approved deviation: kenney.nl returns HTTP 403 to automation), copied byte-for-byte; no runtime read of /brag"
  - "sources.json SFX records carry an optional `note` key instead of archive_sha256; the builder passes `note` through to the manifest"
  - "Builder rejects symlinks, unknown extensions, unmatched or ambiguous records, kind/folder mismatch and non-allowlisted licenses"
requirements-completed: [PKG-04, PKG-05]
duration: ~35min
completed: 2026-11-29
status: complete
actuals:
  tokens: 15000
  tasks: 3
  commits: 3
plan_head_before: 25087f68bb8479d87a79f077a2655a1cd02aa5cf
plan_head_after: c8afae88cd1a5656d86de44c3612a5d7b9e96e45
---

# Phase 1 Plan 05: CC0 sound effects, asset manifest and credits Summary

25 CC0 Kenney sound effects (copied byte-for-byte from /brag's bundled files), a stdlib sha256 manifest builder with a tamper-detecting `--check` run in CI, and a CREDITS.md that lists all 30 bundled audio files with their licenses.

## Tasks

| Task | Name | Commit |
|------|------|--------|
| 1 | Bundle the Kenney CC0 sound effects and record provenance | 07df9ba |
| 2 | Manifest builder with --check, tests, manifest.json, CI step | b5e39c6 |
| 3 | CREDITS.md lists every bundled track and sound effect | c8afae8 |

`commits: 3` is measured with `git rev-list --count 25087f6..HEAD` at the time the code commits were done (this SUMMARY's own commit follows).

Total SFX size: 166405 bytes (25 files). The two zip sha256 values the plan asked for do not exist: no archive was downloaded (see deviation 1). The per-file sha256 values are in `skills/brag-plus/assets/manifest.json`.

## Deviations from Plan

### Approved deviation (from the orchestrator, per 01-CONTEXT.md "SFX sourcing")

**1. SFX copied from /brag instead of downloaded from kenney.nl**
- **Why:** kenney.nl returns HTTP 403 to all automated requests. It was not retried and the block was not bypassed.
- **What changed:** The files are byte-for-byte copies (`cmp` verified) of `$HOME/.claude/plugins/marketplaces/brag/skills/brag/assets/sfx/interface/` and `.../impact/`, which /brag documents as Kenney CC0. Source was read-only. No untrusted-archive handling was needed (no zip). All 25 pass ffprobe (vorbis audio stream, duration above 0).
- **License.txt:** the original Kenney License.txt files were unavailable. Each pack folder has a short License.txt stating CC0 1.0 by Kenney (kenney.nl), the legal-code URL https://creativecommons.org/publicdomain/zero/1.0/, and the provenance. It says plainly that the notice was written for brag-plus.
- **sources.json:** author "Kenney (www.kenney.nl)", license "CC0-1.0", `source_url` https://kenney.nl/assets/interface-sounds and .../impact-sounds. `archive_sha256` is omitted and a `note` key records the provenance. The plan's jq check that requires `archive_sha256` on both SFX records is therefore not satisfied by design. The 5 music records are unchanged.
- **Builder consequence:** `note` is not a required key; the builder copies any non-`match`, non-`archive_sha256` key into the manifest, so SFX manifest records carry `note`.

**SFX substitution table** (/brag's `interface/` folder has only 20 files, 9 of the plan's 17 interface names are absent; all 8 impact names exist). Substitutes were taken from the same pack so the layout stays 17 + 8. The two `bright` high-frequency files (glitch_004, switch_004) and the `high`-risk switch_001 were left out per /brag's sfx-analysis (prefer low and medium HF risk).

| Original name | Chosen file | Role / reason |
|---------------|-------------|---------------|
| confirmation_001 | drop_001 | Completed action; balanced, 0.11 s soft transient |
| confirmation_002 | drop_002 | Completed action; warm, 0.19 s |
| maximize_001 | drop_003 | Transition accent; warm, 0.19 s |
| open_001 | switch_006 | Transition accent / new screen; balanced, 0.61 s |
| question_001 | click_001 | Light accent; balanced, 0.1 s |
| scratch_001 | error_006 | Rough accent; warm, 0.5 s. A loose fit: there is no scratch-like file in the set, so it is listed under chaotic accent |
| select_001 | select_008 | Selection; same family, bright but 0.047 s |
| tick_001 | click_004 | Counter tick; 0.01 s, bright/medium HF risk. A repeated tick may be sharper than click_003; swap if it fatigues |
| toggle_001 | switch_005 | State change; balanced, 0.61 s |

Role mapping in `audio.md` and `tones.md` was updated to these names. Verified: every SFX name that appears under `skills/` or README.md is a bundled file, and every bundled SFX is named at least once in `skills/`.

### Auto-fixed Issues

**2. [Rule 3 - Blocking] Added `__pycache__/` to .gitignore**
- **Found during:** Task 2 (running the unittest suite)
- **Issue:** `python -I` still writes bytecode; `tests/__pycache__` and `skills/brag-plus/scripts/__pycache__` showed as untracked files in the shipped plugin.
- **Fix:** removed the generated folders and added `__pycache__/` to `.gitignore`.
- **Files modified:** `.gitignore`
- **Commit:** b5e39c6

**3. [Rule 3 - Blocking] tones.md edited to name only bundled SFX**
- tones.md (from 01-04) named five SFX absent from the bundled set (confirmation_001/002, tick_001, select_001, open_001). They were replaced using the table above, as the approved deviation required. Commit 07df9ba.

### Other notes

- Plan commit ledger file (`.git/worktrees/.../gsd-plan-head-before-01-05`) could not be written from this sandbox; the base is recorded from the worktree fork point 25087f6, which is the HEAD at the start of this plan.
- The test for "exact match beats prefix" needed a second file in the pack so the prefix record stays in use (an unused record is correctly an error). This was a test-design correction found on the first GREEN run, not a script change.

## Owner decisions applied (01-02 checkpoint, verbatim): "hyperframes approved, ruff approved, mypy approved"

Installed into the git-ignored project `venv/` (Python 3.15.2), wheel-only: `ruff==0.17.6`, `mypy==2.4.1` plus `typing_extensions==4.16.0 mypy_extensions==1.2.0 pathspec==1.1.1 librt==0.17.0 ast-serialize==0.13.1`. Nothing was installed globally and CI installs nothing.

## Verification results

- `venv/bin/python -I -m unittest discover -s tests -v`: 14 tests, OK
- `venv/bin/python -I skills/brag-plus/scripts/build_assets_manifest.py --check`: `manifest: OK (30 assets)`
- Tamper probe (one byte appended to click_002.ogg in a copy): `--check` exits 1 with `MISMATCH sfx/kenney-interface-sounds/click_002.ogg`
- `ruff check --select E,F,W,I,B,UP,ANN --target-version py310` and `ruff format --check`: pass on both files
- `mypy --strict`: `Success: no issues found in 2 source files`; no `type: ignore` in either file
- `.mypy_cache`, `.ruff_cache`, `venv/`: all git-ignored (`git ls-files -co --exclude-standard` prints nothing for them)
- manifest.json: schemaVersion 1, 30 assets (5 music, 25 sfx), all sha256 valid, licenses CC-BY-4.0 or CC0-1.0
- CREDITS.md path list equals the manifest path list exactly (30 = 30, diff clean); `bash scripts/leak-scan.sh`: clean
- leak-guard.yml parses as YAML; contains the venv, `--check` and `unittest discover -s tests` steps

## Known Stubs

None.

## Threat Flags

None. No new network endpoints or trust boundaries beyond the plan's threat model. T-01-20 (zip extraction) did not apply because no archive was handled; T-01-21 to T-01-23 are mitigated by the manifest check, tests and CREDITS coverage.

## Notes for 01-07

- The SFX provenance is "copied from /brag", not a direct Kenney download. A maintainer who later gets browser access to kenney.nl can restore real License.txt files and `archive_sha256` values without changing filenames.
- ende-license.md is referenced from CREDITS.md as `.planning/research/ende-license.md`.

## Self-Check: PASSED

- Files found: build_assets_manifest.py, test_build_assets_manifest.py, manifest.json, both License.txt, CREDITS.md, leak-guard.yml
- Commits 07df9ba, b5e39c6, c8afae8 are ancestors of HEAD
