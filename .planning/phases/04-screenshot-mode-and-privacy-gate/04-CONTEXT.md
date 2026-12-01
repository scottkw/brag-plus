# Phase 4: Screenshot mode and privacy gate - Context

**Gathered:** 2026-11-29
**Status:** Ready for planning

<domain>
## Phase Boundary

Screenshot visual mode (Playwright for web apps from a clean context; `screencapture` window-only for macOS apps), animated with pan/zoom (GSAP on a wrapper div), narration landing on the screens it describes, plus a pre-delivery leak scan over frames for every visual mode (including mock-ups) that flags emails, hostnames and tokens for an owner decision.

</domain>

<decisions>
## Implementation Decisions

### Claude's Discretion (owner said "You decide")
- Leak-scan hits: STOP and ask. Show each flagged frame and the matched text; the user chooses per hit: blur/mask the region, re-capture with fixture data, or accept. Never auto-continue, never silently pass. (Safety first: a shared video cannot be unshared.) The decision and choice are recorded in the run manifest and the review file

### Decided autonomously
- [Capture] Q: "Playwright context" → Selected: "fresh browser context, deviceScaleFactor 2, fixture/demo data, masks for known-sensitive selectors" — capture helper only
- [Capture] Q: "macOS capture" → Selected: "screencapture -l <windowid> window-only; verify flags on current macOS at implementation" — capture helper only
- [Motion] Q: "Pan/zoom" → Selected: "GSAP scale/x/y tween on a wrapper div at 2x source, never on the media element" — composition template

</decisions>

<code_context>
## Existing Code Insights

- Builds on the Phase 2 pipeline (narration-led timeline, compose, review gate, deliver) and Phase 3 formats/series.

</code_context>

<specifics>
## Specific Ideas

None beyond the above.

</specifics>

<deferred>
## Deferred Ideas

None
</deferred>
