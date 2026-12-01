---
phase: 04-screenshot-mode-and-privacy-gate
plan: 04
subsystem: macos-capture-and-screenshot-setup
tags: [screencapture, jxa, coregraphics, playwright, tools-registry, privacy-scan]
requires:
  - phase: 04-screenshot-mode-and-privacy-gate
    provides: "04-01 frame_scan.py scan and leaks.json; 04-02 shots.py (record_shot, compose, mask), capture_web.cjs, shots-pipeline-test.sh"
provides:
  - "windows.js (on-screen window list with the script's own pid)"
  - "capture_mac.py apps and shot (window-id-only screencapture, size and blank checks, record_shot source mac)"
  - "tests/fixtures/capture-window.js (test window)"
  - "tools.json rows playwright, playwright-browser, screen-recording; install methods playwright, playwright-browser, grant; comma-list --mode"
  - "shots-pipeline-test.sh: web delivery in 16:9 and 9:16, mask-and-rebuild flow, --mac leg"
  - "macOS app section of references/screenshots.md"
affects: [04-05]
tech-stack:
  added: []
  patterns:
    - "window list read through JXA + CoreGraphics; titles used in memory only"
    - "grant detection: another process's window title is readable only when Screen Recording is granted"
    - "install branches copy the hyperframes pattern: regex-guarded exact pin, scripts off, hand-written package.json"
key-files:
  created:
    - skills/brag-plus/scripts/windows.js
    - skills/brag-plus/scripts/capture_mac.py
    - tests/fixtures/capture-window.js
    - tests/test_capture_mac.py
  modified:
    - scripts/shots-pipeline-test.sh
    - skills/brag-plus/references/screenshots.md
    - skills/brag-plus/assets/tools.json
    - skills/brag-plus/scripts/install.sh
    - skills/brag-plus/scripts/preflight.sh
    - tests/test_setup_scripts.py
key-decisions:
  - "playwright-browser installs with `install --only-shell --no-remove chromium`: --only-shell is spelled the same in 1.65.1; --no-remove added because Playwright's install otherwise deletes cached browsers other Playwright versions still use"
  - "screencapture refuses a dot-file output name (rc 0, no file), so the temporary capture is RUN/shots/capture-<name>.tmp.png and a missing file is exit 4"
  - "grant check requires a non-empty title on a layer-0 window of another pid (untitled windows read as null even when granted)"
requirements-completed: [SHOT-02, SHOT-01, DELIV-07]
status: complete
duration: about 2h
completed: 2026-11-29
actuals:
  tokens: 40000
  tasks: 3
  commits: 5
plan_head_before: 7bbba51bfcfaa744b19bf61e7e05ff8219b605c7
plan_head_after: 75d91db
---

# Phase 4 Plan 04: macOS window capture, per-tool installs, screenshot delivery proof Summary

**`capture_mac.py` captures one app's window alone by window id (`screencapture -x -o -t png -l<id>`), and the harness delivers a real window, the web app in 16:9 and 9:16, and a masked-and-rebuilt leak, each only after a clean privacy scan.**

## What was built

- **windows.js / capture_mac.py**: `apps` prints sorted owner names of layer-0 windows; `shot` validates `shots/mac.json`, requires another process's readable window title (the grant check, exit 4 with numbered steps otherwise), picks the frontmost layer-0 window of the named app (title_contains filters, in memory), captures by id, accepts the PNG at window bounds x2 or x1 within 2 px, rejects luma range under 10 (exit 4), then `shots.record_shot(..., source="mac", scale, {"window": [w, h]})`. Exit 5 lists app names only. Every subprocess is an argument list with a timeout; no region, interactive or display flag exists in the file.
- **Registry and scripts**: three rows (playwright, size label "about 19 MB on disk" from `du -sh` of the maintainer `$DATA/pw`; playwright-browser "about 210 MB on disk"; screen-recording). `preflight.sh --mode` takes a comma list; detection is read-only. `install.sh`: `playwright` (version regex, `$DATA/pw`, hand-written package.json only when absent, `pnpm add playwright@1.65.1 --ignore-scripts`), `playwright-browser` (Playwright's own cli.js), `grant` (prints the steps, opens the Settings pane, exit 3).
- **Harness**: preflight now `--mode screenshots-web[,screenshots-mac]` (exit 3 when a tool or the grant is missing); `scan_deliver` runs `frame_scan.py scan` (exit 0, comp still listed in leaks.json assets), a stand-in review, `deliver.py` (six files). `--mac` leg captures the fixture window.
- **Guide**: macOS app section in `references/screenshots.md` (mac.json, apps, shot, exit codes, grant steps word for word).

## Verification results

- `bash scripts/shots-pipeline-test.sh --mac --keep` ended `shots-pipeline: OK` (exit 0) after the last commit's content: delivered tidy-shots, tidy-shots-9x16, tidy-masked, tidy-mac (six files each). Hold-frame SSIM unchanged from 04-02 (S1 0.997654 vs 0.901040, S2 0.997324 vs 0.867435).
- Real capture on this Mac (grant present): `capture_mac: win 1280x928 px from osascript` (window 640x464 pt, 2x), Vision read "Tidy capture fixture"; the delivered poster shows the window alone, no shadow.
- Mask flow: the leaky capture scanned exit 1, hit L01 email "ops@example.com" with `comp:assets/shots/leaky.png`; `shots.py mask --box 1201,637,246,53`; rebuild scanned exit 0 and delivered.
- `preflight.sh ... --mode screenshots-web,screenshots-mac` on the maintainer data dir: `summary missing=0`.
- ruff (E,F,W,I,B,UP,ANN), `ruff format --check`, `mypy --strict`, shellcheck (install.sh, preflight.sh, shots-pipeline-test.sh, hf.sh, fixture-pipeline-test.sh), `bash scripts/leak-scan.sh` clean; full `unittest discover`: 595 tests OK (new: 23 in test_capture_mac.py including the live one, 9 in test_setup_scripts.py).
- Acceptance greps: kCGWindowListOptionOnScreenOnly 1, screencapture 9, forbidden capture flags 0, record_shot 1, `--mac` 4, capture_mac.py in guide 2, with-deps 0 in install.sh, `shell=True` 0, `deliver.py` 3 and `mask --run` 1 in the harness (the 3 counts lines, two of them comments; the real call is one shared function used four times).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] screencapture silently writes nothing to a dot-file name**
- **Found during:** Task 1 first live capture
- **Issue:** `.capture-<name>.png` (the 04-02 naming) gave "cannot write file to intended destination" and exit status 0
- **Fix:** temporary file `capture-<name>.tmp.png`; a missing output is exit 4
- **Commit:** 16a2598

**2. [Rule 2 - Missing critical] Playwright `install` removes other versions' browsers**
- **Found during:** Task 2 (reading `install --help`)
- **Issue:** without `--no-remove`, the installer garbage-collects cached browsers not used by registered installs, which would delete a user's other Playwright caches (this Mac holds several revisions)
- **Fix:** `install --only-shell --no-remove chromium`; test pins the argv
- **Commit:** 984e0a9

**3. [Rule 3 - Blocking] Test window frame is 640x464, not 640x432**
- **Issue:** the plan's 1280x864 was the content size; the titled window including the title bar is 640x464 pt. The harness asserts 2x the window size recorded from the window list rather than a hard-coded number.
- **Commit:** acc3e74

**4. [Rule 3 - Blocking] `orderFrontRegardless` is not callable from JXA**
- **Fix:** the fixture uses `makeKeyAndOrderFront(null)` (accessory policy; window still lists at layer 0)
- **Commit:** 16a2598

**Plan-check I4:** the mask-then-rebuild flow does not use `frame_scan.py decide` (04-03, not merged here). The harness accepts the rebuilt clean scan and writes a stand-in review with no leak_decision lines because the second scan has no hits. After 04-03 merges, the harness should still pass: the clean case is unchanged, per the plan's coupling note.

## Auth gates

None. The Screen Recording grant was already present for this terminal; no checkpoint was needed. The new install branches were exercised only against stubs; no real install was run (Playwright 1.65.1 was already in the maintainer data dir).

## Known Stubs

None.

## Threat Flags

None beyond the threat model. T-04-13 to T-04-16 mitigated (window-id only with guard grep 0; owner names only, tested with a secret title; exact pin, scripts off, no with-deps, no sudo; grant never automated).

## Deferred Issues

- Mask box precision (04-01 `frame_scan` hit box): the planted email's box began one character into the text, so one leading letter ("o" of ops) stays visible in the blurred still while the scan reads clean. The 12 px pad did not cover it at 2x. Worth widening the pad or computing the span from per-character boxes in 04-03 or later; not changed here (frame_scan.py is owned by 04-03 in this wave).
- Only on-screen windows on the current desktop are found; resizing the app window needs Accessibility and is not asked for (flagged assumption in the plan).
- macOS 27 behavior assumed as on 10.15 to 15: with the grant present on this Mac another app's titles were readable, and without a grant the blank-image check is the backstop. The "re-confirm after some weeks" prompt was not observed.

## Self-Check: PASSED

- FOUND: windows.js, capture_mac.py, capture-window.js, test_capture_mac.py, screenshots.md macOS section
- FOUND commits: 16a2598, acc3e74, 984e0a9, fd67ca4, 75d91db (ancestors of HEAD)
- STATE.md and ROADMAP.md untouched (orchestrator owns them)
