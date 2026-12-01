---
phase: 03-voice-choice-formats-and-series
plan: 06
subsystem: skill-router
tags: [skill-router, allowed-tools, formats, reopen, elevenlabs-gating, series, wiring, e2e, plugin-metadata]

requires:
  - phase: 03-01
    provides: shapes, shape_guard, per-shape scaffold, encode, review, deliver
  - phase: 03-02
    provides: run.json schema 2, reopen.py
  - phase: 03-03
    provides: eleven.py, audition.py, voice.md
  - phase: 03-04
    provides: series.py, player, series.md
  - phase: 03-05
    provides: detect_site.py, wire_hero.py, wire.md
provides:
  - SKILL.md router for voice choice, audition, formats, series, re-open and ask-first wiring
  - planning.md interview with a formats list and a key-gated ElevenLabs question
  - per-shape compose, review and deliver references (shape_guard gates replace the jq gate)
  - fixture harness re-open leg on real artifacts
  - headless keyless e2e that delivers 16:9 and 9:16
  - plugin.json and marketplace.json at 0.3.0, README status
affects: [phase-03-verification, phase-04, phase-05]

actuals:
  tokens: 11100
  tasks: 3
  commits: 3
plan_head_before: d970b772191315b3d84e005dded09764222dbc84
plan_head_after: 41184acef9206c7bad30c70cf58f37dc6d8bcdab

tech-stack:
  added: []
  patterns:
    - "Pre-approval scoped per subcommand where a subcommand can spend money (eleven.py status, voices, estimate only)"
    - "Harness records every stage through manifest.py and asserts reopen.py plan with jq"

key-files:
  created: []
  modified:
    - skills/brag-plus/SKILL.md
    - skills/brag-plus/references/planning.md
    - skills/brag-plus/references/compose.md
    - skills/brag-plus/references/review.md
    - skills/brag-plus/references/deliver.md
    - skills/brag-plus/references/voice.md
    - skills/brag-plus/references/series.md
    - scripts/fixture-pipeline-test.sh
    - scripts/e2e-live-test.sh
    - .claude-plugin/plugin.json
    - .claude-plugin/marketplace.json
    - README.md

key-decisions:
  - "allowed-tools pre-approves eleven.py status, voices and estimate and audition.py lineup, play and pick only; eleven.py synth and ack and audition.py make are not pre-approved, so Claude Code asks once more before anything that can spend money or record a licence acknowledgement"
  - "wire_hero.py plan is pre-approved, wire_hero.py apply and install.sh are not"
  - "One shape_guard rule (venv python) replaces the jq rule; shape_guard has only the read-only comp and layout subcommands"
  - "A series parent skips storyboard to deliver in reopen.py plan (decided in 03-04); SKILL.md and series.md record the player stage with each clip's deliver json and run.json as inputs"

patterns-established:
  - "Command text in references matches the allowed-tools rule text exactly (bare interpreter with -I, quoted arguments after the script name)"

requirements-completed: [VOICE-02, VOICE-03, VOICE-04, RUN-03, RUN-05, RUN-06, DELIV-05, DELIV-06]

status: complete
---

# Phase 3 Plan 06: Router integration and end-to-end proof Summary

**/brag-plus now routes every Phase 3 capability (key-gated ElevenLabs and audition, one or more shapes with first-cut sign-off, series, re-open, ask-first site wiring) through SKILL.md and its references; a fixture re-open leg and a live keyless headless run (203 turns, 1100 s) delivered reviewed 16:9 and 9:16 cuts and left the project untouched outside brag-plus-runs. The owner's end-of-phase check is pending.**

## Accomplishments

- **Task 1 (formats, tracer).** planning.md takes `formats` (list, first built first) and `voice.model`, and the Phase 2 "renders 16:9 only" sentence is gone. compose.md, review.md and deliver.md carry `--shape <S>`, the per-shape folders and names, `shape_guard.py comp` and `layout`, and `crop: ok` for 9:16 and 1:1. SKILL.md has per-shape stage and record rows, the shape_guard rule in place of the jq rule, reopen.py rules for python3 and the venv, and the re-open entry in "Start here". The fixture harness records facts to deliver for both shapes through `manifest.py stage`, shows 16 fresh rows from `reopen.py plan --json`, adds 1:1 with `manifest.py interview`, and asserts exactly compose, render, encode, review and deliver for 1:1 are `missing` and the other 16 rows stay fresh. It ended `fixture-pipeline: OK` on the first run.
- **Task 2 (voice, series, re-open, wiring, metadata).** planning.md runs `eleven.py status` with no `--run` first (exit 4 means Kokoro only and ElevenLabs never mentioned), points the series row at series.md and records `voice.model`. SKILL.md: new description (the "Not yet" list now only screenshot and VM visuals), allowed-tools for eleven.py, audition.py, series.py, detect_site.py and `wire_hero.py plan`, a series branch row, stage 9 (site hero), `player` and `wiring` records, and the new rules. plugin.json and marketplace.json are 0.3.0; README Status lists what 0.3.0 does, that ElevenLabs needs the user's own key with commercial-use limits on the Free plan and was tested against a mock server only, and that wiring changes the repo only after an explicit yes. `claude plugin validate . --strict` passed, leak scan clean, `clean-install-test.sh --live` printed `clean-install: OK` and `live: OK`, 460 unit tests pass, and the routing check passes for all nine references.
- **Task 3 (live keyless e2e).** e2e-live-test.sh runs the session under `env -u ELEVENLABS_API_KEY` with formats 16:9 and 9:16 and a stated advance sign-off of the first cut, and asserts: `interview.formats == ["16:9","9:16"]`; twelve deliver files (a base and its `-9x16` twin, six each); encode verify and the review gate for both shapes; `crop: ok` and `verdict: PASS` in `review-9x16/review.txt`; `shape_guard.py comp` and `layout` in the tool log for both shapes; no `eleven.py` synth, voices or estimate and no `wire_hero.py apply` call; deliver recorded for both shapes with a non-null `input_hash`; the project tree outside brag-plus-runs hashes the same before and after; plus every Phase 2 assertion that still applies. It ended `e2e-live: OK` on the first run (no routing fixes were needed).

## Live end-to-end run

Command: `bash scripts/e2e-live-test.sh --keep` (model sonnet, `--permission-mode acceptEdits`, headless, `/brag` absent, no ElevenLabs key in the session). The claude CLI was available and logged in, so this was a real run, not skipped.

- **Kept folder (temp, macOS clears it in a few days):** `/var/folders/lb/2__vrh3n2n155kwhrvz08lv80000gn/T/brag-e2e.EMp40x`; run folder `.../proj/brag-plus-runs/2026-11-29-tidy-the-to-do-app-in-this-folder`.
- **Turns and wall time:** 203 turns, 1100 s. Tool calls: 64 Bash, 111 Read, 17 Write, 7 Edit. The 9:16 composition was authored (5 composition files in `comp-9x16/compositions/`), not cropped.
- **Delivered (1920x1080 and 1080x1920):** `<base>.mp4` 1,565,417 B and `<base>-9x16.mp4` 1,393,397 B; posters webp 30,962 and 30,258 B, jpg 74,964 and 71,923 B; vtt 332 B each; embeds 1,224 and 1,244 B; json 1,962 and 2,017 B.
- **Loudness:** 16:9 -16.5 LUFS, true peak -2.9 dBTP, 19.3 s; 9:16 the same values.
- **Review:** 16:9 dialogs, leaks, blank, story ok, PASS; 9:16 the same plus `crop: ok`, PASS. 29 `viewed:` lines for each shape and 31 Read calls on each review folder, so the images were viewed.
- **Run record:** stages interview, tools, facts, plan, storyboard, cues, voice, timing, and compose, render, encode, review, deliver for both 16:9 and 9:16, all `done`.
- **Permission denials:** 2, neither on a skill script: a diagnostic compound `ls -la; ls brag-plus-runs ...; command -v python3; ls <data dir> ...` and a bare `command -v python3`.
- The executor looked at the 9:16 contact sheet: a stacked layout with a headline above a single card or two stacked panels, nothing cut at the edges, the Tidy end card at the start and the end.

## Gates run

- `bash scripts/fixture-pipeline-test.sh`: `fixture-pipeline: OK` (16:9, 9:16 and the re-open leg).
- `claude plugin validate . --strict`, `bash scripts/leak-scan.sh` (`leak-scan: clean`), `bash scripts/clean-install-test.sh --live`.
- `venv/bin/python -I -m unittest discover -s tests`: 460 tests OK.
- `shellcheck` clean on `scripts/fixture-pipeline-test.sh` and `scripts/e2e-live-test.sh`.
- `bash scripts/series-player-test.sh --keep`: `series-player: OK` (browser checks through dev-browser, run by the executor).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing critical functionality] Paid and consent-recording subcommands are not pre-approved**
- **Found during:** Task 2 (writing allowed-tools)
- **Issue:** the plan said to add "the bare rules" for eleven.py and audition.py. A bare `eleven.py *` or `audition.py *` rule would pre-approve `eleven.py synth` (a paid call), `eleven.py ack` (records a licence acknowledgement) and `audition.py make` (can bill) with no Claude Code prompt, weakening T-03-26 and the wallet guard's second consent.
- **Fix:** rules are scoped per subcommand: `eleven.py status`, `voices`, `estimate` (python3 and venv forms) and `audition.py lineup`, `play`, `pick` (venv). `synth`, `ack` and `make` stay un-pre-approved; voice.md and the SKILL.md rules say so. Cost: one extra approval prompt per Kokoro audition `make` and per ElevenLabs synthesis.
- **Commit:** 2aafd10

**2. [Rule 1 - Bug] Reference command forms could never match the allowed-tools rules**
- **Found during:** Task 2
- **Issue:** voice.md and series.md wrote `python3 <path>/eleven.py ...`, `audition.py` and `series.py` without `-I`, and with `python3` where the rule is the venv form, so a pre-approval would not match.
- **Fix:** voice.md uses `python3 -I ...eleven.py` and the venv form for audition.py; series.md uses `<PY> -I` for series.py and `python3 -I` for eleven.py. **Commit:** 2aafd10

**3. [Rule 3 - Blocking] The harness's schema-1 init cannot hold both shapes**
- **Issue:** the harness still inits with a schema-1 answers file (`"format":"16:9"`, kept so that Phase 2 path stays covered), which migrates to formats `["16:9"]`, so the recorded 9:16 stages would read as `dropped` and "every row fresh" could not hold.
- **Fix:** the re-open leg applies a schema-2 answers file with `["16:9","9:16"]` through `manifest.py interview` before recording, then `["16:9","9:16","1:1"]`. **Commit:** 1d1ccec

### Notes
- One shape_guard rule (venv python) was added instead of two: the plan's text names a single bare form; both subcommands are read-only.
- The three commits follow the plan's task boundaries. planning.md was edited in both Task 1 and Task 2 and each commit holds only that task's edit.
- Tasks 1 and 3 were not run red first; the harness and e2e assertions are the tests. The jq patterns for the eleven.py check were exercised on both a matching and a non-matching sample.
- e2e-live-test.sh was not re-run after its commit (the commit is the script that produced the passing run). A cosmetic nit is left: the "tree hash" report line carries shasum's trailing `  -`.

## Follow-ups recorded by earlier plans, now done
- `interview.format` wording in planning.md (gone); `length-and-series.md` already said `interview.formats`.
- Routing and allowed-tools for reopen.py, eleven.py, audition.py, series.py, detect_site.py and wire_hero.py (plan only; apply and install.sh not pre-approved).
- e2e-live-test.sh line asserting the old `interview.format` key (replaced).

## Known Stubs
None.

## Threat Flags
None beyond the plan's register. T-03-26 (one bare rule per skill script, no wildcard before a script name, apply and install.sh not pre-approved, the jq rule removed, and paid subcommands scoped out as above), T-03-27 (temp project copy, acceptEdits, key removed, tree hash before and after), T-03-28 (leak scan clean, README has no local paths, kept folders are in temp directories outside the checkout) hold. The wiring plan diff shown below contains the music credit's links (ende.app, creativecommons.org): that is the required credit line, page text outside the video.

## Unverified
- ElevenLabs was never called (owner decision OD-1); the live-only facts listed in 03-03-SUMMARY stay unverified.
- The e2e proves the keyless branch only. A run with a key, the audition's ElevenLabs lineup and the series and wiring branches were not driven through a headless `/brag-plus` session: they are covered by unit tests, the series browser harness and the fixture-site wiring tests.
- The 1:1 shape was not rendered end to end (only the re-open bookkeeping covers it).
- Safari and Firefox were not driven. No wired site was built or type-checked.
- The audition played through the executor's speakers; nothing here shows the owner heard it.

## Owner check (pending)

Not answered and not self-approved. Phase 3 does not close until the owner answers each part. Questions, verbatim from the plan:

1. Audition: listen to the four Kokoro voices saying the Tidy first line (played by Claude; files listed) and say whether the order announcement matched what you heard and whether picking by number felt natural.
   - Announced order: "1 Puck, 2 Michael, 3 George, 4 Heart" (line: "Everything left for today, in one list. That is Tidy."). Played with `audition.py play`; all four reported "played".
   - Files: `$HOME/Desktop/brag-plus-phase3-check/audition/01-kokoro-am_puck.wav`, `02-kokoro-am_michael.wav`, `03-kokoro-bm_george.wav`, `04-kokoro-af_heart.wav` (same folder). Replay with `afplay <file>`.
2. Shapes: watch the 16:9 and 9:16 cuts copied to your Desktop. Expected: the 9:16 cut is a re-layout (stacked, larger type, nothing cut at the edges), not a crop of the 16:9 cut; the voice and captions are identical in both.
   - Files: `$HOME/Desktop/brag-plus-phase3-check/tidy-16x9.mp4` (1920x1080) and `tidy-9x16.mp4` (1080x1920). Contact sheet of the 9:16 review: `/var/folders/lb/2__vrh3n2n155kwhrvz08lv80000gn/T/brag-e2e.EMp40x/proj/brag-plus-runs/2026-11-29-tidy-the-to-do-app-in-this-folder/review-9x16/sheet-1.png`. Posters and captions are in the same run's `deliver/` folder.
3. Series player: open the kept series preview (Claude already ran the keyboard, pause, captions and Up next checks headlessly). Expected: tabs look and read well in your browser, captions are on, nothing plays until you click, Up next appears at the end of clip 1.
   - Headless result: `series-player: OK`. Preview folder: `$HOME/Desktop/brag-plus-phase3-check/series-preview/` (a copy of `series-16x9`; the original is in `/var/folders/lb/2__vrh3n2n155kwhrvz08lv80000gn/T/brag-series.lOcYXP/parent/deliver/series-16x9/`). Serve it: `cd $HOME/Desktop/brag-plus-phase3-check/series-preview && python3 -m http.server 8765 --bind 127.0.0.1`, then open `http://127.0.0.1:8765/preview.html`. The clips are synthetic test media, not the Tidy video.
4. Wiring: read the wiring diff Claude produced on the static fixture site. Expected: it is clear what would change and where the media would be copied; nothing was applied.
   - Diff, copy list and plan_id: `$HOME/Desktop/brag-plus-phase3-check/wiring-plan-diff.txt`. It was made with `wire_hero.py plan` (single video, 16:9, insert after line 14) on a temp copy of `tests/fixtures/sites/static`; `diff -r` against the fixture shows the copy unchanged. Plan files are in the scratch copy of the run under `wire/`.
5. ElevenLabs: confirm you accept shipping the ElevenLabs path verified only against fixtures and a mock server (no key, owner decision OD-1), with the live-only facts listed in 03-03-SUMMARY marked unverified.
   - Evidence: the "Unverified" section of `.planning/phases/03-voice-choice-formats-and-series/03-03-SUMMARY.md`; `eleven.py` and `audition.py` tests against `tests/mock_eleven_server.py`; the e2e log shows no `eleven.py` synth, voices or estimate call.

Owner answers: pending (to be recorded by the orchestrator during phase verification).

## Self-Check: PASSED
- Files modified exist: SKILL.md, planning.md, compose.md, review.md, deliver.md, voice.md, series.md, both scripts, plugin.json, marketplace.json, README.md.
- Commits 1d1ccec, 2aafd10 and 41184ac are on main (`git rev-list --count d970b77..HEAD` was 3 before this SUMMARY).
