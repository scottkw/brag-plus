---
phase: 03-voice-choice-formats-and-series
plan: 04
subsystem: series
tags: [series, tabbed-player, strict-csp, wai-aria, loudness, encode]

requires:
  - phase: 03-01
    provides: shapes.py (tag, width, height per shape), per-shape deliver json with loudness
  - phase: 03-02
    provides: run.json schema 2 (series_clip, interview.series), manifest read_doc/write_doc, stages.py
  - phase: 03-03
    provides: eleven.py status block that clip runs inherit
provides:
  - series.py (init, check, player; fragment(doc, base)), contract C4 series folder
  - assets/player/player.js and player.css, a strict-CSP tabbed clip player
  - encode.py --target-lufs
  - references/series.md and a length-and-series.md that points at the real flow
  - tests/series_fixture.py, scripts/series-player-test.sh (headless browser), tests/test_series.py
affects: [03-05, 03-06]

actuals:
  tokens: 20500
  tasks: 3
  commits: 3
plan_head_before: 673946ad54151be24915b8de93420620017f185a
plan_head_after: 800b6ed89c4952f721b975975bdd571330f3db1d

tech-stack:
  added: []
  patterns:
    - "Series folder: byte-copied static assets plus markup generated with every URL as __BRAG_BASE__/<file>"
    - "A clip is a normal run in clips/NN-<id>/; the parent run is an index plus the player stage"
    - "Player DOM built with createElement and textContent only; clip list is a script of type application/json with <, > and & escaped"

key-files:
  created:
    - skills/brag-plus/scripts/series.py
    - skills/brag-plus/assets/player/player.js
    - skills/brag-plus/assets/player/player.css
    - skills/brag-plus/references/series.md
    - tests/series_fixture.py
    - tests/test_series.py
    - scripts/series-player-test.sh
  modified:
    - skills/brag-plus/scripts/encode.py
    - skills/brag-plus/scripts/stages.py
    - skills/brag-plus/references/length-and-series.md
    - tests/test_encode.py
    - tests/test_stages.py

key-decisions:
  - "A series parent's reopen.py plan skips the stages from storyboard to deliver (the clip runs hold them): parent plan lists facts, plan and player only. Decided here for the orchestrator note from 03-02; implemented as CLIP_STAGES in stages.py"
  - "series.py check reads loudness and peak from each clip's deliver json (measured by encode.py on the delivered bytes) and hashes every delivered file and the json against the clip's own record; it never re-measures"
  - "Outliers are the clips more than 0.5 LU from the median, so any spread above 1.0 names at least one clip; the corrective command targets the median to one decimal"
  - "The parent player stage is recorded with each clip's deliver json and run.json as inputs, so delivering a clip again makes the player stale (a new revision does not change the old json)"
  - "Clip run slug is <parent slug>-<id>, cut to 40 characters"

patterns-established:
  - "Browser harness serves the folder on 127.0.0.1 (ephemeral port, stopped by PID) and also drives a strict-CSP copy of the preview, a broken-list copy and a late-render page"

requirements-completed: [RUN-06, DELIV-05]

status: complete
---

# Phase 3 Plan 04: Series Summary

**A series request now becomes 2 to 8 clip runs, a loudness-consistent set, and a series folder holding a separate player.js and player.css, tabs markup and a JSON clip list that plays under script-src 'self'; style-src 'self', with captions on, click-to-play, pause on tab switch and an Up next button that never starts a clip on its own.**

## Accomplishments
- `series.py init` makes `clips/NN-<id>/` schema-2 runs (series off, own length, parent's voice, formats, resolved and elevenlabs block, `facts.md` byte copy) and `series.json`; it refuses one clip, nine clips, repeated or bad ids, titles or labels with `<`, `>`, `{`, `}`, a URL, domain or email, and an existing `clips/` or `series.json`, and writes nothing on refusal.
- `series.py check` and `player` follow contract C4: byte copies of every clip's MP4, posters and captions (hash-verified against the clip's own deliver json and record), `player.js` and `player.css` unchanged with their sha256, `series.html`, `preview.html`, `README.txt`, `series.json` with the token-form fragment; a free `series-<tag>[.rN]` folder, partial folder removed on failure.
- Loudness gate: spread at most 1.0 LU and every true peak at most -1.5 dBTP, else a table and, per outlier, the exact `encode.py ... --target-lufs <median>` sequence. `encode.py --target-lufs` (-18.0 to -14.0, default -16.0, else exit 2) feeds loudnorm and centres the window.
- `player.js` (about 200 lines): WAI-ARIA tabs with automatic activation (arrows wrap, Home, End), pause only on a real tab change, one visible transcript, `<track default>` with mode showing, Up next ("Next: <title> →") then nothing plays until clicked, Replay on every clip (and only Replay on the last), a role alert panel with Try again for a bad clip list while tabs keep working, and one MutationObserver for roots rendered after load.
- `scripts/series-player-test.sh` drives it in headless Chrome through dev-browser: tab switching, keyboard wrap, transcripts, pause on switch, Up next and Replay, late root, broken list, and a copy of the preview under a `script-src 'self'; style-src 'self'` meta policy where any blocked inline script or style would be a console error. Ends `series-player: OK`.

## Orchestrator notes
1. **Parent `reopen.py plan` (from 03-02):** decided to skip. A series parent (`interview.series` true and `series_clip` null) lists `facts`, `plan` and `player` only; `storyboard` through `deliver` belong to the clip runs and `reopen.py plan` on a clip folder shows them (a clip run has `series` false, so it lists everything as before). Test: `test_a_series_parent_skips_the_stages_its_clip_runs_hold`. Because the DAG no longer links the parent's player to clip deliveries, series.md records the player stage with each clip's `run.json` as an input so a re-delivered clip makes it stale.
2. **ElevenLabs flow is per clip:** series.md says to run `eleven.py status` on the parent before `series.py init` so clips inherit the acknowledged `elevenlabs` block, and each clip gets its own `eleven.py estimate` and `--approved-chars` approval; no combined estimate. `init` copies the block verbatim. No live ElevenLabs call was made.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] stages.py edit (file not in the plan's list)**
- **Issue:** the plan's orchestrator note required a decision on the parent plan; implementing it needed a small change to `stages.required` and one test in `tests/test_stages.py`.
- **Fix:** `CLIP_STAGES` constant and a parent check. **Commit:** dc78754

**2. [Rule 1 - Bug] Shell test left a "Terminated" job message on exit**
- **Fix:** `wait` for the server PID after `kill`. **Commit:** 863ab24 (folded in before the commit)

### Notes on how the plan was followed
- **TDD:** the browser assertions were written first and shown failing (ArrowLeft wrap) against the first-slice player. The unit cases for `check` (Task 3) passed on first run because `series.py` already implemented `check` in Task 1 (`player` calls it); the encode `--target-lufs` cases were shown failing first. The static and `init` cases in Task 2 also passed first run against code that already existed.
- The plan's fixture builder takes any number of loudness values (the plan described two clips); the three-clip case is what proves "furthest from the median" is named alone.
- One-off: the first browser run after writing the full player.js printed `error: unexpected argument '-t' found` from the dev-browser CLI (exit 2); the identical command passed immediately after and on five later runs. Not reproduced; likely a transient dev-browser daemon state. Noted rather than investigated.

## Known Stubs
None.

## Threat Flags
None beyond the plan's register. T-03-15 (html.escape everywhere, titles and labels refuse `<`, `>`, `{`, `}`, URLs, domains and emails, JSON escapes `<`, `>`, `&`, hostile-title round-trip test), T-03-16 (no HTML-string APIs, code evaluation, inline style or handlers; token scan test over player.js and both HTML files; strict-policy browser page), T-03-17 (copies only files whose sha256 matches each clip's deliver json, which already passed that clip's strip, caption leak scan and frame review), T-03-18 (free folder name, partial folder removed, test), T-03-19 (127.0.0.1 ephemeral port, stopped by PID) are implemented.

## Unverified
- Only Chrome (the dev-browser build) was driven; Safari and Firefox behaviour (for example captions `mode = showing` timing, `playsinline`) is untested.
- A 9:16 or 1:1 series was not rendered in a browser (CSS aspect ratios are unit-checked for scoping only).
- The 1.0 LU spread threshold is the plan's assumption (RESEARCH A9).
- The corrective re-encode path was only exercised at the argument and loudness-window level (mocked measurements); no real clip was re-encoded to a median target.
- `scripts/fixture-pipeline-test.sh` (a full render) was not run.

## Verification
- `venv/bin/python -I -m unittest discover -s tests`: 414 tests OK (21 in test_series.py, 22 in test_encode.py).
- ruff check (E,F,W,I,B,UP,ANN), ruff format --check and mypy --strict clean; shellcheck clean on hf.sh, fixture-pipeline-test.sh and series-player-test.sh; `node --check` on player.js; `scripts/leak-scan.sh` clean; `claude plugin validate . --strict` passes.
- `bash scripts/series-player-test.sh` ends `series-player: OK` (six runs).
- Acceptance greps: `__BRAG_BASE__`, `application/json`, `data-bp-series`, `.bp-series`, `series-player: OK`, `MutationObserver`, `ArrowRight`, `series.py init`, `--name player`, `--target-lufs` present; zero `shell=True`; zero forbidden tokens in player.js; the "This version renders one 16:9 video" sentence is gone and `series.md` is referenced.

## Self-Check: PASSED
- Files exist: series.py, player.js, player.css, series.md, series_fixture.py, test_series.py, series-player-test.sh.
- Commits 863ab24, dc78754 and 800b6ed are on main.
