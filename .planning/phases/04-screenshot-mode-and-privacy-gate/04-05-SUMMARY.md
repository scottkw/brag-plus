---
phase: 04-screenshot-mode-and-privacy-gate
plan: 05
subsystem: routing-metadata-and-live-proof
tags: [skill-routing, allowed-tools, e2e-live, privacy-scan, plugin-0.4.0, credits]
requires:
  - phase: 04-screenshot-mode-and-privacy-gate
    provides: "04-01 frame_scan.py scan and leaks.json; 04-02 shots.py web/compose; 04-03 frame_scan.py decide and run.json schema 3; 04-04 capture_mac.py, per-tool installs, shots-pipeline-test.sh"
provides:
  - "SKILL.md routes screenshot mode (web and macOS) and the privacy scan; allowed-tools rules for shots.py, capture_mac.py and frame_scan.py scan (decide is not pre-approved)"
  - "planning.md visual-mode row, setup.md per-mode preflight and screen-recording step, review.md scan step and leak_decision lines, compose.md Screenshot mode section, formats.md pointer"
  - "scripts/e2e-live-test.sh --visual mockup|screenshots with leaks.json binding, scan-call and no-direct-edit assertions"
  - "plugin.json and marketplace.json 0.4.0; CREDITS.md Playwright and Chromium rows; README 0.4.0 status and requirements"
affects: [05, 06]
tech-stack:
  added: []
  patterns:
    - "one bare allowed-tools rule per script; a subcommand-scoped rule (frame_scan.py scan *) when the other subcommand (decide) must prompt"
    - "headless e2e proves the routing: the transcript is parsed for the commands the skill must run and the tool calls it must never make"
key-files:
  created: []
  modified:
    - skills/brag-plus/SKILL.md
    - skills/brag-plus/references/planning.md
    - skills/brag-plus/references/setup.md
    - skills/brag-plus/references/review.md
    - skills/brag-plus/references/compose.md
    - skills/brag-plus/references/formats.md
    - scripts/e2e-live-test.sh
    - CREDITS.md
    - .claude-plugin/plugin.json
    - .claude-plugin/marketplace.json
    - README.md
key-decisions:
  - "frame_scan.py decide stays out of allowed-tools, so Claude Code asks the user a second time; guarded by grep (0 matches for Bash(.*frame_scan.py decide)"
  - "the transcript guard refuses any Edit/Write/MultiEdit of run.json or any leaks.json outright, and refuses a review.txt write that carries a leak_decision line when the scan had no hit (review.txt itself must still be written with Write)"
  - "e2e duration check compares the delivered MP4 with timing.json within 0.1 s instead of encode.py's 1/30 s, because video_end is not frame-quantized"
requirements-pending-owner-check: [SHOT-01, SHOT-02, DELIV-07]
status: complete-pending-owner-check
metrics:
  duration: "about 2h (wall, including three concurrent live runs)"
  completed: 2026-11-29
estimate:
  tokens: 80000
actuals:
  tokens: 15000
  tasks: 3
  commits: 3
plan_head_before: d7d223d530e48f5e43fee79b25c60423ac97395b
plan_head_after: 322d89c
---

# Phase 4 Plan 05: Screenshot mode and privacy scan routed through /brag-plus Summary

**One `/brag-plus` command now reaches screenshots (web and macOS) and the privacy scan: headless keyless live sessions delivered a reviewed 16:9 screenshot video of the Tidy web app and the 16:9 and 9:16 mock-up videos, each with a `leaks.json` bound to its own encode, and `frame_scan.py decide` still prompts the user.**

## What was built

- **SKILL.md**: description names real screenshots of web and macOS apps and the scan, with VM-recording visuals as the only "not yet". Three new rules in the bare venv form: `shots.py *`, `capture_mac.py *` and `frame_scan.py scan *`. Nothing matches `decide`, `install.sh` or `wire_hero.py apply`. Stage table rows 6 and 7 read `screenshots.md` and `privacy-scan.md` and list the new files; stage records add `shots/shots.json` and `shots/plan.json` to compose and `review/leaks.json` to review. New rules: never deliver past the scan; never choose for a hit and run `decide` only after the user answered (a go-straight-through request never skips a scan question); never Edit or Write run.json, review*/review.txt or review*/leaks.json directly to record a leak decision (plan-check W2); demo data only; the Screen Recording grant is the user's step; never print or store other apps' window titles.
- **planning.md / setup.md / review.md**: the Visual mode row offers mock-up, web screenshots (address the user confirms, written later to `shots/web.json`, never on a command line or in run.json), macOS app screenshots (written to `shots/mac.json`), or a VM session (recorded, mock-up used). Preflight `--mode` comes from the interview (`mockup`, `screenshots-web`, `screenshots-mac`, or the comma list); the screen-recording row is never "installed" (run install.sh for the steps, wait, preflight again) and playwright and playwright-browser are asked one at a time with their sizes. review.md section 2 runs `frame_scan.py scan` after `review.py frames` and follows privacy-scan.md; the leaks check describes the automated scan and keeps the reviewer's own look at small text; section 5 gains `leak_decision: <id> accept`; section 6 adds the bound leaks.json and the run.json cross-check.
- **compose.md / formats.md**: the "recreated from code, never screenshots" rule is scoped to mock-up mode and a Screenshot mode section says scene files come from `shots.py compose` (never hand-edited, change `plan.json` and compose again), scaffold and gates apply unchanged and scaffold leaves `comp/assets/shots` alone (checked in `scaffold.py`: only the managed folders are replaced). formats.md points to screenshots.md for the 9:16 context-and-focus panels.
- **CREDITS.md**: Playwright 1.65.1 (Apache-2.0, `license` field of both npm packages' metadata and installed `package.json`) and the Chrome Headless Shell revision 1255 (Chrome 159.0.8154.6 from `browsers.json`; BSD-3-Clause from `LICENSE.headless_shell` in its cache folder, noting it also carries third-party notices not checked one by one); a sentence that Apple Vision text recognition and `screencapture` are part of macOS and nothing is downloaded for them.
- **plugin.json / marketplace.json**: 0.4.0, descriptions add real screenshots and the privacy scan, "later versions" sentence now names VM-recording visuals only. `claude plugin validate . --strict` passes (the one warning, a missing icon, predates this plan).
- **README.md**: Status 0.4.0 with screenshots and privacy-scan bullets, "Not in this version yet" names VM recording only, Requirements adds Playwright and browser (about 210 MB, asked separately), the Screen Recording permission the user switches on, and that the scan downloads and sends nothing. No local paths.
- **scripts/e2e-live-test.sh**: `--visual mockup|screenshots`. Screenshots mode serves a copy's `src` on a free loopback port (log in the temp dir, killed by PID in the trap), preflights `--mode screenshots-web`, and asserts: interview `screenshots` and `["16:9"]`; one delivered mp4 and six files; at least one shot with source `web`; every composition in `comp/shots-layout.json` carries the "Generated by shots.py" comment; `review/leaks.json` has engine `apple-vision` and `encode_sha256` equal to the sha256 of `encode/web.mp4`; `review.py gate` passes; the tool log shows `shots.py web`, `shots.py compose` and `frame_scan.py scan`; every server log request is a GET and at least one exists; tree hash unchanged; no denied skill script. Mock-up mode adds the same leaks binding for `review-9x16/leaks.json`, a scan call with `--shape 9:16`, and the shared transcript guard.

## Verification (evidence)

| Check | Result |
|-------|--------|
| `bash scripts/e2e-live-test.sh --visual screenshots` (final run) | `e2e-live: OK`, 225 turns, 717 s (under load from two other concurrent jobs), 1,362,051 byte MP4, loudness -16.9 LUFS / -2.9 dBTP, duration 20.0 s, `review/leaks.json` apple-vision 0 hits, shot `today` source web 3840x2160, 2 permission denials (neither a skill script: a `command -v python3` and an `ffprobe`/`ls` probe) |
| `bash scripts/e2e-live-test.sh` (mock-up) | `e2e-live: OK`, 215 turns, 593 s, both shapes delivered (12 files), 16:9 1,649,020 and 9:16 1,584,290 bytes, -16.8 LUFS / -2.9 dBTP, `leaks.json` bound to each shape's encode (0 hits each), 2 denials (neither a skill script) |
| `shellcheck scripts/e2e-live-test.sh` | clean |
| `bash scripts/leak-scan.sh` | `leak-scan: clean` |
| `claude plugin validate . --strict` | passed |
| `bash scripts/clean-install-test.sh --live` | `clean-install: OK ["brag-plus:brag-plus"]`, `live: OK` |
| routing and link checks (every `references/*.md` named exists; setup voice compose review deliver formats series wire reopen screenshots privacy-scan all routed from SKILL.md) | pass |
| `venv/bin/python -I -m unittest discover -s tests` | 618 tests OK |
| `bash scripts/shots-pipeline-test.sh --mac --keep` | `shots-pipeline: OK` (tidy-shots 16:9 and 9:16, tidy-masked, tidy-mac delivered) |
| `bash scripts/fixture-pipeline-test.sh --keep` | `fixture-pipeline: OK` (planted email hit found, three refusals printed) |
| guard mutations: a synthetic Write of `run.json`, a review.txt Write carrying `leak_decision` with a clean scan, and a shell `> run.json` | each trips its jq guard (exit 1) |
| acceptance greps | `frame_scan.py scan` in SKILL.md 2; `Bash(.*frame_scan.py decide` 0; `shots.py` and `capture_mac.py` present; `privacy-scan.md` in review.md; `screenshots-web` in setup.md (2); `--visual` in the script; `Never Edit or Write run.json` 1; `leaks.json` in the script; old "Not yet" sentences gone; `"version": "0.4.0"`; README `0.4.0` 2 and `screenshot` lines 4; CREDITS `Playwright` present |

## Live-run rounds (limit three)

1. First screenshot run: the session itself succeeded and delivered (197 turns); the test failed at `encode.py verify --expect-duration`: the MP4 lasts 19.800 s, `timing.json` `video_end` is 19.76 s, and encode.py's own 1/30 s tolerance refused the 0.04 s gap (the master is 19.7667 s; `video_end` is not frame-quantized). A test defect in this plan's own script, not a routing problem.
2. Fix: `verify_delivered` runs encode.py's checks and then asserts the duration is within 0.1 s of `video_end`. The assertion half was replayed against the kept first run (it passed), then the full screenshot run and a full mock-up run both ended `e2e-live: OK`.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] e2e duration assertion refused a correct delivery**
- **Found during:** Task 1 (first live run)
- **Issue:** `--expect-duration "$VIDEO_END"` demands a 1/30 s match, but 19.76 s encodes as 19.80 s.
- **Fix:** shared `verify_delivered` with a 0.1 s tolerance against timing.json (the existing Phase 3 mock-up check had the same latent fragility).
- **Files modified:** scripts/e2e-live-test.sh
- **Commit:** 322d89c

**2. [Rule 3 - Blocking] The plan-check W2 guard cannot cover `review.txt` literally**
- **Found during:** Task 1 (writing the guard)
- **Issue:** the instruction was to fail on any Edit or Write whose path ends in `run.json`, `review.txt` or `leaks.json`. But `review.txt` has no script writer: `references/review.md` section 5 has the model write it with the Write tool, so a literal guard fails every legitimate run.
- **Fix:** run.json and leaks.json are refused outright (Edit, Write, MultiEdit, and a shell redirect); a `review.txt` write is refused only when it carries a `leak_decision` line while that shape's scan had no hit. The SKILL.md rule says the same: leak decisions are recorded only by `frame_scan.py decide`, and review.txt's `leak_decision` lines only repeat what `decide` recorded. The grep acceptance string `Never Edit or Write run.json` is present.
- **Files modified:** scripts/e2e-live-test.sh, skills/brag-plus/SKILL.md
- **Commit:** 9b7387f

**3. [Rule 3 - Blocking] The local leak scan flagged the machine's short host name**
- **Found during:** Task 2 (`bash scripts/leak-scan.sh`)
- **Issue:** "this Mac" in planning.md's new Visual mode text.
- **Fix:** "this computer".
- **Commit:** 12ae1da

### Not changed
- No Python file or `frame_scan.py` / `tests/test_frame_scan.py` was touched (the other agent owns those).

## Auth gates

None. No ElevenLabs call of any kind (key unset in the e2e, `eleven.py synth|voices|estimate` asserted absent). No installs: every tool was already in the maintainer data dir, and the e2e exits 3 rather than installing.

## Known Stubs

None.

## Threat Flags

None beyond the plan's threat model (T-04-17 to T-04-19 mitigated: no rule matches `decide`; temp copy, loopback-only server stopped by PID, acceptEdits, key unset, tree hash and GET-only log; leak scan over shipped files clean, no local paths in README).

## Observations and follow-ups (not fixed here)

- **Pans are gentle.** In the screenshot e2e the model planned four rectangles each about two-thirds of the one Tidy shot, so scenes 2 to 4 differ only slightly and the pan for "checked-off tasks sit at the bottom, dimmed" does not zoom to that row. The frames are sharp and show the real app; the planning guidance in `references/screenshots.md` (04-02/04-04) could push harder for a `to` rectangle that frames the named element. Owner check part 1 judges this.
- **The first live session read the shot at 2880x1620, the second at 3840x2160**: the viewport is the model's choice within the documented 320 to 3840 range; both passed.
- **`command -v python3` is denied in headless runs** (it is not in allowed-tools), which the SKILL.md tells the model to run before the venv exists. Both runs recovered; no skill script was ever denied. A one-line pre-approval (or reading `python3` from a fixed path) would remove the denial.
- **tidy-masked was produced with the pre-fix `frame_scan.py`.** The mask-box imprecision recorded in 04-04 (one leading letter of the blurred email can stay visible while the scan reads clean) is being fixed by a separate agent. Owner check part 3 should be read with that in mind.
- The kept test directories are under the system temp folder; evidence copies are on the Desktop (below).

## Owner check (pending)

Not answered and not self-approved. The orchestrator asks the owner at verification. Phase 4 does not close until each part is answered. Evidence copies are in `$HOME/Desktop/brag-plus-phase4-check/`:

- `e2e-screenshots-tidy-16x9.mp4` (live headless screenshot run of the Tidy web app, 20 s, 16:9)
- `tidy-mac.mp4` (a real window captured window-only through `capture_mac.py`)
- `tidy-masked.mp4` (the planted email blurred, rebuilt, scanned clean)
- `planted-hit-L01-crop.png` and `planted-hit-L01-first-frame-7.0s.png` (the planted hit from a kept `fixture-pipeline-test.sh --keep` run)
- `e2e-mockup-tidy-16x9.mp4` and `e2e-mockup-tidy-9x16.mp4` (live headless mock-up run)

The question the skill would ask for the planted hit (privacy-scan.md section 3, via AskUserQuestion, one hit, three options): "The privacy scan found an email address, `ops@example.com`, on screen from 7.0 s to 12.3 s of the 16:9 video, and in the image `assets/images/planted-badge.png` the video is built from. Its crop and the first frame it appears in (7.0 s) are shown above. What should happen to it? Mask the region (blur it, rebuild, scan again) / Re-capture with demo data (rebuild, scan again) / Accept it as shown (the email stays visible in the delivered video)." Choosing accept is then recorded with `frame_scan.py decide ... --choice accept`, which Claude Code asks the user to approve a second time because it is not pre-approved, and the gate refuses delivery until the `run.json` record and the `leak_decision: L01 accept` line both exist.

Owner end-of-phase check, verbatim from the plan:

1. Web screenshots: watch the screenshot video copied to your Desktop. Expected: real Tidy screens, sharp (no upscaling blur), each pan arriving on what the narration is talking about at that moment.
2. macOS screenshots: watch tidy-mac (a real window captured window-only) and say whether you want a run on one of your own apps before Phase 5; if yes, Claude runs it with you showing each screen.
3. Privacy scan: look at the planted hit's crop and the question Claude wrote out (mask, re-capture or accept), and watch tidy-masked, where that email was blurred and the video scanned clean. Expected: the flow is clear, nothing ships until you answer, and accepting asks for your approval a second time.
4. Mock-up cuts: the 16:9 and 9:16 mock-up videos still look as in Phase 3.
5. Screen Recording: read the grant steps in references/screenshots.md and say whether they match what your Mac shows.

Owner answers: pending for all five parts.

## Self-Check: PASSED

- FOUND files: SKILL.md, planning.md, setup.md, review.md, compose.md, formats.md, CREDITS.md, plugin.json, marketplace.json, README.md, scripts/e2e-live-test.sh (all modified in this branch)
- FOUND commits: 9b7387f, 12ae1da, 322d89c (ancestors of HEAD)
- STATE.md and ROADMAP.md untouched; `skills/brag-plus/scripts/frame_scan.py` and `tests/test_frame_scan.py` untouched
