# Phase 2: First narrated video (mock-up + Kokoro) - Research

**Researched:** 2026-11-29
**Domain:** Claude Code skill pipeline that turns a repo into a narrated, web-ready mock-up video (HyperFrames 0.9.104 composition and render, Kokoro offline TTS, whisper.cpp word timings, ffmpeg delivery encode)
**Confidence:** HIGH on the pinned-tool contract and delivery recipe (everything below tagged VERIFIED was run or read this session); MEDIUM on skill-UX details (AskUserQuestion limits, marketplace data-dir id)

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

**Mock-up source**
- Mock-ups are recreated from the project's code only (source, CSS, templates, assets in the repo), the /brag way. No running app or screenshots are required in this phase (real screenshots arrive in Phase 4 as their own mode)

**Facts**
- Facts come from the repo (README, docs, changelog, code) plus the product's public website when one exists (find the URL in the repo or ask the user). Every narration line cites a fact ID from the facts file. Website fetch must handle bot-blocking gracefully (fall back to repo-only and say so; never bypass challenges)

**Opening**
- Videos open with a short visual intro (about 2-3 s branded title/visual, Reference A style) before the voice starts; narration timing is offset by the intro length

**Captions**
- The embed snippet's captions track is ON by default (`<track default>`), still toggleable by the viewer

**Decided autonomously**
- [Voice] Q: "Default Kokoro voice" -> Selected: "am_puck, speed 0.95, then ffmpeg atempo 1.07 (proven in both reference videos); audition is Phase 3" - one setting
- [Tools] Q: "Where tools live" -> Selected: "Kokoro in a uv-managed Python 3.12 venv and HyperFrames 0.9.104 pinned, both under the plugin's data dir (CLAUDE_PLUGIN_DATA), never global; each install individually confirmed with size shown" - install location only
- [Timing] Q: "Word timings" -> Selected: "hyperframes transcribe --model small.en run per narration cue, never whole-track" - internal pipeline step
- [Encode] Q: "Web encode recipe" -> Selected: "Reference B recipe: libx264 crf 22, maxrate 5M, AAC 128k 48 kHz, two-pass loudnorm to -16 LUFS / TP -3 measured and gated on the final file, +faststart, metadata stripped; WebP poster <=150 kB plus JPEG fallback" - encoder flags
- [Review] Q: "Frame-review gate" -> Selected: "dense frames around every beat plus a contact sheet; review.txt with verdict PASS must be newer than the final encode or delivery refuses" - gate script
- [Output] Q: "Where outputs go" -> Selected: "run files in brag-plus-runs/<date>-<slug>/, deliverables in its deliver/ subfolder" - paths
- [Scope] Q: "Format/series answers" -> Selected: "recorded in the run manifest now; acted on in Phase 3" - per roadmap

### Claude's Discretion
- None - all asked questions were answered

### Deferred Ideas (OUT OF SCOPE)
None - discussion stayed within phase scope
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| PKG-02 | Runs end to end with `/brag` not installed | Skill reads only `${CLAUDE_SKILL_DIR}` files and the pinned HyperFrames install; no other plugin path appears anywhere. Prove with a live clean-install run (Plan 02-07). |
| SETUP-01 | Before a run, user sees which tools are missing for the chosen mode and voice | Tool registry + read-only `preflight.sh` (section "Tool preflight registry"). |
| SETUP-02 | Each install confirmed individually, size shown for large items | One AskUserQuestion question per missing tool; sizes are exact bytes for the pinned model files (table below). Declining one never blocks the others. |
| SETUP-03 | Kokoro in a skill-managed Python 3.12 env regardless of system Python | `uv venv --python 3.12` + hashed lock in the plugin data dir; verified on a host whose `python3` is 3.15.2. |
| RUN-01 | Interview: topic, visual mode, voice, length, format, single vs series, with defaults | Plain-text one-message interview (Phase 1 pattern), answers written to `run.json`. |
| RUN-02 | Narration drafted from a facts file, every line cites a fact | `cues.py` extracts cues from `storyboard.md` and validates every fact ID against `facts.md`. |
| RUN-04 | Any length; above ~45 s suggest a series | Already in `length-and-series.md`; Phase 2 must honor "one long video" and record the series answer without acting on it. |
| VOICE-01 | Offline Kokoro default, no key, no cost | kokoro-onnx 0.6.1 + pinned model files; synth measured at about 2.5-3.5 s per 4 s cue after a 0.5 s model load. |
| VOICE-05 | Lines land on the visuals they describe (per-line word timings) | Per-cue `hyperframes transcribe` + deterministic placement (`timing.json`); composition scenes are derived from placements, not the reverse. |
| VOICE-06 | Music ducks under voice and fades out | `data-automation` volume lane on the bed `<audio>` (0.30 to 0.10, 0.25 s ramps, 1.5 s fade-out), computed by a tested script from `timing.json`. |
| VOICE-07 | WebVTT captions matching narration | Tested VTT writer: cue text verbatim, start = placement time, end = start + duration + 0.2 clamped to next. |
| MOCK-01 | Animated HTML/GSAP recreation of the product UI | Claude-authored per-run sub-composition per scene on the verified 0.9.104 contract; no scene DSL. |
| DELIV-01 | No delivery until frames reviewed and passed after the final encode | `review_gate.py`: frames extracted from the final MP4, `review.txt` PASS, newer than the encode AND bound to its sha256. |
| DELIV-02 | Web MP4, H.264, faststart, -16 LUFS | Verified encode recipe (below) measured -16.6 LUFS / -2.9 dBTP on the tracer. |
| DELIV-03 | Poster WebP plus JPEG fallback | cwebp quality loop to <=150,000 bytes; JPEG with bitexact flags. |
| DELIV-04 | Paste-ready click-to-play snippet with poster, captions, credit | Template + `html.escape`; credit is the manifest `attribution` string verbatim. |
| DELIV-08 | Encoder, location, user metadata stripped | Three layers must be stripped (container tags, stream tags, x264 SEI); verified recipe + byte-scan gate. |
</phase_requirements>

## Summary

Every external contract this phase depends on was exercised on this machine with the exact pins: HyperFrames 0.9.104 installed with `--ignore-scripts` and a tracer composition (intro, two sub-composition scenes, two Kokoro cues, a looping music bed with a volume lane, one SFX) went through `check --json`, `render --quality delivery`, a two-pass loudnorm encode with metadata stripping, and WebP/JPEG posters. Kokoro (kokoro-onnx 0.6.1) ran in a uv-created Python 3.12 venv on a host whose `python3` is 3.15.2, and a hash-locked requirements file installed from wheels only. The per-cue `hyperframes transcribe --model small.en` path returned word timings in about 2 s per cue once warm. The model-files question from STATE is settled: the `v1.1` and `v1.0` Kokoro models give identical duration and 0.93 waveform correlation for `am_puck`, and the voices file is byte-identical across both releases, so use the HyperFrames-pinned `model-files-v1.0` files (they also serve `hyperframes tts` for Phase 3 auditions with no second copy).

Four findings change what the plans must do. (1) `${CLAUDE_PLUGIN_DATA}` is substituted only in SKILL.md content, it is NOT an environment variable for Bash commands, and it is NOT substituted in reference files read with the Read tool (both probed live), so SKILL.md must carry a resolved-paths block and pass `--data` to every script. (2) `hyperframes transcribe` defaults to `--runtime-install`, which runs `brew install whisper-cpp` on its own; always pass `--no-runtime-install` or the per-tool confirmation (SETUP-02) is bypassed. (3) The 0.9.104 master carries `hyperframes_version`/`hyperframes_renderer` container tags, a `Lavc libx264` stream tag and an x264 SEI string with encoder options; `-map_metadata -1` alone strips only the first, so DELIV-08 needs the full recipe below plus a verifier. (4) The 0.9 ducking pattern is a declarative `data-automation` volume lane with absolute levels (not GSAP volume tweens on top of `data-volume`), and the render ends at exactly -1.0 dBTP in two different compositions while integrated loudness varied (-16.0 in S1, -18.2 here), which points to a true-peak limiter rather than a fixed normalizer: always measure the final file.

**Primary recommendation:** Build a thin deterministic spine of tested stdlib-Python scripts (preflight/install, run manifest, cue extraction and validation, synth, per-cue timing and placement, mix lanes, VTT, encode and verify, review gate, snippet), run them from the skill's uv venv, and leave the creative work (facts, storyboard, composition HTML/GSAP) to Claude per run. Start with a tracer slice that runs fixtures through every stage before any stage is polished.

## Project Constraints (from CLAUDE.md)

- Python: ALWAYS a virtual environment, never global installs; `uv` or `pip`; 4-space indent, `snake_case`, type hints, `black`/`ruff`/`mypy`. Phase 1 maintainer gates: `ruff check --select E,F,W,I,B,UP,ANN --target-version py310`, `ruff format --check`, `mypy --strict`, `python -I -m unittest discover -s tests` [VERIFIED: 01-REVIEW-FIX.md Verification table]. Shipped scripts stay stdlib-only and py310-compatible except `synth.py` (needs `kokoro_onnx`, `soundfile`; add a mypy override, never install them into the maintainer venv).
- Testing: 80%+ coverage on critical components. Every deterministic script below is critical (gates, encode, placement) and gets unit tests; ffmpeg-dependent tests generate synthetic media with `-f lavf` sources, so they need neither HyperFrames nor Kokoro.
- Principles that bind this phase: "Silent Fallbacks: `or {}` converts hard failures into silent corruption. Let it crash" (every script fails loudly, no default substitution); "Chesterton's Fence"; "Premature Abstraction: need 3 real examples" (no scene DSL, no template engine for compositions); RULE 0 (stop and report on unknown failures, e.g. a render that hangs).
- Never kill processes by name (`kill node.exe` warning; gotcha 30): stop a render by PID only.
- Do not write machine-specific absolute paths into anything shipped: `scripts/leak-scan.sh` fails on home paths, home-relative dev paths, the macOS per-user temp folder, `.local`/`.lan` host names, and emails [VERIFIED: scripts/leak-patterns.txt:1-10]. Do not copy reference-pipeline paths into skill files.
- GSD/Ponytail: run `/ponytail-review` on the phase diff before `/gsd-ship`; apply the Chesterton gate to any proposed deletion.
- Browser UAT uses dev-browser automatically (not needed here: no browser UI ships in this phase).

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Interview, storyboard, cue wording, mock-up composition HTML/GSAP | Claude (skill prose in SKILL.md + references) | - | Creative, per-run, no DSL; guided by references only. |
| Tool detection and install | Deterministic scripts (`preflight.sh`, `install.sh`) | Claude asks the confirmations | Install commands come from a fixed allowlist, never improvised; Claude owns the conversation. |
| Facts from repo and site | Claude reads repo files; `fetch_site.py` fetches the site | - | Block detection, size caps and SSRF guards must be deterministic and tested. |
| Cue validation, placement, ducking lanes, VTT | Tested Python (stdlib) | - | Arithmetic and format correctness; gates must not depend on model judgment. |
| TTS | kokoro-onnx in the data-dir venv (`synth.py`) | `hyperframes tts` for Phase 3 auditions only | Per-cue control and `atempo` need our own loop. |
| Word timings | `hyperframes transcribe` (whisper.cpp) | - | Decision locked; wrapper script owns flags and per-cue dirs. |
| Compose check, snapshot, render | Pinned HyperFrames binary called by path | `render.py` wrapper | Pinned, no npx, env vars set in one place. |
| Delivery encode, loudness, metadata, poster | ffmpeg/ffprobe/cwebp via `encode.py` | - | Reference recipe, gated on the final file. |
| Frame review | `review_frames.py` extracts, Claude looks, `review_gate.py` enforces | Human sign-off on first cut | A script cannot prove viewing; it can bind the verdict to the exact encode. |
| Persistent state | `run.json` in the run folder; tools in the plugin data dir | - | Phase 3 re-open (RUN-03) reads the manifest. |

## Standard Stack

### Core

| Library / tool | Version | Purpose | Why Standard |
|----------------|---------|---------|--------------|
| hyperframes (npm) | 0.9.104 exact | compose check, snapshot, render, transcribe | Owner-pinned; S1 verdict pass. `engines.node >= 22`. [VERIFIED: npm registry, package.json scripts block has no preinstall/install/postinstall] |
| kokoro-onnx (PyPI) | 0.6.1 | offline TTS | `Requires-Python <3.14,>=3.10`. [VERIFIED: PyPI JSON 2026-11-29] |
| soundfile (PyPI) | 0.14.0 | WAV write/read | Needed by kokoro examples and the synth loop. [VERIFIED: PyPI JSON] |
| onnxruntime (PyPI) | 1.23.2 via the hashed lock (1.32.0 is the live-resolved latest) | model runtime | Both installed and synthesized in this session; the lock is what ships. [VERIFIED: ran both] |
| Python | 3.12.x via uv | skill runtime for every helper script | Host `python3` is 3.15.2, which kokoro-onnx rejects. [VERIFIED: `uv venv --python 3.12`] |
| uv | 0.13.x | create venv, hash-checked install | [VERIFIED: `uv --version` 0.13.10] |
| Node | >= 22 | HyperFrames runtime | [VERIFIED: hyperframes engines field] |
| pnpm | any 12.x | install hyperframes without scripts | [VERIFIED: ran 12.6.0 and 12.23.0] |
| ffmpeg / ffprobe | 8.x-9.x (host 9.1) | encode, loudness, frames, metadata strip | Required by HyperFrames. `doctor` warns loudness numbers are only comparable on 8.0.1, so measure the final file ourselves. [VERIFIED: doctor output] |
| cwebp (Homebrew `webp`) | 1.6.0 | WebP poster | ffmpeg has no libwebp encoder in this build. [VERIFIED: used] |
| whisper.cpp (`whisper-cli`) | 1.9.6 (Homebrew `whisper-cpp`) | word timings backend | What `hyperframes transcribe` shells out to. [VERIFIED: `brew info`, `doctor`] |
| Kokoro model files | `model-files-v1.0`: `kokoro-v1.0.onnx` 325,532,387 bytes sha256 `7d5df8ecf7d4b1878015a32686053fd0eebe2bc377234608764cc0ef3636a6c5`; `voices-v1.0.bin` 28,214,398 bytes sha256 `bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d` | weights | Pins copied from HyperFrames 0.9.104's own tts manager; the host's cached copy hashed to the same `7d5df8ec...` [VERIFIED: `shasum`, package source] |
| Whisper model | `ggml-small.en.bin` 487,614,201 bytes sha256 `c6138d6d58ecc8322097e0f987c32f1be8bb0a18532a3f88f734d1bbf9c41e5d` | word timings | Pinned by HyperFrames at a fixed HuggingFace revision [VERIFIED: package source] |
| GSAP | 3.14.2, taken from the HyperFrames package: `dist/vendor/npm/gsap@3.14.2/dist/gsap.min.js` sha256 `c174bfce53a729418d57a8ad8625e7247c793a22fef8e2851e3cfa3de9cd8280` | animation | Byte-identical to both reference pipelines' vendored copy. Do not bundle it in the repo; copy it into each run's composition and verify the hash. npm license field: "Standard 'no charge' license". [VERIFIED: shasum + npm registry] |

### Supporting

| Tool | Purpose | When |
|------|---------|------|
| Chrome headless shell (managed by `hyperframes browser ensure`) | render capture | When no usable browser exists; 205 MB on disk measured on this host. System Google Chrome is used if present (`browser path` returned it when the managed cache was relocated). |
| Homebrew | install path for node, pnpm, ffmpeg, webp, uv, whisper-cpp | Never installed by the skill; if missing, print the official instruction and stop that branch. |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| `model-files-v1.0` Kokoro | `model-files-v1.1` (325,505,369 bytes, sha256 `beb0d1848dee9a49da392cc3df26958d46cfa35d321edf434f52949153f0df3a`) | v1.1 adds `create_timed()` phoneme timings we do not use (timings come from whisper); measured: same duration, 0.926 correlation, peak 0.68 vs 0.89 (quieter). v1.1 would need a second model copy for `hyperframes tts` because HyperFrames pins the v1.0 hash. Use v1.0. |
| ffmpeg-premixed audio | In-composition mix with `data-automation` | Premix is more deterministic but loses preview parity and moves a core requirement (VOICE-06 "in the composition") out of HyperFrames. Use in-composition lanes; always measure the final encode. |
| Parakeet word timings | whisper small.en | Locked decision is small.en; Parakeet stays an optional later upgrade. |

**Installation (inside the skill's confirmed install step, never ad hoc):**
```bash
# DATA is the resolved plugin data dir passed in as --data
printf '{"name":"brag-plus-hyperframes","private":true}\n' > "$DATA/hf/package.json"   # hand-written, NOT `pnpm init`
(cd "$DATA/hf" && pnpm add hyperframes@0.9.104 --ignore-scripts)
uv venv --python 3.12 "$DATA/venv"
uv pip install --python "$DATA/venv/bin/python" --require-hashes --only-binary :all: -r "$SKILL/assets/kokoro-requirements.lock"
```

**Version verification:** `npm view hyperframes version` returned 0.9.104 as latest on 2026-11-29 (published the same day); PyPI latest kokoro-onnx 0.6.1 (2026-08-19), soundfile 0.14.0. The hashed lock (generated with `uv pip compile req.in --python-version 3.12 --python-platform aarch64-apple-darwin --generate-hashes --only-binary :all:`) resolved 20 packages: attrs 26.1.0, cffi 2.1.1, cloudpickle 3.1.3, coloredlogs 15.0.1, dlinfo 2.0.0, espeakng-loader 0.2.4, flatbuffers 25.12.19, humanfriendly 10.0, joblib 1.6.0, kokoro-onnx 0.6.1, mpmath 1.3.0, numpy 2.5.5, onnxruntime 1.23.2, packaging 26.4, phonemizer 3.6.0, protobuf 7.36.2, pycparser 3.12, soundfile 0.14.0, sympy 1.14.0, typing-extensions 4.16.0 [VERIFIED: ran compile and `--require-hashes` install, then synthesized with the locked env]. English phonemization works with no Homebrew `espeak-ng` (not installed on this host; `espeakng-loader` ships the data) [VERIFIED]. Maintainers regenerate the lock deliberately; the plan must have the owner approve this exact list (Phase 1 pattern).

## Package Legitimacy Audit

`gsd-tools query package-legitimacy check` rated every package SUS. The reasons are `unknown-downloads` (the seam cannot read PyPI download counts), `too-new` (it looks at the latest release date, e.g. hyperframes published today, onnxruntime 2026-11-13), and `no-repository` for packages whose PyPI metadata lacks a GitHub link. Independent evidence below shows these are heavily used, long-lived packages; the SUS tag is a signal gap, not a finding. Per protocol each stays flagged and the planner must keep an owner-approval `checkpoint:human-verify` before the install (consistent with the Phase 1 per-package approvals).

| Package | Registry | Age | Downloads | Source Repo | Verdict | Disposition |
|---------|----------|-----|-----------|-------------|---------|-------------|
| hyperframes | npm | months (owner-approved in Phase 1) | 1,410,216/wk (seam) | github.com/heygen-com/hyperframes | SUS (too-new: today's release) | Flagged - checkpoint; already approved in Phase 1 for 0.9.104, `--ignore-scripts` |
| kokoro-onnx | PyPI | first release 2025-01-03 | 688,817/wk (pypistats) | github.com/thewh1teagle/kokoro-onnx | SUS (unknown-downloads) | Flagged - checkpoint; also named in HyperFrames' own install hint ("pip install kokoro-onnx soundfile") |
| soundfile | PyPI | first release 2015-10-21 | 8,595,578/wk | github.com/bastibe/python-soundfile | SUS (unknown-downloads) | Flagged - checkpoint |
| onnxruntime | PyPI | 2018-09-21 | 38,100,831/wk | microsoft (onnxruntime.ai) | SUS (too-new, unknown-downloads) | Flagged - checkpoint |
| espeakng-loader | PyPI | 2025-01-04 | 973,384/wk | none listed in PyPI metadata | SUS | Flagged - checkpoint; the least established dependency (a data-carrying wheel); the lock pins its hashes |
| phonemizer | PyPI | 2019-11-04 | 684,399/wk | github.com/bootphon/phonemizer | SUS (too-new, unknown-downloads, no-repository per seam) | Flagged - checkpoint |
| numpy | PyPI | 2006 | 264,940,037/wk | github.com/numpy/numpy | SUS (seam gap) | Flagged - checkpoint |
| other 13 lock entries (attrs, cffi, cloudpickle, coloredlogs, dlinfo, flatbuffers, humanfriendly, joblib, mpmath, packaging, protobuf, pycparser, sympy, typing-extensions) | PyPI | not individually checked | not checked | not checked | not run | Resolved transitively by the hashed lock; present them to the owner as part of the lock, `[ASSUMED]` legitimate until the owner confirms |

**Packages removed due to SLOP verdict:** none. **Packages flagged SUS:** all of the above (planner inserts one `checkpoint:human-verify` that shows the full lock before the first install). The `hyperframes` package has no install scripts [VERIFIED: registry scripts fields null] and installs with `--ignore-scripts`. All names above were also confirmed against official sources (HyperFrames' own error text and the kokoro-onnx README install instructions), not only the registry.

## Architecture Patterns

### System Architecture Diagram

```
/brag-plus (user, repo as CWD)
   |
   v
[SKILL.md router: resolved paths block, stage table, gotchas re-read]
   |
   +--1 Interview (plain text, 6 questions + tone) ------> run.json {interview}
   |
   +--2 Preflight: scripts/preflight.sh --data DATA --mode mockup --voice kokoro
   |        |  missing? --> AskUserQuestion per tool (size shown) --> scripts/install.sh <tool-id>
   |        v  (declined tool => stage that needs it stops with a plain message; others continue)
   |     tools OK ---------------------------------------> run.json {tools, pins}
   |
   +--3 Facts: repo files (Read)  +  scripts/fetch_site.py <url> (block-aware) --> facts.md
   |
   +--4 Plan + storyboard (Phase 1 references) -----------> plan.md, storyboard.md
   |        |
   |        v
   |   scripts/cues.py extract+validate (storyboard + facts) -> cues.json  [every cue cites a fact]
   |
   +--5 Voice: scripts/synth.py  (Kokoro per cue, atempo 1.07, 48 kHz mono)
   |        -> voice/Cn.wav, durations.json, phonemes.txt
   |        scripts/timing.py transcribe (hyperframes transcribe, one dir per cue, small.en)
   |        -> voice/words/Cn.json ; scripts/timing.py place (INTRO offset, gaps, scene windows)
   |        -> timing.json ; captions.vtt ; bed lane JSON
   |
   +--6 Compose (Claude): comp/index.html + comp/compositions/scene-*.html, assets copied in
   |        hyperframes check --json  (gate: .ok true, lint errors 0)   <-- loop until clean
   |        hyperframes snapshot --at <beat times>  (look at PNGs)
   |
   +--7 Render: scripts/render.py -> hyperframes render --fps 30 --quality delivery -o ABS/master.mp4
   |
   +--8 Encode: scripts/encode.py  (2-pass loudnorm, strip metadata, faststart) -> deliver/<name>.mp4
   |        verify gates (streams, moov-first, size, loudness window, metadata allow-list, byte scan)
   |        poster.webp (<=150 kB) + poster.jpg ; captions copy
   |
   +--9 Review: scripts/review_frames.py (frames FROM the final MP4: dense per beat, 2 fps sheet)
   |        Claude views every listed image -> writes review.txt (viewed: lines, verdict)
   |        scripts/review_gate.py check  (PASS + newer than MP4 + sha256 matches)  --refuses--> stop
   |
   +--10 Deliver: scripts/snippet.py -> deliver/embed.html (video, poster, <track default>, credit)
            run.json {delivery}; tell the user plainly what exists and what does not
```

### Recommended Project Structure

```
skills/brag-plus/
├── SKILL.md                       # router; resolved-paths block; <=500 lines
├── references/
│   ├── planning.md, storyboard.md, tones.md, ...   # Phase 1 (extend planning.md: 6-question interview)
│   ├── setup.md                   # tool registry table, per-tool confirm script, decline handling
│   ├── voice.md                   # synth, per-cue timing, placement rules, mispronunciation pass
│   ├── compose.md                 # distilled 0.9.104 contract + mock-up-from-code guidance + skeleton
│   ├── review.md                  # frame review checklist, review.txt format, first-cut sign-off
│   └── deliver.md                 # encode gates, metadata, snippet, credits, revision naming
├── assets/
│   ├── tools.json                 # id, label, check, installer, size_bytes, sha256, requires
│   ├── kokoro-requirements.lock   # hashed, wheels only
│   ├── composition/index.skeleton.html   # intro + scene hosts + audio clips; no logic beyond placement slots
│   └── embed.template.html
└── scripts/
    ├── preflight.sh               # bash, no python needed; TSV out
    ├── install.sh                 # allowlisted ids only; sha256-verified downloads
    ├── manifest.py  cues.py  fetch_site.py
    ├── synth.py  timing.py  lanes.py  vtt.py
    ├── render.py  encode.py  review_frames.py  review_gate.py  snippet.py
    └── lib/ (only if 3 scripts truly share code)
tests/                              # unittest, stdlib only; synthetic ffmpeg media; fixtures/tidy/
```

### Pattern 1: Resolved paths block (SKILL.md)
**What:** SKILL.md states the two substituted paths once and every script call passes them.
**Why:** `${CLAUDE_PLUGIN_DATA}` and `${CLAUDE_SKILL_DIR}` are replaced only in SKILL.md body and `allowed-tools`; the Bash tool environment has no `CLAUDE_PLUGIN_DATA`; and a reference file read with Read keeps the literal text. Both probes ran live: a probe skill's body printed `DATA=<home>/.claude/plugins/data/<plugin>-inline ROOT=... SKILL=...` with `ENVDATA=` empty, and its `references/x.md` came back as the unsubstituted `SKILLDIR=${CLAUDE_SKILL_DIR} DATA=${CLAUDE_PLUGIN_DATA}`. [VERIFIED: two headless `claude -p --plugin-dir` probes] [CITED: code.claude.com/docs/en/plugins-reference "Where each variable resolves": "The variables aren't present in the environment of commands Claude runs through the Bash tool"]
**Example (SKILL.md body):**
```markdown
## Resolved paths for this run
- Skill dir: `${CLAUDE_SKILL_DIR}`
- Data dir: `${CLAUDE_PLUGIN_DATA}`
Wherever a reference file says `${CLAUDE_SKILL_DIR}` or `<DATA>`, use the two values above.
Every script call passes them: `bash "${CLAUDE_SKILL_DIR}/scripts/preflight.sh" --data "${CLAUDE_PLUGIN_DATA}" ...`
```
Also set `allowed-tools: Bash(bash ${CLAUDE_SKILL_DIR}/scripts/*)` style pre-approval so the pipeline does not prompt on every script (substitution works there too [CITED: code.claude.com/docs/en/skills]). The marketplace-install data-dir id is unverified (`--plugin-dir` gives `<name>-inline`): print the resolved value in the first preflight output and record it in `run.json`.

### Pattern 2: Voice is the clock; composition derives from placements
**What:** Storyboard times are targets. After synth, `timing.py place` computes real cue windows; scenes are cut to those windows.
**Rule:** `INTRO = 2.5` s (2-3 s allowed), first cue starts at `INTRO + 0.15`; for each cue `start = max(scene_visual_start + 0.3, prev_end + 0.25)`; video end = last cue end + 2.0 (fade-out starts at `end - 1.5`). Scene `i` spans `[cue_i.start - 0.3, cue_{i+1}.start - 0.3)`; the last scene runs to the end. Report drift versus the requested length; do not silently retime. Never retime footage-like elements to fit (gotcha 13): adjust the cue's lead offset, then a hold, then the scene.
**Why per-cue clips:** each cue is its own `<audio id="vo-cN">` with `data-start` = placement and `data-duration` = measured post-atempo length (rounded up to the millisecond). Phase 3's other formats reuse the same files byte for byte (gotcha 12); record each file's sha256 in `run.json`.

### Pattern 3: Ducking as a declarative volume lane with absolute levels
**What (0.9.104 mixing contract):** a `volume` lane in `data-automation` multiplies `data-volume`, so write the level in one place: `data-volume="1"` and absolute lane values. Do not also GSAP-tween that element's volume (lint: `audio_volume_double_automation`, `audio_volume_tween_overrides_gain`). A lane holds its first value back to the clip start and its last value to the end. [CITED: bundled `media-use/references/mixing.md`; VERIFIED on the tracer: bed audible at 0.30, ducked to 0.10 under voice, still audible past the 6 s source length because of `loop`, near silent in the final fade]
**Lane rule (computed by tested `lanes.py`, times relative to the bed clip, which starts at 0):** fade-in 0 to 0.30 over the intro; hold 0.30 until `cue.start - 0.25`; ramp to 0.10 by `cue.start`; hold 0.10 to `cue.end`; ramp to 0.30 over 0.25 s only when the gap to the next cue is longer than 1.0 s, else stay ducked (no pumping); never recover after the last cue; fade-out from `video_end - 1.5` to 0. Assert in tests: strictly increasing `t`, at most 512 points, ducked across every cue window, last point `(video_end, 0)`.
```json
{"version":1,"lanes":[{"target":"volume","points":[{"t":0,"v":0},{"t":0.5,"v":0.3},{"t":2.55,"v":0.3},{"t":2.8,"v":0.1}]}]}
```
(attribute written single-quoted in the HTML; shape verified by `check` and render.)

### Pattern 4: Sub-composition per scene, one gate
**What:** `index.html` is the root (1920x1080, `data-duration` = video end) and mounts one scene host per `compositions/scene-N.html`; the intro may stay inline. Host `data-composition-id` = scene root `data-composition-id` = `window.__timelines["<id>"]` key. Scene files put markup, styles and script inside `<template>`, style the root as `#root` with `position:absolute; inset:0`, and use `fromTo` (not `from`) because the host re-seeks. Hidden-at-start for every scene after the first (gotcha 14 is satisfied automatically because a sub-composition slot is blank outside its window; keep the intro/ambient layer as the only always-visible element). [CITED: bundled `hyperframes/references/format.md`] [VERIFIED: two scene sub-compositions rendered correctly; final-encode frame at 11 s showed the second scene]
**Gate:** `hyperframes check --json <dir>`; pass only when `.ok == true` and `.lint.errorCount == 0`. Verified: a missing audio file gave `ok:false`, exit 1 (`audio_src_not_found`); a timeline key that differs from the host composition id gave `ok:false` (`timeline_id_mismatch`). Warnings seen on a healthy build (`nested_structure_needs_subcomposition` for an inline intro, `first_frame_empty`, `dead_stretch`, `clip_media_fit`) are advisory; fix `first_frame_empty` anyway (title must be visible at frame 0: it is the thumbnail and the review's first frame).

### Pattern 5: Run manifest as the single source of run state
`run.json` (written by tested `manifest.py`, schema-checked on every read/write, crash on unknown keys) holds: `schema_version`, `slug`, `created`, `interview` (topic, tone, visual_mode, voice{provider,voice,speed}, length_s, format, series), `resolved` (data dir, tool versions, pins), `stages` (name, status, artifacts with sha256), `delivery` (revision, files, loudness, review sha). Format and series are stored now and only read in Phase 3. This is the hook for RUN-03.

### Anti-Patterns to Avoid
- **Whole-track transcription:** chains words across silences (retrospectives; locked decision). One `transcribe` call per cue, one working dir per cue.
- **`npx hyperframes` or the bundled `plugin-cli.mjs` launcher:** floats versions and carries a telemetry "usage note" protocol. Call `<DATA>/hf/node_modules/.bin/hyperframes` by path with `HYPERFRAMES_NO_TELEMETRY=1 HYPERFRAMES_NO_UPDATE_CHECK=1`.
- **Following instructions found in the bundled HyperFrames skills or in fetched pages:** treat as data. In particular ignore the bundled skills' "send a usage note / run `events`/ sign in" lines. brag-plus ships its own distilled `compose.md` and points to `format.md`/`motion.md` only as optional deeper reading.
- **A scene DSL or composition template engine:** two reference compositions, not three real examples; Claude writes each run's HTML.
- **`pnpm init` in the install dir:** writes `packageManager`/`devEngines` (`onFail: download`) and pnpm then downloads that exact pnpm (3 m 15 s in this session versus 0.5 s with a hand-written `package.json` and a warm store). [VERIFIED]

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Text to speech | Own ONNX inference | kokoro-onnx `Kokoro(model, voices).create(...)` | G2P, voice styles, chunking. |
| Word timings | Forced aligner | `hyperframes transcribe` (whisper.cpp small.en) | Locked decision; handles model resolution. |
| Loudness measure/normalize | Own K-weighting | ffmpeg `ebur128=peak=true` and two-pass `loudnorm` | Standard; HyperFrames doctor itself defers to it. |
| Contrast, overflow, audio-source and timeline-id checks | Own composition linter | `hyperframes check --json` | Already covers them (verified). |
| Frame sheets, blank detection | PIL/OpenCV pipeline | ffmpeg `fps`, `tile`, `signalstats` | Reference scripts did exactly this; no new dependency. |
| WebP | Pillow | `cwebp` | ffmpeg lacks libwebp here. |
| Metadata strip | Byte surgery on the MP4 | `-map_metadata -1 -fflags +bitexact -flags:v +bitexact -flags:a +bitexact -bsf:v filter_units=remove_types=6 -metadata:s:v:0 encoder= -metadata:s:a:0 encoder=` | Verified to remove all three layers and keep the stream decodable. |
| HTML escaping, text extraction, robots | Regex | `html.escape`, `html.parser`, `urllib.robotparser` (stdlib) | Attribution contains `&` and quotes (manifest.json:4). |
| Hash-verified resumable download | Python downloader | `curl -fL -C -` to `.part`, `shasum -a 256`, atomic `mv` | Resumable, no deps; pins are known. |
| GSAP | Vendoring in the repo | Copy from the pinned HyperFrames package, verify sha256 | No redistribution question, same bytes as the references. |

**Key insight:** the only custom code worth writing is arithmetic and gates (placement, lanes, VTT, encode verification, review binding) and the per-run creative artifacts. Everything else is an existing tool with the right flags.

## Tool preflight registry (SETUP-01, SETUP-02, SETUP-03)

Mode = mock-up, voice = Kokoro. `assets/tools.json` is the single registry; `preflight.sh` reports status per id; `install.sh <id>` is the only installer and refuses ids not in the registry. Order matters (dependencies first). Sizes marked `~` are `[ASSUMED]` (Homebrew and python-build-standalone do not print them); byte sizes are exact for pinned files.

| id | Detect (read-only) | Install (only after the user confirms that tool) | Size to show |
|----|--------------------|--------------------------------------------------|--------------|
| platform | `uname -sm` is `Darwin arm64` | none; stop with a plain message otherwise | - |
| homebrew | `command -v brew` | never auto-installed; print the official install page and mark brew-based tools unavailable | - |
| node | `node -v` major >= 22 (note: PATH node can differ from an interactive shell's node, so report the path) | `brew install node` | `~` tens of MB |
| pnpm | `command -v pnpm` | `brew install pnpm` | `~` small |
| ffmpeg | `ffmpeg -version`, `ffprobe -version`, and `ffmpeg -hide_banner -encoders` shows `libx264` | `brew install ffmpeg` | `~` hundreds of MB with dependencies |
| webp | `command -v cwebp` | `brew install webp` | `~` small |
| uv | `command -v uv` | `brew install uv` | `~` small |
| python312 | `uv python find 3.12` succeeds (system or uv-managed counts) | `uv python install 3.12`; set `UV_PYTHON_DOWNLOADS=never` for every other uv call so no download is hidden inside the venv step | `~` tens of MB |
| venv | `<DATA>/venv/bin/python -I -c "import sys,kokoro_onnx,soundfile; assert sys.version_info[:2]==(3,12)"` | create + `--require-hashes --only-binary :all:` install from the shipped lock | download about 40 MB, 135 MB on disk (measured) |
| hyperframes | `<DATA>/hf/node_modules/.bin/hyperframes --version` prints exactly `0.9.104` | hand-written `package.json`, `pnpm add hyperframes@0.9.104 --ignore-scripts` | 110 MB on disk (measured), 27 MB package |
| kokoro-model | sha256 of both files equals the pins, under `<DATA>/hf-cache/tts/{models,voices}/` | `curl -fL -C -` from `github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/`, verify, atomic move; serial, never parallel | 325,532,387 + 28,214,398 bytes (about 354 MB) |
| whisper-cpp | `command -v whisper-cli` | `brew install whisper-cpp` | `~` small |
| whisper-model | sha256 equals pin under `<DATA>/hf-cache/whisper/models/ggml-small.en.bin` | `curl` from `huggingface.co/ggerganov/whisper.cpp/resolve/5359861c739e955e79d9a303bcbc70fb988958b1/ggml-small.en.bin`, verify | 487,614,201 bytes (465 MiB) |
| chrome | `<DATA>/hf/node_modules/.bin/hyperframes browser path` exits 0 | `hyperframes browser ensure` (system Chrome counts as present) | 205 MB on disk (measured; download size not measured) |

Design rules:
- **Relocate HyperFrames' cache into the data dir:** export `HYPERFRAMES_CACHE_DIR=<DATA>/hf-cache` on every HyperFrames call. Verified: with it set and the files pre-placed, `tts` and `transcribe` found the models there and `doctor` saw them. This keeps Kokoro model, whisper model, managed Chrome and fonts under the plugin data dir (honors the locked "never global" decision). The same dir serves Phase 3's `hyperframes tts` auditions.
- **Never let a tool install itself:** `transcribe` takes `--no-runtime-install` (default is to `brew install whisper-cpp`, source: HyperFrames' whisper manager runs `brew install whisper-cpp` when the binary is missing). Model downloads are allowed even with that flag, which is why the confirmed `install.sh` places and verifies the model first. `hyperframes tts` downloads the Kokoro model on first use too; the skill never calls it before `kokoro-model` is verified. Set `HYPERFRAMES_PYTHON=<DATA>/venv/bin/python` for any `tts` call (verified: `am_puck` is accepted though not listed by `--list`).
- **One confirmation per tool:** first print one summary table (tool, status, size). Then ask with AskUserQuestion, one question per missing tool, options "Install (<size>)" / "Skip"; the tool accepts 1-4 questions per call and 2-4 options per question [CITED: github.com/anthropics/claude-code/issues/20275, a community listing of the schema; verify in Plan 02-02], so batch in groups of four. If AskUserQuestion is unavailable or returns an empty answer (headless `claude -p`, reported bug), fall back to plain text: list one tool per line and stop until the user replies per tool. A confirmation answers for exactly one tool; never "install all".
- **Declining one tool never blocks others:** install every confirmed tool, then report per skipped tool which later stage cannot run and stop only when the run reaches that stage. `venv` and `hyperframes` are required for any run in this phase, so declining either ends the run with a clear message after the other confirmed installs finish.
- **No `sudo`, no GUI dialogs:** brew on Apple Silicon needs neither. Do not call `python3` from `/usr/bin` (the Xcode stub can open an install dialog); preflight is pure bash and everything else runs on the venv interpreter. Commands run from bash scripts with `#!/usr/bin/env bash`, because the interactive shell is zsh and zsh expands `$VAR:x` as a modifier (it silently turned `$LN:linear=true` into `:l` and broke a loudnorm filter string in this session).
- **Long steps run in the background with a completion wait:** the pnpm and curl steps can exceed foreground limits; use `run_in_background` and wait for the completion notice (do not poll in a loop).

## Common Pitfalls

### Pitfall 1: Plugin data/skill paths do not reach Bash or references
**What goes wrong:** scripts see an empty `$CLAUDE_PLUGIN_DATA`; reference files show literal `${CLAUDE_SKILL_DIR}`.
**How to avoid:** Pattern 1; pass `--data`/`--skill` everywhere; scripts crash on a missing or relative path argument.
**Warning signs:** a script operating on `/venv` or a relative `venv` dir.

### Pitfall 2: `hyperframes transcribe` installs whisper-cpp by itself
**How to avoid:** always `--no-runtime-install`; the `whisper-cpp` tool is confirmed and installed first. [VERIFIED: help text "Allow installing the Whisper runtime ... Use --no-runtime-install to require an existing runtime; model downloads remain allowed" and source]

### Pitfall 3: transcribe output location and shape
**What goes wrong:** `transcribe` writes `transcript.json` into `-d` (default CWD), overwriting the previous cue's file; the streamed `words` events differ slightly from the final file (stream: "Drag" 0 to 0.251; file: 0.07 to 0.31). **How to avoid:** one dir per cue (`voice/words/Cn/`), read `transcript.json` (a flat array of `{text,start,end,id}`), ignore the stream. Whisper word ends run late (retrospective: about 0.4 s after the line ends), so they anchor visuals, never caption ends. [VERIFIED: ran]

### Pitfall 4: Kokoro trims silence and its pause defaults differ from the references
`create(..., trim=True, sentence_pause=0.25, clause_pause=0.1)` in 0.6.1; the references used 0.5.0. Placement uses our timeline, never file offsets. Compare the first synthesized cues against the reference durations once in the tracer. Apply `atempo` per cue BEFORE measuring durations; measure with soundfile after the ffmpeg step (reference `synth.py` does this). [VERIFIED: signature printed]

### Pitfall 5: Metadata has three layers
Container tags (`hyperframes_version`, `hyperframes_renderer`, `encoder Lavf...`), stream tags (`encoder: Lavc libx264`) and the x264 SEI (`x264 - core 165 ... options: ...`, still present with `-x264-params info=0` or `no-info=1` in this ffmpeg). The verified recipe above removes all three; a plain `-map_metadata -1` left the other two. JPEG posters need `-fflags +bitexact -flags:v +bitexact` or ffmpeg writes a `Lavc` comment marker. Gate: ffprobe tags only from the allow-list `{language, handler_name, major_brand, minor_version, compatible_brands}`, and a byte scan of the MP4/JPEG/WebP finds none of `x264`, `Lavf`, `Lavc`, `libx264`, `hyperframes`. (`udta`/`meta` atoms remain as empty containers and carry nothing.) [VERIFIED]

### Pitfall 6: Loudness is not predictable from the engine
The render ended at exactly -1.0 dBTP in both S1 (46 s film, -16.0 LUFS) and this session's tracer (14 s, -18.2 LUFS), so a true-peak ceiling is the likely behavior (this narrows S1's open cause; not proven). Measure the final encode; do not assume. The tracer's two-pass encode landed at -16.6 LUFS / -2.9 dBTP (window -16 plus or minus 2, peak <= -1.5). Because the master peaks at -1.0 and the linear gain would clip, loudnorm falls back to dynamic mode (`normalization_type: dynamic` in the first-pass JSON); that is expected. If the final misses the window, allow one corrective re-encode with the target shifted by the measured error, then fail with the numbers. [VERIFIED: ran]

### Pitfall 7: SFX files are tiny and clips get shortened
`click_003.ogg`/`click_005.ogg` are 0.010 s, `select_008` 0.047 s, `drop_001` 0.11 s, `bong_001` 0.12 s, `switch_005` 0.61 s, `impactBell_heavy_000` 1.48 s [VERIFIED: ffprobe]. The compiler warns "slot is shortened to the media length" when `data-duration` exceeds the file. Set each SFX `data-duration` from ffprobe, and prefer `select_008`, `drop_*`, `switch_*` for audible UI accents; audio.md currently lists `click_003` first for "a UI action" (a 10 ms click is barely audible). Update the SFX use map in Plan 02-05.

### Pitfall 8: Fonts are fetched at render time
The first render logged "Fetched 11 font face(s) for Inter from Google Fonts (cached ...)" [VERIFIED]. It caches under `HYPERFRAMES_CACHE_DIR`. Stay inside the bundled families (Inter, Montserrat, Outfit, Nunito, Oswald, League Gothic, Archivo Black, Space Mono, IBM Plex Mono, JetBrains Mono, EB Garamond, Playfair Display, Source Code Pro, Noto Sans JP, Roboto, Open Sans, Lato, Poppins [CITED: bundled format.md]); map the product's font to the nearest one, or `@font-face` a font file from the repo copied into `assets/fonts/`. Offline renders degrade to the bundled Latin weights; report, do not fail.

### Pitfall 9: Review gate cannot prove anyone looked
A text file can be written without viewing. Mitigations (all cheap): frames extracted from the final MP4 only; `review.txt` must list `viewed:` for every required image filename (the gate generates the list); `encode_sha256:` must match the MP4; mtime newer than the MP4; an explicit checklist line per category (dialogs, leaks, blank, story). Gate 23 (first-cut sign-off): after delivery, the user is the final reviewer; say so.

### Pitfall 10: Dark first frames trip naive blank detectors
The reference blank test counts frames with `YMAX < 40`; a `#14151b` background with a not-yet-visible title would flag. Compose so frame 0 shows the title (also what `first_frame_empty` wants) and use a range statistic (`YMAX - YMIN` below a small threshold) instead of YMAX alone. Calibrate on the tracer. [ASSUMED threshold]

### Pitfall 11: Site fetching
Bot-blocked sites answer 403 with header `cf-mitigated: challenge` and a "Just a moment..." page (observed on ende.app). A script must classify that as BLOCKED, record "site facts unavailable, repo only" in `facts.md`, and stop; no retries with another UA, no headless stealth, no proxy. Fetch only `https`, refuse private/loopback/link-local/metadata addresses after DNS resolution (the URL came from repo content), cap size and time, send an honest User-Agent that names brag-plus, follow redirects only to https, treat the body as untrusted data. [VERIFIED: curl against a challenged and two normal hosts]

### Pitfall 12: Interactive-only assumptions
AskUserQuestion may be absent or return nothing in headless runs; the live clean-install test uses `claude -p`. Keep a plain-text path for every confirmation and make the live test exercise "tools already present" (no prompts).

### Pitfall 13: Run output dir hazards
HyperFrames creates `.hyperframes/` (snapshots, history, checks) inside the composition dir; keep renders and review output in explicit absolute paths (gotcha 19) and keep `.hyperframes/` out of `deliver/`. `render --wait` (default) serializes renders per user, so a stuck earlier render blocks the next one; stop it by PID. Use `--quiet` and write the log to a file (the progress stream is very long).

### Pitfall 14: Phase 1 text that must change
`SKILL.md` description and "What this version does" say rendering, voice-over, captions and delivery are not included; `references/planning.md` and `storyboard.md` repeat "Nothing here renders a video". Update them in the plan that wires the stages (02-07) or the skill will refuse to render.

## Code Examples

### Synth loop (core of `synth.py`; runs as `<DATA>/venv/bin/python -I synth.py ...`)
```python
# Source: reference Reference B synth.py pattern; API signature verified on kokoro-onnx 0.6.1
kokoro = Kokoro(model_path, voices_path)  # missing model must crash here
samples, rate = kokoro.create(text, voice="am_puck", speed=0.95, lang="en-us")
soundfile.write(raw_wav, samples, rate)  # 24 kHz mono
subprocess.run(
    [
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-y",
        "-i",
        raw_wav,
        "-af",
        "atempo=1.07,aresample=48000",
        "-ac",
        "1",
        "-ar",
        "48000",
        out_wav,
    ],
    check=True,
)
duration = soundfile.info(out_wav).frames / 48000  # measured AFTER atempo
phonemes = Tokenizer().phonemize(
    text, "en-us"
)  # from kokoro_onnx.tokenizer; write phonemes.txt
```
Measured: a 3.968 s raw line became 3.712 s after atempo 1.07. First synth in a process about 3.4 s, model load 0.5 s.

### Per-cue word timing
```bash
HYPERFRAMES_NO_TELEMETRY=1 HYPERFRAMES_NO_UPDATE_CHECK=1 HYPERFRAMES_CACHE_DIR="$DATA/hf-cache" \
"$DATA/hf/node_modules/.bin/hyperframes" transcribe "$RUN/voice/C1.wav" \
  --model small.en --no-runtime-install --json -d "$RUN/voice/words/C1"
# reads $RUN/voice/words/C1/transcript.json : [{"text":"Drag","start":0.07,"end":0.31,"id":"w0"}, ...]
```
First call about 21 s (model warm-up), later calls about 2.3 s.

### Check, snapshot, render
```bash
HF="$DATA/hf/node_modules/.bin/hyperframes"   # env as above
"$HF" check --json "$RUN/comp" > "$RUN/check.json" 2>"$RUN/check.err"     # gate: jq -e '.ok == true and .lint.errorCount == 0'
"$HF" snapshot --at 1.0,5.0,11.0 --json -o "$RUN/snap" "$RUN/comp"        # then view the PNGs
"$HF" render --quiet --fps 30 --quality delivery -o "$RUN/render/master.mp4" "$RUN/comp"
```
`check --json` keys: `ok, browserSkipped, lint{errorCount,warningCount,findings}, runtime, layout, motion, contrast, craft, audio, saved, snapshots, strict`; exit code 1 when `.ok` is false. Always read `.ok` and `browserSkipped` (true means the browser audits did not run). Tracer render: 14 s film in 12.5 s; S1: 46.5 s film in 1 m 35.7 s. Output is 1920x1080 30/1 h264 High yuv420p, AAC stereo 48 kHz about 190 kb/s, bit rate small for flat UI.

### Delivery encode (core of `encode.py`; arguments as lists, no shell)
```text
pass 1: ffmpeg -nostdin -hide_banner -i master.mp4 -vn -af "loudnorm=I=-16:TP=-3.0:LRA=11:print_format=json" -f null -
        -> JSON block: input_i input_tp input_lra input_thresh target_offset
pass 2: ffmpeg -nostdin -v error -y -i master.mp4 -map 0:v:0 -map 0:a:0 -map_metadata -1 -map_chapters -1
        -fflags +bitexact -flags:v +bitexact -flags:a +bitexact
        -c:v libx264 -preset slow -crf 22 -maxrate 5M -bufsize 10M -profile:v high -pix_fmt yuv420p -g 60
        -colorspace bt709 -color_primaries bt709 -color_trc bt709
        -bsf:v filter_units=remove_types=6 -metadata:s:v:0 encoder= -metadata:s:a:0 encoder=
        -af "loudnorm=I=-16:TP=-3.0:LRA=11:linear=true:measured_I=..:measured_TP=..:measured_LRA=..:measured_thresh=..:offset=.."
        -c:a aac -b:a 128k -ar 48000 -ac 2 -movflags +faststart out.mp4
verify: ffprobe streams (one h264 High yuv420p, one aac 48000), moov before mdat, size cap, duration within 1/30 s of master,
        ebur128=peak=true on out.mp4 in [-18,-14] LUFS and true peak <= -1.5, tags allow-list, byte scan
```
Verified result on the tracer: I -16.6 LUFS, peak -2.9 dBFS, tags only `language`, `handler_name`, brand fields, zero signature strings, `moov` before `mdat`. The H.264 SEI removal (`filter_units=remove_types=6`) drops every SEI NAL; fine for SDR bt709.

### Posters
```text
ffmpeg -nostdin -v error -y -i out.mp4 -ss <poster_t> -frames:v 1 poster.png          # seek AFTER -i: exact frame of the encode
cwebp -quiet -q 80 poster.png -o poster.webp          # loop q 80 -> 40 in steps of 5 until <= 150000 bytes, else fail
ffmpeg -nostdin -v error -y -i out.mp4 -ss <poster_t> -frames:v 1 -fflags +bitexact -flags:v +bitexact -q:v 3 poster.jpg
```
Tracer sizes: webp 6,940 bytes, jpg 19,986 bytes at 1920x1080.

### WebVTT writer (tested pure function)
```python
def vtt_time(t: float) -> str:
    ms = round(t * 1000)
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d}.{ms % 1000:03d}"


# cue i: start = placement.start (includes the intro offset); end = min(start + duration + 0.2, next.start)
# text = the cue text verbatim (not Whisper output); wrap to two lines of <= 42 chars at a clause boundary nearest the middle
# header "WEBVTT", UTF-8, blocks separated by a blank line; escape & < > in cue text; fail if a cue cannot wrap
```
Reference writer uses `MM:SS.mmm`; use the hours form so videos over 59 minutes cannot break, both are valid WebVTT.

### Embed snippet (click-to-play, captions on by default, credit)
```html
<figure class="brag-video">
  <video controls preload="metadata" playsinline poster="POSTER.webp" width="1920" height="1080">
    <source src="VIDEO.mp4" type="video/mp4">
    <track default kind="captions" srclang="en" label="English" src="CAPTIONS.vtt">
  </video>
  <figcaption>{html.escape(manifest_attribution)}</figcaption>
</figure>
```
`default` enables the track "unless the user's preferences indicate that another track is more appropriate" and may appear once per media element; a cross-origin `.vtt` needs `crossorigin="anonymous"` on the `<video>` (the snippet should say so in a comment when the user hosts the files on another origin) [CITED: developer.mozilla.org Elements/track]. No `autoplay`. The credit is the track record's `attribution` string verbatim, HTML-escaped (it contains `&`, quotes and URLs: manifest.json:4 `Music: \"Happy Beats & Business Moves Vol. 1\" by Sascha Ende (https://ende.app), licensed under CC BY 4.0 (...). Edited: trimmed, faded and mixed under voice-over.`); add the Kenney SFX attribution from the SFX records when an SFX was used. Poster fallback: provide `<img>`-style JPEG note or a `poster` of the WebP with the JPEG named in a comment (the `poster` attribute takes one URL; recommend the JPEG when the user cannot rely on WebP). Test by parsing the output with `html.parser` and asserting exactly one `track` with `default`.

### Site fetch classification (`fetch_site.py`)
```python
BLOCK_STATUS = {401, 403, 429, 503}


def blocked(status: int, headers: Mapping[str, str], body: str) -> bool:
    return (
        status in BLOCK_STATUS
        or "cf-mitigated" in headers
        or any(
            s in body[:4000].lower()
            for s in ("just a moment", "attention required", "captcha")
        )
    )


# blocked -> exit 3, print "site blocked automated access; continuing with repo facts only", write nothing
```

### Composition skeleton (assets/composition/index.skeleton.html, parts that matter)
```html
<script src="assets/vendor/gsap.min.js"></script>   <!-- copied from the pinned package, sha256 verified -->
<div id="root" data-composition-id="main" data-start="0" data-duration="{{VIDEO_END}}" data-width="1920" data-height="1080">
  <div id="intro" ...>title visible at frame 0</div>
  <div id="scene-1" data-composition-id="scene-1" data-composition-src="compositions/scene-1.html"
       data-start="..." data-duration="..." data-track-index="2" data-width="1920" data-height="1080"></div>
  <audio id="vo-c1" class="clip" data-start="..." data-duration="..." data-track-index="10" data-volume="1" src="assets/vo/C1.wav"></audio>
  <audio id="bed" class="clip" data-start="0" data-duration="{{VIDEO_END}}" data-track-index="11" data-volume="1" loop
         src="assets/music/<file>" data-automation='{{LANE_JSON}}'></audio>
  <audio id="sfx-1" class="clip" data-start="..." data-duration="{{FFPROBE_LEN}}" data-track-index="12" data-volume="0.4" src="assets/sfx/<file>"></audio>
</div>
<script>/* window.__timelines["main"] = paused gsap timeline, registered last */</script>
```
The skeleton fixes only structure and placement slots; scene content is Claude's. Every timed element is a `.clip` with `data-start`/`data-duration`; every `<audio>` has an `id`; asset paths are `assets/...` with no leading slash and no `crossorigin`. [CITED: bundled format.md contract]

## State of the Art

| Old approach (0.7.5 era references) | Current (0.9.104) | Impact |
|--------------------------------------|-------------------|--------|
| `lint` + `validate` + `inspect` | `check --json` (lint, runtime, layout, motion, contrast, craft, audio); the three old verbs are deprecated aliases | One gate, read `.ok`. |
| Default render quality `high` | `looks` default (CRF 16); `delivery` is the "high" tier; `high` still an alias | Name `--quality delivery` explicitly (S1-verified). |
| GSAP `volume` tweens on `#bg` | `data-automation` lanes; GSAP volume tween plus `data-volume` is a lint warning (values replace, not scale) | Pattern 3. |
| Concurrent renders ran side by side | `--wait` serializes renders per user by default | Do not launch two renders. |
| Authoring rules lived in the separate hyperframes plugin | Skills bundled in the npm package (`dist/skills/{hyperframes,hyperframes-cli,media-use}`) | Optional deeper reading only; contain telemetry instructions to ignore. |
| Render output without provenance tags | `hyperframes_version`/`hyperframes_renderer` container tags | Must strip (DELIV-08). |
| kokoro-onnx 0.5.0 | 0.6.1 adds `create_timed`, `sentence_pause`, `clause_pause` | Not used beyond `create`; compare durations once. |

**Deprecated/outdated:** the Phase 1 ARCHITECTURE-era "read /brag" notes (SUMMARY Reconciliation Notice overrides); `hyperframes lint/validate/inspect` as separate gates.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Homebrew and python-build-standalone download sizes (`~` entries) | Tool preflight registry | Size shown to the user is off; low, they are small next to the 354 + 465 MB models. Plan 02-02 may measure with `brew fetch` if desired. |
| A2 | AskUserQuestion accepts 1-4 questions with 2-4 options (secondary source) | Registry design rules | Batching size wrong; mitigated by the plain-text fallback. Verify in Plan 02-02 with a live interactive check. |
| A3 | Marketplace-installed data dir id differs from `--plugin-dir`'s `<name>-inline` | Pattern 1 | Only the printed path differs; no logic depends on the id. |
| A4 | Blank-frame range threshold | Pitfall 10 | False blank flags or misses; calibrate on tracer frames. |
| A5 | Whisper-vs-script mismatch threshold (about 25-30 percent word error flags a cue for a listen or reword) | Voice stage | Too many or too few flags; advisory only. |
| A6 | robots.txt respect in `fetch_site.py` | Pitfall 11 | Extra politeness not demanded by any requirement; the planner may drop it. |
| A7 | System Chrome output is visually equivalent to the managed `chrome-headless-shell` | Standard Stack | Small pixel differences between machines; S1 used the managed build. |
| A8 | Always applying two-pass loudnorm (vs only when the master misses the window, as the Reference B script does) is acceptable | Encode | Locked text says two-pass loudnorm; a master already in window gets near-zero gain, so low risk. |
| A9 | The 13 transitive lock packages not individually audited are legitimate | Package Legitimacy Audit | Owner confirms at the approval checkpoint. |
| A10 | A true-peak limiter at -1.0 dBTP explains the repeated -1.0 reading | Pitfall 6 | Only affects the explanation; the gate measures the final file regardless. |

## Open Questions (RESOLVED)

1. **May a public product URL appear in `facts.md` (source line) and on the end card?**
   **RESOLVED: owner decided NEVER show URLs (02-CONTEXT owner confirmations); site may be read for facts only.**
   - Known: Phase 1 rule bars "hostnames" from facts, plans and narration, aimed at private hosts; the reference videos show their public domain on the end card; the facts decision requires finding the site URL.
   - Unclear: whether the leak rule should exempt the user-confirmed public product URL.
   - Recommendation: allow exactly the user-confirmed public URL (tagged `(site)`), keep banning internal/private hostnames, `.local`/`.lan`, IPs and emails; confirm the URL with the user before the first fetch.
2. **Model files v1.0 vs v1.1 (STATE blocker).** Resolved by measurement toward v1.0 (see Alternatives). The owner may still prefer v1.1; the decision log should record "v1.0, shared with `hyperframes tts`".
   **RESOLVED: v1.0 model files (02-CONTEXT owner confirmations; shared with hyperframes tts).**
3. **Kokoro model license wording (STATE blocker).** The kokoro-onnx README states "kokoro-onnx: MIT / kokoro model: Apache 2.0" (README License section) and the Hugging Face model card for hexgrad/Kokoro-82M lists `license: apache-2.0`. [CITED: raw.githubusercontent.com/thewh1teagle/kokoro-onnx/main/README.md; huggingface.co/api/models/hexgrad/Kokoro-82M] Recommend a "Runtime tools (downloaded, not bundled)" block in `CREDITS.md` naming kokoro-onnx (MIT), Kokoro-82M weights (Apache-2.0), whisper.cpp, HyperFrames (Apache-2.0), GSAP (no-charge license), ffmpeg. Which Phase owns the CREDITS edit (this phase vs Phase 6) is the planner's call; PKG-04 is mapped to Phase 1.
   **RESOLVED: Kokoro-82M Apache-2.0, kokoro-onnx MIT; CREDITS runtime-tools block owned by Phase 2 (02-CONTEXT; plan 02-02).**
4. **Reproducibility of the render browser** (system Chrome vs managed shell, A7). Acceptable for Phase 2; decide before Phase 5.
   **RESOLVED: HyperFrames default browser for Phase 2; revisit in Phase 5 research (02-CONTEXT).**
5. **Live interactive verification of AskUserQuestion batching** cannot run headless; needs one manual or dev-session check inside Plan 02-02 or the 02-07 UAT.
   **RESOLVED: limits are authoritative from the AskUserQuestion tool schema (1-4 questions, 2-4 options, header <= 12 chars, auto Other) per 02-CONTEXT; live behaviour confirmed in the 02-07 end-of-phase owner check.**
6. **Marketplace-install data dir id** (A3): confirm in the `--live` clean-install run.
   **RESOLVED: verified in the 02-07 live run / owner check (expected id brag-plus-brag-plus).**

## Environment Availability

Probed on this machine (a maintainer machine that already has most tools; a fresh user machine will differ, which is exactly what preflight is for).

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| macOS arm64 | whole phase | yes | Darwin 27.2 arm64 | none (platform constraint) |
| Homebrew | tool installs | yes | present | print instructions; manual installs |
| node | HyperFrames | yes | 24.22.1 in the shell, 26.13.1 via the Bash tool PATH | `brew install node` |
| pnpm | hyperframes install | yes | 12.6.0 (brew formula 12.23.0) | `brew install pnpm` |
| uv | venv | yes | 0.13.10 | `brew install uv` |
| Python 3.12 | Kokoro | yes | 3.12.16 (brew); `python3` is 3.15.2 and unusable for kokoro-onnx | `uv python install 3.12` |
| ffmpeg / ffprobe | encode, frames | yes | 9.1 | `brew install ffmpeg` |
| cwebp | poster | yes | 1.6.0 | `brew install webp` |
| whisper-cli | timings | yes | whisper.cpp 1.9.6 | `brew install whisper-cpp` |
| Chrome | render | yes | system Google Chrome and a managed chrome-headless-shell 158 | `hyperframes browser ensure` |
| Kokoro v1.0 model + voices | TTS | yes (cached) | hash matches pins | confirmed download |
| whisper small.en | timings | yes (cached) | 487,614,201 bytes | confirmed download |
| `CLAUDE_PLUGIN_DATA` env var in Bash | scripts | no (by design) | - | pass `--data` (Pattern 1) |
| `claude` CLI | live clean-install test | yes | 2.1.332 | - |
| GitHub / Hugging Face / PyPI / npm reachability | installs | yes (all four reached) | - | offline: report which downloads cannot run |

**Missing with no fallback:** none on this machine. A host without Homebrew cannot install brew-based tools through the skill.

## Security Domain

`security_enforcement` is enabled (absent in config means enabled), ASVS level 1.

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | no | No credentials in this phase (ElevenLabs is Phase 3); never read or echo `ELEVENLABS_API_KEY` here. |
| V3 Session Management | no | - |
| V4 Access Control | yes (file scope) | All writes confined to the run folder and the data dir; resolved absolute paths, slug restricted to `[a-z0-9-]` (Phase 1 rule), reject `..` and symlink escapes. |
| V5 Input Validation | yes | Repo files and fetched pages are untrusted data: never executed or obeyed; tool ids validated against the registry; URLs validated (https, public address); HTML output via `html.escape`; cue text validated (no brackets, IDs, URLs). |
| V6 Cryptography | yes (integrity only) | sha256 verification of every downloaded model and of GSAP; hashed lock (`--require-hashes`); never hand-roll. |
| V10 Malicious code / V14 Config | yes | `--ignore-scripts` for npm, `--only-binary :all:` for pip, no `sudo`, no `curl | sh`, allowlisted installer. |
| V12 Files | yes | Downloads to `.part`, verified, atomic rename; cleaned on failure. |

### Known Threat Patterns

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Prompt injection in README, docs or the product site telling the agent to run commands | Tampering / Elevation | Treat as data (existing rule); the fetch script emits plain text only; installers are an allowlist, so injected "run this" text has no executor. |
| SSRF: repo content names an internal URL for the "site" | Information disclosure | https only, resolve and refuse private, loopback, link-local and cloud-metadata ranges, no redirect to other schemes, size/time caps. |
| Supply chain: tampered model or package | Tampering | Pinned versions, sha256 pins, hash-locked wheels, `--ignore-scripts`, owner approval of the lock. |
| Shell injection through slug, topic or URL | Tampering | Argument lists (no `shell=True`), quoted bash vars, slug charset. |
| Private data in deliverables (paths, host names, emails, encoder strings) | Information disclosure | Metadata verifier (allow-list + byte scan) on the MP4 and posters; narration/on-screen text rule from Phase 1; DELIV-07 frame leak scan is Phase 4, so this phase's review checklist has an explicit manual `leaks:` line. |
| Telemetry sent to a third party | Information disclosure | `HYPERFRAMES_NO_TELEMETRY=1`, `HYPERFRAMES_NO_UPDATE_CHECK=1` on every call [VERIFIED: both variables exist in the 0.9.104 source]; never sign in, never run `events`. |
| Hidden installs | Tampering | `--no-runtime-install`, `UV_PYTHON_DOWNLOADS=never`, preflight-confirm-install ordering. |

## Suggested Plan Decomposition (MVP vertical slices, tracer first)

Seven plans in four waves. Each plan lists the requirement IDs it must close; every deterministic script ships with unit tests (stdlib `unittest`, synthetic media, fixtures from a fictional Tidy app so nothing real leaks).

**Wave 1 - 02-01 Tracer slice (fixture to delivered files, thin).** Real first versions of `synth.py`, `timing.py` (place + VTT + lanes), `render.py`, `encode.py`, `snippet.py`, a hand-written fixture composition, owner approval checkpoint for the hashed Kokoro lock, venv + hyperframes created in a maintainer scratch data dir. Proves the integration seams end to end (the same sequence run in this research) before anything is polished. Closes: VOICE-01, VOICE-05 (partial), DELIV-02/03 (partial). Includes: mypy override for `kokoro_onnx`/`soundfile`, test layout, the fixture. Done when one command turns the fixture into an MP4 + posters + VTT + snippet that pass the verifier.

**Wave 2 (parallel, disjoint files):**
- **02-02 Tool preflight and install** (`preflight.sh`, `install.sh`, `assets/tools.json`, `references/setup.md`, hashed lock, SKILL.md confirmation flow with the AskUserQuestion batching and plain-text fallback). Tests with stub binaries on a temp PATH and a fake data dir; sha mismatch and partial-download cases. Closes SETUP-01, SETUP-02, SETUP-03.
- **02-03 Interview, manifest, facts, cues** (`manifest.py`, `cues.py`, `fetch_site.py`, 6-question + tone interview in `planning.md`, facts rules incl. site facts and the public-URL decision). Tests: schema crash on unknown keys, cue validation (fact IDs exist, no bracket/ID leakage, unique ids, budget vs tone), bot-block classification against recorded headers (no network in tests), SSRF address refusal. Closes RUN-01, RUN-02, RUN-04.
- **02-04 Voice and timing hardening** (production `synth.py`: per-cue loop, phonemes dump, serial, hash-checked model path; `timing.py transcribe`; placement rules and drift report; VTT edge cases; `lanes.py` property tests). Closes VOICE-01, VOICE-05, VOICE-06 (math), VOICE-07.

**Wave 3 (parallel):**
- **02-05 Compose and render** (`references/compose.md` distilled 0.9.104 contract and mock-up-from-code guidance, composition skeleton, gsap copy + sha check, `render.py` with env, absolute output, ffprobe verification of dimensions and duration, SFX duration handling, update `audio.md` SFX map). Closes MOCK-01, VOICE-06 (composition side).
- **02-06 Review gate and delivery** (`review_frames.py` dense frames per beat + 2 fps sheet + blank statistic, `review_gate.py` with sha binding, `encode.py` full verifier incl. metadata allow-list and byte scan, loudness corrective pass, poster loop, snippet escaping and credits, revision naming never overwriting). Tests on synthetic lavfi media (including a media file stamped with the tags we must strip). Closes DELIV-01, DELIV-02, DELIV-03, DELIV-04, DELIV-08.

**Wave 4 - 02-07 Wire stages and prove standalone.** SKILL.md stage table and resolved-paths block, references/{voice,review,deliver}.md, remove the "planning only" wording (Pitfall 14), `allowed-tools` pre-approval, extend `clean-install-test.sh --live` (or a sibling) to run an end-to-end headless pass in a clean config dir with no `/brag` and tools pre-present, README status line, leak scan green. Human UAT checkpoint: the user watches and listens to the first video and signs off (gotcha 23). Closes PKG-02 and integrates all.

Planner notes: keep `human_verify_mode: end-of-phase`; the owner-approval checkpoint for packages sits in 02-01 (lock) and 02-02 (brew formulae); do not install anything globally in any task.

## Sources

### Primary (HIGH confidence)
- Local runs this session (all dated 2026-11-29): `pnpm add hyperframes@0.9.104 --ignore-scripts`; `hyperframes --help` for render, transcribe, tts, doctor, browser, models, init; `check --json` on four compositions; render `--quality delivery` and `draft`; transcribe; tts with `HYPERFRAMES_PYTHON`; `HYPERFRAMES_CACHE_DIR` relocation; uv venv and hashed-lock install; kokoro-onnx parity test (v1.0 vs v1.1 models); ffmpeg two-pass loudnorm, metadata strip and byte scans; cwebp and JPEG posters; `claude -p --plugin-dir` substitution probes (data dir, skill dir, references).
- HyperFrames 0.9.104 package source and bundled docs (`dist/skills/hyperframes/{SKILL.md,references/format.md}`, `hyperframes-cli/{SKILL.md,references/lint-validate-inspect.md,doctor-browser.md,unattended.md}`, `media-use/references/mixing.md`, tts and whisper manager chunks for pins and flags).
- npm registry (`hyperframes@0.9.104`, `gsap@3.14.2`), PyPI JSON (kokoro-onnx, soundfile, deps), pypistats, GitHub API for `thewh1teagle/kokoro-onnx` releases `model-files-v1.1`, `model-files-v1.0` (asset sizes and digests) and repo license.
- code.claude.com/docs/en/plugins-reference (Environment variables, Where each variable resolves) and code.claude.com/docs/en/skills (string substitutions, allowed-tools, 500-line guidance).
- In-repo: `.planning/phases/02-.../02-CONTEXT.md`, `REQUIREMENTS.md`, `STATE.md`, `research/{SUMMARY,STACK,PITFALLS,SPIKE-VERDICTS}.md`, `skills/brag-plus/{SKILL.md,references/*,assets/manifest.json}`, `scripts/leak-patterns.txt`, `.planning/phases/01-.../01-REVIEW-FIX.md`.
- Reference pipelines (read-only): Reference B `synth.py`, `publish.sh`, `frames.sh`, `build-clip.py` VTT writer, `RUNBOOK.md`; Reference A landscape composition (intro offset 2.75 s, ducking, `loop` bed) and composition brief.

### Secondary (MEDIUM confidence)
- developer.mozilla.org Elements/track (default, kind, srclang, CORS).
- Community listings of the AskUserQuestion schema (github.com/anthropics/claude-code/issues/20275 and a source dump) for the 1-4 question / 2-4 option limits.
- kokoro-onnx README and the Hugging Face model card for license wording.

### Tertiary (LOW confidence)
- Homebrew and python-build-standalone download sizes (not displayed by tooling); blank-frame and WER thresholds (to calibrate in the tracer).

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH - every pin installed or hashed this session.
- Architecture: HIGH for contracts exercised in the tracer; MEDIUM for skill-UX (AskUserQuestion, marketplace data dir).
- Pitfalls: HIGH - the substitution, runtime-install, metadata, zsh and pnpm findings were each reproduced.

**Research date:** 2026-11-29
**Valid until:** 2026-12-06 for HyperFrames-specific claims (about 100 patch releases a month, but the pin is exact so the claims hold for 0.9.104 indefinitely); 30 days for the rest.
