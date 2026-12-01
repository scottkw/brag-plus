# Roadmap: brag-plus

## Overview

brag-plus goes from an empty repo to a public, standalone Claude Code plugin that turns a project into a narrated, web-ready hero video. The journey runs from cheap and proven to expensive and risky. Phase 1 packages the plugin, bundles its own licensed assets, and retires the three big unknowns with spikes. Phase 2 is the first shippable slice: a full narrated mock-up video, from interview through Kokoro voice, composition, frame review, and web delivery. Phase 3 adds a second voice provider, voice audition, 9:16 and square formats, and clip series. Phase 4 adds real screenshots and the privacy gate for captured pixels. Phase 5 is the long pole, Claude-scripted Tart VM recording (macOS apps, then web apps in the VM, then Linux). Phase 6 closes the milestone with the comprehensive README and the pre-publish scrub, so the repo can go public.

## Phases

**Phase Numbering:**
- Integer phases (1, 2, 3): Planned milestone work
- Decimal phases (2.1, 2.2): Urgent insertions (marked with INSERTED)

Decimal phases appear between their surrounding integers in numeric order.

- [x] **Phase 1: Plugin skeleton, standalone assets, spikes** - Installable MIT plugin with its own guidance, licensed audio, credits, and the three feasibility questions answered (completed 2026-11-29)
- [x] **Phase 2: First narrated video (mock-up + Kokoro)** - One `/brag-plus` run produces a narrated, frame-reviewed, web-ready mock-up video with poster, captions, and embed snippet (completed 2026-11-29)
- [x] **Phase 3: Voice choice, formats, and series** - ElevenLabs and voice audition, 16:9 / 9:16 / square, clip series with tabbed player, re-open a run (completed 2026-11-29)
- [x] **Phase 4: Screenshot mode and privacy gate** - Videos from real web and macOS screenshots, with a leak scan before delivery (completed 2026-11-30)
- [x] **Phase 5: Tart VM recording** - Plain-language demo scripted, driven, and recorded in a macOS Tart VM, with retakes and safe cleanup (completed 2026-11-30)
- [x] **Phase 6: README and pre-publish scrub** - Comprehensive README crediting `/brag`, and a clean-history grep so the repo can go public (completed 2026-11-30)

## Phase Details

### Phase 1: Plugin skeleton, standalone assets, spikes
**Goal:** As a Claude Code user, I want to install brag-plus from its GitHub repo and start `/brag-plus` with `/brag` absent, so that I have a standalone, licensed plugin with its own guidance and assets.
**Mode:** mvp
**Depends on**: Nothing (first phase)
**Requirements**: PKG-01, PKG-03, PKG-04, PKG-05
**Success Criteria** (what must be TRUE):
  1. In a clean Claude Code profile with `/brag` not installed, the user runs `claude plugin marketplace add` and `claude plugin install` against the repo, then types `/brag-plus` and the skill starts (bare command resolves directly, or via a `commands/brag-plus.md` shim if only the namespaced form resolves)
  2. The repo has a root MIT `LICENSE`, plugin metadata says `license: MIT`, and `claude plugin validate --strict` passes
  3. `CREDITS.md` credits `/brag` and Shunit Haviv Hakimi as inspiration, carries the MIT notice for any adapted text, and lists every bundled music track and sound effect with its license
  4. `/brag-plus` loads its own planning, storyboard, and tone guidance (no read of `/brag` files, no length cap, no single-provider rule), and the bundled CC BY music and CC0 SFX match a sha256 manifest
  5. Spike verdicts are written down where later phases read them: HyperFrames 0.9.104 against the old Reference A composition (pass, or a documented fallback pin), Linux GUI guest feasibility (go / experimental / unsupported), and the ende.app music license terms (evidence: /brag's bundled-music README + CC BY 4.0 legal code, accepted by the owner in place of a page re-read)
**Plans:** 7/7 plans complete

Plans:
**Wave 1**
- [x] 01-01-PLAN.md — Walking skeleton: manifests, router skill + planning guidance, clean-install test (tracer), LICENSE/README/CREDITS, leak guard
- [x] 01-02-PLAN.md — HyperFrames 0.9.104 spike re-run (legitimacy checkpoint first), S1 verdict
- [x] 01-03-PLAN.md — five CC BY tracks copied byte for byte from /brag's bundle (no human step), measured roles, license evidence + provenance records, audio.md updated

**Wave 2** *(blocked on Wave 1 completion)*
- [x] 01-04-PLAN.md — Own guidance: seven tones + freeform, storyboard, length/series, audio, gotchas
- [x] 01-05-PLAN.md — Kenney CC0 SFX, sha256 asset manifest + tests + CI check, CREDITS asset listing
- [x] 01-06-PLAN.md — Linux GUI guest spike on Tart (time-boxed, namespaced VMs only), S2 verdict

**Wave 3** *(blocked on Wave 2 completion)*
- [x] 01-07-PLAN.md — Final verdicts + local gates, push to private repo, green CI, GitHub-URL clean install

**Research**: Needs research (`/gsd-plan-phase --research-phase 1`). HyperFrames 0.7.5 to 0.9.104 composition compatibility (LOW confidence), bare `/brag-plus` command resolution, Linux GUI guest feasibility, ende.app license re-read (page returned HTTP 403 during research).
**Notes**: Manifest declares no `dependencies` (PKG-02 is verified end to end in Phase 2). Start the README skeleton and CREDITS now and update both per phase. Wire the scrub grep in as a CI check from here so leaks never accumulate; the history rewrite itself waits for Phase 6.

### Phase 2: First narrated video (mock-up + Kokoro)
**Goal:** As a developer with a project, I want to run `/brag-plus` once to produce a narrated mock-up video as a web-ready MP4 with poster, captions, and embed snippet, so that I get a hero video without hand-assembling a pipeline.
**Mode:** mvp
**Depends on**: Phase 1
**Requirements**: PKG-02, SETUP-01, SETUP-02, SETUP-03, RUN-01, RUN-02, RUN-04, VOICE-01, VOICE-05, VOICE-06, VOICE-07, MOCK-01, DELIV-01, DELIV-02, DELIV-03, DELIV-04, DELIV-08
**Success Criteria** (what must be TRUE):
  1. With `/brag` not installed, the user runs `/brag-plus`, answers a short interview (topic, visual mode, voice, length, format, single vs series) with defaults offered, and before any work sees which tools are missing for that mode and voice; each install needs its own yes, with download size shown for large items, and declining one neither blocks nor triggers the others
  2. Voice-over is generated offline by Kokoro with no API key, inside a skill-managed Python 3.12 environment even when the system Python is a different version
  3. Narration is drafted from a facts file with every line citing a fact; each line lands on the visual it describes; the user can pick any length (a 40 s video works) and above ~45 s the skill suggests a series instead
  4. The mock-up video (animated HTML/GSAP recreation of the product UI) has music ducked under the voice and faded out at the end, plus WebVTT captions matching the narration
  5. Delivery refuses until frames from the final encode have been reviewed and passed; the user then gets an H.264 MP4 (faststart, -16 LUFS, encoder/location/user metadata stripped), a WebP poster with JPEG fallback, and a paste-ready click-to-play `<video>` snippet with poster, captions track, and music credit
**Plans:** 7/7 plans complete

Plans:
**Wave 1**
- [x] 02-01-PLAN.md — Tracer: fixture storyboard to delivered MP4, posters, captions and snippet through every stage script (frozen CLIs and schemas, maintainer data dir built), then route /brag-plus to the pipeline

**Wave 2** *(blocked on Wave 1 completion; five plans in parallel, disjoint files)*
- [x] 02-02-PLAN.md — Tool registry, read-only preflight, one-tool installer with sha256-verified downloads, per-tool confirmation flow, runtime-tools credits
- [x] 02-03-PLAN.md — Eight-item interview, run.json manifest, facts from repo and site (block-aware, SSRF-guarded), full cue validation
- [x] 02-04-PLAN.md — Hash-checked Kokoro synthesis with byte-stable single-cue fixes, per-cue timings, placement, captions and ducking lanes
- [x] 02-05-PLAN.md — Mock-up from code: compose guide proven on a fictional app, hardened scaffold, audible SFX guidance
- [x] 02-06-PLAN.md — Gated delivery encode and metadata strip, dense review frames with a sha-bound gate, snippet and revision-safe delivery

**Wave 3** *(blocked on Wave 2 completion)*
- [x] 02-07-PLAN.md — Final router and metadata (0.2.0), live headless /brag-plus run with /brag absent, owner's end-of-phase sign-off
**Research**: Standard patterns, skip research-phase. Verify during implementation: HyperFrames defaults that changed since 0.7.5 (`looks` quality, `check`, `--wait`, scene-id matching), Kokoro `model-files-v1.1` voice parity for `am_puck` (keep v1.0 fallback), Kokoro model license wording before any "free for commercial use" claim.
**Notes**: Heaviest phase by requirement count (the MVP slice); expect several plans. The interview asks all six questions now and records the answers in the run manifest; format and series answers become actionable in Phase 3. Frame review must use dense frames around every beat and a fresh `review.txt` newer than the encode.
**UI hint**: yes

### Phase 3: Voice choice, formats, and series
**Goal:** As a creator, I want to pick my voice by ear from Kokoro or ElevenLabs and render in any format or as a clip series, so that the video fits my site and my taste.
**Mode:** mvp
**Depends on**: Phase 2
**Requirements**: VOICE-02, VOICE-03, VOICE-04, RUN-03, RUN-05, RUN-06, DELIV-05, DELIV-06
**Success Criteria** (what must be TRUE):
  1. With `ELEVENLABS_API_KEY` set, the user can choose ElevenLabs as the provider and, before any generation, sees the character count, the estimated cost, and a warning when their plan's output isn't licensed for commercial use; without the key, ElevenLabs is not offered and Kokoro stays the default
  2. The user hears 3-6 voices (across the providers available to them) speak the video's real first line and picks one by ear
  3. The user can choose 16:9, 9:16, or square, and each output is laid out for its shape from the same narration rather than center-cropped
  4. The user can ask for a series and gets several short feature clips plus a tabbed-player embed snippet; the skill then asks whether to wire the video or player into the current repo's site hero, and nothing in the repo changes unless the user says yes
  5. The user can re-open a previous run from its manifest, change one thing (voice, a line, or format), and only the affected stages re-run
**Plans:** 6/6 plans complete

Plans:
**Wave 1** *(two plans in parallel, disjoint files)*
- [x] 03-01-PLAN.md — Tracer: Tidy fixture delivered in 9:16 from the 16:9 run's voice bytes (shapes.py, --shape on scaffold/encode/review/deliver), shape_guard.py comp and layout gates, crop line, formats.md with the recorded-footage 9:16 decision for Phase 5
- [x] 03-02-PLAN.md — Tracer: run.json schema 2 with v1 migration, recorded stage input hashes, reopen.py list/open/plan so adding a shape, a voice or a line re-runs only affected stages, reopen.md

**Wave 2** *(blocked on Wave 1 completion; three plans in parallel, disjoint files)*
- [x] 03-03-PLAN.md — ElevenLabs over raw HTTPS against fixtures and a mock server (owner has no key): plan check, fixed commercial warning, exact cost confirmation, cache; by-ear audition of 3-6 voices; deliver gate and credit; voice.md
- [x] 03-04-PLAN.md — Series as clip runs, loudness spread gate, Reference B-style player.js/player.css with tabs markup and JSON clip list (strict CSP, no autoplay), headless browser test, series.md
- [x] 03-05-PLAN.md — Ask-first site-hero wiring: read-only detect_site.py, hash-bound wire_hero.py plan/apply/unwire for static, Astro, Vite and Next.js (single and series), wire.md

**Wave 3** *(blocked on Wave 2 completion)*
- [x] 03-06-PLAN.md — Route everything through SKILL.md and references, re-open leg on real fixture artifacts, metadata 0.3.0, keyless live /brag-plus run delivering 16:9 and 9:16, owner end-of-phase check
**Research**: Needs research (`/gsd-plan-phase --research-phase 3`). ElevenLabs `eleven_v4` on `/with-timestamps` (verify with one live call; per-cue Whisper stays the timing path), Free-plan commercial-use wording, concurrency limits, character-to-credit rates. Decide here how recorded footage is reframed for 9:16 (record native aspect vs relayout) before Phase 5 is planned; naive crops are forbidden.
**Notes**: Settles the run manifest and snippet shape for series before the VM phase builds on them.
**UI hint**: yes

### Phase 4: Screenshot mode and privacy gate
**Goal:** As a developer, I want a video built from real screenshots of my web or macOS app, so that viewers see what the product actually looks like without my personal data leaking.
**Mode:** mvp
**Depends on**: Phase 2
**Requirements**: SHOT-01, SHOT-02, DELIV-07
**Success Criteria** (what must be TRUE):
  1. The user can make a narrated video from real screenshots of a web app, captured with Playwright from a clean context, animated with pan/zoom, with narration landing on the screens it describes
  2. The user can make the same kind of video from real screenshots of a macOS desktop app, captured window-only with `screencapture`
  3. Before any delivery (every visual mode, including mock-ups), frames are scanned for leaked emails, hostnames, and tokens, and hits are flagged to the user for a decision rather than silently passing
**Plans:** 5/5 plans complete

Plans:
**Wave 1** *(two plans in parallel, disjoint files)*
- [x] 04-01-PLAN.md — Tracer: privacy scan gate (Apple Vision OCR through osascript, frame_scan.py over review frames, a 2 fps grid and composition images, leaks.json bound to the encode, leak_decision lines in review.txt), planted-leak leg in the fixture harness, privacy-scan.md
- [x] 04-02-PLAN.md — Playwright legitimacy checkpoint, then tracer: Tidy web app on loopback captured from a clean 2x context, pan/zoom scenes from shots.py compose (wrapper div only), encoded and pixel-checked; vetting, masks, 9:16 and 1:1 panels, screenshots.md

**Wave 2** *(blocked on Wave 1 completion; two plans in parallel, disjoint files)*
- [x] 04-03-PLAN.md — Tracer: frame_scan.py decide records each choice in run.json schema 3 (excerpt and hash only), gate needs run.json and review.txt to agree; review stage version 2, screenshot compose inputs, series clips start clean
- [x] 04-04-PLAN.md — Tracer: macOS window-only capture (windows.js, capture_mac.py, screencapture -x -o -l) to a scanned delivery; registry rows and installs for Playwright, its browser and the guided Screen Recording grant; web screenshot delivery in 16:9 and 9:16 and the mask-and-rebuild flow

**Wave 3** *(blocked on Wave 2 completion)*
- [x] 04-05-PLAN.md — Route screenshot mode and the scan through SKILL.md and references (decide never pre-approved), metadata 0.4.0 and credits, live headless runs in screenshot and mock-up modes, owner end-of-phase check
**Research**: Standard patterns, skip research-phase. Verify `screencapture` flags on the current macOS during implementation.
**Notes**: Exercises the privacy rule on cheap captures before the VM adds golden-image naming and guest leakage. Independent of Phase 3; may be reordered with it.

### Phase 5: Tart VM recording
**Goal:** As a developer, I want to describe a demo in plain words and get a real recording of my app running in a Tart VM, so that the video shows the live product instead of a mock-up.
**Mode:** mvp
**Depends on**: Phase 3, Phase 4
**Requirements**: SETUP-04, VM-01, VM-02, VM-03, VM-05, VM-06, VM-07, VM-08 (VM-03 closed here 2026-11-30: a web app is a Safari scene in the same golden, documented in vm-scenes.md; Linux VM recording moved to v2, and the planned Phase 05.1 was dropped)
**Success Criteria** (what must be TRUE):
  1. The user is guided step by step through the manual macOS grants (Screen Recording, Accessibility) and told when re-confirmation is due
  2. The user describes a demo in plain words, and Claude scripts it, drives a macOS app inside a Tart VM clone, records it, and builds a narrated video from the footage
  3. Failed beats are caught by reviewing recorded frames and retaken (up to ~3 takes) with the take count reported; each take runs in a disposable clone that is removed afterwards, and VMs the skill did not create are never modified
  4. Recordings show a visible cursor composited from the input log, pressed keyboard shortcuts as keycap overlays, and a scripted camera zoom focused on the area being demoed
  5. The user can record a web app running in a browser inside the VM, and a Linux app in a Tart Linux VM (clearly marked experimental if the Phase 1 Linux GUI spike failed) — web: met (Safari scene, same recorder and driver); Linux: moved to v2 (VM-04)
**Plans:** 8/8 plans complete

Owner decision OD-1 (2026-11-30): VM mode is not run live during this phase ("I have done this in multiple projects to date. I know it works."); every VM step is verified with stubs and synthetic footage, and the owner's end-of-phase check is reading and accepting the flow and docs.

Plans:
**Wave 1** *(four plans in parallel, disjoint files)*
- [x] 05-01-PLAN.md — Tracer: VM safety layer: tartw.sh allowlist with creation registry, lib.sh lock and leftovers, read-only doctor with display probe, stub-tart guard suite; vm_release.py hash-agreement downloader (D-01)
- [x] 05-02-PLAN.md — Tracer: RecordWindow and demo-input Swift sources (typecheck only), build-helpers.sh identity/recorder/driver on stubs, vm_grants.py due-date tracker and guided request, vm-grants.md
- [x] 05-03-PLAN.md — Tracer: take ledger with 3-take budget, review frames and verdict, CFR-first normalize with frame-grid and sync gates, footage.json, on synthetic VFR takes
- [x] 05-04-PLAN.md — Tracer: footage-led align to timing.json, cursor, keycaps and per-beat zoom compositions in 16:9, 9:16 relayout and 1:1, pixel-checked renders of synthetic footage, vm-post.md

**Wave 2** *(blocked on Wave 1 completion; two plans in parallel, disjoint files)*
- [x] 05-05-PLAN.md — Tracer: resumable golden builder on a stub guest (SSH lockdown, neutral identity, verified release install, one human stop for both grants), vm-golden.md
- [x] 05-06-PLAN.md — Tracer: offline vm-pipeline harness from a synthetic take to delivered 16:9 and 9:16, record stage in run.json and reopen, VM tool rows with separate confirmations

**Wave 3** *(blocked on Wave 2 completion)*
- [x] 05-07-PLAN.md — Tracer: session.sh clone-per-take with trap cleanup and RULE 0 stops, recon hold, scene library, TextEdit and Finder exemplar scenes, vm-scenes.md, stub-session harness leg to delivery

**Wave 4** *(blocked on Wave 3 completion)*
- [x] 05-08-PLAN.md — Route VM mode through SKILL.md with scoped allowed-tools and a standing routing test, references, README/CREDITS/metadata 0.5.0, regression harnesses, owner reads and accepts the flow
**Research**: Needs research (`/gsd-plan-phase --research-phase 5`). Highest risk in the project. Golden-image provisioning has no reference implementation (ship one golden per app per macOS version, guided and resumable, with human checkpoints). Tart image names (MEDIUM confidence). macOS VM concurrency limit and auto-prune behavior on Tart 2.42.0 / macOS 27. Cursor compositing and keycap overlays. Web-in-VM is inferred, not exercised. Linux guest recipe depends on the Phase 1 spike verdict.
**Notes**: Sub-order: macOS app first, then web-in-VM, then Linux. Scope honestly as partly manual and per-app; never claim "fully automated". This is the natural split point (macOS core vs web and Linux targets) if planning shows the phase is too large, via `/gsd-phase`.

### Phase 6: README and pre-publish scrub
**Goal:** As the repo owner, I want a comprehensive README and a scrubbed history, so that brag-plus can go public with `/brag` properly credited and none of my machine details exposed.
**Mode:** mvp
**Depends on**: Phase 5
**Requirements**: REL-01, REL-02
**Success Criteria** (what must be TRUE):
  1. A reader of the README learns how brag-plus was built (Claude Code + GSD, from the author's two earlier hand-built video pipelines), what it is for, how it works (visual modes, voice, pipeline), how to install it, and how to use it, including honest notes on the manual VM steps and ElevenLabs commercial-use limits
  2. The README credits `/brag` and its author, Shunit Haviv Hakimi, prominently near the top with a link
  3. A grep over the whole git history for home paths, local repo references, usernames, hostnames, keychain paths, and the email address returns empty, and shipped code uses only `<skill-dir>`, `$HOME`, or relative paths
  4. After the scrub, a fresh clone of the repo still installs into a clean profile with `/brag` absent and starts `/brag-plus`
**Plans:** 4/4 plans complete

Plans:
**Wave 1**
- [x] 06-01-PLAN.md — Tracer: leak scan identity terms (untracked terms file, git email, user, host names, Tart VM names), generic host-name fix, --history with commit metadata; scrub .claude/CLAUDE.md; whole-tree ruff format green

**Wave 2** *(blocked on Wave 1 completion; two plans in parallel, disjoint files)*
- [x] 06-02-PLAN.md — Tracer: comprehensive README (how it was built, what, how, install, use, limits, credits) and the marketplace Safari-in-VM sentence
- [x] 06-03-PLAN.md — Tracer: scrub every tracked .planning file with the untracked map, remove the scan's last exclusion, whole tree clean

**Wave 3** *(blocked on Wave 2 completion)*
- [x] 06-04-PLAN.md — Tracer: verified history bundle outside the repo, one-commit public root, owner checkpoint before the force push, fresh-clone validate and clean install; owner makes the repo public
**Research**: Skipped (owner decision 2026-11-30): plans read the codebase directly. History approach decided: fresh one-commit history after a verified private bundle (06-CONTEXT D-01).
**Notes**: `.planning/` stays public and is scrubbed (06-CONTEXT D-02). The README skeleton and CREDITS start in Phase 1; this phase finishes and audits them.

## Progress

**Execution Order:**
Phases execute in numeric order: 1 → 2 → 3 → 4 → 5 → 6

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 1. Plugin skeleton, standalone assets, spikes | 7/7 | Complete    | 2026-11-29 |
| 2. First narrated video (mock-up + Kokoro) | 7/7 | Complete    | 2026-11-29 |
| 3. Voice choice, formats, and series | 6/6 | Complete    | 2026-11-29 |
| 4. Screenshot mode and privacy gate | 5/5 | Complete    | 2026-11-30 |
| 5. Tart VM recording | 8/8 | Complete    | 2026-11-30 |
| 6. README and pre-publish scrub | 4/4 | Complete    | 2026-11-30 |
