# Phase 3: Voice choice, formats, and series - Research

**Researched:** 2026-11-29
**Domain:** Second TTS provider (ElevenLabs over raw HTTPS) with cost/licence guard, by-ear voice audition, per-shape (16:9 / 9:16 / square) HyperFrames compositions from one narration, clip series with a self-contained accessible tabbed player, ask-first site-hero wiring, and re-opening a run from per-stage input hashes
**Confidence:** HIGH on HyperFrames shape/safe-zone behaviour (run on 0.9.104 this session), on the in-repo prior art, and on ElevenLabs licence wording and concurrency (official pages read). MEDIUM on ElevenLabs cost mechanics and v4 behaviour. Everything that needs an API key is listed in "What only a key can verify" and has a fixture path.

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

**Decided autonomously**
- [ElevenLabs] Q: "Client" → Selected: "raw HTTPS, key from the environment only (never written to files or logs), concurrency <= 2, content-hash audio cache so re-runs never re-bill, premade-voice filter on the Free plan, eleven_v4 default with eleven_multilingual_v2 fallback" — provider module only
- [Timing] Q: "Word timings for ElevenLabs" → Selected: "same per-cue Whisper path as Kokoro; /with-timestamps is never the primary timing source" — internal pipeline
- [Re-run] Q: "Re-open a run" → Selected: "per-stage input hashes in the run manifest; a changed input invalidates only its stage and downstream stages" — manifest logic

### Claude's Discretion (owner said "You decide" to all four questions; choices recorded here)
- Audition playback: play each sample aloud in sequence (afplay on macOS) AND write the files to the run folder with their paths listed, so the user can replay or use them when no audio device is available. Then ask which voice
- Audition lineup: start near the owner's past pick — Kokoro am_puck plus 2–3 contrasts (e.g. am_michael, bm_george, af_heart), and 2 ElevenLabs premade voices when a key is present; cap at 6 total; ElevenLabs samples count toward the shown cost estimate
- Vertical (9:16) from recorded footage (applies in Phase 5): default is RELAYOUT of the landscape take — stacked panels / zoomed regions of the active UI plus captions in a vertical frame, never a naive center crop. A native portrait recording is an optional mode for when vertical is the primary deliverable. Mock-ups (Phase 2 mode) are simply re-laid-out per shape in HTML
- Series player: a self-contained paste-in snippet (HTML plus small inline JS/CSS, accessible tabs, click-to-play, captions on by default) per site; nothing to host or keep updated separately

### Deferred Ideas (OUT OF SCOPE)
None — discussion stayed within phase scope

### Carried-in owner decisions (Phase 2 CONTEXT, still binding here)
- "URLs: NEVER show URLs on screen or in narration (not even the product's public site)... no URL appears in narration, captions or the end card; the leak scan keeps flagging all hostnames"
- "Captions on by default (`<track default>`)", "click-to-play", "no R2/CDN hosting" (03-CONTEXT specifics)
- AskUserQuestion limits: "1-4 questions per call, 2-4 options per question, header <= 12 chars, an automatic 'Other' option; plain-text fallback when the tool is unavailable"
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| VOICE-02 | Choose ElevenLabs when `ELEVENLABS_API_KEY` is set | Provider module design, endpoints, premade filter, retry/concurrency, cache (sections "ElevenLabs" and Pattern 1). Not offered at all when the key is unset. |
| VOICE-03 | Audition 3-6 voices speaking the real first line | Audition design: production synth path for both providers, afplay verified, 6-voice cap, files listed, cost shown first. |
| VOICE-04 | Character count, estimated cost and a commercial-use warning before ElevenLabs generation | `GET /v1/user/subscription` tier/status/credits, price table, verbatim Free-plan wording, fail-safe warning logic (Pattern 2). |
| RUN-03 | Re-open a run, change one thing, only affected stages re-run | Stage DAG with per-stage input hashes (Pattern 5), change-type table, `reopen.py plan/run`. |
| RUN-05 | Choose 16:9, 9:16, square | Native-dimension composition per shape, verified 0.9.104 renders and safe-zone check; `shape_guard.py`; relayout recipes. |
| RUN-06 | Series of short feature clips | Parent `series.json` + one child run per clip (same `run.json` schema), LUFS spread gate. |
| DELIV-05 | Tabbed-player embed snippet for a series | Self-contained accessible snippet (Pattern 4) derived from the read Reference B player; progressive enhancement; CSP hashes. |
| DELIV-06 | Ask whether to wire into the repo's site hero; only on yes | `detect_site.py` + `wire_hero.py plan/apply/unwire`, two explicit asks, hash-bound apply, default is no. |

Also settles (roadmap Research note): how recorded footage is reframed to 9:16 for Phase 5 (section "9:16 from recorded footage").
</phase_requirements>

## Summary

This phase adds no new third-party packages. ElevenLabs is called with stdlib `urllib` from the existing skill venv; the audition reuses the production synth paths so what the user hears is what ships; per-shape output is one HyperFrames project per shape, all sharing byte-identical voice files and one `timing.json`; the series player is generated static HTML with about 30 lines of inline JS; hero wiring is a plan/apply pair of scripts that can only write what the user was shown.

Findings that change what the plans do. (1) HyperFrames 0.9.104 renders 1080x1920, 1080x1080 and 1920x1080 natively from each composition's `data-width`/`data-height`; no `--resolution` flag is needed (rendered all three this session, ffprobe confirmed). (2) `hyperframes check` already audits 9:16 safe zones (`outside_safe_zone`), but the finding is a **warning** and `.ok` stays `true`, so the shape gate must read `layout.findings`, not `.ok`. The platform bands differ from the Reference A vertical's hand-picked `y=250..1500`: the documented clear area is y 288-1248 and x 120-888 (see Pattern 3), so Reference A's lower bound would now warn. (3) ElevenLabs Free-plan output has **no commercial licence** (official wording quoted below) and a website hero is commercial use, so the plan-detect step must fail safe: anything not confirmed as an active paid plan gets the strong warning and an explicit acknowledgement. (4) Free-plan TTS concurrency is 2 for non-Flash models, matching the locked "concurrency <= 2" decision; Starter is 3. (5) Whether `eleven_v4` is accepted by `/with-timestamps` and whether `eleven_v4` is a "Beta Service" under the licence terms cannot be learned without a key; neither blocks the plan (Whisper stays the timing path; beta status is an open question with a mitigation). (6) The audition must not use ElevenLabs `preview_url` mp3s as the audition (they say a generic sentence); it synthesizes the real first line with the same parameters production will use, so choosing that voice makes cue 1 a cache hit.

**Primary recommendation:** Build the manifest/stage-hash/re-open spine and the per-shape render path first on the Phase 2 fixture (tracer), then add the ElevenLabs provider behind a mock transport, then audition, series, and hero wiring as parallel slices; keep every script stdlib-only and every creative artifact (composition HTML per shape, copy) Claude-authored per run with deterministic gates around it.

## Project Constraints (from CLAUDE.md)

- Python: always a virtual environment, never global installs; ruff + mypy `--strict`, type hints, 4-space; Phase 1 maintainer gates `ruff check --select E,F,W,I,B,UP,ANN --target-version py310`, `ruff format --check`, `mypy --strict`, `python -I -m unittest discover -s tests` [CITED: 02-RESEARCH.md Project Constraints]. Shipped scripts stay stdlib-only and py310-compatible.
- Testing: 80%+ coverage on critical components; integration tests for external services. Here: ElevenLabs client, stage hashing, shape guard, hero wiring and snippet generator are critical and get unit tests; the ElevenLabs integration test runs against a local stdlib `http.server`, never the network.
- Principles: "Silent Fallbacks: `or {}` ... Let it crash" (no default plan, no default voice list on failure); "Premature Abstraction: need 3 real examples" (no scene DSL, no player component framework, no provider plugin system beyond two concrete providers); Chesterton's Fence; RULE 0 (stop on unknown failures such as a hung render).
- Never kill processes by name; stop `afplay` or a render by PID only.
- Do not write machine-specific absolute paths into anything shipped (`scripts/leak-patterns.txt` flags `/Users/<name>`, `~/dev/`, `.local/.lan`, emails). Reference-pipeline paths used in this document are research notes, not shipped text.
- UAT of browser behaviour (the tabbed player, the wired hero) uses the dev-browser skill automatically; do not ask the user to click through it.
- Ponytail: `/ponytail-review` on the phase diff before `/gsd-ship`; Chesterton gate on any proposed deletion.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Voice provider choice, audition conversation, which voice | Claude (SKILL.md + `references/voice.md`) | `audition.py` | Conversation and judgement are Claude's; sample generation, cost arithmetic and playback are scripted. |
| ElevenLabs HTTP, cache, retry, plan/credit read | `eleven.py` (stdlib, runs in the skill venv) | - | Key handling, host allowlist and billing guards must be deterministic and tested against a mock. |
| Cost estimate and commercial warning text | Tested pure functions in `eleven.py` | Claude shows the output verbatim | Wording and thresholds must not drift per run. |
| Per-shape composition authoring (relayout) | Claude (HTML/GSAP per shape) | `references/formats.md`, skeletons | Creative; the same storyboard row is re-authored for each canvas. |
| Shape correctness gates (dimensions, shared VO bytes, timing equality, safe zone) | `shape_guard.py` + `hyperframes check` | `review_gate.py` per shape | Mechanical checks catch the usual failure (a crop or a regenerated VO). |
| Series split, per-clip runs, series manifest | `series.py` (stdlib) | Claude writes per-clip plan/storyboard | Arithmetic and manifest integrity are scripted; scene content is Claude's. |
| Series loudness consistency | `encode.py` (Phase 2) + `series.py check` | - | Reuse the encode gate; add a spread check across clips. |
| Series player snippet | `snippet.py` (extended) | - | Static generated HTML with `html.escape`; parsed back in tests. |
| Site detection, diff, apply | `detect_site.py`, `wire_hero.py` | Claude judges which candidate is the hero | Writes confined to the repo; apply is bound to a hash the user saw. |
| Re-open, stale computation, selective re-run | `stages.py` + `reopen.py` | `manifest.py` (Phase 2) | The manifest is the single source of run state. |
| Playing audio | macOS `afplay` | files in the run folder | Verified present; files are the fallback when there is no audio device. |

## Standard Stack

### Core

No new packages. Everything is stdlib Python in the Phase 2 venv plus tools Phase 2 already registers.

| Tool | Version | Purpose | Why |
|------|---------|---------|-----|
| `urllib.request` / `json` / `hashlib` / `html` / `difflib` / `html.parser` (stdlib) | Python 3.12 venv | ElevenLabs HTTPS, cache keys, stage hashes, snippet escaping, diffs, snippet tests | Locked "raw HTTPS". A TLS call from the Homebrew Python 3.12 with `-I` reached `api.elevenlabs.io` and got the expected 401 [VERIFIED: ran, 2026-11-29]. |
| hyperframes | 0.9.104 (Phase 2 pin) | per-shape compose check and render | Rendered `data-width/height` 1080x1920, 1080x1080 and 1920x1080 natively; `check --safe-zone` verified [VERIFIED: ran 0.9.104 installed with `--ignore-scripts` in a scratch dir] |
| ffmpeg / ffprobe | host 9.1 | audition WAV conversion, silence trim, per-shape encode, loudness | Phase 2 recipe unchanged. |
| macOS `afplay` | system | audition playback | `/usr/bin/afplay` plays WAV and MP3, exit 0, exit 1 with "AudioFileOpen failed" on a missing file [VERIFIED: ran on silent files] |
| kokoro-onnx 0.6.1 + model-files-v1.0 | Phase 2 lock | Kokoro audition and production synth | The four lineup voices exist in the pinned `voices-v1.0.bin` (sha256 prefix `bca610b8308e8d99`): `am_puck`, `am_michael`, `bm_george`, `af_heart` [VERIFIED: listed the archive; 54 voices] |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Raw HTTPS | `elevenlabs` PyPI SDK | Locked decision; SDK adds a dependency for two endpoints. |
| `hyperframes tts` for Kokoro audition (02-RESEARCH suggested it) | Production `synth.py` per voice | `hyperframes tts` skips the speed 0.95 + `atempo 1.07` recipe, so the sample would not match the shipped voice. Use `synth.py`. |
| ElevenLabs `preview_url` as the audition | Real first line via the TTS endpoint | Previews are free but speak a stock sentence, so they cannot answer "how does MY line sound". Use previews only as an optional free pre-filter when choosing which 2 premade voices to synthesize. |
| One composition with CSS media/`aspect-ratio` hacks | One HyperFrames project per shape | The Reference A pair proved separate projects; a single canvas cannot change `data-width/height` per render. |
| `<source media=...>` to serve portrait vs landscape from one `<video>` | One snippet per shape | `media` on video sources is unreliable across browsers [ASSUMED]; do not depend on it. |
| Build a custom player (Reference B style, JS-built DOM) | Generated static markup + minimal tab JS | Static markup works with no JS and native controls give click-to-play and captions menu. |

**Installation:** none. `hyperframes` and the venv come from Phase 2's confirmed installs.

## Package Legitimacy Audit

This phase installs **no external packages** (stdlib only; `elevenlabs` SDK deliberately not used). `gsd-tools query package-legitimacy check` was therefore not run. The only new network destination is the first-party API host `api.elevenlabs.io`, which the client hard-codes and refuses to deviate from.

| Package | Registry | Age | Downloads | Source Repo | Verdict | Disposition |
|---------|----------|-----|-----------|-------------|---------|-------------|
| (none) | - | - | - | - | - | - |

**Packages removed due to [SLOP] verdict:** none. **Packages flagged [SUS]:** none.

## Architecture Patterns

### System Architecture Diagram

```
/brag-plus (interview: voice, formats[], series?)         /brag-plus reopen <run>
        |                                                          |
        v                                                          v
[voice picker] -- key unset --> Kokoro only             [reopen.py list/plan]
        | key set                                         recompute stage input hashes
        v                                                  stale = first mismatch + downstream
[eleven.py: GET /v1/user/subscription]                            |
   tier/status/credits -> commercial warning                     v
   chars x price -> cost shown, user confirms           [re-run only stale stages, in DAG order]
        |
        v
[audition.py] lineup (<=6): Kokoro am_puck + 2-3 contrasts (synth.py, same recipe)
        |                 + 2 ElevenLabs premade (real line, production params, cached)
        +--> run/audition/NN-voice.wav (listed)  --> afplay in order --> ask which voice
        v
voice stage (per cue, provider-keyed cache) --> per-cue Whisper --> timing.json  (shape-independent)
        |                                                             |
        |  byte-identical voice/Cn.wav  <------ cmp / sha256 -------- |
        v                                                             v
 for each shape in formats[]:  comp-<shape>/  (Claude authors scene HTML for the canvas)
        |   data-width/height = canvas, same data-start/duration, same lanes
        v
   shape_guard.py -> hyperframes check (+ --safe-zone, read layout.findings) -> render
        -> Phase 2 encode (-16 LUFS gate) -> frame review per shape -> deliver/<shape>/
        v
 series? parent series.json + clips/NN-slug/run.json (each a normal run)
        -> series.py check (LUFS spread, shared shape, order) -> snippet.py series -> deliver/series/
        v
 site? detect_site.py -> ASK 1 "wire into your site hero?" (default no)
        -> wire_hero.py plan (diff + file list, writes only into the run folder)
        -> ASK 2 "apply this diff?" -> wire_hero.py apply (hash-bound) | stop
```

### Recommended Project Structure (additions to Phase 2's tree)

```
skills/brag-plus/
├── references/
│   ├── voice.md            # extend: provider picker, audition script, ElevenLabs guard text
│   ├── formats.md          # NEW: per-shape recipes, safe zones, footage 9:16 policy (Phase 5 reads this)
│   ├── series.md           # NEW: split rules, per-clip runs, player, loudness spread
│   ├── wire.md             # NEW: ask-first flow, diff rules, unwire
│   └── reopen.md           # NEW: change-type table, what re-runs
├── assets/
│   ├── composition/index.skeleton.9x16.html, index.skeleton.1x1.html   # slots only, like Phase 2's
│   └── embed.series.template.html
└── scripts/
    ├── eleven.py  audition.py  stages.py  reopen.py  shape_guard.py
    ├── series.py  detect_site.py  wire_hero.py
    └── (snippet.py, manifest.py, encode.py, review_*.py extended, not forked)
tests/  fixtures/eleven/{voices_page1.json,voices_page2.json,subscription_free.json,subscription_creator.json,err_401.json,err_402.json,err_429_concurrent.json}  fixtures/sites/{static,astro,next,vite}/
```

Run folder additions: `audition/`, `comp-16x9/ comp-9x16/ comp-1x1/` (only the chosen shapes; the first-shape name stays `comp-16x9` so Phase 2 runs re-open without a rename), `deliver/<shape>/`, and for series `clips/NN-slug/` (full child runs) plus `series.json`.

### Pattern 1: ElevenLabs provider (`eleven.py`)

**What:** one module, injectable transport, no SDK. Interface mirrors Kokoro's `synth` contract: `(cue text, voice settings) -> 48 kHz mono WAV in voice/Cn.wav` plus a record in `run.json`.

**Facts the client is built on** (official docs read this session):
- TTS: `POST https://api.elevenlabs.io/v1/text-to-speech/{voice_id}`, header `xi-api-key`, default `output_format` `mp3_44100_128`; body `text`, `model_id` (default `eleven_multilingual_v2`), `voice_settings{stability, similarity_boost, style, use_speaker_boost, speed}`, `seed` (0 to 4294967295, "best-effort deterministic; it isn't guaranteed"), `previous_text`/`next_text`, `previous_request_ids`/`next_request_ids` (up to 3), `apply_text_normalization` (`auto` default, `on`, `off`). `previous_text` is ignored if `previous_request_ids` is sent. [CITED: elevenlabs.io/docs/api-reference/text-to-speech/convert-with-timestamps, elevenlabs.io/docs/api-reference/text-to-speech/convert]
- Higher formats are plan-gated: "`mp3_44100_192` requires the Creator tier or above"; "PCM and WAV at 44.1kHz (`pcm_44100`, `wav_44100`) require the Pro tier or above". Use `mp3_44100_128` always. [CITED: same page]
- Models: `eleven_v4` 100,000 characters per request, 90+ languages; `eleven_multilingual_v2` 10,000; `eleven_flash_v2_5` 40,000; `eleven_v3` 5,000. `eleven_turbo_v2`/`v2_5` deprecated. Check TTS support with `GET /v1/models` property `can_do_text_to_speech`. [CITED: elevenlabs.io/docs/overview/models]
- Voices: `GET https://api.elevenlabs.io/v2/voices?category=premade&page_size=100&include_total_count=false`; `page_size` max 100; paginate with `next_page_token` and `has_more` (not `total_count`); per voice `voice_id`, `name`, `preview_url`, `category` (`generated|cloned|premade|professional|famous|high_quality`), `labels` (string map), `available_for_tiers`. [CITED: elevenlabs.io/docs/api-reference/voices/search]
- Subscription: `GET https://api.elevenlabs.io/v1/user/subscription` returns `tier` (string, enum not documented), `character_count`, `character_limit`, `status` in `trialing|active|incomplete|past_due|free|free_disabled`, optional `next_character_count_reset_unix`. Documented tier values appear only under `pending_change.next_tier`: `free, starter, go, creator, pro, growing_business, scale_2024_08_10, grant_tier_1_2025_07_23, grant_tier_2_2025_07_23, grant, trial, enterprise`. [CITED: elevenlabs.io/docs/api-reference/user/subscription/get]
- Live probe without a key: both `/v1/user/subscription` and `/v2/voices` answered HTTP 401 with `{"detail":{"type":"authentication_error","code":"unauthorized","message":"Neither authorization header nor xi-api-key received, please provide one.","status":"needs_authorization","request_id":"..."}}`; the endpoints exist. [VERIFIED: curl, 2026-11-29] Use that body as the `err_401.json` fixture.
- Concurrency (verbatim table): Free 4 / 2, Starter 6 / 3, Creator 10 / 5, Pro 20 / 10, Scale 30 / 15, Business 30 / 15, columns "Flash v2 and v2.5" / "All other models". [CITED: elevenlabs.io/docs/help-center/technical/how-many-text-to-speech-requests-can-i-make-and-can-i-increase-it.md] So a pool of 2 is safe on every plan for `eleven_v4`/`eleven_multilingual_v2`. 429 bodies carry `too_many_concurrent_requests` or `system_busy` [CITED: help.elevenlabs.io API Error Code 429 article, via search result; MEDIUM]; blog says response headers `current-concurrent-requests` / `maximum-concurrent-requests` exist [CITED: elevenlabs.io/blog/ai-rate-limiting-for-voice via search snippet; MEDIUM].

**Rules (all from locked decisions or verified facts):**
- Key: read `os.environ["ELEVENLABS_API_KEY"]` inside the process, set it only in the `xi-api-key` header, never in argv, never in files, never in logs or exception text (wrap errors; print status code and `detail.code`/`detail.status`, never headers). Availability test from the shell is `[ -n "${ELEVENLABS_API_KEY:-}" ]`, which prints nothing about the value. `repr` of the client redacts. Add a leak-scan pattern for the literal `xi-api-key` and for `sk_[0-9a-f]{32,}` [ASSUMED key shape] to `scripts/leak-patterns.txt`.
- Host allowlist: the client constructs URLs only against `https://api.elevenlabs.io`; the base URL is a constructor argument used by tests, never read from the environment (an env-controlled base URL would redirect the key).
- Pool of at most 2 concurrent requests (`concurrent.futures.ThreadPoolExecutor(max_workers=2)`). On 429 sleep with backoff (2, 4, 8 s plus jitter) and retry at most 3 times; honor `Retry-After` if present. On 5xx retry twice. On 401, 402, 422 fail loudly with a plain message (402 on a voice usually means a paid-only voice [CITED via forum report; MEDIUM], say "this voice needs a paid plan").
- Cache: `<DATA>/cache/elevenlabs/<key>.mp3` where `key = sha256(canonical_json({schema:1, model_id, voice_id, text, voice_settings, seed, previous_text, next_text, output_format, apply_text_normalization}))`. Hit means zero API calls and zero billing. After a miss, the cache entry is written atomically (`.part` then rename) and the run copies the mp3 and its converted WAV into `voice/` and records both sha256 in `run.json` ("lock"). Re-synthesis happens only when the cue text, voice, model or settings change.
- Continuity: pass `previous_text`/`next_text` as the neighbouring cue texts (text, not request ids: ids tie output to prior calls and break cache determinism). They are part of the cache key.
- Conversion: ffmpeg to 48 kHz mono WAV, then trim leading and trailing silence (`silenceremove`, about -50 dB, keep 50 ms) so placement math matches Kokoro's trimmed cues [threshold ASSUMED; calibrate in the tracer]; durations measured after conversion. No `atempo` for ElevenLabs; pace via `voice_settings.speed` (default 1.0; the legal range is not stated on the pages read, so clamp to what the API accepts and surface a 422 plainly).
- Defaults: `model_id="eleven_v4"`; fallback `eleven_multilingual_v2` is selected by the user (or automatically once, with a one-line notice, on a 4xx whose body says the model is unavailable to this account; never silently). Pin `voice_id`, `model_id`, `settings`, `seed` in `run.json`. A `seed` is recorded and sent but never relied on for equality.
- Voice listing: premade only for Free; `premade` plus the user's own `cloned`/`professional` for paid. The lineup picks two premade voices by `labels` (look for keys such as `gender`, `use_case`, `accent`, `descriptive` [ASSUMED label keys]) preferring a male narrator-ish pair near am_puck's register; never hard-code voice ids (premade ids can change [ASSUMED]).

**Timing:** unchanged and locked: per-cue `hyperframes transcribe --model small.en --no-runtime-install`, one dir per cue. `/with-timestamps` returns `audio_base64` plus character-level `alignment` and `normalized_alignment` [CITED: convert-with-timestamps page]; the page does not list supported models. Not used.

### Pattern 2: Cost estimate and commercial-use guard (VOICE-04)

**Cost.** Billing counts "Every letter, number, punctuation mark, and space in your input text", and "SSML and audio tags count toward the request's character total"; "The conversion rate depends on the model and whether you generate through the website or API" [CITED: elevenlabs.io/docs/help-center/account/general/how-is-character-length-calculated.md]. API price per 1K characters: Eleven v4 $0.08, v3 $0.08, Multilingual v2 $0.08, Flash/Turbo $0.04; plan quotas of v4 characters per month: Free 10,000, Starter 75,000, Creator 275,000, Pro 1,238,000 [CITED: elevenlabs.io/pricing/api]. The pricing page lists Flash at twice the v4 allowance, consistent with half cost per character.

Show before any paid call (audition included):
`characters = sum(len(cue.text)) for cues to synthesize that are NOT in the cache`, `cost_usd = characters / 1000 * price(model)` (price table constant, dated, with a one-line "list price, your plan may bill differently"), and from the subscription call `credits_left = character_limit - character_count` and `resets` from `next_character_count_reset_unix`. Exceeding `credits_left` is a stop-and-ask, not a silent proceed. Whether `previous_text`/`next_text` bill is not stated [ASSUMED not billed]; the run records `character_count` before and after generation so the delta tests the assumption on the first real key.

**Commercial-use guard.** Official wording, quote verbatim in the warning source text:
- "The free plan does not include a commercial license and cannot be used for any commercial purpose."
- "All paid plans include a commercial license, provided you're not using Beta Services."
- "Content created outside of a paid subscription (before or after) cannot be used commercially" and needs attribution when shared non-commercially; Free-plan content must credit ElevenLabs with "elevenlabs.io" or "11.ai" in the title; content made with Beta Services "cannot be used for any commercial purpose or in any production environment".
[CITED: elevenlabs.io/docs/help-center/legal/can-i-publish-the-content-i-generate-on-the-platform (fetched as the `.md` variant, 2026-11-29)]. The pricing page itself states nothing on TTS commercial rights (checked), so this help-center page is the source to link.

Decision function (pure, tested): `commercial = status == "active" and tier not in {"free","trial","grant","grant_tier_1_2025_07_23","grant_tier_2_2025_07_23"}`; `unknown` when the subscription call fails or the tier string is not recognized. Any result other than `commercial` shows the strong warning ("A website hero video is commercial use. ElevenLabs says the Free plan has no commercial licence. Kokoro has no such restriction.") with the plan string shown and three choices: switch to Kokoro (default), continue for non-commercial use (stores `commercial_ack: "non-commercial"` in `run.json`), or cancel. Continuing on Free adds the ElevenLabs attribution line to the snippet `figcaption` (a snippet is HTML, not on-screen video, so it does not breach the no-URLs-on-screen rule; the credit text must still avoid anything the leak scan treats as a private hostname, and `elevenlabs.io` is the public vendor name the official wording asks for). `tier` strings other than those in the table are shown to the user verbatim.

Not verifiable without a key: whether `eleven_v4` is a "Beta Service" (the models page and launch post do not say; see Open Question 2) and whether restricted API keys lacking `user_read` can call the subscription endpoint [ASSUMED they cannot]. Both map to `unknown`, which fails safe.

### Pattern 3: One narration, one composition per shape (RUN-05)

**What:** `comp-16x9/` (Phase 2's), plus `comp-9x16/` and `comp-1x1/` when requested. Each is a normal HyperFrames project whose root declares its own canvas. Shared and byte-identical across shapes: `assets/vo/Cn.wav` (checked by `cmp` and the sha256 recorded in `run.json`), `timing.json` placements, the `bed` lane JSON, SFX files and clip `data-start`/`data-duration` values. Different per shape: layout, type scale, which element sits where, scene-internal choreography.

**Verified this session on 0.9.104 (scratch dir, no audio):**
- `data-width="1080" data-height="1920"` renders `1080,1920,30/1` and `data-width="1080" data-height="1080"` renders `1080,1080,30/1`, with plain `render --fps 30 --quality draft -o <abs path> <dir>` and no `--resolution` flag [VERIFIED: ran, ffprobe]. The CLI also offers `--resolution` presets "landscape (1920x1080), portrait (1080x1920), landscape-4k (3840x2160), portrait-4k (2160x3840), square (1080x1080), square-4k (2160x2160), landscape-1440p..., portrait-1440p..., square-1440p" which supersample; "Aspect ratio must match the composition" [VERIFIED: 0.9.104 render source]. Do not use it for delivery sizes in this phase.
- `check --json` passes on all three (`ok:true`, `browserSkipped:false`, 0 lint errors).
- Safe zones: with no flag, a 9:16 canvas is checked against all three social areas; text placed at y=1700 produced one finding `{"code":"outside_safe_zone","severity":"warning","message":"... is outside the safe area: YouTube Shorts (bottom edge)."}` at `layout.findings[0]` while `.ok` stayed `true`; text at 40% height produced none; `--safe-zone standard` on a 16:9 canvas ran clean [VERIFIED: ran]. **Gate rule: fail when `layout.findings` contains `outside_safe_zone` and the element lacks `data-layout-allow-safe-zone`; never infer from `.ok`.**
- Area definitions in the shipped source (quote): `tiktok {width:720,height:1280, bands [160,560,80,640],[560,840,80,520]}`, `reels {100x100 percent, [14,65,6,94]}`, `shorts {1080x1920, [288,1248,48,888]}`, `standard` = 80% title-safe (10% inset). The bundled vertical guide states the combined clear area: "from 288 to 1248 px down and 120 to 888 px across, narrowing to 780 px below 840 px where TikTok's action rail widens". [VERIFIED: 0.9.104 `dist/chunk-CIYW375X.js:159-181`; CITED: bundled `skills/hyperframes/references/types/vertical.md`]
- Flags: `check --safe-zone` accepts `tiktok, reels, shorts, standard or off` (error text: "use tiktok, reels, shorts, standard or off") [VERIFIED: source]; `render -c/--composition` can render a specific file but sub-compositions must be mounted from index.html, so use one project directory per shape [VERIFIED: source].

**Per-shape policy (recommended):**

| Shape | Canvas | Safe-zone gate | Layout rules |
|-------|--------|----------------|--------------|
| 16:9 | 1920x1080 | none (Phase 2 behaviour); `standard` advisory | Phase 2 recipes. |
| 9:16 | 1080x1920 | default (all three), `outside_safe_zone` is a hard fail | All essential content inside y 288-1248 and x 120-888; type about 1.3x landscape (titles 1.35x) and nothing meant to be read under 28 px; side-by-side panels become a vertical stack; new beat every 2-4 s is the guide for social, but keep the narration's pace (voice is the clock) [CITED: bundled `vertical.md`, `overlays.md`]. Frame 0 must show the hook, not black. |
| 1:1 | 1080x1080 | `standard` (80% title-safe box = 108 px inset) advisory; fails only on clipping/overflow from `check` | Single centred column or 2x1 grid; reduce text per beat. [policy ASSUMED] |

The Reference A vertical composition is the prior art: separate `composition-vertical` project at `data-width="1080" data-height="1920"`, "Purpose-built vertical RE-LAYOUT ... NOT a CSS rotation/letterbox", the same narration `.wav` (`cmp` reports identical to the landscape copy), `data-start="2.75"` VO offset unchanged, side-by-side columns turned into a vertical stack, entrance geometry re-flowed per beat, safe band `--safe-top: 250px; --safe-bottom: 420px`. [VERIFIED: read the composition files and ran `cmp`] Its band (y 250-1500) is wider than today's checked area (288-1248); use the checked numbers.

**`shape_guard.py` (deterministic, tested):** given a run, for each shape assert: root `data-width`/`data-height` equal the canvas exactly; root `data-duration` equals the 16:9 root's; every `<audio id="vo-cN">` `src` resolves to a file whose sha256 equals the recorded one and whose `data-start`/`data-duration` equal the 16:9 values; no `data-composition-src` points outside the shape's directory; render output ffprobe dims equal the canvas. Failure message names the shape and the element. This is the mechanical half of "never center-cropped"; the creative half is the review checklist line `crop:` (every landscape beat is present in the vertical/square take as a re-laid-out equivalent or listed as deliberately omitted; no UI or text cut at an edge), checked by Claude viewing the same dense frames Phase 2 already extracts, per shape.

### 9:16 from recorded footage (settles the Phase 5 question)

**Decision (matches CONTEXT): relayout is the default; naive crop is forbidden; native portrait recording is an optional mode.** Arithmetic that backs it: a 16:9 frame center-cropped to 9:16 keeps (9/16)/(16/9) = 31.6% of the width [CITED: 03 pitfall research, PITFALLS.md Pitfall 10, arithmetic]. How Phase 5 builds it, so Phase 5 planning can rely on it:
- The 9:16 composition stacks two views of the **same footage file** (two `<video>` clips with the same `src`, each in a wrapper `div` with `overflow:hidden`): a top "context" panel showing the whole window letterboxed to 1080 px wide (about 608 px tall, nothing cropped), and a bottom "focus" panel showing the beat's focus rectangle scaled to 1080 px wide. Headline/caption text sits in the safe band between or above them. Scale and translate on the wrapper only (the HyperFrames rule for animating media), not on the timed media element.
- The per-beat focus rectangle is the same data Phase 5's scripted camera zoom (VM-07) already needs (normalized x, y, w, h per beat in `anchors.json`); the vertical layout reads it too, so no second authoring pass.
- Quality rule: the focus rectangle's source width must be at least 1080 px (no upscaling past source pixels; compare PITFALLS "Never zoom past source pixels"). A 16 px inset crop of a 2560-wide capture leaves 2528 px, so the smallest focus rect is about 43% of width. Beats that need a tighter focus fall back to context-only for that beat, flagged in the report.
- Cursor and keycap overlays (VM-05/06) are composited in the composition, so they are positioned through the same rect-to-panel mapping in both panels; Phase 5 must keep overlay coordinates in source-normalized space, not pixel space.
- Native portrait recording (`tart set --display` to a portrait size) stays optional and unverified here [ASSUMED feasible for the guest display]; when chosen, the relayout is unnecessary because the footage already is 9:16. Decide the aspect BEFORE recording (PITFALLS Pitfall 10).
- Screenshot mode (Phase 4) follows the same rule: pan/zoom regions are chosen per shape, never a crop of the landscape move.

Record this section verbatim in `references/formats.md` so Phase 5's planner reads it from the skill, not from this file.

### Pattern 4: Series and the tabbed-player snippet (RUN-06, DELIV-05)

**Split and manifests.** A series is a parent run folder with `series.json` and N child runs under `clips/NN-slug/`, each a complete Phase 2 run with its own `run.json`, facts subset, cues, voice, timing, composition(s), encode, review and deliver. Rationale: re-open (RUN-03), shape fan-out (RUN-05) and the review gate work per clip with no new code, and per-clip locks (voice sha256) live where the Phase 2 manifest already puts them. `series.json` holds: `schema_version`, `slug`, `clips: [{id, title, tab_label, dir, duration_s}]` in tab order, shared interview answers (tone, voice, speed, formats), the shared opening look and end card notes, and `deliveries` per shape. The parent's stage `player` depends on every child's `deliver` hash. One shape per player: a series asked for in two shapes is two player snippets (`deliver/series/<shape>/`), not one clever element.
- Clip count and lengths come from the facts (one clip per distinct feature with its own facts), 15-30 s each, already specified in `references/length-and-series.md`; each clip must stand alone and each narration line still cites a fact ID.
- Shared voice for all clips, and (ElevenLabs) the cost estimate sums across clips, shown once before any call. No `previous_text` linkage across clips (each stands alone).
- **Loudness consistency (RUN-06 hardening):** each clip already passes Phase 2's gate (window -16 +/- 2 LUFS, true peak <= -1.5). The series adds `series.py check`: measure each clip's integrated loudness from its final MP4 with `ebur128=peak=true`, require `max - min <= 1.0 LU` and every true peak <= -1.5 dB; on failure allow the existing one corrective re-encode per outlier with the target shifted by its measured error, then fail with the numbers. The 1.0 LU spread is a judgement ([ASSUMED]; about the just-noticeable loudness difference).
- Shared opening look and end card: author the intro/end-card scene once as a sub-composition file in `series/shared/` and copy it into each clip's project (3 or more clips make this a real repeat, so a shared file is justified; no DSL).

**Prior art read (read-only):** the Reference B player is WAI-ARIA APG tabs with automatic activation: roving `tabindex`, `aria-selected`, `aria-controls`, panels `role="tabpanel"` with `tabindex="0"` and `aria-labelledby`, ArrowLeft/ArrowRight wrap, Home/End, switching tabs pauses other videos, DOM built with `createElement`/`textContent` only (strict CSP: `script-src 'self'; style-src 'self'`), `preload="none"`, custom play button, "Up next" panel, and captions off by default ("no default"). [VERIFIED: read the player script and the clip tabs in the page markup] Differences brag-plus must make: captions ON by default (`<track default>`), no hosted script (self-contained), no `MEDIA` host validation, clip data comes from `series.json` at generation time rather than a runtime JSON blob.

**Snippet shape (generated by `snippet.py series`; all text through `html.escape`):**

```html
<!-- brag-plus series player. Paste where the videos should appear. Replace nothing; the file names are final. -->
<section class="bp-series" id="bp-s-SLUG" aria-label="Feature clips">
  <style>
    #bp-s-SLUG [role=tablist]{display:flex;gap:.5rem;overflow-x:auto;margin:0 0 .75rem}
    #bp-s-SLUG [role=tab]{font:inherit;color:inherit;background:transparent;border:1px solid currentColor;border-radius:.4rem;padding:.4rem .8rem;cursor:pointer;opacity:.75}
    #bp-s-SLUG [role=tab][aria-selected=true]{opacity:1;font-weight:600}
    #bp-s-SLUG [role=tab]:focus-visible,#bp-s-SLUG [role=tabpanel]:focus-visible{outline:3px solid currentColor;outline-offset:2px}
    #bp-s-SLUG [role=tabpanel][hidden]{display:none}
    #bp-s-SLUG video{display:block;width:100%;height:auto;aspect-ratio:16/9;background:#000}
  </style>
  <div role="tablist" aria-label="Feature clips">
    <button type="button" role="tab" id="bp-s-SLUG-t1" aria-controls="bp-s-SLUG-p1" aria-selected="true" tabindex="0">Clip one</button>
    <button type="button" role="tab" id="bp-s-SLUG-t2" aria-controls="bp-s-SLUG-p2" aria-selected="false" tabindex="-1">Clip two</button>
  </div>
  <div role="tabpanel" id="bp-s-SLUG-p1" aria-labelledby="bp-s-SLUG-t1" tabindex="0">
    <video controls preload="none" playsinline poster="clip-1.r1.webp" width="1920" height="1080">
      <source src="clip-1.r1.mp4" type="video/mp4">
      <track default kind="captions" srclang="en" label="English" src="clip-1.r1.vtt">
    </video>
  </div>
  <div role="tabpanel" id="bp-s-SLUG-p2" aria-labelledby="bp-s-SLUG-t2" tabindex="0">
    <video controls preload="none" playsinline poster="clip-2.r1.webp" width="1920" height="1080">
      <source src="clip-2.r1.mp4" type="video/mp4">
      <track default kind="captions" srclang="en" label="English" src="clip-2.r1.vtt">
    </video>
  </div>
  <p class="bp-credit">MUSIC AND SFX CREDIT (manifest attribution strings, verbatim, html-escaped)</p>
  <script>
    (function () {
      var root = document.currentScript.parentElement;
      var tabs = Array.prototype.slice.call(root.querySelectorAll('[role="tab"]'));
      var panels = tabs.map(function (t) { return document.getElementById(t.getAttribute('aria-controls')); });
      function select(i, focus) {
        tabs.forEach(function (t, j) {
          var on = j === i;
          t.setAttribute('aria-selected', String(on));
          t.tabIndex = on ? 0 : -1;
          panels[j].hidden = !on;
          if (!on) { var v = panels[j].querySelector('video'); if (v) v.pause(); }
        });
        if (focus) tabs[i].focus();
      }
      tabs.forEach(function (t, i) { t.addEventListener('click', function () { select(i, true); }); });
      root.querySelector('[role="tablist"]').addEventListener('keydown', function (e) {
        var i = tabs.indexOf(document.activeElement);
        if (i < 0) return;
        var n = tabs.length;
        var to = { ArrowRight: (i + 1) % n, ArrowLeft: (i + n - 1) % n, Home: 0, End: n - 1 }[e.key];
        if (to === undefined) return;
        e.preventDefault();
        select(to, true);
      });
      select(0, false);
    })();
  </script>
</section>
```

Design notes: every panel is rendered visible in the HTML and only the script hides the non-selected ones, so with scripting off all clips stack and stay playable (progressive enhancement). Native `controls` plus `preload="none"` and a `poster` is click-to-play with no custom button and no autoplay; the browser's caption menu handles toggling. `aspect-ratio` comes from the series shape (`16/9`, `9/16`, `1/1`) and `width`/`height` attributes carry the canvas. Colors inherit (`currentColor`), nothing assumes a theme; all ids and the `<style>` selectors are prefixed by the series slug so two snippets on one page cannot collide. The Phase 2 single-video snippet and this one share `html.escape`, the credit builder and the revision-naming helper.

**CSP caveat (real, from the prior art):** Reference B serves `script-src 'self'; style-src 'self'`, which blocks inline script and style. Generate the sha256 CSP source for the exact inline `<script>` and `<style>` text (`'sha256-<base64 of the sha256 digest>'`) and print them in `deliver/series/README.txt` so a strict-CSP site can add them [CSP hash sources: ASSUMED from general web-platform knowledge, not fetched this session]. Do not ship an external-file variant unless a user asks.

**Verification of the snippet (no browser needed, then one browser pass):** parse with `html.parser` and assert: tab/panel ids pair up through `aria-controls`/`aria-labelledby`; exactly one tab has `aria-selected="true"` and `tabindex="0"`; each `<video>` has exactly one `<track default>`; no `autoplay`, no `src` on `<script>`, no `on*=` attributes, no `http://` URLs in markup except the credit text. Then dev-browser UAT on the generated `deliver/series/preview.html` (a thin full-document wrapper written next to the snippet): ArrowRight/Home/End move and select, switching pauses the other video, captions track is showing by default. The preview page is also what the user opens before deciding to wire anything.

### Pattern 5: Re-open a run from per-stage input hashes (RUN-03)

**Manifest.** Phase 2's `run.json` already holds `stages` (name, status, artifacts with sha256) and `interview` (format, series recorded now, read here). Phase 3 bumps `schema_version` and extends it deliberately (Phase 2's reader crashes on unknown keys by design, so `manifest.py` gains the new keys and a v1-to-v2 migration, never an ad hoc write). Additions: `interview.formats` (list, default `["16:9"]`), per-stage `input_hash`, `inputs` (name to sha256), `completed_at`, `shapes` map, `voice.provider/voice/model/settings/seed`, `elevenlabs{tier,status,commercial_ack,chars_before,chars_after}`, `wiring{file,base_sha256,applied_sha256,copied[]}`, `series{parent}` on child runs.

**Stage DAG and what feeds each stage's hash.** `input_hash = sha256(canonical_json({stage, STAGE_VERSION[stage], params, inputs}))`; `STAGE_VERSION` is an explicit constant per stage in `stages.py` (bumped when a script's behaviour changes; a test asserts the table covers every stage) rather than hashing script source, which would flip on comment edits. Tool pins (hyperframes version, Kokoro model sha256, ffmpeg major) are in `params` where they matter.

| Stage | Kind | Params in hash | Upstream artifacts in hash |
|-------|------|----------------|----------------------------|
| facts | authored | - | repo-derived `facts.md` sha256 |
| plan, storyboard | authored | tone, length | `facts.md` |
| cues | derived | - | `storyboard.md` |
| voice (per cue) | derived | provider, voice id/name, model, speed, seed, settings, atempo (Kokoro), previous/next text (ElevenLabs) | that cue's text |
| timing-words (per cue) | derived | whisper model sha | `voice/Cn.wav` |
| timing-place | derived | intro length, gap rules | all cue durations and word files |
| captions (VTT) | derived | - | `timing.json`, cue texts |
| lanes | derived | music file sha | `timing.json` |
| comp (per shape) | authored + `retime` | shape, canvas | `storyboard.md`, `timing.json`, `lanes.json`, `voice/*.wav` |
| render (per shape) | derived | hyperframes version, fps, quality | `comp-<shape>/` tree hash |
| encode (per shape) | derived | encode recipe version | render master sha |
| review (per shape) | gate | - | encode sha |
| deliver (per shape) | derived | revision | encode sha, review sha, captions, posters |
| series player | derived | shape | each child's deliver hash |
| wiring | optional | target file | deliver hash, the user's yes |

**Algorithm (`stages.py`, pure, unit-tested):** walk the DAG in topological order, recompute each stage's expected hash from current files and params, compare with the recorded `input_hash`; the first mismatch is `stale (reason: <changed input>)`, everything downstream of a stale stage is `stale (upstream)`; a missing artifact is `missing`; an artifact whose on-disk sha256 differs from the recorded one with an unchanged input hash is `modified-outside-pipeline` (this is how a hand-edited `storyboard.md` or composition enters; treat it as a changed authored input, not an error). Per-cue stages get per-cue keys so changing one line re-synthesizes one cue (and the ElevenLabs cache makes unchanged cues free).

**Authored stages cannot be auto-run.** When `comp` is stale only because timing numbers moved (voice swap, one line longer), run `retime.py`: a strict rewrite of `data-start`/`data-duration` on elements with known ids (`vo-cN`, `scene-N`, `bed`, `sfx-*`) and the lane JSON, leaving scene content untouched; then flag any scene whose duration changed by more than 15% [threshold ASSUMED] for Claude to re-check (the review gate still decides). When a cue's text changed, scene N is `needs-author`: Claude edits that scene (and the on-screen copy that cites the line) in every shape; the other scenes are retimed.

**Change-type table (what re-runs):**

| User change | Invalidated | Reused |
|-------------|-------------|--------|
| Voice or provider | voice (all cues), timing-*, captions, lanes, comp retime, render, encode, review, deliver (every shape) | facts, plan, storyboard, cues, intro/music choice |
| One line | cues, that cue's voice/timing, timing-place, captions, lanes, that scene `needs-author` + retime others, render..deliver | other cues' audio and words (cache) |
| Add a format | comp, render, encode, review, deliver for the new shape only | all voice, timing, captions, existing shapes (byte-identical VO verified by `cmp`) |
| Length / tone | storyboard onward (full redo, honestly stated) | facts |
| Music track | lanes, comp retime, render..deliver | voice, timing |

Revisions: a re-run delivery never overwrites; `deliver/<shape>/` filenames carry `rN` (Phase 2 revision rule, gotcha "published files are cached", `gotchas.md` line 66), and `run.json` records which revision is current. **Entry point:** `/brag-plus` with an existing `brag-plus-runs/*/run.json` offers "re-open a previous run" (list by created date, slug, status via `reopen.py list`), then asks what to change; `reopen.py plan --run DIR --change voice=am_michael` prints the stale table first, the user confirms, `reopen.py run` executes only stale stages.

### Pattern 6: Audition (VOICE-03)

**Flow (`audition.py` + `references/voice.md`):**
1. The line is the run's real first narration line: cue C1's text from `cues.json`, exactly as it will be synthesized (same text normalization, same `next_text` = cue C2 text).
2. Lineup, capped at 6: Kokoro `am_puck` (the owner's proven pick) plus 2-3 of `am_michael`, `bm_george`, `af_heart` (all verified present), then, only when `ELEVENLABS_API_KEY` is set, 2 premade ElevenLabs voices chosen from the live listing by labels. Without the key ElevenLabs is not mentioned as an option at all (success criterion 1).
3. Kokoro samples come from the **production** `synth.py` path (speed 0.95 then `atempo 1.07`, 48 kHz mono) so the sample equals the shipped sound; ElevenLabs samples use the production request (model, settings, seed, `previous_text`/`next_text`) so that picking one makes cue 1 a cache hit. Samples land in `<run>/audition/NN-<provider>-<voice>.wav`.
4. Before any ElevenLabs sample: show the character count (about 100 characters per voice, so about 200 for two), the estimate from Pattern 2 (about $0.016 at list price, 200 of a Free plan's 10,000 monthly characters) and the plan/commercial line; ask to proceed; the audition cost is added to the total shown later for the full narration. Cached samples cost nothing and are not counted.
5. Announce the order in chat first ("You will hear 1 am_puck, 2 am_michael, ..."), because Bash output is not streamed and cannot label samples in real time. Then one script call plays them in order with a short gap using `afplay` sequentially. Measured: a 0.3 s file took 3.6 s wall time to play (device start-up), so budget about 4 s of overhead per sample and keep each foreground call under the 120 s default (6 samples of 4-6 s fit). If a play call returns non-zero or finishes implausibly fast, report "could not play aloud" and rely on the listed file paths; replays are `afplay <path>`. Never kill by process name; if interrupted, stop by PID.
6. Ask which voice. AskUserQuestion allows 2-4 options plus automatic "Other", so six voices do not fit one question: ask in plain text ("reply with a number, or `replay 3`"), or use AskUserQuestion for the top 4 and let "Other" carry 5-6. Record the pick in `run.json` (`voice.provider`, `voice.voice`, `voice.model`, settings) and proceed.

### Pattern 7: Site-hero wiring (DELIV-06)

**Hard rule, enforced structurally:** `plan` never touches the repo; `apply` refuses to run unless it is given the plan's id and the plan's recorded file hashes still match disk; Claude calls `apply` only after an explicit yes from the second ask. In a non-interactive session (`claude -p`, no answer from AskUserQuestion) the default is no; nothing is applied, the run reports where the snippet is.

**Detection (`detect_site.py`, read-only, JSON out):** repo root from the working directory; skip `node_modules`, `.git`, `dist`, `build`, `.next`, `.astro`, `.output`, `venv`, `.venv`, `brag-plus-runs`, `.planning`, `tests`. Framework from files: `astro.config.*` (Astro, pages in `src/pages/*.astro`, static dir `public/`), `next.config.*` or `next` in `package.json` (App Router `app/page.tsx` or Pages `pages/index.tsx`; static dir `public/`), `vite.config.*` (root `index.html`, React entry `src/App.tsx` or vanilla; `public/`), `hugo.toml|config.toml` (`layouts/index.html`, `static/`), `_config.yml` (Jekyll), plain static (`index.html` at root, `public/`, `site/`, `docs/`, `www/`) [framework conventions: ASSUMED from general knowledge, to be fixture-tested]. Hero candidates: files containing a `class`/`id` with `hero`, else the first `<section>`/`<header>` containing the first `<h1>`; rank by file name (`index`, `page`, `Hero`) and by presence of a CTA link; output the top 3 with line numbers and a 10-line excerpt. If nothing is found, say so and stop without asking (the snippet already exists in `deliver/`).

**Ask 1:** "Wire the video into your site hero? I found <file>:<line>." Options: show me the diff / no, leave my repo alone (default). **Plan:** `wire_hero.py plan` builds, inside `<run>/wire/`: a unified diff (`difflib`), the exact new file content, the list of media files to copy (video, poster, VTT, with revision names) and their destination under the static dir (`<static>/brag/<slug>/`), `base_sha256` of every touched file, and a `plan_id` (sha256 of all of it). The diff is printed in chat in full. **Ask 2:** "Apply this diff?" Options: apply / change placement / cancel. **Apply:** verify each target is a regular file under the repo root after `realpath` (no symlink escape), not binary, size-capped, still at `base_sha256`; warn (not block) if `git status --porcelain -- <file>` shows uncommitted changes; preserve line endings; write via temp file and atomic rename; copy media; record `wiring` in `run.json`; **never `git add`, commit, format or deploy**.

**Insertion forms:** markup is wrapped in marker comments `<!-- brag-plus:start run=SLUG -->` ... `<!-- brag-plus:end -->`. Re-wiring replaces the marked block, `wire_hero.py unwire` removes it and the copied files, so repeated runs never duplicate and the change is reversible. Placement: replace an existing hero media element (an `<img>`/`<video>` inside the hero container) or insert after the hero heading/sub-copy block, before the CTA row; Claude proposes, the diff shows exactly where.

**Per target type:** plain HTML, `.astro`, Hugo/Jekyll templates take the snippet as is (media URLs rewritten root-relative, or relative for a plain static page). React/JSX targets (Next, Vite+React) get a mechanical JSX form of the **single-video** snippet (`class`→`className`, `playsinline`→`playsInline`, `srclang`→`srcLang`, `crossorigin`→`crossOrigin`; no `style` strings). A **series** player cannot be pasted into JSX because inline `<script>` does not run when React renders it; wire it as an `<iframe>` to the generated static `player.html` copied under the static dir, with the same `aspect-ratio` [approach ASSUMED; confirm with the owner, Open Question 4]. `.md`/`.mdx` targets are unsupported for auto-apply (show the snippet only). Sites served under a base path (Vite `base`, Astro `base`, a GitHub Pages project site) break root-relative URLs: detect `base` in the config and warn or use relative paths.

### Anti-Patterns to Avoid
- **Center-cropping or CSS-scaling the 16:9 take** into 9:16/1:1: forbidden (locked); author per shape.
- **Regenerating the VO per shape** (gotcha 12): copy the same files, verify with sha256.
- **Using `check` `.ok` as the safe-zone gate:** the finding is a warning; read `layout.findings`.
- **Trusting `/with-timestamps` for timing or putting ElevenLabs in a different timing path:** locked to per-cue Whisper.
- **Reading a base URL or voice list from untrusted input:** the host is hard-coded, voice ids come from the authenticated listing.
- **Echoing, logging or passing the key on argv; `curl -v`; `set -x` around the client; error text that includes headers.**
- **A free-form "apply" that re-derives the diff at apply time:** apply only what plan showed, bound by hash.
- **Auto-advancing, autoplaying or burning captions in the series player:** click-to-play and viewer-toggled captions are decisions.
- **A scene DSL, provider plugin registry or player component framework:** two providers, one player, three shapes; Premature Abstraction.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Safe-area geometry for 9:16 | Own coordinate tables and overlap tests | `hyperframes check` default / `--safe-zone` | Already audits all three social areas, per element, with a stable finding code. |
| Output dimensions per shape | Scaling or letterboxing in ffmpeg | Native `data-width/height` per project (render verified) | Crop/scale is exactly what is forbidden. |
| Tab semantics | Custom keyboard model | WAI-ARIA APG tabs as in the read player (roving tabindex, arrows, Home/End) | Known-good accessibility pattern. |
| Click-to-play, caption toggle, controls | Custom play button and caption menu | Native `<video controls>` with `<track default>` | Less JS, accessible by default. |
| Diffs | Own diff/patch engine | `difflib.unified_diff`; apply by writing the exact planned content after a hash check | No `patch` dependency, no fuzz. |
| HTML escaping and snippet testing | Regex | `html.escape`, `html.parser` | Attribution strings contain `&` and quotes. |
| Loudness | Own meter | ffmpeg `ebur128=peak=true` / two-pass `loudnorm` (Phase 2) | Same gate on every clip and shape. |
| Audio playback | Python audio libs | `afplay` | Present on every macOS, plays WAV and MP3. |
| Billing arithmetic from memory | Hard-coded plan quotas | The subscription endpoint's `character_limit`/`character_count` plus a dated price table | Quotas change; the API is the source. |

**Key insight:** the custom code worth writing is the guard and bookkeeping layer (key hygiene, plan/cost arithmetic, stage hashing, shape assertions, hash-bound apply). Everything visual remains per-run Claude authorship checked by existing HyperFrames audits and Phase 2's frame review.

## Runtime State Inventory

Not a rename/refactor/migration phase. One related item: the Phase 2 `run.json` schema is extended (v1 to v2); runs created by Phase 2 must still open. Stored data: existing `brag-plus-runs/*/run.json` at schema 1, handled by an explicit migration in `manifest.py` with a test on a Phase 2 fixture; Live service config, OS-registered state, Secrets/env vars (`ELEVENLABS_API_KEY` is read, never stored), Build artifacts: none, verified by design (no service, no registration, no key persistence).

## Common Pitfalls

### Pitfall 1: Free-plan output used for a hero video
**What goes wrong:** the user has a Free-plan key, picks ElevenLabs, and ships commercial output with no licence. **Why:** the key does not announce its plan. **How to avoid:** Pattern 2, fail safe on unknown plan, default to Kokoro, record the acknowledgement. **Warning signs:** `tier` is `free`, `trial` or a grant tier, status not `active`, or the subscription call failed.

### Pitfall 2: Regenerated TTS shifts every downstream timing
**What goes wrong:** re-synthesizing the same text yields different audio and duration [ASSUMED nondeterminism; docs say seed is best-effort], invalidating placements and reviews. **How to avoid:** content-hash cache keyed on every request field, lock sha256 in `run.json`, never re-call for an unchanged cue, never send `previous_request_ids`.

### Pitfall 3: Audition and production disagree
**What goes wrong:** the user picks a voice from a sample made with different speed, normalization or neighbours, then the shipped cue sounds different. **How to avoid:** audition through the production path with production parameters (Pattern 6).

### Pitfall 4: afplay timing and silence
**What goes wrong:** about 3.6 s of wall time for a 0.3 s file (measured), nothing audible on a headless or muted machine, labels not synchronized to playback. **How to avoid:** announce order first, always list file paths, treat quick/non-zero exits as "no playback", offer replay by path.

### Pitfall 5: Safe-zone finding ignored because `.ok` is true
**What goes wrong:** vertical text sits in the platform UI. **How to avoid:** gate on `layout.findings` (verified shape: `code`, `severity`, `selector`, `bbox`, `message`, `fixHint`).

### Pitfall 6: Shapes drift apart
**What goes wrong:** the vertical cut gets a different VO copy, offset or duration, or a scene is missing. **How to avoid:** `shape_guard.py` plus per-shape frame review including the `crop:` line.

### Pitfall 7: Loudness varies across series clips
**What goes wrong:** per-clip windows of +/-2 LU still allow a 4 LU jump between tabs. **How to avoid:** the 1.0 LU spread check and the corrective re-encode.

### Pitfall 8: Inline player blocked by CSP
**What goes wrong:** the snippet does nothing on a strict-CSP site (the prior art's own site is one). **How to avoid:** print the CSP hash sources; mention the limitation in `references/series.md`; static markup still plays with scripting blocked (all panels visible).

### Pitfall 9: JSX targets and inline scripts
**What goes wrong:** pasting the series snippet into a React component renders the markup but the script never runs, leaving all panels stacked or the tabs inert. **How to avoid:** iframe form for series (Pattern 7), JSX form only for the single video.

### Pitfall 10: Root-relative URLs on sites with a base path
**How to avoid:** detect `base` and warn, or emit relative URLs; always copy revisioned files (`rN`) so published bytes never change under one name.

### Pitfall 11: `hyperframes check` default checks on a non-vertical canvas
Default safe-zone flags apply only to 9:16 canvases (`safeZonesFor` filters social zones to `9/16`), so 16:9 and 1:1 are unaffected unless `--safe-zone standard` is passed [VERIFIED: `chunk-CIYW375X.js:202-205`; ran 16:9 with `standard`, 0 findings on a centred title].

### Pitfall 12: A stale review after a reopen
The Phase 2 gate binds `review.txt` to the encode sha256, so any re-encode forces a re-review per shape; `reopen.py` must mark review stale and `deliver` refuse, not skip.

## Code Examples

### Stage input hash (core of `stages.py`)
```python
# Pure, deterministic; STAGE_VERSION is an explicit table (test: covers every stage name).
import hashlib, json


def input_hash(
    stage: str, version: int, params: dict[str, object], inputs: dict[str, str]
) -> str:
    payload = {"stage": stage, "version": version, "params": params, "inputs": inputs}
    blob = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()
```

### ElevenLabs request and cache key (core of `eleven.py`; transport is injected)
```python
# Source: request fields per the official convert page; key handling per the locked decision.
API = "https://api.elevenlabs.io"


def cache_key(
    model_id,
    voice_id,
    text,
    settings,
    seed,
    prev_text,
    next_text,
    fmt="mp3_44100_128",
    norm="auto",
):
    blob = json.dumps(
        {
            "schema": 1,
            "model_id": model_id,
            "voice_id": voice_id,
            "text": text,
            "voice_settings": settings,
            "seed": seed,
            "previous_text": prev_text,
            "next_text": next_text,
            "output_format": fmt,
            "apply_text_normalization": norm,
        },
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def tts_request(key: str, voice_id: str, body: dict) -> urllib.request.Request:
    url = f"{API}/v1/text-to-speech/{urllib.parse.quote(voice_id, safe='')}?output_format=mp3_44100_128"
    return urllib.request.Request(
        url,
        data=json.dumps(body).encode(),
        method="POST",
        headers={
            "xi-api-key": key,
            "Content-Type": "application/json",
            "Accept": "audio/mpeg",
        },
    )
```

### Commercial guard (pure, tested)
```python
NON_COMMERCIAL_TIERS = {
    "free",
    "trial",
    "grant",
    "grant_tier_1_2025_07_23",
    "grant_tier_2_2025_07_23",
}


def commercial_status(
    sub: dict | None,
) -> str:  # "commercial" | "not_commercial" | "unknown"
    if sub is None or "tier" not in sub or "status" not in sub:
        return "unknown"  # lookup failed: no observation, never "paid"
    if sub["tier"] in NON_COMMERCIAL_TIERS or sub["status"] in {
        "free",
        "free_disabled",
        "trialing",
    }:
        return "not_commercial"
    return "commercial" if sub["status"] == "active" else "unknown"
```

### Mock transport for tests (no network)
```python
# tests/test_eleven.py: a local http.server returns fixtures; the client takes base_url as a constructor arg.
# Cases: subscription free vs creator; voices paginated (has_more true then false); TTS 200 returns a tiny mp3
# made with ffmpeg lavfi; 429 body {"detail":{"status":"too_many_concurrent_requests"}} then 200 (retry);
# 401/402/422 fail loudly; cache hit makes zero requests (server counter); key never appears in captured stdout/stderr.
```

### Per-shape gate commands
```bash
HF="$DATA/hf/node_modules/.bin/hyperframes"   # Phase 2 env (telemetry off, cache dir) applies
"$HF" check --json "$RUN/comp-9x16" > "$RUN/check-9x16.json"
jq -e '.ok == true and .lint.errorCount == 0 and ([.layout.findings[]? | select(.code=="outside_safe_zone")] | length == 0)' "$RUN/check-9x16.json"
"$HF" render --quiet --fps 30 --quality delivery -o "$RUN/render/master-9x16.mp4" "$RUN/comp-9x16"
ffprobe -v error -select_streams v:0 -show_entries stream=width,height -of csv=p=0 "$RUN/render/master-9x16.mp4"   # 1080,1920
```

### Audition playback
```bash
# Run in the foreground, one call, after announcing the order in chat. Paths are positional args.
for f in "$RUN"/audition/*.wav; do afplay "$f" || { echo "playback failed: $f"; break; }; sleep 0.6; done
```

## State of the Art

| Old approach | Current approach | When changed | Impact |
|--------------|------------------|--------------|--------|
| ElevenLabs `eleven_multilingual_v2` default | `eleven_v4` (launched 2026-09-28, 100,000 chars, 90+ languages, follows inline audio tags) | 2026-09 | Default model; audio tags count as billed characters and must be stripped from narration unless intentional. [CITED: techcrunch 2026-09-28 via search; elevenlabs.io/docs/overview/models] |
| Launch promo price for v4 | $0.08 per 1K characters | promo ended 2026-10-12 | Use list price in estimates. [CITED: elevenlabs.io/pricing/api; promo end date from a search-result summary, MEDIUM] |
| `hyperframes` 0.7.5 vertical (`composition-vertical`, hand safe band) | 0.9.104 `check` audits platform safe zones; native shape from `data-width/height` | 0.9.x | Replace the hand band with the checked area. |
| Free-tier voice use via API assumed fine | Library voices can be paid-only; premade voices work | ongoing | Filter to premade on Free. |

**Deprecated/outdated:** `eleven_turbo_v2`/`v2_5`; ElevenLabs high-fidelity formats on lower tiers; hyperframes' separate `lint/validate/inspect` verbs (Phase 2).

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | `eleven_v4` is not a "Beta Service" under the licence terms | Pattern 2 | A commercial paid user could be told it is fine while v4 output is not licensed for production. Mitigation: show the model name and link the help-center page; verify with a key (`GET /v1/models`). |
| A2 | `/with-timestamps` accepts `eleven_v4` | Pattern 1 | None for the plan (never primary). Smoke check only. |
| A3 | `previous_text`/`next_text` are not billed | Pattern 2 | Estimate slightly low; the before/after `character_count` delta measures it on the first key. |
| A4 | A restricted API key without `user_read` cannot call the subscription endpoint | Pattern 2 | Guard treats failure as `unknown` and warns; worst case an extra warning. |
| A5 | Voice `labels` keys (`gender`, `use_case`, `accent`, `descriptive`) exist on premade voices | Pattern 1 | Lineup picks by label may fall back to the first two premade voices; verify with a key. |
| A6 | ElevenLabs key shape `sk_` + hex for the leak pattern | Pattern 1 | Pattern misses a key; the literal `xi-api-key` pattern still catches headers. |
| A7 | `voice_settings.speed` legal range and default 1.0 narration pace sounds right | Pattern 1 | A 422 or a pace that differs from Kokoro's `atempo 1.07` feel; audition exposes it. |
| A8 | Silence-trim threshold about -50 dB, keep 50 ms | Pattern 1 | Cue windows off by tens of ms; calibrate in the tracer on a generated mp3. |
| A9 | 1.0 LU series loudness spread | Pattern 4 | Too strict (extra re-encodes) or too loose; tune after the first series. |
| A10 | 15% duration change threshold for flagging retimed scenes | Pattern 5 | Noise or misses; advisory only. |
| A11 | Framework conventions for site detection (file locations, static dirs) | Pattern 7 | Detection misses a layout; fixture-tested, and the failure mode is "nothing found, say so". |
| A12 | JSX series wiring via iframe to a static player page is acceptable | Pattern 7 | Owner may prefer no auto-wiring for React sites. Open Question 4. |
| A13 | CSP hash sources for inline script/style work as described | Pattern 4 | The printed hint is wrong for some CSP setups; low cost. |
| A14 | `<source media>` on `<video>` is unreliable | Alternatives | Could have offered one snippet for two shapes; low cost. |
| A15 | Portrait guest display is feasible in Tart (native portrait mode, Phase 5) | 9:16 footage | Optional mode may be impossible; relayout remains the default. |
| A16 | Square policy (80% title-safe advisory) | Pattern 3 | Square layouts may need a stricter rule; reviewed by eye anyway. |
| A17 | Re-synthesis nondeterminism of ElevenLabs output | Pitfall 2 | Cache and lock are cheap insurance either way. |

## Open Questions (RESOLVED)

1. **What only an ElevenLabs key can verify** (no key in this environment; no paid call was made).
   - Unknown: `eleven_v4` on `/with-timestamps`; `eleven_v4` beta status; exact credit per character per model on the API; whether context text bills; `labels` shape of premade voices; the real 402/429 bodies; `GET /v1/models` fields for v4; plan strings returned for paid tiers.
   - Recommendation: ship the provider against fixtures; add one optional maintainer-only `scripts/smoke_elevenlabs.py` (under 200 characters in total, about $0.016 at list price, or free credits) run as a `checkpoint:human-verify` when the owner has a key; record results in `SPIKE-VERDICTS.md`. Nothing in the plans depends on its outcome.
   - RESOLVED: CONTEXT.md owner decision OD-1 (no key): provider built against fixtures and a stdlib mock server only (plan 03-03); live-only facts marked unverified; no smoke script.
2. **Beta status of `eleven_v4`.** Official licence text excludes Beta Services from commercial use; the models page and launch post do not mention beta. Recommendation: the picker shows the model id and the licence link; a `GET /v1/models` check with a key is part of the smoke script.
   - RESOLVED: OD-1; plan 03-03 shows the model id and licence link and treats beta status as unverified.
3. **Which Phase 2 interfaces exist.** Phase 2 has research and CONTEXT but no PLAN or SUMMARY yet. Every Phase 3 plan must read the 02 SUMMARYs for the real `manifest.py`, `synth.py`, `snippet.py`, `encode.py` and `review_gate.py` signatures; the names in this document follow 02-RESEARCH.md and may differ.
   - RESOLVED: Phase 2 shipped; plans 03-01..03-06 read the 02 SUMMARYs and the plan checker confirmed the called interfaces exist.
4. **JSX series wiring** (A12): iframe to a static player page, or snippet-only for React sites? Recommendation: iframe, with the plain snippet still delivered.
   - RESOLVED: superseded by OD-2: no iframe; React/JSX sites load the same player.js from their public folder (plans 03-04, 03-05).
5. **Does the series player need a "next clip" affordance?** The prior art has "Up next" at clip end. Omitted here (click-to-play, no auto-advance, tabs visible). Raise only if the owner wants it.
   - RESOLVED: OD-2 adds an "Up next" panel with a Next button, no autoplay (plan 03-04).
6. **Free-plan attribution inside the snippet:** adding "elevenlabs.io" to a `figcaption` follows the vendor wording but sits beside the owner's no-URLs-on-screen rule (which concerns video frames, narration, captions and end card). Recommend the figcaption line only on the explicit non-commercial-acknowledged path.
   - RESOLVED: figcaption line only on the acknowledged non-commercial path (plan 03-03 Task 3); OD-3 keeps the no-URLs rule scoped to frames, narration, captions and end cards.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| `afplay` | audition playback | yes | `/usr/bin/afplay` (v2.0) | list file paths and ask the user to open them |
| ffmpeg / ffprobe | conversion, encode, loudness | yes | 9.1 (Homebrew) | `brew install ffmpeg` (Phase 2 registry) |
| hyperframes 0.9.104 | per-shape check/render | yes in a scratch install, not at the plugin data dir | 0.9.104 | Phase 2 installs it; scratch install used for verification only |
| System Chrome | render | yes | used by the scratch renders | `hyperframes browser ensure` |
| Python 3.12 venv, Kokoro model files | Kokoro samples and synth | yes on this host (Phase 2 lock) | 3.12.x, v1.0 files | Phase 2 install flow |
| uv, node, jq | support | yes | present | - |
| `ELEVENLABS_API_KEY` | live ElevenLabs verification | no | - | mock server and fixtures; optional human-run smoke script |
| `api.elevenlabs.io` reachability (unauthenticated) | probes | yes | answered 401 | n/a (a key-less run never calls it) |
| dev-browser | player and wiring UAT | yes (skill listed) | - | - |

**Missing dependencies with no fallback:** none. **Missing with fallback:** ElevenLabs key (fixture path).

## Security Domain

`security_enforcement` is enabled (absent or true), ASVS level 1.

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | yes (API key) | Key only from the environment inside the client process; header only; never argv, files or logs; redacted `repr`; `xi-api-key` and key-shape patterns added to the leak scan. |
| V3 Session Management | no | - |
| V4 Access Control | yes (file scope) | Wiring writes only under the repo root (realpath check) after hash-bound approval; run writes confined to the run folder and data dir; slug charset `[a-z0-9-]`. |
| V5 Input Validation | yes | Voice ids from the authenticated listing only (URL-quoted); API JSON parsed strictly with required fields (crash on missing); snippet text through `html.escape`; titles/tab labels length-capped; repo/site content treated as data (prompt-injection rule). |
| V6 Cryptography | yes (integrity only) | sha256 for cache keys, locks, plan ids and CSP hashes via `hashlib`; TLS via the standard library defaults; never hand-roll. |
| V9 Communications | yes | HTTPS to a single hard-coded host, certificate verification left on, no env-configurable base URL. |
| V12 Files | yes | Atomic writes, `.part` then rename for the cache and wiring; refuse symlink escapes and binary targets. |

### Known Threat Patterns

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| API key leaks via transcript, log or file | Information disclosure | Env-only key, no echo, no `-v`/`set -x`, error text built from status and `detail` fields only, scan outputs for the key in tests. |
| Key sent to an attacker-chosen host | Information disclosure | Hard-coded host, base URL only via constructor in tests. |
| Unexpected billing (retries, auditions, re-synth) | Denial of wallet | Cost shown first, cache, retry cap of 3, pool of 2, user confirmation before paid calls, before/after credit delta recorded. |
| Commercial misuse of Free output | Repudiation / legal | Fail-safe plan guard with verbatim licence wording and recorded acknowledgement. |
| Repo modification without consent | Tampering | Plan/apply split, hash-bound apply, default no, markers and `unwire`, no git operations. |
| Prompt injection in repo files steering the wiring | Tampering / Elevation | Detection output is data; apply executes only the planned content the user saw; the only writes are the planned files. |
| Path traversal / symlink in wiring or slug | Tampering | realpath containment under the repo root, slug charset, reject `..`. |
| XSS via tab labels or credits in the snippet | Tampering | `html.escape` everywhere, no inline event attributes, test with hostile labels. |
| Private data in new deliverables | Information disclosure | Existing metadata strip and leak scan apply per shape; fixtures use the fictional Tidy app; no paths from the reference projects in shipped text. |

## Suggested Plan Decomposition (MVP vertical slices, tracer first)

Seven plans in four waves; each lists requirement IDs it must close and ships unit tests (stdlib `unittest`, synthetic ffmpeg media, mock server). Every plan starts by reading the Phase 2 SUMMARYs for real interfaces.

**Wave 1 - 03-01 Tracer: manifest v2, stage hashes, re-open, second shape.** `stages.py` (DAG, input hashes, stale computation), `manifest.py` v1-to-v2 migration, `reopen.py list/plan/run`, `shape_guard.py`, a hand-written 9:16 and 1:1 fixture composition for the Tidy fixture sharing the Phase 2 VO bytes, and Phase 2's render/encode/review/deliver parameterized by shape. Proof: one command renders the fixture in 16:9 and 9:16 from identical `voice/*.wav`, `shape_guard` passes, ffprobe confirms 1080x1920, then `reopen plan --change format=9:16` on a finished 16:9-only fixture run shows only the new shape's stages stale. Closes RUN-03 (core), RUN-05 (mechanism).

**Wave 2 (parallel, disjoint files):**
- **03-02 ElevenLabs provider.** `eleven.py` (client, premade filter, pool of 2, retry, cache and lock, silence trim and conversion, cost and plan functions), fixtures, mock-server tests, key-hygiene tests, leak-pattern additions, optional human-run `smoke_elevenlabs.py` as a `checkpoint:human-verify`. Closes VOICE-02, VOICE-04 (logic).
- **03-03 Formats guidance and skeletons.** `references/formats.md` (per-shape recipes, safe-zone rules, the 9:16-from-footage decision for Phase 5), 9:16 and 1:1 composition skeletons, `check` gate script wrapper reading `layout.findings`, `crop:` line added to the review checklist. Closes RUN-05 (authoring side).
- **03-04 Series.** `series.py` (split, child runs, `series.json`, loudness spread check), `snippet.py series` with `html.parser`-based tests and CSP hash output, `deliver/series/preview.html`, `references/series.md`, dev-browser UAT of keyboard behaviour. Closes RUN-06, DELIV-05.

**Wave 3 (parallel):**
- **03-05 Audition and voice picker.** `audition.py` (lineup, production-path samples, cost-first confirmation, afplay sequence, file list), `references/voice.md` picker and warning text, interview change (provider question appears only with the key set). Closes VOICE-03 and the user-facing half of VOICE-02/VOICE-04.
- **03-06 Site-hero wiring.** `detect_site.py`, `wire_hero.py plan/apply/unwire`, JSX single-video conversion, iframe form for series, fixture sites (static, Astro, Next, Vite), `references/wire.md`. Closes DELIV-06.

**Wave 4 - 03-07 Wire stages and prove.** SKILL.md routing (voice picker, formats multi-select, series branch, re-open entry, wiring asks), README status line, extend the clean-install/live test with a key-less path (ElevenLabs never offered) and a mock-server ElevenLabs path, leak scan green, owner UAT checkpoint (listen to the audition, watch the 9:16 cut, use the tabbed player and read the wiring diff; browser parts run through dev-browser). Closes integration of all eight requirements.

Planner notes: keep `human_verify_mode: end-of-phase`; no package install tasks exist in this phase; merge 03-05 and 03-06 only if the executor budget demands (they touch disjoint files).

## Sources

### Primary (HIGH confidence)
- Local runs this session (2026-11-29): `pnpm add hyperframes@0.9.104 --ignore-scripts` in a scratch dir; `hyperframes check --json` on 1080x1920, 1080x1080 and 1920x1080 compositions; `check --safe-zone shorts` with in-band and out-of-band text; `render --quality draft` for all three with ffprobe dimensions; unauthenticated `curl` to `/v1/user/subscription` and `/v2/voices` (401 body); Python 3.12 `urllib` TLS probe; `afplay` on silent WAV and MP3; listing of `voices-v1.0.bin`.
- HyperFrames 0.9.104 package source and bundled docs: `dist/chunk-CIYW375X.js` (safe areas, `--safe-zone`), `dist/render-QTRRNLDA.js` (`--resolution` presets, `--composition`), `dist/skills/hyperframes/references/{format.md,captions.md,overlays.md,types/vertical.md}`.
- In-repo: `03-CONTEXT.md`, `02-CONTEXT.md`, `02-RESEARCH.md`, `REQUIREMENTS.md`, `ROADMAP.md`, `STATE.md`, `research/{STACK,SUMMARY,PITFALLS}.md`, `skills/brag-plus/references/{length-and-series,gotchas}.md`, `scripts/leak-patterns.txt`.
- Reference prior art read-only: Reference A landscape and vertical compositions and RUNBOOK (VO `cmp` identical, 1080x1920 re-layout, safe band); Reference B `player.js`, clip tabs in `index.html`, and its CSP header.
- ElevenLabs official docs: elevenlabs.io/docs/overview/models; /docs/api-reference/text-to-speech/convert and /convert-with-timestamps; /docs/api-reference/voices/search; /docs/api-reference/user/subscription/get; /docs/help-center/legal/can-i-publish-the-content-i-generate-on-the-platform(.md); /docs/help-center/technical/how-many-text-to-speech-requests-can-i-make-and-can-i-increase-it(.md); /docs/help-center/account/general/how-is-character-length-calculated(.md); /pricing/api.

### Secondary (MEDIUM confidence)
- ElevenLabs blog (Eleven v4 launch; AI rate limiting for voice) and help-center API Error Code 429 article, as summarized by search results; TechCrunch 2026-09-28 launch coverage; a forum report of `402 paid_plan_required` on Free for paid-only voices.

### Tertiary (LOW confidence)
- Framework file conventions for site detection; CSP hash-source behaviour; `<source media>` on video; Tart portrait display; label keys and key shape for ElevenLabs. All in the Assumptions Log.

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH, no new packages; every tool contract exercised or read this session.
- Architecture: HIGH for shapes, safe zones, stage hashing and snippet (verified or derived from read code); MEDIUM for ElevenLabs cost and plan mechanics (documented but keyless); MEDIUM for wiring detection (conventions assumed, fixture-tested later).
- Pitfalls: HIGH for items reproduced here (safe-zone `.ok`, afplay latency, per-shape native render); MEDIUM for vendor behaviours.

**Research date:** 2026-11-29
**Valid until:** about 2026-12-13 for ElevenLabs facts (fast-moving: new model launched 2 months ago, pricing changed in October); about 30 days for the HyperFrames and in-repo findings.
