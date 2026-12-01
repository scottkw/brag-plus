# Requirements: brag-plus

**Defined:** 2026-11-28
**Core Value:** From one command, a user gets a narrated, web-ready product video built from what their product actually looks like (mock-up, screenshot, or live VM recording), without hand-assembling a pipeline.

## v1 Requirements

### Packaging

- [x] **PKG-01**: User can install brag-plus from its GitHub repo via `claude plugin marketplace add` + `claude plugin install` and start it with `/brag-plus`
- [x] **PKG-02**: brag-plus runs end to end with `/brag` not installed (no runtime dependency on any other plugin)
- [x] **PKG-03**: The repo is MIT licensed (root `LICENSE`, `license: MIT` in plugin metadata)
- [x] **PKG-04**: `CREDITS.md` credits `/brag` and its author (Shunit Haviv Hakimi) as inspiration, carries the MIT notice for any adapted text/code, and lists every bundled asset with its license
- [x] **PKG-05**: brag-plus ships its own planning/storyboard/tone guidance plus licensed music (CC BY) and sound effects (CC0)

### Setup

- [x] **SETUP-01**: Before a run, user sees which tools are missing for the chosen visual mode and voice provider
- [x] **SETUP-02**: User is asked to confirm each tool install individually, with download size shown for large items (Kokoro model, Whisper model, VM images, Chromium)
- [x] **SETUP-03**: Kokoro runs in a skill-managed Python 3.12 environment regardless of the system Python version
- [x] **SETUP-04**: User is guided through the manual macOS permission grants (Screen Recording, Accessibility) and told when re-confirmation is due

### Run

- [x] **RUN-01**: At run start, user is interviewed for topic, visual mode, voice, length, format, and single video vs series, with sensible defaults
- [x] **RUN-02**: Narration is drafted from a facts file, and every narration line cites a fact in it
- [x] **RUN-03**: User can re-open a previous run from its manifest and change one thing (voice, a line, format) without redoing the whole run
- [x] **RUN-04**: User can choose any video length, including longer than 25 s; above ~45 s the skill suggests a series
- [x] **RUN-05**: User can choose 16:9, 9:16, or square output
- [x] **RUN-06**: User can produce a series of short feature clips instead of one video

### Voice

- [x] **VOICE-01**: Voice-over is generated offline with Kokoro by default (no API key, no cost)
- [x] **VOICE-02**: User can choose ElevenLabs as the voice provider when `ELEVENLABS_API_KEY` is set
- [x] **VOICE-03**: User can audition 3–6 voices speaking the video's real first line and pick one by ear
- [x] **VOICE-04**: Before ElevenLabs generation, user sees the character count and estimated cost, and a warning when their plan's output isn't licensed for commercial use
- [x] **VOICE-05**: Narration lines land on the visuals they describe (per-line word timings drive placement)
- [x] **VOICE-06**: Background music ducks under the voice and fades out at the end
- [x] **VOICE-07**: Every video gets WebVTT captions matching the narration

### Mock-up mode

- [x] **MOCK-01**: User can make a video whose visuals are animated HTML/GSAP recreations of the product UI

### Screenshot mode

- [x] **SHOT-01**: User can make a video from real screenshots of a web app (captured with Playwright), animated with pan/zoom
- [x] **SHOT-02**: User can make a video from real screenshots of a macOS desktop app (captured with `screencapture`), animated with pan/zoom

### VM recording mode

- [x] **VM-01**: User describes a demo in plain words; Claude scripts it, drives a macOS app inside a Tart VM, and records it
- [x] **VM-02**: The skill reviews recorded frames and retakes failed beats (up to ~3 takes), reporting take count
- [x] **VM-03**: User can record a web app running in a browser inside the VM (a Safari scene in the macOS golden; see vm-scenes.md)
- [x] **VM-05**: Recordings show a visible cursor, composited from the input log
- [x] **VM-06**: Pressed keyboard shortcuts appear on screen as keycap overlays
- [x] **VM-07**: Scripted camera zoom focuses on the area being demoed per beat
- [x] **VM-08**: The skill cleans up its VM clones and never modifies VMs it did not create

### Delivery

- [x] **DELIV-01**: The skill will not deliver a video until its frames have been reviewed and passed after the final encode
- [x] **DELIV-02**: User gets a web-ready MP4 (H.264, faststart, loudness-normalized to -16 LUFS)
- [x] **DELIV-03**: User gets a poster image (WebP plus JPEG fallback)
- [x] **DELIV-04**: User gets a paste-ready click-to-play `<video>` embed snippet with poster, captions track, and the music credit
- [x] **DELIV-05**: For a series, user gets a tabbed-player embed snippet
- [x] **DELIV-06**: User is asked whether to wire the video into the current repo's site hero, and it is done only on yes
- [x] **DELIV-07**: Frames are scanned for leaked emails, hostnames, and tokens before delivery, and hits are flagged
- [x] **DELIV-08**: Delivered files have encoder, location, and user metadata stripped

### Release

- [x] **REL-01**: A comprehensive README covers how brag-plus was built (Claude Code + GSD, from the author's two earlier hand-built video pipelines), what it's for, how it works, how to install it, and how to use it, and credits `/brag` and its author prominently
- [x] **REL-02**: Before the repo goes public, tracked files and git history contain no machine-specific paths, usernames, hostnames, keychain paths, or email (whole-history grep returns empty)

## v2 Requirements

### Polish

- **POL-01**: Always-on automatic zoom (beyond scripted per-beat zoom)
- **POL-02**: Burned-in captions as an option
- **POL-03**: Parakeet as the default word-timing engine
- **POL-04**: Codex plugin packaging (`.codex-plugin`)
- **POL-05**: Muted-autoplay embed variant

### VM targets

- **VM-04**: User can record a Linux app in a Tart Linux VM. Recording is content-blind and already works; what is missing is driving a Linux guest (an X input driver such as xdotool, a Linux golden setup, cursor/keycap overlays from that driver's log). Moved from v1 by owner decision 2026-11-30; the Phase 1 spike verdict was experimental.

## Out of Scope

| Feature | Reason |
|---------|--------|
| Hosting/upload to R2 or a CDN | User's finish line is MP4 + snippet (+ optional site wiring) |
| Runtime dependency on `/brag` | User wants brag-plus standalone; `/brag` is credited as inspiration only |
| TTS providers beyond Kokoro and ElevenLabs | Not requested |
| Voice cloning | Not requested; consent/legal risk |
| User-performed (manual) VM demos | User chose Claude-scripted demos |
| Social posting (X, etc.) | Not requested |
| Silent tool installs | User requires per-tool confirmation |
| Interactive click-through demos / editor UI | Different product category |

## Traceability

Which phases cover which requirements. Updated during roadmap creation.

| Requirement | Phase | Status |
|-------------|-------|--------|
| PKG-01 | Phase 1 | Complete |
| PKG-02 | Phase 2 | Complete |
| PKG-03 | Phase 1 | Complete |
| PKG-04 | Phase 1 | Complete |
| PKG-05 | Phase 1 | Complete |
| SETUP-01 | Phase 2 | Complete |
| SETUP-02 | Phase 2 | Complete |
| SETUP-03 | Phase 2 | Complete |
| SETUP-04 | Phase 5 | Complete |
| RUN-01 | Phase 2 | Complete |
| RUN-02 | Phase 2 | Complete |
| RUN-03 | Phase 3 | Complete |
| RUN-04 | Phase 2 | Complete |
| RUN-05 | Phase 3 | Complete |
| RUN-06 | Phase 3 | Complete |
| VOICE-01 | Phase 2 | Complete |
| VOICE-02 | Phase 3 | Complete |
| VOICE-03 | Phase 3 | Complete |
| VOICE-04 | Phase 3 | Complete |
| VOICE-05 | Phase 2 | Complete |
| VOICE-06 | Phase 2 | Complete |
| VOICE-07 | Phase 2 | Complete |
| MOCK-01 | Phase 2 | Complete |
| SHOT-01 | Phase 4 | Complete |
| SHOT-02 | Phase 4 | Complete |
| VM-01 | Phase 5 | Complete |
| VM-02 | Phase 5 | Complete |
| VM-03 | Phase 5 | Complete |
| VM-05 | Phase 5 | Complete |
| VM-06 | Phase 5 | Complete |
| VM-07 | Phase 5 | Complete |
| VM-08 | Phase 5 | Complete |
| DELIV-01 | Phase 2 | Complete |
| DELIV-02 | Phase 2 | Complete |
| DELIV-03 | Phase 2 | Complete |
| DELIV-04 | Phase 2 | Complete |
| DELIV-05 | Phase 3 | Complete |
| DELIV-06 | Phase 3 | Complete |
| DELIV-07 | Phase 4 | Complete |
| DELIV-08 | Phase 2 | Complete |
| REL-01 | Phase 6 | Complete |
| REL-02 | Phase 6 | Complete |

**Coverage:**
- v1 requirements: 43 total
- Mapped to phases: 43
- Unmapped: 0

---
*Requirements defined: 2026-11-28*
*Last updated: 2026-11-28 after roadmap creation (traceability filled)*
