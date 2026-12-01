---
phase: "03"
slug: "voice-choice-formats-and-series"
status: verified
# threats_open = count of OPEN threats at or above workflow.security_block_on severity (the blocking gate)
threats_open: 0
asvs_level: 1
block_on: high
created: "2026-11-29"
---

# Phase 03 — Security

> Per-phase security contract: threat register, accepted risks, and audit trail.
> Register taken from the six PLAN `<threat_model>` blocks (03-01..03-06). Evidence lines are from the gsd-security-auditor run at HEAD 600f7a9; T-03-21 was closed afterwards by fix 132569f.

---

## Trust Boundaries

| Boundary | Description | Data Crossing |
|----------|-------------|---------------|
| Skill ↔ ElevenLabs API | Raw HTTPS to a fixed host, key from the environment only | API key (secret), narration text, billed characters |
| Run folder ↔ delivered files | Per-shape encode, review gate and deliver; series folder build | Video, posters, captions, transcripts (published; must carry no personal data) |
| Skill ↔ user's site repo | `wire_hero.py` plan (pre-approved, writes only RUN/wire) and apply (ask-first, plan_id + sha256 bound) | Site source files, copied media, base path read from repo config |
| Recorded JSON ↔ scripts | run.json, series.json, lineup.json, deliver json read back on re-open | Paths, slugs, voice ids (untrusted on read) |
| Browser ↔ series player | `player.js`/`player.css` under strict CSP; clip list as JSON data | Titles, labels, transcripts (XSS surface) |

---

## Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation | Status |
|-----------|----------|-----------|----------|-------------|------------|--------|
| T-03-01 | Tampering | shape_guard.py | medium | mitigate | Composition srcs resolved and contained in the comp folder (shape_guard.py:127-135; tests `..` + symlink) | closed |
| T-03-02 | Info disclosure | encode/review/deliver | high | mitigate | Metadata strip, poster byte scan, caption leak scan, `leaks: ok` required per shape, deliver gated per exact shape | closed |
| T-03-03 | Repudiation | review/deliver | medium | mitigate | Gate bound to the shape's encode sha256; crop line required for non-16:9; delivered MP4 must equal reviewed sha | closed |
| T-03-04 | Tampering | deliver.py | low | mitigate | Shape suffix before free_base; overwrite refused | closed |
| T-03-05 | Tampering | manifest/stages | medium | mitigate | Artifact and `--input` paths contained; tree hashes skip escaping symlinks | closed |
| T-03-06 | Tampering | manifest.py | medium | mitigate | Schema-1 migrated then fully validated; bad data still fails | closed |
| T-03-07 | Repudiation | reopen.py | low | mitigate | Baseline refused on changed artifact, voice mismatch or unknown upstream stage | closed |
| T-03-08 | Info disclosure | eleven.py | high | mitigate | Key from env only, header-only, redacted repr, status-only errors, `sk_` leak pattern; key-shape check + wrapped transport ValueError so a CR/LF key is never echoed (fix b1f9b52) | closed |
| T-03-09 | Info disclosure | eleven.py | high | mitigate | Fixed host constant, no env/argv override, redirects refused, voice ids pattern-checked and quoted | closed |
| T-03-10 | DoS (wallet) | eleven.py/audition.py | high | mitigate | Exact `--approved-chars` before any request, content-hash cache, pool of 2, capped retries, over-quota stop; paid POST never retried on 5xx (fix 8a23bf5) | closed |
| T-03-11 | Repudiation/legal | eleven.py/deliver.py | high | mitigate | Fail-safe commercial status, fixed warning, recorded ack, deliver refuses unacknowledged non-commercial voice | closed |
| T-03-12 | Tampering | eleven.py | medium | mitigate | Strict required-field reads, no defaults | closed |
| T-03-13 | Tampering | eleven.py | low | mitigate | `.part` + `os.replace` cache writes; key covers every request field; ffmpeg `check=True` | closed |
| T-03-14 | Elevation | audition.py | low | mitigate | afplay argv list with timeout on run-folder paths; lineup.json re-validated before use (fix 7e2c3d3) | closed |
| T-03-15 | XSS | series.py | high | mitigate | Title/label character refusal, html.escape, JSON escapes `<>&`, BASE_RE on `--base`; slug/formats/clips re-validated on read (fix fac1265) | closed |
| T-03-16 | Tampering | player.js | high | mitigate | createElement/textContent only; no innerHTML/eval/inline handlers/autoplay; strict-CSP browser test | closed |
| T-03-17 | Info disclosure | series.py | medium | mitigate | Delivered files hash-checked against each clip's record; byte-verified copies | closed |
| T-03-18 | Tampering | series.py | low | mitigate | Free folder name, no overwrite, partial folder removed on failure | closed |
| T-03-19 | Info disclosure | series-player-test.sh | low | mitigate | Test server on 127.0.0.1 port 0, temp folder only, stopped by trap | closed |
| T-03-20 | Tampering | wire_hero.py | high | mitigate | plan writes only RUN/wire; apply checks plan_id and per-file base sha256; apply not pre-approved; default answer no | closed |
| T-03-21 | Tampering/Elevation | wire_hero.py | high | mitigate | Copy destinations must resolve inside the project root, so a static folder symlinked outside gets no media (fix 132569f; test `test_a_static_folder_linked_outside_the_project_gets_no_media`) | closed |
| T-03-22 | Tampering | wire_hero/detect_site | medium | mitigate | Repo text treated as data; apply writes only plan_id-bound bytes; base path restricted to plain path characters (fix 61228af) | closed |
| T-03-23 | Repudiation | wire_hero.py | medium | mitigate | Marker blocks, wiring record, unwire, rollback on any exception (fix a4ba897); no git calls at all (fix 1e807cb) | closed |
| T-03-24 | Tampering | wire_hero.py | medium | mitigate | read_target refuses NUL, non-UTF-8, >1 MB at plan and apply | closed |
| T-03-25 | XSS | wire_hero.py (JSX) | medium | mitigate | Closed tag/attribute set; clip list as JS string literal; unescaped `<` refused | closed |
| T-03-26 | Elevation | SKILL.md allowed-tools | high | mitigate | One rule per script, no leading wildcard; synth/ack/make/apply/install.sh not pre-approved | closed |
| T-03-27 | Tampering | e2e-live-test.sh | medium | mitigate | Temp project, tree hash before/after, key unset, acceptEdits mode | closed |
| T-03-28 | Info disclosure | repo/publishing | medium | mitigate | leak-scan clean; no local paths in README/plugin/marketplace; run folders outside the checkout | closed |
| T-03-SC | Tampering | supply chain | low | accept | No new dependencies: new scripts are stdlib-only; only manifest change is test data never installed | closed |

*Status: open · closed · open — below high threshold (non-blocking)*
*Severity: critical > high > medium > low — only open threats at or above workflow.security_block_on count toward threats_open*
*Disposition: mitigate (implementation required) · accept (documented risk) · transfer (third-party)*

---

## Accepted Risks Log

| Risk ID | Threat Ref | Rationale | Accepted By | Date |
|---------|------------|-----------|-------------|------|
| AR-03-01 | T-03-SC | Phase adds no installable dependency; every new script imports only the standard library | Plan-time disposition in 03-01..03-06 threat models | 2026-11-29 |

### Advisories (non-blocking, open)

- T-03-17: series transcript text (series.py:413-415, 561) comes from each clip's cues.json and is not hash-tied to the delivered captions or leak-scanned at series build. An edit to cues.json after delivery would not be caught.
- WR-07 policy: paid POST still retries on HTTP 429 (up to 3). Assumed unbilled; unverified against live billing (no key, OD-1).

---

## Security Audit Trail

| Audit Date | Threats Total | Closed | Open | Run By |
|------------|---------------|--------|------|--------|
| 2026-11-29 | 29 | 28 | 1 (T-03-21) | gsd-security-auditor at 600f7a9 |
| 2026-11-29 | 29 | 29 | 0 | orchestrator re-check after fixes b1f9b52..a4ba897 (473 tests OK, series-player OK, T-03-21 regression test passes) |

---

## Sign-Off

- [x] All threats have a disposition (mitigate / accept / transfer)
- [x] Accepted risks documented in Accepted Risks Log
- [x] `threats_open: 0` confirmed
- [x] `status: verified` set in frontmatter

**Approval:** verified 2026-11-29
