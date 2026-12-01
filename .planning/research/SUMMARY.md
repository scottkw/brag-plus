# Project Research Summary

**Project:** brag-plus
**Domain:** Claude Code plugin that generates narrated, web-ready product-demo / website-hero videos on macOS (HyperFrames composition, Kokoro/ElevenLabs voice-over, optional Tart VM screen recording)
**Researched:** 2026-11-28
**Confidence:** MEDIUM-HIGH

## Reconciliation Notice (read first)

PROJECT.md was changed after FEATURES.md, ARCHITECTURE.md and PITFALLS.md were written. **brag-plus is fully standalone and MIT licensed.** There is no runtime dependency on `/brag`, no reading of `/brag`'s installed files, and no plugin dependency or cross-marketplace config. `/brag` (Shunit Haviv Hakimi, github.com/latent-spaces/brag, MIT) is credited as inspiration only, and anything adapted from it carries the MIT notice. STACK.md already reflects this. The other three files do not, so wherever they say otherwise, this summary overrides them:

| Where the older files say | Standalone replacement (authoritative) |
|---|---|
| ARCHITECTURE s1: "read, don't run /brag"; `locate-brag`; `brag-contract.json` hashes; `00-brag-deltas.md`; `dependencies:[brag]`; `allowCrossMarketplaceDependenciesOn` | Delete all of it. **No `dependencies` key, no allowlist, no locator, no contract hash, no drift check.** brag-plus ships its own references. |
| ARCHITECTURE/FEATURES: tones, 9-question inspect rubric, plan/storyboard format, creative laws read from `/brag/references/*` | brag-plus authors **its own planning, storyboard and tone references** (`references/`), with the length cap and single-provider rule simply never present. MIT notice on any adapted text. |
| ARCHITECTURE/FEATURES: music, SFX, `analyze_music_cues.py` read from `/brag/assets` | **Own bundled assets:** CC BY 4.0 ende.app tracks (downloaded by the author from ende.app) plus CC0 Kenney SFX, with `CREDITS.md` and a sha256 `assets/manifest.json`. Beat grid via `hyperframes beats`, not brag's script. |
| ARCHITECTURE s1 last paragraph: HyperFrames skills live in each composition's `.claude/skills/` | **Read the HyperFrames skills from the pinned npm package** at `node_modules/hyperframes/dist/skills/{hyperframes,hyperframes-cli,media-use}/`. No `hyperframes@hyperframes` plugin dependency. Set `HYPERFRAMES_NO_TELEMETRY=1` and `HYPERFRAMES_NO_UPDATE_CHECK=1` on every call. |
| FEATURES T13 "handle /brag absent"; "Depend on it, pin tested version" anti-feature | **Drop T13.** Replace with "works with /brag not installed" as an acceptance test. |
| PITFALLS 3 (slim auto-switch), 4 (/brag drift, cross-marketplace deps), `/brag` rows in Integration Gotchas, Recovery and Pitfall-to-Phase tables | **Retire as dependency risks.** What survives: (a) keep the skill description unambiguous so `/brag` and `/brag-plus` do not both fire on "make a launch video", (b) HyperFrames pin drift, now the only upstream-drift risk (CI job against latest HyperFrames only). |
| ARCHITECTURE P1 "spike dependencies resolution" | Replace with: spike bare `/brag-plus` command resolution (STACK open item) and **clean-profile install with `/brag` absent**. |
| HyperFrames pin `0.7.5` (ARCHITECTURE, PITFALLS) | **0.9.104**, exact pin, called by path, never `npx`. 0.7.5 compatibility is a Phase-1 spike. |
| Tart `cirruslabs/cli/tart`, 2.41.1 | **`openai/tools/tart` 2.42.0** (FSL-1.1-ALv2). |
| kokoro-onnx 0.5.0 | **0.6.1, Python 3.12 via `uv venv --python 3.12`** (host `python3` is 3.15 and is rejected: `<3.14`). |

## Executive Summary

brag-plus is a prose-orchestrated pipeline wrapped in a Claude Code plugin. A thin `SKILL.md` drives an interview, then hands deterministic work (preflight, voice synthesis, timing, encode, gates) to tested scripts behind one dispatcher (`bp`). Experts build this the way the owner's two reference videos did: write facts, then a cue script, synthesize voice first, produce visuals (HTML/GSAP mock-ups, animated screenshots, or Claude-scripted Tart VM footage), align narration to visuals, compose in HyperFrames, render, look at the frames, and encode for the web. Every visual mode converges on one contract (a visual track plus anchors) and two timeline policies (narration-led for mock-ups and screenshots, footage-led for VM), so compose, render and deliver contain no mode branches.

The recommended approach is to prove the whole narrated pipeline end to end on the cheapest visual mode (mock-ups with Kokoro), ship that as the MVP, and only then add ElevenLabs, formats and series, screenshots, and finally the VM mode, which is the largest and riskiest build. The stack is pinned and project-local: HyperFrames 0.9.104, Kokoro 0.6.1 in a uv-managed 3.12 venv under `${CLAUDE_PLUGIN_DATA}`, per-cue Whisper for word timings (one code path for both voice providers), raw HTTPS for ElevenLabs, and the Reference B encode recipe. Standalone means brag-plus owns its planning prose, tones and licensed audio, so there is no upstream plugin to drift against.

The main risks are all of the form "gates pass, product is wrong" or "environment is partly manual". Frame review must be a hard delivery gate (a fresh `review.txt` newer than the encode), because lint and check passed on visibly broken videos three times in the owner's projects. VM mode is partly manual (Screen Recording and Accessibility grants, monthly re-confirmation, per-app golden images) and must be honestly scoped, with a Linux GUI guest treated as an unproven feasibility spike. Privacy leaks on captured pixels, ElevenLabs free-plan commercial-use rights, CC-BY attribution surviving into the deliverables, and an unscrubbed repo going public are the other release-blocking risks. The last two are explicit v1 requirements (pre-publish scrub, comprehensive README).

## Key Findings

### Recommended Stack

Everything is installed per plugin into `${CLAUDE_PLUGIN_DATA}` (venv, `node_modules`, built recorder, golden manifest). Nothing stateful lives under `${CLAUDE_PLUGIN_ROOT}`. There are no silent install hooks: `bp tools` detects, the model asks per tool with sizes, then installs. Full detail: STACK.md.

**Core technologies:**
- **Plugin packaging** (`plugin.json`, single-repo `marketplace.json`, `skills/brag-plus/`): MIT, `claude plugin validate --strict`, no `dependencies`. Open item: confirm bare `/brag-plus` resolves, else add `commands/brag-plus.md`.
- **HyperFrames 0.9.104** (exact pin, Node >= 22, `node_modules/.bin/hyperframes`): compose, `check`, `snapshot`, `render`. Default quality is now `looks`; use `delivery` for masters and `--video-frame-format png` for UI footage. Skills read from the pinned package.
- **GSAP 3.14.2** vendored with a recorded sha256 (no CDN).
- **Kokoro (`kokoro-onnx` 0.6.1)** in a Python 3.12 venv via `uv`: offline default voice; `am_puck` speed 0.95 then `atempo 1.07` is proven. Models 326 MB + 28 MB from release `model-files-v1.1` with pinned sha256; serialize first run. Own `synth.py` for production, `hyperframes tts` (with `HYPERFRAMES_PYTHON`) for audition only.
- **ElevenLabs over raw HTTPS:** default `eleven_v4`, fallback `eleven_multilingual_v2`; filter voices to `category=premade` on the Free plan; key from environment only. `/with-timestamps` is character-level and v4 support is unverified, so it is never the primary timing path.
- **Word timing:** `hyperframes transcribe --model small.en` run **per cue** for both providers (whole-track transcription chains words across silences). Parakeet is an optional upgrade.
- **Playwright 1.65.1** (Node) and macOS `screencapture -l` for screenshots; Ken Burns on a wrapper div with `gsap.fromTo`.
- **Tart 2.42.0 from `openai/tart`** (`brew install openai/tools/tart`), `ghcr.io/cirruslabs/*` images, clone-per-take, SSH key auth. Host recorder is a Swift ScreenCaptureKit window recorder built on the user's machine as a self-signed `RecordWindow.app`, so the TCC grant survives rebuilds.
- **Audio assets (own, standalone):** CC BY 4.0 ende.app music (3-5 tracks) and CC0 Kenney SFX. Do not bundle Pixabay.
- **Delivery encode:** x264 crf 22, maxrate 5M, High, yuv420p, AAC 128k/48 kHz. Two-pass loudnorm with TP -3.0, gating the encoded file at -16 +/- 2 LUFS and true peak <= -1.5. Faststart, WebP poster <= 150 kB (cwebp) plus JPEG fallback, WebVTT captions.

### Expected Features

Re-scoped for standalone: everything FEATURES.md called "provided by /brag" is now **new work for brag-plus** (planning/storyboard references, tone presets, formats, music/SFX, compose handoff). It is small prose and assets, but it is in scope. Full detail: FEATURES.md.

**Must have (table stakes):**
- Run-start interview (topic, mode, voice, length, format, single vs series), with defaults, persisted to a run manifest
- Own planning, storyboard and tone references plus bundled licensed music and SFX (formerly "from /brag")
- Mock-up mode (HTML/GSAP), screenshot mode (Playwright/`screencapture`, pan/zoom), Tart VM recording (Claude-scripted, up to ~3 retakes)
- Kokoro voice-over by default, per-cue Whisper word timings, music ducked under voice, WebVTT captions
- Web-ready encode, standalone poster, paste-ready `<video>` snippet (muted autoplay with unmute control, `<track default>`, reduced-motion poster fallback), CC-BY credit carried into deliverables
- Per-tool install confirmation with sizes; re-run/edit manifest; **frame review as a hard delivery gate**
- Length beyond 25 s (own pacing rules; warn above ~45 s and suggest a series)
- **Pre-publish scrub and a comprehensive README** (v1 requirements, release-blocking)

**Should have (differentiators):**
- Claude-scripted real-app recording in an isolated VM (the moat), with retake-with-reasons and a frame-review rubric
- Voice audition (the real first line, several voices) and ElevenLabs as the optional paid provider with tier and cost warnings
- Narration tied to a facts file (every cue cites a fact ID), cursor and key overlays from the input log, scripted per-beat zoom
- Clip series with tabbed player, multi-format (16:9, 9:16, square) from one VO, privacy tooling for captured pixels

**Defer (v2+):**
- Site wiring beyond the snippet, always-on auto-zoom, burned-in captions, keycap hotkey-equals-spoken check, Parakeet as default, `.codex-plugin`
- Out of scope: R2/CDN hosting, extra TTS providers, voice cloning, social posting

### Architecture Approach

One skill, many references, one dispatcher. `SKILL.md` (target under ~150 lines, hard cap 500) is a router and gate enforcer. References load per stage and per mode. All deterministic work lives in `scripts/bp` subcommands that read and write `run.json` (the single source of truth) under `brag-plus-output/<run-id>/`. Order within a run is facts, script, voice, visuals, align, compose, render, review, deliver. Gates are files or exit codes that later steps refuse to proceed without. The architecture's `/brag` coupling layer (locator, contract hashes, drift) is removed by the reconciliation above, and brag-plus's own planning, tone and asset references take its place. Full detail: ARCHITECTURE.md (apply the reconciliation table).

**Major components:**
1. **SKILL.md + references** (interview, per-stage, per-mode, `gotchas.md` re-read at each gate), with `disable-model-invocation: true` and an unambiguous description
2. **`bp` CLI** (Python 3.12 via `uv run`, stdlib-first): preflight, run init, tool registry (`tools.json`, confirm-gated installs), gates
3. **Voice layer** (`kokoro`, then `elevenlabs`): synth, normalize to 48 kHz mono, ffprobe durations, per-cue Whisper, one `narration.timings.json` schema
4. **Visual front-ends** A mock-up, B screenshots, C Tart VM, all emitting `visual-track` + `anchors.json`
5. **Align/Place** with `narration-led` and `footage-led` policies, producing `timeline.json` and captions
6. **Compose / Render / Review gate / Deliver** with zero mode conditionals. Deliver refuses without a fresh `verdict: PASS`.
7. **VM subsystem:** golden recipe plus facts file, namespaced Tart wrapper (allowlist, `TART_NO_AUTO_PRUNE=1`, no `--vnc`), RecordWindow.app, per-target input driver behind one `input.jsonl` schema, grants tracker

### Critical Pitfalls

Dependency-on-`/brag` pitfalls (3 and 4) are retired by the reconciliation. The remaining top risks:

1. **Checks pass, video visibly wrong:** make frame review a hard stage on the final web encode, with dense frames around every beat (2 fps hides 250 ms animations). `review.txt` must be newer than the MP4 or delivery refuses. Blank-frame and black-edge detectors are supplements only.
2. **Premature generalization of two reference pipelines:** split into a small set of tested deterministic scripts and Claude-authored per-run artifacts. No scene DSL. Scene scripts are guard-heavy bash run as `bash script.sh`, never `source`d in zsh. Acceptance test: re-run both references with no owner-path literals.
3. **VM mode is partly manual and per-app:**
   - The host Screen Recording grant must belong to a stable self-signed helper app.
   - Grants re-prompt about monthly on host and guest, so track due dates and scan first frames.
   - The golden is a per-app, per-OS recipe with human checkpoints.
   - Dropped inputs make the retake budget fiction, so use per-beat guards, modifier invariants and take-count reporting.
   - Never claim "fully automated".
4. **Privacy and licensing on shipped pixels and audio:**
   - Use fixture data and window-only capture, run an OCR leak scan plus a human `leaks:` line, and strip metadata.
   - The ElevenLabs Free plan is non-commercial: check the tier, warn, and default to Kokoro on free.
   - CC-BY attribution must travel in the embed snippet and `CREDITS.md`, not only the README.
5. **Environment traps:**
   - Kokoro needs an explicit 3.12 venv and serial model warm-up with sha256.
   - Linux guests are easy on Xorg+xdotool and a consent-prompt maze on Wayland, so spike first.
   - Decide aspect ratio before recording: a 16:9 capture center-cropped to 9:16 keeps ~32% of the width.
   - Installs can hang on macOS GUI stubs, so check `xcode-select -p` first.

## Implications for Roadmap

Eight phases, ordered by dependency and risk. Mode A (mock-up) proves the shared backend first. VM comes last among the capture modes because it is the long pole and independent of the narrated pipeline. The two release-blocking cross-cutting requirements (scrub, README) get a final phase so they cannot be forgotten, with the README drafted incrementally.

### Phase 1: Plugin skeleton, standalone assets, spikes
**Rationale:** Everything sits on packaging, and the biggest unknowns (command naming, HyperFrames 0.9.104 vs the 0.7.5 compositions, clean install without `/brag`) are cheap to retire now and expensive later.
**Delivers:**
- `plugin.json` (MIT, no `dependencies`), single-repo marketplace, `LICENSE`
- `CREDITS.md` (credits `/brag` and its author as inspiration, MIT notice for adapted text)
- Thin `SKILL.md`, own planning/storyboard/tone references, `gotchas.md`
- Bundled ende.app music and Kenney SFX with `assets/manifest.json`
- Spikes:
  - bare `/brag-plus` command resolution
  - HyperFrames 0.9.104 smoke test of the old Reference A composition (`check`, snapshots, compare to shipped MP4)
  - clean-profile install with `/brag` absent
  - re-read of the ende.app license terms
  - **Linux GUI guest feasibility spike (Xorg + xdotool, 20 s recorded take), started here so Phase 8 has facts**

**Addresses:** Standalone, own planning refs, licensed audio, packaging.
**Avoids:** Pitfalls 2 (decide deterministic-vs-generated split), 17 (context bloat, description clarity), 16 (license records).

### Phase 2: Run workspace, tool registry, preflight
**Rationale:** Every stage reads and writes `run.json` and needs to know which tools are confirmed. Define the manifest schema before modes multiply.
**Delivers:**
- `bp run init`, `run.json` schema, resume logic, `.gitignore` for takes and renders
- `tools.json` registry, two-phase preflight (`brag-plus-doctor`, `hyperframes doctor --json`)
- Per-tool confirm flow with sizes (Kokoro ~326+28 MB, Whisper small.en ~466 MB, macOS image tens of GB, Chromium)
- Pinned HyperFrames and Playwright installs under `${CLAUDE_PLUGIN_DATA}`
- uv 3.12 venv creation with interpreter assertion, host and disk checks, telemetry-off env

**Uses:** uv, pnpm, brew, `HYPERFRAMES_PYTHON`.
**Avoids:** Pitfalls 13 (interpreter), 18 (install hangs), 19 (disk preflight).

### Phase 3: Voice backend (Kokoro) and timing
**Rationale:** Voice precedes visuals in every mode, and the timing schema is the backend's spine. Freeze it only after a real run.
**Delivers:**
- `synth.py` (serial first run, sha256-checked model warm-up, per-cue synth, `atempo`, 48 kHz mono)
- `phonemes.txt` review and per-cue `hyperframes transcribe`
- `narration.timings.json`
- Voice audition (write WAV paths if there is no audio device)
- Reword-don't-respell workflow
- Placement-based WebVTT writer

**Avoids:** Pitfalls 12 (whole-track Whisper, amix normalize, atempo order), 13 (race, mispronunciation).

### Phase 4: Mock-up mode end to end (first shippable MVP)
**Rationale:** The cheapest visual mode exercises the `narration-led` policy and the whole compose/render/review/deliver chain.
**Delivers:**
- Composition templates (opacity-0 non-intro scenes, inline `@font-face`, vendored GSAP, ducking 0.30 to 0.10, 1.5 s fade)
- Compose + `check`, draft then master render
- **Frame-review gate:** contact sheet, dense frames, `review.txt`, and deliver refuses without a fresh PASS
- Encode, loudness gate on the encoded file, poster (WebP + JPEG), captions
- Embed snippet (muted autoplay, unmute, `<track default>`, reduced-motion) with the CC-BY credit in snippet and `CREDITS.md`
- Length beyond 25 s with pacing rules, minimal manifest hashing, metadata strip

**Acceptance:** runs with `/brag` not installed.
**Addresses:** Interview, mock-ups, voice, captions, encode, poster, snippet, credits, frame review, long form.
**Avoids:** Pitfalls 1, 12, 16, 21, 23.

### Phase 5: ElevenLabs, formats, and series
**Rationale:** Once timing is provider-agnostic, a second provider validates the interface. Formats and series are backend fan-out with no new capture tech, and must land before VM so series is not retrofitted.
**Delivers:**
- ElevenLabs provider: raw HTTPS, env-only key, tier check and **Free-plan commercial-use warning**, premade-voice filter, character-count cost estimate, concurrency <= 2, content-hash cache and locked audio, `eleven_v4` with v2 fallback
- Voice audition across providers
- 9:16 and square relayout (landscape first, then portrait)
- Per-clip manifests, tabbed series player and series embed snippet, per-clip LUFS consistency

**Avoids:** Pitfalls 15, 10 (format policy), 21.

### Phase 6: Screenshot mode
**Rationale:** Moderate effort and a large realism gain. It also exercises the privacy rule on captured pixels before the VM does.
**Delivers:**
- Playwright capture (fresh context, fixtures, `deviceScaleFactor: 2`, masks) and `screencapture -l` for desktop
- Pan/zoom shot scenes (wrapper-div GSAP at 2x source)
- Privacy sweep and OCR leak scan with a `leaks:` line, plus a DND checklist

**Avoids:** Pitfall 14.

### Phase 7: Tart VM mode (macOS guests, then web-in-VM)
**Rationale:** The long pole. It needs the `footage-led` policy and `anchors.json`, and voice durations size the scene waits. Scope it honestly as partly manual and per-app.
**Delivers (in sub-order):**
1. Recorder and input driver build/sign with a stable identity and a guided grants flow (host Screen Recording; guest Accessibility/replayd), with grant due-date tracking
2. Golden recipe plus facts file for one macOS app target, neutral names, key-only SSH
3. Session runner with namespaced Tart wrapper (allowlist, no `--vnc`, `TART_NO_AUTO_PRUNE=1`), lock, trap cleanup, background runs
4. Frame review and retake ladder with cost reporting
5. CFR normalize, sync gate, cursor composite from `input.jsonl`
6. `footage-led` align
7. Web-in-VM on a macOS guest (host Playwright is the default; use the VM only when OS chrome or isolation matters), aspect decided before recording

Includes cleanup and revoke instructions (`tccutil reset ScreenCapture`).
**Avoids:** Pitfalls 5, 6, 7, 8, 10, 11, 14, 19, 20.

### Phase 8: Linux VM target, hardening, scrub, README
**Rationale:** Linux depends on the Phase 1 spike outcome, so it is either built or explicitly marked unsupported. Hardening, scrub and README are release gates that need every mode to exist.
**Delivers:**
- Linux target per the spike (Xorg + xdotool behind the same `input.jsonl` schema), or documented "unsupported/experimental"
- Upstream-drift CI for HyperFrames only
- Fresh-agent re-run of both reference projects with no owner-path literals
- Token-budget check for mock-up vs VM runs
- **Comprehensive README:** how it was built with Claude Code + GSD from the Reference A and Reference B pipelines, what it is for, modes, voice, pipeline, install, usage, prominent `/brag` credit, honest VM-manual-steps and ElevenLabs commercial caveats
- **Pre-publish scrub:** home paths, local dev-folder paths, usernames, hostnames, keychain paths and email removed; `<skill-dir>`/`$HOME`/relative paths only; a grep over the entire git history comes back empty (history rewrite if needed). Done before the repo goes public.

Optional site wiring stays deferred. The snippet is the finish line unless v1 capacity remains.
**Avoids:** Pitfalls 9, 22, 2 (acceptance), 17 (budget).

### Phase Ordering Rationale

- P2 to P3 to P4 is strictly sequential: run model, then timing schema, then backend proven on a real run. Prove the convergence contract with Mode A first and Mode C second (the two references are exactly those two policies).
- P5 (second provider, series, formats) comes before P7 so the manifest and snippet are not retrofitted for series.
- P6 comes before P7 so the privacy rule is exercised on cheap captures before the VM adds golden naming and guest leakage.
- P1 spikes de-risk three unknowns (command naming, HyperFrames 0.9.x compatibility, Linux GUI) before anything is planned on top of them.
- Scrub and README are last because they audit the finished tree. Start the README skeleton and `CREDITS.md` in P1 and update them per phase. Run the scrub grep as a CI check from P1 so leaks never accumulate, then do the final history rewrite at the end.
- P5, P6 and P7 are independent after P4 and can be reordered or parallelized. P7 should not start before P5 settles the manifest.

### Research Flags

Phases likely needing deeper research during planning (`/gsd-plan-phase --research-phase <N>`):
- **Phase 1:** HyperFrames 0.7.5 to 0.9.104 composition compatibility (LOW confidence), bare `/brag-plus` command resolution, Linux GUI guest feasibility spike, ende.app license re-read (HTTP 403 during research).
- **Phase 5:** ElevenLabs `eleven_v4` on `/with-timestamps`, Free-plan commercial-rights wording, concurrency limits, character-to-credit rates. Reframing recorded footage to 9:16 is undecided (record at native aspect vs relayout).
- **Phase 7:** Generalizing golden provisioning has no reference implementation (highest risk). Image names are MEDIUM confidence. Macro open items: macOS VM concurrency limit and auto-prune behavior on Tart 2.42.0/macOS 27, cursor compositing and keycap overlays, and web-in-VM (inferred, not exercised).
- **Phase 8:** Linux guest (Xorg image recipe, frame rate on virtio display, xdotool environment), conditional on the spike. Git-history rewrite strategy for the scrub.

Phases with standard patterns (skip research-phase):
- **Phase 2:** tool registry, venv, pinned installs are well understood.
- **Phase 3:** Kokoro synth, per-cue Whisper, atempo and VTT are proven in both references and verified end to end in STACK research.
- **Phase 4:** compose/render/encode/poster/snippet follow the proven Reference B and Reference A recipes. Re-verify defaults that changed since 0.7.5 (`looks` quality, `check`, `--wait`, scene id matching).
- **Phase 6:** Playwright and GSAP Ken Burns are documented. Verify `screencapture` flags on the current macOS during implementation.

## Confidence Assessment

| Area | Confidence | Notes |
|------|------------|-------|
| Stack | HIGH (MEDIUM on ElevenLabs, audio licenses, Tart image names, Linux GUI) | Versions and CLI flags verified against live registries and by running 0.9.104 and Kokoro 0.6.1. ende.app license page was unreachable. ElevenLabs v4 timestamps and Free-plan commercial rights are unverified. |
| Features | MEDIUM-HIGH | The owner's two RUNBOOKs are first-party (HIGH). Competitor claims are vendor-authored (MEDIUM). Re-scoping for standalone moves "provided by /brag" items into new work without changing the feature set. |
| Architecture | MEDIUM-HIGH | Pipeline, convergence contract and VM safety model are HIGH (derived from working reference code). The `/brag` coupling section is obsolete and superseded. Linux guest and ElevenLabs details are LOW-MEDIUM. |
| Pitfalls | HIGH for owner-retrospective and locally verified items; MEDIUM-LOW for web-only facts | Dependency-related pitfalls retired. Remaining web-only facts (monthly TCC re-prompt, Wayland input, ElevenLabs limits, skill listing budget) are LOW in the source file. |

**Overall confidence:** MEDIUM-HIGH. The shared narrated pipeline is well proven. Uncertainty concentrates in VM generalization, Linux GUI, ElevenLabs details, and 0.9.x compatibility.

### Gaps to Address

- **HyperFrames 0.9.104 vs 0.7.5 compositions:** Phase-1 spike (`check`, snapshot every scene, compare to shipped MP4). Fall back to a documented older pin only if regressions appear. Audit changed defaults and the 45 s scene-wait trap (timeline key, host id and scene root id must match).
- **Bare `/brag-plus` command:** Phase-1 spike. Add `commands/brag-plus.md` if only `/brag-plus:brag-plus` resolves.
- **Linux GUI guest:** Phase-1 spike, with the decision recorded before Phase 8 is planned. Otherwise ship Linux as terminal-only or unsupported.
- **ElevenLabs:** verify v4 on `/with-timestamps` with one live call (do not rely on it). Confirm Free-plan commercial-use wording. Check the tier via the subscription endpoint and warn in the picker.
- **Kokoro voice parity:** `model-files-v1.1` vs HyperFrames' v1.0 export for `am_puck` is unverified. Audition once before committing, and keep the v1.0 fallback.
- **Kokoro model license:** verify the wording before any "free for commercial use" claim.
- **ende.app license:** re-read https://ende.app/en/standard-license. Treat attribution as required either way, and add "edited: looped, faded" wording. Verify the OpenGameArt keyboard SFX license before bundling, or skip it.
- **VM golden generalization:** there is no reference for a user-facing "create a golden for my app" flow. Ship "one golden per app per macOS version", guided and resumable, with human checkpoints.
- **Vertical/square for recorded footage:** decide record-native-aspect vs relayout before Phase 7 planning, and forbid naive crops.
- **Tart:** confirm the macOS-VM concurrency limit and auto-prune behavior on 2.42.0/macOS 27. Keep a rollback binary and do not auto-upgrade from the host's 2.41.1.
- **History scrub mechanics:** choose the rewrite approach (filter-repo or fresh-history squash) and wire the grep check into CI early.

## Sources

### Primary (HIGH confidence)
- HyperFrames `hyperframes@0.9.104` (npm; installed, `--help` read, bundled `dist/skills/*` unpacked) and https://github.com/heygen-com/hyperframes
- Claude Code docs: plugins-reference, plugin-marketplaces, skills (code.claude.com)
- kokoro-onnx PyPI JSON (0.6.1, `>=3.10,<3.14`), release `model-files-v1.1`, local `create_timed` run with `am_puck`
- Tart: https://github.com/openai/tart (docs, LICENSE FSL-1.1-ALv2), `openai/homebrew-tools` formula
- Owner's reference pipelines (working code): Reference A `RUNBOOK.md`; Reference B `video/RUNBOOK.md`, `vm/{lib.sh,session.sh,GOLDEN.md}`, `tools/{record-window.swift,synth.py,build-clip.py,normalize.sh,publish.sh}`; both retrospectives and phase RESEARCH/SUMMARY files
- Playwright 1.65.1 docs; MDN WebVTT format

### Secondary (MEDIUM confidence)
- ElevenLabs docs (models, with-timestamps, voices search, pricing, publishing help-center)
- Kenney.nl CC0 pack pages; cirruslabs image-template READMEs (VM image names)
- `/brag` v0.6.0 source (inspiration only, no longer a dependency), used for feature comparison and credit
- Competitor material (Screen Studio, Arcade, Supademo, Loom, Remotion generators): vendor-authored, feature existence only
- Hero-video embed guidance (Mux, Viget, web.dev)

### Tertiary (LOW confidence, needs validation)
- Monthly macOS Screen Recording re-prompt (9to5Mac, TidBITS)
- Wayland input/portal behavior (semicomplete, GNOME Mutter, KDE bug tracker)
- ende.app / filmmusic.io license wording (conflicting on whether credit is mandatory)
- ElevenLabs concurrency and rate-limit behavior; Claude Code skill-listing budget numbers (sources conflict)
- Tart VM concurrency limit and auto-prune behavior (from memory/FAQ)

---
*Research completed: 2026-11-28*
*Ready for roadmap: yes*
