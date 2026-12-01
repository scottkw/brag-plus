# brag-plus

## What This Is

A Claude Code plugin (`/brag-plus`) that turns a project into a narrated "brag video" for a website hero section, on demand. It stands on its own (no runtime dependency on any other plugin). Its approach is inspired by the third-party `/brag` plugin (by Shunit Haviv Hakimi, github.com/latent-spaces/brag, MIT), which it credits. It adds what the owner's two hand-built videos needed beyond it: real screenshots, real screen recordings from a Tart VM, a choice of voice-over voice and provider, longer videos, and multi-clip series. It installs the tools it needs (asking before each one), asks the user what video they want and which voice, and delivers a web-ready MP4 with poster, captions, and an embed snippet.

## Core Value

From one command, a user gets a narrated, web-ready product video built from what their product actually looks like (mock-up, screenshot, or live VM recording), without hand-assembling a pipeline.

## Requirements

### Validated

- ✓ Plugin packaged in a GitHub repo as a Claude Code plugin/marketplace (`brag-plus@brag-plus`), MIT licensed, bare `/brag-plus` starts with `/brag` absent; own guidance (7 tones + freeform, any length) and bundled licensed assets (5 CC BY tracks, 25 CC0 SFX, sha256 manifest), credits to `/brag` and its author — Phase 1
- ✓ One `/brag-plus` run produces a narrated mock-up video: eight-item interview, per-tool confirmed installs, Kokoro voice in a managed Python 3.12 env, per-line timings, ducked music, WebVTT captions, frame-review gate bound to the shipped encode, -16 LUFS faststart MP4 with metadata stripped, WebP/JPEG poster, click-to-play snippet — Phase 2
- ✓ Voice by ear (Kokoro, or ElevenLabs when a key is set: cost shown and exact-character approval before any paid call, commercial-use gate; built against a mock server only, no live key), 16:9 / 9:16 / square from one narration (9:16 re-laid out, never cropped), clip series with an external strict-CSP tabbed `player.js`, re-open a run and re-run only affected stages, ask-first site hero wiring for static/Astro/Vite/Next — Phase 3
- ✓ Screenshot mode: web pages captured with Playwright 1.65.1 (fresh 2x context, masks, address vetting) and single macOS windows with `screencapture -l`, animated with pan/zoom in 16:9 / 9:16 / 1:1; a local Apple Vision privacy scan of every frame and composition image in every mode, with each hit (email, host, token) decided by the user (mask / re-capture / accept) via a non-pre-approved `decide` and recorded in run.json schema 3 — Phase 4

- ✓ VM recording mode: Claude scripts a demo from plain words, drives a macOS app in a disposable clone of a per-app golden Tart VM (tartw.sh allowlist and creation registry, never touches VMs it did not create), records the Tart window with a self-signed ScreenCaptureKit helper, reviews frames, retakes up to 3 (a 4th only on the user's yes), composites cursor, keycaps and per-beat zoom in 16:9 / 9:16 / 1:1; web apps are a Safari scene in the same golden; guided grants with due dates; proven by one owner-present live smoke test on macOS 27 (6 live-only bugs fixed) — v1.1 (Phase 5)
- ✓ Comprehensive README (how built, what/how, install, use, update/uninstall, files and cleanup, troubleshooting, development, honest limits) crediting `/brag` and Shunit Haviv Hakimi at the top; pre-publish scrub of every tracked file including `.planning/`, identity-aware leak scan with `--history`, fresh one-commit public history with the full private history in a verified local bundle — v1.1 (Phase 6)

### Active

Candidates for the next milestone (none committed yet):

- [ ] Linux VM recording (VM-04): an X input driver (xdotool or similar), a Linux golden builder, cursor/keycap overlays from that driver's log; recording itself is content-blind and already works
- [ ] Golden VM switches off auto-capitalisation, spelling correction and smart punctuation (seen live: typed text was capitalised)
- [ ] Run VM post-processing (cursor, keycaps, zoom) on a real take, and a web-in-VM (Safari) take, live
- [ ] Declarative scene step format so VM scenes no longer run as unsandboxed bash on the host (review WR-10)
- [ ] Prove the middle-wildcard allowed-tools rules against the live permission prompt

### Out of Scope

- Hosting/upload to Cloudflare R2 or other CDNs — user chose to stop at MP4 + embed snippet (+ optional site wiring)
- Runtime dependency on `/brag` (or reading its installed files) — user wants brag-plus to stand on its own; `/brag` also auto-switches to `/brag-slim` on current models, caps length at 25 s, and forbids multiple voice providers
- TTS providers beyond Kokoro and ElevenLabs (e.g. macOS `say`, OpenAI) — not requested
- User-performed manual VM demos — user chose Claude-scripted demos
- Social posting (X, etc.) — Reference A had it; not requested
- Silent auto-installs — user wants a confirm per tool

## Context

Two prior hand-built videos are the reference implementations. Both were built with Claude Code + GSD.

**Reference A** (`~/dev/<reference-a>`, embedded in `~/dev/<reference-a-site>` at commit `89b3392`):
- Started from `/brag`. Visuals are HTML/GSAP mock-ups (real recordings explicitly ruled out), not screenshots.
- HyperFrames 0.7.5, Kokoro TTS (`kokoro-onnx 0.5.0`, Python 3.12 venv, voice `am_puck`, speed 0.95, then ffmpeg `atempo 1.07`), Whisper word timings via `hyperframes transcribe --model small.en`.
- 2.75 s visual intro, then VO; music ducks 0.30 → 0.10 under voice, 1.5 s fade. 1920×1080 and 1080×1920, 30 fps, H.264/AAC. Single 44 s video.
- `RUNBOOK.md` is a repeatable "give this to Claude Code" procedure.

**Reference B** (`~/dev/<reference-b>`, procedure in `video/RUNBOOK.md`):
- Six 25–35 s clips in a tabbed hero player. Real recordings of a macOS app in a Tart VM (Tart 2.41.1, golden VM cloned per take).
- Host-side Swift ScreenCaptureKit recorder (`record-window.swift`, built as a self-signed `RecordWindow.app` so the Screen Recording grant survives rebuilds).
- In-guest CGEvent input driver (`demo-input`) run over SSH, logging events to `input.jsonl`; scenes are bash scripts with per-beat guards.
- Normalize to constant 30 fps before trimming; cursor composited from the input log (capture has none); sync gate on first motion.
- Narration fitted to footage: Kokoro `am_puck`; `build-clip.py` places cues at log anchors, writes WebVTT, composes in HyperFrames.
- Web encode: x264 crf 22, maxrate 5M, loudnorm -16 LUFS / TP -3, faststart, webp poster ≤150 kB.

**Hard-won gotchas to bake in** (from both retrospectives):
- Always look at extracted frames — lint/check passed while the video was visibly wrong.
- Kokoro needs Python 3.12 (no 3.14 wheels); parallel first-run TTS races the model download.
- Transcribe each cue separately (whole-track Whisper chains words across silences).
- Non-intro scenes must start at `opacity:0`.
- Use absolute paths when copying renders.
- Record the Tart window, never `--vnc`.
- The Tart window must be on the current Space with the host cursor off it.
- Inputs occasionally drop in recorded takes — guard every beat, expect retakes.
- Screen Recording/Accessibility grants are manual and re-prompt roughly monthly.
- Reword (don't respell) words Kokoro mispronounces.

**`/brag` facts:** v0.6.0, HyperFrames-based, tones (default, polished, yc-parody, chaotic, deadpan, cinematic, app-store), formats landscape/vertical/square, 15–25 s default with `--duration` override, `--voice` opt-in Kokoro-only. On Opus 5.5 / Sonnet 5.5 / Fable 5.2 it auto-switches to `/brag-slim` unless `--full` or `--voice` is passed. Ships CC-BY ende.app music and Kenney CC0 SFX.

## Current State

v1.1 shipped 2026-11-30 as plugin version 1.1.0 (bumped from 0.5.0 right after publishing so the plugin matches the milestone): mock-up, screenshot and macOS VM recording modes, Kokoro and ElevenLabs voices, 16:9 / 9:16 / 1:1, series, re-open, hero wiring, a local privacy scan, 934 unit tests, and end-to-end harnesses for every mode. Known tech debt is listed in `.planning/milestones/v1.1-MILESTONE-AUDIT.md`.

## Constraints

- **Platform**: macOS on Apple Silicon host — Tart and ScreenCaptureKit require it
- **License**: brag-plus is MIT licensed (LICENSE file at repo root, `license: MIT` in plugin metadata). Bundled third-party assets keep their own licenses (CC-BY music, CC0 SFX) and are listed in CREDITS
- **Independence**: No dependency on `/brag` or any other plugin at runtime. Credit `/brag` and its author; carry the MIT notice for anything adapted from it
- **Licensing**: Bundled/used music and SFX must be properly licensed and credited (CC-BY attribution carried into deliverables)
- **Installs**: Every tool install gated by its own user confirmation
- **Manual steps**: macOS privacy grants (Screen Recording, Accessibility) cannot be automated — the skill must guide the user through them
- **Publishing**: The GitHub repo (`scottkw/brag-plus`) went public after the v1.1 pre-publish scrub; every later commit uses the GitHub noreply identity and must pass `scripts/leak-scan.sh --history`
- **Privacy**: Videos are made to be shared — no real personal data, hostnames, or secrets on screen (both prior projects anonymized hosts)

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| Assets bundled by copying `/brag`'s CC BY music and CC0 Kenney SFX at build time (ende.app and kenney.nl block automation; owner never downloads assets by hand) | Owner: "the skill is supposed to handle the music"; still no runtime read of `/brag` | ✓ Good |
| Standalone, not dependent on `/brag` (reversed earlier "build on /brag") | User's choice after research showed `/brag`'s slim auto-switch, 25 s cap, and single-provider voice would fight brag-plus. Still credit `/brag` and its author | ✓ Good — clean-install test passes with `/brag` absent |
| Three visual modes (mock-up, screenshot, Tart VM) | User wants both prior approaches plus true screenshots | ✓ Good — all three share one review, privacy and delivery gate (v1.1 audit) |
| Tart VM covers macOS, web, and Linux targets | User chose all targets | ⚠️ Revisit — macOS and web (Safari scene) shipped in v1.1; Linux moved to v2 because recording is content-blind but driving a Linux guest is new work (owner, 2026-11-30) |
| Kokoro default + ElevenLabs optional | Free offline default; paid quality when key present. Goes beyond `/brag`'s Kokoro-only voice | ✓ Good — Phase 3; ElevenLabs verified against a mock server only (owner has no key) |
| Claude scripts VM demos (not user-performed) | Proven Reference B approach; repeatable retakes | ✓ Good — live smoke take recorded from a scripted scene (Phase 5) |
| Stop at MP4 + poster + captions + embed snippet; site wiring optional on ask; no R2 | User's finish line | ✓ Good — wiring is plan/apply, hash-bound, reversible, never runs git (Phase 3) |
| Single video or clip series, any length | User's discretion, including > 25 s | ✓ Good — series are clip runs plus an external `player.js`/`player.css` (Reference B style, strict CSP, no iframe) (Phase 3) |
| Per-tool install confirmation | User's choice | ✓ Good — the managed venv is now a per-tool row for every run (audit fix) |
| GitHub Actions CI disabled for now (`gh workflow disable leak-guard`); the same checks run locally | Private-repo Actions blocked by account billing; owner chose to leave CI off until later (2026-11-29). Re-enable with `gh workflow enable leak-guard` | — Pending |
| Speed-ups for Phases 2–6 (2026-11-29): one plan-check pass (orchestrator fixes blockers, no planner revision loops); no separate research for Phases 4 and 6; Phases 3 and 4 execute in parallel after Phase 2; Phase 5 split — macOS core now, web-in-VM (VM-03) and Linux (VM-04) deferred to a follow-up phase | Owner found the estimate (15–20 h) excessive; Phase 1 time was mostly process overhead | — Pending |
| Paid ElevenLabs call never retried after a 5xx; 429 still retried up to 3× (assumed unbilled, unverified live) | Prevent billing past the approved character count (review WR-07) | — Pending live check |
| Privacy scan uses Apple Vision through osascript (no OCR install); a scan that cannot run blocks delivery, with no self-attestation bypass | Nothing extra for any user to install; a shared video cannot be unshared | ✓ Good — Phase 4 |
| Captures (`shots.py web`, `capture_mac.py`) and leak decisions (`frame_scan.py decide`) always prompt; only compose/mask/scan are pre-approved | Consent for what is captured and what ships (review WR-05) | ✓ Good — Phase 4 |
| MIT license | User's choice; matches `/brag` | ✓ Good |
| Name: `brag-plus`, distributed as GitHub plugin | Signals it extends `/brag` | ✓ Good |
| VM mode verified with stubs, then ONE owner-present live smoke test (OD-1) | Owner: stubs plus a short live check, no long proof campaigns | ✓ Good — the live test found 6 bugs stubs could not (macOS 27 ssh-keyscan, lsappinfo and grant location, recorder scale) |
| Phase 05.1 dropped; web-in-VM closed in Phase 5 as a Safari scene | Owner: "a VM is a VM regardless of the content" | ✓ Good |
| Fresh one-commit public history; `.planning/` kept and scrubbed; reference projects unnamed | Owner choices 1A/2B/private (2026-11-30) | ✓ Good — history leak scan clean; full history in a verified local bundle |

## Evolution

This document evolves at phase transitions and milestone boundaries.

**After each phase transition** (via `/gsd-transition`):
1. Requirements invalidated? → Move to Out of Scope with reason
2. Requirements validated? → Move to Validated with phase reference
3. New requirements emerged? → Add to Active
4. Decisions to log? → Add to Key Decisions
5. "What This Is" still accurate? → Update if drifted

**After each milestone** (via `/gsd-complete-milestone`):
1. Full review of all sections
2. Core Value check — still the right priority?
3. Audit Out of Scope — reasons still valid?
4. Update Context with current state

---
*Last updated: 2026-11-30 after v1.1 milestone*
