---
phase: 02-first-narrated-video-mock-up-kokoro
plan: 03
subsystem: pipeline
tags: [run-manifest, interview, cues, ssrf, site-facts, no-urls]
requires:
  - phase: 02-first-narrated-video-mock-up-kokoro
    provides: frozen cues.py CLI and cues.json schema (02-01), Tidy fixture, fixture-pipeline harness
provides:
  - manifest.py (run.json init, interview, resolved, stage, show) with whole-document validation
  - hardened cues.py (speakable-text, no-URL, intro and ordering rules, fit warnings)
  - fetch_site.py (HTTPS-only, SSRF-guarded, block-aware single-page fetch to text)
  - eight-item interview and site-facts guidance in planning.md; storyboard and length rules aligned with cues.py
affects: [02-07, phase-3-reopen]
tech-stack:
  added: []
  patterns: [stdlib-only scripts under python -I, injected resolver and opener for network-free tests, tests loaded by path, address vetting with ipaddress plus is_global]
key-files:
  created:
    - skills/brag-plus/scripts/manifest.py
    - skills/brag-plus/scripts/fetch_site.py
    - tests/test_manifest.py
    - tests/test_cues.py
    - tests/test_fetch_site.py
  modified:
    - skills/brag-plus/scripts/cues.py
    - skills/brag-plus/references/planning.md
    - skills/brag-plus/references/storyboard.md
    - skills/brag-plus/references/length-and-series.md
key-decisions:
  - "run.json records voice as {provider, voice, speed} and format and series as their own keys from the first run, so Phase 3 adds a provider value without migrating any Phase 2 folder."
  - "manifest.py exit codes: 0 ok, 1 invalid data, 2 usage, 3 run.json missing (same convention as cues.py)."
  - "A fetch redirect response is classified blocked only by status or headers, never by body text; body markers apply to the final page."
  - "Any single refused address among the resolved set refuses the host (stricter than picking the first public one)."
requirements-completed: [RUN-01, RUN-02, RUN-04]
duration: ~1 h 15 min
completed: 2026-11-29
status: complete
actuals:
  tokens: 20600
  tasks: 3
  commits: 4
plan_head_before: 024b6649415018cab17721724d12b773689f52d7
plan_head_after: d837df6b3fee2141c179f64599ed8ac5669b6881
---

# Phase 2 Plan 03: Interview, manifest, site facts and cue validation Summary

**A tested run.json manifest records the eight interview answers, cues.py now refuses any unsourced or unspeakable cue and any URL, domain or email in spoken or on-screen text, and fetch_site.py reads one product page behind an SSRF guard, exiting 3 (nothing written) when the site blocks automation.**

`commits` counts the four task commits (manifest, cue and fetch, a leak-scan test fix, docs); the SUMMARY commit follows `plan_head_after`. `actuals.tokens` is chars/4 over the nine changed files (82,307 chars).

## What was built

- Task 1 (f471c26): `manifest.py` and 19 tests.
- Task 2 (9dd2aa0, cce2ef1): `cues.py` hardening, `fetch_site.py`, 8 cue tests and 16 fetch tests. The second commit swaps literal email-shaped strings in the tests for the leak-scan allow-listed example domain.
- Task 3 (d837df6): `planning.md` (eight-row interview with defaults, record-the-answers commands, site facts, `(site)` citations, no-URL privacy rule), `storyboard.md`, `length-and-series.md`.

## run.json schema (schema_version 1)

Also recorded in the `manifest.py` module docstring, which Phase 3 reads.

```
{ "schema_version": 1, "slug": str (a-z 0-9 hyphen, <= 40), "created": "YYYY-MM-DD",
  "interview": null | { topic, tone (default|polished|yc-parody|chaotic|deadpan|cinematic|app-store|freeform),
      tone_words (str if freeform else null), visual_mode (mockup|screenshots|vm),
      voice {provider (kokoro|elevenlabs), voice, speed > 0}, length_s (> 0, no cap),
      format ("16:9"|"9:16"|"1:1"), series (bool), site_url (https, no userinfo | null) },
  "resolved": null | { data_dir, tools: {id: {status, detail}} },
  "stages": [ {name, status (done|failed|skipped), note|null,
               artifacts: [{path, sha256, bytes}]} ] }
```

Every read and write validates the whole document (unknown keys anywhere, wrong types, bad values exit 1); writes are atomic and chmod 0644. `stage` artifacts must resolve inside the run folder (a `..` path, an absolute path or a symlink out is refused); a repeated stage name replaces the earlier entry in place. `resolved` parses the 02-02 preflight TSV and checks its `data_dir` line against `--data`.

## Cue rules: enforced versus warned

Errors (exit 1, each message names the scene, nothing written): no bracketed fact group; a cited fact missing from facts.md; brackets, braces or angle brackets in spoken text; a fact-ID token (F followed by digits); a URL, a domain name (word, dot, two or more letters) or an email in spoken text; a URL, domain or email in on-screen text; a cue over 84 characters; an empty cue; a scene starting before 2.5 s; a scene overlapping the previous one or ending at or before its start; a repeated scene ID.

Warnings (stderr, exit 0): a cue whose length at `--cps` exceeds its scene window; total narration over 1.2 times `cps x (last scene end - 2.5)`. No maximum length: a 590 s single-scene storyboard passes. The tidy-run fixture's `cues.json` is byte-identical to the 02-01 output (verified against the old script and by an embedded expected value in the test). `--cps` of 0 or less exits 2.

## fetch_site.py behavior and live smoke

Vetting uses `ipaddress` (private, loopback, link-local, multicast, reserved, unspecified, and anything not `is_global`, so carrier-grade NAT is refused too), unwraps IPv4-mapped IPv6, refuses the host if any resolved address is refused, and connects to the vetted address with TLS server name and Host kept as the hostname. Redirects are followed by hand (5 allowed, a sixth exits 1), each https and re-vetted. `Accept-Encoding: identity`, one request per page, honest User-Agent naming brag-plus, an overall deadline for connect, redirects and body.

Live smoke on this host (the plan's commands):
- `--url https://example.com`: exit 0, text `Title: Example Domain` plus the page paragraph.
- `--url https://127.0.0.1/`: exit 4, `refused address 127.0.0.1`, no file written.
- Extra: `--url http://example.com` exit 2; `--url https://localhost/` exit 4 (resolved to `::1`).
No bot-blocked live site was fetched (tests use injected responses); the classifier covers 401, 403, 429, 503, any cf-mitigated header and the three challenge phrases in the first 4000 characters.

## Verification results

- `unittest discover -s tests`: 70 tests OK (manifest 19, cues 8, fetch_site 16, plus the existing 27).
- ruff check (E,F,W,I,B,UP,ANN, py310), ruff format --check, `mypy --strict` clean on all scripts and tests.
- `claude plugin validate . --strict` passed; `build_assets_manifest.py --check` OK (30 assets); `scripts/leak-scan.sh` clean; reference-link integrity check passes.
- `bash scripts/fixture-pipeline-test.sh` last line `fixture-pipeline: OK`.
- Acceptance greps: `schema_version` 7, `cf-mitigated` 2, `is_link_local` 1, `shell=True` 0, interview rows all present, `click_003` in storyboard.md 0, `no cap` in length-and-series.md 1.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Plan's unittest command cannot import `tests.*` under `python -I`**
- Found during: Task 1 verification
- Issue: `venv/bin/python -I -m unittest tests.test_manifest` fails with `No module named 'tests'` because `-I` drops the working directory from `sys.path`. (The first run printed "Ran 1 test", an import error, not a real pass.)
- Fix: ran `venv/bin/python -I -m unittest discover -s tests [-p test_<name>.py]`, which puts the tests directory on the path. All verification above used that form. The plan text itself was not edited.

**2. [Rule 1 - Bug] Test expectation for artifact size was wrong**
- Found during: Task 1 first real run
- Issue: the test hard-coded 23 bytes for a 24-byte fixture string.
- Fix: corrected the test value (commit f471c26 contains the corrected test).

**3. [Rule 1 - Bug] Leak scan flagged email-shaped strings in the new tests**
- Found during: Task 3 verification (`bash scripts/leak-scan.sh`)
- Issue: literal `a@...`, `me@...` and `pw@...` strings in test_cues.py and test_fetch_site.py matched the email pattern.
- Fix: use the allow-listed example domain. Commit cce2ef1.

### Choices inside the plan's freedom

- `blocked` prints its sentence on stdout (every other failure message goes to stderr), because it is a normal outcome the skill relays to the user.
- Total-budget warning tolerance of 20 percent was my choice; the plan said only "far over".
- `planning.md` names `<PY>` for manifest and fetch commands: the data dir venv python when it exists, otherwise `python3` from PATH, never `/usr/bin/python3`, because stage 1 runs before the tools stage may have created the venv.

## Issues and notes for later plans

- SKILL.md still describes the slug rule and the three-item interview ("topic, tone and length") and does not call `manifest.py init`; `planning.md` now owns that, so 02-07 should align SKILL.md and add the stage-end `manifest.py stage` calls.
- `resolved` is implemented against the 02-02 TSV format from its plan (data_dir line, header `id status size label detail`, rows, summary line) because 02-02 had not merged here; tested with a synthetic TSV only. If 02-02's final output differs, `parse_preflight` is the one place to change.
- `fetch_site.py` treats a 200 page containing "captcha", "just a moment" or "attention required" in its first 4000 characters as blocked (per RESEARCH), so a real page that mentions a captcha early would be reported as blocked; the fallback is repo facts only, which is safe.
- Documented shortcut in `fetch_site.py`: the timeout does not cover the DNS lookup.
- Domain rule in cues.py also rejects spoken words such as a framework name with a dot and two letters (for example `Node.js`); the user rewords the cue.

## Known Stubs

None.

## Threat Flags

None beyond the plan's threat model. T-02-12 (SSRF) mitigated and tested with an injected resolver plus a live loopback refusal; T-02-13 (injection) by plain-text reduction and the data rule extended to site.txt; T-02-14 (URLs in public text) by cues.py rules and `(site)` citations; T-02-15 (slug traversal) and T-02-16 (corruption) by manifest.py; T-02-17 (size and time) by caps and deadline; T-02-18 (bypassing protection) by exit 3, no retry, no alternate User-Agent.

## Self-Check: PASSED

- Files exist: manifest.py, cues.py, fetch_site.py, test_manifest.py, test_cues.py, test_fetch_site.py, planning.md, storyboard.md, length-and-series.md.
- Commits f471c26, 9dd2aa0, cce2ef1, d837df6 are ancestors of HEAD.
