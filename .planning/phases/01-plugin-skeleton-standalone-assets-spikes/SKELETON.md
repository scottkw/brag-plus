# Walking Skeleton — brag-plus

**Phase:** 1
**Generated:** 2026-11-28

## Capability Proven End-to-End

A Claude Code user who has never installed /brag adds the brag-plus marketplace from its GitHub repo, installs `brag-plus@brag-plus` into a clean profile, types the bare `/brag-plus`, and the skill starts and reads its own bundled planning guidance from `${CLAUDE_SKILL_DIR}/references/`. It reads no file belonging to any other plugin.

This plugin has no database, server or UI to stand up. The template's layers map onto it like this:

| Template layer | brag-plus equivalent |
|----------------|----------------------|
| Framework / routing | Claude Code plugin loader: marketplace.json → plugin.json → `skills/brag-plus/SKILL.md`; the "route" is the bare `/brag-plus` command |
| Real read | The skill reads its references (planning, tones, storyboard, length, audio, gotchas) and `assets/manifest.json` at run time |
| Real write | The skill writes `facts.md`, `plan.md` and `storyboard.md` into a run folder in the user's project; the maintainer script writes `assets/manifest.json` |
| UI interaction | The interview conversation (topic, tone, length) that produces the plan |
| Deployment | Push to the private GitHub repo `scottkw/brag-plus`; install by `owner/repo` into a clean profile |

Proof commands: `scripts/clean-install-test.sh` (throwaway profile, staged copy), `scripts/clean-install-test.sh --live` (bare `/brag-plus` reads `references/planning.md`, no /brag paths touched), `scripts/clean-install-test.sh --source scottkw/brag-plus` (install from the GitHub URL after the push).

## Architectural Decisions

| Decision | Choice | Rationale |
|---|---|---|
| Distribution | Claude Code plugin with a single-repo marketplace at the repo root: marketplace `brag-plus`, plugin `brag-plus`, install id `brag-plus@brag-plus` | Owner-settled install contract (CONTEXT, one-way: published instructions and users' marketplace entries depend on it). Validated with `claude plugin validate --strict`; the marketplace needs its own top-level description |
| Entry point | `skills/brag-plus/SKILL.md` as a short router (about 150 lines, hard cap 200 in Phase 1) plus per-stage `references/*.md` loaded on demand through `${CLAUDE_SKILL_DIR}` | Skill content stays in context every turn, so heavy prose lives in references. Bare `/brag-plus` resolves with no `commands/` shim (verified on Claude Code 2.1.332) |
| Invocation | Bare command plus natural phrases; model invocation stays enabled; description leads with brag-plus differentiators (narrated, voice-over, screenshots or VM footage, series) | CONTEXT "Invocation"; residual overlap with /brag on "make a launch video" is accepted |
| Data layer | No database. Bundled assets under `skills/brag-plus/assets/` (music, sfx) with `manifest.json` (path, sha256, bytes, kind, license, source, attribution, tags) generated from hand-written `sources.json` by a stdlib script with `--check` | CONTEXT "Integrity record". Phase 2+ read the manifest for track choice and credits; CI checks hashes on every push |
| Run state | Per-run working files in `brag-plus-runs/{YYYY-MM-DD}-{slug}/` under the user's current directory (Phase 1: facts.md, plan.md, storyboard.md) | Runs produce artifacts for the user's own site, so they live with the project. Reversible: Phase 2 defines the run manifest and may move this |
| Persistent tool state | `${CLAUDE_PLUGIN_DATA}` for the Python venv, pinned HyperFrames node_modules, models and built recorder (from Phase 2) | Survives plugin updates; `${CLAUDE_PLUGIN_ROOT}` changes on every update (STACK research) |
| Auth | None in the plugin. ElevenLabs key read from the environment in Phase 3; GitHub access is the maintainer's own gh login | No secrets handled by the skill in Phase 1 |
| Composition engine | HyperFrames, exact pin `hyperframes@0.9.104`, installed by path with `--ignore-scripts`, telemetry off | Confirmed or replaced by the S1 spike verdict in `.planning/research/SPIKE-VERDICTS.md` |
| Licensing | MIT for brag-plus (root LICENSE, `license: MIT` in plugin.json, author `scottkw`, no email anywhere); bundled music CC BY 4.0 (credited with an edited-use statement), SFX CC0 (Kenney, credited anyway); /brag credited as inspiration with its MIT notice for the adapted preset names and field headings | PROJECT.md constraints; CC BY 4.0 s3(a)(1) |
| Asset storage | Plain git for ~10 MB of MP3 plus small OGG files; `.gitattributes` marks audio binary; no Git LFS | CONTEXT "Music storage" (costly to undo: binaries stay in history) |
| Maintainer and CI scripts | bash (`set -euo pipefail`, shellcheck-clean) and Python standard library run as `python3 -I`; repo-level `scripts/` for leak and install tests, skill-level `scripts/` for the manifest builder; unittest under `tests/` | No third-party dependencies for gates; runs the same locally and on ubuntu-latest |
| CI | GitHub Actions `leak-guard`: leak scan (patterns in the repo, username and hostname rule from a repository secret), JSON validity, manifest check, manifest tests; `contents: read`, checkout pinned by SHA | CONTEXT "Early leak guard"; `.planning/` and `.claude/` excluded until the Phase 6 scrub |
| Test harness | `scripts/clean-install-test.sh`: throwaway `CLAUDE_CONFIG_DIR` (so /brag is absent by construction), staged working tree without ignored files, `--live` headless bare-command check in the default profile via `--plugin-dir`, `--source OWNER/REPO` for the GitHub install | CONTEXT "Clean-install test method"; local-path marketplaces are read in place, so staging catches files a git install would miss |
| Directory layout | `.claude-plugin/`, `skills/brag-plus/{SKILL.md,references/,assets/,scripts/}`, `scripts/`, `tests/`, `.github/workflows/`, `LICENSE`, `README.md`, `CREDITS.md` at the repo root | CONTEXT "Repo layout". Root plugin means `.planning/` ships in install caches; revisit with the Phase 6 scrub |

## Stack Touched in Phase 1

- [ ] Plugin scaffold: manifests, `validate --strict`, `.gitattributes`, LICENSE, README, CREDITS (plan 01-01)
- [ ] Route: bare `/brag-plus` starts the skill in a clean profile (plan 01-01 tracer, re-proven from GitHub in 01-07)
- [ ] Real read: skill reads its references and the asset manifest (01-01, 01-04, 01-05)
- [ ] Real write: skill writes facts.md, plan.md, storyboard.md in a run folder; maintainer script writes manifest.json (01-01, 01-04, 01-05)
- [ ] Interaction: interview with seven tone presets plus freeform, length rules and series suggestion (01-04)
- [ ] Deployment: main pushed to the private repo, leak-guard green, GitHub-URL install in a clean profile (01-07)
- [ ] Feasibility spikes recorded for later slices: HyperFrames pin (01-02), Linux GUI guest (01-06), ende.app license (01-03, 01-07)

## Out of Scope (Deferred to Later Slices)

- Rendering, voice-over (Kokoro), word timing, captions, music mixing, frame review, MP4/poster/snippet delivery, tool preflight and per-tool install prompts (Phase 2)
- ElevenLabs, voice audition, 9:16 and square formats, clip series output, re-opening a run (Phase 3)
- Screenshot capture and the frame leak scan before delivery (Phase 4)
- Tart VM recording, golden images, macOS privacy grants, cursor and keycap overlays (Phase 5)
- Comprehensive README and the whole-history scrub; removing the `.planning/`/`.claude/` leak-scan exclusions (Phase 6)
- A `commands/brag-plus.md` shim (only if the bare command stops resolving)
- Installing the Claude CLI in CI (declined: SUS package with a postinstall script; validate runs locally)

## Subsequent Slice Plan

Each later phase adds one vertical slice on top of this skeleton without changing its architectural decisions:

- Phase 2: one `/brag-plus` run produces a narrated mock-up video (Kokoro voice, HyperFrames composition, frame review, web-ready MP4, poster, captions, embed snippet with the manifest's music credit)
- Phase 3: voice choice (ElevenLabs, audition by ear), 16:9 / 9:16 / square, clip series with a tabbed player, re-open a run
- Phase 4: videos from real web and macOS screenshots, with a leak scan of frames before delivery
- Phase 5: Claude-scripted Tart VM recordings (macOS app, web in VM, then Linux per the S2 verdict)
- Phase 6: comprehensive README crediting /brag, pre-publish history scrub, public release
