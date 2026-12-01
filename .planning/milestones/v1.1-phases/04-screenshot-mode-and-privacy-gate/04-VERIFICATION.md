---
phase: 04-screenshot-mode-and-privacy-gate
verified: 2026-11-30T23:55:00Z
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
  - "skills/brag-plus/references/privacy-scan.md"
  - "skills/brag-plus/references/screenshots.md"
  - "skills/brag-plus/scripts/capture_mac.py"
  - "skills/brag-plus/scripts/capture_web.cjs"
  - "skills/brag-plus/scripts/cues.py"
  - "skills/brag-plus/scripts/deliver.py"
  - "skills/brag-plus/scripts/frame_scan.py"
  - "skills/brag-plus/scripts/manifest.py"
  - "skills/brag-plus/scripts/ocr.js"
  - "skills/brag-plus/scripts/preflight.sh"
  - "skills/brag-plus/scripts/review.py"
  - "skills/brag-plus/scripts/shots.py"
  - "skills/brag-plus/scripts/stages.py"
  - "skills/brag-plus/scripts/windows.js"
  - "tests/test_frame_scan.py"
  - "tests/test_manifest.py"
  - "tests/test_shots.py"
  - "tests/test_skill_routing.py"
  - "tests/test_stages.py"
covered_digest: "v4:sha256:e942cc6b1df96b6a6f9701f348a3d18816fdb96e344aef859a5d96d3b8aa78db"
behavior_unverified: 0
overrides_applied: 0
re_verification:
  previous_status: passed
  previous_score: 15/15
  reason: "Report went stale: Phase 5 changed covered code (stages.py gained a `record` stage and is_vm branches; manifest.py added `record` to STAGE_NAMES; SKILL.md grew, moving cited lines), and Phase 6 scrubbed text in the 04 docs. Public history was rewritten in Phase 6 (68fbac8), so the check is against HEAD 871b1b2 plus the working tree, not a diff from the Phase 4 head."
  gaps_closed: []
  gaps_remaining: []
  regressions: []
owner_signoff:
  source: "04-UAT.md (status complete, 6/6 pass, owner, 2026-11-30)"
  note: "The seven human_verification items of the previous report were resolved by the owner in 04-UAT.md tests 1-6 (scan recall on real footage is carried by test 3 plus the human frame review that 04-SECURITY names as the backstop). UAT test 6 (live --mac capture) is owner sign-off only; the orchestrator's own screencapture probes read black at sign-off time. Not re-run here (no live screen captures in this pass)."
unverified_prohibitions:
  - statement: "MUST NOT treat a hit as decided without the user's own answer (04-03, judgment)"
    note: "Enforced by a permission prompt (decide not in allowed-tools, pinned by tests/test_skill_routing.py:106,225) plus SKILL.md:171-172 prose. The gate cannot tell who ran decide. Owner exercised the flow in 04-UAT.md test 3 (pass). Non-authoritative LLM verdict: not violated."
  - statement: "MUST NOT continue past a privacy-scan hit without the user's own answer, even when asked to go straight through (04-05, judgment)"
    note: "Same mechanism and limit as above (SKILL.md:171). In a run with permissions bypassed nothing in code stops the model calling decide. Owner exercised in 04-UAT.md test 3 (pass). Non-authoritative."
  - statement: "MUST NOT send screenshots to a third-party screenshot or image service (04-02, judgment)"
    note: "Re-checked: grep for http, urllib, socket, curl, fetch(, NSURLSession in frame_scan.py, ocr.js, capture_mac.py, windows.js returns 0 hits. capture_web.cjs only reaches vetted targets; refusals pinned by tests/test_shots.py:182-209,360,379,417,428,448 (44 tests OK). Non-authoritative but evidence-backed."
  - statement: "MUST NOT pre-approve frame_scan.py decide in SKILL.md allowed-tools (04-05, test tier)"
    note: "Now has wired enforcement: tests/test_skill_routing.py FORBIDDEN list (line 106 `frame_scan.py decide`, also `shots.py web` :107 and `capture_mac.py` :108-109) checked by test_nothing_that_must_ask_is_pre_approved (:225); module ran 13 tests OK. The previous report's 'no standing test' flag is closed."
human_verification: []
behavior_unverified_items: []
coincidental_reliance_items: []
---

# Phase 4: Screenshot mode and privacy gate Verification Report

**Phase Goal:** As a developer, I want a video built from real screenshots of my web or macOS app, so that viewers see what the product actually looks like without my personal data leaking.
**Verified:** 2026-11-30T23:55:00Z
**Status:** passed (owner sign-off in 04-UAT.md carried forward)
**Re-verification:** Yes. Staleness refresh after Phase 5 code changes and the Phase 6 scrub.
**Repo state:** HEAD 871b1b2. Working tree changes are outside Phase 4 code: 02/03/05 VERIFICATION.md, `assets/tools.json`, `references/reopen.md`, `tests/test_setup_scripts.py`, untracked `.ignore`.

## Phase 5 regression check

| Phase 5 change | Phase 4 concern | Finding |
|----------------|-----------------|---------|
| `stages.py:28` adds `record` to ORDER; `:46` `UPSTREAM["record"] = ()`; `:47` timing upstream gains `record` | Non-VM runs must not need or wait on `record` | `required()` skips it unless `is_vm` (`stages.py:279-280`); `upstream_of` keeps only required idents. `test_stages.py:412` asserts `record` absent for `mockup` and `screenshots`; `:493` a stray `record` stage on a non-VM run validates and adds no row. |
| `stages.py:216-218,224-226` VM footage inputs for timing and compose | Screenshot compose inputs must still include the shot files | Screenshot branch intact at `stages.py:227-229` (`shots/shots.json`, `shots/plan.json`); `test_stages.py:329` passes (plan edit makes compose through deliver stale). |
| `stages.py:448-454` VM next actions | Screenshot compose action | VM branch only when `is_vm`; non-VM falls through to `_compose_action`. |
| `manifest.py:97-114` STAGE_NAMES gains `record` | Schema 3, leaks validation, schema 1/2 migration | `SCHEMA_VERSION = 3` unchanged (`manifest.py:81`); `validate_leaks` at `:330`; migration `:471-472` still adds `leaks: []`. `test_manifest.py` 40 tests OK. |
| SKILL.md grew (VM rules and allowed-tools) | decide, `shots.py web`, `capture_mac.py` must not be pre-approved; scan rules still present | Allowed-tools `SKILL.md:6-49`: shots/scan rules at `:35-37` only; 0 matches for decide, `shots.py web` or `capture_mac.py` in lines 1-50. Consent and scan rules at `SKILL.md:168,171-173`. |
| Privacy gate in VM mode | SC3 "every visual mode" | `review.py` and `frame_scan.py` and `deliver.py` contain no `visual_mode`/`is_vm`/`vm` branch: the scan gate is mode-independent. |

No regression found.

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | SC1: narrated video from real web screenshots, Playwright clean context, pan/zoom landing on the described screens | VERIFIED | `capture_web.cjs:154-161` (`newContext`, `deviceScaleFactor`, `timezoneId UTC`, `reducedMotion reduce`, `serviceWorkers block`). Re-ran `bash scripts/shots-pipeline-test.sh`: exit 0, `shots-pipeline: OK`; S1 hold ssim(to)=0.9977 vs ssim(from)=0.9010, S2 0.9973 vs 0.8674. Pan quality on live plans signed off in 04-UAT.md test 1. |
| 2 | SC2: same from macOS app screenshots, window-only `screencapture` | VERIFIED (recorded evidence + owner sign-off) | `capture_mac.py:172` runs `screencapture -x -o -t png -l<id>` only; `windows.js:17` `kCGWindowListOptionOnScreenOnly`; `preflight.sh:186` uses `windows.js`. Live `--mac` leg not re-run (constraint); 04-04 SUMMARY records two passes; 04-UAT.md tests 2 and 6 pass by owner. |
| 3 | SC3: before any delivery, in every visual mode, frames scanned and hits go to the user, never silently passed | VERIFIED | `review.py:374-376` calls `frame_scan.gate_reasons` unconditionally; `deliver.py:250-270` runs `review.py gate` first and writes nothing on refusal. Re-ran `bash scripts/fixture-pipeline-test.sh`: exit 0; planted email found as L01; refusals for verdict FAIL, other encode, undecided hit, hit marked mask, run.json/review.txt disagreement, missing scan, stale review, missing review.txt. Shots harness: leaky app flagged, blurred, rebuilt, scanned clean, delivered. |
| 4 | Scan covers every review beat frame, a 2 fps grid and every comp raster; leaks.json bound to encode sha256 | VERIFIED | `frame_scan.py:126-138` `expected_frames`; `:141-148` `comp_rasters` (SKIP_DIRS top level only, `:73`); `:470` writes `encode_sha256`. |
| 5 | Scanner failure exits 2 with no leaks.json | VERIFIED | `frame_scan.py:330` unlinks first; `:375` unlinks again on `ScanError`/OS error and returns 2. `test_frame_scan.py` 45 tests OK. |
| 6 | Gate refuses missing, stale, other-encode, other-coverage leaks.json or undecided hit | VERIFIED | `frame_scan.py:574-624` (`gate_reasons`: schema/engine, `encode_sha256`, mtime, frame coverage, `_run_json_reasons` at `:540`). Fixture harness refusals above. |
| 7 | decide writes run.json schema 3 with excerpt and text hash only; gate cross-checks run.json and review.txt | VERIFIED | `frame_scan.py:479` `excerpt`, `:486-530` `decide` (shape, encode sha, hit, `text_sha256` at `:517`); `:540` `_run_json_reasons`. Harness logs show `op…om (15 chars)` only. |
| 8 | Schema 1/2 run.json still open; review stage v2; screenshot compose inputs; series clips start with empty leaks | VERIFIED | `stages.py:60` review version 2; `test_stages.py:305` (review before scan is stale), `:329`; `test_manifest.py`, `test_series.py` (27 OK). |
| 9 | `shots.py web` vets targets: loopback http only, https public only, cross-origin refused | VERIFIED | `shots.py:251-296` (`vet_origin`, `vet_target`, `address_refused`); tests `test_shots.py:182-209,360,379,417,428,448`. |
| 10 | Compose moves only a wrapper div with one `fromTo` | VERIFIED | `shots.py:591` `tl.fromTo("#<prefix>-pan", ...)`; `:579` fades panels only. |
| 11 | 9:16 stacks context above focus in safe zone; 1:1 one panel | VERIFIED | Shots harness: `shape_guard` layout ok 9:16 and 1:1; 9:16 focus ssim 0.9997/0.9994, context 0.9982; 1:1 0.9997/1.0. |
| 12 | No zoom upscales source pixels; `upscale_clamped` recorded | VERIFIED | `shots.py:660`; `references/screenshots.md:69-71`. |
| 13 | `shots.py mask` blurs a box in place and records it | VERIFIED | `shots.py:714-745`; harness: `shots: blurred [1169, 637, 279, 53] in leaky`, then `delivered tidy-masked`. |
| 14 | `capture_mac.py` window-only, exit 4 with grant steps, app names only; preflight covers playwright/browser/screen-recording | VERIFIED | `capture_mac.py:40` `GRANT_STEPS`, `:184` exit 4 with steps; steps match `references/screenshots.md:97`; `preflight.sh:186`. |
| 15 | /brag-plus routes screenshot mode and the scan; CREDITS lists Playwright and browser; decide not pre-approved | VERIFIED | `SKILL.md:88,109,140` routing; `SKILL.md:35-37` only compose/mask/scan pre-approved; `test_skill_routing.py:225` pins decide/web/capture as must-ask. `CREDITS.md:130-131`. Plugin version is now 0.5.0 (`.claude-plugin/plugin.json:3`), superseding Phase 4's 0.4.0 by the Phase 6 release. |

**Score:** 15/15 truths verified, 0 present but behavior-unverified.

### Requirements Coverage

| Requirement | Source Plans | Description | Status | Evidence |
|-------------|--------------|-------------|--------|----------|
| SHOT-01 | 04-02, 04-04, 04-05 | Video from real web-app screenshots, pan/zoom | SATISFIED | Truths 1, 9-13; shots harness re-run. |
| SHOT-02 | 04-04, 04-05 | Video from real macOS-app screenshots, pan/zoom | SATISFIED (recorded evidence + owner UAT) | Truths 2, 14. |
| DELIV-07 | 04-01, 04-03, 04-05 | Frames scanned for emails, hostnames, tokens before delivery; hits flagged | SATISFIED | Truths 3-8; fixture and shots harnesses re-run. |

No orphaned requirements.

### Behavioral Spot-Checks and Probes

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| Targeted units | `venv/bin/python -m unittest discover -s tests -p "test_<x>.py"` for shots, frame_scan, manifest, stages, review, series, deliver, skill_routing | 44, 45, 40, 29, 55, 27, 28, 13 tests, all OK | PASS |
| Web screenshot pipeline, pixel checks, mask, 16:9/9:16 delivery | `bash scripts/shots-pipeline-test.sh` | exit 0, `shots-pipeline: OK` | PASS |
| Planted leak, gate refusals, accept path | `bash scripts/fixture-pipeline-test.sh` | exit 0, `fixture-pipeline: OK` | PASS |
| Repo leak guard | `bash scripts/leak-scan.sh` | `leak-scan: clean` | PASS |
| No network code in scan/capture helpers | grep http, urllib, socket, curl, fetch(, NSURLSession | 0 hits | PASS |
| decide not pre-approved | `test_skill_routing.py:225` + grep of SKILL.md lines 1-50 | OK, 0 matches | PASS |
| Live macOS capture (`test_capture_mac`, `--mac`) | not run (no live screen captures in this pass) | n/a | SKIP; owner UAT test 6 |

Full unit suite is run by the orchestrator, not here.

### Anti-Patterns Found

No `TBD`/`FIXME`/`XXX` debt markers in Phase 4 files (the only `XXX` hits are `mktemp` templates in the harnesses). No stubs.

| Item | Severity | Impact |
|------|----------|--------|
| 04-REVIEW Info IN-01..IN-04 still untouched | Info | Not blocking (unchanged from previous report). |
| `command -v python3` not pre-approved while `SKILL.md:79` and `references/planning.md:41` tell the model to run it before the venv exists | Info | Headless runs recovered; carried forward (the previous report's `SKILL.md:68` is now `:79`). |

### Deferred Items

None.

### Gaps Summary

No gaps and no regressions from Phase 5. The `record` stage and VM branches are gated on `is_vm`, the screenshot compose inputs are intact, schema stays 3, the privacy gate has no mode bypass, and decide is not pre-approved, which is now pinned by a standing test. Both maintainer harnesses pass on the current tree. The human items of the previous report were signed off by the owner in 04-UAT.md (6/6), so `human_verification` is empty. The three judgment-tier prohibitions remain non-authoritative LLM verdicts (not violated), listed in `unverified_prohibitions` for visibility. The two about decide were exercised by the owner in UAT test 3.

---

_Verified: 2026-11-30T23:55:00Z_
_Verifier: Claude (gsd-verifier)_
