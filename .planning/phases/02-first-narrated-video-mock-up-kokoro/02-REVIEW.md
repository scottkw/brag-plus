---
phase: 02-first-narrated-video-mock-up-kokoro
reviewed: 2026-11-29T00:00:00Z
depth: standard
files_reviewed: 41
files_reviewed_list:
  - skills/brag-plus/SKILL.md
  - skills/brag-plus/scripts/cues.py
  - skills/brag-plus/scripts/deliver.py
  - skills/brag-plus/scripts/encode.py
  - skills/brag-plus/scripts/fetch_site.py
  - skills/brag-plus/scripts/hf.sh
  - skills/brag-plus/scripts/install.sh
  - skills/brag-plus/scripts/manifest.py
  - skills/brag-plus/scripts/preflight.sh
  - skills/brag-plus/scripts/review.py
  - skills/brag-plus/scripts/scaffold.py
  - skills/brag-plus/scripts/synth.py
  - skills/brag-plus/scripts/timing.py
  - skills/brag-plus/assets/tools.json
  - skills/brag-plus/assets/kokoro-requirements.lock
  - skills/brag-plus/assets/embed.template.html
  - skills/brag-plus/assets/composition/index.skeleton.html
  - skills/brag-plus/references/audio.md
  - skills/brag-plus/references/compose.md
  - skills/brag-plus/references/deliver.md
  - skills/brag-plus/references/length-and-series.md
  - skills/brag-plus/references/planning.md
  - skills/brag-plus/references/review.md
  - skills/brag-plus/references/setup.md
  - skills/brag-plus/references/storyboard.md
  - skills/brag-plus/references/tones.md
  - skills/brag-plus/references/voice.md
  - scripts/e2e-live-test.sh
  - scripts/fixture-pipeline-test.sh
  - .claude-plugin/plugin.json
  - .claude-plugin/marketplace.json
  - CREDITS.md
  - README.md
  - tests/test_cues.py
  - tests/test_deliver.py
  - tests/test_encode.py
  - tests/test_fetch_site.py
  - tests/test_manifest.py
  - tests/test_review.py
  - tests/test_scaffold.py
  - tests/test_setup_scripts.py
findings:
  critical: 2
  warning: 5
  info: 3
  total: 10
  necessity: 1
status: issues_found
---

# Phase 2: Code Review Report

**Reviewed:** 2026-11-29
**Depth:** standard
**Files Reviewed:** 41 (the 57-file diff minus binary assets, fixtures and test files that only exercise the scripts; test_synth.py and test_timing.py were not read line by line)
**Status:** issues_found

## Summary

The deterministic scripts are mostly careful. Subprocess calls use argv lists with no shell. `install.sh` validates registry data and verifies sha256 on every download. `fetch_site.py` pins the vetted IP and re-vets each redirect; I found no SSRF bypass. The 210 unit tests pass and `mypy --strict` is clean. The defects are in the places the owner asked about: the review gate and the encode gate are not bound to the file that ships, the documented shell commands break on an apostrophe and can be injected from repo-derived text, the pre-approved `hf.sh` wrapper side-steps the per-tool install confirmation, and CC BY credit is not tied to what was composed.

No structural (fallow) findings were provided. Necessity was assessed using the rubric (one finding, IN-01).

Reproductions were run against the repo with `./venv/bin/python -I`, using scratch files outside the repo.

## Critical Issues

### CR-01: Review gate and encode gate are not bound to the file that ships

**File:** `skills/brag-plus/scripts/review.py:214-261`, `skills/brag-plus/scripts/deliver.py:97-166`
**Issue:** The gate verifies only that `review.txt` is newer than `web.mp4` and names its sha256. Four things follow, and the first two were reproduced.
1. Repro: a 9-byte text file as `encode/web.mp4`, a one-line `required.txt` (`sheet-1.png`), a dummy `sheet-1.png` and a hand-written `review.txt` give `review gate: PASS`, exit 0. `required.txt` is never recomputed from `timing.json`, so shortening it removes the per-beat frames from the gate. The gate also passes with no `encode.json`.
2. `references/review.md:54` says the gate requires `review.txt` newer than `required.txt`. The code checks only `required.txt` against the encode (line 242). With `required.txt` touched after `review.txt`, the gate still printed PASS.
3. `encode.json["sha256"]` is written by `encode.py:438` and never read by `review.py` or `deliver.py`. Replacing `web.mp4` by hand after `encode.py` ran, with `encode.json` and the frames left in place, passes the review and deliver gates. That skips the loudness check, the metadata-strip allow-list, the byte scan and the `moov` check, which are the only metadata-strip enforcement. `deliver.py` never runs `encode.py verify` on what it ships.
4. `blank.json` is ignored by the gate, although gotcha 22 says delivery is gated on blank frames. `captions.vtt` and the posters are copied without a freshness check against `timing.json` or `encode.json`, and the VTT is not re-scanned for URLs.

**Fix:**
```python
# review.py gate_reasons(): after reading encode.json
enc = json.loads(
    (run / "encode" / "encode.json").read_text(encoding="utf-8")
)  # missing -> reason
if enc["sha256"] != sha256_file(video):
    reasons.append("web.mp4 differs from the file encode.py verified")
expected = recompute_required(timing, enc)  # same code path as `frames`
if required != expected:
    reasons.append("required.txt differs from the frames this encode needs")
if review.stat().st_mtime_ns <= required_file.stat().st_mtime_ns:
    reasons.append("review.txt is not newer than required.txt")
# deliver.py: call encode.verify(web.mp4) on the copied MP4, run cues.leaks() over the VTT text,
# and refuse when captions.vtt is older than timing.json.
```
`frames` could also store `blank.json` flagged names in `required.txt` metadata so the gate refuses unless `blank: ok` is paired with a flagged-frame acknowledgment line.

### CR-02: Documented shell commands break on an apostrophe and allow injection from repo-derived text

**File:** `skills/brag-plus/references/planning.md:46-49` (also `:73` for `--url`), `skills/brag-plus/scripts/manifest.py:262-307`
**Issue:** The agent is told to run `manifest.py interview --run "<RUN>" --json '<OBJECT>'` and `init --topic "<topic>"`. The topic defaults to the project in the cwd, so it comes from README or package metadata. Interview text such as `topic` and `tone_words` is typed by the user.
- A normal topic like `Acme's dashboard` ends the single quote early. The command then fails, or runs as a different command.
- A topic taken from repo metadata that contains `$(...)` or a backtick runs inside the double-quoted `--topic`. `site_url` goes into `--url "<site_url>"` the same way, and `$` and backticks are legal URL characters.
- `SKILL.md` pre-approves `manifest.py *` and `fetch_site.py *`. A wildcard that spans an injected tail is the risk the "bare, no variables" paragraph is meant to avoid, and nothing says how to quote.

**Fix:** Take the interview object from a file or stdin so no user text sits on a shell line, and say so in planning.md.
```python
# manifest.py
p.add_argument("--json-file", type=abs_file)  # written with the Write tool
# init: accept --topic-file, or document: pass the topic via the interview file only,
# and let `init` read it from the same file.
```
Until then, planning.md must state: write the object with the Write tool and never put topic, tone words or URL text inside a shell-quoted argument.

## Warnings

### WR-01: Pre-approved `hf.sh` sidesteps the per-tool install confirmation

**File:** `skills/brag-plus/scripts/hf.sh:19-22`, `skills/brag-plus/SKILL.md:7`
**Issue:** `SKILL.md` pre-approves `bash .../hf.sh *` and says `install.sh` is deliberately not pre-approved so the user is asked again (line 117). But `hf.sh` allows `browser` with any arguments (so `hf.sh ... browser ensure`, a roughly 205 MB Chrome download, runs with no prompt, and is exactly what the `chrome` install step does), `tts` (HyperFrames' own model and runtime fetch), and `transcribe` without `--no-runtime-install`. `setup.md:84` forbids `tts` in prose only; nothing enforces it. This breaks SETUP-02.
**Fix:** In `hf.sh`, refuse `browser ensure`, `tts`, and `transcribe` lacking `--no-runtime-install` unless an env var that only `install.sh` sets is present (`BRAG_PLUS_INSTALLING=1`). Preflight only needs `browser path`.

### WR-02: Deliver credits come from CLI flags, not from what was composed (CC BY compliance)

**File:** `skills/brag-plus/scripts/deliver.py:68-80,135-139`, `skills/brag-plus/references/deliver.md:3`
**Issue:** `deliver.py` takes `--music` and `--sfx` independently of `scaffold.py` and never reads `comp/index.html`. `--no-music` on a video that contains the Ende bed, or a different track path, ships an embed with no or wrong credit. `credits()` also does not check that `--music` is a `music` record. `deliver.md` relies on the agent repeating the same flags ("must be the same as at the compose stage").
**Fix:** Have `scaffold.py` write `RUN/comp/credits-source.json` (music path, sfx files). Make `deliver.py` read that file, ignore or cross-check the flags, and refuse on mismatch.

### WR-03: Scene IDs are never validated; they become file paths and attribute values

**File:** `skills/brag-plus/scripts/cues.py:117-121`, `skills/brag-plus/scripts/timing.py:223`, `skills/brag-plus/scripts/scaffold.py:91-95,125-140`
**Issue:** Repro: a storyboard scene ID of `../../x/S 1" onload="` passes `cues.build_cues` with no problems. `place_cues` then emits `composition: scene-../../x/s 1" onload="`, which `scaffold.check_compositions` uses as `comp/compositions/<id>.html` and as a regex source. The quote is html-escaped, but the traversal and spaces are not rejected. A missing `Start - End` column also crashes `cues.py` with an uncaught `StopIteration` from `next(...)` at line 122 (repro: table with only `Scene ID` and `Narration cue`), exiting 1 with a traceback instead of the documented message.
**Fix:**
```python
SCENE_ID = re.compile(r"[A-Za-z][A-Za-z0-9-]{0,15}")
if not SCENE_ID.fullmatch(scene):
    problems.append(f"{label}: scene id must match {SCENE_ID.pattern}")
start_key = next((k for k in header if k.startswith("start")), None)
if start_key is None:
    raise ValueError("no 'Start - End' column")  # in parse_rows
```

### WR-04: No-URL rule has gaps in `cues.py`, and nothing scans compositions or the final VTT

**File:** `skills/brag-plus/scripts/cues.py:36-39,90-99`
**Issue:** Repro with `cues.leaks()`: `server at 10.0.0.5`, `open localhost:3000 now` and `tidy．app` (fullwidth dot) return no findings, so an IP or host:port can be spoken, captioned, or shown. Only the storyboard's `On-screen text` column is scanned; intro and scene HTML are not, and the leak check is manual until DELIV-07. `deliver.py` does not rescan the VTT it ships. The regex also rejects `Next.js` and `Node.js`, so legitimate product names cannot appear in narration; that is a trade-off to document, not a bug.
**Fix:** Add `\b\d{1,3}(\.\d{1,3}){3}\b`, `\b[\w-]+:\d{2,5}\b` and Unicode dot variants (`[.。．｡]`) to `leaks()`. Call `leaks()` on the VTT body in `deliver.py`.

### WR-05: `fetch_site.py` reports a normal page as "blocked" when its raw HTML head mentions captcha

**File:** `skills/brag-plus/scripts/fetch_site.py:46-47,102-108,276`
**Issue:** `blocked()` searches the first 4000 characters of raw HTML for `captcha`, `just a moment` or `attention required`. Repro: a 200 page whose `<head>` includes `<script src=".../recaptcha/api.js">` exits 3 and prints "site blocked automated access". The user is told a false cause, and the run falls back to repo-only facts even though the page is readable. Status codes 401/403/429/503 and `cf-mitigated` are the reliable signals.
**Fix:** Apply the body markers only to the extracted visible text (`extract_text(text)[:BLOCK_BODY_CHARS]`), or only when the status is non-2xx, or when the visible text is short.

## Info

### IN-01: `tts` in the `hf.sh` allowlist has no caller

**File:** `skills/brag-plus/scripts/hf.sh:20`
**Category:** necessity
**Issue:** No script or reference calls `hf.sh tts`. Kokoro runs through `kokoro_onnx` in `synth.py`, and `setup.md:84` only says never to call it. Evidence: `grep -rn "hf.sh.*tts"` finds only that prohibition. It is allowed capability with no user and it is the riskiest subcommand (WR-01).
**Fix:** Remove `tts` from the allowlist and from the `compose.md:80` list.

### IN-02: `install.sh` prerequisite check fails open

**File:** `skills/brag-plus/scripts/install.sh:57-64`
**Issue:** `bad=$(first_not_ok "$(preflight "$REQUIRES")")` takes its status from `awk`, not from `preflight`. Repro: a registry entry that requires an unknown id makes preflight exit 2 with no output, `bad` is empty, and the install proceeds. The shipped registry does not trigger it. Also, the `venv` branch deletes `$DATA/venv` before the new install succeeds, and `hyperframes` is pinned by version only, with no lockfile for its transitive dependencies (the Kokoro closure is hash-locked, HyperFrames is not).
**Fix:** `out=$(preflight "$REQUIRES") || fail "prerequisite check failed"` then `first_not_ok "$out"`. Optionally install the venv into `venv.new` and swap it in on success.

### IN-03: `review.py frames` lets a timing bug surface as a traceback

**File:** `skills/brag-plus/scripts/review.py:89-90,283-286`
**Issue:** `frame_indices` raises `ValueError` when a cue frame falls outside the encode. `main` catches only `FileNotFoundError`, so the intended "timing bug" message is a traceback.
**Fix:** Catch `ValueError` in `main` and print `review: {exc}` with exit 1.

---

_Reviewed: 2026-11-29_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
