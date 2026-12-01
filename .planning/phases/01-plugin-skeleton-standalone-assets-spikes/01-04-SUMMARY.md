---
phase: 01-plugin-skeleton-standalone-assets-spikes
plan: 04
subsystem: skill-guidance
tags: [skill, references, tones, storyboard, audio, gotchas]
requires: ["01-01"]
provides:
  - "references/tones.md: seven presets plus freeform, one field set each"
  - "references/storyboard.md: scene table, duration math, cue-to-visual rule"
  - "references/length-and-series.md: default ~30 s, no cap, series above ~45 s"
  - "references/audio.md: manifest-driven music slots, mix, SFX map, credit rules"
  - "references/gotchas.md: 30 lessons by stage, re-read at every gate"
  - "SKILL.md stage 2 (Storyboard) and gotchas/audio rules"
affects: [01-05, 01-07]
tech-stack:
  added: []
  patterns: ["router SKILL.md plus on-demand references", "asset names and credits read from manifest at run time"]
key-files:
  created:
    - skills/brag-plus/references/tones.md
    - skills/brag-plus/references/storyboard.md
    - skills/brag-plus/references/length-and-series.md
    - skills/brag-plus/references/audio.md
    - skills/brag-plus/references/gotchas.md
  modified:
    - skills/brag-plus/SKILL.md
    - skills/brag-plus/references/planning.md
key-decisions:
  - "Parameter values in tones.md are the plan's starting points; deadpan/polished/yc-parody carry slightly lower bed levels than the default 0.30/0.10 (stated in each section)"
  - "Loudness guidance: audio.md and gotchas.md say measure the final file and assume no level (S1 verdict: 0.9.104 renders ~2.8 LU louder than 0.7.5)"
requirements-completed: [PKG-05, PKG-04]
status: complete
commits: 3
plan_head_before: aa14be1ae0e65a6dc90bbe6a7bcd5e87144b4487
plan_head_after: 4d7a307235872746bb91a0499f652326dff67a55
actuals:
  tokens: 8500
  tasks: 3
  commits: 3
duration: ~30 min
completed: 2026-11-28
---

# Phase 1 Plan 04: Skill guidance (tones, storyboard, length, audio, gotchas) Summary

Own planning guidance for brag-plus: seven tone presets plus freeform, storyboards at any length with a series suggestion above ~45 s, and manifest-driven music/SFX cues with verbatim credits, with lessons from two reference pipelines applied at each gate.

## What was built

- **Task 1 (7e00fbd):** `tones.md` with `## default` through `## app-store` and `## freeform`, each with Energy, Narration voice, Narration budget, Typography, Pacing, Hook/Highlight/Outro, Transitions, Music + SFX, Mode fit, When to use/avoid. Examples all about Tidy, a fictional to-do app. `planning.md` tone question lists the presets with one-line descriptions plus freeform, then reads tones.md and records the preset (or freeform words verbatim plus base preset).
- **Task 2 (dfbce57):** `length-and-series.md` (default ~30 s, no cap, 3-5 clip series above ~45 s, formulas, worked table), `storyboard.md`, SKILL.md row "2. Storyboard", planning.md length question and plan.md budget line now defer to the tone and length files.
- **Task 3 (4d7a307):** `audio.md` (reads `assets/manifest.json`, slots by tag, preset-to-slot map, mix 0.30/0.10/1.5 s fade, SFX map, attribution rules), `gotchas.md` (30 lessons, 6 stage headings, generic wording), storyboard Music/SFX column points at audio.md, SKILL.md Rules re-read gotchas at every gate and use only bundled audio.

## Verification

- Preset heading loop: all 8 headings present.
- Originality check (12-word sequences vs /brag tones.md): `shared 12-word sequences: 0`. /brag files were not opened except by this script.
- `venv/` created via `python3 -m venv venv`, confirmed git-ignored; stdlib only, nothing installed.
- Router integrity: every `references/*.md` named exists. `claude plugin validate . --strict` passed. `bash scripts/clean-install-test.sh` printed `clean-install: OK`; `--live` printed `live: OK`. `bash scripts/leak-scan.sh` printed `leak-scan: clean`.
- Acceptance greps: Energy 7, Mode fit 7, Tidy 11, voice-provider names 0, gotchas `## ` headings 6, <reference-a>/<reference-b> 0, SKILL.md 43 lines.
- Always-on token estimate after the final SKILL.md (from `claude plugin details`): **~81 tok** always-on, ~540 tok on-invoke.

## Deviations from Plan

**1. [Rule 3 - Blocking] Wrote audio.md and gotchas.md before committing Task 2.**
- **Found during:** Task 2 verify.
- **Issue:** tones.md (Task 1) legitimately points at `references/audio.md`, so the Task 2 router-integrity loop failed until audio.md existed, though audio.md belongs to Task 3.
- **Fix:** Wrote both Task 3 files in the working tree first, ran Task 2 verification, then committed Task 2's files only; Task 3's files and edits were committed as Task 3. During Task 2, storyboard.md's Music/SFX column was temporarily generic; the audio.md pointer was added in Task 3 as planned.
- **Commits:** dfbce57, 4d7a307.

**2. [Rule 1 - Consistency] Updated planning.md beyond the listed edits.**
- planning.md carried a hardcoded "13 characters per second" budget and a "do not map onto a preset" sentence that contradicted the freeform mapping rule. Replaced with tone-driven budget and the freeform base-preset rule. Also its closing step now continues to stage 2.

**3. Lessons count.** gotchas.md was cut from 32 to 30 lessons to stay in the plan's 15-30 range (dropped a topic-confirmation lesson and a tool-specific word-timing lesson).

## Known Stubs

None. The guidance references music files (`upbeat.mp3`, `bright.mp3`, `cinematic.mp3`) and `assets/manifest.json` that arrive with 01-05 and the owner's downloads; audio.md tells the run to plan without music if the manifest lacks them. 01-07 should cross-check the filenames once 01-05 lands.

## Threat Flags

None. gotchas.md was checked for paths, project names, hostnames and emails (leak-scan clean, negative grep 0).

## Self-Check: PASSED

All five new reference files exist; commits 7e00fbd, dfbce57 and 4d7a307 are ancestors of HEAD.
