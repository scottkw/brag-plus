---
phase: 02-first-narrated-video-mock-up-kokoro
verified: 2026-11-30T12:00:00Z
status: passed
score: 5/5 must-haves verified
covered_files:
  - .claude-plugin/marketplace.json
  - .claude-plugin/plugin.json
  - .planning/phases/02-first-narrated-video-mock-up-kokoro/02-01-PLAN.md
  - .planning/phases/02-first-narrated-video-mock-up-kokoro/02-01-SUMMARY.md
  - .planning/phases/02-first-narrated-video-mock-up-kokoro/02-02-PLAN.md
  - .planning/phases/02-first-narrated-video-mock-up-kokoro/02-02-SUMMARY.md
  - .planning/phases/02-first-narrated-video-mock-up-kokoro/02-03-PLAN.md
  - .planning/phases/02-first-narrated-video-mock-up-kokoro/02-03-SUMMARY.md
  - .planning/phases/02-first-narrated-video-mock-up-kokoro/02-04-PLAN.md
  - .planning/phases/02-first-narrated-video-mock-up-kokoro/02-04-SUMMARY.md
  - .planning/phases/02-first-narrated-video-mock-up-kokoro/02-05-PLAN.md
  - .planning/phases/02-first-narrated-video-mock-up-kokoro/02-05-SUMMARY.md
  - .planning/phases/02-first-narrated-video-mock-up-kokoro/02-06-PLAN.md
  - .planning/phases/02-first-narrated-video-mock-up-kokoro/02-06-SUMMARY.md
  - .planning/phases/02-first-narrated-video-mock-up-kokoro/02-07-PLAN.md
  - .planning/phases/02-first-narrated-video-mock-up-kokoro/02-07-SUMMARY.md
  - CREDITS.md
  - README.md
  - scripts/e2e-live-test.sh
  - scripts/fixture-pipeline-test.sh
  - skills/brag-plus/SKILL.md
  - skills/brag-plus/assets/embed.template.html
  - skills/brag-plus/assets/kokoro-requirements.lock
  - skills/brag-plus/assets/tools.json
  - skills/brag-plus/scripts/cues.py
  - skills/brag-plus/scripts/deliver.py
  - skills/brag-plus/scripts/encode.py
  - skills/brag-plus/scripts/fetch_site.py
  - skills/brag-plus/scripts/frame_scan.py
  - skills/brag-plus/scripts/hf.sh
  - skills/brag-plus/scripts/install.sh
  - skills/brag-plus/scripts/manifest.py
  - skills/brag-plus/scripts/ocr.js
  - skills/brag-plus/scripts/preflight.sh
  - skills/brag-plus/scripts/review.py
  - skills/brag-plus/scripts/scaffold.py
  - skills/brag-plus/scripts/shapes.py
  - skills/brag-plus/scripts/synth.py
  - skills/brag-plus/scripts/timing.py
  - tests/test_deliver.py
  - tests/test_review.py
covered_digest: "v4:sha256:bea65575423d42599e59856a6d9a6873fc54e8249a0ebb314144483c6f411299"
behavior_unverified: 0
overrides_applied: 1
overrides:
  - must_have: "Marketplace-installed data-dir id observed (brag-plus-brag-plus) in a fresh logged-in profile"
    reason: "Needs a browser OAuth login to a fresh profile; all evidence used --plugin-dir (id brag-plus-inline). Every script takes --data as an argument and SKILL.md uses ${CLAUDE_PLUGIN_DATA}, so nothing hardcodes the id. Accepted as unverified."
    accepted_by: "owner"
    accepted_at: "2026-11-29T18:00:00Z"
re_verification:
  note: "fingerprint refreshed after Phase 6 scrub (text-only); also absorbs the pre-Phase-6 one-line VM-03 wording fix in README.md/SKILL.md (083efc4) and the tools.json venv needed_for kokoro->all fix (strengthens SETUP-03)"
  previous_status: passed
  previous_score: 5/5
  gaps_closed: []
  gaps_remaining: []
  regressions: []
---

# Phase 2: First narrated video (mock-up + Kokoro) Verification Report

**Phase Goal:** As a developer with a project, I want one `/brag-plus` run to produce a narrated mock-up video as a web-ready MP4 with poster, captions, and embed snippet, so that I get a hero video without hand-assembling a pipeline.
**Verified:** 2026-11-30 (against HEAD a5bfe35)
**Status:** passed
**Re-verification:** Yes. The 2026-11-29 report went stale because Phases 3, 4 and 5 edited 18 of its covered files (1,780 insertions, 160 deletions in those files since 2b52bd6). This report re-checks every Phase 2 truth and requirement against HEAD and re-fingerprints the result.

## What later phases changed in Phase 2's files, and whether it regressed anything

| Change (phase) | Files | Effect on Phase 2 | Verdict |
|---|---|---|---|
| Per-shape pipeline: `shapes.py` table, `--shape` on scaffold/encode/review/deliver (3) | `shapes.py:13-23`, `scaffold.py`, `encode.py`, `review.py`, `deliver.py` | 16:9 is the default everywhere and keeps the unsuffixed Phase 2 paths (`comp/`, `render/master.mp4`, `encode/`, `review/`, `deliver/<name>.*`; `shapes.py:14-23`). Encode still checks 1920x1080 30 fps for 16:9 (`encode.py:162-179` via the shape row). | No regression |
| `encode.py --target-lufs` for series (3) | `encode.py:191-195, 538-548` | Default stays -16.0 (`encode.py:45`); `verify` still enforces the -18..-14 window and TP <= -1.5 (`encode.py:239-242`). New per-stream duration and A/V skew checks (`encode.py:250-261`) and an `atrim`/`-t` cut of loudnorm padding make the gate stricter. | No regression (stricter) |
| Review gate adds frame privacy scan and `crop: ok` (3, 4) | `review.py:360-378`, `frame_scan.py:574-640` | All CR-01 bindings remain (`review.py:288` sha256 vs encode.json, `:324`/`:345` freshness, `:364` blank acks, `:378` PASS). Added: `leaks.json` bound to the encode and one `leak_decision` per hit. `crop: ok` is required only for non-16:9 (`review.py:360`). OCR is Apple Vision via `osascript` (`frame_scan.py:166-167`, built in), so mock-up mode needs no new install. | No regression (stricter) |
| ElevenLabs plan check before delivery (3) | `deliver.py:193-226, 244-247` | Returns no refusal and no extra credit when `voice/durations.json` provider is not `elevenlabs` (`deliver.py:203-206`), so a Kokoro run is unaffected. | No regression |
| Embed gets `width`/`height` from the shape (3) | `assets/embed.template.html:7`, `deliver.py:336-345` | Still click-to-play `controls preload="metadata" playsinline poster=...`, one default captions track, credit figcaption (`embed.template.html:7-11`). | No regression |
| Registry/preflight/install gain screenshots and VM rows (4, 5) | `tools.json`, `preflight.sh`, `install.sh` | Mock-up + Kokoro selects exactly the 14 Phase 2 rows (spot-check below); new rows are `needed_for` `screenshots-*` or `vm` only. Helpers now resolve from the script's own folder, not `--skill` (`preflight.sh:36-42`): safer. `install.sh` still installs one id per call (`install.sh:2-3`). | No regression |
| `manifest.py` schema 1 to 3 with migration (3, 4) | `manifest.py:81, 119-129, 439-473` | Interview still 8 items; `format` became `formats` (list) with in-place migration of old run.json (`manifest.py:443-444`). | No regression |
| `cues.py` gains `leak_matches` for the frame scan (4) | `cues.py:127-187` | Additive; fact-citation checks untouched (`cues.py:249-251`). | No regression |
| `scaffold.py` adds a cue-id pattern check (3) | `scaffold.py:33, 271-272` | Stricter input validation only. | No regression |
| SKILL.md / harness scripts rewritten for new modes (3-5) | `SKILL.md`, `scripts/e2e-live-test.sh`, `scripts/fixture-pipeline-test.sh` | All Phase 2 rules survive (lines below). e2e delivered-MP4 duration check moved into `verify_delivered` with a documented 0.1 s tolerance (`e2e-live-test.sh:160-168`); `/brag`-absence and other-plugin-path checks remain (`e2e-live-test.sh:117-120`). | No regression |

## Goal Achievement

### Observable Truths (ROADMAP success criteria)

| # | Truth | Status | Evidence at HEAD |
|---|-------|--------|------------------|
| 1 | With /brag absent: interview with defaults, missing tools for mode+voice shown before work, one yes per install with size, declining one does not block others | VERIFIED | Interview of 8 items with a default each: `references/planning.md:9-20`, `SKILL.md:83`. Preflight before work: `SKILL.md:101`, read-only `preflight.sh:2`. One AskUserQuestion per tool, `Install (<size label>)` / `Skip`, never all-at-once, nothing on silence: `references/setup.md:32-48`. `install.sh` is one id per call (`install.sh:2-3`) and absent from `allowed-tools` (`SKILL.md:6-48`; rule `SKILL.md:164`). Pre-approved `hf.sh` refuses `tts` and `browser` (except `path`) unless `BRAG_PLUS_INSTALLING=1` (`hf.sh:31`; set only at `install.sh:187`). A skipped tool never blocks others: `SKILL.md:84`, `setup.md:84+`. Own files only: `SKILL.md:61, 158`; no `dependencies` key in either manifest (grep count 0). `test_hf` 6/6 and `test_setup_scripts` 70/70 pass. Interactive TUI check from 02-07 carried (setup.md one-tool rules unchanged in substance). |
| 2 | Offline Kokoro voice-over, no API key, in a skill-managed Python 3.12 env regardless of system Python | VERIFIED | `install.sh:121` `uv venv --python 3.12`, `:123-124` hash-locked `--require-hashes --only-binary :all:`. `synth.py:64-65` refuses model files off their sha256 pins. Kokoro is the default and ElevenLabs is offered only when a key exists (`SKILL.md:87, 157, 167`). Spot-check: data-dir venv is Python 3.12.16 while system `python3` is 3.15.2. `test_synth` 14/14 pass. synth.py unchanged since Phase 2. |
| 3 | Narration from a facts file, every line cites a fact; lines land on their visuals; any length (40 s ok); series suggested above ~45 s | VERIFIED | `cues.py:249-251` refuses a cue with no fact ID or an unknown one. `timing.py` (unchanged since Phase 2) places cues with the voice as the clock. No cap and the ~45 s series suggestion: `references/length-and-series.md:6-7`, `SKILL.md:156`. `test_cues` 22/22 and `test_timing` 37/37 pass. |
| 4 | Mock-up HTML/GSAP with music ducked under the voice and faded at the end, plus WebVTT matching narration | VERIFIED | Duck/fade lane: `timing.py:337-349` (ramp to duck at each cue start, fade to 0 at `video_end`). VTT: `timing.py:303-325`. Scaffold builds `comp/index.html` with vendored GSAP sha256-pinned (`scaffold.py:27-28`). `deliver.py:138` refuses a VTT older than `timing.json`; caption text leak scan `deliver.py:94-106`. `test_scaffold` 20/20 pass; fixture pipeline green on HEAD per orchestrator. |
| 5 | Delivery refuses until final-encode frames reviewed and passed; then H.264 MP4 (faststart, -16 LUFS, metadata stripped), WebP + JPEG posters, click-to-play snippet with poster, captions track, music credit | VERIFIED | Gate runs before any write (`deliver.py:248-270`), bound to the encode (`review.py:288`), fresh (`:324, :345`), blank acks (`:364`), privacy scan (`:374`), PASS (`:378`). `deliver.py:109-141` re-runs `encode.py verify` on the shipped MP4 and checks both poster hashes; `:325` never overwrites; `:330` delivered MP4 must equal the reviewed sha. Encode: faststart + moov-before-mdat (`encode.py:233-237, 384`), loudness window (`:239-242`, target `:45`), tag allow-list strip (`:266`, encoder blanked `:368-370`). Snippet: `embed.template.html:7-11`. `test_review` 55/55, `test_deliver` 28/28, `test_encode` 24/24 pass (swapped MP4, poster, stale VTT, URL-in-VTT refusals included). |

**Score:** 5/5 truths verified (0 present, behavior-unverified). Truth 5's refusal invariant is behavior-dependent and is exercised by named passing tests in `test_review` and `test_deliver`, so it counts as VERIFIED.

### Required Artifacts

| Artifact | Status | Details |
|----------|--------|---------|
| `skills/brag-plus/SKILL.md` | VERIFIED | single `allowed-tools` block, no bare Bash, no `install.sh`; Phase 2 rules at lines 61, 83-89, 156-167 |
| `skills/brag-plus/scripts/*.py`, `*.sh` (Phase 2 set + `shapes.py`, `frame_scan.py`, `ocr.js` now on the delivery path) | VERIFIED | present, substantive, 351 tests in the 12 Phase 2 modules pass; ruff clean |
| `assets/tools.json`, `assets/kokoro-requirements.lock`, `assets/embed.template.html` | VERIFIED | Phase 2 rows unchanged in selection; hash-locked closure; snippet complete |
| `.claude-plugin/plugin.json`, `marketplace.json` | VERIFIED | now 0.5.0, still no `dependencies` key |
| `CREDITS.md`, `README.md` | VERIFIED | runtime tools and music credits present (later phases appended) |
| `scripts/e2e-live-test.sh`, `fixture-pipeline-test.sh` | VERIFIED | Phase 2 delivered-file checks retained; fixture pipeline green on HEAD per orchestrator; live e2e not re-run (instructed) |

### Key Link Verification

| From | To | Status | Details |
|------|----|--------|---------|
| deliver.py | review.py gate | WIRED | `deliver.py:248-270`, gate runs first, refusal writes nothing |
| review.py gate | encode.json / web.mp4 sha256 | WIRED | `review.py:269-288` |
| review.py gate | frame_scan.py leaks.json | WIRED | `review.py:366-376` -> `frame_scan.py:574` |
| deliver.py | encode.py verify, poster hashes | WIRED | `deliver.py:109-141` |
| deliver.py | composed audio credits | WIRED | `deliver.py:144-190` |
| encode/review/deliver/scaffold | shapes.py | WIRED | each loads `shapes.py` by path; 16:9 rows map to Phase 2 folders |
| SKILL.md | stage scripts | WIRED | every named script exists with a matching `allowed-tools` rule or a deliberate omission |

### Data-Flow Trace (Level 4)

| Artifact | Data | Source | Real data | Status |
|----------|------|--------|-----------|--------|
| embed snippet | poster/video/captions/credit | `deliver.py:336-345` from copied files and `composed_credits` | yes | FLOWING |
| review gate | required frame list | recomputed from `timing.json` + `encode.json` (`review.py:138, 269-307`) | yes | FLOWING |

### Behavioral Spot-Checks (run now)

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| Phase 2 unit modules | `venv/bin/python -m unittest discover -s tests -p "test_<m>.py"` for hf, setup_scripts, cues, manifest, synth, timing, scaffold, encode, review, deliver, fetch_site, skill_routing | 6, 70, 22, 40, 14, 37, 20, 24, 55, 28, 22, 13 tests, all OK (351) | PASS |
| Mock-up preflight selects only Phase 2 tools | `bash skills/brag-plus/scripts/preflight.sh --data <brag-plus-inline> --skill ... --mode mockup --voice kokoro` | 14 rows (platform..chrome), no screenshots/VM rows, `missing=0` | PASS |
| Managed Python independent of system | `<data>/venv/bin/python --version`; `python3 --version` | 3.12.16 vs 3.15.2 | PASS |
| Lint | `venv/bin/ruff check --select E,F,W,I,B,UP,ANN --target-version py310 .` | All checks passed | PASS |
| Full suite, fixture pipeline, `plugin validate --strict`, leak-scan | run by orchestrator on HEAD | 920 tests OK, fixture-pipeline OK, validate passed, leak-scan clean | PASS (reported, not re-run per instruction) |

### Probe Execution

No `probe-*.sh` declared or present. SKIPPED.

### Requirements Coverage

All 17 IDs mapped to Phase 2 in `.planning/REQUIREMENTS.md:111-149` (all marked Complete). None orphaned.

| Requirement | Status | Evidence at HEAD |
|-------------|--------|------------------|
| PKG-02 | SATISFIED | no `dependencies` in `plugin.json`/`marketplace.json`; `SKILL.md:61, 158`; e2e asserts no `/brag` skill and no other-plugin paths (`e2e-live-test.sh:117-120`); marketplace data-dir id carried as override |
| SETUP-01 | SATISFIED | preflight before work, mode+voice rows (`SKILL.md:101`, `preflight.sh:311-313`); spot-check above |
| SETUP-02 | SATISFIED | `setup.md:32-48`, `install.sh:2-3`, `hf.sh:31`, `SKILL.md:164-165` |
| SETUP-03 | SATISFIED | `install.sh:121-124`; 3.12.16 venv vs 3.15.2 system |
| RUN-01 | SATISFIED | 8-item interview (`planning.md:9-20`), validated `manifest.py:119-129, 223-253` |
| RUN-02 | SATISFIED | `cues.py:249-251` |
| RUN-04 | SATISFIED | `length-and-series.md:6-7`, `SKILL.md:156` |
| VOICE-01 | SATISFIED | offline Kokoro, hash-pinned model (`synth.py:64-65`), no key needed |
| VOICE-05 | SATISFIED | `timing.py` place (unchanged), `test_timing` |
| VOICE-06 | SATISFIED | `timing.py:337-349` duck and fade lane |
| VOICE-07 | SATISFIED | `timing.py:303-325` VTT; `deliver.py:138` freshness |
| MOCK-01 | SATISFIED | `scaffold.py` + `references/compose.md`; `test_scaffold` |
| DELIV-01 | SATISFIED | `review.py:269-378`, `deliver.py:248-270, 330` |
| DELIV-02 | SATISFIED | `encode.py:45, 233-242, 266, 368-384` |
| DELIV-03 | SATISFIED | WebP + JPEG posters, hashes checked `deliver.py:130-136` |
| DELIV-04 | SATISFIED | `embed.template.html:7-11` |
| DELIV-08 | SATISFIED | tag allow-list and encoder blanked (`encode.py:34-44, 266, 368-370`); `verify` re-run at delivery |

### Anti-Patterns Found

None. `TBD|FIXME|XXX` over SKILL.md, the Phase 2 scripts, `shapes.py`, `frame_scan.py` and both harness scripts: only `mktemp ...XXXXXX` templates. Ruff clean.

Info (not a gap): the ROADMAP goal does not match the strict MVP user-story pattern (`user-story.validate` reports it needs ", I want to [capability],"; the goal reads "I want one `/brag-plus` run to produce..."). The role, capability and outcome are unambiguous and the prior verification proceeded on the same wording, so this report verifies the outcome clause. A one-word goal edit ("I want to run `/brag-plus` once to produce...") would make the validator pass.

### Human Verification Required

None. The marketplace-installed data-dir id stays an accepted override (frontmatter).

### Gaps Summary

No gaps and no regressions. Every change later phases made to Phase 2's files keeps 16:9 on Phase 2's paths and defaults, and the review/delivery gates only got stricter (privacy scan, per-stream duration, A/V skew). The mock-up + Kokoro tool set is unchanged, per-tool install confirmation is intact, and all 17 Phase 2 requirements hold at HEAD with the file:line evidence above.

---

_Verified: 2026-11-30_
_Verifier: Claude (gsd-verifier)_
