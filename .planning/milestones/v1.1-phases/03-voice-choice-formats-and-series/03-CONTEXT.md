# Phase 3: Voice choice, formats, and series - Context

**Gathered:** 2026-11-29
**Status:** Ready for planning

<domain>
## Phase Boundary

Adds voice choice (Kokoro always; ElevenLabs when `ELEVENLABS_API_KEY` is set, with cost/commercial-use guard), by-ear voice auditions using the video's real first line, per-shape layouts for 16:9 / 9:16 / square from the same narration (never center-cropped), clip series with a tabbed-player embed snippet, an ask-before-touching-the-repo site-hero wiring step, and re-opening a previous run from its manifest so only affected stages re-run. Builds on the Phase 2 pipeline and run manifest. Also settles the vertical-reframing approach that Phase 5 (VM recording) will use.

</domain>

<decisions>
## Implementation Decisions

### Owner decisions (after research, 2026-11-29)
- ElevenLabs: the owner has NO API key. Build the provider against fixtures and a stdlib mock server only; mark live-only facts (v4 /with-timestamps, beta status, per-character billing, plan strings, real 402/429 bodies) as unverified. No live smoke test
- Series player: build it the Reference B way, replacing the earlier inline-snippet choice. Ship a separate `player.js` + `player.css` that the skill copies into the site's static assets, plus the tabs markup and a JSON clip list (`<script type="application/json">`, which is data, not script). Works under a strict CSP (`script-src 'self'`). WAI-ARIA tabs with automatic activation, switching tabs pauses the playing clip, per-clip transcript, click-to-play, captions on by default, and an "Up next" panel with a "Next: <clip> →" button at the end of each clip except the last (no autoplay). No iframe; React/JSX sites load the same script from their public/static folder
- The no-URLs rule (Phase 2) still applies to video frames, narration, captions and end cards

### Decided autonomously
- [ElevenLabs] Q: "Client" → Selected: "raw HTTPS, key from the environment only (never written to files or logs), concurrency <= 2, content-hash audio cache so re-runs never re-bill, premade-voice filter on the Free plan, eleven_v4 default with eleven_multilingual_v2 fallback" — provider module only
- [Timing] Q: "Word timings for ElevenLabs" → Selected: "same per-cue Whisper path as Kokoro; /with-timestamps is never the primary timing source" — internal pipeline
- [Re-run] Q: "Re-open a run" → Selected: "per-stage input hashes in the run manifest; a changed input invalidates only its stage and downstream stages" — manifest logic

### Claude's Discretion (owner said "You decide" to all four questions; choices recorded here)
- Audition playback: play each sample aloud in sequence (afplay on macOS) AND write the files to the run folder with their paths listed, so the user can replay or use them when no audio device is available. Then ask which voice
- Audition lineup: start near the owner's past pick — Kokoro am_puck plus 2–3 contrasts (e.g. am_michael, bm_george, af_heart), and 2 ElevenLabs premade voices when a key is present; cap at 6 total; ElevenLabs samples count toward the shown cost estimate
- Vertical (9:16) from recorded footage (applies in Phase 5): default is RELAYOUT of the landscape take — stacked panels / zoomed regions of the active UI plus captions in a vertical frame, never a naive center crop. A native portrait recording is an optional mode for when vertical is the primary deliverable. Mock-ups (Phase 2 mode) are simply re-laid-out per shape in HTML
- Series player: SUPERSEDED by owner decision below

</decisions>

<code_context>
## Existing Code Insights

- Phase 1 shipped the plugin skeleton, guidance references, bundled assets and manifest. Phase 2 (planned in parallel) builds the run manifest, Kokoro voice, compose/render, review gate, encode and single-video snippet; Phase 3 extends those, so its plans must read Phase 2's SUMMARYs once Phase 2 executes.
- Reference: Reference B's tabbed clip player (public/js/player.js and the clip-list JSON in public/index.html) is the prior art for the series player, but brag-plus ships a self-contained snippet instead of a hosted script.

</code_context>

<specifics>
## Specific Ideas

- Owner previously chose: captions on by default (Phase 2), click-to-play (Phase 1 requirements), no R2/CDN hosting.

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope

</deferred>
