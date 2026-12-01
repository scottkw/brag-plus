---
phase: 03-voice-choice-formats-and-series
verified: 2026-11-30T23:05:23Z
status: passed
score: 12/12 must-haves verified (3 by owner override)
covered_files:
  - .claude-plugin/marketplace.json
  - .claude-plugin/plugin.json
  - .planning/phases/03-voice-choice-formats-and-series/03-01-PLAN.md
  - .planning/phases/03-voice-choice-formats-and-series/03-01-SUMMARY.md
  - .planning/phases/03-voice-choice-formats-and-series/03-02-PLAN.md
  - .planning/phases/03-voice-choice-formats-and-series/03-02-SUMMARY.md
  - .planning/phases/03-voice-choice-formats-and-series/03-03-PLAN.md
  - .planning/phases/03-voice-choice-formats-and-series/03-03-SUMMARY.md
  - .planning/phases/03-voice-choice-formats-and-series/03-04-PLAN.md
  - .planning/phases/03-voice-choice-formats-and-series/03-04-SUMMARY.md
  - .planning/phases/03-voice-choice-formats-and-series/03-05-PLAN.md
  - .planning/phases/03-voice-choice-formats-and-series/03-05-SUMMARY.md
  - .planning/phases/03-voice-choice-formats-and-series/03-06-PLAN.md
  - .planning/phases/03-voice-choice-formats-and-series/03-06-SUMMARY.md
  - scripts/e2e-live-test.sh
  - scripts/fixture-pipeline-test.sh
  - scripts/series-player-test.sh
  - skills/brag-plus/SKILL.md
  - skills/brag-plus/assets/player/player.css
  - skills/brag-plus/assets/player/player.js
  - skills/brag-plus/scripts/audition.py
  - skills/brag-plus/scripts/deliver.py
  - skills/brag-plus/scripts/detect_site.py
  - skills/brag-plus/scripts/eleven.py
  - skills/brag-plus/scripts/encode.py
  - skills/brag-plus/scripts/manifest.py
  - skills/brag-plus/scripts/reopen.py
  - skills/brag-plus/scripts/review.py
  - skills/brag-plus/scripts/scaffold.py
  - skills/brag-plus/scripts/series.py
  - skills/brag-plus/scripts/shape_guard.py
  - skills/brag-plus/scripts/shapes.py
  - skills/brag-plus/scripts/stages.py
  - skills/brag-plus/scripts/wire_hero.py
covered_digest: "v4:sha256:9ae0995503c2e096ec42b2dd772ed3213bcb2a1ca0b0b0ad07e6ed9ecc0f4668"
behavior_unverified: 0
overrides_applied: 4
overrides:
  - must_have: "With ELEVENLABS_API_KEY set, the live session offers ElevenLabs, shows the warning and cost, and may audition"
    reason: "No key exists by owner decision OD-1; the path is proven against fixtures and a stdlib mock server. Owner explicitly accepted shipping the ElevenLabs path as mock-only (03-UAT.md test 5, result pass)."
    accepted_by: "project owner (03-UAT.md test 5)"
    accepted_at: "2026-11-29T22:56:49Z"
  - must_have: "SC3: square output is laid out for its shape"
    reason: "Square is a third row in the same shape table as 9:16, which is rendered, encoded and reviewed end to end in fixture-pipeline-test.sh; shape_guard, the crop gate and reopen bookkeeping have 1:1 unit tests. Owner accepted shipping without a rendered square."
    accepted_by: "project owner (chat, 2026-11-30: \"accept\")"
    accepted_at: "2026-11-30T23:30:00Z"
  - must_have: "SC4/SC5 routing in a live session (series branch, re-open entry)"
    reason: "series.py, the player and reopen.py are covered by unit tests, the series-player browser harness and the fixture re-open leg; test_skill_routing checks the router text. Owner accepted shipping without a live series/re-open session."
    accepted_by: "project owner (chat, 2026-11-30: \"accept\")"
    accepted_at: "2026-11-30T23:30:00Z"
  - must_have: "Judgment-tier prohibitions: no URL/domain/email on screen, narration, captions or end card; no mention of ElevenLabs without a key; audition only with the run's real first line via the production path"
    reason: "Owner confirmed the verifier's 'not violated' verdicts from what they saw in the 03-UAT.md checks (audition by ear, shapes, series player, ElevenLabs mock-only)."
    accepted_by: "project owner (chat, 2026-11-30: \"3 yes\")"
    accepted_at: "2026-11-30T23:40:00Z"
re_verification:
  note: "fingerprint refreshed after Phase 6 scrub (text-only)"
  previous_status: passed
  previous_score: 9/12
  reason: "Report went stale: Phases 4 and 5 edited 12 covered source files (manifest.py, stages.py, review.py, encode.py, scaffold.py, series.py, wire_hero.py, SKILL.md, plugin metadata, both harnesses)."
  gaps_closed:
    - "IN-01 series child slugs could collide for a near-limit parent slug (fixed series.py:203-207, test_series.py:191)"
    - "IN-02 cue id not pattern-checked in scaffold (fixed scaffold.py:33,271-272)"
    - "IN-03 series.py init unlinked a clips file at any path (fixed series.py:239-242, test_series.py:181)"
    - "IN-04 wire_hero.py plan --skill accepted and unused (removed; wire.md and all callers updated, no stale --skill caller left)"
  gaps_remaining: []
  regressions: []
coincidental_reliance_items: []
human_verification: []
---

# Phase 3: Voice choice, formats, and series Verification Report

**Phase Goal:** As a creator, I want to pick my voice by ear from Kokoro or ElevenLabs and render in any format or as a clip series, so that the video fits my site and my taste.
**Verified:** 2026-11-30T23:05:23Z (against HEAD 56e3d6b; SKILL.md:92 change in 083efc4 is VM-mode wording only, touches nothing Phase 3 relies on)
**Status:** human_needed
**Re-verification:** Yes. The previous report (passed, 9/12, 2026-11-29) went stale because Phases 4 and 5 edited 12 covered files. No gaps carried forward.
**Mode:** mvp (goal is a valid user story)

## What changed since the last report, and whether it broke Phase 3

I diffed every covered file from 0c7bf89 (the last report) to HEAD. All later-phase changes to Phase 3 code are additive or fix Phase 3's own open review items. **No regression found.**

| File | Later-phase change | Effect on Phase 3 |
|------|--------------------|-------------------|
| manifest.py | Schema 2 to 3 (`leaks: []`), `record` stage, migrate 1 and 2 to 3 (manifest.py:274, 449-473), runs `.gitignore` (512-515) | Schema-2 runs still open and migrate; reopen tests renamed 2 to 3 and pass |
| stages.py | `record` stage (VM only, skipped otherwise: stages.py:279-280), `timing` upstream adds `record`, `review` STAGE_VERSION 2 (stages.py:550) | Mock-up re-open unaffected: fixture-pipeline asserts 16 rows fresh and add-1:1 lists exactly 5 missing (fixture-pipeline-test.sh:296-308; orchestrator ran it green at HEAD). Reviews recorded before Phase 4 now show stale by design |
| review.py | Gate also requires frame_scan leaks.json and `leak_decision` lines (review.py:365-376) | Stricter; `crop: ok` gate for 9:16 and 1:1 unchanged (review.py:52) |
| encode.py | Per-stream duration and A/V skew check; loudnorm padding trimmed (encode.py:250-261, 196, 381) | Stricter delivery check; no effect on shapes or loudness targets |
| scaffold.py | Cue id pattern check (scaffold.py:33, 271-272) | Closes IN-02 |
| series.py | Child slug cut from parent part (series.py:203-207); clips file deleted only inside RUN (239-242); child `leaks: []` | Closes IN-01 and IN-03 |
| wire_hero.py | `plan --skill` removed | Closes IN-04; wire.md updated; grep finds no caller still passing `--skill` |
| SKILL.md | Screenshot, VM and privacy-scan rows and rules added | All Phase 3 routes and allowed-tools still present (see Key Links) |
| plugin.json, marketplace.json | Version 0.5.0, description extended | Phase 3 features still listed |

## Goal Achievement

### User Flow Coverage (MVP)

| Story step | Expected | Evidence at HEAD | Status |
|------------|----------|------------------|--------|
| Pick my voice by ear | Audition of 3-6 voices speaking the run's real first line, pick recorded | audition.py:2, 65 (`cues[0]`), cmd_lineup 181, cmd_make 236, cmd_pick 317; test_audition 17 OK; owner heard it (03-UAT test 1 pass) | VERIFIED |
| ...from Kokoro or ElevenLabs | ElevenLabs only with a key; cost and warning before a paid call | `eleven.py status` with key unset and blank: exit 4, "ElevenLabs is not configured." (run by me); eleven.py:572-576, 772-782, 482-500; test_eleven 37 OK | VERIFIED (keyed live path by owner override) |
| Render in any format | 16:9, 9:16, 1:1 each composed for its shape | shapes.py:13-34; shape_guard.py:104-113 canvas, 170 byte-identical voice; review.py:52 `crop: ok`; owner watched 16:9 and 9:16 (03-UAT test 2 pass) | VERIFIED for 16:9 and 9:16; 1:1 behavior-unverified |
| ...or as a clip series | Clip runs, loudness gate, tabbed player | series.py:40, 179, 407; player.js:39-58 (tabs, pause on switch), no `autoplay` in player.js or series.py; `bash scripts/series-player-test.sh` re-run by me: `series-player: OK`; owner (03-UAT test 3 pass) | VERIFIED |
| ...so it fits my site | Ask before wiring; nothing changes without yes | wire_hero.py:707 plan, 785 plan_id check, 836 apply, 853 base sha256 check, 153/818 symlink refusals; only `wire_hero.py plan *` in allowed-tools (SKILL.md:26); test_wire_hero 40 OK; owner (03-UAT test 4 pass) | VERIFIED |
| Change one thing later | Re-open a run, only affected stages re-run | reopen.py:120 open, 167 list, 181 plan; stages.py:158 inputs_for, 251 input_hash; test_reopen 16 OK, test_stages 29 OK; fixture re-open leg green at HEAD | VERIFIED |

### Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | SC1: with a key the user can choose ElevenLabs and sees characters, cost and a commercial warning before any generation | VERIFIED (mock) | eleven.py:772-782 exact `--approved-chars` gate (test_eleven.py:208), eleven.py:522 integer cost, eleven.py:75-76 fixed sentences, 482-494 unknown never commercial (test_eleven.py:333, 259); deliver.py:219-222 refuses unconfirmed ElevenLabs (test_deliver.py:491) |
| 2 | SC1: without the key ElevenLabs is not offered and Kokoro stays default | VERIFIED | exit 4 re-run by me; planning.md:7 routes on exit 4; SKILL.md:167 rule; test_audition.py:106 |
| 3 | SC2: user hears 3-6 voices speaking the real first line and picks one | VERIFIED | audition.py as above; 03-UAT test 1 owner pass |
| 4 | SC3: 16:9 and 9:16 laid out for their shape from one narration, never cropped | VERIFIED | shape_guard.py:104-113, 170, 195; review.py:52; test_shape_guard 26 OK, test_review 55 OK; 03-UAT test 2 owner pass |
| 5 | SC3: square output is laid out for its shape | PRESENT_BEHAVIOR_UNVERIFIED | shapes.py:34 row, formats.md:30, 60; gates tested; Phase 4 shots-pipeline gates and snapshots a generated 1:1 (shots-pipeline-test.sh:263) but no mock-up 1:1 was ever rendered or delivered |
| 6 | SC4: series gives several short clips plus a tabbed-player embed | VERIFIED | series.py:40, 179, 407; player.js unchanged since last report; browser harness re-run OK; test_series 27 OK |
| 7 | SC4/SC5 routing in a live session (series branch, re-open entry) | PRESENT_BEHAVIOR_UNVERIFIED | SKILL.md:59 re-open entry, SKILL.md:105 series branch, SKILL.md:145 player stage; test_skill_routing 13 OK (static); never driven live |
| 8 | SC4: asks before touching the repo; nothing changes unless yes | VERIFIED | wire_hero.py:785, 836, 853; apply not in allowed-tools (SKILL.md:26, 116); SKILL.md:170 rule |
| 9 | SC5: re-open a run, change one thing, only affected stages re-run | VERIFIED | reopen.py, stages.py as above; fixture-pipeline-test.sh:296-308 green at HEAD |
| 10 | With a key set, the live session offers ElevenLabs, shows warning and cost, may audition | PASSED (override) | Override: owner accepted the ElevenLabs path as mock-only (OD-1), accepted by project owner on 2026-11-29 (03-UAT.md test 5) |
| 11 | Owner decisions OD-1, OD-2, OD-3 honored | VERIFIED | Tests run only against tests/mock_eleven_server.py; player.js/css external, no inline script (series-player harness checks CSP); leak-scan in orchestrator gate green at HEAD |
| 12 | Plugin metadata advertises the Phase 3 features | VERIFIED | plugin.json:3 version 0.5.0 (bumped by later phases; the 0.3.0 value is superseded on purpose); plugin.json and marketplace.json descriptions list ElevenLabs, 16:9/9:16/square, series player, re-open, site-hero wiring |

**Score:** 10/12 truths verified (1 by override; 2 present, behavior-unverified)

### Prohibitions (ADR-550)

| Prohibition | Tier | Result |
|-------------|------|--------|
| No 9:16/square by crop, scale or letterbox | test | Enforced: shape_guard canvas check, review `crop: ok` gate; tests pass |
| No overwrite of a delivered file on re-delivery | test | Enforced: deliver.py:86-90 `free_base` `.rN`; SKILL.md re-open rule; tests pass |
| No paid ElevenLabs request before seen count and yes | test | Enforced: eleven.py:772-782; synth and `audition.py make` not pre-approved (SKILL.md:169) |
| No softening of the commercial warning; unknown plan never commercial | test | Enforced: eleven.py:75-76, 482-500; tests pass |
| No autoplay or auto-advance in the series player | test | Enforced: no `autoplay` in player.js or series.py; browser harness re-run OK |
| No repo change or git/deploy without yes to the exact diff | test | Enforced: plan_id and sha256 binding, apply not pre-approved |
| No URL/domain/email on screen, narration, captions or end card | judgment | `unverified-prohibition — human review recommended`. Non-authoritative verdict: not violated, and now additionally guarded by Phase 4's frame_scan gate in review.py:365-376 |
| No mention or offer of ElevenLabs when no key | judgment | `unverified-prohibition — human review recommended`. Non-authoritative verdict: not violated at runtime (exit 4 routing). Static plugin/skill descriptions mention the optional voice regardless of key |
| Audition only with the run's real first line via the production path | judgment | `unverified-prohibition — human review recommended`. Non-authoritative verdict: not violated (audition.py:65 uses `cues[0]`) |

### Required Artifacts

| Artifact | Status | Details |
|----------|--------|---------|
| shapes.py, shape_guard.py | VERIFIED | Unchanged since last report; wired into scaffold/encode/review/deliver |
| manifest.py, stages.py, reopen.py | VERIFIED | Extended to schema 3 by Phase 4/5; Phase 3 behavior intact (tests, fixture re-open leg) |
| eleven.py, audition.py, tests/mock_eleven_server.py | VERIFIED | Unchanged code; tests pass |
| series.py, assets/player/player.js, player.css | VERIFIED | series.py hardened (IN-01, IN-03); player unchanged; harness OK |
| detect_site.py, wire_hero.py | VERIFIED | `--skill` dropped (IN-04); tests pass |
| references formats, reopen, voice, series, wire | VERIFIED | Present and routed from SKILL.md |

### Key Link Verification

| From | To | Status |
|------|----|--------|
| SKILL.md allowed-tools | reopen.py, eleven.py status/voices/estimate, audition.py lineup/play/pick, series.py, detect_site.py, wire_hero.py plan, shape_guard.py | WIRED (SKILL.md:11-34) |
| SKILL.md router | reopen.md (line 59), series.md (105), formats.md (114), wire.md (116) | WIRED |
| review.py gate | crop line for 9:16/1:1, plus frame_scan (Phase 4) | WIRED |
| deliver.py | review gate, manifest elevenlabs.commercial_ack | WIRED (deliver.py:219) |
| manifest.py | stages.py input_hash | WIRED |
| wire.md | wire_hero.py plan without `--skill` | WIRED (no stale caller in skills/, scripts/, tests/) |

### Behavioral Spot-Checks (run by me at HEAD)

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| Phase 3 unit modules | `venv/bin/python -m unittest discover -s tests -p "test_<x>.py"` for audition, eleven, series, reopen, stages, manifest, shape_guard, review, wire_hero, detect_site, deliver, encode, scaffold, skill_routing | 383 tests, all OK | PASS |
| Keyless ElevenLabs | `eleven.py status` with key unset, then blank | exit 4, "ElevenLabs is not configured." | PASS |
| Series player in a browser | `bash scripts/series-player-test.sh` | `series-player: OK` | PASS |
| Lint | `venv/bin/ruff check --select E,F,W,I,B,UP,ANN --target-version py310 .` | All checks passed | PASS |
| Full suite, fixture-pipeline, plugin validate, leak-scan | (orchestrator gate at HEAD) | 920 tests, all green | not re-run per instruction |

### Requirements Coverage

All eight Phase 3 IDs are mapped to Phase 3 in REQUIREMENTS.md (lines 121-147) and marked Complete. None orphaned.

| Requirement | Status | Evidence |
|-------------|--------|----------|
| VOICE-02 | SATISFIED (mock; live by owner override) | truths 1, 2, 10 |
| VOICE-03 | SATISFIED | truth 3; 03-UAT test 1 |
| VOICE-04 | SATISFIED (mock) | truth 1; eleven.py:75-76, 522, 772-782 |
| RUN-03 | SATISFIED | truth 9; fixture re-open leg green at HEAD |
| RUN-05 | SATISFIED for 16:9 and 9:16; square NEEDS HUMAN | truths 4, 5 |
| RUN-06 | SATISFIED (live routing NEEDS HUMAN) | truths 6, 7 |
| DELIV-05 | SATISFIED | truth 6; harness re-run |
| DELIV-06 | SATISFIED | truth 8 |

### Anti-Patterns Found

No TBD/FIXME/XXX/TODO/HACK markers in the covered Phase 3 scripts, player assets, SKILL.md or Phase 3 references.

| File | Line | Item | Severity |
|------|------|------|----------|
| series.py | 6 | Docstring still says each clip is "a schema-2 run" (it is schema 3 now) | Info |
| references/series.md | 33 | Same stale "schema-2 run" wording | Info |
| reopen.py | 123 | Comment says the write "stores a migrated schema 2" (schema 3 now) | Info |
| series.py | 413 | Series transcripts not hash-tied to delivered captions (T-03-17, carried) | Info |
| eleven.py | retry | Paid POST retries on 429 assuming unbilled; unverified live (carried) | Info |

Previous Info items IN-01 to IN-04 are closed at HEAD.

### Human Verification Required

03-UAT.md's five owner checks (audition by ear, 16:9/9:16 shapes, series player, wiring diff, ElevenLabs mock-only acceptance) all passed on 2026-11-29 and still hold: none of the code they depended on changed in a way that affects what the owner saw (player unchanged; encode change is a duration trim; wire change only drops an unused flag). Check 5 is carried as an override for truth 10.

Still open, because 03-UAT.md never covered them:

1. **Square mock-up end to end** (truth 5). Run a 16:9 + 1:1 mock-up job through delivery and look at the square cut, or accept as-is.
2. **Series and re-open routing in a live session** (truth 7). Run /brag-plus for a series, and again in a project with an earlier run, or accept as-is.
3. **Judgment-tier prohibitions** (three items in the Prohibitions table). Confirm the non-authoritative "not violated" verdicts.

To accept 1 or 2 without a live run, add to the frontmatter `overrides:`:

```yaml
  - must_have: "SC3: square output is laid out for its shape"
    reason: "<why accepting without a rendered square is fine>"
    accepted_by: "<owner>"
    accepted_at: "<ISO timestamp>"
  - must_have: "SC4/SC5 routing in a live session (series branch, re-open entry)"
    reason: "<why>"
    accepted_by: "<owner>"
    accepted_at: "<ISO timestamp>"
```

### Gaps Summary

No gaps and no regressions. Every Phase 3 requirement is still met at HEAD with file:line evidence; later phases only tightened Phase 3 code (stricter review and encode gates, schema 3 with migration) and closed its four open review items. The previous report's frontmatter said `passed` while it listed three behavior-unverified truths. One of them (keyed ElevenLabs) has explicit owner acceptance in 03-UAT.md and is now an override. The other two (square mock-up, live series/re-open routing) were never put to the owner, so the status is `human_needed`, not `passed`.

---

_Verified: 2026-11-30T22:46:06Z_
_Verifier: Claude (gsd-verifier)_
