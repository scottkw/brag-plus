# Phase 5: Tart VM recording - Context

**Gathered:** 2026-11-29
**Status:** Ready for planning

<domain>
## Phase Boundary

Claude-scripted demo recording in Tart VMs: guided manual-grant flow with due-date tracking, golden VM per app per macOS version, clone-per-take, CGEvent input driver over SSH, host ScreenCaptureKit window recorder (stable self-signed helper app), frame review with up to ~3 retakes and take-count reporting, constant-30fps normalize and sync gate, composited cursor from the input log, keycap overlays, scripted per-beat zoom, footage-led narration alignment, safe cleanup that never touches VMs the skill did not create. Order: macOS app first, then web app in a browser in the VM, then Linux (experimental per S2 verdict).

</domain>

<decisions>
## Implementation Decisions

### App source
- The app under demo is installed into the VM from a published release (DMG/zip, e.g. a GitHub release), with checksum verification before install (the Reference B way). Building from the repo is out of scope for v1

### Claude's Discretion (owner said "You decide")
- Golden VM setup: guided and Claude-driven. Claude creates the golden from a cirruslabs image, sets display/identity, installs the release over SSH, configures the app and desktop (neutral user name, solid wallpaper, no notifications), and stops ONLY for steps macOS forces a human to click (Screen Recording / Accessibility grants, first-run dialogs that cannot be scripted). Resumable, with explicit human checkpoints; never described as fully automated

### Decided autonomously
- [Safety] Q: "Tart calls" → Selected: "all through a namespaced allowlist wrapper (extend the Phase 1 spike tartw.sh), TART_NO_AUTO_PRUNE=1, no --vnc/--no-graphics, lock + trap cleanup, background sessions" — wrapper script
- [Vertical] Q: "9:16 from footage" → Selected: "relayout of the landscape take by default (Phase 3 decision); native portrait recording optional" — per Phase 3 context
- [Tart version] Q: "Pin" → Selected: "re-verify on the host's installed Tart (2.41.1 at Phase 1) vs 2.42.0 from openai/tools/tart during research; do not auto-upgrade" — research item

</decisions>

<code_context>
## Existing Code Insights

- Phase 1 spike: tartw.sh allowlist wrapper (brag-plus-spike-*), S2 verdict experimental for Linux (recorder denied: stale Screen Recording grant; geometry needs per-host window measurement).
- Reference (read-only): Reference B video/vm (golden.sh, session.sh, lib.sh, scenes), video/tools (record-window.swift, demo-input, normalize.sh, build-clip.py).

</code_context>

<specifics>
## Specific Ideas

- Owner strongly prefers the skill to handle setup itself; minimize manual steps to only what macOS forces.

</specifics>

<deferred>
## Deferred Ideas

- Building the app from the repo for unreleased demos (v2)
</deferred>
