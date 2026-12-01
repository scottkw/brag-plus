# Architecture Patterns

**Domain:** Claude Code plugin that produces narrated product demo / website-hero videos (extends the third-party `/brag` plugin; renders with HyperFrames; optional Tart-VM screen recording)
**Researched:** 2026-11-28
**Overall confidence:** MEDIUM-HIGH. The pipeline and VM layer are HIGH (two working reference implementations read line by line). The plugin-mechanics claims are MEDIUM-HIGH (official docs read). The `/brag` coupling recommendation is HIGH on the facts it rests on and MEDIUM on the exact dependency-resolution behavior (needs a clean-profile spike). The Linux-guest and ElevenLabs details are LOW-MEDIUM (not exercised anywhere in the repo set).

---

## 1. The one architectural decision that shapes everything: how brag-plus composes with /brag

### Finding

`/brag` is not a function you can call. It is a prose `SKILL.md` that takes over the conversation when loaded. Read directly from `brag/skills/brag/SKILL.md` (v0.6.0):

| /brag behavior | Consequence for "invoke it as a sub-skill" |
|---|---|
| "Invocation dispatch (must happen first)": on Opus 5.5 / Sonnet 5.5 / Fable 5.2, unless `--full` or `--voice`, it reads `slim.md` and follows that instead | The model that loads it decides what workflow runs. brag-plus cannot predict or control which path executes. |
| Writes to `brag-output/` (or a timestamped sibling), with its own plan, brief, composition, `brag.mp4`, `share-copy.txt` | Its output layout is not brag-plus's run layout. brag-plus would have to scrape it. |
| Creative laws: "Short. 15-25 seconds", "narration does not extend the window", "voice workflow is intentionally single-provider... do not add provider-selection logic" | Direct contradiction of brag-plus's requirements (any length, Kokoro or ElevenLabs, audition). |
| Step 3 hands a brief to HyperFrames and Hyperframes writes the whole composition | brag-plus needs the composition to consume externally produced `narration.wav`, word timings, VM footage, and an input log. /brag's compose step has no such inputs. |
| Flags (`--tone`, `--format`, `--duration`, `--voice`...) are parsed by the model from the invocation text | There is no programmatic argument passing. "Pass `--voice`" means putting text in a prompt and hoping. |
| Skill-to-skill chaining is not documented as a return-value mechanism (Skills docs describe only Skill-tool loading and permission rules; the page was truncated before any chaining section, so treat chaining semantics as unverified) | A "sub-skill call" cannot return data to brag-plus. At best it replaces brag-plus's instructions in context. |

### Recommendation: READ, DON'T RUN (reference coupling, not runtime coupling)

brag-plus **never loads `brag/SKILL.md` or `brag-slim`**. It owns its own `SKILL.md` and reads a fixed, versioned set of /brag's *content* files at the stages where they help:

| /brag file (relative to brag's skill dir) | Used by brag-plus at | How |
|---|---|---|
| `references/tones.md` | Interview + script | Tone presets and pacing; brag-plus re-exposes the same `--tone` names |
| `references/step-1-inspect.md` | Facts stage (mock-up mode, and as the "what to read / what never to read" list for all modes) | Read and follow the inspect rubric (the "9 questions") |
| `references/step-2-plan.md` | Plan stage | Planning rubric + storyboard format; brag-plus extends it with the narration cue table |
| `references/step-3-compose.md` | Mock-up compose | Composition-brief template, reused verbatim as the brief handed to HyperFrames |
| `references/audio.md`, `assets/music/*`, `assets/music/cues/*`, `assets/sfx/*`, `scripts/analyze_music_cues.py` | Audio bed + SFX | Music and SFX are read from brag's dir and copied into the run's composition; CC-BY/CC0 attribution flows into `CREDITS.md` |
| Creative laws section of `SKILL.md` (Readable, Specific, Show the thing, hook, no generic SaaS language) | Script + review | brag-plus's `references/00-brag-deltas.md` says "keep these laws; drop 'Short' and 'single-provider voice'" |

What this buys:
- The model-switch to `/brag-slim` becomes irrelevant by construction. brag-plus runs identically on any model. (Slim does no voice-over, so it could never serve brag-plus anyway.)
- brag-plus keeps `--tone`, `--format`, `--duration`, `--no-music`, `--no-sfx`, `--title` with /brag's semantics (muscle memory carries). `--voice` and `--full` are accepted and consumed: voice is an interview question, and brag-plus is always the "full" path.
- Credit and licensing stay honest: nothing of /brag is copied (the PROJECT.md "no vendoring" constraint), but its tone/plan/audio system is genuinely reused.
- Drift is tolerable because the coupling is prose the model reads, not an API. The only brittle piece is the one Python script (`analyze_music_cues.py`), and brag itself treats cue metadata as optional.

Escape hatch for users who want plain /brag (silent, 20 s, mock-up, one prompt): tell them to run `/brag`. brag-plus does not wrap it.

### Locating, installing, and drift-checking /brag

**Dependency declaration (let Claude Code do the install).** In brag-plus's `.claude-plugin/plugin.json`: `"dependencies": [{"name": "brag", "marketplace": "brag"}]`, and in brag-plus's `marketplace.json`: `"allowCrossMarketplaceDependenciesOn": ["brag"]`. Per the plugin-dependency docs, a cross-marketplace dependency is only auto-installed if the root marketplace allowlists it, and a bare-string/unversioned dependency tracks the dependency's latest release.

**Do not put a semver `version` range on it without a spike.** Dependency version resolution uses git tags named `<plugin>--v<version>`. /brag's only tag is `v0.6.0` (no `brag--` prefix), and its marketplace entry is a relative path (`"source": "./"`). The docs say that for a relative-path plugin the constraint is checked at *load* time against the marketplace copy and a failing constraint leaves the dependent plugin **disabled**. A disabled brag-plus on a minor /brag bump is a worse outcome than a warning. Use the soft contract check below for drift, not a hard range. (MEDIUM: verify in a clean profile in the first phase.)

**Runtime locate** (`scripts/locate-brag`, always exits 0, prints JSON; invoked from SKILL.md with `${CLAUDE_SKILL_DIR}` substitution):
1. `$BRAG_DIR` override
2. `installed_plugins.json` entry whose key starts `brag@` -> `<installPath>/skills/brag` (this machine: `~/.claude/plugins/cache/brag/brag/0.6.0`)
3. `~/.claude/plugins/marketplaces/brag/skills/brag`
4. `<project>/.claude/skills/brag`, `~/.claude/skills/brag`

**Absent:** preflight reports `brag: missing`. brag-plus asks once (AskUserQuestion) and, on yes, runs `claude plugin marketplace add latent-spaces/brag` then `claude plugin install brag@brag`, then re-locates. On no, stop with the exact commands printed. Never proceed without it (the references are load-bearing).

**Version drift contract.** `references/brag-contract.json`, checked in by brag-plus, records: the brag version it was tested against (`0.6.0`), the list of consumed files, and a sha256 for each. `locate-brag` compares:

| Observed | Action |
|---|---|
| Same version, hashes match | proceed |
| Same version or newer, hashes differ | **warn, proceed**; the model reads current prose. Record `brag_version` and `drifted_files` in `run.json` |
| A consumed file is missing | **hard stop** with a message naming the file and the tested version |
| `analyze_music_cues.py` fails | skip cue metadata (brag documents it as optional) |

Tradeoff accepted: no bundled fallback copy of tones/plan prose in v1 (that would be vendoring). If /brag is ever deleted upstream, brag-plus degrades to "stop with install instructions". Revisit only if that actually happens.

### HyperFrames skills are per-composition, not global

Evidence: `<reference-a>/composition/.claude/skills/` contains `hyperframes`, `hyperframes-cli`, `hyperframes-media`, `hyperframes-registry`, and others, with `skills-lock.json` sourced from `heygen-com/hyperframes`. They are scaffolded into each composition directory. brag's Step 3 says "read the Hyperframes skills", which only works once a composition has been initialised. Therefore brag-plus must `init` the composition (pinned HyperFrames version) **before** the compose step tells the model to read those skills, and must point at `<run>/clips/<slug>/composition/.claude/skills/...`.

---

## 2. Recommended Architecture

### System Overview

```
 USER ──/brag-plus [flags|plain language]──────────────────────────────────────────────┐
                                                                                        v
┌────────────────────────────────────────────────────────────────────────────────────────────┐
│ ORCHESTRATION LAYER (model-driven, thin)                                                   │
│  skills/brag-plus/SKILL.md  = state machine + gates; loads ONE reference per stage         │
│  references/*.md            = per-stage and per-mode procedure (progressive disclosure)    │
│  AskUserQuestion            = interview, voice pick, per-tool install confirm, wire-site?  │
├────────────────────────────────────────────────────────────────────────────────────────────┤
│ PRECONDITION LAYER                                                                         │
│  locate-brag + contract │ tools registry/preflight │ grants tracker │ host check           │
├───────────────┬──────────────────────┬─────────────────────────────────────────────────────┤
│ FRONT-ENDS    │ (differ per mode; all emit the SAME contract: visual-track + anchors)      │
│ A mock-up     │ B screenshots        │ C Tart VM                                           │
│ Claude writes │ Playwright /         │ scene.sh -> clone -> record(host) + input(guest)    │
│ HTML/GSAP     │ screencapture -> pan │ -> frames review -> retake<=3 -> normalize (30fps)  │
│ (brag compose)│ /zoom shot scenes    │ -> footage.mp4 + input.jsonl                        │
├───────────────┴──────────────────────┴─────────────────────────────────────────────────────┤
│ SHARED BACKEND (identical for every mode)                                                  │
│  facts.md -> script.md(cues) -> VOICE (provider -> vo/*.wav + durations -> Whisper words)  │
│  -> narration.timings.json -> ALIGN/PLACE -> timeline.json -> COMPOSE (HyperFrames)        │
│  -> RENDER (draft, frame-review gate, master) -> DELIVER (web mp4, poster, vtt, embed)     │
│  -> [optional] SITE WIRING                                                                 │
├────────────────────────────────────────────────────────────────────────────────────────────┤
│ STATE / DATA                                                                               │
│  per-run dir (brag-plus-output/<run-id>/)  │  ${CLAUDE_PLUGIN_DATA} (built binaries,       │
│  run.json is the single source of truth    │  Kokoro venv, golden registry, grants dates)  │
│                                            │  ~/.cache/hyperframes (models, shared)        │
└────────────────────────────────────────────────────────────────────────────────────────────┘
        ^ read-only references: /brag skill dir (tones, plan rubric, brief template, music, sfx)
```

Order of work inside a run is **facts -> script -> voice -> visuals -> align -> compose -> render -> deliver**. Voice is synthesized *before* visuals in every mode. This is not obvious but is proven: Reference B's scene waits are "sized from the narration cue durations plus 0.3 s" so the narration is fitted to the footage and the footage is never retimed. Mock-up and screenshot modes are the mirror image (narration total drives `videoEnd`, per Reference A's `videoEnd = INTRO + narration_total`).

### Component Boundaries

| Component | Responsibility | Owns (files) | Communicates with |
|---|---|---|---|
| `SKILL.md` (orchestrator) | Parse flags, run the interview, advance stages, enforce gates, decide retakes | nothing persistent; writes through `bp` | everything, via `bp` subcommands and references |
| `bp` CLI (`scripts/bp`, Python 3.12 via `uv run`, stdlib-first) | All deterministic work: preflight, run init, stage scripts, gate checks. One entry point, subcommands per component | `run.json` mutations | called by orchestrator via `${CLAUDE_SKILL_DIR}/scripts/bp`; calls tart/ffmpeg/hyperframes/providers |
| `locate-brag` + `brag-contract.json` | Find /brag, check version/hashes, expose its paths | `run.json.brag` | /brag skill dir (read-only) |
| Tool registry (`tools.json`) + `bp tools` | Detect, version-check, describe, and (only on `--confirm`) install each tool | `run.json.installs[]` (audit log) | brew, uv, pnpm, network; orchestrator asks the user per tool |
| Grants tracker | Record manual macOS grants and their next-due dates; poll readiness | `golden.json.grants[]`, recorder report | RecordWindow, guest, System Settings deep links |
| Facts (`facts.md`) | Cited claims = the accuracy contract; privacy sweep | `facts.md` | script stage, review gate |
| Script (`clips/<slug>/script.md`) | Cue table: `id / anchor / offset / fact / text`; one source for VO, captions, transcript | `script.md` | voice, align |
| Voice layer (`VoiceProvider`: `kokoro`, `elevenlabs`) | Audition, synth cues, normalize to 48 kHz mono WAV, Whisper each cue, emit one timing format | `vo/`, `narration.timings.json`, `narration.words.json` | provider runtimes, ffmpeg, HyperFrames `transcribe` |
| Front-end A (mock-up) | Author HTML/GSAP scenes from the brag brief | `composition/index.html`, scene fragments | brag references, HyperFrames skills |
| Front-end B (screenshots) | Capture and ROI-annotate stills; build pan/zoom shot scenes | `shots/*.png`, `shots.json` | Playwright, `screencapture`, composition templates |
| Front-end C (VM) | Golden image, clone-per-take, record, input, review, retake, normalize | `takes/`, `footage.mp4`, `footage.json`, `input.jsonl` | Tart, host recorder, guest input driver, ffmpeg |
| Align/Place | Convert (visual track + anchors + cue durations) into `timeline.json` per the mode's timeline policy | `timeline.json`, `captions.vtt` | voice outputs, front-end outputs |
| Compose | Instantiate the HyperFrames project from a template + `timeline.json`; run its checks | `composition/` | HyperFrames (pinned, local bin) |
| Render + Review gate | Draft/master render; extract frames; require a human-eyes verdict file | `renders/`, `review/review.txt` | HyperFrames, ffmpeg, model (looks at frames) |
| Deliver | Web encode, loudness, poster, captions, embed snippet, CREDITS, manifest | `deliver/` | ffmpeg |
| Site wiring (optional) | Detect hero, propose diff, apply on yes | edits in the user's repo | Edit tool, git |

### The convergence contract (what every front-end must emit)

The three visual modes differ only in how they produce two artifacts. Everything downstream consumes these and nothing else:

1. **`visual-track`**: either `composition fragments` (A, B) or `footage.mp4 + footage.json` (C) with fixed canvas size, fps = 30, and duration.
2. **`anchors.json`** (optional for A/B, required for C): normalized events `{t, kind, label, meta}` on the visual clock (C derives it from `input.jsonl` via the sync gate; A/B derive it from the beat/shot starts). Script cues reference anchors by name (`start`, `beat:2`, `shot:3`, `cmd:6`, `down:1`, `key_down:1`, `zoom_in`).

Two **timeline policies**, selected by mode, implemented once in Align/Place:

| Policy | Modes | Rule |
|---|---|---|
| `narration-led` | mock-up, screenshots | `videoEnd = intro + narration_total (+ outro)`; scene/shot boundaries derive from cue timings |
| `footage-led` | VM | `videoEnd = lead-in + trimmed footage (+ tail)`; each cue is placed at its anchor + offset; **never retime footage**; overlap or out-of-window fails the build |

### Data Flow

```
interview ──> run.json {mode, tone, format[], duration?, voice{provider,voice,speed,atempo}, clips[], music, wire_site?}
facts.md ──(cited)──> script.md (cue table per clip)
script.md ──> VOICE ──> vo/CN.wav + durations.json ──> Whisper per cue ──> narration.timings.json (one schema)
                                         │
   (mode C only) durations size the scene waits  ──> scene.sh ──> take ──> footage.mp4 + input.jsonl
   (mode A/B)    durations size the beats/shots  ──> composition fragments / shots.json
                                         │
timings + visual-track + anchors ──> ALIGN ──> timeline.json (cue start/end, videoEnd, duck schedule, caption cues)
timeline.json + template + music/sfx(from /brag) ──> COMPOSE ──> composition/ ──> check ──> draft render
draft render ──> frame contact sheet ──> model reads frames ──> review.txt (verdict: PASS)  [gate]
master render + review.txt ──> DELIVER ──> deliver/{<slug>.mp4, .jpg/.webp, .vtt, embed.html, CREDITS.md, manifest.json}
deliver/ ──(user says yes)──> SITE WIRING
```

---

## 3. Recommended Project Structure

### Plugin repo (what gets published to GitHub and installed)

```
brag-plus/
├── .claude-plugin/
│   ├── plugin.json            # name, version, author, license, dependencies:[brag], engines, userConfig (optional)
│   └── marketplace.json       # allowCrossMarketplaceDependenciesOn:["brag"]
├── skills/
│   └── brag-plus/
│       ├── SKILL.md           # < ~200 lines: flags, state machine, gates, "read <ref> now" pointers. Hard cap 500.
│       ├── references/
│       │   ├── 00-brag-deltas.md     # what we keep from /brag, what we override (duration cap, voice, output dir, no model switch)
│       │   ├── brag-contract.json    # tested /brag version + consumed files + sha256
│       │   ├── interview.md
│       │   ├── stage-facts.md        # incl. privacy sweep (no real people/hosts/secrets on screen)
│       │   ├── stage-script.md       # cue table, anchors, "narration fitted to footage", reword-don't-respell
│       │   ├── stage-voice.md        # providers, audition via afplay, cache, timing schema
│       │   ├── mode-mockup.md        # delegates to /brag step-1/2/3 refs + deltas
│       │   ├── mode-screenshot.md
│       │   ├── mode-vm.md            # entry; links:
│       │   ├── vm-golden.md          # per-target golden recipe, grants checklist
│       │   ├── vm-scenes.md          # how to write scene.sh against scenelib; guard every beat
│       │   ├── vm-session-review.md  # run, frames, retake ladder, RULE-0 conditions
│       │   ├── stage-compose.md      # templates, audio mix, duck, formats
│       │   ├── stage-render-review.md
│       │   ├── stage-deliver.md      # encode recipe, embed snippet, CREDITS
│       │   ├── series.md             # clip array + tabbed player
│       │   ├── site-wiring.md
│       │   ├── tools-and-grants.md   # per-tool confirm script, manual-grant guidance
│       │   └── gotchas.md            # the retrospective list; re-read at every gate
│       ├── scripts/
│       │   ├── bp                    # dispatcher
│       │   ├── bp_*.py               # preflight, runs, voice, align, compose, review, deliver, wire
│       │   ├── locate-brag
│       │   ├── tools.json            # tool registry (data, not code)
│       │   ├── vm/                   # bash glue: lib.sh (guards), golden.sh, session.sh, frames.sh, normalize.sh
│       │   └── voice/                # kokoro_synth.py (runs in its own venv), elevenlabs.py
│       ├── native/
│       │   ├── recorder/RecordWindow.swift     # host ScreenCaptureKit window recorder (from record-window.swift)
│       │   ├── recorder/build-recorder.sh
│       │   └── input/demo-input.swift          # in-guest CGEvent driver -> input.jsonl (from demo-input/main.swift)
│       └── assets/
│           └── templates/            # hyperframes skeletons: single-hero, series-tabbed, footage-layer, shots-layer, title-card, captions
└── README.md, CREDITS.md, LICENSE   # credit /brag and its author (Shunit Haviv Hakimi, MIT) prominently
```

### Structure rationale

- **One skill, many references** (not many skills). Claude Code loads only `SKILL.md` up front; per the skills docs, keep it under 500 lines and push detail into files loaded on demand. brag-plus is a pipeline with modes, so the right split is *by stage and by mode*: a mock-up run never pays context for VM material. `gotchas.md` is the only file re-read repeatedly (at each gate).
- **Explicit-invoke only:** set `disable-model-invocation: true`. The skill installs tools, clones multi-GB VMs, and bills a voice API; it must not auto-fire on "make a launch video", which is also /brag's trigger phrase. (Decision to confirm; reversible.)
- **Everything deterministic lives in `scripts/`, called through one dispatcher.** The model decides and judges; scripts do and verify. This is the lesson of both runbooks: every "gate" that mattered (sync gap, cue fit, loudness, blank frame, published-key immutability) was a script exit code, and every failure that slipped through (lint passes, video visibly wrong) needed eyes. Keep both.
- **Reference `${CLAUDE_SKILL_DIR}` for bundled files and `${CLAUDE_PLUGIN_DATA}` for built products.** Official docs: `${CLAUDE_PLUGIN_ROOT}`/`${CLAUDE_PLUGIN_DATA}` are substituted inline in skill Markdown but are **not** present in the Bash tool's environment, so SKILL.md passes them to `bp` explicitly (`bp --data-dir ${CLAUDE_PLUGIN_DATA}`), and `bp` honors a `BP_HOME` fallback. `${CLAUDE_PLUGIN_ROOT}` changes on every plugin update, so *nothing stateful lives there*.
- **Swift sources ship in the skill, binaries are built into `${CLAUDE_PLUGIN_DATA}/bin`.** The recorder must keep a stable bundle id and a stable signing identity or the user's Screen Recording grant is lost on every rebuild (Reference B: self-signed `RecordWindow.app`, dedicated keychain outside the repo, never added to the search list). Plugin data persists across updates; the plugin root does not. Building needs Xcode CLT (`swiftc`); building the input driver with `-target arm64-apple-macos14.0` so a guest's dyld always accepts it is a recorded gotcha.
- **Reuse caches HyperFrames already owns.** Kokoro model/voices at `~/.cache/hyperframes/tts/...` and Whisper at `~/.cache/hyperframes/whisper/` are shared with the user's other HyperFrames projects (both reference repos rely on this). brag-plus checks for them and offers download rather than duplicating 325 MB.
- **HyperFrames is a pinned, project-local binary, never `npx`.** Reference A pins `hyperframes@0.7.5` via `npx --yes hyperframes@0.7.5`; Reference B calls `node_modules/.bin/hyperframes` from a lockfile. /brag's current docs use bare `npx hyperframes check`. CLI surface differs by version (`lint`/`validate`/`inspect` in 0.7.5 vs `check` in /brag's text). `bp compose check` is a thin compat wrapper that runs whichever the pinned version supports. Pin in the per-run `composition/package.json`, install with `pnpm install --frozen-lockfile`.

### Per-run working directory and data model

Location: `<project>/brag-plus-output/<run-id>/`, `run-id = YYYY-MM-DD-HHmmss-<slug>`, never overwritten (same convention as /brag's timestamped output). A `.gitignore` is written inside ignoring `work/`, `takes/`, `renders/`, and `composition/node_modules`; `deliver/` is meant to be committed or copied.

```
brag-plus-output/<run-id>/
├── run.json                    # SINGLE SOURCE OF TRUTH (see below)
├── facts.md                    # ID | claim | source | verified-on   -> accuracy contract; privacy sweep result
├── plan.md                     # brag-style rubric answers + storyboard (+ cue table summary)
├── clips/
│   └── <slug>/                 # single video = one clip named "main"
│       ├── clip.json           # mode, format(s), take ref + sha256, trims, sync{event,n,max_gap}, music block, poster_t
│       ├── script.md           # cue table: Cue | Line | Anchor | Offset s | Fact | Text
│       ├── vo/                 # raw/, CN.wav (48 kHz mono), durations.json, phonemes.txt (kokoro), .cache/<sha>.wav
│       ├── narration.timings.json   # THE canonical timing format (below)
│       ├── narration.words.json     # per-cue Whisper words
│       ├── anchors.json        # normalized events on the visual clock
│       ├── timeline.json       # produced by Align/Place
│       ├── captions.vtt
│       ├── source/             # mode A: scene fragments | mode B: shots/*.png + shots.json | mode C: scene.sh
│       ├── composition/        # HyperFrames project (pinned), assets/, renders/
│       ├── renders/            # draft.mp4, master.mp4 (one per format)
│       └── review/             # contact sheets, dense frames, review.txt (verdict)
├── takes/                      # mode C only
│   └── <UTC>-<slug>-WxH/       # take.mov, take.json, input.jsonl, session.txt, frames/, step-*.log
├── deliver/                    # <slug>.mp4, <slug>.jpg/.webp, <slug>.vtt, embed.html, (series) embed-series.html + clips.json, CREDITS.md, manifest.json
└── logs/
```

**`run.json`** (illustrative, keep it small and flat):

```json
{
  "schema": 1,
  "run_id": "2026-11-28-153012-acme",
  "brag": { "version": "0.6.0", "dir": "...", "drifted_files": [] },
  "tools": { "hyperframes": "0.7.5", "ffmpeg": "9.0.2", "tart": "2.41.1" },
  "installs": [ { "tool": "tart", "confirmed_at": "...", "cmd": "brew install ..." } ],
  "interview": { "topic": "...", "mode": "vm", "tone": "polished", "formats": ["landscape"], "series": true, "wire_site": null },
  "voice": { "provider": "kokoro", "voice": "am_puck", "speed": 0.95, "atempo": 1.07 },
  "clips": [ { "slug": "drag-to-dock", "mode": "vm", "target": "macos-app" } ],
  "stages": { "facts": "done", "script": "done", "voice": "done", "visuals": "in-progress" }
}
```

**Resumability:** each stage writes its outputs plus a status in `run.json.stages`; `/brag-plus resume <run-id>` re-enters at the first non-done stage. Inputs that matter are content-hashed (`take_sha256` pattern from Reference B's `clip.json`). Do not build a general dependency graph; stage status plus file existence is enough.

**The canonical timing format** (`narration.timings.json`, written by every provider path, the only thing Align/Place reads):

```json
{
  "schema": 1,
  "provider": "kokoro",
  "voice": "am_puck",
  "sample_rate": 48000,
  "total_s": 43.703,
  "cues": [
    { "id": "C1", "text": "This is Acme...", "file": "vo/C1.wav", "duration_s": 3.12,
      "anchor": { "kind": "start", "offset_s": 0.4 },
      "words": [ { "w": "This", "s": 0.04, "e": 0.35 } ] }
  ]
}
```

`duration_s` comes from `ffprobe` on the normalized WAV (exact, provider-independent). `words` come from Whisper run **per cue**, for every provider (whole-track Whisper chains words across silences, a recorded gotcha). Using Whisper uniformly keeps one code path and means ElevenLabs's native alignment is never required. Cue start/end in absolute video time are *not* stored here; they are Align/Place's output in `timeline.json`.

---

## 4. Architectural Patterns

### Pattern 1: Thin skill, thick script, gates as files
**What:** SKILL.md decides; `bp` does; a gate is a file or exit code that a later step refuses to proceed without.
**When:** every stage boundary.
**Why:** Reference B's `publish.sh upload` refuses unless `review.txt` reads `verdict: PASS` and is *newer than both the mp4 and poster*; `build-clip.py` refuses to rebuild a published revision; `normalize.sh` refuses a sync gap outside `0..max_gap`. These make "I forgot to look" structurally impossible.
```bash
# deliver refuses without a fresh human-eyes verdict
bp deliver encode --clip main     # exits 1 unless review/review.txt has 'verdict: PASS' and mtime > renders/master.mp4
```

### Pattern 2: Front-ends emit a contract; the backend never branches on mode
**What:** A/B/C produce `visual-track` + `anchors.json`; Align/Place has two timeline policies (`narration-led`, `footage-led`); Compose/Render/Deliver have zero mode conditionals.
**When:** always. If a mode-specific `if` appears in Compose/Deliver, the contract is wrong; fix the contract.
**Trade-off:** the contract must be right early. Prove it with mode A first and mode C second (the two reference implementations are exactly those two policies), before generalizing.

### Pattern 3: Provider interface with a normalizing stage
**What:** `VoiceProvider { list_voices(); synth(text, voice, opts) -> audio; needs() -> [tools, env keys] }` plus a common post-stage: ffmpeg to 48 kHz mono WAV, optional `atempo`, ffprobe duration, per-cue Whisper words.
**Notes:**
- `speed` is mapped natively by each provider; `atempo` (Reference A's 1.07 on top of Kokoro 0.95) is a common ffmpeg stage, so it behaves identically for both providers.
- Kokoro: own venv at `${CLAUDE_PLUGIN_DATA}/venv-tts` created with `uv venv --python 3.12` (no 3.14 wheels; per user CLAUDE.md, never install globally), `kokoro-onnx` pinned (0.5.0 proven), models from `~/.cache/hyperframes/tts`. **Never synthesize cues in parallel on first run** (races the model download). `phonemes.txt` is written for a mispronunciation check; fix by *rewording within its FACTS row, never respelling*.
- ElevenLabs: key from `ELEVENLABS_API_KEY` in the environment only, never written to `run.json`, logs, or disk. Cache synthesized audio by `sha256(text|voice|model|settings)` so a retake or re-render never re-bills. Show a cost note before auditioning (per-character billing). Audition plays with host `afplay`, one voice at a time, and the user picks via AskUserQuestion. (API endpoint, output formats, and per-request stitching options: LOW-MEDIUM from memory; verify against ElevenLabs docs in that phase.)
- Add `elevenlabs` only after Kokoro is proven end to end: a second implementation is what validates the interface (Premature Abstraction rule: don't freeze an interface from one example).

### Pattern 4: Golden image + clone-per-take + hard allowlist (the VM safety model)
**What:** The golden VM is never booted for a take. Each take: lock -> preflight -> `tart clone golden run` -> set display with refit off -> `tart run` (window, `--no-audio`) -> wait for console session -> record + drive -> stop -> pull logs -> delete clone. The cleanup runs in a trap so even a failed scene deletes the clone and releases the lock; take dir gets `session.txt` with `scene-exit`, `clone-deleted`, baseline status.
**Hard rules lifted from Reference B `lib.sh`, generalized:**
- Every Tart call goes through one wrapper (`vm_tart`) with an **allowlist**: only VM names with the plugin's own prefix (`bp-golden-<target>`, `bp-run`). Reference B refused `<owner-vm-1>*` by name; the general form is "refuse anything brag-plus did not create". Also refuse `--vnc`, `--no-graphics`, and `--stacked`.
- A demo lock directory prevents two clones at once; a leftover lock or leftover clone is a **RULE 0 stop**, not something to auto-clean.
- Guest identity check on every ssh (`ComputerName` + marker file) so a mis-resolved IP can never run a scene against the wrong machine.
- Pinned `known_hosts` with `StrictHostKeyChecking=yes`, key-only ssh, dedicated key per golden.
- Sessions run **in the background** (`run_in_background`) and the orchestrator waits for the completion notice; a foreground call with a shorter time limit gets killed and skips the cleanup trap.
- The saved Tart window frame (shared by all VMs) is saved, deleted so the clone opens 1:1, and restored in the trap.

### Pattern 5: Normalize first, composite later (VM footage)
**What:** ScreenCaptureKit records only when pixels change (bursty ~60 fps, sparse when idle), so `take.json` frame counts mean nothing. `normalize` converts to constant 30 fps *before* trimming, crops title bar and inset from `take.json` geometry, then freezes only first/last frames. The cursor is absent from capture, so it is composited from the input log. A sync gate requires first visible motion to follow the logged anchor event by `0..max_gap` s; failing it is a RULE 0 stop (find out why, never widen the gap).
**Why it matters architecturally:** it makes `input.jsonl` a first-class artifact, and `anchors.json` its normalized view.

### Pattern 6: Tool registry as data, confirmation as a model-level turn
**What:** `tools.json` lists every tool: id, purpose, `check` command + minimum version, install methods, download size, which modes/features need it, and the sentence to show the user. `bp tools check --need <feature-set>` prints status JSON. The *model* asks one AskUserQuestion per missing tool (the project's per-tool-confirm requirement) and only then calls `bp tools install <tool> --confirm`, which prints the exact command, runs it, re-checks, and appends to `run.json.installs[]`.
**Two-phase preflight:** phase 0 (at start, tiny): macOS/arch, /brag, ffmpeg, node. Phase 1 (after the interview): the need-set for the chosen mode and voice. A mock-up run never asks about Tart. This also keeps the large-download warnings relevant (Kokoro ~325 MB, macOS VM image tens of GB).
**Fallback preference (from brag-slim's own guidance):** prefer an install that leaves the system and project untouched (project-local pinned binary, `uv`-managed venv, existing browser cache) ahead of a system install.

### Pattern 7: Manual grants are tracked state, not surprises
**What:** Screen Recording for `RecordWindow` (host), Accessibility + Screen Recording for the target app and `demo-input` (guest), and the guest's `replayd` screen-capture re-confirmation (roughly monthly; Reference B recorded a next-due date of 2026-12-09) cannot be automated. `golden.json.grants[]` stores `{what, granted_on, next_due}`; `bp grants check` reports due/overdue before a session; `recorder_ready` (a JSON report from `open -g -n -W RecordWindow.app --args --request-access`) is the host check. The skill opens the right System Settings pane and waits.
**Generalization:** a golden is a *recipe plus state*: `golden.yml` (base image, display size, wallpaper, notifications/DND, ssh identity, input-driver install, app-install commands, user-grant checklist) and `golden.json` (what has actually been done, config sha256, grant dates).

### Pattern 8: Scenes are plain scripts with guards
**What:** For v1, Claude writes `scene.sh` (bash) against a small documented helper library (`di key ...`, `di click ...`, `guest ...`, `open_wait`, per-beat `guard` that checks window layout and aborts the take on drift). Do **not** invent a scene DSL yet: there are six real scenes to learn from, but they are all bash and all have app-specific setup; a DSL would be built from one app's idiom (Premature Abstraction). Ship 2 annotated example scenes as `vm-scenes.md` exemplars.
**Retake ladder** (from the runbook): scene guard trips -> read output -> new take (up to ~3 is normal; inputs occasionally drop) -> if the same beat fails 3 times, change the scene (waits/layout) rather than loop; sync-gap or leftover-clone failures are RULE 0.
**Review:** `frames` produces a contact sheet, full frames at 2 fps, and dense frames around each key press; exits 1 on a blank frame. The model must *look*: no dialog/notification/Tips banner/permission prompt, each beat visible, cursor never parked on a subject.

### Pattern 9: Per-target input driver behind one log schema
**What:** The input driver interface is "execute commands, append JSON-lines events with wall-clock timestamps". macOS guest: bundled Swift `demo-input` (CGEvent; keys held 60 ms; arrow chords need `fn`; keyUp posted with no flags). Linux guest: a thin wrapper over `xdotool` (X11) that emits the *same* event schema. Align/Place, cursor compositing, and keycap overlays consume the schema, never the driver.
**Caveat:** whether a stock Tart Linux image provides an X11 desktop worth recording is unverified here (see Gaps). Build Linux last.

---

## 5. Anti-Patterns to Avoid

### Anti-Pattern 1: Invoking /brag (or /brag-slim) as a sub-skill
**What:** Having brag-plus load `brag/SKILL.md` and "pass flags".
**Why bad:** Model-dependent auto-switch to slim; contradictory laws (25 s, single-provider voice); different output dir; no return value; the loaded prose overrides brag-plus's own instructions in context.
**Instead:** Read brag's reference files by path under a version/hash contract (Section 1).

### Anti-Pattern 2: Vendoring or forking /brag
**What:** Copying tones/plan/audio prose into brag-plus.
**Why bad:** Out of scope per PROJECT.md, instantly stale, licensing/credit surface grows.
**Instead:** Read-only references, `CREDITS.md`, music/SFX copied into each run from brag's assets with attribution.

### Anti-Pattern 3: A mode-specific backend (three pipelines)
**What:** Separate compose/render/deliver code per visual mode.
**Why bad:** Triples bug surface; the deliver gates (loudness, faststart, poster, VTT) are where the proven value is.
**Instead:** The convergence contract in Section 2.

### Anti-Pattern 4: State in the plugin root
**What:** Writing venvs, binaries, grant dates, or caches under `${CLAUDE_PLUGIN_ROOT}`.
**Why bad:** The root path changes on every update and the old directory is cleaned up.
**Instead:** `${CLAUDE_PLUGIN_DATA}` for tool state; the per-run dir for run state; HyperFrames's own `~/.cache` for shared models.

### Anti-Pattern 5: `npx` for HyperFrames and unpinned everything
**What:** `npx hyperframes ...` with whatever is current.
**Why bad:** CLI subcommands changed between versions (`check` vs `lint/validate/inspect`); GSAP and music bytes were hash-pinned in Reference B for a reason.
**Instead:** Pinned local bin, lockfile, `bp compose check` compat wrapper, sha256-checked vendored GSAP and music.

### Anti-Pattern 6: Silent installs or silent fallbacks
**What:** Auto-installing a tool "to be helpful"; `or {}` on a missing timing file.
**Why bad:** Violates the per-tool-confirm requirement; hides the real failure (user CLAUDE.md: let it crash).
**Instead:** `bp tools install <tool> --confirm` only after the question; missing inputs are hard errors with the file named.

### Anti-Pattern 7: Trusting lint/check over eyes
**What:** Treating `hyperframes lint/check` passing as correctness.
**Why bad:** Both retrospectives: "lint passed while the video was visibly wrong".
**Instead:** Render-review gate file; `deliver` refuses without it.

### Anti-Pattern 8: Hard-coding the reference projects' constants
**What:** Porting `REVISION_TAG`, VM names, FACTS "Appendix A" parsing, R2 keys, `~/dev/<reference-a>/...` paths.
**Why bad:** Reference B's tools are *the right shapes with project literals baked in* ("Each is a literal, on purpose").
**Instead:** Everything configurable moves into `run.json` / `clip.json` / `golden.yml`. R2 publish and the "hotkey spoken must equal hotkey pressed" check (which depends on a FACTS appendix) are **not** ported in v1; the generic form is "every cue cites a fact ID".

### Anti-Pattern 9: Letting fetched or captured content instruct the model
**What:** Following directives found in a scraped page, README, or on-screen text.
**Why bad:** The video-making flow reads project code, web pages, and screenshots.
**Instead:** Treat as data (brag-slim's own rule); strip scripts from reused markup; privacy sweep before facts are final.

---

## 6. Build Order and Dependencies

```
                        ┌──────────────────────────────────────────────┐
  P1 Plugin skeleton ──>│ P2 Run workspace + tools registry + preflight│
  + /brag contract      └───────────────┬──────────────────────────────┘
                                        v
                          P3 Voice backend (Kokoro) + timing schema + audition
                                        v
                          P4 Compose/Render/Review/Deliver backend, driven by
                             MODE A (mock-up, narration-led)   <-- first shippable MVP
                              │             │                   │
                              v             v                   v
                     P5 Series + formats  P6 Mode B           P7 Mode C (VM) ──> P7a macOS app target
                     (9:16, square,       screenshots                          P7b web-in-browser target
                      tabbed embed)       (narration-led)                      P7c Linux target
                              │                                   │
                              └──────────────┬────────────────────┘
                                             v
                           P8 ElevenLabs provider (2nd impl validates the interface)
                           P9 Site wiring (optional) + hardening (drift, grants, clean-profile install test)
```

| # | Phase | Why here | Depends on | Delivers |
|---|---|---|---|---|
| P1 | Plugin skeleton, packaging, `/brag` coupling | Everything else sits on it. Spike `dependencies` resolution in a clean profile and confirm `/brag-plus` command naming. | none | installable plugin; `locate-brag`, `brag-contract.json`; CREDITS; interview stub writing `run.json` |
| P2 | Run workspace, data model, tool registry, two-phase preflight, grants tracker (host half) | Every later stage reads/writes `run.json` and needs "which tools, confirmed?" | P1 | `bp run init`, `bp tools check/install`, `.gitignore`, resume logic |
| P3 | Voice backend: Kokoro provider, normalize stage, per-cue Whisper, `narration.timings.json`, audition | Voice precedes visuals in every mode; the timing schema is the backend's spine | P2 | `bp voice audition/synth`; schema frozen after a real mock-up run |
| P4 | Compose / Render / Review gate / Deliver, proven via Mode A | Mock-up is the cheapest visual mode and exercises the `narration-led` policy end to end; delivers value fast | P3 | first shippable MVP: mock-up + Kokoro -> web MP4, poster, VTT, embed snippet |
| P5 | Formats (16:9, 9:16, square) + series (clip array, tabbed embed) | Pure backend fan-out; no new capture tech. Do before VM so series is not retrofitted | P4 | `embed-series.html`, per-format renders |
| P6 | Mode B screenshots | Small: capture + ROI annotate + pan/zoom template; reuses the entire backend | P4 | Playwright/`screencapture` front-end |
| P7 | Mode C Tart VM | Biggest and riskiest; needs the `footage-led` policy and `anchors.json`. Sub-order: (1) recorder + input driver build/sign + grants flow, (2) golden recipe for one macOS app target, (3) session runner + cleanup trap + allowlist, (4) frames review + retake ladder, (5) normalize + sync gate + cursor composite, (6) Align `footage-led`, (7) web-in-browser target on a macOS guest, (8) Linux target | P4, P3 (durations size scene waits), P2 (grants) | VM clips |
| P8 | ElevenLabs provider | Needs the interface proven by Kokoro first; independent of visuals so can run parallel to P6/P7 | P3 | second provider, same timing schema |
| P9 | Optional site wiring; hardening | Wiring consumes `deliver/`; hardening needs all modes to exist | P4+ | `bp wire`, drift/grant-expiry warnings, clean-user install test |

**Parallelizable:** P6, P7, P8 are independent after P4. **Not parallelizable:** P2 -> P3 -> P4 (the schema and run model must settle on a real run before front-ends multiply).

**Research flags:** P1 (plugin dependency/command-name behavior, spike), P7 (Linux guest viability; generalizing golden provisioning; Tart image licensing/size; vertical-format reframing of footage), P8 (ElevenLabs API details). P2-P5 and P6 follow standard patterns already proven in the two reference repos.

---

## 7. Scalability Considerations

"Scale" here is run size and repeat work, not users.

| Concern | One 30 s clip | 6-clip series | Repeated re-shoots / many runs |
|---|---|---|---|
| Disk: VM image | macOS image tens of GB, once | same golden, one clone alive at a time | clones deleted in trap; leftover clone = RULE 0 |
| Disk: takes | `.mov` per take, hundreds of MB | up to ~3 takes x 6 clips | gitignored; `bp clean --takes` offered at delivery, never automatic |
| Time | 2-4 min per VM take | sessions are strictly serial (one lock) | cannot parallelize VM sessions; parallelize only voice synth after first-run model download |
| API cost | ElevenLabs per character | per-clip cost multiplies | content-hash audio cache prevents re-billing on retake |
| Context budget | stage references only | per-clip loop reuses same references | background sessions + log files, not polling output into context |
| Grants / drift | one check | one check | `next_due` tracked; check before every session |
| Pinned versions | per-run lockfile | shared pins in plugin | bump pins deliberately; re-run `gotchas` check |

---

## 8. Confidence Assessment

| Area | Confidence | Basis |
|---|---|---|
| Don't-invoke-/brag recommendation | HIGH | Verbatim from `brag/skills/brag/SKILL.md` v0.6.0 (dispatch, laws, voice rule, output dir) |
| `dependencies` + cross-marketplace allowlist mechanics | MEDIUM-HIGH | Official plugin docs; brag's tag naming (`v0.6.0`) and relative-path source mean the *version-range* behavior needs a spike |
| `${CLAUDE_PLUGIN_DATA}`, `${CLAUDE_SKILL_DIR}`, 500-line guidance, disable-model-invocation | HIGH | Official skills and plugin-reference docs |
| Pipeline shape, convergence contract, timeline policies | HIGH | Derived from both RUNBOOKs, `build-clip.py`, `synth.py`, `normalize.sh`, Reference A narration artifacts |
| VM layer (golden/clone/ssh/recorder/input) | HIGH for macOS guest | `lib.sh`, `session.sh`, `GOLDEN.md`, `record-window.swift` read directly |
| Linux guest, web-in-VM details | LOW | Not exercised in either reference repo |
| ElevenLabs integration details | LOW-MEDIUM | From memory; not in repo set; verify in phase |

## 9. Gaps to Address

- **Plugin command naming:** confirm that plugin `brag-plus` with skill `brag-plus` is invoked as `/brag-plus` (not only `/brag-plus:brag-plus`). /brag itself ships plugin `brag` with skill `brag` and documents `/brag`, which is encouraging but unverified here.
- **`dependencies` on /brag:** spike install in a clean profile: does the allowlist auto-install work with /brag's relative-path source and un-prefixed tag? What does the user see on failure?
- **Does HyperFrames-scaffolded `.claude/skills/` in a nested `composition/` dir auto-load** when the model works in that directory, or must SKILL.md instruct explicit Read of those paths? Plan on explicit Read.
- **HyperFrames version choice:** 0.7.5 is proven by both repos; /brag's text assumes a newer CLI (`check`). Decide the pin and re-verify the compat wrapper in P4.
- **Vertical/square output of VM footage:** Reference A rebuilt a separate vertical composition for mock-ups; for fixed-aspect recorded footage the options (crop/zoom, blurred-fill letterbox, record at a portrait display) are undecided. Research in P5/P7.
- **Linux guest:** whether stock Tart Linux images offer a recordable desktop, and the input-driver choice (X11 `xdotool` vs Wayland tooling).
- **Generalizing golden provisioning:** Reference B's golden was cloned from the app repo's own test VM and hand-granted; a user-facing "create a golden for my app" flow (install commands, which grants, what to automate) has no reference implementation. Highest-risk part of P7.
- **ElevenLabs:** endpoints, output formats, request-stitching, rate limits, cost display. Verify against current docs.
- **Keycap overlay and hotkey-spoken-equals-pressed check:** valuable for hotkey-heavy apps (Reference B) but depends on a FACTS appendix. Treat as an optional overlay module after P7, not core.
- **Skill-to-skill chaining semantics** in current Claude Code (docs page truncated in this pass). Irrelevant to the chosen design, but re-read before anyone proposes "just call /brag".

## Sources

- `$HOME/.claude/plugins/marketplaces/brag/skills/brag/SKILL.md`, `references/step-3-compose.md`, `step-4-deliver.md`, `audio.md`, `skills/brag-slim/SKILL.md`, `plugin.json`, `.claude-plugin/*.json`; installed copy at `~/.claude/plugins/cache/brag/brag/0.6.0` (HIGH, primary files)
- `~/dev/<reference-a>/RUNBOOK.md`, `shared/narration/narration-timings.json`, `narration.words.json`, `composition/.claude/skills`, `skills-lock.json`, `package.json` (HIGH, primary files)
- `~/dev/<reference-b>/video/RUNBOOK.md`, `vm/lib.sh`, `vm/session.sh`, `vm/GOLDEN.md`, `vm/scenes/drag-to-dock.sh`, `tools/synth.py`, `tools/build-clip.py`, `tools/normalize.sh`, `tools/publish.sh`, `tools/record-window.swift`, `tools/build-recorder.sh`, `clips/drag-to-dock/clip.json`, `script.md` (HIGH, primary files)
- Claude Code plugin manifest reference: https://code.claude.com/docs/en/plugins-reference (HIGH, official)
- Claude Code plugin dependencies: https://code.claude.com/docs/en/plugins/dependencies.md (HIGH, official)
- Claude Code skills docs: https://code.claude.com/docs/en/skills (HIGH, official; read through character 100000 of ~121000)
- `.planning/PROJECT.md` (project context and constraints)
