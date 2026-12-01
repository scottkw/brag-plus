---
phase: 05-tart-vm-recording
plan: 08
subsystem: vm-recording
tags: [skill-routing, allowed-tools, permissions, release-docs, 0.5.0, owner-check-pending]
status: complete
requires:
  - phase: 05-tart-vm-recording
    provides: "05-01..05-07: tartw.sh, doctor, grants and helpers, takes and footage, vm_compose, golden, VM tool rows and harness, session runner and hold"
provides:
  - "SKILL.md routes VM mode from the interview to delivery (stage rows 2b golden, 5b record, 5c timing, record stage record, VM rules)"
  - "A minimal VM allowed-tools list (read-only or run-folder-only commands) and a standing test of what is and is not pre-approved"
  - "VM sections in planning, review, compose, formats, deliver and gotchas references"
  - "README, CREDITS and plugin metadata at 0.5.0, with VM mode described as partly manual and tested with stand-ins"
affects: [Phase 5 owner-present live smoke test, Phase 6 pre-publish scrub]
requirements-completed: [SETUP-04, VM-01, VM-02, VM-05, VM-06, VM-07, VM-08]
actuals:
  tokens: 8400
  tasks: 2
  commits: 2
plan_head_before: 7c7ff7771c175ce7f69879c78094d107b4fd15e6
plan_head_after: b177671194fa41c8513b5d8f99bf6aae2244a88d
key-files:
  created:
    - tests/test_skill_routing.py
    - .planning/phases/05-tart-vm-recording/deferred-items.md
  modified:
    - skills/brag-plus/SKILL.md
    - skills/brag-plus/references/planning.md
    - skills/brag-plus/references/review.md
    - skills/brag-plus/references/compose.md
    - skills/brag-plus/references/formats.md
    - skills/brag-plus/references/deliver.md
    - skills/brag-plus/references/gotchas.md
    - README.md
    - CREDITS.md
    - .claude-plugin/plugin.json
    - .claude-plugin/marketplace.json
key-decisions:
  - "hold.sh windows is the only hold.sh subcommand pre-approved: di sends input to the guest, stop ends a hold and triggers the clone's deletion, snapshot drives the recorder"
  - "golden.sh and hold.sh rules constrain the argument order with a middle wildcard (golden.sh --data * --skill * plan --spec *, status --name *; hold.sh --data * --run * windows) because those scripts take --data and --skill before the sub-command"
  - "The routing test matches each rule the way Claude Code does (the text inside Bash(...), * for any text) against sample command lines, so a rule that is too broad fails, not only one that names a forbidden script"
duration: about 1h 30m (plus about 40 min waiting on harnesses)
completed: 2026-11-30
---
# Phase 5 Plan 08: VM routing, scoped permissions, release docs and the 0.5.0 bump Summary

**One /brag-plus command now reaches every VM step (preflight --mode vm, golden, grants, recon and takes, review, anchors, align, compose, then the shared encode, privacy scan and delivery), only read-only or run-folder-only VM commands are pre-approved with a standing test, and README, CREDITS and plugin metadata say 0.5.0 and describe VM mode honestly as partly manual and tested with stand-ins.**

## OD-1 and the owner's later choice (recorded)

Owner decision OD-1, 2026-11-30, verbatim: "I have done this in multiple projects to date. I know it works." Binding for this plan: stubs only. No real tart, VM, SSH, keychain, signing, grant, recorder or awake display was used, `preflight.sh --mode vm` was never run, no command that reaches the real tart was run, and none of the owner's existing VMs was named or touched. What did run for real: unit tests, `claude plugin validate`, the leak scan, ruff, mypy, shellcheck, the existing harnesses (their stub tart, stub guest and synthetic takes; real ffmpeg, Kokoro, Whisper, HyperFrames and Chrome), and `clean-install-test.sh --live` (a throwaway profile, the bare `/brag-plus` command through the logged-in claude CLI; it reaches no VM).

The owner later chose one owner-present live smoke test after this plan, run by the orchestrator with the owner. It is not part of this plan.

**Residual, as it now stands:** VM mode was built and tested with stubs; one owner-present live smoke test follows at the end of Phase 5.

### Residual list (what was proven only with stand-ins), gathered from 05-01 to 05-07

- **Tart and the host (05-01, 05-05, 05-07):** the real `tart list --format json` field names (`Name`, `Source`, `State`, `Running`) and `tart get` field `OS`; `tart ip --wait` and `tart stop --timeout` flags; a macOS VM slot being released after a stop (A10); Tart's real timing; the real doctor output when `golden.sh` and `session.sh` call it.
- **Recorder and grants (05-02):** the Screen Recording grant attribution through `open` on macOS 27 (A1, A2) and the `SCScreenshotManager` snapshot path; `kern.hv_vmm_present` inside a Tart guest and `CGEventSource` flag state over SSH (A12); `security create-keychain` against the search list (the first live `identity` run fails closed with "the keychain search list changed" if a Mac differs); the real `codesign` designated-requirement text for the self-signed identity.
- **Golden (05-05):** `sshd-keygen-wrapper` being listed after the first input request (A3); a fresh MAC on clone (A7); wallpaper through NSWorkspace under `launchctl asuser` with no prompt and the JXA call shapes (A8); the app's own update checks (A11); timing (A18); whether `NSRunningApplication.terminate` quits the app with no Automation prompt; the behavior of each desktop default on macOS 27.2.
- **Session (05-07):** dropped inputs in real takes; TextEdit and Finder shortcuts on macOS 27.2; the guest's NotificationCenter and Tips behavior; `lsappinfo` output and the window list under `launchctl asuser`; the Tart window being on the current Space.
- **Sync and overlays (05-03, 05-04, 05-07):** the host clock and the guest clock (A13) are the same real clock in the stubs, so the sync gate has not met a real offset; the guest cursor assumed absent from the capture (`showsCursor` false); keycap glyphs checked only with the bundled font; stray modifier flags (caps lock and device-dependent bits) stop the build by design; key names assumed to follow the reference driver.
- **From 05-06:** one `preflight.sh --mode vm` run against the real data dir in that plan called the real `tart --version` and `tart list --format json` read-only; nothing was created or started.
- **From this plan:** the allowed-tools rules that constrain argument order use a `*` in the middle of the rule. The routing test models Claude Code's matcher (`*` any text); it was not exercised against a live permission prompt.

## Accomplishments

- **Task 1 (tracer), `8713807`:**
  - SKILL.md: description names VM recording (partly manual) and drops the "Not yet" sentence; "What this version does" gains the VM path and the honest-scope paragraph; stage rows 2 (preflight `--mode vm`), 2b (golden: vm-golden.md, vm-grants.md, `vm/spec.json`), 5 (voice), 5b (record: vm-scenes.md, writes `vm/vm.json`, `vm/scene.sh`, `vm/takes/`, `vm/takes.jsonl`, `vm/footage.mp4`, `vm/footage.json`), 5c (timing: vm-post.md, `vm/anchors.json`, `vm_compose.py align`, then `timing.py vtt` and `lanes`), 6 (`vm_compose.py compose` per shape), 7 (review.md VM section first); a `record` stage record, and the timing and compose rows that say they depend on `vm/footage.json` and `vm/anchors.json`; eight VM rules (partly manual, never touch a VM the skill did not create, background runs, hands off, grants are the user's, third take is the user's decision, take count and clone removal reporting, demo data only, user text only in files).
  - allowed-tools gains 11 rules: `doctor.sh *`; `golden.sh --data * --skill * plan --spec *` and `status --name *`; `hold.sh --data * --run * windows`; `vm_grants.py status *`; `vm_takes.py frames`, `verdict`, `report` and `accepted`; `vm_footage.py *`; `vm_compose.py *`.
  - planning.md: the Visual mode row offers a recorded VM session of a macOS app (app name and published signed release; web-in-VM and Linux are not in this version) and the run.json notes no longer say vm renders as a mock-up. review.md: a section 0 for VM takes. compose.md: a VM mode section (generated scene files never hand-edited; change anchors.json and compose again; the intro stays hand-written). formats.md: the footage section states relayout is built, never a centre crop, native portrait not built. deliver.md: the VM report line.
  - `tests/test_skill_routing.py`: 12 tests (stdlib).
- **Task 2, `b177671`:** README (0.5.0 status, what it adds, partly manual and per app with the first-build estimate, one human stop, monthly re-confirmation, stand-in tests, requirements Tart 2.41 or newer, Xcode or Command Line Tools, about 60 GB free, macOS 15 or newer on Apple silicon, the guest-version caveat, not in this version: web-in-VM and Linux; no local paths); CREDITS (Tart FSL-1.1-ALv2 installed by the user, not bundled, never upgraded; cirruslabs vanilla images downloaded by Tart, terms not verified, pointer to macos-image-templates; RecordWindow and demo-input are brag-plus's own code built on the user's Mac; the VM approach is adapted from the author's own earlier projects); plugin.json and marketplace.json at 0.5.0 with updated descriptions and the "later version" sentence naming web-in-VM and Linux only; gotchas 31 to 34 (hands off and the current Space, background sessions, never boot the golden for a take, read `take.json`).

## Allowed-tools decision on hold.sh (changes the plan's truth)

The dispatch required reading `hold.sh` before pre-approving. Findings:

| Subcommand | What it does | Pre-approved? |
|---|---|---|
| `windows` | refreshes the heartbeat in the run folder, then lists the guest's on-screen windows through the plugin's own fixed guest script; reads only, sends no input, runs no scene code | yes |
| `di ARGS...` | `guest "$CLONE" ./demo/demo-input "$@"`: one demo-input step (move, click, drag, key, type) in the guest, so it drives the guest | no |
| `snapshot ABS.png` | drives the recorder (RecordWindow) and writes a file at a caller-chosen path | no |
| `stop` | writes `hold.stop`, after which the hold's cleanup stops and deletes the clone: not read-only | no |

The plan's truth said `hold.sh windows, di and stop` are pre-approved; the plan file, the test (`FORBIDDEN` has `hold.sh di`, `snapshot` and `stop`; `APPROVED` has only `windows`; a rule must end in ` windows`) and SKILL.md now say `windows` only. `session.sh` is not pre-approved anywhere (a scene is Claude-authored bash run on this Mac as the user).

## Verification

- `venv/bin/python -I -m unittest discover -s tests -p test_skill_routing.py`: 12 tests OK. Mutation checks (SKILL.md restored after each): widening the `hold.sh` rule to `hold.sh *`, widening the `golden.sh` plan rule to `golden.sh *`, and widening `vm_takes.py report *` to `vm_takes.py *` each fail the test (2, 2 and 1 failures).
- Acceptance greps: `Not yet: VM-recording` 0, `vm-scenes.md` 2, `vm_compose.py` 5, `partly manual` 3 in SKILL.md; the guard grep for a pre-approved `session.sh`, `golden.sh run`, `build-helpers.sh`, `tartw.sh` or `vm_takes.py new|extend` is 0; `not available yet` in planning.md 0; `"version": "0.5.0"` in plugin.json 1; `0.5.0` in README present; `partly manual` in README present; `Tart` in CREDITS present; `Space` in gotchas.md 2.
- `claude plugin validate . --strict`: passed. `bash scripts/leak-scan.sh`: `leak-scan: clean`. `bash scripts/clean-install-test.sh --live`: `clean-install: OK`, `live: OK`.
- Regression harnesses: `fixture-pipeline: OK`; `shots-pipeline: OK` (no `--mac`); `vm-pipeline: OK` (offline); `vm-pipeline --session`: see Deviations (flaky on take length: OK on 401 and 402 frames, fails on 400 frames, a pre-existing encode quirk).
- ruff (E,F,W,I,B,UP,ANN), `ruff format --check`, `mypy --strict` (66 files), shellcheck on `hf.sh` and `fixture-pipeline-test.sh`: clean. Full `unittest discover -s tests`: 899 tests OK (887 plus the 12 here, about 295 s).
- The tracer feedback gate (interactive, automated-only verify) ran the Task 1 verify end to end after the slice and before Task 2: routing test, validate and leak scan passed; the `--session` leg is the one that hit the encode quirk (below), not a routing failure.

## Task Commits

1. **Task 1 (tracer): routing, scoped allowed-tools, routing test** - `8713807` (feat)
2. **Task 2: release docs, 0.5.0, credits, gotchas** - `b177671` (docs)

## Deviations from Plan

### Plan points handled differently

- **`hold.sh di` and `stop` are not pre-approved** (owner dispatch instruction; see the table above). The plan file's truth was updated to match, and the routing test proves it.
- **Argument-order rules for the bash scripts:** the plan's example `golden.sh status *` cannot match the real call form, because `golden.sh` and `hold.sh` take `--data` and `--skill` (or `--run`) before the sub-command. The rules therefore carry a middle wildcard and name the sub-command and its first flag (`plan --spec *`, `status --name *`, `... windows`).
- **Allowed-tools count:** the plan said "one bare rule per pre-approved command in both forms"; the VM Python scripts only run after the venv exists, so they have the venv form only (the `python3` form is for the pre-venv scripts, as before).
- **PLAN.md was edited** in two truths (the pre-approval list and the OD-1 residual wording) (the dispatch asked for the residual wording and the truth to be updated).

### Pre-existing issue found, not fixed (scope boundary)

**[Out of scope] `vm-pipeline-test.sh --session` is flaky on the take length because of an encode duration gate.**
- **Found during:** the Task 1 tracer gate (two runs in a row failed, then two later runs passed).
- **Issue:** `encode.py` ends with `encode: duration 15.900 s, expected 15.833 s`. Measured: ffmpeg 9.1's `loudnorm` pads the audio to the next 100 ms boundary (master video 475 frames, 15.8333 s; audio 15.9 s after `loudnorm`, 15.8333 s without it), and the gate allows one frame. The stub session's footage is 400 to 402 frames depending on the real clock; 400 frames (video 475 frames) fails, 401 and 402 pass. 05-07 saw 402.
- **Why not fixed:** it is in shared Phase 2 code, not caused by this plan (`git diff 7c7ff77 -- skills/brag-plus/scripts scripts` is empty). Logged in `.planning/phases/05-tart-vm-recording/deferred-items.md` with a suggested fix (trim the audio to the master's duration after `loudnorm`, with a unit test). A real run whose length lands on such a value would be expected to stop at the encode gate with the numbers printed; not reproduced outside the harness.
- **Evidence:** failed twice (400 frames), then passed twice (401 and 402 frames); the offline VM harness, the fixture harness and the shots harness pass every time. The last `--session` run ended `vm-pipeline: OK`.

## Known Stubs

None. No placeholder, empty value or mock data was added to shipped code.

## Threat Flags

None beyond the plan's register. T-05-31 mitigated (11 pre-approved rules, all read-only or run-folder-only; 37 sample commands that must ask are proven not to match any rule; no rule contains `session.sh`, `install.sh`, `build-helpers.sh`, `tartw.sh`, `vm_release.py` or `capture_mac.py`). T-05-32 mitigated (SKILL.md rule and deliver.md quote `vm_takes.py report` and require `clone-deleted=yes` in every take's `session.txt` before saying clones were removed). T-05-33 mitigated (leak scan clean; README, CREDITS and SKILL.md carry no local paths). T-05-34 mitigated (partly-manual wording in SKILL.md, README, the four VM references and deliver.md; stand-in testing disclosed in README).

## Owner check (pending)

Not answered and not self-approved here. The orchestrator presents these to the owner; the owner's answers go into this section afterwards. The five parts, verbatim:

Owner end-of-phase check (reading and accepting the flow; per OD-1 there is no VM recording to watch):
1. Flow: read SKILL.md's VM rows and the four references (vm-grants.md, vm-golden.md, vm-scenes.md, vm-post.md). Expected: the steps match how you built the Reference B videos, the one human stop per golden and the monthly re-confirmation are stated honestly, and nothing claims VM mode is fully automated.
2. Permissions: read the allowed-tools list. Expected: you are asked before any VM is created or booted, any take is recorded, the signing identity is created, the helpers are built, anything is downloaded or installed, and before a fourth take.
3. Safety: read the wrapper's refusal list in tartw.sh and the RULE 0 stops in session.sh. Expected: your existing VMs and the shared image cache can never be touched.
4. Residual: read the OD-1 residual list in this SUMMARY (what was proven only with stand-ins). Expected: you accept it, or name anything you want run live before Phase 6.
5. README: read the 0.5.0 Status and Requirements. Expected: honest and clear for a new user.

Notes for the owner on part 2: `hold.sh windows` is pre-approved on purpose (read-only); `hold.sh di`, `snapshot` and `stop` ask. Note for part 4: the owner-present live smoke test after this plan will exercise most of the residual list.

Owner's answers: pending.

## Self-Check: PASSED

- Files present: `tests/test_skill_routing.py`, `skills/brag-plus/SKILL.md` and the six reference files, `README.md`, `CREDITS.md`, both plugin JSON files, `deferred-items.md`.
- Commits `8713807` and `b177671` are ancestors of HEAD.
