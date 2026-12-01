# Phase 3: Voice choice, formats, and series - Pattern Map

**Mapped:** 2026-11-29
**Files analyzed:** 27 (new or extended)
**Analogs found:** 25 / 27 (all analogs git-tracked; Reference B analogs are tracked in `~/dev/<reference-b>`)

Owner decisions in CONTEXT.md supersede RESEARCH.md: series player ships as `player.js` + `player.css` + tabs markup + JSON clip list (not inline script/style); ElevenLabs is built against fixtures and a stdlib mock server only.

## File Classification

| New/Modified File (under `skills/brag-plus/` unless noted) | Role | Data Flow | Closest Analog | Match |
|---|---|---|---|---|
| `scripts/eleven.py` | service/provider | request-response + file-I/O (cache) | `scripts/synth.py` (cue-to-wav contract) | role-match |
| `scripts/audition.py` | utility | batch + file-I/O | `scripts/synth.py` | role-match |
| `scripts/stages.py` | utility (pure DAG/hash) | transform | `scripts/manifest.py` (validators, sha256, canonical JSON) | role-match |
| `scripts/reopen.py` | CLI | CRUD on manifest | `scripts/manifest.py` (argparse subcommands) | exact |
| `scripts/shape_guard.py` | gate/validator | transform | `scripts/encode.py` `check_master`/`verify` + `scripts/review.py` gate | role-match |
| `scripts/series.py` | CLI | batch + CRUD | `scripts/manifest.py` + `encode.py` `measure_loudness` | role-match |
| `scripts/snippet.py` (new; Phase 2 embed lives in `deliver.py` + `assets/embed.template.html`) | generator | transform | `scripts/deliver.py` lines 252-265 | role-match |
| `scripts/detect_site.py` | utility, read-only | file-I/O | `scripts/fetch_site.py` (JSON out, skip-lists) | role-match |
| `scripts/wire_hero.py` | CLI plan/apply | file-I/O, atomic write | `scripts/deliver.py` (refuse overwrite, rollback) + `manifest.write_doc` | role-match |
| `scripts/manifest.py` (modify: schema v2, migration) | model | CRUD | itself | exact |
| `scripts/synth.py` (modify: provider-keyed) | service | batch | itself | exact |
| `scripts/deliver.py`, `encode.py`, `review.py` (modify: per-shape, series) | service | batch | themselves | exact |
| `assets/player/player.js` | component (browser) | event-driven | `~/dev/<reference-b>/public/js/player.js` | exact |
| `assets/player/player.css` | style | n/a | `~/dev/<reference-b>/public/css/site.css` (player rules) | role-match |
| `assets/player/series.template.html` (tabs markup + `<script type="application/json">`) | template | transform | `assets/embed.template.html` + Reference B `public/index.html` clip tabs | role-match |
| `references/voice.md` (extend) | doc | n/a | itself | exact |
| `references/formats.md`, `series.md`, `wire.md`, `reopen.md` (new) | doc | n/a | `references/length-and-series.md`, `references/voice.md` | role-match |
| `SKILL.md` (modify) | doc | n/a | itself | exact |
| `tests/test_eleven.py`, `test_audition.py`, `test_stages.py`, `test_reopen.py`, `test_shape_guard.py`, `test_series.py`, `test_snippet.py`, `test_detect_site.py`, `test_wire_hero.py` | test | n/a | `tests/test_synth.py`, `tests/test_manifest.py`, `tests/test_deliver.py` | exact |
| `tests/fixtures/eleven/*.json`, `tests/fixtures/sites/*` | fixture | n/a | `tests/fixtures/tidy-app/`, `tests/fixtures/tidy-run/` | role-match |
| `tests/mock_eleven_server.py` (stdlib `http.server`) | test helper | request-response | none | none |
| `scripts/series-player-uat` (dev-browser) / `scripts/fixture-pipeline-test.sh` (extend) | harness | n/a | `scripts/fixture-pipeline-test.sh` | role-match |
| Player static check (strict CSP, clip-list rules) | test | transform | Reference B `scripts/check-static.sh` (referenced in player.js comment) | role-match |

## Pattern Assignments

Every shipped script copies this shared header: module docstring stating contract and exit codes (0 ok, 1 explained failure, 2 usage, 3 missing input), `argparse` with absolute-path types, `main(argv: list[str] | None = None) -> int`, `if __name__ == "__main__": sys.exit(main())`, stdlib only, py310 (`X | None`, `dict[str, Any]`).

### `scripts/eleven.py` (provider, request-response + cache)

**Analog:** `scripts/synth.py`. Match its output contract: `voice/<id>.wav` mono 48 kHz, plus a record `{id, file, duration, sha256}` and `durations.json` written the same way.

**Imports, helpers to copy verbatim** (`synth.py` 1-55):
```python
def abs_dir(value: str) -> Path:
    path = Path(value)
    if not path.is_absolute() or not path.is_dir():
        raise argparse.ArgumentTypeError(f"not an absolute existing directory: {value}")
    return path


def write_json(path: Path, data: object) -> None:
    text = json.dumps(data, indent=2, sort_keys=True) + "\n"
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(text)
    os.chmod(tmp, 0o644)  # mkstemp makes 0600; deliverables must be readable
    os.replace(tmp, path)
```
**Record shape** (`synth.py` 116-150): per cue, serial loop, `subprocess.run(atempo_args(raw, out), check=True)`, duration measured AFTER processing (`frames / SAMPLE_RATE`, rounded 6), `sha256_file(out)`. ElevenLabs path: mp3 from cache -> ffmpeg to 48 kHz mono wav -> same record. No atempo for ElevenLabs (Kokoro-specific recipe).
**Cache write:** `.part` then `os.replace`, same atomic idiom as `write_json`.
**Injectable transport** for tests: pass an opener/base URL param so tests point at the stdlib mock server. Key from `os.environ["ELEVENLABS_API_KEY"]` only, never in files, logs, or `run.json`; host allowlist.
**Errors:** the project rule "let it crash, no silent fallbacks" (CLAUDE.md): model fallback only with a printed notice. 401/402/429 bodies parsed from fixtures; mark live-only facts unverified in docstring.

### `scripts/audition.py` (batch, file-I/O)

**Analog:** `scripts/synth.py` main (152-201): reads `cues.json` (`json.loads(...)["cues"]`, first cue = C1 text), writes under `<run>/audition/NN-<provider>-<voice>.wav`. Call the production Kokoro path (import/reuse `synth.synthesize` or subprocess `synth.py` with a one-cue temp run) rather than reimplement; playback via `afplay` sequentially, non-zero or implausibly fast exit => print "could not play aloud" and list paths. Never kill by process name.

### `scripts/manifest.py` (modify: schema v2 + migration)

**Strict-validation pattern to extend** (`manifest.py` 123-131, 223-242):
```python
def _exact_keys(obj: object, keys: tuple[str, ...], where: str) -> dict[str, Any]:
    if not isinstance(obj, dict):
        raise ManifestError(f"{where}: must be an object")
    if set(obj) != set(keys):
        missing = sorted(set(keys) - set(obj))
        extra = sorted(set(obj) - set(keys))
        raise ManifestError(f"{where}: missing keys {missing}, unknown keys {extra}")
    return obj
```
Unknown keys are an error by design, so every new key (`interview.formats`, stage `input_hash`/`inputs`, `shapes`, `voice.*`, `elevenlabs`, `wiring`, `series`) must be added to the key tuples AND `validate_*`, with a v1->v2 migration in `read_doc` (`SCHEMA_VERSION = 1` at line 42 is checked at line 226). Note existing `STAGE_NAMES` (line 53) is `interview, tools, facts, plan, storyboard, cues, voice, timing, compose, render, encode, review, deliver`; the RESEARCH DAG uses finer names (timing-words, timing-place, captions, lanes, comp, series player, wiring). Planner must decide: extend `STAGE_NAMES` or keep coarse names and put sub-stages in `inputs`. `interview.format` (single string, `FORMATS = ("16:9","9:16","1:1")`) vs the new `formats` list needs an explicit migration decision. Writes go through `write_doc` (validate, then atomic temp + `os.replace`).
**CLI subcommands** pattern: `build_parser` (392) + `cmd_*` functions returning ints (277-390); copy for `reopen.py list|plan|run`.

### `scripts/stages.py` (pure, transform)

**Analog:** `manifest.artifact_record` (353) for sha256 of artifacts; use `json.dumps(obj, sort_keys=True, separators=(",", ":"))` as canonical JSON for `input_hash`. `STAGE_VERSION` constant table with a test asserting it covers every stage (pattern from `tests/test_manifest.py` table checks). Keep pure functions (no I/O in the topological walk) so the test builds fake run dirs in `tempfile.TemporaryDirectory`.

### `scripts/shape_guard.py` and `scripts/series.py` (gates)

**Analog:** `scripts/encode.py` `measure_loudness` (96), `loudness_ok` (167), `corrected_targets` (171), `check_master` (142); reuse, do not fork: `series.py check` imports the same ebur128 measurement. Gate failures return 1 with one-line messages naming the clip/shape/element, like `deliver.py` `shipped_problems` (90) which returns `list[str]` problems that `main` prints as `deliver: <problem>`.
**Refuse-and-print pattern** (`deliver.py` 215-225):
```python
if problems := shipped_problems(args.skill, run, encode):
    print(
        "deliver: refused, nothing delivered:\n"
        + "\n".join(f"deliver: {p}" for p in problems),
        file=sys.stderr,
    )
    return 1
```
Subprocess invocation of sibling scripts uses `[sys.executable, "-I", str(skill/"scripts"/"x.py"), ...]` (`deliver.py` 188-196).

### `scripts/snippet.py` + series player assets (generator, transform)

**Analog for generation:** `deliver.py` 252-265 (`string.Template` over `assets/embed.template.html`, every substituted value through `html.escape`, credit lines joined) and `free_base` (67-73) for `.rN` revision names (never overwrite; `FileExistsError` guard at 245-246; on any failure unlink everything written, lines 281-285).
```python
template = string.Template((args.skill / "assets" / "embed.template.html").read_text(encoding="utf-8"))
embed.write_text(template.substitute(poster=html.escape(f"{base}.poster.webp"), ..., credit=" ".join(html.escape(line) for line in credit_lines)), encoding="utf-8")
```
Template excerpt to mirror for each panel's `<video>` (`embed.template.html`): `<video controls preload="metadata" playsinline poster=... width="1920" height="1080">`, `<source type="video/mp4">`, `<track default kind="captions" srclang="en" label="English" src=...>` (captions ON by default, unlike Reference B).
**Per-owner decision:** emit `deliver/series/<shape>/{player.js,player.css,series.html (tabs + clip list), preview.html, README.txt}`; `player.js`/`player.css` are static assets copied unchanged from `assets/player/` (record sha256 in `assets/manifest.json` via `build_assets_manifest.py`). Use `<script type="application/json" id="clip-list">` json-dumped with `</` escaped (`<\/`) so data cannot close the tag. No inline script/style, so no CSP hash step (RESEARCH CSP section is superseded).

### `assets/player/player.js` (browser, event-driven)

**Analog:** `~/dev/<reference-b>/public/js/player.js` (201 lines, tracked there). Copy structure; apply the deltas the owner named.
**Copy as-is:**
- DOM built with `createElement`/`textContent` only (`el`/`button` helpers, lines 7-19), never `innerHTML`, never `style` attributes (CSP).
- Fail loudly validator (`validate(list, ids)` lines 21-39): unknown/missing keys throw; adapt entry key set to brag-plus (`src, poster, captions, duration, title, transcript`).
- Tabs: `select(index, {focus})` (50-65) pauses all videos only when switching; keydown map `{ArrowRight, ArrowLeft, Home, End}` with wrap (68-76); roving `tabIndex`; `aria-selected`; panels `hidden`.
- Tabs wired first, then `JSON.parse(player.querySelector('#clip-list').textContent)` so a bad list breaks clips, not navigation (82-87).
- `start(c)` calls `video.play()` synchronously in the click task (iOS) (89-97); play/pause-others on `play` event (130-133); `ended` panel with "Up next" and `Next: <title> →` button on all but last clip, `Replay clip` (107-123, 150-165); error panel with retry (`role="alert"`).
- Per-clip transcript sync (`syncTranscripts`, 45-47, 80).
**Change:**
- Captions ON by default: set `track.default = true` and `track.mode = 'showing'` (Reference B line ~110 comment "off ... no default" is the opposite).
- Remove `MEDIA` host prefix check and the `Download Reference B` last-clip CTA (last clip: only Replay); `srclang` `en`; no `crossorigin` unless clip src is cross-origin.
- No autoplay: Next button calls `start()` only on user click (already so: line 163 is a click handler), but the owner says "no autoplay" after clip end, which holds.
- Initialize from the markup `data-clip` ids, as Reference B does (`t.dataset.clip`).
- Strict CSP: `script-src 'self'` compatible (external file only).

### `assets/player/player.css`

**Analog:** Reference B `public/css/site.css` / `landing.css` player rules (not read in full; planner or executor should grep `.player-` there). Use `currentColor`, `:focus-visible` outlines, `[role=tabpanel][hidden]{display:none}`, `aspect-ratio` from the shape (via a `data-shape` attribute on the root, since inline style is forbidden), selectors scoped to a `.bp-series` root so a site's CSS cannot collide. RESEARCH lines 273-278 contain a vetted rule set to start from.

### `scripts/detect_site.py` (read-only JSON)

**Analog:** `scripts/fetch_site.py` (369 lines; read it before writing: it already emits JSON, enforces skip rules and size caps). Skip list per RESEARCH Pattern 7. Fixtures under `tests/fixtures/sites/{static,astro,next,vite}/` modeled on `tests/fixtures/tidy-app/`.

### `scripts/wire_hero.py` (plan/apply/unwire)

**Analog:** `deliver.py` safety idioms (refuse to overwrite, copy then verify sha256 equality at 247-251, rollback on exception 281-285) plus `manifest.write_doc` atomic write (245-254). `plan` writes only inside `<run>/wire/`; `apply` requires `--plan-id` and recomputes `base_sha256`; realpath-under-repo-root check; marker comments `<!-- brag-plus:start run=SLUG -->`. Record `wiring` in `run.json` through `manifest.py`, never a direct write. No analog for the git-status warning (use `subprocess.run(["git","status","--porcelain","--",file])`). React/JSX series: owner's iframe suggestion was tied to the superseded inline snippet; with external `player.js`, JSX sites load it from `public/` (per owner decision), so drop the iframe path.

### Tests (all new `tests/test_*.py`)

**Analog:** `tests/test_synth.py` 1-40 (load script by path, no package import):
```python
SCRIPT = (
    Path(__file__).resolve().parent.parent
    / "skills"
    / "brag-plus"
    / "scripts"
    / "synth.py"
)


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("synth", SCRIPT)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {SCRIPT}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
```
`unittest` style, `tempfile.TemporaryDirectory`, `contextlib.redirect_stdout/stderr` + `io.StringIO` for `main(argv)` return-code assertions (see `test_manifest.py`, `test_deliver.py`). Gate command: `python -I -m unittest discover -s tests`, plus `ruff check --select E,F,W,I,B,UP,ANN`, `ruff format --check`, `mypy --strict`.
**Mock server:** no analog; use `http.server.ThreadingHTTPServer` on `127.0.0.1:0` in a thread, serving `tests/fixtures/eleven/*.json` (voices pages, subscription free/creator, err_401/402/429), tear down in `tearDown`. Player test: parse generated HTML with `html.parser` and assert ARIA pairing, one `aria-selected=true`, `<track default>` per video, no `autoplay`, no `on*=`, no inline `<script>` without `type="application/json"`; then dev-browser UAT on `deliver/series/<shape>/preview.html` (CLAUDE.md: run it, do not ask the user).

### References (docs)

**Analog:** `references/voice.md` (numbered steps, exact command lines with `<DATA>`/`<RUN>`/`${CLAUDE_SKILL_DIR}` and exit-code notes; line 5 currently says ElevenLabs falls back to Kokoro; Phase 3 must replace that) and `references/length-and-series.md` (line 14 currently says "This version renders one 16:9 video" and must be updated). Command form:
`<DATA>/venv/bin/python -I ${CLAUDE_SKILL_DIR}/scripts/synth.py --data "<DATA>" --run "<RUN>" --voice <voice> --speed <speed>`
`formats.md` must carry RESEARCH "9:16 from recorded footage" section verbatim (Phase 5 reads it from the skill).

## Shared Patterns

### Atomic JSON writes
**Source:** `scripts/synth.py` 41-47 / `manifest.write_doc` 245-254. **Apply to:** eleven.py, series.py, wire_hero.py, audition.py, reopen.py (all JSON the pipeline writes; sorted keys, trailing newline, chmod 0644, `os.replace`).

### sha256 of files
**Source:** `synth.py` 50-55 (`sha256_file`, 1 MiB chunks). Note the helper is duplicated per script in the repo today (synth, deliver, encode); Phase 3 adds more copies. CLAUDE.md "3 real examples before abstracting" is already met; planner may choose to keep per-script copies (matches the existing convention, scripts run with `python -I` so cross-imports need explicit path handling) or add one shared module.

### Strict validation, crash on unknown
**Source:** `manifest._exact_keys`, `_choice`, `_string` (123-143). **Apply to:** `series.json` validator, `clip-list` generator, wire plan file.

### Never overwrite, revision names, rollback
**Source:** `deliver.py` `free_base` 67-73, 245-246, 281-285. **Apply to:** per-shape deliver, series deliver, wire copy.

### No URLs rule and credit text
**Source:** `deliver.py` `caption_leaks`/`shipped_problems` (75-120) and `scripts/leak-scan.sh`. **Apply to:** series captions per clip, end cards, narration; the player markup credit uses `html.escape` of manifest attribution lines (`composed_credits`, 147).

### Review gate before deliver
**Source:** `deliver.py` 183-207 runs `review.py gate` first and refuses on non-zero. **Apply to:** every shape and every series clip before delivery.

### Install/consent
**Source:** `references/setup.md` (every install asked first). **Apply to:** nothing new may install packages; ElevenLabs needs none.

## No Analog Found

| File | Role | Data Flow | Reason |
|------|------|-----------|--------|
| `tests/mock_eleven_server.py` | test helper | request-response | No HTTP server fixtures exist; use stdlib `http.server` |
| `scripts/wire_hero.py` git-status warning and diff generation (`difflib`) | utility | file-I/O | No existing diff or git-calling code in the skill |
| Per-shape composition authoring (HTML/GSAP per canvas) | authored content | n/a | Only `assets/composition/index.skeleton.html` and `references/compose.md`; extend them, no code analog |
| `retime.py` (rewrite `data-start`/`data-duration` by element id) | transform | file-I/O | Nearest is `scaffold.py` (HTML generation) and `timing.py` placement; no regex-rewrite precedent |

## Metadata

**Analog search scope:** `skills/brag-plus/scripts/`, `references/`, `assets/`, `tests/`, `scripts/`, plus `~/dev/<reference-b>/public/js/player.js`.
**Files scanned:** about 20 read in full or in part (`manifest.py`, `synth.py`, `deliver.py` partial, `player.js`, `embed.template.html`, `voice.md`, `length-and-series.md`, `test_synth.py`).
**Not read in detail (executor should read before editing):** `encode.py`, `review.py`, `fetch_site.py`, `scaffold.py`, `timing.py`, Reference B `site.css`/`index.html`/`check-static.sh`.
**Open flags for planner:** (1) `STAGE_NAMES` coarse vs RESEARCH DAG fine names; (2) `interview.format` string vs `formats` list migration; (3) Phase 2 summaries should be read for any deviation from the code mapped here; (4) iframe wiring path for JSX is superseded by external `player.js`.
**Pattern extraction date:** 2026-11-29
