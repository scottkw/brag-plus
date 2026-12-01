---
phase: "04"
slug: "screenshot-mode-and-privacy-gate"
status: verified
# threats_open = count of OPEN threats at or above workflow.security_block_on severity (the blocking gate)
threats_open: 0
asvs_level: 1
block_on: high
created: "2026-11-30"
---

# Phase 04 — Security

> Per-phase security contract: threat register, accepted risks, and audit trail.
> Register from the five PLAN `<threat_model>` blocks (04-01..04-05). The plans reuse the id `T-04-SC` five times; here they are numbered T-04-SC1..SC5 by plan. Evidence is from the gsd-security-auditor run at d4ffb78, updated for the code-review fixes fa12701..7f2012e and 6e96bb8 that strengthened several controls.

---

## Trust Boundaries

| Boundary | Description | Data Crossing |
|----------|-------------|---------------|
| Frames/stills → OCR | Apple Vision via `osascript -l JavaScript ocr.js`, local only | Rendered pixels; recognised text (may contain secrets) |
| Recognised text → local files | `leaks.json`, `review/leaks/` crops, `review/scan/` frames in the run folder | Full matched text and pixels (private; never delivered) |
| Scan → delivery gate | `frame_scan.gate_reasons` via review.py / deliver.py, bound to the encode sha | Hit ids, decisions, text hashes |
| User decision → run.json | `frame_scan.py decide` (not pre-approved: second consent) | Choice, excerpt, text_sha256 |
| Skill → web page | `shots.py web` + `capture_web.cjs` (Playwright 1.65.1, fresh context) | URL, page content, subrequests |
| Skill → macOS window | `capture_mac.py` + `windows.js` + `screencapture -l<id>` | Window pixels; other apps' owner names (titles in memory only) |
| Installer → user machine | `install.sh` playwright / playwright-browser / grant rows | npm packages, browser cache, TCC guidance |

---

## Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation | Status |
|-----------|----------|-----------|----------|-------------|------------|--------|
| T-04-01 | Info disclosure | privacy scan / gate | high | mitigate | Scans review frames, a 2 fps grid and every comp raster (webp/gif/avif added, WR-07); gate refuses without leaks.json bound to the encode and a decision per hit; only `accept` passes; deliver refuses on any gate failure | closed |
| T-04-02 | DoS (fail-open) | frame_scan.py | high | mitigate | leaks.json deleted before scan and on any error (exit 2); OCR/ffmpeg failures raise; gate recomputes coverage; a scan that reads no text anywhere fails closed (CR-02, d6f148d) | closed |
| T-04-03 | Info disclosure | ocr.js / frame_scan.py | high | mitigate | No network code (guard greps 0); Vision VNRecognizeTextRequest only | closed |
| T-04-04 | Tampering | osascript invocation | medium | mitigate | argv list, paths as data `$(path)`, no shell=True | closed |
| T-04-SC1 | Tampering | supply chain (04-01) | low | accept | stdlib-only Python; osascript/Vision ship with macOS | closed |
| T-04-05 | Spoofing / info disclosure | shots.py vet_origin | high | mitigate | http/https only, no userinfo, http loopback-only, https needs every address public; PAGE_PATH keeps the host | closed |
| T-04-06 | Info disclosure | capture_web.cjs | high | mitigate | Fresh context, default + spec masks, a mask that matches nothing now fails (WR-03); stills scanned as comp rasters | closed |
| T-04-07 | Tampering | page redirects / subrequests | medium | mitigate | Cross-origin navigation aborted before it is sent; every subrequest vetted for loopback and public pages (WR-02); DNS pinned for the named https host via host-resolver-rules (WR-01); WebSockets closed except loopback↔loopback; 6to4/Teredo refused; service workers blocked | closed |
| T-04-08 | Tampering | shots.py compose | medium | mitigate | Composition id, scene, ease, colour and rect validation; shots.json entries re-validated on read (name, file inside run's shots/, 7f2012e) | closed |
| T-04-09 | Tampering | shot names | low | accept | SHOT_NAME pattern; record_shot refuses PNGs outside the run | closed |
| T-04-SC2 | Tampering | playwright@1.65.1 | high | mitigate | Blocking owner checkpoint (owner: "Approve"), sha512 re-checked, exact pin, installed outside the repo | closed |
| T-04-10 | Repudiation | leak decisions | high | mitigate | Gate needs a run.json record matching shape/encode/hit/text hash and the review.txt choice; `decide` not pre-approved; no other writer | closed |
| T-04-11 | Info disclosure | run.json / stdout | high | mitigate | run.json holds excerpt + text_sha256 only; scan stdout prints the excerpt only (8ede9c9); harness asserts the planted email is absent from run.json | closed |
| T-04-12 | Tampering | manifest migration | medium | mitigate | Deep-copy migrate, validate without repair, exact-key leaks validation | closed |
| T-04-SC3 | Tampering | supply chain (04-03) | low | accept | stdlib-only Python | closed |
| T-04-13 | Info disclosure | capture_mac.py | high | mitigate | Window-id capture only (`-x -o -l<id>`), owner match, size check (2 pt slack, d4ffb78), blank check; stills scanned | closed |
| T-04-14 | Info disclosure | window titles | medium | mitigate | Only owner names printed; titles compared in memory | closed |
| T-04-15 | Tampering | install.sh | high | mitigate | Version regex, `--ignore-scripts`, `install --only-shell --no-remove chromium`, no `--with-deps`, one confirmation per tool | closed |
| T-04-16 | Elevation | Screen Recording grant | medium | mitigate | `grant` only prints steps and opens Settings; no tccutil/TCC.db | closed |
| T-04-SC4 | Tampering | tools.json Playwright rows | high | mitigate | Reuses the 04-02 checkpoint; pinned version checked by preflight; separate confirmations | closed |
| T-04-17 | Elevation | SKILL.md allowed-tools | high | mitigate | Pre-approved: `shots.py compose|mask` and `frame_scan.py scan` only; captures (`shots.py web`, `capture_mac.py`) prompt with the target named first (WR-05, 3cbd6c1); `decide`, install.sh, wire_hero.py apply not pre-approved | closed |
| T-04-18 | Tampering | e2e-live-test.sh | medium | mitigate | Temp project, loopback server killed by trap, key unset, tree hash before/after, GET-only log, transcript guard against direct edits of leak records; screenshots leg pre-allows only `shots.py web` (6e96bb8 fixes the path match) | closed |
| T-04-19 | Info disclosure | repo / publishing | medium | mitigate | leak-scan clean; no local paths in README/metadata; test runs in mktemp dirs; `brag-plus-runs/.gitignore` (`*`) written at init (WR-04, 29a683b) | closed |
| T-04-SC5 | Tampering | supply chain (04-05) | low | accept | e2e installs nothing; exits 3 when preflight finds a tool missing | closed |

*Status: open · closed · open — below high threshold (non-blocking)*

---

## Accepted Risks Log

| Risk ID | Threat Ref | Rationale | Accepted By | Date |
|---------|------------|-----------|-------------|------|
| AR-04-01 | T-04-SC1 | frame_scan.py/ocr.js import only the standard library; osascript and Vision ship with macOS | Plan-time disposition (04-01) | 2026-11-30 |
| AR-04-02 | T-04-09 | Shot names are pattern-checked and PNGs outside the run are refused | Plan-time disposition (04-02) | 2026-11-30 |
| AR-04-03 | T-04-SC3 | manifest/frame_scan/stages/series import only the standard library | Plan-time disposition (04-03) | 2026-11-30 |
| AR-04-04 | T-04-SC5 | The e2e harness installs nothing | Plan-time disposition (04-05) | 2026-11-30 |

### Residual risks (documented, non-blocking)

- **leaks.json provenance:** the gate binds leaks.json to the encode, frame list and raster hashes, but a hand-written clean leaks.json would pass. Controls are the SKILL.md "never Edit or Write" rule, the Write-tool prompt and the e2e transcript guard. Decisions in run.json have a second-consent command; the scan output does not.
- **OCR coverage:** text on screen under 0.5 s (2 fps grid), tiny or low-contrast text can be missed; low-confidence lines get a relaxed token check (WR-06, false-positive rate on real footage unmeasured). The human frame review (`leaks: ok`) is the backstop.
- **DNS:** only the named https host is pinned; other hosts a page loads from (e.g. a CDN) are vetted at lookup but not pinned (rebinding window).
- **Live macOS capture** last passed twice on 2026-11-29; re-check pending while the owner's display is asleep.

---

## Security Audit Trail

| Audit Date | Threats Total | Closed | Open | Run By |
|------------|---------------|--------|------|--------|
| 2026-11-30 | 24 | 24 | 0 | gsd-security-auditor at d4ffb78 (verdict SECURED) |
| 2026-11-30 | 24 | 24 | 0 | orchestrator after review fixes fa12701..7f2012e, 6e96bb8: 640 tests (1 live-capture error, display asleep), fixture/shots pipelines OK, e2e screenshots OK |

---

## Sign-Off

- [x] All threats have a disposition (mitigate / accept / transfer)
- [x] Accepted risks documented in Accepted Risks Log
- [x] `threats_open: 0` confirmed
- [x] `status: verified` set in frontmatter

**Approval:** verified 2026-11-30
