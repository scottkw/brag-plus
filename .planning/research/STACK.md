# Technology Stack

**Project:** brag-plus (Claude Code plugin that generates narrated product-demo / website-hero videos on macOS)
**Researched:** 2026-11-28
**Overall confidence:** MEDIUM-HIGH (versions and CLI flags verified against live registries, CLIs and source; a few items flagged LOW/MEDIUM below need a smoke test in their phase)

**Scope change applied (from coordinator):** brag-plus is standalone. There is NO plugin dependency on `/brag` and no reading of its installed files. `/brag` is credited as inspiration only. Music/SFX are sourced independently (section "Audio assets") and HyperFrames is provisioned independently (section "HyperFrames"). The reference pipelines (<reference-a>, <reference-b>/video) are mined for proven recipes, not depended on at runtime.

## Headline findings (things that differ from the PROJECT.md / reference-pipeline assumptions)

1. **HyperFrames is at 0.9.104 (2026-11-27), not 0.7.5.** It ships ~100 patch releases per month. The reference compositions were authored on 0.7.5 (June 2026). Pin an exact version, and smoke-test the old compositions before adopting a new pin. (HIGH, npm registry.)
2. **Tart moved to `openai/tart`** (Cirrus Labs joined OpenAI, April 2026). Current: **2.42.0** (2026-11-17), license **FSL-1.1-ALv2**. `brew install cirruslabs/cli/tart` is dead: `tart.rb` is no longer in `cirruslabs/homebrew-cli`. Use `brew install openai/tools/tart`. The `ghcr.io/cirruslabs/*` images are still the image namespace. (HIGH, GitHub API + formula source.)
3. **kokoro-onnx is 0.6.1** (Python `>=3.10,<3.14`), and 0.6.0 added `create_timed()` (phoneme-level timings from the model's duration output) which needs a re-exported model from release `model-files-v1.1`. I verified it end to end with `am_puck`. (HIGH, ran it.)
4. **`hyperframes tts` can use a venv** via `HYPERFRAMES_PYTHON=<venv>/bin/python`. That removes the reference runbook's "synthesise outside the CLI" workaround, though the project still wants its own per-cue synth script (see TTS). (HIGH, read CLI source.)
5. **ElevenLabs has a new flagship, `eleven_v4`** (launched 2026-09-28). Its `/with-timestamps` endpoint returns character-level (not word-level) alignment. Support for that endpoint on v4 is unverified. (MEDIUM.)
6. **Claude Code plugin dependency tags are `<plugin>--v<version>`.** Moot now for `/brag`, but it matters for brag-plus's own release tagging (`claude plugin tag`).

## Recommended Stack

### Plugin packaging (Claude Code)

| Technology | Version | Purpose | Why |
|------------|---------|---------|-----|
| `.claude-plugin/plugin.json` | schema per code.claude.com (verified 2026-11-28) | Manifest. Required key is only `name`. Set `name: "brag-plus"`, `version`, `description`, `author`, `license`, `repository`, `keywords` | `claude plugin validate` is the authoritative check; run it with `--strict` in CI. Name `brag-plus` passes the reserved-name rules (no `claude-`/`anthropic-` prefix). |
| `.claude-plugin/marketplace.json` | same | Single-repo marketplace (`name`, `owner`, `plugins[{name, source: "./", description}]`) | Same shape `/brag` uses, so install is `/plugin marketplace add <owner>/brag-plus` then `/plugin install brag-plus@brag-plus`. Pick a marketplace `name` unlikely to collide (a user cannot have two marketplaces with one name). Entry `name` must equal manifest `name`. |
| `skills/brag-plus/SKILL.md` + `references/`, `scripts/`, `assets/` | n/a | The skill. Heavy detail lives in `references/step-*.md` loaded on demand; helper scripts in `scripts/` | Standard layout; `skills/` is auto-scanned. Skill and agent Markdown can use `${CLAUDE_PLUGIN_ROOT}` inline; it is NOT in the environment of Bash-tool commands, so the SKILL.md must pass resolved paths into every script call. |
| `${CLAUDE_PLUGIN_DATA}` | n/a | Persistent per-plugin dir (`~/.claude/plugins/data/<id>/`), survives plugin updates | Put the Python venv, the pinned HyperFrames `node_modules`, the built `RecordWindow.app`, model files and the golden-VM manifest here, never under `${CLAUDE_PLUGIN_ROOT}` (changes on every update). |
| `bin/` (optional) | n/a | Executables on the Bash tool's PATH while the plugin is enabled | Good home for `brag-plus-doctor` (read-only preflight). Not installable on claude.ai/Cowork, which is fine (macOS-only product). |
| `claude plugin tag --push` | Claude Code >= 2.1.319 era | Release tags `brag-plus--v<version>` | Needed if anyone ever constrains a version of brag-plus. |
| `dependencies` | n/a | **Do not declare any.** | Per scope change: no `/brag` dependency and no cross-marketplace allowlist. Also avoids needing `allowCrossMarketplaceDependenciesOn` in `marketplace.json`. |

Notes:
- **No silent install hooks.** PROJECT.md requires a per-tool confirmation, so do not use a `SessionStart` hook to install anything. The skill's preflight step detects missing tools (`brag-plus-doctor` + `hyperframes doctor --json`) and asks before each install.
- **Do not use `userConfig` `sensitive: true` for the ElevenLabs key.** Sensitive values are masked out of skill content and not exported to Bash-tool commands. Read `ELEVENLABS_API_KEY` from the environment, as PROJECT.md specifies.
- **Open verification item (MEDIUM):** a plugin skill is namespaced (`/brag-plus:brag-plus`). Confirm in Phase 1 whether the bare `/brag-plus` form resolves; if not, add a `commands/brag-plus.md` (or a `commands` map entry) so the user-facing command is exactly `/brag-plus`.
- Optional: also ship `.codex-plugin/plugin.json` later; out of scope for v1.

### Video composition and render (HyperFrames)

| Technology | Version | Purpose | Why |
|------------|---------|---------|-----|
| `hyperframes` (npm, Apache-2.0) | **0.9.104 (pin exactly; re-pin deliberately)** | Compose (HTML + GSAP), `lint`/`check`, `snapshot`, `render` | The reference pipelines' engine. `latest` moves daily; floating breaks reproducibility. Installed per-plugin into `${CLAUDE_PLUGIN_DATA}` with `pnpm add hyperframes@0.9.104 --ignore-scripts` (verified to install cleanly), invoked by path (`node_modules/.bin/hyperframes`), never `npx`. Requires Node >= 22 (reference host runs 24.22.1). |
| Node.js | 22+ (24 LTS recommended) | Runtime for HyperFrames, Playwright | HyperFrames `engines.node >= 22`. |
| GSAP | 3.14.2 (HyperFrames' own alias pin; 3.15.1 is the npm latest) | Animation timelines | Vendor the file in the composition (no CDN) and record its sha256 as the references do. Stay on HyperFrames' tested 3.14.2. |
| FFmpeg / ffprobe | 8.x-9.x (host has 9.1; reference used 9.0.2) | Encode, loudness, frames, normalize | Required by HyperFrames. Note: `hyperframes doctor` warns that loudness numbers are only comparable on ffmpeg 8.0.1; so measure the final MP4 with `ebur128` yourself, as the reference does, rather than trusting any single tool's numbers. |
| Chrome / Chromium | any current | HyperFrames render capture | Uses system Chrome if present; else `hyperframes browser ensure` downloads one. Gate the download behind confirmation. |

**HyperFrames CLI commands you need (all verified with `--help` on 0.9.104):**

| Job | Command |
|-----|---------|
| Preflight | `hyperframes doctor --json` (always exits 0; gate on `.ok`) |
| Lint while authoring | `hyperframes lint` |
| Single gate before render | `hyperframes check --json` (lint + runtime + layout + contrast; `validate`/`inspect`/`layout` are deprecated aliases of it) |
| See frames | `hyperframes snapshot --at 1.4,4,20` then read the PNGs |
| TTS (Kokoro only) | `hyperframes tts <text|file> --voice am_puck --speed 0.95 -o out.wav` (`--list` for voices) |
| Word timings | `hyperframes transcribe <audio> --model small.en --json` (engine `auto`: Parakeet if installed, else whisper.cpp) |
| Render | `hyperframes render --fps 30 --quality draft|looks|delivery -o <abs path>`; `high` is still accepted as an alias of `delivery`; `--video-frame-format png` for UI recordings and screen captures; `--format mp4`; `--crf`, `--max-bitrate`, `--keyframe-interval` exist |
| Camera moves | `hyperframes catalog --tag camera --json` |

Defaults changed since 0.7.5 that the roadmap must account for: default render quality is now `looks` (CRF 16); `--wait` serializes concurrent renders by default; `--strict` fails on lint errors; scene timeline key, host id and scene root id must all match or each scene waits 45 s and renders static frames.

**Provisioning HyperFrames skills independently of `/brag` (decision):** the pinned npm package already contains the authoring skills at `node_modules/hyperframes/dist/skills/{hyperframes,hyperframes-cli,media-use}/` (verified by unpacking 0.9.104). brag-plus's own SKILL.md reads those files by path from its pinned install, so skills and CLI are always the same version, there is no network at read time, and nothing depends on another marketplace. Do NOT add a dependency on the separate `hyperframes@hyperframes` plugin: its git tags are `v0.9.x` (not `hyperframes--v…`), so version constraints cannot resolve, and it would float independently of the pinned CLI. Caveat: the `hyperframes-registry` skill is not in the npm bundle, but the CLI's `catalog`/`add` commands are. The bundled skills' own boilerplate asks the agent to send a "usage note" and to call `hyperframes events`; brag-plus's SKILL.md should instead set `HYPERFRAMES_NO_TELEMETRY=1` and `HYPERFRAMES_NO_UPDATE_CHECK=1` (both real env vars found in the CLI source) for every call, since videos of private products are the use case. (HIGH for presence of skills/flags; MEDIUM that skipping the beacon has no side effects.)

**Upgrade path:** the old compositions (0.7.5) must be re-checked on 0.9.x: run `check`, snapshot every scene, compare against the existing MP4s, before the pin is bumped. Treat as a Phase-1 spike. (Flag: LOW confidence the 0.7.5 compositions render identically on 0.9.104.)

### Text-to-speech and word timing

| Technology | Version | Purpose | Why |
|------------|---------|---------|-----|
| `kokoro-onnx` (PyPI) | **0.6.1** (`Requires-Python >=3.10,<3.14`) | Offline default voice | Maintained line; adds `create_timed()`. Reference pipelines used 0.5.0 (also fine). The system `python3` on this host is 3.15.2, which is rejected: build the venv with `uv venv --python 3.12` (3.12 is what both references proved; 3.13 also allowed). |
| Python venv | 3.12 via `uv` 0.13.x | Isolated env in `${CLAUDE_PLUGIN_DATA}/venv` | User rule: never install globally. Dependencies resolve to numpy 2.5.x, onnxruntime 1.32.0 (ARM64 macOS wheels for cp311-cp314 exist), `espeakng-loader`, `phonemizer`. Plus `soundfile`. |
| Kokoro model | `kokoro-v1.0.onnx` from release `model-files-v1.1` (325,505,369 bytes, sha256 `beb0d1848dee9a49da392cc3df26958d46cfa35d321edf434f52949153f0df3a`) and `voices-v1.0.bin` (28,214,398 bytes, sha256 `bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d`) | Weights (about 326 MB + 28 MB; the install prompt must say so) | The v1.1-release re-export has the duration output and float speed. Verified: `create_timed` works with `am_puck`, 74 phoneme timings for a 4.5 s line. **Fallback:** HyperFrames' own pinned `model-files-v1.0` model (sha256 `7d5df8ec…a6c5`, no duration output) at `~/.cache/hyperframes/tts/`, which the references used and which `hyperframes tts` downloads itself. Voice parity of the two exports for `am_puck` is unverified (LOW): audition once before committing. |
| `hyperframes tts` | 0.9.104 | Quick audition samples | Works once `HYPERFRAMES_PYTHON` points at the venv. Gives voice audition with zero custom code. |
| Own `synth.py` | n/a | Production narration | Mine `<reference-b>/video/tools/synth.py`: per-cue `kokoro.create(...)`, voice/speed args, post `atempo` and 48 kHz mono resample, measure durations after atempo, write `phonemes.txt` so mispronunciations are caught. Runs under `python -I`. Serialize the first run (parallel first-run TTS races the model download). |
| ElevenLabs HTTP API | `POST /v1/text-to-speech/{voice_id}` | Optional premium voice when `ELEVENLABS_API_KEY` set | Call it with raw HTTPS (curl or stdlib `urllib`). No SDK dependency (PyPI `elevenlabs` is 2.80.0, adds nothing needed). HyperFrames' own docs do the same with curl. |

**Kokoro facts:** voices are prefixed (`a`=American English, `b`=British, plus es/fr/hi/it/ja/pt/zh); 54 voices in `voices-v1.0.bin`; `am_puck` speed 0.95 then `atempo 1.07` is the proven Reference A/Reference B setting. Non-English phonemization needs `brew install espeak-ng`. Reword rather than respell mispronounced words.

**ElevenLabs facts (HIGH unless noted; official docs read 2026-11-28):**
- Models: `eleven_v4` (100,000-char limit, 90+ languages, docs recommend for video narration), `eleven_v4_turbo` (real-time), `eleven_v3` (5,000), `eleven_multilingual_v2` (10,000, long-form stable), `eleven_flash_v2_5` (40,000). `eleven_turbo_v2`/`v2_5` are deprecated. Always set `model_id` explicitly. **Default recommendation: `eleven_v4`, with `eleven_multilingual_v2` as the user-selectable stable fallback.** v4 follows inline audio tags like `[whispering]`; narration text must be stripped of anything that could be read aloud.
- Voice listing: `GET https://api.elevenlabs.io/v2/voices?page_size=100&category=premade` (header `xi-api-key`; paginate with `next_page_token`/`has_more`). Each voice has `preview_url` (an mp3 that costs no credits) and `labels`. **On the Free plan, Voice Library voices cannot be used via the API**, so filter to `category=premade` (plus the user's own `cloned`/`professional`) to avoid mid-run failures. Audition design: browse `preview_url` samples free, then synthesize the real first cue (about 100 characters) with the top 2-3 voices.
- Pricing (pricing page, 2026-11-28): $0.08 per 1,000 characters for v4/v3/multilingual v2; Flash $0.04. Free plan: 10,000 characters/month, API allowed. Starter $6/mo for 75,000. A 45 s narration is about 600 characters, roughly $0.05 per take. The launch promo (v4 at $0.022/1k) ended 2026-10-12. Commercial-use rights of Free-plan output are not stated on the pricing page: tell the user to check their plan before publishing. (MEDIUM.)
- Output: `output_format=mp3_44100_128` (default; higher-fidelity formats are paid-tier), convert to wav/48 kHz with ffmpeg.
- **Alignment:** `POST /v1/text-to-speech/{voice_id}/with-timestamps` returns `audio_base64` plus `alignment` and `normalized_alignment`, each with `characters`, `character_start_times_seconds`, `character_end_times_seconds`. **Character-level only; word grouping is on you.** Whether `eleven_v4` is supported on this endpoint is not stated in the docs: **verify with a live smoke call before relying on it (LOW).** Do not make it the primary timing path.
- Useful request params: `voice_settings.speed`, `seed`, `previous_text`/`next_text` (prosody continuity across per-cue calls), `pronunciation_dictionary_locators` (max 3), `apply_text_normalization`.

**Word timing decision (opinionated):**
- **Primary, for every provider: transcribe each cue separately** with `hyperframes transcribe <cue.wav> --model small.en --json` (whisper.cpp 1.9.6 via Homebrew, `ggml-small.en.bin` about 466 MB). Transcribing the whole narration chains words across silences (both retrospectives). One code path for Kokoro and ElevenLabs. Always pass `--model` explicitly (the non-`.en` models are needed for non-English; `.en` models translate to English).
- **Optional accuracy upgrade:** `hyperframes models install parakeet` (engine `auto` then prefers it; HyperFrames says it is faster and more accurate). Untested here, size unknown (LOW); offer it, do not require it.
- **Cheap cross-check / future fast path:** Kokoro `create_timed()` gives phoneme timings with word boundaries at space phonemes; mapping to script words is error-prone around numbers and punctuation, so use it to sanity-check cue durations, not as the primary caption source in v1.
- ElevenLabs `with-timestamps` is a fallback for exact cue-internal alignment only after the smoke test above.

### Visuals: screenshots and stills

| Technology | Version | Purpose | Why |
|------------|---------|---------|-----|
| Playwright (npm) | **1.65.1** | Web screenshots; optional host-side browser capture | Already the reference QA tool (1.62.1). Use the Node package, not Python (Python `playwright` is 1.65.2, `>=3.10`; one language less to install). Reuse browsers already in `~/Library/Caches/ms-playwright`; `playwright install chromium` is a confirm-gated download. |
| macOS `screencapture` | built in | Desktop (non-web) screenshots | `-x` (silent), `-o` (no window shadow), `-l <windowID>` or `-R x,y,w,h`; needs Screen Recording granted to the parent terminal app. Phase must verify flags on the current macOS (MEDIUM; behavior on macOS 27 not exercised here). |
| Source-still prep | n/a | Ken Burns inputs | Capture at `deviceScaleFactor: 2`, `scale: 'device'`, `animations: 'disabled'`, PNG; use `mask` for anything personal. |

**Animating stills (HyperFrames official mechanism, from its `motion.md`):** tween `scale` and `x`/`y` on a **wrapper `div` inside the clip, never on the timed media element**, chained on one GSAP timeline; use `gsap.fromTo` (not `from`) inside scene files so seek-back does not drift; do not set the start state via CSS `transform` (lint rule `gsap_css_transform_conflict`). Give the wrapper `overflow:hidden` and the `img` `object-fit: cover`. Provide stills at 2x the canvas (e.g. 3840 px wide for a 1920 canvas with up to ~1.15x zoom) so zoom stays crisp. Prefer slow, eased moves (`sine.inOut`); HyperFrames' own guidance for "too fast" is 0.7x speed. `hyperframes catalog --tag camera` lists ready-made moves. Optional: Playwright 1.59+ `page.screencast.start({ path, fps })` (fps option 1.64, default 25, Firefox/WebKit capped at 25) records a host-side browser to webm, but it is JPEG-frame based and low fidelity; use it only as a no-VM fast path, not as the quality path.

### Real recording: Tart VM + ScreenCaptureKit

| Technology | Version | Purpose | Why |
|------------|---------|---------|-----|
| Tart | **2.42.0** (2026-11-17); host currently has 2.41.1 (tarball install, works) | VM runner | `brew install openai/tools/tart` (formula depends on `openai/tools/softnet`, requires macOS Ventura+). Tarball alternative: GitHub release `tart.tar.gz` from `openai/tart`; run `tart.app/Contents/MacOS/tart` so the embedded provisioning profile applies. Do not auto-upgrade: Reference B keeps a rollback copy; offer the upgrade, do not force it. License FSL-1.1-ALv2 (copyright OpenAI): fine for this use; read `LICENSE` in `openai/tart`, because the tart.run licensing page is stale. (HIGH.) |
| macOS guest image | `ghcr.io/cirruslabs/macos-{golden-gate,tahoe,sequoia,sonoma}-{vanilla,base}:latest` | Guest for macOS apps and browsers | `vanilla` = clean OS with auto-login and SSH, no extras (recommended for clean demos; you provision your own golden). `base` adds Homebrew and the Tart guest agent (`tart exec`). `admin`/`admin`. golden-gate (macOS 27) requires a macOS 27 host for provisioning (host here: Darwin 27.2). Pull is large: the reference VMs occupy 31-41 GB on disk. (Names MEDIUM: taken from the image-templates README and Packer templates; `ghcr` listing not queried.) |
| Linux guest image | `ghcr.io/cirruslabs/{ubuntu,debian,fedora}:latest`, `ubuntu:24.04`, `debian:trixie`, `fedora:42` | Linux demos | **Headless cloud images** (Ubuntu cloud-image based; 20 GB minimum disk; `tart set <vm> --disk-size 50`). A GUI demo needs a desktop installed (e.g. an XFCE or `ubuntu-desktop-minimal` golden you build), or the Omarchy desktop image (`ghcr.io/cirruslabs/omarchy:latest`, 1440x900). Terminal-only demos work in the console window. (MEDIUM; GUI path unverified, research flag.) |
| Access | SSH key you generate | Drive the guest | `tart ip <vm>` then `ssh admin@<ip>`. Install your own ed25519 key, pin the host key in a private `known_hosts`, disable password and keyboard-interactive login in the golden (Reference B did exactly this). `tart exec <vm> <cmd>` works with the Tart Guest Agent (preinstalled on non-vanilla Cirrus images). Use SSH as the baseline since it works on vanilla and Linux. |
| Display | `tart set <vm> --display 1280x720 --no-display-refit` | Fixed capture size | macOS units default to points (retina 2x: 1280x720pt = 2560x1440 px), Linux default to pixels. Refit off, or the capture rescales. Set only while the VM is stopped. Output clips are still delivered at 1920x1080. |
| Clone per take | `tart clone <golden> <run>` (APFS clone), `tart delete` after | Reproducible retakes | Never boot the golden for a take. Guard every `tart` call through one wrapper; refuse `--vnc` and `--no-graphics` (they remove the window the recorder captures). |
| Recorder | Swift 6.x, `SCStream` + `SCRecordingOutput` (macOS 15+), target `arm64-apple-macos15.0` | Capture the Tart window | Mine `record-window.swift`: `SCContentFilter(desktopIndependentWindow:)` on the single Tart window whose title matches, `showsCursor=false`, `minimumFrameInterval 1/60`, `.mov` H.264, report JSON with first/last frame wall times (used for the log-to-video sync gate), exit codes for denied/window-count/geometry. Wrap it in an `.app` bundle (`LSUIElement`), launched via `open -g -n -W`, so the Screen Recording grant belongs to the helper, not to Terminal/Claude Code. Build on the user's machine with `xcrun swiftc` (needs Xcode CLT) and sign with a per-user self-signed code-signing identity in a dedicated keychain, so the designated requirement (and therefore the TCC grant) survives rebuilds. |

**Alternatives rejected for capture (HIGH, from retrospectives + SCK behavior):**

| Alternative | Why not |
|-------------|---------|
| `tart run --vnc` capture | Low quality; the references explicitly record the window, never VNC. |
| `screencapture -v` / `ffmpeg -f avfoundation` | No clean window targeting by title; the grant lands on the parent terminal app (broad permission); variable frame rate and cursor handling are worse. |
| In-guest recording (`screencapture -v` in guest) | Needs guest TCC grants plus the guest's monthly replayd re-confirmation; adds failure modes. |
| OBS | Heavy install, GUI-driven, hard to automate headlessly. |
| Prebuilt, Developer-ID-signed helper | Requires a paid Apple Developer account and distributing a binary; building from source on the user machine avoids both. |

**Recording and capture rules to carry into the roadmap (HIGH, all from the two retrospectives):** the Tart window must be on the current Space with the host cursor off it; the capture is variable-frame-rate, so normalize to constant 30 fps (`fps=30` before `trim`) and crop the title bar and inset using the recorder's report; `--video-frame-format png` when rendering UI footage in HyperFrames; no cursor is captured, so composite one from the guest input log; run sessions in the background and clean up by trap; inputs occasionally drop in recorded takes, so guard every beat and budget up to ~3 retakes; Screen Recording grants are manual and re-prompt roughly monthly on the host (RecordWindow) and in the guest (replayd). Clean-up instruction for the user at the end: `tccutil reset ScreenCapture <helper bundle id>`.

**Security note to ship in docs:** a self-signed signing key whose keychain password sits in a user-readable file lets any process as that user sign a binary as the recorder and capture the screen without a prompt (documented in the reference GOLDEN.md). Generate the identity per user, document this, and offer to remove the identity and grant after the shoot.

**Web apps in a VM browser:** run Chrome headed inside the macOS guest (Playwright `headless:false` over SSH gives deterministic actions; CGEvent input driver `demo-input` is the proven alternative for native apps). The same window-capture path records it. Neither draws a visible cursor in the framebuffer, so composite one. (MEDIUM: inference from the references; not exercised.)

### Audio assets (independent of `/brag`)

| Asset | License | Source | Why / how |
|-------|---------|--------|-----------|
| Music bed | **CC BY 4.0** (attribution required) | ende.app "Happy Beats / Business Moves" (Sascha Ende), downloaded by the brag-plus author straight from ende.app; credit: "Music: Sascha Ende, ende.app (CC BY 4.0)" | Proven to fit both reference videos (baseline 0.30, duck to 0.10 under voice, 1.5 s fade, loop to cover the length). Bundle 3-5 tracks (about 7-13 MB). Ship a `CREDITS.md` and a machine-readable `assets/manifest.json` (file, sha256, license, attribution string) and have the skill append the attribution to the delivered embed snippet/README. I could not load ende.app's license page (HTTP 403); the CC BY 4.0 terms are as stated in the third-party `/brag` music README: **re-read https://ende.app/en/standard-license before first release (MEDIUM).** |
| SFX | **CC0 1.0** | Kenney.nl packs: Interface Sounds, Impact Sounds, UI Audio, Digital Audio (pack page states CC0) | No attribution legally required (credit anyway). Download the packs yourself; copy only the files used into the composition's `assets/`. |
| Typing / keypress SFX | CC0 claimed | OpenGameArt "Keyboard Soundpack #1" (unicae_games), as cited in `/brag` docs | Optional; re-verify the license on the source page before bundling (LOW). |
| Anything else | n/a | HeyGen catalog via `media-use` (needs HyperFrames sign-in), Openverse (CC BY) | Optional, user opt-in only. Not bundled. |
| **Avoid bundling** | Pixabay Content License | Pixabay | Forbids distributing content "on a standalone basis" where no creative effort is applied; shipping tracks unchanged in a plugin is a risk. |

Rules: copy assets into the composition's `assets/` before render (HyperFrames serves only from the composition dir; absolute paths silently fail); run `hyperframes beats` (exists since 0.6.99) for a beat grid if you want beat-locked moments; ducking is done in-timeline via volume automation (see `media-use/references/mixing.md`) or with ffmpeg `sidechaincompress`; keep the music ducked through the final CTA.

### Delivery encode (web hero)

| Item | Setting | Why |
|------|---------|-----|
| Video | `libx264 -preset slow -crf 22 -maxrate 5M -bufsize 10M -profile:v high -pix_fmt yuv420p -g 60 -colorspace bt709 -color_primaries bt709 -color_trc bt709` | Reference B's shipped, gated settings: 1920x1080 30 fps clips of 25-40 s land at or below ~15 MB. For 9:16 use 1080x1920 with the same flags. |
| Audio | `-c:a aac -b:a 128k -ar 48000` | Matches the reference gates. |
| Loudness | Two-pass `loudnorm=I=-16:TP=-3.0:LRA=11:linear=true` with measured values, only when the master misses the window; then verify with `ebur128=peak=true` on the final file: **-16 ± 2 LUFS, true peak <= -1.5 dBTP** | Targeting TP -3.0 because AAC encoding overshoots the true-peak target (measured: -1.3 at TP -1.5; -2.6 at TP -3.0). |
| Fast start | `-movflags +faststart`; gate by checking `moov` precedes `mdat` | Progressive playback on the web. |
| Poster | `ffmpeg -ss <t> -frames:v 1` from the **encoded** MP4, then `cwebp -q 80` (Homebrew `webp` 1.6.0) to WebP, <= 150 kB; also emit a JPEG (`ffmpeg -q:v 3`) as `poster` fallback | The local ffmpeg build has no `libwebp` encoder, hence cwebp. Choose a settled frame with no overlays and nothing under the centre. |
| Captions | WebVTT, UTF-8, `text/vtt`, header `WEBVTT`, cues `HH:MM:SS.mmm --> HH:MM:SS.mmm`, escape `&` and `<` | Embed: `<video controls poster=… preload=metadata playsinline><source src=… type="video/mp4"><track kind="captions" src=… srclang="en" label="English" default></video>`. Never overwrite a published caption file; version file names (`name.rN.vtt`). |
| Gates | ffprobe: one h264 High yuv420p video + one aac 48 kHz audio; size cap; blank-frame scan (`signalstats` YMAX); extract and look at frames | Both retrospectives: lint/check passed while the video was visibly wrong. |

### Supporting tools

| Tool | Version | Purpose | When |
|------|---------|---------|------|
| `uv` | 0.13.x | Create the Python 3.12 venv | Kokoro install. |
| whisper.cpp (`brew install whisper-cpp`) | 1.9.6 | Backend for `hyperframes transcribe` | Word timings; HyperFrames can also build it from source, so confirm which path before it runs. |
| `webp` (cwebp) | 1.6.0 | Poster WebP | Delivery. |
| `jq` | 1.8.x | Parse JSON reports in shell | All gates. |
| `espeak-ng` | brew | Non-English Kokoro | Only when a non-English voice is chosen. |
| Xcode CLT (`swiftc`) | Swift 6.x | Build `RecordWindow.app` | VM recording mode only. |
| `shellcheck` | 0.11.x | Lint the plugin's bash | Plugin dev. |

**Install-prompt sizes to show the user:** Kokoro model about 326 MB (+28 MB voices); Whisper `small.en` about 466 MB; macOS VM image tens of GB (reference VMs: 31-41 GB on disk); Chrome/Chromium download for HyperFrames if not present; Playwright Chromium if not cached.

## Alternatives Considered

| Category | Recommended | Alternative | Why Not |
|----------|-------------|-------------|---------|
| Link to `/brag` | None (standalone) | Plugin dependency on `brag@brag` | Scope change. Also its tags (`v0.6.0`) do not match the required `<plugin>--v<version>` form, so version constraints could not resolve anyway. |
| HyperFrames skills | Read from the pinned npm package | Depend on `hyperframes@hyperframes` plugin; `npx skills add` | Floats independently of the pinned CLI; tags are `v0.9.x`; adds a cross-marketplace allowlist and an install prompt chain. |
| HyperFrames version | 0.9.104 exact pin | Stay on 0.7.5 | 0.7.5 predates `check`, Parakeet, `looks`/`delivery` qualities and the received-project protections (launcher floor 0.9.80). Stay on 0.7.5 only if the Phase-1 spike shows regressions. |
| Tart install | `brew install openai/tools/tart` | `brew install cirruslabs/cli/tart` | Formula removed from that tap. |
| TTS timing | Per-cue Whisper/Parakeet | ElevenLabs alignment; Kokoro `create_timed` only | Alignment is char-level and v4 support unconfirmed; `create_timed` word mapping is brittle. One uniform path wins for v1. |
| ElevenLabs client | Raw HTTPS | `elevenlabs` Python SDK 2.80.0 | Extra dependency, nothing needed. |
| Python | 3.12 venv (uv) | System 3.15 | kokoro-onnx caps `<3.14`. |
| Screen capture | SCK helper app, window-targeted | `screencapture -v`, ffmpeg avfoundation, OBS, VNC | See rejected table. |
| Browser capture | VM window capture (quality) | Playwright `page.screencast` | JPEG-frame webm, 25 fps cap on Firefox/WebKit, low fidelity; acceptable only as an optional host-side shortcut. |
| Music | Bundled CC BY ende.app + CC0 Kenney | Pixabay, HeyGen catalog | Pixabay redistribution limits; HeyGen needs sign-in. |
| Poster | WebP via cwebp + JPEG fallback | ffmpeg-only | ffmpeg here has no libwebp. |

## Installation

```bash
# Host tools (each behind its own confirmation in the skill)
brew install openai/tools/tart          # or tarball from github.com/openai/tart/releases
brew install ffmpeg webp jq whisper-cpp uv
# Python 3.12 venv for Kokoro (inside ${CLAUDE_PLUGIN_DATA}); never global
uv venv --python 3.12 "$PLUGIN_DATA/venv"
uv pip install --python "$PLUGIN_DATA/venv/bin/python" "kokoro-onnx==0.6.1" soundfile
# HyperFrames pinned, per plugin, by path (not npx)
cd "$PLUGIN_DATA" && pnpm add hyperframes@0.9.104 --ignore-scripts
HYPERFRAMES_NO_TELEMETRY=1 HYPERFRAMES_NO_UPDATE_CHECK=1 \
  HYPERFRAMES_PYTHON="$PLUGIN_DATA/venv/bin/python" \
  "$PLUGIN_DATA/node_modules/.bin/hyperframes" doctor --json
# Screenshot capture (reuse cached browsers if present)
pnpm add playwright@1.65.1
# Plugin dev
claude plugin validate ./ --strict
claude plugin tag --push                 # brag-plus--v<version>
```

## Confidence summary

| Area | Confidence | Notes |
|------|------------|-------|
| Plugin packaging | HIGH | Read official reference pages today; open item is bare `/brag-plus` command resolution. |
| HyperFrames version/CLI | HIGH | Installed 0.9.104 and read `--help` and bundled skills; compatibility of 0.7.5 compositions is LOW until spiked. |
| Kokoro | HIGH | Installed 0.6.1 and ran `create_timed` with `am_puck`; voice parity vs old model unverified. |
| ElevenLabs | MEDIUM | Models, endpoints, pricing from official docs; v4 + `with-timestamps` and Free-plan commercial rights unverified. |
| Tart | HIGH for version/install/license; MEDIUM for image names and Linux GUI | Formula and LICENSE read from source; image list from templates README. |
| SCK recording | HIGH | Directly from the working reference recorder; macOS 27 behavior as lived by the references. |
| Audio assets licensing | MEDIUM | Kenney CC0 stated on pack page; ende.app license page returned 403, relied on a third-party README. |
| Encode settings | HIGH | Shipped and gated in Reference B; ffmpeg 9.x loudness caveat noted. |

## Sources

- Claude Code plugin docs: https://code.claude.com/docs/en/plugins-reference, https://code.claude.com/docs/en/plugin-marketplaces, https://code.claude.com/docs/en/plugins/dependencies.md (HIGH)
- HyperFrames: npm `hyperframes@0.9.104` (unpacked and installed), https://github.com/heygen-com/hyperframes (plugin manifests via `gh api`), bundled `dist/skills/*` (HIGH)
- kokoro-onnx: PyPI JSON (0.6.1, `<3.14,>=3.10`), https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.1, local run (HIGH)
- ElevenLabs: https://elevenlabs.io/docs/overview/models, https://elevenlabs.io/docs/api-reference/text-to-speech/convert-with-timestamps, https://elevenlabs.io/docs/api-reference/voices/search, https://elevenlabs.io/pricing/api, https://elevenlabs.io/blog/eleven-v4 (MEDIUM-HIGH)
- Tart: https://github.com/openai/tart (docs, LICENSE, `Exec.swift`), https://github.com/openai/homebrew-tools (`Formula/tart.rb`), https://github.com/cirruslabs/homebrew-cli, https://github.com/cirruslabs/macos-image-templates, https://github.com/cirruslabs/linux-image-templates, MacStadium/Cirrus announcement of the OpenAI move (secondary) (HIGH/MEDIUM)
- Playwright: https://playwright.dev/docs/api/class-screencast, npm 1.65.1 (HIGH)
- WebVTT: https://developer.mozilla.org/en-US/docs/Web/API/WebVTT_API/Web_Video_Text_Tracks_Format (HIGH)
- Licensing: https://kenney.nl/assets/interface-sounds (CC0), https://pixabay.com/service/license-summary/, ende.app via `/brag` music README (MEDIUM)
- Reference pipelines: `~/dev/<reference-a>/RUNBOOK.md`, `~/dev/<reference-b>/video/{RUNBOOK.md,tools/record-window.swift,tools/build-recorder.sh,tools/synth.py,tools/normalize.sh,tools/publish.sh,vm/GOLDEN.md,vm/lib.sh}` (HIGH, working code)
