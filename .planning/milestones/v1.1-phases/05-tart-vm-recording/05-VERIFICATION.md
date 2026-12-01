---
phase: 05-tart-vm-recording
verified: 2026-11-30T23:55:00Z
status: passed
score: 5/5 roadmap success criteria verified (SC1-4 live by the owner-present smoke test plus stubs; SC5 web-in-VM by recipe, base-golden support and routing; Linux moved to v2); 8/8 requirements satisfied
covered_files: [".claude-plugin/marketplace.json", ".claude-plugin/plugin.json", ".planning/phases/05-tart-vm-recording/05-01-PLAN.md", ".planning/phases/05-tart-vm-recording/05-01-SUMMARY.md", ".planning/phases/05-tart-vm-recording/05-02-PLAN.md", ".planning/phases/05-tart-vm-recording/05-02-SUMMARY.md", ".planning/phases/05-tart-vm-recording/05-03-PLAN.md", ".planning/phases/05-tart-vm-recording/05-03-SUMMARY.md", ".planning/phases/05-tart-vm-recording/05-04-PLAN.md", ".planning/phases/05-tart-vm-recording/05-04-SUMMARY.md", ".planning/phases/05-tart-vm-recording/05-05-PLAN.md", ".planning/phases/05-tart-vm-recording/05-05-SUMMARY.md", ".planning/phases/05-tart-vm-recording/05-06-PLAN.md", ".planning/phases/05-tart-vm-recording/05-06-SUMMARY.md", ".planning/phases/05-tart-vm-recording/05-07-PLAN.md", ".planning/phases/05-tart-vm-recording/05-07-SUMMARY.md", ".planning/phases/05-tart-vm-recording/05-08-PLAN.md", ".planning/phases/05-tart-vm-recording/05-08-SUMMARY.md", ".planning/phases/05-tart-vm-recording/05-UAT.md", "CREDITS.md", "README.md", "scripts/vm-pipeline-test.sh", "skills/brag-plus/SKILL.md", "skills/brag-plus/assets/composition/scene-footage.skeleton.html", "skills/brag-plus/assets/cursor.svg", "skills/brag-plus/assets/tools.json", "skills/brag-plus/references/planning.md", "skills/brag-plus/references/setup.md", "skills/brag-plus/references/vm-golden.md", "skills/brag-plus/references/vm-grants.md", "skills/brag-plus/references/vm-post.md", "skills/brag-plus/references/vm-scenes.md", "skills/brag-plus/scripts/display.js", "skills/brag-plus/scripts/encode.py", "skills/brag-plus/scripts/install.sh", "skills/brag-plus/scripts/manifest.py", "skills/brag-plus/scripts/preflight.sh", "skills/brag-plus/scripts/stages.py", "skills/brag-plus/scripts/vm/build-helpers.sh", "skills/brag-plus/scripts/vm/check-guards.sh", "skills/brag-plus/scripts/vm/doctor.sh", "skills/brag-plus/scripts/vm/golden.sh", "skills/brag-plus/scripts/vm/hold.sh", "skills/brag-plus/scripts/vm/lib.sh", "skills/brag-plus/scripts/vm/scene-lib.sh", "skills/brag-plus/scripts/vm/session.sh", "skills/brag-plus/scripts/vm/tartw.sh", "skills/brag-plus/scripts/vm_compose.py", "skills/brag-plus/scripts/vm_footage.py", "skills/brag-plus/scripts/vm_grants.py", "skills/brag-plus/scripts/vm_release.py", "skills/brag-plus/scripts/vm_takes.py", "skills/brag-plus/vm/scenes/finder.sh", "skills/brag-plus/vm/scenes/textedit.sh", "skills/brag-plus/vm/swift/demo-input.swift", "skills/brag-plus/vm/swift/record-window.swift", "tests/test_skill_routing.py", "tests/test_vm_golden.py", "tests/test_vm_session.py", "tests/test_vm_takes.py", "tests/vm_session_stubs.py"]
covered_digest: "v4:sha256:64c83aa550d2df0c8b738e39255fe1547d8fdae62370164cae80be3af53447b5"
behavior_unverified: 0
overrides_applied: 0
re_verification:
  note: "fingerprint refreshed after Phase 6 scrub (text-only; README restructured, VM-03 cite README.md:15 now at README.md:148-150); also absorbs the tools.json venv needed_for kokoro->all fix"
  previous_status: human_needed
  previous_score: 4/4 in-phase success criteria (stub level), live pending
  gaps_closed:
    - "Smoke 1-6 and 9 (preflight/doctor, identity+recorder+driver, host Screen Recording grant, golden to human stop + guest grant, clone->drive->record, file+cleanup, judgment prohibitions) passed live per 05-UAT.md; removed from human_verification"
    - "VM-03 routing: SKILL.md:92, references/planning.md:15 and README.md:15 no longer say web-in-VM is out of this version; they offer recording a web app in the VM's Safari from a base golden and point to vm-scenes.md (found in this re-verify, fixed in the working tree)"
  gaps_remaining: []
  regressions: []
---

# Phase 5: Tart VM recording Verification Report

**Phase Goal:** As a developer, I want to describe a demo in plain words and get a real recording of my app running in a Tart VM, so that the video shows the live product instead of a mock-up.
**Mode:** mvp (user story valid; outcome clause = "the video shows the live product instead of a mock-up")
**Verified:** 2026-11-30T23:55:00Z
**Status:** passed
**Re-verification:** Yes. Delta re-verify after the live smoke-test fixes (`git diff 2ccf874..HEAD -- skills scripts tests`, commits 2291edf, 14aa0a3, 72ed57a, b27a316, a5bfe35), plus the uncommitted VM-03 routing fix in SKILL.md, planning.md and README.md.
**Constraint honoured:** I ran no real tart, VM, keychain, codesign or grant commands. Live evidence comes from the owner-present smoke test (05-UAT.md, status passed, steps 1-6 and 9).

## User Flow Coverage (MVP)

| Step of the story | Expected | Evidence | Status |
|---|---|---|---|
| Describe a demo in plain words | Interview offers VM mode | `planning.md:15` Visual mode row: a macOS app, or a web app in the VM's Safari from a base golden; `SKILL.md:92` says the same | VERIFIED |
| Claude scripts it | scene.sh on scene-lib.sh after recon | vm-scenes.md (incl. "A web app in the VM"); scene-lib.sh `open_app` parses both lsappinfo forms; textedit.sh exemplar ran live (UAT 5) | VERIFIED (live) |
| Drives a macOS app in a Tart VM clone | clone of golden, driver over SSH | UAT 5: take 2 scene-exit=0, both beats, window placed at (160,90), typed line, cmd+S saved | VERIFIED (live) |
| Records it | SCK window recorder, Tart window only | UAT 5-6: 16.7 s, 3200x1856 h264, 0 blank frames, take.json ok, scale 2.5 (after 72ed57a) | VERIFIED (live) |
| Builds a narrated video from the footage | normalize -> align -> compose -> encode -> deliver | Synthetic take through `vm-pipeline-test.sh` and pixel render tests (orchestrator ran green on HEAD); not run on the real take (UAT 7, owner choice) | VERIFIED (synthetic); residual note |
| Outcome: video shows the live product | a real take of the real app | real take recorded live (UAT 5-6) | VERIFIED for capture; residual note for post |

## Goal Achievement

### Observable Truths (ROADMAP success criteria)

| # | Truth | Status | Evidence |
|---|---|---|---|
| 1 | User is guided step by step through the manual macOS grants and told when re-confirmation is due | ✓ VERIFIED (live) | UAT 3: request denied, owner switched RecordWindow on, request exit 0, due date 2026-12-30 shown, grant survived a rebuild. UAT 4: golden reached exit 10, owner switched sshd-keygen-wrapper on, grants-verify passed. Delta: the guest step names macOS 27's "Device Control and Data Access (called Accessibility before macOS 27)" in all four places: `golden.sh:801` print_human_steps, `vm_grants.py:72-75` GUEST_STEPS, `references/vm-grants.md:40`, `references/vm-golden.md:65`. test_vm_grants 19/19, test_vm_golden 30/30 here |
| 2 | User describes a demo in plain words; Claude scripts it, drives a macOS app in a Tart VM clone, records it, builds a narrated video | ✓ VERIFIED (live capture + synthetic post) | UAT 5-6 live take. Delta fixes on the live path: `golden.sh:470-473` keyscan skips `#` comment lines and requires a 3-field key line (else retries, then dies after 60 polls); `golden.sh:716-722` wallpaper read-back retried 6x before the existing die; `scene-lib.sh:52-55` `open_app` accepts both `"LSDisplayName"="X"` and `"X" ASN:...`, first match only; `textedit.sh:27` sends cmd+n only when TextEdit has no window. I checked the sed and awk against both input forms by hand. test_vm_session 22/22 (stub now emits the macOS 27 lsappinfo form; exemplar asserts no cmd+n). Post on a real take not run: residual note |
| 3 | Failed beats caught by frame review and retaken (~3) with take count; disposable clone removed; foreign VMs never modified | ✓ VERIFIED (live + stub) | UAT 6: clone-deleted=yes, golden sha identical before/after, no run clone or lock left, owner VMs untouched. Delta: `vm_takes.py:251-258` aborts a take whose scale x display_pt.w falls more than 1 px short of output_px.w (the live 2.0-vs-2.5 crop bug). New test `test_a_host_scale_that_does_not_reach_the_window_width_is_aborted` passes (test_vm_takes 26/26). The live take 2 ledger is `fail` because the hand-written verdict said `dialogs: none (...)`. The gate accepted only `none`, which is the strict gate working as designed |
| 4 | Visible cursor from the input log, keycap overlays, per-beat zoom | ✓ VERIFIED (synthetic render) | Unchanged code (vm_compose.py). The delta corrects its main input: `record-window.swift:223` reports `scale = pw / displayW` (image px per guest point), which `vm_compose.py:176-177` multiplies into every cursor/zoom coordinate. Recorder typecheck passes (`test_swift_typecheck`). UAT 6: input.jsonl holds the cmd+S key_down |
| 5 | Web app in a VM browser (Linux moved to v2, VM-04) | ✓ VERIFIED (recipe + routing; not run live) | The interview now offers it: `SKILL.md:92` "A web app can also be recorded in VM mode, in Safari inside the VM (a base golden with no app release is enough; see vm-scenes.md...)"; `planning.md:15` "a web app can be recorded in the VM's Safari too, from a base golden with no app release"; `README.md:15` likewise. All three keep Linux out. Machinery: base golden `source: null` (`golden.sh:122,147`, vm-golden.md:12); `vm-scenes.md:70-72` Safari recipe uses only valid driver calls (`di key cmd+l`, `di type URL --enter`, demo-input.swift:9,93-95), the host gateway address and the 0.0.0.0 bind. The recorder and driver are content-blind and proven live. test_skill_routing OK, leak-scan clean (re-run here) |

**Score:** 5/5 truths verified (0 present-but-behavior-unverified).

### Required Artifacts (delta files)

| Artifact | Change | Status | Details |
|---|---|---|---|
| `scripts/vm/golden.sh` | keyscan comment skip; wallpaper retry; macOS 27 grant label | ✓ VERIFIED | empty pin is not accepted (`-s` check), and the loop retries then dies; stub keyscan prints the macOS 27 comment line first and the golden suite passes |
| `vm/swift/record-window.swift` | scale = image px per guest point | ✓ VERIFIED (typecheck + live) | `displayW` is the parsed CLI arg (lines 84/101). titlebar_px is still host pt x host scale, which matches pw/ph computed the same way. UAT 6 measured scale 2.5 |
| `scripts/vm_takes.py` | refuse a scale short of the window width | ✓ VERIFIED | `read_take_json:251-258`; regression test passes |
| `scripts/vm/scene-lib.sh` | macOS 27 lsappinfo form | ✓ VERIFIED | both forms parse to `TextEdit`; stub uses the 27 form |
| `vm/scenes/textedit.sh` | cmd+n only without a window | ✓ VERIFIED (live on 27) | see Info note on the pre-27 branch |
| `scripts/vm_grants.py`, `references/vm-grants.md`, `references/vm-golden.md` | "Device Control and Data Access" | ✓ VERIFIED | consistent wording in all four places |
| `references/vm-scenes.md` | web-in-VM section | ✓ VERIFIED | now reachable from SKILL.md:92 and planning.md:15 |
| `SKILL.md`, `references/planning.md`, `README.md` | VM-03 routing fix (uncommitted) | ✓ VERIFIED | no "not in this version" wording left for web apps (grep); Linux stays out |

### Key Link Verification

| From | To | Via | Status |
|---|---|---|---|
| record-window.swift take.json `scale` | vm_takes.py `read_take_json` -> vm_footage.py `footage.json` -> vm_compose.py map_event | `scale`, `display_pt`, `output_px` | WIRED (one producer, one validator, one mapper) |
| record-window.swift snapshot JSON | hold.sh snapshot -> Claude's click math | `hold.sh:88-89` prints scale; vm-scenes.md:31 "guest points = image pixels / scale" | WIRED (the fix makes this formula correct) |
| SKILL.md / planning.md (interview) | vm-scenes.md "A web app in the VM" | visual mode choice; SKILL.md:92 names vm-scenes.md | WIRED |
| All earlier links (tartw.sh gate, session.sh -> vm_takes/doctor/grants, golden.sh -> vm_release/vm_grants, preflight rows) | | | unchanged since the prior verification; WIRED, and exercised live in UAT 1-6 |

### Data-Flow Trace (Level 4)

| Artifact | Data | Source | Real data | Status |
|---|---|---|---|---|
| composed cursor/zoom | pointer x,y times scale | live take.json scale (now correct) + input.jsonl | yes (the live take has both; compose not run on it) | ✓ FLOWING |
| grant due date | grants.json | live grant recorded 2026-11-30, due 2026-12-30 (UAT 3) | yes | ✓ FLOWING |

### Behavioral Spot-Checks (run by me; no real tart)

| Behavior | Command | Result | Status |
|---|---|---|---|
| Scale regression gate | `unittest -p test_vm_takes.py` | 26 OK (incl. new host-scale test) | ✓ PASS |
| Session + exemplar (macOS 27 lsappinfo stub) | `-p test_vm_session.py` | 22 OK | ✓ PASS |
| Golden (keyscan comment line stub) | `-p test_vm_golden.py` | 30 OK | ✓ PASS |
| Grant wording/due dates | `-p test_vm_grants.py` | 19 OK | ✓ PASS |
| Swift typecheck + single-window capture | `-p test_vm_helpers.py -k swift_typecheck -k only_the_one_tart_window` | 2 OK | ✓ PASS |
| Routing after VM-03 fix | `-p test_skill_routing.py` | OK | ✓ PASS |
| Leak scan after VM-03 fix | `bash scripts/leak-scan.sh` | `leak-scan: clean` | ✓ PASS |
| Changed shell | `shellcheck golden.sh scene-lib.sh textedit.sh` | clean | ✓ PASS |
| lsappinfo parse, keyscan parse | hand inputs through the exact sed/awk | `TextEdit` x2; key line picked; comment-only -> empty | ✓ PASS |

The orchestrator ran the full gate green on HEAD: 920 tests, vm-pipeline --session x2, fixture, check-guards, leak-scan, plugin validate and shellcheck. After the VM-03 fix it ran test_skill_routing, leak-scan and plugin validate --strict. I did not repeat the full suite.

### Probe Execution

No `scripts/*/tests/probe-*.sh` declared or present. Not applicable.

### Requirements Coverage

| Requirement | Source | Description | Status | Evidence |
|---|---|---|---|---|
| SETUP-04 | 05-02, 05-05, 05-06, 05-08 | Guided through grants, told when re-confirmation is due | ✓ SATISFIED (live) | UAT 3, 4; macOS 27 label fix |
| VM-01 | 05-01, 05-02, 05-05..08 | Plain words -> script -> drive macOS app in Tart VM -> record | ✓ SATISFIED (live) | UAT 5-6 |
| VM-02 | 05-03, 05-06..08 | Review frames, retake (~3), report take count | ✓ SATISFIED | ledger/verdict gates, test_vm_takes 26/26; live ledger recorded take 2 |
| VM-03 | ROADMAP owner decision 2026-11-30 (no plan frontmatter claims it) | Web app in a browser inside the VM | ✓ SATISFIED (not run live) | vm-scenes.md recipe, base golden, routing in SKILL.md:92 / planning.md:15 / README.md:15 |
| VM-05 | 05-04, 05-06, 05-08 | Cursor from input log | ✓ SATISFIED | pixel tests; scale input now correct |
| VM-06 | 05-04, 05-06, 05-08 | Keycap overlays | ✓ SATISFIED | pixel tests; live input.jsonl has the cmd+S key_down |
| VM-07 | 05-04, 05-06, 05-08 | Per-beat zoom | ✓ SATISFIED | pixel tests; scale input now correct |
| VM-08 | 05-01, 05-05, 05-07, 05-08 | Clean up clones, never modify foreign VMs | ✓ SATISFIED (live) | UAT 6 |
| VM-04 | moved to v2 | Linux VM | out of scope | REQUIREMENTS.md:89 (v2); docs say Linux is not in this version |

VM-03 is not orphaned: the owner moved it into Phase 5 after planning, and a5bfe35 plus the working-tree routing fix deliver it. No plan's `requirements:` field lists it.

### Prohibitions

Unchanged since the prior report. The three judgment-tier items (no grant switched on for the user, only the Demo identity, no "fully automated" claim) were accepted by the owner in UAT step 9, so they are human-resolved. The new web-in-VM wording keeps "partly manual" and "demo data only". The test-tier items still pass. The delta adds a guard (the scale gate) and removes none.

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|---|---|---|---|---|
| delta files | - | TBD/FIXME/XXX | none | none found |
| `vm/scenes/textedit.sh` | 26-27 | The pre-27 branch (`expect_window ... \|\| cmd+n`) is effectively unreachable: `open_app` returns only once TextEdit already has a layer-0 window, and on releases that show an Open panel that panel may count as one. The comment claims older releases are handled. | ℹ️ Info | Exemplar only, proven on macOS 27. Claude writes scenes after recon, and a wrong take fails review. No stub test covers the no-window path |
| `scripts/vm/golden.sh` | 716-722 | The wallpaper retry has no test of the "fails then succeeds" case (stub fails always or never) | ℹ️ Info | 6-try loop around an unchanged die. Low risk |

Earlier documented residuals (WR-10 unsandboxed scene, IN-01..IN-08) are unchanged. WR-09 (keychain search list) and the IN-07 owner match were confirmed live in UAT 2 and 5.

### Human Verification Required

None. The previous Smoke 1-6 and 9 passed live (05-UAT.md). What remains is listed as non-blocking residual notes, not human gates:

- **Post-processing on a real take (Smoke 7)** was not run, by owner choice. Normalize/sync gate/compose/encode are covered by synthetic-footage pixel tests. The real guest/host clock offset and real 2.5x geometry through compose are unexercised.
- **Middle-wildcard `${CLAUDE_PLUGIN_DATA}` allowed-tools rules vs the live permission prompt (Smoke 8 partial).** These are proven only by test_skill_routing's matcher. A non-match fails safe (an extra prompt).
- **Guest autocorrect.** The guest auto-capitalised typed text (`brag-plus` -> `Brag-plus`). The golden should turn off auto-capitalisation, spelling correction and smart quotes/dashes.
- **Web-in-VM has not been run live.** Safari first-run sheets and the 192.168.64.1 gateway are unverified on a real guest. The recorder and driver are content-blind and proven.
- The smoke golden `brag-plus-golden-smoke-27` is still on the host (owner's call to remove).

### Gaps Summary

No gaps.

This re-verify found one doc gap: SKILL.md, planning.md and README.md still said web-in-VM was "not in this version: offer screenshots". The coordinator fixed it in the working tree (uncommitted), and I re-checked all three lines. They now offer recording a web app in the VM's Safari from a base golden, point to vm-scenes.md for reaching a host dev server, and keep Linux out. Routing test and leak-scan pass.

Every live-smoke fix in the delta holds up:
- the keyscan comment skip
- the wallpaper retry
- the recorder scale (image px per guest point)
- the new vm_takes scale gate
- the lsappinfo macOS 27 form
- the TextEdit cmd+n condition
- the macOS 27 grant label

Each one keeps its requirement met, has a matching stub or test update, and passes the targeted modules. The remaining residuals are non-blocking notes.

---

_Verified: 2026-11-30T23:55:00Z_
_Verifier: Claude (gsd-verifier)_
