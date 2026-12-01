# Phase 4: Screenshot mode and privacy gate - Pattern Map

**Mapped:** 2026-11-29
**Files analyzed:** 12 (new or modified)
**Analogs found:** 11 / 12
**Source:** 04-CONTEXT.md, Phase 3 code. No RESEARCH.md. All analog paths verified tracked (they live under `skills/brag-plus/`, `scripts/`, `tests/`, none under a gitignored mirror).

## Installed-tool survey (this host; every install still needs user confirmation)

| Need | Status here | Note |
|------|-------------|------|
| Playwright browsers | `~/Library/Caches/ms-playwright` has chromium-1208/1234/1255, chromium_headless_shell-*, firefox, webkit | Cached browsers exist, but the cache is NOT a guarantee on a user's machine. |
| Playwright npm package | NOT in `${CLAUDE_PLUGIN_DATA}/hf/node_modules` (only hyperframes, puppeteer-core 25.19.0 via hyperframes) | Needs `pnpm add playwright@1.65.1 --ignore-scripts` into a dir under plugin data (new tools.json entry, e.g. `playwright`, method like the `hyperframes` branch in install.sh lines 114-122). Browser download (`playwright install chromium`) is a SEPARATE confirm-gated entry; must match 1.65.1's expected revision (cached 1255 may or may not match, check at implementation, otherwise a download of roughly 150+ MB). |
| Node, pnpm | present (`/opt/homebrew/bin/node`, `~/Library/pnpm/pnpm`) | Already in tools.json. |
| `screencapture` | built in (macOS 27.2.1) | Verify `-l <windowid> -o -x` on this OS at implementation. Window id lookup needs a way to list windows: swift one-liner (`/usr/bin/swiftc` present, CGWindowListCopyWindowInfo) or `osascript`; Screen Recording grant must be guided (cannot be automated). |
| OCR | `tesseract 5.5.5` present at `/opt/homebrew/bin/tesseract`, langs: `eng`, `osd` | NOT in tools.json today. For other users it would be a new brew entry: `formula: tesseract` (about 40 MB plus deps, leptonica etc.; `eng` traineddata is bundled by the formula). Pattern: copy the `webp`/`whisper-cpp` brew entries in `skills/brag-plus/assets/tools.json`. |
| OCR alternative, zero install | macOS Vision framework (`VNRecognizeTextRequest`) via `swiftc` (present with Xcode CLT, which VM mode needs anyway) | Needs a tiny Swift helper compiled on the user's machine; no brew download but requires CLT. Recommendation: tesseract (simpler, `tesseract img - --psm 11 tsv` gives word boxes for masks); Vision is the no-download fallback. Either way add a tools.json entry so the installer asks. |
| ffmpeg, cwebp, jq | present | Frame extraction already done by `review.py frames`. |

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match |
|-------------------|------|-----------|----------------|-------|
| `skills/brag-plus/scripts/capture_web.mjs` (Playwright helper; or `.py` driver invoking node) | utility | file-I/O + request-response | `skills/brag-plus/scripts/fetch_site.py` (untrusted URL handling, exit codes) | role-match |
| `skills/brag-plus/scripts/capture_window.py` (macOS screencapture wrapper) | utility | file-I/O | `skills/brag-plus/scripts/encode.py` (subprocess wrapping, atomic writes) | partial |
| `skills/brag-plus/scripts/frame_scan.py` (OCR leak scan of frames) | utility/gate | batch transform | `skills/brag-plus/scripts/review.py` `frames()` + `cues.py leaks()` | exact (compose both) |
| `skills/brag-plus/scripts/cues.py` (modify: expose/extend `leaks`, add token patterns) | utility | transform | itself, lines 110-124 | exact |
| `skills/brag-plus/scripts/review.py` (modify: leak-scan results into gate, checklist) | gate | batch | itself `gate_reasons` 305-362, `unacknowledged_blanks` 365-383 | exact |
| `skills/brag-plus/scripts/deliver.py` (modify: refuse unresolved leak hits) | gate | request-response | itself `shipped_problems` 109-141 | exact |
| `skills/brag-plus/scripts/manifest.py` + `stages.py` (modify: record leak decisions) | model/validator | CRUD | `validate_wiring` 301-310, `validate_stage` 313-343 | exact |
| `skills/brag-plus/scripts/scaffold.py` (modify: screenshot scene host) | generator | transform | `scaffold.py` line ~156 leak check + `assets/composition/index.skeleton.html` | role-match |
| `skills/brag-plus/assets/composition/scene-shot.skeleton.html` (pan/zoom template) | template | transform | `assets/composition/index.skeleton.html`; `tests/fixtures/tidy-run/comp/compositions/scene-s1.html` | role-match |
| `skills/brag-plus/references/screenshots.md` | doc | n/a | `skills/brag-plus/references/compose.md`, `references/review.md` | exact |
| `skills/brag-plus/assets/tools.json` (+ `scripts/install.sh` branch) | config | batch | `webp` and `hyperframes` entries; install.sh 114-122 | exact |
| `tests/test_frame_scan.py`, `tests/test_capture_*.py` | test | n/a | `tests/test_review.py`, `tests/test_fetch_site.py`, `tests/test_leak_scan.py` | exact |

## Pattern Assignments

### `skills/brag-plus/scripts/frame_scan.py` (gate, batch transform)

**Analog A:** `review.py` for frame extraction and the stage/path conventions; **Analog B:** `cues.py leaks()`.

**Script conventions** (every script): module docstring ending with exit codes, stdlib only, `abs_dir` argparse type, `write_json` atomic via tempfile, `shapes.paths(run, shape)` for per-shape dirs, loaded by other scripts via `importlib.util.spec_from_file_location` (not imported; run under `python -I`).

**Frame extraction** (review.py 179-215): decode exact frame of the final encode, half a frame early:
```python
seek = max(0.0, (index - 0.5) / FPS)
subprocess.run(
    [
        *FFMPEG,
        "-i",
        str(video),
        "-ss",
        f"{seek:.4f}",
        "-frames:v",
        "1",
        str(frame_dir / name),
    ],
    check=True,
)
```
Reuse `review.frame_indices(timing, poster_at, duration)` and `frame_name`; the review frames already sit in `folders["review"]/frames/*.png`. Scan these PLUS (important gap) denser frames: review samples only cue/scene boundaries, so a leak between samples is missed. Pan/zoom holds text on screen for seconds, so scan at least at each scene midpoint and every ~1-2 s (add a scan-specific extraction, e.g. `fps=1` to a scratch dir). Also scan the source stills (screenshots at 2x) directly: far better OCR accuracy than 1080p video frames.

**Leak patterns to reuse** (cues.py 110-124, names each class; text normalized NFKC first):
```python
def leaks(text: str) -> list[str]:
    text = normalize(text)
    found = []
    if URL.search(text):
        found.append("a URL")
    if EMAIL.search(text):
        found.append("an email address")
    if DOMAIN.search(text):
        found.append("a domain name")
    if IPV4.search(text):
        found.append("an IP address")
    if HOST_PORT.search(text) or LOCALHOST.search(text):
        found.append("a host name or port")
    return found
```
Extend (new function, keep `leaks` behavior unchanged because cues/deliver/scaffold depend on it): token shapes (reuse `sk_[0-9a-f]{32,}` from `scripts/leak-patterns.txt`; add `ghp_`, `AKIA`, `Bearer `, JWT `eyJ...`, long hex/base64 runs) and home paths (`/Users/<name>` from leak-patterns.txt). Per-match output must carry the matched substring plus the OCR word box (tesseract `--psm 11 ... tsv`) so the human is shown the text and the region, and so blur boxes can be generated.
NOTE: OCR garbles; expect false positives/negatives. DOMAIN on OCR text will hit ordinary product text (e.g. "Node.js"); the allowlist idea from `scripts/leak-allow.txt` (per-match allow, applied with -o semantics, never per line) is the model: apply allow-list per match.

**Fail-closed pattern** (scripts/leak-scan.sh lines 26-36): exit 2 when the scanner itself fails (tesseract missing, bad pattern), never report clean on an error:
```bash
[ "$rc" -le 1 ] || { echo "leak-scan: invalid pattern in $pf" >&2; exit 2; }
```
Exit codes suggested: 0 clean (or every hit decided), 1 undecided hits, 2 scanner failure, 3 missing input (matches review.py main's FileNotFoundError -> 3).

**Output artifact:** `<review dir>/leaks.json` shaped like `blank.json` (`{"frames": {name: {...}}}`), written atomically, so `review.py` can bind to it the way `unacknowledged_blanks` binds to `blank.json`.

---

### `skills/brag-plus/scripts/review.py` (modify)

**Analog:** itself. Add the leak scan to the existing checklist; currently `CHECKLIST = ("dialogs: ok", "leaks: ok", "blank: ok", "story: ok")` (line 47) and `KEYS` (49-59). The `leaks: ok` line is a human attestation today (references/review.md line 32 says automated scan is DELIV-07 for this phase).

**Per-hit decision lines, copy the `blank_ack` mechanism** (review.py 365-383):
```python
def unacknowledged_blanks(review_dir, acked, review):
    frames = json.loads((review_dir / "blank.json").read_text(encoding="utf-8"))[
        "frames"
    ]
    flagged = sorted(n for n, v in frames.items() if v["blank"])
    if review.stat().st_mtime_ns <= (review_dir / "blank.json").stat().st_mtime_ns:
        return ["review.txt is not newer than blank.json"]
    return [
        f"blank frame not acknowledged: {n} (...)" for n in flagged if n not in acked
    ]
```
Add KEYS `leak_decision` (format e.g. `leak_decision: <frame> <hit-id> mask|recapture|accept`) and a `unresolved_leaks(review_dir, decisions, review)` doing the same mtime + per-hit check against `leaks.json`. Gate rule: any hit lacking a decision = reasons entry (exit 1). `mask` and `recapture` decisions require a NEW encode (the encode sha binding `encode_sha256` + "review.txt newer than encode" already forces re-review); only `accept` may stand on the current encode. The scan must re-run on the new encode (bound by sha like blank.json via `bound_reasons`, lines 264-302; read that function to add `leaks.json` to the sha binding).
Never auto-continue (CONTEXT): the orchestrating SKILL step shows each flagged frame image plus matched text and asks via AskUserQuestion; the model writes the decision lines. Document in references/review.md.

**Must apply to mock-ups too:** run the scan unconditionally in `frames()` regardless of `visual_mode`.

---

### `skills/brag-plus/scripts/deliver.py` (modify)

**Analog:** `shipped_problems` (109-141). Add a check next to `caption_leaks`:
```python
if leaks := caption_leaks(skill, vtt):
    problems.append(f"captions.vtt holds {', '.join(leaks)}")
```
Add: `leaks.json` exists, sha-bound to this encode, and every hit has a recorded decision (call the same function review.py uses; load via the `importlib.util` loader pattern at deliver.py 94-107 and 41-52 `load_shapes`). Deliver must fail closed if leaks.json is missing.

---

### `skills/brag-plus/scripts/manifest.py` / `stages.py` (modify)

**Analog:** `validate_stage` (313-343) uses `_exact_keys` with a fixed key tuple, so adding any field is a SCHEMA change: bump `SCHEMA_VERSION = 2` and add a `migrate` step (see `_migrate_interview`/`migrate` 391-424) or put decisions in `stage.artifacts`/`inputs`. Least-invasive option: record the leak decision file `review/leaks.json` (with decisions merged in) as an artifact of the `review` stage via `artifact_record` (528-540); `inputs` are `str:str` only. If a first-class record is wanted, copy `validate_wiring` (301-310) and add a TOP_KEYS entry (`leaks`) with `_exact_keys`, `_sha`, array-of-objects checks, plus the migrate default. `VISUAL_MODES = ("mockup","screenshots","vm")` already includes screenshots; no change.
`stages.py`: `STAGE_VERSION` dict (line 57) bumping `review`'s version invalidates old runs correctly; dependencies are in the table near line 50.

---

### `skills/brag-plus/scripts/capture_web.*` (utility, file-I/O)

**Analog:** `fetch_site.py` for untrusted-URL discipline and exit-code contract (docstring lines 1-24): https only, no userinfo, vet resolved addresses (reuse its vetting rather than rewrite; load via importlib), exit codes 0/1/2/3/4 style, `shortcut:` comments for knowingly cut corners. A local dev server (http://localhost) is a legitimate screenshot target here, unlike fetch_site, so allow loopback explicitly and only for URLs the user confirmed.
Playwright specifics from CLAUDE.md Technology Stack (no in-repo analog): Node package 1.65.1 invoked by path from plugin data; `browser.newContext({deviceScaleFactor: 2, viewport})` fresh, no storage state; `page.screenshot({ scale: 'device', animations: 'disabled', mask: [locators], type: 'png' })`; fixture/demo data only; mask known-sensitive selectors. Output PNG to `<run>/shots/<scene>.png`; record viewport and dsf in a sidecar JSON so the composition can compute pan/zoom bounds.
Invoke pattern: copy `skills/brag-plus/scripts/hf.sh` (resolves the pinned binary under `${CLAUDE_PLUGIN_DATA}`, since the script env lacks `CLAUDE_PLUGIN_ROOT`); read it before writing the wrapper.

### `skills/brag-plus/scripts/capture_window.py` (utility, file-I/O)

No close analog. Closest: `encode.py` subprocess+verify shape. Run `screencapture -x -o -l <windowid> out.png` (verify flags on macOS 27.2 now; `-o` no shadow, `-x` silent); find the window id with a tiny swift/osascript lookup; check output is non-empty PNG with ffprobe dimensions; map Screen Recording denial (blank or tiny image) to a guided-grant message with its own exit code. Reuse the VM-phase philosophy: grant belongs to the parent terminal for `screencapture` (document in references).

---

### `assets/composition/scene-shot.skeleton.html` (template, transform)

**Analog:** `assets/composition/index.skeleton.html` (string.Template slots, `$name` filled by scaffold.py, a missing slot crashes) and existing scene files `tests/fixtures/tidy-run/comp/compositions/scene-s1.html` (read before writing; they show the sub-composition and timeline registration convention). Root timeline registration to copy:
```html
<script>
  window.__timelines = window.__timelines || {};
  window.__timelines["main"] = gsap.timeline({ paused: true });
</script>
```
Per CONTEXT: `<div class="pan">` wrapper gets `gsap.fromTo(wrap, {scale, x, y}, {scale, x, y, duration, ease})` where start/end derive from the cue start/end in timing.json; the `<img>` itself is never transformed. Source captured at 2x so zoom up to ~2x stays sharp at 1920x1080. Per-shape (16:9/9:16/1:1) regions chosen per shape (references/formats.md line 83 already states this rule). GSAP is vendored at `assets/vendor/gsap.min.js`.
Guards to satisfy: `shape_guard.py comp_gate` (HTMLParser-based, lines 86-180) checks composition shape/size/asset hashes; confirm screenshot assets are accepted (assets are hashed; `composed_assets` in deliver.py 144 enumerates them for credits). Also `scaffold.py` line ~156 refuses visible text with URL/domain/email (that covers HTML text only, not pixels in the PNG, which is exactly what frame_scan fills).
Narration-lands-on-screen: reuse the cue-to-visual rule (references/storyboard.md line 39) and `timing.json` per-cue timings; each screenshot scene's pan starts at cue start.

---

### `skills/brag-plus/scripts/scaffold.py` (modify)

Analog: itself (377 lines; read the scene-host builder and the leak check ~156 before editing). Add `visual_mode == "screenshots"` branch emitting scene hosts from the new skeleton. Copy images into the run's composition `assets/` and record sha256 (as vendor/gsap is recorded).

---

### `references/screenshots.md` (doc)

Analog: `references/compose.md` (sections "Mock-up from the project's code", inputs list at line 8). Structure: Inputs, Capture (web / macOS), Masks, Composition (pan/zoom rule), Privacy scan flow. Also update: `SKILL.md` description line 3 and lines 69-78 ("Not yet: screenshot and VM visuals"), `references/planning.md` lines 15 and 55 (screenshots no longer fall back to mock-up), `references/review.md` line 32 (replace "planned for the screenshot-mode phase" text with the scan flow), `references/tones.md` Mode fit lines already describe screenshots.

---

### `assets/tools.json` + `scripts/install.sh` (config)

Analog entries (tools.json): brew entry shape
```json
{"id": "webp", "label": "cwebp (libwebp)", "needed_for": ["all"], "requires": ["homebrew"],
 "size_label": "about 5 MB", "size_bytes": null, "method": "brew", "formula": "webp"}
```
Add `tesseract` (brew, `needed_for` ["all"] because the scan covers every mode, or a new "scan" tag if mock-ups should not force it; owner says every visual mode is scanned so use all), `playwright` (copy `hyperframes` entry; `needed_for` ["screenshots"], `requires` node, pnpm; version "1.65.1"), `playwright-chromium` (method new or `command`; confirm-gated download, skip when a matching cached revision exists). install.sh `hyperframes)` branch (lines 114-122) is the template: version regex guard, handwritten package.json, `pnpm --dir "$DATA/<dir>" add "pkg@$version" --ignore-scripts`. NOTE `--ignore-scripts` means Playwright's browser download won't run implicitly: good, keeps it a separate confirmed step. `preflight.sh` and `tests/test_setup_scripts.py` enumerate tools; update both. `needed_for` filtering is how a "mock-up with Kokoro" list differs from a screenshots list (see SKILL.md step 2).

---

### Tests

**Analog:** `tests/test_review.py` (load module by `spec_from_file_location`, synthetic media via ffmpeg lavfi `drawbox`, `unittest`, tempdirs); `tests/test_fetch_site.py` for URL/exit-code cases; `tests/test_leak_scan.py` for pattern-file fail-closed cases. Frame-scan test: synthesize a PNG with ffmpeg `drawtext` (check fonts available; fall back to PIL-free approach) containing a made-up email address, expect hit; clean frame, expect none; tesseract absent (patch PATH) expect exit 2. Gate tests: leaks.json with undecided hit -> review gate reasons; with `leak_decision` line -> passes. Skip OCR tests when tesseract is absent (`unittest.skipUnless(shutil.which("tesseract"))`), but keep the fail-closed test unskipped. Playwright capture test: serve `tests/fixtures/sites/static/index.html` via `python -m http.server` on loopback; skip if node package absent. Also `scripts/fixture-pipeline-test.sh` is the end-to-end driver to extend with a screenshots fixture.

## Shared Patterns

### Atomic JSON write
**Source:** `review.py` 85-91 / `cues.py` 61-67 (`write_json` via tempfile + os.replace). Apply to leaks.json, shot sidecars.

### Absolute-path args and no `CLAUDE_PLUGIN_ROOT` in env
**Source:** `abs_dir` in every script; `hf.sh`. Apply to all new scripts: SKILL.md passes resolved paths.

### Sibling script loading
**Source:** `deliver.py` 41-52 (`load_shapes`) and 94-107. Scripts load siblings with `importlib.util.spec_from_file_location` because they run under `python -I`; never `import cues`.

### Binding to the exact encode
**Source:** `review.py bound_reasons` (264-302) and `encode_sha256` line in review.txt. Any leak artifact must record the sha of the web.mp4 it scanned, so editing the video invalidates earlier decisions.

### Fail closed, never silent pass
**Source:** `scripts/leak-scan.sh` 26-36. CLAUDE.md: "Silent Fallbacks: let it crash". No `or {}` on OCR results; an OCR error is exit 2, not "no leaks".

## No Analog Found

| File | Role | Reason |
|------|------|--------|
| OCR invocation (tesseract TSV parse, word boxes) | utility | No OCR code exists; use tesseract CLI `tesseract <png> stdout --psm 11 tsv` (confidence column to filter noise). |
| Blur/mask applied to a region at re-encode | transform | Nothing blurs video yet. Simplest: for still-image scenes apply the mask to the source PNG (ffmpeg `drawbox` fill or `boxblur` on a `crop`/`overlay`) before composition and re-render; Playwright `mask` option handles web captures at source. |
| Playwright Node script | utility | No Node scripts in `skills/brag-plus/scripts/`; follow CLAUDE.md's Playwright settings. |

## Open items for planner
- Whether tesseract goes in tools.json as an `all` tool (forces an install for mock-up users) versus Vision-via-swiftc. Recommendation: tesseract, `needed_for: all`, with the install prompt stating size; fail closed (cannot deliver) if declined, or require an explicit logged human-only attestation path (decision for the owner).
- Frame sampling density for the scan (review frames alone are too sparse).
- Manifest schema bump versus artifact-only recording of decisions.
- Playwright browser revision for 1.65.1 versus cached chromium-1255 (check at implementation).

## Metadata

**Analog search scope:** `skills/brag-plus/{scripts,assets,references}`, `scripts/`, `tests/`, plugin data dir `hf/`.
**Files read in whole or part:** leak-scan.sh, leak-patterns.txt, leak-allow.txt, fetch_site.py (header), cues.py (leaks), deliver.py (shipped_problems), review.py (gate and frames), manifest.py (constants, validators), tools.json, install.sh (hyperframes branch), index.skeleton.html, test_review.py (header).
**Pattern extraction date:** 2026-11-29
