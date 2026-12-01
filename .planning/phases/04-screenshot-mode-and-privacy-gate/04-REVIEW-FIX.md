---
phase: 04-screenshot-mode-and-privacy-gate
fixed_at: 2026-11-29T23:00:00Z
review_path: .planning/phases/04-screenshot-mode-and-privacy-gate/04-REVIEW.md
iteration: 1
findings_in_scope: 9
fixed: 9
skipped: 0
status: all_fixed
---

# Phase 4: Code Review Fix Report

**Fixed at:** 2026-11-29
**Source review:** `.planning/phases/04-screenshot-mode-and-privacy-gate/04-REVIEW.md`
**Iteration:** 1
**Scope:** CR-01, CR-02, WR-01..WR-07 (Info findings IN-01..IN-04 out of scope), plus three security-auditor items.
**Worked in:** the main checkout on `main` (no worktree, as instructed). Nothing was pushed. Each fix has its own commit, with two exceptions noted below.

## Fixed Issues

### CR-01: Leak-hit box did not cover the whole match
**Files modified:** `skills/brag-plus/scripts/ocr.js`, `skills/brag-plus/scripts/frame_scan.py`, `tests/test_frame_scan.py`, `tests/fixtures/draw-text.js` (new)
**Commit:** fa12701 (plus 4f4193d, a follow-up so leak-scan passes on the test text)
**Applied fix:** `ocr.js` now returns, per line, `words: [{text, box}]` with the box Vision gives for each whitespace-separated range (`VNRecognizedText.boundingBoxForRange`). `frame_scan.match_box` boxes a match as the union of the words it touches, plus PAD (12 px), clamped. When a word box is missing or empty, or the line has no `words`, it widens to the whole line's box. The proportional `span_box` estimate and `PAD_CHARS` are deleted, not kept as a fallback: the estimate was the bug, and the whole-line box is the safe fallback.
**Finding:** Vision's range boxes are word-granular. A one-character range returns the whole word's box. A match is therefore always covered to the word edges, which is conservative.
**Tests:**
- Deterministic box-math unit tests (`MatchBoxTests`, no OCR).
- A real-Vision test (`test_the_hit_box_holds_the_whole_match_in_a_proportional_font`). It draws `illicit tilt little fill: sk-abcdefghijklmnopqrstuvwx1234` and an `iiiiiii llll ghp_...` line with a new helper, `tests/fixtures/draw-text.js`. The helper draws offscreen, so it needs no display. The test re-OCRs the box's crop and asserts the full token is present. It skips with a reason if Vision reads no text.
- I checked the old `span_box` on the same image: it started the box at x=282, but the word starts at x=235 (x=223 with pad), so the old code would fail this test.
- The review's own repro line OCRs `little` as `ittle`, which is fine.
**Status:** fixed: requires human verification (box geometry, logic bug class). The real pipeline test (`shots-pipeline-test.sh`) still masks a planted email at the new box and then passes the gate.

### CR-02: An all-empty OCR result read as a clean scan
**Files modified:** `skills/brag-plus/scripts/frame_scan.py`, `skills/brag-plus/references/privacy-scan.md`, `tests/test_frame_scan.py`
**Commit:** d6f148d
**Applied fix:** `_scan` raises `ScanError("text recognition found no text in any image")` when no recorded image has any line. `scan` exits 2 and leaves no `leaks.json`. The rule is "at least one recognized line across the whole scan set". It does not require text on any particular frame, so sparse frames are unaffected. Every brag-plus video has a title or captions.
**Tests:** new `test_a_scan_that_reads_no_text_anywhere_fails_closed`. The test scan helper now gives the title frame a default line, because an empty fake used to count as clean.
**Status:** fixed: requires human verification (a fail-closed threshold).

### WR-01: DNS rebinding between the vet and Chromium's own lookup
**Files modified:** `skills/brag-plus/scripts/shots.py`, `skills/brag-plus/scripts/capture_web.cjs`, `skills/brag-plus/references/screenshots.md`, `tests/test_shots.py`
**Commit:** ab93ada (shared with WR-02 and WR-03, see note)
**Applied fix, chosen approach: pin.** `shots.vet_target` returns the vetted address (IPv4 preferred) for a named `https` host. `web` puts it in the job as `pin_address`. `capture_web.cjs` launches Chromium with `--host-resolver-rules=MAP <host> <ip>`, with IPv6 in brackets. I confirmed the flag in a real Chromium: `pinned.test` resolved to 127.0.0.1. Loopback and IP-literal origins are not pinned.
**Residual, accepted and documented in `screenshots.md`:** other hosts a page loads from (CDNs) are vetted by a separate lookup and are not pinned. Pinning them would need a resolver rule per host, but the hosts are not known at launch. Chromium's resolver cannot be updated after launch, and blocking all other DNS would break pages that use a CDN.

### WR-02: A loopback `base_url` had no subrequest guard
**Files modified:** `skills/brag-plus/scripts/capture_web.cjs`, `skills/brag-plus/references/screenshots.md`, `tests/test_shots.py`
**Commit:** ab93ada
**Applied fix:** the route guard is now installed for every origin. `requestRefused` allows loopback hosts only when the page itself is on loopback. It aborts private, link-local and metadata addresses for everyone. A main-frame navigation or redirect to an origin other than `job.origin` is aborted in the route handler, before the request is sent, so the late `page.url()` check is no longer the only defence. A real-browser check showed a loopback page redirecting to `169.254.169.254` ended with exit 1 and no PNG.
**Behaviour change:** a loopback dev page that loads a CDN resource offline now has that request aborted (lookup failure refuses), where before it was unguarded.

### WR-03: A mask selector matching nothing was silent
**Files modified:** `skills/brag-plus/scripts/capture_web.cjs`, `tests/test_shots.py`
**Commit:** ab93ada
**Applied fix:** `unmatched(page, job.mask)` counts each user selector before the screenshot. The capture fails (exit 1, selectors named) if any matches nothing, and `shots.py` surfaces the message. The default masks stay tolerant. Real-browser check: `.avtar` failed with no PNG, `.avatar` passed.

### WR-04: `leaks.json` and crops sit in the project tree with nothing keeping them out of git
**Files modified:** `skills/brag-plus/scripts/manifest.py`, `SKILL.md`, `references/privacy-scan.md`, `tests/test_manifest.py`
**Commit:** 29a683b
**Applied fix:** `manifest.py init` writes `brag-plus-runs/.gitignore` containing `*` when it creates or finds the runs folder without one. It never overwrites an existing `.gitignore`, so a user's edit survives later inits. SKILL.md and privacy-scan.md say so, and say to copy a deliverable out of `deliver/` to commit it. I did not move the text out of `leaks.json`.

### WR-05: `shots.py *` and `capture_mac.py *` were pre-approved
**Files modified:** `skills/brag-plus/SKILL.md`, `skills/brag-plus/references/screenshots.md`, `scripts/e2e-live-test.sh`, `tests/test_shots.py`
**Commit:** 3cbd6c1
**Choice recorded:** the smallest change that needs consent. `allowed-tools` now holds only `shots.py compose *` and `shots.py mask *`, which read files already in the run. `shots.py web` and every `capture_mac.py` command (`apps`, `shot`) prompt. SKILL.md has a new rule: tell the user which port or app you are about to capture before the prompt. The prompt shows only the command, not the target in the JSON. `screenshots.md` repeats this at both capture steps. `e2e-live-test.sh` passes `--allowedTools` for `shots.py web` in its screenshots leg only (the prompt names the loopback address, which stands in for the user's consent); it runs headless, where a prompt would be a denial. That harness needs a logged-in claude and spends money, so I only syntax-checked it (`bash -n`, plus a bash 3.2 empty-array check).
**Test:** `CaptureConsentTests` parses the frontmatter and asserts exactly those two `shots.py` rules and no `capture_mac.py` rule.

### WR-06: Low-confidence OCR lines were ignored
**Files modified:** `skills/brag-plus/scripts/frame_scan.py`, `references/privacy-scan.md`, `tests/test_frame_scan.py`
**Commit:** ee817a2
**Threshold recorded:** a line with `confidence < 0.5` (`LOW_CONFIDENCE`) also gets a relaxed token check (`relaxed_tokens`). Within the line, a run of 12 or more `[A-Za-z0-9+/_-]` characters that no exact match covers becomes a `token` hit if it starts like a known token (`sk-`, `ghp_`, `gho_`, `ghs_`, `ghu_`, `github_pat_`, `xox?-`, `AKIA`, `eyJ`) or contains both a letter and a digit. Plain words and plain numbers are not flagged, which limits false positives. Such a place carries `"low_confidence": true` in `leaks.json`. I did not loosen the exact `sk-` pattern in `cues.py`, because that also drives narration checks. Not tested against real video footage, so the false-positive rate on low-confidence lines is unmeasured.
**Tests:** a misread `sk-abcdefghijk/mnop1234567` is a hit at confidence 0.3, not at 1.0. Plain text at 0.3 is not a hit.
**Status:** fixed: requires human verification (heuristic).

### WR-07: `scanned.assets` skipped real images, and the skip list applied at every depth
**Files modified:** `skills/brag-plus/scripts/frame_scan.py`, `references/privacy-scan.md`, `tests/test_frame_scan.py`
**Commit:** b771d88
**Applied fix:** `SKIP_DIRS` applies only to the top level of `assets/`. `RASTER` adds `.webp`, `.gif` and `.avif`. SVG is left out on purpose: it is vector, the frames show it, and Vision cannot read it, so including it would fail every scan that has a logo. Unreadable formats still fail closed in `ocr.js`.

## Security-auditor items

1. **WebSocket and IPv6 shortcut: done** (commit ab93ada).
   - `context.routeWebSocket` is installed for every origin. It connects a WebSocket only from a loopback page to a loopback host, and closes every other one with code 1008. For a public page, WebSockets are always closed, not vetted. A vetted `connectToServer` would make Node resolve the name again, which reopens the rebinding window.
   - `ipv6Refused` now refuses 6to4 (`2002::/16`) and Teredo (`2001::/32`), as well as `2001:db8::/32`.
   - Tests run through node. The WebSocket handler and mask check are unit-tested with fakes. I did not drive a live page that opens a WebSocket.
2. **`load_index` re-validation: done** (commit 7f2012e). Each entry needs `name` matching `SHOT_NAME`, `file == "shots/<name>.png"`, and a file that resolves directly inside the run's `shots/` folder (so a symlink out is refused). The failure is exit 2. Test: a hand-edited index (path, traversal, absolute path, quote-injecting name, symlink) makes `compose` exit 2.
3. **Excerpt only on stdout: done** (commit 8ede9c9). `scan` prints `op…om (15 chars)` style excerpts. The full text stays in `leaks.json` and the crops. `privacy-scan.md`, `review.md` and SKILL.md now say to show the crop and read the text only when the user needs it to decide. Test: stdout never contains the email.

## Notes on commits

- WR-01, WR-02 and WR-03 are one commit (ab93ada) with the auditor's WebSocket and IPv6 item. They all rewrite `capture_web.cjs` and share its test class, so I did not split them.
- 4f4193d is a small follow-up, not a finding: `leak-scan.sh` rejected a made-up email address at a short domain in my new unit test.

## Verification

Run in the main checkout (not a worktree), `venv/` on this host.

| Gate | Result |
|------|--------|
| `ruff check --select E,F,W,I,B,UP,ANN --target-version py310 skills/brag-plus/scripts tests` | pass |
| `ruff format --check skills/brag-plus/scripts tests` | pass (53 files) |
| `mypy --strict skills/brag-plus/scripts/*.py tests/*.py` | pass (48 files) |
| `python -I -m unittest discover -s tests` | 640 tests, 1 error (see below) |
| `bash scripts/leak-scan.sh` | clean |
| `bash scripts/fixture-pipeline-test.sh` | OK |
| `bash scripts/shots-pipeline-test.sh` (no `--mac`) | OK: real browser capture, planted email flagged, blurred at the new box, delivered |

The one unittest error is `test_capture_mac.Live.test_fixture_window_is_captured_and_read_by_vision`: `screencapture failed: could not create image from window`. This is the display-asleep failure the task described, not caused by these changes. It is the live capture test, and it fails in the same way when the display is asleep. The live macOS leg of the harness was not run.
Live Apple Vision did work in this session (offscreen recognition), so the real-Vision tests ran and did not skip.

## Not done / not checked

- IN-01..IN-04 were out of scope (`fix_scope: critical_warning`) and are untouched. The new `load_index` check and the excerpt-only stdout partly overlap the spirit of IN-02 and IN-03 but do not resolve them.
- No live ElevenLabs call was made.
- The headless live e2e harness (`e2e-live-test.sh`) was not run. Its new `--allowedTools` pattern assumes the skill path in the pre-approval expands to `$SKILL/scripts/...`. If a denial shows up, check that pattern first.

---

_Fixed: 2026-11-29_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 1_
