# Phase 2: First narrated video (mock-up + Kokoro) - Context

**Gathered:** 2026-11-29
**Status:** Ready for planning

<domain>
## Phase Boundary

One `/brag-plus` run, with `/brag` absent, produces a narrated mock-up video end to end: interview (all six questions recorded in the run manifest) → per-mode/per-voice tool preflight with per-tool confirmation → facts file → cue script citing facts → Kokoro voice-over in a skill-managed Python 3.12 env → per-cue word timings → HTML/GSAP mock-up composition in HyperFrames 0.9.104 with ducked music and fade-out → render → frame-review gate on the final encode → web-ready MP4, WebP+JPEG poster, WebVTT captions, and a click-to-play embed snippet. Format (16:9/9:16/square) and series answers are recorded but only take effect in Phase 3; ElevenLabs, voice audition, screenshots, VM recording and site wiring are later phases.

</domain>

<decisions>
## Implementation Decisions

### Mock-up source
- Mock-ups are recreated from the project's code only (source, CSS, templates, assets in the repo), the /brag way. No running app or screenshots are required in this phase (real screenshots arrive in Phase 4 as their own mode)

### Facts
- Facts come from the repo (README, docs, changelog, code) plus the product's public website when one exists (find the URL in the repo or ask the user). Every narration line cites a fact ID from the facts file. Website fetch must handle bot-blocking gracefully (fall back to repo-only and say so; never bypass challenges)

### Opening
- Videos open with a short visual intro (about 2–3 s branded title/visual, Reference A style) before the voice starts; narration timing is offset by the intro length

### Captions
- The embed snippet's captions track is ON by default (`<track default>`), still toggleable by the viewer

### Owner confirmations (after research)
- URLs: NEVER show URLs on screen or in narration (not even the product's public site). The live site may still be read as a facts source, but no URL appears in narration, captions or the end card; the leak scan keeps flagging all hostnames
- Kokoro dependency set: owner pre-approves the hash-locked, wheels-only Python 3.12 lock from 02-RESEARCH.md (kokoro-onnx 0.6.1 and its 20-package closure) and the HyperFrames-pinned model-files-v1.0 (kokoro-v1.0.onnx 325,532,387 B, voices-v1.0.bin 28,214,398 B, Apache-2.0). No execution-time legitimacy checkpoint for these; record the full lock with hashes in the plan/SUMMARY. The shipped skill itself still asks END USERS per tool at run time (SETUP-02)

### Research open questions resolved by orchestrator
- CREDITS.md runtime-tools block (Kokoro Apache-2.0, kokoro-onnx MIT, HyperFrames Apache-2.0, GSAP via HyperFrames): owned by Phase 2
- AskUserQuestion limits (authoritative, from the tool schema): 1-4 questions per call, 2-4 options per question, header <= 12 chars, an automatic "Other" option; plain-text fallback when the tool is unavailable
- Chrome for render (system Chrome vs managed chrome-headless-shell): use HyperFrames' default for Phase 2; revisit in Phase 5 research
- Marketplace-installed data-dir id vs the --plugin-dir "-inline" id: verify during the --live clean-install run in this phase

### Decided autonomously
- [Voice] Q: "Default Kokoro voice" → Selected: "am_puck, speed 0.95, then ffmpeg atempo 1.07 (proven in both reference videos); audition is Phase 3" — one setting
- [Tools] Q: "Where tools live" → Selected: "Kokoro in a uv-managed Python 3.12 venv and HyperFrames 0.9.104 pinned, both under the plugin's data dir (CLAUDE_PLUGIN_DATA), never global; each install individually confirmed with size shown" — install location only
- [Timing] Q: "Word timings" → Selected: "hyperframes transcribe --model small.en run per narration cue, never whole-track" — internal pipeline step
- [Encode] Q: "Web encode recipe" → Selected: "Reference B recipe: libx264 crf 22, maxrate 5M, AAC 128k 48 kHz, two-pass loudnorm to -16 LUFS / TP -3 measured and gated on the final file, +faststart, metadata stripped; WebP poster <=150 kB plus JPEG fallback" — encoder flags
- [Review] Q: "Frame-review gate" → Selected: "dense frames around every beat plus a contact sheet; review.txt with verdict PASS must be newer than the final encode or delivery refuses" — gate script
- [Output] Q: "Where outputs go" → Selected: "run files in brag-plus-runs/<date>-<slug>/, deliverables in its deliver/ subfolder" — paths
- [Scope] Q: "Format/series answers" → Selected: "recorded in the run manifest now; acted on in Phase 3" — per roadmap

### Claude's Discretion
- None — all asked questions were answered

</decisions>

<code_context>
## Existing Code Insights

### Reusable Assets
- Phase 1 shipped: plugin manifests, router SKILL.md, references/{planning,tones,storyboard,length-and-series,audio,gotchas}.md, bundled music (5 CC BY tracks) and 25 CC0 SFX with assets/manifest.json + build_assets_manifest.py (--check), scripts/clean-install-test.sh (--live, --source), scripts/leak-scan.sh.
- Current skill stops after planning/storyboard (writes facts.md, plan.md, storyboard.md into brag-plus-runs/); Phase 2 extends it through voice, compose, render, review and deliver.
- Reference implementations (read-only inputs): the Reference A brag repo (composition, Kokoro narration, intro offset, ducking) and the Reference B video tree (synth.py, build-clip.py VTT writer, publish.sh encode).

### Established Patterns
- HyperFrames 0.9.104 S1 verdict: pass; loudness differs from 0.7.5, so always measure the final file. Python only via project/plugin venv; ruff + mypy --strict on maintainer Python.

### Integration Points
- SKILL.md stage routing; references/ for new stages (voice, compose, review, deliver); scripts/ for deterministic steps.

</code_context>

<specifics>
## Specific Ideas

- Code review of Phase 1 is being fixed in parallel (leak-scan fail-closed, honest scope descriptions, venv ignore); Phase 2 plans must build on the fixed tree.

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope

</deferred>
