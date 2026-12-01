# Phase 2: First narrated video (mock-up + Kokoro) - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-11-29
**Phase:** 02-first-narrated-video-mock-up-kokoro
**Areas discussed:** Mock-up look, Facts, Opening, Captions

---

| Question | Options | Selected |
|---|---|---|
| Mock-up look | Code only / Code + reference shots / You decide | Code only |
| Facts source | Repo only / Repo + live site / You decide | Repo + live site |
| Opening | Visual intro first / Voice from frame 1 / You decide | Visual intro first |
| Captions default | Off, toggleable / On by default / You decide | On by default |

---

## Decided autonomously

[auto] [Voice] — Q: "Default Kokoro voice" → Selected: "am_puck 0.95 + atempo 1.07" (reversible technical — one setting)
[auto] [Tools] — Q: "Where tools live" → Selected: "uv 3.12 venv + pinned HyperFrames under plugin data dir" (reversible technical — install location)
[auto] [Timing] — Q: "Word timings" → Selected: "per-cue transcribe" (reversible technical — pipeline step)
[auto] [Encode] — Q: "Web encode recipe" → Selected: "Reference B recipe" (reversible technical — encoder flags)
[auto] [Review] — Q: "Frame-review gate" → Selected: "dense frames + review.txt newer than encode" (reversible technical — gate script)
[auto] [Output] — Q: "Where outputs go" → Selected: "brag-plus-runs/<date>-<slug>/deliver/" (reversible technical — paths)
[auto] [Scope] — Q: "Format/series answers" → Selected: "recorded now, acted on in Phase 3" (reversible technical — per roadmap)

## Claude's Discretion

None

## Deferred Ideas

None
