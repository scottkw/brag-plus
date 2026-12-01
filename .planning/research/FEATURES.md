# Feature Landscape

**Domain:** Automated, narrated product-demo / website-hero video generation, as a Claude Code plugin (`/brag-plus`) built on the third-party `/brag` plugin
**Researched:** 2026-11-28
**Overall confidence:** MEDIUM-HIGH. First-party evidence (the `/brag` v0.6.0 source on disk, the two owner RUNBOOKs) is HIGH. Competitor feature claims come from vendor pages and comparison blogs (MEDIUM, often vendor-biased). No competitor does what brag-plus targets end to end, so there is no direct feature-parity checklist to copy.

## How to read this

- **Provided by /brag** means present in `/brag` v0.6.0 (`~/.claude/plugins/marketplaces/brag/skills/brag/`). brag-plus reuses it and must not re-list it as new work.
- **brag-plus adds** means new work.
- **Gap-fill** means `/brag` does something in a form too narrow for the owner's needs. brag-plus extends it.
- Complexity: Low (under a day), Med (days), High (a week or more, or real risk of rework).

## What /brag already gives us (do not rebuild)

| Capability | Where in /brag | Limit that matters to brag-plus |
|---|---|---|
| Inspect project, plan, storyboard (9-question rubric, `brag-plan.md`) | SKILL.md steps 1-2, `step-1-inspect.md`, `step-2-plan.md` | Reads code for mock-ups only. It does not capture screenshots or recordings. |
| 7 tone presets plus freeform direction | `tones.md` | None. Reuse as is. |
| Formats `landscape` / `vertical` / `square` at 30 fps | `--format` | None. Pixel sizes are already defined. |
| `--duration` override | SKILL.md | Creative laws still say "short, 15-25 s". brag-plus must override that law explicitly for long and series output. |
| HyperFrames composition handoff, `hyperframes check` gate, render, preview | `step-3-compose.md`, `step-4-deliver.md` | None. |
| Bundled music (5 ende.app tracks, CC BY 4.0) with cue JSON, Kenney CC0 SFX (228 .ogg), 32 keypress WAVs | `assets/`, `audio.md` | CC-BY attribution is not carried into deliverables. brag-plus must do that. |
| Audio-reactive visuals, beat-cue guidance | `audio.md` | None. |
| Kokoro voice-over via `hyperframes tts --voice af_heart`, music ducked to 0.12-0.15 | `step-3-compose.md` "Voiceover" | Opt-in `--voice` only, single provider ("do not add provider-selection logic"), no voice audition, no word timing, no captions. Reference A's runbook records that the `npx hyperframes tts` CLI could not see Kokoro, so the owner synthesised through a Python 3.12 venv instead. |
| Poster frame chosen at a settled beat and baked as frame 0 | `step-4-deliver.md` | Baking into frame 0 is right for social. A website `<video poster>` needs a standalone image, so the file must also exist as `.jpg` / `.webp`. |
| `share-copy.txt` | `step-4-deliver.md` | Social caption only. |
| "Show the thing" and "no real people's data" laws | Creative laws | Directly relevant to screenshot and VM modes. brag-plus must enforce it on captured pixels, not just mock-ups. |
| Timestamped output dir (`brag-output-YYYY-MM-DD-HHmmss/`) | SKILL.md | Gives run isolation but no notion of "this is the same video as last time". |

**Dispatch trap (real constraint, not a feature):** on Opus 5.5, Sonnet 5.5 and Fable 5.2, `/brag` auto-switches to `/brag-slim`. `/brag-slim` has no voice-over and builds the video itself. brag-plus therefore cannot assume `/brag`'s full pipeline is what runs. It must call into the full `/brag` references (or pass `--full`) deliberately.

## Table Stakes

Features users expect. Missing means the product feels incomplete or the output is unusable on a real site.

| # | Feature | Why Expected | Complexity | /brag status | Notes |
|---|---------|--------------|------------|--------------|-------|
| T1 | Run-start interview: topic, visual mode, voice, length, format, single vs series | The owner's two RUNBOOKs both open with "what you provide: the topic/angle". Every comparable tool (Arcade, Supademo, Loom) starts from an explicit capture or choice step. | Low | brag-plus adds (/brag infers everything, asks little) | Ask in one batch (AskUserQuestion), with defaults pre-selected so the happy path is "press enter 6 times". Persist answers to a run manifest (see T14). |
| T2 | Visual mode 1: HTML/GSAP mock-ups | It is the `/brag` way and how Reference A was made. The cheapest mode, with no capture dependencies. | Low | Provided by /brag | Reuse unchanged. brag-plus only routes to it. |
| T3 | Visual mode 2: real screenshots, animated (pan/zoom) | Most users have a running app and want it to look like their app. Mock-ups drift from reality. | Med | brag-plus adds | Playwright for web, `screencapture` for desktop. The animation is HyperFrames/GSAP Ken Burns style. Enforce the privacy law (placeholder data) before capture. |
| T4 | Visual mode 3: Tart VM recording, Claude-scripted | The Reference B approach, and the only way to get real macOS-app footage without exposing the host desktop. | **High** | brag-plus adds | The biggest build in the product. See "Mode 3 breakdown" below. |
| T5 | Voice-over with a TTS default that works offline and free | Narration is the headline difference. Arcade, Supademo and Loom all ship synthetic voice-over, on free tiers at least for Arcade. | Med | Gap-fill (Kokoro only, opt-in, flaky CLI) | Kokoro via a managed Python 3.12 venv, not `npx hyperframes tts`. First-run model download (~325 MB) must be serialized (gotcha: parallel first-run TTS races the download). |
| T6 | Narration timed to visuals (per-cue word timings) | A narrated demo whose voice and screen disagree reads as broken. Every competitor syncs voice to steps. | Med | brag-plus adds (/brag only fits scene durations to total WAV length) | Whisper word timings via `hyperframes transcribe`. Transcribe each cue separately, because whole-track Whisper chains words across silences. |
| T7 | Music ducked under voice, faded at end | Table stakes for any narrated piece. | Low | Provided by /brag (0.12-0.15) | Gap: Reference A used 0.30 to 0.10 with a 1.5 s fade. Make levels configurable. Do not re-derive. |
| T8 | Captions as a WebVTT sidecar | Hero videos with sound are usually muted-first. Loom and Remotion pipelines all ship transcripts/captions. Accessibility is expected on a public site. | Low-Med | brag-plus adds | Falls out of T6 for free (cue text plus word timings). Both VTT sidecar and optional burned-in. Reference B shipped VTT only, with a transcript on the page. |
| T9 | Web-ready MP4 encode: H.264, AAC, faststart, loudness-normalised, size-capped | A raw HyperFrames render is not web-safe. Both owner runbooks added this step by hand. | Low | brag-plus adds | Reference B recipe: x264 crf 22, maxrate 5M, loudnorm -16 LUFS / TP -3, faststart, 15 MB gate. Verify with ffprobe and a loudness read-back. |
| T10 | Poster image as a standalone file | Needed for `<video poster>` and for no-autoplay and reduced-motion fallbacks. | Low | Gap-fill (/brag bakes frame 0 and keeps `brag.jpg`) | Add webp variant (Reference B: ≤150 kB). Same aspect ratio as the video to avoid layout shift. |
| T11 | Paste-ready `<video>` embed snippet | The owner's finish line. Without it the user still has to hand-write HTML. | Low | brag-plus adds | Must handle the autoplay rule: audio cannot autoplay, so default is muted-autoplay-loop with an unmute control, or click-to-play when narrated. Include `playsinline`, poster, `<track kind="captions">`, and a `prefers-reduced-motion: reduce` fallback to the poster. |
| T12 | Per-tool install confirmation (with sizes) | Explicit owner requirement. Also the minimum bar for trust when a plugin installs a ~325 MB model and a tens-of-GB macOS VM image. | Med | brag-plus adds | One preflight that lists what is missing, then asks per tool. Sizes shown for Kokoro model and macOS VM image. Never silent. |
| T13 | Handle `/brag` being absent or the wrong version | brag-plus depends on `/brag`'s planning and tone system. | Low | brag-plus adds | Detect, offer install, record the tested `/brag` version range. Credit author in README, plugin metadata, CREDITS. |
| T14 | Re-run, edit or retake a previous video | Reference A's RUNBOOK is explicitly a "new topic, same system" re-run procedure, and Reference B's is a re-shoot-one-clip procedure. The owner has needed this twice already. | Med | brag-plus adds (/brag only avoids overwriting via timestamps) | Needs a run manifest (answers, script, voice, trims, take IDs, hashes) so "change the voice" or "re-shoot clip 3" does not restart the interview. Immutable revisions (`r1`, `r2`), like Reference B's R2 keys. |
| T15 | Look at the frames before declaring done | Both retrospectives: lint and check passed while the video was visibly wrong, twice. | Low | brag-plus adds | Extract contact sheet and key frames and have Claude read them, with a fixed checklist (no dialog, no notification, no leaked data, subject not hidden). Table stakes for correctness, invisible to the user. |
| T16 | Credit and licence carry-through in deliverables | CC-BY ende.app music requires attribution. `/brag` ships the track but nothing writes the credit into the output. | Low | brag-plus adds | Emit `CREDITS.md` per video, and a footer attribution line the user can paste. |

### Mode 3 breakdown (what T4 actually contains)

These are all required for Tart VM recording to work, and all come from the Reference B RUNBOOK. None exist in `/brag`.

| Sub-feature | Complexity | Why required |
|---|---|---|
| Tart install and golden-VM creation (macOS, Linux, or a browser in the VM) | High | macOS VM image is tens of GB. Cloning a golden VM per take gives repeatability. |
| Host-side window recorder (ScreenCaptureKit, signed `.app` so the Screen Recording grant survives rebuilds) | High | Records the VM *window*, never `--vnc`. Needs the window on the current Space, host cursor off it. |
| In-guest input driver (CGEvent for macOS; equivalent for Linux/web) run over SSH, logging every event to JSONL | High | The cursor is absent from the capture, and the log is what makes sync, cursor compositing and cue anchoring possible. |
| Claude writes the demo script from a plain-language description, with per-beat guards | Med | The owner chose Claude-scripted, not user-performed. Guards are needed because inputs occasionally drop. |
| Retake loop (up to ~3 takes), frame review between takes | Med | "Up to three takes is normal." Needs a pass/fail rubric that Claude can apply to frames. |
| Normalise to constant 30 fps before trimming | Low | Capture is variable-rate (frames only on change). |
| macOS privacy-grant walk-through (Screen Recording, Accessibility) | Low | Cannot be automated. Re-prompts roughly monthly. Skill must guide the user and detect expiry. |
| Cleanup trap and VM-safety guards (never touch unrelated VMs, delete the clone even on failure) | Med | Reference B's RULE 0 culture. A killed session that leaves clones is expensive in disk. |

## Differentiators

Features that set brag-plus apart. Not expected by a generic user, but this is why the plugin exists.

| # | Feature | Value Proposition | Complexity | /brag status | Notes |
|---|---------|-------------------|------------|--------------|-------|
| D1 | Claude-scripted real-app recording in an isolated VM (T4 as a *capability*) | No surveyed tool does this. Screen Studio, Loom and Tella need a human to perform the demo. Arcade and Supademo capture a human-driven click-path. Remotion generators use screenshots or mock-ups. A hands-off, repeatable, privacy-clean recording of a real app is the core moat. | High | brag-plus adds | Also what makes retakes cheap, because there is no human to re-perform. |
| D2 | Voice audition: short samples in several voices, user picks | Voice is the most subjective choice and the one users regret. Reference A's runbook already does this by hand ("generate short samples in a few Kokoro voices, have the user pick"). Arcade offers a narrator, but not an audition flow in a CLI. | Med | brag-plus adds | One fixed audition line (the video's actual first sentence, so users hear their copy). Kokoro samples are fast and free. ElevenLabs samples cost credits, so cap the count and show the cost before generating. |
| D3 | Dual TTS provider: Kokoro default, ElevenLabs when `ELEVENLABS_API_KEY` is set | Free offline floor with a paid quality ceiling. Remotion community skills treat ElevenLabs as optional narration. | Med | Gap-fill (/brag is deliberately single-provider) | Key is read from the environment only, never written to disk or logs. Needs a provider-agnostic word-timing path (Whisper on the output), so captions and sync behave identically for both. |
| D4 | Narration written *to* the footage, with spoken = shown = pressed checks | Reference B's build enforces "what is written is spoken is pressed": every hotkey in a cue is spoken by name and appears on screen within ±2 s. This catches hallucinated product facts, which is the failure mode of AI-written demo narration. | Med-High | brag-plus adds | Generalise it: every claim in a cue traces to a fact line (`FACTS.md` pattern from both runbooks). The strict hotkey check can be optional, but the facts contract should be default. |
| D5 | Cursor and keypress overlays composited from the input log | The capture has no cursor, so brag-plus composites a clean one. Screen Studio's draw is a smoothed, enlarged cursor. Key pills (Reference B) show what was pressed. | Med | brag-plus adds | Only possible in mode 3 because the input log exists. Screenshot mode can fake a cursor path. |
| D6 | Auto-zoom toward the action | Screen Studio's signature feature (zoom toward the cursor before a click). Users now expect "polished" to include it. | Med | brag-plus adds | In mode 3, anchor zooms to input-log events (deterministic, better than Screen Studio's heuristic). Note Reference B only used zoom on 2 of 6 clips and measured the target by hand. Offer a *suggested* zoom per beat, with an explicit target, rather than always-on auto-zoom. |
| D7 | Clip series with a tabbed hero player | Reference B's six 25-35 s clips in a tabbed player. A feature tour as separately skippable clips beats one long video for hero sections. | Med-High | brag-plus adds | Needs per-clip manifests, shared intro/title card, per-clip captions and transcripts, and an embed snippet for the *player*, not just one `<video>`. The player itself is a real UI component (keyboard nav, tab roles). Keep it small and dependency-free. |
| D8 | Length beyond 25 s, honestly planned | `/brag` has "short" as a creative law. Narrated product demos need 30-45 s (Reference A 44 s, Reference B 25-35 s). | Low | Gap-fill | Mostly a prompt and planning change. Keep a pacing rule (proof-first beat order, hook in 2-3 s) even when long, so longer does not mean slower. |
| D9 | Optional site wiring on "yes" | Goes one step past every competitor, which all stop at an embed link. Detects the site's framework and hero markup and patches it. | Med-High | brag-plus adds | Only on explicit yes. Show the diff first. Framework detection is where scope explodes: support "static HTML plus one or two common frameworks" and fall back to the snippet for everything else. |
| D10 | Retake with reasons, not blind re-run | After each mode-3 take, Claude inspects frames, states what is wrong (dialog, notification, dropped input, cursor on subject) and reruns with a targeted scene change. | Med | brag-plus adds | This is the "retakes" feature. Most of the value is the frame-review rubric (T15). |
| D11 | Reproducible run manifest with hashes | Pin tool versions, take SHA, asset hashes (Reference B refused any GSAP or music file whose SHA differed). "Why did the video change?" has an answer. | Med | brag-plus adds | Feeds T14. Low user-visible value, high debugging value. Keep it plain JSON. |
| D12 | Multi-format from one cut (16:9 + 9:16 reusing the same VO byte-identical) | Reference A shipped landscape and portrait from one VO. Competitors usually re-export one aspect ratio. | Med | Gap-fill (/brag renders one format per run) | Portrait is a *relayout* (safe zone y=250..1500), not a crop. Offer it as a second pass after the landscape cut is signed off, as Reference A did. |
| D13 | Privacy scrub for captured pixels | `/brag`'s law says never show real people's data. Screenshot and VM modes capture whatever is on screen. | Med | Gap-fill (law exists; no tooling) | Scripted demo data in the VM (golden VM has neutral names), a checklist of what must not appear (hostnames, paths, tokens, menu-bar clock), and frame review. Do not promise automated PII redaction. |

## Anti-Features

Features to explicitly NOT build.

| Anti-Feature | Why Avoid | What to Do Instead |
|--------------|-----------|-------------------|
| Hosting / CDN upload (R2, S3, Mux) | Owner ruled it out. Reference B's publish pipeline (immutable R2 keys, push guard, deploy polling) is large and account-specific. | Stop at MP4 + poster + VTT + snippet. Document the R2 pattern only as a note. |
| Interactive click-through demos (Arcade, Supademo, Navattic style) | A different product. Their value is a hosted, clickable, trackable demo with analytics and CRM hooks. | Produce linear narrated video only. |
| In-product editor or timeline UI | Screen Studio, Tella and Loom are GUI editors. A Claude Code plugin should be prompt-and-files. | "Edit" means change the script, voice or trims in the manifest and rebuild (T14). |
| Further TTS providers (macOS `say`, OpenAI, Azure, edge-tts) | Out of scope by owner. Each provider adds a voice list, audition and timing path. | Kokoro + ElevenLabs only. Keep the provider interface narrow enough that a third could be added later. |
| Voice cloning | Consent and misuse risk, plus cost. Loom lists AI voices as "coming soon", so there is nothing to match. | Pick from stock voices. |
| User-performed manual VM demos / "record my screen" mode | Owner chose Claude-scripted. A manual recorder competes with Screen Studio and loses. | Scripted only. |
| Social auto-posting (X, LinkedIn) | Reference A built it with GitHub Actions secrets and per-post cost, and it is public and irreversible. Not requested. | `share-copy.txt` from `/brag` is enough. |
| Silent auto-install of anything | Owner requirement. | Per-tool confirm (T12). |
| Forking or vendoring `/brag` | Owner decision. | Depend on it, credit it, pin the tested version. |
| Always-on "AI magic" auto-zoom and auto-edit | Screen Studio's own reviewers note busy recordings still need manual zoom fixes. Unbounded heuristics add flaky output with no retake signal. | Anchor zooms to scripted beats (D6). Only add auto-zoom if it can be deterministic. |
| Stock avatar / talking-head video (HeyGen avatars, Synthesia style) | Not what a product hero needs. Adds a paid dependency. | Show the product. |
| Automated PII redaction (blur/detect faces, emails) | Hard to do reliably, and a false sense of safety is worse than none. | Prevention by neutral demo data plus mandatory frame review (D13). |
| Auto-detection of "best" tone or voice without asking | Taste is subjective. | Ask in the interview; offer an audition. |
| Autoplay-with-sound hero embeds | Browsers block it, and it is hostile UX where they do not. | Muted autoplay or click-to-play (T11). |

## Feature Dependencies

```
T13 /brag present ──► T1 interview ──► T2/T3/T4 visual modes
T12 install confirm ──► (Kokoro model, Python 3.12 venv, Tart + VM image, ffmpeg, Playwright, whisper model)
                       gates T3 (Playwright), T4 (Tart, recorder, Xcode CLT), T5 (Kokoro), T6 (Whisper)

T5/D3 TTS provider ──► D2 voice audition ──► T6 word timings ──► T8 captions (VTT)
                                              │
                                              └─► D4 narration fitted to footage
T4 VM recording ──► input.jsonl log ──► D5 cursor/key overlays, D6 anchored zoom, D4 cue anchoring, T6 sync gate
T4 ──► D10 retake loop ──► T15 frame review

T7 ducking ──► needs VO duration (T5) and ideally T6 word/cue timings
T8 captions ──► T11 embed snippet (<track>) and D7 series transcripts
T9 web encode ──► T10 poster ──► T11 snippet ──► D9 site wiring
D7 series ──► T14 manifest (per-clip revisions) and T11 (player snippet, not single <video>)
D12 multi-format ──► T6 timings (VO reused) + a second layout pass
T14 re-run/edit ──► D11 manifest ──► (all of the above must write their parameters into it)
T16 credits ──► T7 music selection
```

Key sequencing observations:

- **T14 and D11 (manifest) are an upstream concern.** Everything that follows must record its parameters there, so retrofitting it is expensive. Define the manifest schema before building modes 2 and 3.
- **T6 (word timings) gates T8, D4, D12 and a good T7.** It is on the critical path for the whole narrated experience.
- **T4 is the long pole but is independent of T5-T11.** Voice, sync, captions, encode and embed can all be proven end to end on mode 1 (mock-ups) first. Mode 3 then plugs in as a footage source.
- **T12 (install confirm) has to come first**, because it gates every other tool-dependent feature.

## MVP Recommendation

Prioritise (proves the pipeline end to end on the cheapest visual mode):

1. **T13 + T12 + T1:** `/brag` detection, per-tool install confirm, run-start interview. Everything else depends on them.
2. **T5 + T6 + T7 + T8 on mode 1:** Kokoro in a managed venv, Whisper per-cue word timings, ducking, VTT. This is the narrated experience, and it is also where the owner hit the most gotchas (Python 3.12, download race, whole-track Whisper).
3. **T9 + T10 + T11 + T16 + T15:** web encode, poster, embed snippet with correct autoplay and reduced-motion behaviour, credits, frame review. After this, a user can ship a real hero video.
4. **D8:** length beyond 25 s. It is almost free and removes the plugin's biggest immediate limitation vs `/brag`.
5. **T14 + D11 manifest** at least in minimal form (so later modes record into it).

Then, in order:

6. **D2 + D3:** voice audition plus ElevenLabs. Once timing is provider-agnostic, this is a thin layer.
7. **T3:** real screenshots. Moderate effort, big realism win, and it exercises the privacy rule before the VM does.
8. **T4 + D1 + D5 + D10 (+ D6):** Tart VM mode. Do it as its own phase(s), starting with the web-in-browser target (cheaper VM image) or Linux before macOS, since the macOS golden image is tens of GB. Treat macOS-app recording as the hardest slice.
9. **D7:** series with tabbed player.
10. **D12:** portrait relayout, once the landscape cut is signed off.

Defer:

- **D9 site wiring:** useful but framework-dependent. Ship the snippet first, and add wiring after real user feedback on which stacks matter.
- **D6 auto-zoom as a default:** ship scripted per-beat zoom only.
- **Burned-in captions:** VTT sidecar is enough for v1. Burned-in is only needed for social and can reuse `/brag`'s output.

## Confidence by claim

| Claim | Confidence | Basis |
|---|---|---|
| What `/brag` provides and its limits | HIGH | Read `SKILL.md`, `step-3-compose.md`, `step-4-deliver.md`, `audio.md` and `plugin.json` (v0.6.0) directly. |
| What the owner needed in practice (mode 3 breakdown, encode gates, gotchas) | HIGH | Both RUNBOOKs read in full. |
| Screen Studio: auto-zoom toward cursor before click, cursor smoothing/enlargement, backgrounds, 4K/60 export | MEDIUM | Vendor guide plus third-party reviews. Pricing claims conflicted across sources and are not used here. |
| Arcade/Supademo: record once, AI voice-over, chapters, sandbox/HTML demos, interactive output | MEDIUM | Mostly vendor-authored comparison posts. Treated as feature existence only, not rankings. |
| Loom: filler/silence removal, captions in 50+ languages, auto titles/chapters; voices "coming soon" | MEDIUM | Atlassian/Loom support docs. Tella was not found in search results and is not characterised here. |
| Remotion-based generators: community skills, screenshot-to-video, ElevenLabs/edge-tts narration, word-level caption highlight | MEDIUM | Developer blog posts, not official Remotion features. |
| HyperFrames: HTML to deterministic MP4, agent skills, captions and voice-over support | MEDIUM | Official README/docs summary. Whether `tts` and `transcribe` are core CLI features rests on `/brag` and the Reference A RUNBOOK, which both call them, not on the web results. |
| Hero-video embed practice (muted autoplay, `playsinline`, poster same aspect ratio, reduced-motion fallback, pause control, 6-15 s / few-MB loops) | MEDIUM | Several web guides agree on the attributes and disagree on size. Note those size targets are for silent background loops. The owner's narrated 25-45 s clips are a different use, and Reference B's 15 MB gate is the better local reference. |
| "No surveyed tool does Claude-scripted real-app recording in an isolated VM" | MEDIUM | Absence of evidence from searches. Verify before using it in marketing copy. |

## Open questions for requirements

- **Narrated hero autoplay policy:** a narrated video cannot autoplay with sound. Is the default muted-autoplay with captions and an unmute control, or click-to-play with a poster, as Reference B did? This changes the snippet and the captions priority.
- **Series player scope:** is the tabbed player a shipped component, or a documented pattern Claude generates per site? A shipped component adds a maintenance surface.
- **Mode 3 target ordering:** macOS apps, web in a VM browser, and Linux share the Tart harness but not the recorder or input driver. Phase research should confirm what the Linux and web input drivers are, since Reference B only proved macOS.
- **ElevenLabs cost control:** how many audition samples before asking the user again, and whether to show an estimated credit cost.

## Sources

- `$HOME/.claude/plugins/marketplaces/brag/` (`plugin.json`, `skills/brag/SKILL.md`, `references/audio.md`, `step-3-compose.md`, `step-4-deliver.md`, `slim.md`): HIGH, first-party
- `~/dev/<reference-a>/RUNBOOK.md`: HIGH, owner's reference implementation
- `~/dev/<reference-b>/video/RUNBOOK.md`: HIGH, owner's reference implementation
- [Screen Studio guide](https://www.screen.studio/help) and [Screen Studio auto-zoom explainer](https://www.datastudios.org/post/screen-studio-auto-zoom-mechanism-mac-only-limits-and-pricing-explained): MEDIUM
- [Arcade: best interactive demo software 2026](https://www.arcade.software/post/best-interactive-demo-software-2026) and [Supademo: Arcade alternatives](https://supademo.com/blog/arcade-alternatives): MEDIUM, vendor-authored
- [Loom AI features](https://support.atlassian.com/loom/docs/loom-ai-features/) and [Loom filler-word removal](https://support.atlassian.com/loom/docs/remove-filler-words-and-silences-from-your-video/): MEDIUM
- [Automating product demo videos with AI and Remotion](https://rfrenoy.github.io/blog/automating-product-demo-videos), [Demo Video Automator skill](https://mcpmarket.com/tools/skills/demo-video-automator), [Building a video automation pipeline with Remotion and AI APIs](https://dev.to/comlaterra_38/building-a-video-automation-pipeline-with-remotion-and-ai-apis-4i82): MEDIUM-LOW, community
- [HyperFrames (heygen-com/hyperframes)](https://github.com/heygen-com/hyperframes) and [HyperFrames overview](https://developers.heygen.com/hyperframes-overview): MEDIUM
- [Mux: guidelines for better website background videos](https://www.mux.com/articles/guidelines-for-better-website-background-videos), [Viget: best practices for background videos](https://www.viget.com/articles/best-practices-for-background-videos), [web.dev: video basics](https://web.dev/articles/video-basics): MEDIUM
