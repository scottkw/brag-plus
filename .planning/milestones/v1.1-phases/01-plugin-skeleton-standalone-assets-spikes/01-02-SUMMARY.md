---
phase: 01-plugin-skeleton-standalone-assets-spikes
plan: 02
subsystem: research
tags: [hyperframes, spike, ssim, loudness, package-gate]
requires: []
provides:
  - "SPIKE-VERDICTS.md S1: HyperFrames pin verdict (pass, hyperframes@0.9.104)"
  - "Owner package decisions for hyperframes, ruff and mypy (read by 01-05 and 01-07)"
affects: [phase-02-composition-render, 01-05, 01-06, 01-07]
tech-stack:
  added: []
  patterns: ["spike in mktemp scratch outside the repo, measurements only in repo"]
key-files:
  created:
    - .planning/research/SPIKE-VERDICTS.md
  modified: []
key-decisions:
  - "Phase 2 composes and renders with the exact pin hyperframes@0.9.104 (S1 verdict: pass, no fallback pin)"
  - "Loudness cause unknown; Phase 2 measures the final MP4 and assumes neither the -18.8 nor the -16.0 LUFS level"
requirements-completed: [PKG-05]
status: complete
duration: ~25 min
completed: 2026-11-28
actuals:
  tokens: 6000
  tasks: 2
  commits: 1
plan_head_before: 340fd02f633af36ac6c69ddd8246ca31910525da
plan_head_after: d8d0465
---

# Phase 1 Plan 02: HyperFrames 0.9.104 Spike Summary

HyperFrames 0.9.104 passes `check`, renders and matches the 0.7.5 Reference A landscape render (SSIM mean 0.9982), so Phase 2 pins hyperframes@0.9.104; the 2.8 LU loudness rise (-18.8 to -16.0 LUFS) is recorded with its cause unknown.

## Tasks

| Task | Name | Commit | Files |
|------|------|--------|-------|
| 1 | Package legitimacy check (checkpoint:human-verify, blocking-human) | none (decision only) | none |
| 2 | Run the spike in scratch and write the S1 verdict | d8d0465 | .planning/research/SPIKE-VERDICTS.md |

## Task 1: Owner package decisions (resolved by the orchestrator before any install)

The orchestrator ran the read-only registry queries and relayed the owner's reply, quoted verbatim:

> "hyperframes approved, ruff approved, mypy approved"

| Package | Decision | Registry facts observed 2026-11-28 |
|---------|----------|------------------------------------|
| hyperframes@0.9.104 | approved | Apache-2.0, repo heygen-com/hyperframes, `scripts` has no preinstall/install/postinstall |
| ruff==0.17.6 | approved | MIT, astral-sh/ruff, macOS arm64 wheel present |
| mypy==2.4.1 and pinned closure | approved | mypy 2.4.1 MIT python/mypy; typing-extensions 4.16.0 PSF-2.0; mypy-extensions 1.2.0 MIT; pathspec 1.1.1 MPL-2.0 (cpburnz/python-pathspec); librt 0.17.0 MIT mypyc/librt; ast-serialize 0.13.1 MIT mypyc/ast_serialize |

The decisions came before any install. The only package installed in this plan was hyperframes@0.9.104 (`--ignore-scripts`, scratch dir). ruff and mypy were NOT installed here; plans 01-05 and 01-07 install them (wheel-only, exact pins, project-local git-ignored `venv/`) per these approvals.

## Task 2: Spike results

- `check --json`: `ok: true`, lint 0 errors / 13 warnings, runtime 0 errors, layout 0 errors, contrast 54/54, composition 46.453 s.
- `render --fps 30 --quality delivery`: exit 0, 4.86 MB, 1 m 35.7 s, h264 1920x1080 30 fps + AAC.
- `diff` vs the 0.7.5 render: pass true, SSIM mean 0.9982 / p05 0.9975 / min 0.9969, no missing or extra cuts, durations equal (46.467 s).
- Loudness: -18.8 LUFS (0.7.5) vs -16.0 LUFS (0.9.104), true peak -3.7 vs -1.0 dBTP. The shift is 1.7 to 3.0 LU across every window sampled. Cause not confirmed (candidates: GSAP volume tween semantics; a normalization or limiter step in the 0.9.104 render path). Recorded as unknown with an instruction for Phase 2 to measure the final MP4.
- Verdict line: `**Verdict:** pass — pin hyperframes@0.9.104`.
- Scratch directory (copy of the composition, node_modules, check/diff/snapshot output, render) was deleted after the verdict was written. No media files, `package.json` or lockfile exist in the repo; the verdict contains no hostname or home path (grep counts 0 for `ts.net` and `/Users/`).

## Deviations from Plan

### Auto-fixed Issues

None. One minor note: the research-session render took 1 m 4 s; this run took 1 m 35.7 s on the same machine. This is recorded as-is in the verdict and does not affect the result.

Task 1 was resolved by the orchestrator rather than by an in-agent stop; this is the plan's intended outcome (human decision before install), not a deviation.

## Auth Gates

None.

## Known Stubs

None.

## Threat Flags

None. The only new surface (npm install of a one-day-old package) is covered by T-01-08; telemetry was disabled on every call (T-01-10); the reference repo was only read (T-01-11).

## Self-Check: PASSED

- FOUND: .planning/research/SPIKE-VERDICTS.md
- FOUND: commit d8d0465 (ancestor of HEAD)
- Scratch directory confirmed deleted; no media, package.json or lockfile in the working tree.
