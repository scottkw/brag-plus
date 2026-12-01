---
phase: 02-first-narrated-video-mock-up-kokoro
plan: 07
subsystem: packaging
tags: [skill-router, allowed-tools, run-json, e2e, headless, plugin-metadata, kokoro, hyperframes]
requires:
  - phase: 02-first-narrated-video-mock-up-kokoro
    provides: stage scripts and references 02-01 to 02-06 (setup, run.json, voice, compose, encode, review, deliver)
provides:
  - final SKILL.md router (allowed-tools pre-approval of the skill's own scripts, stage records, scope statement)
  - plugin.json and marketplace.json at 0.2.0 with the new description, README status and requirements
  - fixture harness on preflight.sh and run.json
  - scripts/e2e-live-test.sh, a headless end-to-end /brag-plus run with /brag absent
affects: [phase-3, phase-6]
tech-stack:
  added: []
  patterns: [interpreter and script path written bare in every command so the allowed-tools rule matches the command text, run.json is the single record of voice, length and tone for every stage]
key-files:
  created:
    - scripts/e2e-live-test.sh
  modified:
    - skills/brag-plus/SKILL.md
    - skills/brag-plus/references/{compose,deliver,planning,review,setup,storyboard,voice}.md
    - .claude-plugin/plugin.json
    - .claude-plugin/marketplace.json
    - README.md
    - scripts/fixture-pipeline-test.sh
key-decisions:
  - "allowed-tools lists one rule per skill script (13 Bash rules plus one jq rule); install.sh is deliberately not pre-approved"
  - "Commands in SKILL.md and the references use a bare interpreter and script path: a quoted path does not match an allowed-tools rule (measured)"
  - "voice, speed and length come from run.json (interview), not plan.md"
status: complete
human_check: PENDING
commits: 2
plan_head_before: ecc6f188732b0f94db739c872250182e94eb946e
plan_head_after: c76834766d49f38ab8510e4af62b344e6d6424d2
estimate:
  tokens: 60000
  tasks: 2
actuals:
  tokens: 13000
  tasks: 2
  commits: 2
metrics:
  completed: 2026-11-29
---

# Phase 2 Plan 07: Final wiring and live end-to-end run Summary

One headless `/brag-plus` session with `/brag` absent went from interview answers to a delivered, reviewed, captioned and credited mock-up video (MP4, two posters, VTT, embed snippet, JSON) in 123 turns and 357 s, passing every automated gate; the owner's look-and-listen and the interactive confirmation check are still PENDING.

## What was built

- **Task 1 (10b5c6e):** final SKILL.md, plugin metadata and README, references aligned, harness on the final scripts.
- **Task 2 (c768347):** `scripts/e2e-live-test.sh`, run once with `--keep`: passed on the first round (no fix rounds needed).

## SKILL.md changes

- Frontmatter `allowed-tools` (YAML list, `${CLAUDE_SKILL_DIR}` and `${CLAUDE_PLUGIN_DATA}` substituted by Claude Code in those rules, plugin variables confirmed by the docs):

| Rule | Why |
|------|-----|
| `Bash(bash ${CLAUDE_SKILL_DIR}/scripts/hf.sh *)` | the pinned HyperFrames wrapper (check, snapshot, render, transcribe) |
| `Bash(bash ${CLAUDE_SKILL_DIR}/scripts/preflight.sh *)` | read-only tool report |
| `Bash(python3 -I ${CLAUDE_SKILL_DIR}/scripts/manifest.py *)` and `.../fetch_site.py *` | the two scripts that run before the venv exists (interview record, site read) |
| `Bash(${CLAUDE_PLUGIN_DATA}/venv/bin/python -I ${CLAUDE_SKILL_DIR}/scripts/<name>.py *)` for manifest, fetch_site, cues, synth, timing, scaffold, encode, review, deliver | the data-dir interpreter running one named skill script |
| `Bash(jq -e '.ok == true and .lint.errorCount == 0 and .browserSkipped == false' *)` | the one read-only helper a reference runs next to a script (the compose check gate); the rule is the gate's exact filter, so no other jq call is covered |

  No bare `Bash`, no `*` before a script name, no `bash *` or `python *` wildcard. `install.sh` is not pre-approved on purpose: the skill's per-tool question is the consent, and Claude Code's own prompt stays as a second gate for the one script that downloads and installs (T-02-35).
- Measured with a probe skill before writing the rules (headless, acceptEdits): a quoted script path (`bash "/path/hello.sh"`) is denied while the bare path with quoted arguments runs; redirects into the project directory and `mkdir -p` run without a prompt. SKILL.md therefore says to write the interpreter and script path bare, and every reference command was rewritten that way. The `$PY` and `$HF` shorthand in voice.md, review.md and compose.md could never match a rule (and each Bash call is a fresh shell), so they were replaced by the literal command.
- Limit found in the docs: the grant clears when the user sends the next message, so in an interactive run the pre-approval covers only the turn that started the skill. Later turns can prompt once per command. Not fixable inside the skill (it would need user-level permission rules); recorded for the owner.
- Stage records: a table of the 13 `manifest.py` stage names with the artifacts each records, `resolved` after the tools stage, `show` to validate. The headless run recorded all 13 stages, each done.
- Interview is now eight items, the slug rule and folder creation moved to `manifest.py init`, the stage-2 row says per-tool confirmation through setup.md and install.sh, description and "What this version does" state what ships and what does not.
- Kept: the "Start here" first-Read rule (Phase 1 live check still passes), 119 lines.

## Voice and length reconciled with run.json

voice.md no longer says `plan.md` records the voice: `<voice>` and `<speed>` are `interview.voice` in run.json (default am_puck, 0.95), `--length` is `interview.length_s`, and an `elevenlabs` answer is told to use Kokoro in this version. The commands carry `<voice>` and `<speed>` placeholders.

## Metadata and README

plugin.json 0.2.0 with a description of the narrated mock-up video; marketplace.json descriptions no longer say rendering, voice-over and delivery arrive later (they name what is still to come). README Status rewritten to match SKILL.md, Requirements now state macOS on Apple Silicon with Homebrew and about 1.3 GB of first-run downloads installed only after confirmation. No local paths. Acceptance greps: allowed-tools 1, "delivery arrive in later versions" 0, "does not produce a video" 0, "Today it covers the planning half" 0, "Start here" 1, version 0.2.0.

## Harness

`fixture-pipeline-test.sh` now runs `preflight.sh --mode mockup --voice kokoro` first (exit 3 listing the missing tools), creates the run folder through `manifest.py init`, records the interview and `resolved`, adds a `deliver` stage record after the first delivery and validates the document with `manifest.py show` (interview, data_dir, stage artifacts). Every 02-01 assertion is unchanged; last line `fixture-pipeline: OK`.

## Live end-to-end run (Task 2)

Command: `bash scripts/e2e-live-test.sh --keep` (model sonnet, `--permission-mode acceptEdits`, `--setting-sources project,local`, headless, `/brag` absent by construction). Result: last line `e2e-live: OK`.

- **Kept run folder:** `/var/folders/lb/2__vrh3n2n155kwhrvz08lv80000gn/T/brag-e2e.CqguiS/proj/brag-plus-runs/2026-11-29-tidy` (whole temp tree `/var/folders/lb/2__vrh3n2n155kwhrvz08lv80000gn/T/brag-e2e.CqguiS`, 48 MB; macOS clears it after a few days).
- **run.json resolved.data_dir:** `$HOME/.claude/plugins/data/brag-plus-inline` (the `--plugin-dir` id, equal to the maintainer data dir). Interview recorded visual_mode mockup, voice kokoro, format 16:9, series false, length_s 20. All 13 stages recorded `done`.
- **Turns and wall time:** 123 turns, 357 s (the plan expected 15 to 40 minutes). Tool calls: 40 Bash, 66 Read, 11 Write, 5 Edit.
- **Delivered files** (`deliver/`, base `tidy`): `tidy.mp4` 1,382,946 B; `tidy.poster.webp` 28,580 B; `tidy.poster.jpg` 70,812 B; `tidy.vtt` 315 B; `tidy.embed.html` 1,064 B; `tidy.json` 1,503 B. Video 19.2 s (20 requested; the voice is the clock), integrated loudness -16.5 LUFS, true peak -2.9 dBTP.
- **Review lines:** `dialogs: ok`, `leaks: ok`, `blank: ok`, `story: ok`, `verdict: PASS`, with a `viewed:` line for the contact sheet and 28 frames. The stream shows 29 Read calls on `review/` images, so the views happened.
- **Assertions that passed:** init skills hold `brag-plus:brag-plus` and no `/brag` skill; no tool call touched another plugin's paths; exactly one run.json; six deliver files for one base; `encode.py verify` on the MP4; `review.py gate`; `cues.py --cps 13`; VTT cue count 4 equals cues.json; the embed has exactly one `<track default ...>`; the VTT text holds no URL, domain or email (the CC BY credit in the figcaption keeps its links, as the owner's rule allows).
- **Permission denials:** 2, none on the skill's own scripts. (1) a diagnostic compound `command -v python3; python3 --version; ls -la; ls <data dir> <data dir>/venv/bin/python`, denied because of the `ls` of the data dir outside the working directory; (2) `<data dir>/venv/bin/python -I <run>/gen.py`, a scratch generator the model wrote into the run folder (not a skill script, so no rule covers it). The run continued and completed. `gen.py` stays in the run folder and is not delivered.
- Frames viewed by the executor after the run: the contact sheet (intro, Today list, Upcoming-to-Today drag, two-device sync, check-off end card with the product name, nothing blank apart from the unused tail of the sheet) and the JPEG poster (the Today card with the "One list for today" headline). No URL, domain or email on screen.

### Gates run after the changes

`claude plugin validate . --strict` passed (one non-blocking ICON_MISSING advisory from the directory checks); `build_assets_manifest.py --check` OK (30 assets); `unittest discover -s tests` under `-I` 210 tests OK; ruff check, ruff format --check and `mypy --strict` clean on scripts and tests; shellcheck clean on every `.sh` including the new one; `fixture-pipeline-test.sh` OK; `leak-scan.sh` clean; `clean-install-test.sh --live` printed `clean-install: OK` and `live: OK`.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Reference commands could never match the allowed-tools rules**
- **Found during:** Task 1 (permission probe)
- **Issue:** the references quoted the interpreter and script path (`"<DATA>/venv/bin/python" -I "${CLAUDE_SKILL_DIR}/scripts/x.py"`), and used `$PY` and `$HF` variables; neither form matches an allowed-tools rule, and the variables were also unset in a fresh Bash call.
- **Fix:** bare interpreter and script paths with quoted arguments in SKILL.md, planning, setup, storyboard, voice, compose, review and deliver; literal commands instead of `$PY` and `$HF`.
- **Files modified:** `skills/brag-plus/references/{compose,deliver,planning,review,setup,storyboard,voice}.md`

**2. [Rule 1 - Bug] voice.md and the interview disagreed about where the voice is recorded**
- **Fix:** run.json is the source for voice, speed and length (voice.md), as 02-03 recorded them.
- **Files modified:** `skills/brag-plus/references/voice.md`

### Choices inside the plan's freedom

- `EXPECTED_DATA` in the e2e script is `$HOME/.claude/plugins/data/brag-plus-inline` rather than `${CLAUDE_CONFIG_DIR:-$HOME/.claude}/...`, because the test unsets `CLAUDE_CONFIG_DIR` for the session; with it set in the caller the plan's form would compare against a directory the session never uses.
- The e2e adds `/plugins/cache/brag/` to the other-plugin path checks and fails the run on `error_max_turns` or any non-success result.
- `install.sh` is left out of allowed-tools (see above); the plan said "only the skill's own scripts", this is the narrower reading.
- The plan's literal `python -I -m unittest tests.X` form was replaced by `venv/bin/python -I -m unittest discover -s tests`, as the earlier summaries advised.
- No cross-plan code fixes were needed; the only edits outside this plan's listed files are the reference commands in deviation 1 (they are the router contract this plan owns).

## Human check: PENDING

Phase 2 does not close until the owner records both parts as passed. Nothing below has been done by the executor.

**Part 1: watch and listen to the first cut.**
1. Play `/var/folders/lb/2__vrh3n2n155kwhrvz08lv80000gn/T/brag-e2e.CqguiS/proj/brag-plus-runs/2026-11-29-tidy/deliver/tidy.mp4` with sound.
2. Open `/var/folders/lb/2__vrh3n2n155kwhrvz08lv80000gn/T/brag-e2e.CqguiS/proj/brag-plus-runs/2026-11-29-tidy/deliver/tidy.embed.html` in a browser (it needs `tidy.mp4`, `tidy.poster.webp` and `tidy.vtt` beside it, which they are) and press play.
3. Expected: the voice sounds natural and each line lands on the screen it describes; the music sits under the voice, ducks while it speaks and fades out at the end; captions are on by default, match the words and can be turned off; the mock-up looks like the Tidy Today view; no URL or domain appears on screen; the music credit shows under the video. Sign off on this first cut or list changes.

**Part 2: interactive per-tool confirmation in a fresh profile** (headless cannot show it).
1. Set `CLAUDE_CONFIG_DIR` to a new empty temp directory (for example `export CLAUDE_CONFIG_DIR=$(mktemp -d)`), run `claude` and log in.
2. Run `/plugin marketplace add <path of the checkout containing this plan's commits>` (the main checkout after the merge, or `.claude/worktrees/agent-ad86a036583baa859` before it), then `/plugin install brag-plus@brag-plus`.
3. Copy the fixture app: `cp -R <same checkout>/tests/fixtures/tidy-app $(mktemp -d)/tidy` and start `claude` in that folder with the same `CLAUDE_CONFIG_DIR`. Type `/brag-plus go`.
4. At the tools step choose Install for hyperframes and Skip for every other tool.
5. Expected: before any facts are gathered you see a table of tools with sizes and a data dir line ending in `brag-plus-brag-plus`; each missing tool gets its own question (at most four per prompt) with `Install (size)` and `Skip`; only hyperframes is installed; the skill names which stages cannot run for each skipped tool and ends the run because the voice environment was skipped. Record the data dir id the table printed.
6. Expect one Claude Code permission prompt for each `install.sh` call (it is not pre-approved), and possible prompts for script calls on later turns (the pre-approval covers only the turn that started the skill).

## Known Stubs

None. The `gen.py` in the kept run folder is a scratch file the model wrote there, not shipped.

## Threat Flags

None beyond the plan's threat model. T-02-35 (rules match only the skill's own scripts, `install.sh` excluded, e2e reports denials), T-02-36 (acceptEdits only in a temp project, the test installs nothing), T-02-37 (project,local settings plus the init-skills and tool-call jq checks, passed), T-02-38 (leak scan clean; logs and the kept run are in a temp dir outside the checkout and never committed).

## Notes for the verifier and Phase 3

- The marketplace-install data dir id (expected `brag-plus-brag-plus`) is not yet observed; it comes from Part 2.
- A first-run user on a Mac without Homebrew gets `missing>0` from preflight even with every other tool present (02-02 note), so the e2e and the harness need Homebrew.
- Whole-run length was 19.2 s for a 20 s request; the voice sets the length and the drift is reported by `timing.json`.

## Self-Check: PASSED

- Files exist: scripts/e2e-live-test.sh, skills/brag-plus/SKILL.md, .claude-plugin/plugin.json, README.md, this SUMMARY.
- Commits exist: 10b5c6e and c768347 are ancestors of HEAD.

## Owner end-of-phase check (2026-11-29)

- Part 1 (watch and listen to the first cut, copied to the owner's Desktop as brag-plus-first-cut/): **approved by the owner**.
- Part 2 (interactive per-tool confirmation), performed by the orchestrator in a tmux-driven Claude Code 2.1.332 TUI on the logged-in account with `--setting-sources project,local` (user plugins and /brag excluded), `--plugin-dir` at the merged checkout, and the maintainer data dir temporarily moved aside so every tool was missing: `/brag-plus go` showed one AskUserQuestion per missing tool (venv, hyperframes, kokoro-model, whisper-model) each with `Install (size)` / `Skip`; answering Skip/Install/Skip/Skip installed only HyperFrames (headless Chrome then re-checked ok), named the stages each skipped tool blocks, recorded the tools stage as failed in run.json, and ended the run before facts. Result: **PASS**. The data dir was restored afterwards.
- Marketplace data-dir id: not observable without a fresh logged-in profile (browser OAuth); the `--plugin-dir` path resolves to `brag-plus-inline`. Expected marketplace id `brag-plus-brag-plus` remains unverified.
