---
phase: 02-first-narrated-video-mock-up-kokoro
plan: 02
subsystem: setup
tags: [preflight, installer, tool-registry, sha256, uv, pnpm, credits, askuserquestion]
requires:
  - phase: 02-first-narrated-video-mock-up-kokoro
    provides: hf.sh allowlist, DATA layout, kokoro-requirements.lock, maintainer data dir (plan 02-01)
provides:
  - tools.json single tool registry (14 tools, dependency order, pins and size labels)
  - preflight.sh read-only per-mode, per-voice TSV report
  - install.sh allowlisted one-tool installer with sha256-verified downloads
  - setup.md full stage-2 flow (per-tool confirmation, decline handling, plain-text fallback)
  - CREDITS.md runtime-tools section
  - tests/test_setup_scripts.py (27 stub-binary tests)
affects: [02-07, 03-voice-audition, 05-screenshot-and-vm-visuals]
tech-stack:
  added: []
  patterns: [registry-driven scripts with fixed per-method install commands, ok-beats-blocked status resolution, stub-binary tests on a PATH of stubs plus /usr/bin:/bin, bash 3.2 compatible scripts]
key-files:
  created:
    - skills/brag-plus/assets/tools.json
    - skills/brag-plus/scripts/preflight.sh
    - skills/brag-plus/scripts/install.sh
    - tests/test_setup_scripts.py
  modified:
    - skills/brag-plus/references/setup.md
    - CREDITS.md
key-decisions:
  - "A tool whose own probe passes is ok even when a requires id is not ok; blocked applies only to a tool that is itself not ok. A user who already has node without Homebrew is not told node is blocked."
  - "summary missing=N counts missing, wrong-version and unsupported rows, not blocked rows (a blocked row always has a counted cause)."
  - "hyperframes record carries a version field (0.9.104) read by both scripts, so the pin lives in one place."
  - "A failed or interrupted download deletes its .part file (plan T-02-11 and the trap rule); curl's -C - resumes only within its own --retry."
  - "kokoro-model and whisper-model require nothing, so a missing venv never hides them."
patterns-established:
  - "Scripts take absolute --data and --skill and an optional --registry so tests can swap in a tiny registry."
  - "Install methods are code; tools.json is data validated before use (formula regex, version regex, path and url checks, 64-hex sha256)."
requirements-completed: [SETUP-01, SETUP-02, SETUP-03, VOICE-01]
duration: ~1 h
completed: 2026-11-29
status: complete
actuals:
  tokens: 12500
  tasks: 3
  commits: 3
plan_head_before: 024b6649415018cab17721724d12b773689f52d7
plan_head_after: 6202820ee3672cdd041aa4e8a78970e6723abe81
---

# Phase 2 Plan 02: Tool registry, preflight and one-tool installer Summary

**A registry-driven setup stage: `preflight.sh` prints a read-only table for the chosen mode and voice, `install.sh` installs exactly one confirmed tool and verifies it (hash-locked Python 3.12 Kokoro venv, HyperFrames 0.9.104 with scripts off, sha256-checked model downloads), and `setup.md` asks per tool with sizes and carries on past declines.**

`commits` in the frontmatter counts the three task commits; the SUMMARY commit follows `plan_head_after`.

## What was built

- Task 1 (122c3ba): `tools.json` (14 records in the frozen order), `preflight.sh`, 12 preflight tests.
- Task 2 (1a075ad): `install.sh` and 15 install tests, plus the real install proof below.
- Task 3 (6202820): full `setup.md`, CREDITS.md runtime-tools section, one wording fix in `install.sh` (the leak scan flagged a phrase).

## Real install proof (fresh temp data dir, this host)

- `install.sh venv`: 1.04 s wall (uv cache warm). Result: CPython 3.12.16 venv with the 20 locked packages, installed `--require-hashes --only-binary :all:` with `UV_PYTHON_DOWNLOADS=never`; `python3` on this host is 3.15.2.
- `install.sh hyperframes`: 2.14 s wall (pnpm store warm), +74 packages, `hyperframes 0.9.104`, `--ignore-scripts`.
- `preflight.sh --only venv,hyperframes` on that dir: both ok, `summary missing=0`. The plan's own automated command passed a second time on a second fresh dir. Both temp dirs deleted.
- Cold-cache timings were not measured; the figures above reflect warm uv and pnpm caches only.

Pinned model URLs, HEAD requests following redirects, final Content-Length, nothing downloaded:

| File | Pinned size_bytes | Observed length |
|------|-------------------|-----------------|
| kokoro-v1.0.onnx | 325,532,387 | 325,532,387 |
| voices-v1.0.bin | 28,214,398 | 28,214,398 |
| ggml-small.en.bin (revision 5359861c...) | 487,614,201 | 487,614,201 |

## Runtime tool licenses (read 2026-11-29; written into CREDITS.md)

| Tool | License | Source read |
|------|---------|-------------|
| HyperFrames 0.9.104 | Apache-2.0 | npm metadata and installed `package.json` |
| GSAP 3.14.2 | GreenSock "Standard 'no charge' license" | npm metadata; header of the copy inside the HyperFrames package |
| kokoro-onnx 0.6.1 | MIT | installed wheel metadata and its LICENSE file; README License section |
| Kokoro-82M weights | Apache-2.0 | Hugging Face model card metadata; kokoro-onnx README |
| whisper.cpp | MIT | Homebrew formula; repository LICENSE |
| ggml-small.en | MIT (repository metadata); original Whisper weights not separately verified | Hugging Face repository metadata for ggerganov/whisper.cpp |
| ffmpeg | GPL-3.0-or-later per the Homebrew formula; per-build license not verified | Homebrew formula |
| cwebp (libwebp) | BSD-3-Clause | Homebrew formula |
| uv | Apache-2.0 OR MIT | Homebrew formula |
| Node.js | MIT | Homebrew formula |
| pnpm | MIT | Homebrew formula; repository LICENSE |

Licenses of the other 18 locked Python packages were not checked; CREDITS.md says so. No commercial-use claim is made.

## Verification results

- `unittest` (discover, all of `tests/`): 54 tests OK (27 new). ruff (E,F,W,I,B,UP,ANN, py310), ruff format --check and `mypy --strict` clean on tests and scripts; shellcheck clean on every `.sh`.
- Shared maintainer data dir: `preflight.sh --mode mockup --voice kokoro` prints 14 rows all ok, `summary missing=0`; a before/after listing of that dir (outside `node_modules`) was identical.
- `fixture-pipeline-test.sh` ends `fixture-pipeline: OK`; `build_assets_manifest.py --check` OK (30 assets); leak scan clean; `claude plugin validate . --strict` passed.
- Acceptance greps: `--require-hashes` 1, `--ignore-scripts` 1, `UV_PYTHON_DOWNLOADS=never` 2, `sudo` 0, `free for commercial use` 0, the /brag MIT notice count 1.
- The tests also run under macOS `/bin/bash` 3.2 (the PATH they give the scripts is stubs plus `/usr/bin:/bin`).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Plan's unittest command cannot import the module**
- **Found during:** Task 1 verification
- **Issue:** `python -I -m unittest tests.test_setup_scripts` fails with `No module named 'tests'`; `-I` drops the current directory from `sys.path`, and `tests/` has no `__init__.py`.
- **Fix:** ran `venv/bin/python -m unittest tests.test_setup_scripts` (no `-I`) and `venv/bin/python -m unittest discover -s tests`. No file change. Later plans copying the plan's command line will hit the same error.

**2. [Rule 1 - Bug] preflight was not read-only against real HyperFrames**
- **Found during:** Task 1, run against the shared data dir
- **Issue:** `hyperframes --version` and `browser path` run through node, which wrote a compile-cache file under `hf-cache/node-compile-cache/` each time. The stub tests could not catch this.
- **Fix:** preflight's `hf` helper sets `NODE_DISABLE_COMPILE_CACHE=1`. A before/after listing of the real data dir is now identical.
- **Files modified:** `skills/brag-plus/scripts/preflight.sh`
- **Commit:** 122c3ba

### Additions inside the frozen contracts (optional, no meaning changed)

- The venv probe is `python -I -B -c ...`; `-B` stops the import check writing `.pyc` files into the data dir.
- `tools.json` hyperframes record has an extra `version` key.
- `install.sh` skips a download whose file already exists with the right sha256 (no repeat download), validates registry file paths (no `..`, no leading `/`, safe characters) and requires `https://` URLs, and passes `--proto =https` to curl.
- Formula regex is `^[a-z0-9@][a-z0-9@+._-]*$` (no leading dash, so a formula cannot read as a brew option).
- Requires graph chosen: homebrew requires platform; node, pnpm, ffmpeg, webp, uv, whisper-cpp require homebrew; python312 requires uv; venv requires uv and python312; hyperframes requires node and pnpm; chrome requires hyperframes; the two model downloads require nothing.

### Not done, deliberately

- No live AskUserQuestion check. The plan's own interfaces and RESEARCH defer live behaviour (batching limits, empty answers) to the 02-07 owner check; setup.md follows the CONTEXT limits and has the plain-text fallback.
- Size labels for the Homebrew and uv items ("about 60 MB", "about 300 MB with dependencies", and so on) are estimates (RESEARCH A1), not measurements.

## Issues and notes for the owner and later plans

- **`SKILL.md` stage-2 row is stale** (not in this plan's files): it still says "nothing; read-only checks, stop before stage 3 if a tool is missing". Stage 2 now installs per tool after confirmation. 02-07's final pass should reword that row and the stage list item 2.
- On a Mac without Homebrew, `homebrew` is reported missing and counted in `missing=N` even if every other tool is present by other means. It is flagged because setup.md shows the install page, but `missing=0` will not hold on such a machine.
- ffmpeg's license is shown as the Homebrew formula states it (GPL-3.0-or-later); the license that applies to the build the user ends up with depends on its configuration.
- `uv python install 3.12` and Homebrew installs write outside the data dir by design (uv's managed Python store, Homebrew prefix); the Python environment, HyperFrames and the model files stay under the data dir. pnpm and uv caches also live in their default locations.
- A download interrupted with SIGKILL leaves a `.part` that the next run resumes with `curl -C -`; any other failure deletes it.

## Known Stubs

None.

## Threat Flags

None beyond the plan's threat model. T-02-07: install commands are fixed per method, formula and version validated, unknown and malformed ids exit 2 (tested), no `sudo` in the script. T-02-08: https only, sha256 before the rename, `.part` deleted on mismatch (tested), URL lengths re-checked above. T-02-09: one id per call (tested), no install-everything option in setup.md. T-02-10: no `/usr/bin/python3` anywhere (tested by text check), Homebrew never auto-installed (exit 3). T-02-11: sizes shown before asking, partial files removed. T-02-SC: no new package; same pins as 02-01, installed into temp dirs only.

## Self-Check: PASSED

- Files exist: `tools.json`, `preflight.sh`, `install.sh`, `setup.md`, `CREDITS.md`, `tests/test_setup_scripts.py` all present.
- Commits exist: 122c3ba, 1a075ad, 6202820 are ancestors of HEAD.
