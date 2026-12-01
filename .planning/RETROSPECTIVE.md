# Retrospective: brag-plus

## Milestone: v1.1 — Initial release

**Shipped:** 2026-11-30
**Phases:** 6 | **Plans:** 37

### What Was Built

- A standalone, MIT-licensed Claude Code plugin: `/brag-plus` turns a project into a narrated, web-ready hero video (MP4, posters, word-timed captions, embed snippet).
- Three visual modes (animated mock-up, real screenshots, Claude-scripted macOS VM recording) behind one review gate, one local privacy scan and one delivery step.
- Kokoro (offline) and ElevenLabs (key-gated, cost-approved) voices with audition by ear; 16:9, 9:16 and square from one narration; clip series with a tabbed player; re-open; ask-first site-hero wiring.
- Per-tool confirmed installs into the plugin's own data folder; an identity-aware leak scan; a fresh, scrubbed public history.

### What Worked

- Tracer-first plans and stage-by-stage harnesses (fixture, shots, vm, series, e2e) caught integration problems before any human check.
- Stubs plus ONE owner-present live smoke test for VM mode: cheap to build, and the live test paid for itself (6 bugs in under two hours).
- Parallel worktree execution for disjoint plans, and parallel verifiers for re-checks.
- The milestone integration check found a real blocker (ElevenLabs fresh install had no Python environment) that 934 unit tests and every harness missed, because all of them ran with Kokoro or an existing environment.

### What Was Inefficient

- Phase 5 took most of a day; the live smoke test was estimated at 10–15 minutes and took about 90, because the first golden build was not counted and each live bug meant stop, diagnose, fix, test, resume.
- Phase 05.1 was planned without asking what web-in-VM proved that Phase 5 did not; the owner's question ("a VM is a VM") removed it.
- Verification reports went stale repeatedly as later phases edited shared files; each re-verify cost a verifier run.
- Orchestrator slips: a wrong click scale assumption, a mis-written verdict file that the strict gate (correctly) logged as a fail, zsh not word-splitting variables.

### Patterns Established

- Pre-approved commands are read-only or run-folder-only, sub-command first, no `*` followed by more text; FORBIDDEN shapes are standing tests.
- Anything a stub fakes must print what the real tool prints (the ssh-keyscan comment line and lsappinfo format were both invisible to stubs).
- Private identity terms live in an untracked `.git/info/leak-terms`; every commit uses the GitHub noreply identity and passes `leak-scan.sh --history`.

### Key Lessons

- Estimate the first live run of anything that boots a VM from the full path, including one-time setup, and say so.
- Ask "what does this prove that we have not already proven?" before planning a follow-up phase.
- Run at least one harness per user-visible branch (voice provider, mode) from a clean data folder, not just the default branch.
- Keep tests that pin behaviour honest: a test asserted the ElevenLabs bug as intended behaviour.

### Cost Observations

- Model mix: Opus for orchestration, planning, execution and verification.
- Sessions: several, with context summaries.
- Notable: re-verification after doc-only scrubs and stale fingerprints was a recurring overhead; fingerprint refreshes for text-only changes were much cheaper than full re-verifies.

## Cross-Milestone Trends

| Milestone | Phases | Plans | Days | Live-only bugs found |
|-----------|--------|-------|------|----------------------|
| v1.1 | 6 | 37 | 3 | 6 (VM smoke test) + 1 blocker (integration check) |
