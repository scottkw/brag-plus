---
phase: 05-tart-vm-recording
fixed_at: 2026-11-30T00:00:00Z
review_path: .planning/phases/05-tart-vm-recording/05-REVIEW.md
iteration: 1
findings_in_scope: 14
fixed: 14
skipped: 0
status: all_fixed
---

# Phase 5: Code Review Fix Report

**Fixed at:** 2026-11-30
**Source review:** `.planning/phases/05-tart-vm-recording/05-REVIEW.md`
**Iteration:** 1

**Summary:**
- Findings in scope: 14 (CR-01, CR-02, WR-01 to WR-12; fix_scope `critical_warning`, so IN-01 to IN-08 were not touched)
- Fixed: 14 (CR-01, CR-02, WR-01 to WR-12; WR-10 only in part, see its entry)
- Skipped: 0
- Extra items from the security auditor: 3 (all done, listed at the end)

Worked in the main checkout on `main` (no worktree, as instructed). One commit per finding, no `--no-verify`, nothing pushed, no `git stash`.
Owner decision OD-1 was honoured: the real `tart`, any VM command, `preflight.sh --mode vm`, real keychain or `security` writes, signing and grants were never run. Every test uses stubs. No existing VM was touched.

## Fixed Issues

### CR-01: Middle-wildcard `golden.sh` / `hold.sh` rules pre-approve `run` and guest input

**Files modified:** `skills/brag-plus/SKILL.md`, `skills/brag-plus/scripts/vm/golden.sh`, `skills/brag-plus/scripts/vm/hold.sh`, `skills/brag-plus/references/vm-golden.md`, `skills/brag-plus/references/vm-scenes.md`, `tests/test_skill_routing.py`, `tests/test_vm_golden.py`, `tests/test_vm_session.py`
**Commit:** db3f68b
**Applied fix:** The three rules are now `golden.sh plan --data ${CLAUDE_PLUGIN_DATA} --skill ${CLAUDE_SKILL_DIR} --spec *`, `golden.sh status ... --name *` and `hold.sh windows --data ${CLAUDE_PLUGIN_DATA} --run *`: sub-command first, the two resolved values literal, one trailing `*`. Both scripts accept the sub-command first (and still after the options, so the other callers and tests are unchanged). `golden.sh plan` now refuses `--confirm-sha256` and `--mark`; `hold.sh windows` refuses extra arguments. The reference docs name the exact pre-approved forms. FORBIDDEN gained the smuggled shapes from the review (`run --spec "/r/a plan --spec b.json"`, `di ... type "plan --spec x"`, `hold.sh di type windows`), the auditor's `hold.sh di type --enter windows`, the old option-first order, and sub-command-first forms with a different sub-command. A new test asserts that no rule has a `*` followed by more text, and a test per script checks that smuggled trailing arguments exit 2.
**Deviation from the review:** whitespace is not rejected in `--spec` and `--run` values. With the sub-command first and the scripts parsing everything after it, a value cannot select another sub-command, and rejecting spaces would break VM mode for a project folder with a space in its path. `--name` is already regex-checked.
**Status:** fixed (security rule change; the matcher-level proof is in `test_skill_routing.py`)

### CR-02: encode duration gate fails for about one frame count in three

**Files modified:** `skills/brag-plus/scripts/encode.py`, `tests/test_encode.py`
**Commit:** 568e788
**Applied fix:** `second_pass` takes the master duration, appends `atrim=end=D` after `loudnorm` and passes `-t D`. `verify()` now also checks the video stream's own duration against the expected one and the audio-minus-video skew (both within 1/30 s). New tests encode 475-frame and 400-frame masters (they failed on the old code with `duration 15.900 s, expected 15.833 s`; confirmed before the fix) and exercise the two new verify checks, including an audio track padded by 0.5 s.
**Flake check, run on the fixed code:** `bash scripts/vm-pipeline-test.sh --session` passed 3 of 3 times (`take 1: pass`, `vm-pipeline: OK`), and `bash scripts/fixture-pipeline-test.sh` passed once (`fixture-pipeline: OK`). They were repeated on the final commit (see the gate table): 3 of 3 and 1 of 1 again.
**Status:** fixed

### WR-01: `tartw.sh` control-character filter lets a newline through

**Files modified:** `skills/brag-plus/scripts/vm/tartw.sh`, `skills/brag-plus/scripts/vm/check-guards.sh`
**Commit:** 2789712
**Applied fix:** The command-substitution check is replaced by a `case` pattern `*[!\ -~]*` run under `LC_ALL=C`. check-guards section f has newline (middle and trailing, in `get`, `list` and a clone target) and tab cases; they fail on the old script (confirmed).
**Status:** fixed

### WR-02: `run`/`set`/`ip`/`stop` accept a pending registry entry and any extra flag

**Files modified:** `skills/brag-plus/scripts/vm/tartw.sh`, `skills/brag-plus/scripts/vm/check-guards.sh`
**Commits:** a8e7533, bb7d8d9 (neutral path in a test case so `leak-scan` stays clean)
**Applied fix:** `run`, `set` and `ip` need registry status `ok` (`stop` and `delete` still accept pending). The arguments after the name go through an allowlist: `run --no-audio --no-clipboard`, `set --display WxH[pt|px] --no-display-refit`, `stop --timeout N`, `ip --wait N`, with the values checked. `--dir`, `--net-bridged`, `--disk` and a second VM name are refused. check-guards section i2 covers them and the flags the skill really uses.
**Status:** fixed

### WR-03: SSH and SCP honour the user's `~/.ssh/config`

**Files modified:** `skills/brag-plus/scripts/vm/lib.sh`, `skills/brag-plus/scripts/vm/golden.sh`, `tests/test_vm_guards.py`, `tests/vm_session_stubs.py`
**Commits:** d63b6c3, 65d2ff0 (test stub follow-up)
**Applied fix:** `SSH_HARDEN` (`-F /dev/null`, no agent/X11 forwarding, `ClearAllForwardings`, no ControlMaster/ControlPath, `ProxyCommand=none`, `ProxyJump=none`, `PermitLocalCommand=no`) leads `GOPTS` (so ssh and scp) and both direct `ssh` calls in `golden.sh` (password bootstrap and the lock-down probe). Tests check the effective values with `ssh -G` (no connection is made) and that every `ssh`/`scp` call in the VM scripts carries the hardened options. Note: OpenSSH reads the config of the passwd home, not `$HOME`, so a hostile config in a temp HOME cannot be simulated; the test asserts the options instead.
**Slip, found and fixed:** after this change `test_vm_session` failed because its ssh stub parsed `-F` as the host. I only ran the golden tests before committing WR-03, so the follow-up commit 65d2ff0 teaches both stub parsers `-F FILE`.
**Status:** fixed

### WR-04: `ensure_up` takes over a "stale" lock without checking that its owner is dead

**Files modified:** `skills/brag-plus/scripts/vm/golden.sh`, `tests/test_vm_golden.py`
**Commit:** 6164854
**Applied fix:** `ensure_up` reads the lock's owner pid. A live owner other than this process is an exit 4 naming the pid, and the lock and VM are untouched; a non-numeric owner is the same stop. The one remaining automatic release (needed because a killed `golden.sh` leaves a dead-owner lock and `test_interrupted_run_resumes_at_identity_without_repeating` depends on resuming) now needs all of: lock purpose is this golden, owner pid dead, VM not running, and the runner pid from `up.pid` gone. The test holds the lock with a live `sleep` process (fails on the old code; confirmed).
**Status:** fixed: requires human verification (lock-liveness logic; the dead-owner release is kept on purpose and is the only automatic one)

### WR-05: `step_clone` deletes an interrupted clone automatically

**Files modified:** `skills/brag-plus/scripts/vm/golden.sh`, `tests/test_vm_golden.py`
**Commit:** 01cf282
**Applied fix:** A registry entry that is pending, or whose VM is missing, now stops with exit 5 (RULE 0) and prints the entry, whether the VM exists, and the `tartw.sh delete` command the user can run once they have checked no `golden.sh` is running. Nothing is deleted. The test covers the entry with and without a VM and fails on the old code (confirmed). Consequence: a failed `tart clone` now needs one manual delete before the next run (the old code self-healed).
**Status:** fixed: requires human verification (behaviour change from self-healing to stop-and-report)

### WR-06: `vm_takes.py verdict` ignores the golden's config-hash check

**Files modified:** `skills/brag-plus/scripts/vm_takes.py`, `tests/test_vm_takes.py`, `tests/vm_fixture.py`
**Commit:** 43912da
**Applied fix:** `cmd_verdict` requires both `golden-sha-before` and `golden-sha-after`, non-empty and equal, else records `aborted` with "the golden's config changed during the take". The session fixture writes the pair; the test covers a changed, a half-missing and an empty pair.
**Status:** fixed

### WR-07: The sync-gate tolerance is chosen in the Claude-written `vm.json`

**Files modified:** `skills/brag-plus/scripts/vm_footage.py`, `skills/brag-plus/references/vm-scenes.md`, `scripts/vm-pipeline-test.sh`, `tests/test_vm_footage.py`, `tests/test_stages.py`, `tests/vm_fixture.py`, `tests/vm_session_stubs.py`
**Commit:** 08ab0b2
**Applied fix:** `MAX_ANCHOR_GAP = 0.3` is a constant. `vm.json` anchors carry only `event` and `n`, and a `max_gap` key is refused (exit 2) so a failed gate cannot be re-run wider. `footage.json` still records the value used. The fixtures, the pipeline script and the reference doc drop `max_gap`. The test fails the gate at a 0.5 s gap, then shows that adding `max_gap: 1.0` is refused and writes no footage.
**Status:** fixed

### WR-08: `doctor.sh` reports "awake and unlocked" when the session state is unknown

**Files modified:** `skills/brag-plus/scripts/vm/doctor.sh`, `tests/test_vm_guards.py`
**Commit:** 275a90f
**Applied fix:** Only `asleep == 0`, `locked == false` and `onConsole == true` pass; `null` (no session dictionary) blocks with `locked-or-lock-state-unknown` or `not-on-console-or-unknown`. The test feeds `null` for both and for `onConsole` alone.
**Status:** fixed

### WR-09: Keychain search-list assertion fails without restoring the list

**Files modified:** `skills/brag-plus/scripts/vm/build-helpers.sh`, `tests/test_vm_helpers.py`
**Commit:** e110c01
**Applied fix:** `snapshot_keychains` records the list as text and as an array and arms an EXIT trap; `assert_keychains` puts a changed list back with `security list-keychains -d user -s "${saved[@]}"` (no `eval`) and then fails, naming that it was restored. The trap does the same when a step dies between the snapshot and the assert. The p12 passphrase now reaches openssl through `-passout file:` in the 0700 temp folder. Stub tests: restore after a changed list, restore after a step dies, and no `pass:` on any logged openssl line (all three fail on the old script; confirmed).
**Not done, and why:** `security(1)` has no stdin or file form for `create-keychain -p`, `unlock-keychain -p`, `set-key-partition-list -k` and `import -P` (only a GUI prompt), so those passwords stay on the command line, as before. They are random values for a keychain that only signs the recorder, and its password sits in a 0600 file readable by the same user; the header comment says so. "Run the identity step once live and record what `create-keychain` does to the search list" is still open: OD-1 forbids it. Everything here is stub-tested only.
**Status:** fixed: requires human verification (never exercised against the real `security`)

### WR-10: Claude-authored `scene.sh` runs unsandboxed on the host and is never shown at approval

**Files modified:** `skills/brag-plus/scripts/vm/session.sh`, `skills/brag-plus/references/vm-scenes.md`, `tests/test_vm_session.py`
**Commit:** 59239e9
**Applied fix (the review's stated minimum only):** `session.sh` prints the scene's sha256 and line count before anything starts and writes `scene-sha256=` and `scene-lines=` to `session.txt`. `vm-scenes.md` now requires printing the whole scene in the message before the take is run, so the approval prompt arrives with the text above it. The test compares both values with the file.
**Not done, deliberately:** no scene lint and no sandbox. The exemplar scenes use `$(...)`, pipes and `read`, so a line-level check either rejects them or is bypassable (`command rm`, `"r""m"`, quote tricks), and a bash linter that is not a parser gives false comfort. The honest alternative is a declarative JSON step format interpreted by a script; that is a design change, not a fix, and is left to the owner. The script carries a `shortcut:` comment. No pin of the hash on the command line either: it would add a `shasum` prompt per take and the user cannot check a hash by eye.
**Status:** partially fixed (visibility only; the scene still runs unsandboxed)

### WR-11: `vm_state` fails open on any tart error

**Files modified:** `skills/brag-plus/scripts/vm/lib.sh`, `skills/brag-plus/scripts/vm/hold.sh`, `skills/brag-plus/scripts/vm/session.sh`, `skills/brag-plus/scripts/vm/golden.sh`, `tests/test_vm_guards.py`
**Commit:** 3be650c
**Applied fix:** `vm_state` first reads the local VM list (fail-closed), prints `missing` for a clean not-found, and returns non-zero with nothing printed on any tart or jq error. Callers changed: `session.sh` stops (exit 1) when it cannot read the golden's state and treats anything but `missing` as "already exists" for the run clone; `golden.sh` dies on an unreadable state in `ensure_up`, `step_display` and `step_finish`, and `status` prints "unknown (tart could not be read)" and still exits 0; `hold.sh stop` confirms the deletion through `vm_local_names`. Tests: present, missing, and tart `list` or `get` failing.
**Status:** fixed: requires human verification (changes the return contract of a shared helper; callers audited by grep and exercised by the session and golden suites)

### WR-12: `gate()` accepts a footage file with no `start_time`

**Files modified:** `skills/brag-plus/scripts/vm_footage.py`, `tests/test_vm_footage.py`
**Commit:** 748f178
**Applied fix:** The reviewer's fix, as written: a missing `start_time` is a problem. A mocked-probe test covers present-and-zero, absent and non-zero (the absent case fails on the old code).
**Status:** fixed

## Extra items from the security auditor

1. **`hold.sh ... di type --enter windows` (same shape as CR-01): done.** Covered by the CR-01 commit (db3f68b): sub-command first, `windows` refuses extra arguments, and the exact string is a FORBIDDEN routing-test case.
2. **`doctor.sh` ran `display.js` from the caller's `--skill`: done**, and widened. Commit cb022b8. `doctor.sh` resolves `display.js` from its own folder. `preflight.sh` is also pre-approved with free arguments and ran `windows.js`, `tartw.sh`, `build-helpers.sh`, `vm_grants.py`, `hf.sh` and `tools.json` from `--skill`; it now resolves all of them from its own location. `--skill` is shape-checked only. Tests point `--skill` at a folder of marker scripts and prove none runs (the doctor test also checks the single `osascript` call names the real `display.js`).
3. **T-05-22, drift between finish and a take: done.** Commit c54ba35. `session.sh` compares `sha_before` with `golden.json` `.config_sha256` and stops with exit 5 (RULE 0) before the lock or any clone, on a mismatch and also when finish never recorded one. The stub fixture records the hash; the new test covers a wrong and a null value.

## Verification gate

Gates ran in the main checkout (not a worktree), on the last commit.

Last commit: bb7d8d9. All of it passed on the final tree (the first full run failed `leak-scan` on a planted macOS home-folder path in a new check-guards case; fixed in bb7d8d9 and the whole gate was run again).

| Gate | Result |
|---|---|
| `ruff check --select E,F,W,I,B,UP,ANN --target-version py310 skills/brag-plus/scripts tests` | All checks passed |
| `ruff format --check skills/brag-plus/scripts tests` | 71 files already formatted |
| `mypy --strict skills/brag-plus/scripts/*.py tests/*.py` | no issues in 66 source files |
| `python -I -m unittest discover -s tests` | Ran 919 tests, OK (exit 0) |
| `bash skills/brag-plus/scripts/vm/check-guards.sh` | check-guards: OK |
| `bash scripts/leak-scan.sh` | leak-scan: clean |
| `bash scripts/vm-pipeline-test.sh` | vm-pipeline: OK |
| `claude plugin validate . --strict` | Validation passed |
| Flake check, final commit: `bash scripts/vm-pipeline-test.sh --session` x3 | 3 of 3 passed (`vm-pipeline: OK`) |
| Flake check, final commit: `bash scripts/fixture-pipeline-test.sh` | fixture-pipeline: OK |

Regression tests that were confirmed to fail on the pre-fix code before the fix went in: CR-02 (475 frames), WR-01, WR-04, WR-05, WR-09 (three), WR-12, and the doctor/preflight `--skill` tests. CR-01's routing cases were checked by reasoning and by the reviewer's own matcher run; the golden/hold script tests for it fail on the old option-first parser.

## Skipped Issues

None.

## Not addressed (outside `critical_warning`)

IN-01 to IN-08 remain in `05-REVIEW.md` untouched.

---

_Fixed: 2026-11-30_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 1_
