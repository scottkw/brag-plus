---
phase: 04-screenshot-mode-and-privacy-gate
verified: 2026-11-30T00:00:00Z
status: passed
score: 15/15 must-haves verified
covered_files:
  - ".planning/phases/04-screenshot-mode-and-privacy-gate/04-01-PLAN.md"
  - ".planning/phases/04-screenshot-mode-and-privacy-gate/04-01-SUMMARY.md"
  - ".planning/phases/04-screenshot-mode-and-privacy-gate/04-02-PLAN.md"
  - ".planning/phases/04-screenshot-mode-and-privacy-gate/04-02-SUMMARY.md"
  - ".planning/phases/04-screenshot-mode-and-privacy-gate/04-03-PLAN.md"
  - ".planning/phases/04-screenshot-mode-and-privacy-gate/04-03-SUMMARY.md"
  - ".planning/phases/04-screenshot-mode-and-privacy-gate/04-04-PLAN.md"
  - ".planning/phases/04-screenshot-mode-and-privacy-gate/04-04-SUMMARY.md"
  - ".planning/phases/04-screenshot-mode-and-privacy-gate/04-05-PLAN.md"
  - ".planning/phases/04-screenshot-mode-and-privacy-gate/04-05-SUMMARY.md"
  - "scripts/e2e-live-test.sh"
  - "scripts/fixture-pipeline-test.sh"
  - "scripts/shots-pipeline-test.sh"
  - "skills/brag-plus/SKILL.md"
  - "skills/brag-plus/assets/composition/scene-shot.skeleton.html"
  - "skills/brag-plus/scripts/capture_mac.py"
  - "skills/brag-plus/scripts/capture_web.cjs"
  - "skills/brag-plus/scripts/cues.py"
  - "skills/brag-plus/scripts/frame_scan.py"
  - "skills/brag-plus/scripts/manifest.py"
  - "skills/brag-plus/scripts/ocr.js"
  - "skills/brag-plus/scripts/review.py"
  - "skills/brag-plus/scripts/shots.py"
  - "skills/brag-plus/scripts/stages.py"
  - "skills/brag-plus/scripts/windows.js"
covered_digest: "v4:sha256:9e9bc67ecc5931c76b979ea16fab0d699860b41c3a79d4e51d2773456ee5a19c"
behavior_unverified: 0
overrides_applied: 0
unverified_prohibitions:
  - statement: "MUST NOT treat a hit as decided without the user's own answer (04-03, judgment)"
    note: "Enforced by a permission prompt (decide is not in allowed-tools) plus SKILL.md prose. The gate cannot tell who ran decide. Non-authoritative: human review recommended."
  - statement: "MUST NOT continue past a privacy-scan hit without the user's own answer, even when asked to go straight through (04-05, judgment)"
    note: "Prose and permission prompt only. Same limit. In a run where permissions are bypassed, nothing in code stops the model from calling decide itself. Non-authoritative: human review recommended."
  - statement: "MUST NOT send screenshots to a third-party screenshot or image service (04-02, judgment)"
    note: "LLM-judge verdict: no network code in frame_scan.py, ocr.js, capture_mac.py or windows.js (grep for http, urllib, socket, curl, fetch: 0 hits). capture_web.cjs talks only to the user's own page. Non-authoritative."
  - statement: "MUST NOT pre-approve frame_scan.py decide in SKILL.md allowed-tools (04-05, test tier)"
    note: "Observed true now (0 matches for Bash(...frame_scan.py decide)), but the plan's guard was a one-off grep. No standing unit test pins it. CaptureConsentTests (tests/test_shots.py:725) pins only shots.py and capture_mac.py. Accepted as verified today, flagged because nothing keeps it true."
human_verification:
  - test: "Owner check 1, web screenshots. Watch $HOME/Desktop/brag-plus-phase4-check/e2e-screenshots-tidy-16x9.mp4."
    expected: "Real Tidy screens, sharp (no upscaling blur), each pan arriving on what the narration is talking about at that moment."
    why_human: "Whether a pan feels like it lands on the narrated element is a viewing judgment. Orchestrator observed that the live run's four rectangles each cover about two-thirds of the shot, so the pan for 'checked-off tasks sit at the bottom, dimmed' does not zoom to that row. I extracted the 9 s frame and it shows the whole card at about 1x."
  - test: "Owner check 2, macOS screenshots. Watch tidy-mac.mp4 (a real window captured window-only). Say whether you want a run on one of your own apps before Phase 5."
    expected: "A window-only capture with no desktop around it. If you want it, Claude runs it with you showing each screen."
    why_human: "Real-app fit and the choice to run on your own app is the owner's. The live capture test errors today because the display is asleep."
  - test: "Owner check 3, privacy scan. Look at planted-hit-L01-crop.png and the question Claude wrote out (mask, re-capture or accept). Watch tidy-masked.mp4 (rebuilt after the CR-01 word-box fix)."
    expected: "The flow is clear, nothing ships until you answer, and accepting asks for your approval a second time."
    why_human: "Clarity of the question and the second-consent prompt in a real interactive Claude Code session cannot be shown by a test. The prompt is the only thing between the model and decide."
  - test: "Owner check 4, mock-up cuts. Watch e2e-mockup-tidy-16x9.mp4 and e2e-mockup-tidy-9x16.mp4."
    expected: "They still look as in Phase 3."
    why_human: "Visual regression judgment."
  - test: "Owner check 5, Screen Recording. Read the grant steps in skills/brag-plus/references/screenshots.md and compare them with what System Settings shows on this Mac."
    expected: "The steps match (Privacy and Security, Screen and System Audio Recording, turn on the app, quit and reopen, re-confirm later)."
    why_human: "The wording of macOS 27 Settings and the weeks-later re-confirm prompt were never observed."
  - test: "Re-run the live macOS capture with the display awake: python3 -m unittest tests.test_capture_mac (the Live case), or bash scripts/shots-pipeline-test.sh --mac."
    expected: "The 'brag-plus capture test' window is captured at 2x, Vision reads 'Tidy capture fixture', and the shot is delivered."
    why_human: "The test error is environmental (a plain screencapture returns an all-black image). I did not run it. Recorded evidence: 04-04 SUMMARY (two passes on 2026-11-29) and the frame I extracted from tidy-mac.mp4, which shows the titled window alone, rounded corners, no shadow."
  - test: "Scan recall on real footage. Run the privacy scan over a real product demo (not the Tidy fixtures) and compare what it flags with what you can see."
    expected: "Real emails, hostnames and tokens are flagged. False positives are tolerable."
    why_human: "Vision's recall on small, fast or low-contrast text is not provable by a test. The 2 fps grid can miss text under 0.5 s. WR-06's relaxed token rule has an unmeasured false-positive rate. 04-SECURITY names the human frame review as the backstop."
behavior_unverified_items: []
coincidental_reliance_items: []
---

# Phase 4: Screenshot mode and privacy gate Verification Report

**Phase Goal:** As a developer, I want a video built from real screenshots of my web or macOS app, so that viewers see what the product actually looks like without my personal data leaking.
**Verified:** 2026-11-30
**Status:** human_needed
**Re-verification:** No, initial verification
**Repo state:** HEAD d414877 (review fixes fa12701..7f2012e, CR-01 word boxes, d4ffb78 and 6e96bb8 included). Working tree has only untracked `.ignore`, `.planning/phases/05.1-*` and `.planning/state.json`.

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | SC1: a narrated video from real web screenshots, captured with Playwright from a clean context, pan/zoom, narration landing on the screens it describes | VERIFIED | `capture_web.cjs:154-161` uses `browser.newContext` with `deviceScaleFactor`, `locale en-US`, `timezoneId UTC`, `reducedMotion reduce`, `serviceWorkers block` and no stored state. I re-ran `scripts/shots-pipeline-test.sh` (exit 0, "shots-pipeline: OK"). At each scene's hold time the encoded frame matches the `to` rectangle (S1 ssim(to)=0.9977 vs ssim(from)=0.9010; S2 0.9973 vs 0.8674). Same check for 9:16 and 1:1. I extracted the live e2e frame at 9 s: real Tidy UI, sharp. The "narration lands on the element" quality of a model-planned pan is left to owner check 1 (see Human Verification). |
| 2 | SC2: the same from real screenshots of a macOS app, window-only with `screencapture` | VERIFIED (recorded evidence) | `capture_mac.py` runs `screencapture -x -o -t png -l<window id>` only (no `-R`, no `-m`, no full screen); `windows.js` uses `kCGWindowListOptionOnScreenOnly`; grant check, size check at 1x/2x with 2 pt slack, and blank check are present. Frame extracted from `tidy-mac.mp4`: titled "brag-plus capture test" window alone, no shadow. The live test errors today (display asleep) and I did not run it. 04-04 SUMMARY records two passes. See Human Verification. |
| 3 | SC3: before any delivery, in every visual mode including mock-ups, frames are scanned and hits go to the user for a decision, never silently passed | VERIFIED | `review.py:365-376` calls `frame_scan.gate_reasons` unconditionally; `deliver.py:250-266` runs `review.py gate` first and writes nothing when it refuses. I re-ran `scripts/fixture-pipeline-test.sh` (exit 0): planted `ops@example.com` found as L01, undecided hit refused, missing scan refused, 9:16 unplanted scans clean. In shots-pipeline: the leaky app was flagged, blurred at the hit's box, rebuilt, scanned clean and delivered. |
| 4 | frame_scan.py scans every review beat frame, a 2 fps grid and every comp raster; leaks.json bound to the encode sha256 | VERIFIED | `frame_scan.py` `expected_frames`, `comp_rasters` (png, jpg, webp, gif, avif; skip dirs top level only), `_scan` writes `encode_sha256`. |
| 5 | Scanner failure exits 2 with no leaks.json; no path reports clean without a completed scan | VERIFIED | `scan()` unlinks leaks.json first and on every `ScanError`/OS error; CR-02 makes a scan with no recognized text anywhere fail closed. Unit tests cover it (suite run below). |
| 6 | review.py gate refuses on a missing, stale, other-encode, other-coverage leaks.json or an undecided hit; non-accept refuses with a rebuild instruction | VERIFIED | `frame_scan.gate_reasons` checks each condition; fixture harness shows both refusals live. |
| 7 | decide records choices in run.json schema 3 with excerpt and text hash only; the gate needs run.json and review.txt to agree | VERIFIED | `decide()` writes shape, encode sha, hit, kind, `excerpt()` (first and last 2 chars plus length), `text_sha256`. `_run_json_reasons` cross-checks. Fixture harness greps run.json for the planted email: absent. `manifest.py` has `SCHEMA_VERSION = 3`; no other manifest command writes `leaks`. |
| 8 | Schema 1 and 2 run.json still open; review stage v2; screenshot-mode compose inputs; series clips start with empty leaks | VERIFIED | Tests present and passing: `test_manifest.py` leaks validation and migration, `test_stages.py:310` and `:319`, `test_series.py:153`. |
| 9 | shots.py web vets targets: http loopback only, https needs public addresses, no userinfo or other schemes, redirects and cross-origin refused | VERIFIED | `shots.py` `vet_target`/`vet_origin` use `fetch_site.address_refused`; `capture_web.cjs` aborts cross-origin navigation in the route handler, pins DNS for named https hosts (WR-01), guards subrequests on loopback pages (WR-02), closes WebSockets except loopback to loopback. Tests at `test_shots.py:187-448`. |
| 10 | compose moves only a wrapper div with one `fromTo` of x, y, scale; img never animated | VERIFIED | `shots.py:591` `tl.fromTo("#<prefix>-pan", ...)`; skeleton styles `.pan` and `.pan img` as a static 100% fill with GSAP targeting only the wrapper. |
| 11 | 9:16 stacks context above focus inside the safe zone; 1:1 one panel | VERIFIED | shots-pipeline: `shape_guard` layout ok for 9:16 and 1:1; 9:16 focus ssim 0.9997 and 0.9994, context ssim 0.998; 1:1 focus 0.9997 and 1.0. |
| 12 | No zoom upscales source pixels; clamp marked `upscale_clamped` | VERIFIED | `shots.py:660` records the flag; clamp described in `screenshots.md:71`; covered by unit tests in `test_shots.py`. |
| 13 | shots.py mask blurs a box in place and records box and new sha | VERIFIED | Run live in shots-pipeline ("shots: blurred [1169, 637, 279, 53]"). Frame from `tidy-masked.mp4` at 9 s: the email is fully covered. The visible "as" in "Signed in as" is a word edge, not part of the address. |
| 14 | capture_mac.py: window-only, exit 4 with numbered steps when not granted, exit 5 listing only app names; preflight and install cover playwright, browser and screen-recording | VERIFIED | `capture_mac.py` `apps` and `shot` print owner names only; titles compared in memory. `preflight.sh:170-173` uses `windows.js`. `GRANT_STEPS` text matches `screenshots.md:97-99`. |
| 15 | /brag-plus routes screenshot mode and the scan; plugin.json and marketplace.json 0.4.0; CREDITS lists Playwright and its browser; decide not pre-approved | VERIFIED | `SKILL.md` allowed-tools hold `shots.py compose *`, `shots.py mask *`, `frame_scan.py scan *` and nothing for `decide`, `shots.py web` or `capture_mac.py`. `plugin.json` version 0.4.0. `CREDITS.md:130-133`. The headless e2e (screenshots and mock-up legs) was run by the orchestrator after 6e96bb8 and I did not re-run it (it needs a logged-in claude and spends money). |

**Score:** 15/15 truths verified, 0 present but behavior-unverified. The status is `human_needed` because of the items below, not because of a failed truth.

### Requirements Coverage

| Requirement | Source Plans | Description | Status | Evidence |
|-------------|--------------|-------------|--------|----------|
| SHOT-01 | 04-02, 04-04, 04-05 | Video from real web-app screenshots (Playwright), pan/zoom | SATISFIED | Truths 1, 9-13; shots-pipeline run. |
| SHOT-02 | 04-04, 04-05 | Video from real macOS-app screenshots (`screencapture`), pan/zoom | SATISFIED on recorded evidence | Truths 2, 14. Live re-run is a human item (display asleep). |
| DELIV-07 | 04-01, 04-03, 04-05 | Frames scanned for emails, hostnames, tokens before delivery; hits flagged | SATISFIED | Truths 3-8; fixture and shots harnesses. |

All three IDs appear in PLAN frontmatter and in REQUIREMENTS.md. No orphaned requirements for Phase 4. REQUIREMENTS.md still shows these three as `[ ]` and "Pending", and ROADMAP shows "4/5 plans executed"; the orchestrator updates those at phase close.

### Behavioral Spot-Checks and Probes

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| Unit suite | `python3 -m unittest discover -s tests` | Ran 640 tests, 1 error: `test_capture_mac.Live` ("screencapture failed: could not create image from window"). Matches the orchestrator. | PASS (environmental error only) |
| Web screenshot pipeline with pixel checks, mask flow, 16:9 and 9:16 delivery | `bash scripts/shots-pipeline-test.sh` | exit 0, `shots-pipeline: OK` | PASS |
| Planted leak, refusals, accept path, 9:16 clean | `bash scripts/fixture-pipeline-test.sh` | exit 0, `fixture-pipeline: OK` | PASS |
| Repo leak guard | `bash scripts/leak-scan.sh` | `leak-scan: clean` | PASS |
| No network code in the scan and capture helpers | grep for http, urllib, socket, curl, fetch, NSURLSession | 0 hits | PASS |
| decide not pre-approved | grep `Bash(.*frame_scan.py decide` in SKILL.md | 0 matches | PASS |
| Live macOS capture | not run (display asleep) | n/a | SKIP, human item |

I did not run the headless live e2e, nor `--mac`.

### Anti-Patterns Found

No `TBD`, `FIXME` or `XXX` markers in the phase's script or reference files. No stubs: every listed artifact has substantive code that is wired and exercised by a harness.

| Item | Severity | Impact |
|------|----------|--------|
| 04-REVIEW Info findings IN-01..IN-04 were out of scope for the fix pass and are untouched (mask drops unknown record fields; some malformed-file errors escape as tracebacks; the leak-record rule rests on prose; hit ids stop at L999 and the apps list shows other apps' names) | Info | None block the goal. IN-03 relates to the flagged prohibitions above. |
| `command -v python3` is denied in headless runs (not in allowed-tools; SKILL.md:68 and planning.md:41 tell the model to run it before the venv exists) | Info | Both live runs recovered. A one-line pre-approval or a fixed path would remove it. |

### Orchestrator-observed follow-ups, not blockers

- Gentle pans: the planning guidance in `references/screenshots.md` could push harder for a `to` rectangle that frames the named element. The mechanism is proven by the SSIM check. Only the live plan quality is weak.
- `command -v python3` denial in headless runs (above).
- tidy-masked.mp4 on the Desktop was rebuilt after the CR-01 word-box fix, so owner check 3 can be read as final.
- The live session read the shot at 2880x1620 once and 3840x2160 once; the viewport is the model's choice within 320 to 3840.

### Deferred Items

None. No later milestone phase covers these gaps (Phase 5 and 05.1 are VM recording; Phase 6 is README and scrub).

### Gaps Summary

No gaps. Every roadmap success criterion and every plan must-have resolves to VERIFIED by code reading plus re-run harnesses. Status is `human_needed` for three reasons. First, the five owner end-of-phase questions in 04-05-SUMMARY are still unanswered. Second, the live macOS capture could not be re-run here. Third, there are four flagged prohibitions (the top three are judgment-tier, and the fourth is a test-tier prohibition with no standing test) and one backstop-style truth, scan recall on real footage, which no test can prove. None of these is silently passed.

---

_Verified: 2026-11-30_
_Verifier: Claude (gsd-verifier)_
