---
phase: 04-screenshot-mode-and-privacy-gate
reviewed: 2026-11-29T00:00:00Z
depth: standard
files_reviewed: 45
files_reviewed_list:
  - .claude-plugin/marketplace.json
  - .claude-plugin/plugin.json
  - CREDITS.md
  - README.md
  - scripts/e2e-live-test.sh
  - scripts/fixture-pipeline-test.sh
  - scripts/shots-pipeline-test.sh
  - skills/brag-plus/SKILL.md
  - skills/brag-plus/assets/composition/scene-shot.skeleton.html
  - skills/brag-plus/assets/tools.json
  - skills/brag-plus/references/compose.md
  - skills/brag-plus/references/formats.md
  - skills/brag-plus/references/planning.md
  - skills/brag-plus/references/privacy-scan.md
  - skills/brag-plus/references/review.md
  - skills/brag-plus/references/screenshots.md
  - skills/brag-plus/references/setup.md
  - skills/brag-plus/scripts/capture_mac.py
  - skills/brag-plus/scripts/capture_web.cjs
  - skills/brag-plus/scripts/cues.py
  - skills/brag-plus/scripts/frame_scan.py
  - skills/brag-plus/scripts/install.sh
  - skills/brag-plus/scripts/manifest.py
  - skills/brag-plus/scripts/ocr.js
  - skills/brag-plus/scripts/preflight.sh
  - skills/brag-plus/scripts/review.py
  - skills/brag-plus/scripts/series.py
  - skills/brag-plus/scripts/shots.py
  - skills/brag-plus/scripts/stages.py
  - skills/brag-plus/scripts/windows.js
  - tests/fixtures/capture-window.js
  - tests/series_fixture.py
  - tests/test_capture_mac.py
  - tests/test_cues.py
  - tests/test_deliver.py
  - tests/test_eleven.py
  - tests/test_frame_scan.py
  - tests/test_manifest.py
  - tests/test_reopen.py
  - tests/test_review.py
  - tests/test_series.py
  - tests/test_setup_scripts.py
  - tests/test_shots.py
  - tests/test_stages.py
  - tests/test_wire_hero.py
findings:
  critical: 2
  warning: 7
  info: 4
  total: 13
  necessity: 0
status: issues_found
---

# Phase 4: Code Review Report

**Reviewed:** 2026-11-29
**Depth:** standard
**Files Reviewed:** 45
**Status:** issues_found

## Summary

I read the source files in full (frame_scan, ocr.js, review, manifest, cues, shots, capture_web, capture_mac, windows.js, install.sh, preflight.sh, stages, tools.json, SKILL.md frontmatter and the privacy and screenshot references). I skimmed the tests and harness scripts for claims that contradict the code. I also ran `ocr.js` and `frame_scan.span_box` against two synthetic images on this machine, with no screen capture, to check the leak-box and OCR behaviour.

What holds up:
- `decide` is the only writer of leak records. It stores an excerpt and a hash, never the text, and it is not in `allowed-tools`.
- The gate cross-checks run.json, review.txt and leaks.json against the encode sha, shape and text hash.
- A scanner error, a missing frame, a stale frame or a non-zero osascript exit all remove `leaks.json` and exit 2 or 3.
- There is no `shell=True` anywhere. Image paths and `.js` arguments go through argv.
- `install.sh` validates registry data, uses `--no-remove` (I confirmed this flag exists in Playwright 1.65.1) and prints grant steps instead of automating them.
- Window titles are only compared in memory.

Two problems break the central promises of this phase: the hit box does not cover the whole match, and an empty OCR result still reads as clean. The SSRF defences have gaps around the loopback case and DNS re-resolution. No necessity findings.

I read the necessity reference but found nothing that qualifies.

## Critical Issues

### CR-01: Leak-hit box is a linear interpolation over the line box and does not cover the whole match

**File:** `skills/brag-plus/scripts/frame_scan.py:226-240` (and `skills/brag-plus/scripts/ocr.js:35-49`)
**Issue:** `span_box` places a match at `x + w*start/length`, which assumes equal-width characters. Real text uses a proportional font, and the error grows with how much narrow or wide text precedes the match. The two-character pad does not absorb it. I reproduced this with Vision on a 24 pt line, `illicit tilt little fill: sk-abcdefghijklmnopqrstuvwx1234`. The real token starts at x=214, but the box starts at x=258. Re-OCR of the crop reads `bcdefghijklmnopqrstuvwx1234`, so the `sk-a` prefix falls outside the box. A path line gave `... for th` after the box, and a token that follows `iiiiiii` and `llll` lost its `ghp` prefix. The unmasked part is the start of an email local part, a name or a token prefix. The same box feeds both the crop shown to the user and `shots.py mask --box`.

The existing test (`tests/test_frame_scan.py:135`) only uses uniform-width text, so it cannot catch this. The harness mask test passes because a half-blurred email no longer matches the regex, not because the box was right.

**Fix:** Vision already returns the exact range box. I confirmed in JXA that this works:
```js
const r = cand.boundingBoxForRangeError({location: i, length: n}, Ref());
const b = r.boundingBox;   // same normalized, bottom-left origin as the line box
```
Have `ocr.js` return, per line, a way to ask for a sub-range, or accept `start,end` pairs as extra argv. Then `frame_scan` converts that to pixels and keeps the existing PAD. Failing that, widen the estimate enough to be safe: pad by a fraction of the line (for example 10 percent of `w` each side) and say in the docs that the box is only a guide. Add a test with a mixed-width fixture line.

### CR-02: An all-empty OCR result reads as a clean scan, so a cold or silently failing Vision call ships unscanned

**File:** `skills/brag-plus/scripts/frame_scan.py:151-184, 352-376` (and `skills/brag-plus/scripts/ocr.js:33-51`)
**Issue:** `run_ocr` only checks exit code, JSON shape and image echo. If Vision returns `lines: []` for every image, `_scan` yields `hits == []`, writes a valid `leaks.json` and `scan` exits 0. Every later check (sha binding, mtimes, frame list) passes. The review flow requires a visible title at frame 0 and the mock-up and screenshot videos always carry text, so zero recognised lines across the whole scan is a failure signature, not a clean result. The only test (`test_a_blank_image_has_no_lines_and_no_hits`) asserts that empty reads as empty, and nothing tests a tripwire.

**Fix:** Fail closed when recognition looks dead. At minimum, raise `ScanError` when the total number of recognised lines over all images is 0. Better, add a canary: require at least one line in the first beat frame (the title), or OCR a known-text probe image at the start of each batch. You can also flag any frame that `blank.json` marks as non-blank (range at or above 10) with zero lines when its neighbours have text, and make the user acknowledge it.
```python
if not any(r["lines"] for r in records):
    raise ScanError("text recognition found no text in any image; nothing is cleared")
```

## Warnings

### WR-01: `shots.py web` vets DNS once, then Chromium re-resolves (DNS rebinding)

**File:** `skills/brag-plus/scripts/shots.py:268-284`, `skills/brag-plus/scripts/capture_web.cjs:62-71, 109-113`
**Issue:** `vet_origin` resolves the host in Python and `hostRefused` resolves it again in the route handler, but Chromium then makes its own lookup. A hostile public page or DNS server can answer public for the vet and 127.0.0.1 or a LAN address for the browser. The screenshot then lands in the video and the model reads it. `fetch_site.py` already solves this with `PinnedConnection`; screenshot mode does not use the same approach.
**Fix:** Pin the vetted address in Chromium for the origin, for example `chromium.launch({args: ["--host-resolver-rules=MAP <host> <ip>, EXCLUDE localhost"]})`. Do the same for each host the route handler vets (a rules list per context). Otherwise, document the residual risk in `screenshots.md`.

### WR-02: A loopback `base_url` gets no subrequest guard, and the origin check runs after the redirect request is sent

**File:** `skills/brag-plus/scripts/capture_web.cjs:107-118`
**Issue:** `context.route` is only installed when the origin is not loopback. A page on `http://127.0.0.1:PORT` can load or redirect to anything, including `http://169.254.169.254/` and LAN hosts. The same-origin check at line 116 runs after `goto` has already issued every redirect hop, so the request has gone out before the capture is refused. The scope is the user's own dev server, so this is lower risk than WR-01. But the doc line "a page that ends on a different origin is refused" suggests more protection than exists.
**Fix:** Install a route for loopback origins too. Allow loopback and the vetted origin, and abort private, link-local and metadata addresses (the same `hostRefused` test with loopback allowed). Alternatively, use `route.request().redirectedFrom()` to abort any hop whose origin differs from `job.origin`.

### WR-03: A mask selector that matches nothing is silent, so the sensitive element stays visible

**File:** `skills/brag-plus/scripts/capture_web.cjs:134`
**Issue:** `page.screenshot({mask: [...]})` quietly ignores a locator with zero matches. A typo or a changed class name in `mask: [".avatar"]` captures an unmasked avatar or customer name with no signal. The docs promise that user masks are painted over.
**Fix:** Before the screenshot, check each user selector with `await page.locator(sel).count()`. Fail (or at least print the selector and a count to stderr that `shots.py` surfaces) when it is 0. Keep the default masks tolerant.

### WR-04: `leaks.json` holds the full matched secret in the project tree, with nothing to keep it out of git

**File:** `skills/brag-plus/scripts/frame_scan.py:401-412`, `skills/brag-plus/scripts/manifest.py:496-535`
**Issue:** The run folder `brag-plus-runs/` sits in the user's project root. `leaks.json` stores each hit's full `text`, and `leaks/<id>.png` and `scan/*.png` hold pixel crops of it. Nothing writes a `.gitignore` or warns. The skill never runs git, but the user may. The run.json promise (excerpt and hash only) is kept, while these sibling files hold the very text it avoids. The scan also prints the full text to stdout, which is by design and needed to show the user.
**Fix:** Have `manifest.py init` write `brag-plus-runs/.gitignore` containing `*`. Consider storing in `leaks.json` only the hash and excerpt, and re-deriving the text from the crop and OCR when the user needs to see it. At least add the warning to `privacy-scan.md`.

### WR-05: `shots.py *` and `capture_mac.py *` are pre-approved, so no consent step covers what gets captured

**File:** `skills/brag-plus/SKILL.md:35-36`
**Issue:** The permission rule matches the command text, and the target (the loopback port in `web.json`, or the app and title in `mac.json`) is in a file the model writes. A prompt-injected or careless run can screenshot any loopback service (admin panels, local DB UIs) or any open app's window (password manager, messages) and then read the PNG into model context. This is the same class of action the skill already keeps behind a second consent (paid ElevenLabs calls, installs, `decide`). `capture_mac.py apps` also lists every running app that has a window.
**Fix:** Drop `shots.py *` and `capture_mac.py *` from the pre-approved list, or narrow them (for example allow `shots.py compose *` and `shots.py mask *` only, and leave `web` and `capture_mac.py shot` to prompt). The first capture then shows the user the target.

### WR-06: Low-confidence OCR lines are ignored, and one misread character defeats a token match

**File:** `skills/brag-plus/scripts/frame_scan.py:358-375`, `skills/brag-plus/scripts/ocr.js:45-49`
**Issue:** `confidence` is recorded but never used. In my test, Vision read `sk-abcdefghijklmnopqrstuvwx1234` in a mixed line as `sk-abcdefghijk/mnop1234567` with confidence 0.30. The `sk-[A-Za-z0-9_-]{16,}` pattern then matches only 12 characters and the token is not a hit. A token wrapped across two lines can also fall below each pattern's length. `privacy-scan.md` correctly says recognition can miss text, but nothing narrows the manual look to the lines the scanner itself distrusted.
**Fix:** Surface low-confidence lines. For example, any line with confidence below 0.5 that contains 12 or more `[A-Za-z0-9+/_-]` characters in a row becomes a `token` hit candidate, or is listed in `leaks.json` as `uncertain` so the review step must look at it. Loosen the `sk-` minimum length slightly so a single substitution still matches.

### WR-07: `scanned.assets` skips real images, and the skip list applies at every depth

**File:** `skills/brag-plus/scripts/frame_scan.py:71-72, 138-148`
**Issue:** `SKIP_DIRS` is checked on every directory level under `assets/`, so a user image kept in `assets/product/vendor/` or `assets/music/` is silently not scanned. `RASTER` also ignores `.webp`, `.gif`, `.svg` and `.avif`, which a hand-authored mock-up scene can load. The frame grid still catches these at 2 fps, but the privacy-scan doc says every image under `assets/` is read at full size, and that is no longer true for these.
**Fix:** Apply `SKIP_DIRS` only to the top level of `assets/` (`base == str(comp / "assets")`). Extend `RASTER` to the formats Chromium renders, and have OCR convert or reject formats `NSBitmapImageRep` cannot read, which already fails closed.

## Info

### IN-01: `shots.py mask` drops record fields it does not know about

**File:** `skills/brag-plus/scripts/shots.py:716-717`, `skills/brag-plus/scripts/capture_mac.py:217`
**Issue:** `record_shot` rebuilds the entry from scratch and adds only `extra`. `mask` passes `masks` and `captured` only, so a macOS shot loses its `window` field the first time it is blurred. Nothing in `scripts/` reads `window`, but the maintainer harness asserts it. The `ffmpeg` call in `mask` also lacks `-nostdin`, unlike every other ffmpeg call in the phase.
**Fix:** Pass `{**{k: v for k, v in record.items() if k not in managed_keys}, "masks": ..., "captured": ...}` and add `-nostdin`.

### IN-02: Gate and decide let a few malformed-file errors escape as tracebacks

**File:** `skills/brag-plus/scripts/frame_scan.py:535-541, 492-497, 467-471`, `skills/brag-plus/scripts/review.py:428-433`
**Issue:** These fail closed (a non-zero exit), but the message is a stack trace instead of a reason. `scanned.get(...)` raises `AttributeError` when `scanned` is not an object. `_run_json_reasons` raises `KeyError` on a hit without `text_sha256`. `decide` does not catch `OSError` from `write_doc`. `review.py main` catches only `FileNotFoundError` and `ValueError`.
**Fix:** Add `AttributeError` and `KeyError` to the except tuples that already list `TypeError`, and catch `OSError` around `write_doc`. Make the gate treat any exception from the scanner module as a refusal reason.

### IN-03: The leak-record rule is enforced by prose, not by anything the gate can check

**File:** `skills/brag-plus/SKILL.md:154`, `skills/brag-plus/scripts/frame_scan.py:484-508`
**Issue:** The gate verifies that run.json records agree with review.txt and leaks.json, but a hand-edited `run.json` or a hand-written `leaks.json` with `hits: []` and the right sha and mtimes is indistinguishable from the real thing. Skills cannot declare deny rules, so the instruction is the only barrier. `e2e-live-test.sh` checks this afterwards for a live run only.
**Fix:** Accept as a known limit and say so in `privacy-scan.md`, or have `scan` and `decide` write a keyed digest (keyed by a per-user secret in the data dir) that the gate verifies.

### IN-04: Hit ids stop at L999, and the apps list shows other apps' names

**File:** `skills/brag-plus/scripts/frame_scan.py:382`, `skills/brag-plus/scripts/manifest.py:144`, `skills/brag-plus/scripts/capture_mac.py:161-165, 195-199`
**Issue:** `f"L{number:02d}"` gives `L1000` from the thousandth hit, and `HIT_RE` rejects it, so `decide` fails and the gate refuses for good. The failure is safe but cannot be resolved. Separately, `capture_mac.py apps` and the exit-5 message print the owner names of all apps with an on-screen window. That is within the stated rule (no titles), but the names go into the transcript.
**Fix:** Cap the scan at 999 hits with a clear message ("too many distinct hits: fix the source"), or widen `HIT_RE`. For the apps list, only print names the user asks about, or filter to names that contain `spec["app"]`.

---

_Reviewed: 2026-11-29_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
