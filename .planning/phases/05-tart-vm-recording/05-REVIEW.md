---
phase: 05-tart-vm-recording
reviewed: 2026-11-30T00:00:00Z
depth: standard
files_reviewed: 59
files_reviewed_list:
  - .claude-plugin/marketplace.json
  - .claude-plugin/plugin.json
  - CREDITS.md
  - README.md
  - scripts/vm-pipeline-test.sh
  - skills/brag-plus/SKILL.md
  - skills/brag-plus/assets/composition/scene-footage.skeleton.html
  - skills/brag-plus/assets/cursor.svg
  - skills/brag-plus/assets/tools.json
  - skills/brag-plus/references/compose.md
  - skills/brag-plus/references/deliver.md
  - skills/brag-plus/references/formats.md
  - skills/brag-plus/references/gotchas.md
  - skills/brag-plus/references/planning.md
  - skills/brag-plus/references/review.md
  - skills/brag-plus/references/setup.md
  - skills/brag-plus/references/vm-golden.md
  - skills/brag-plus/references/vm-grants.md
  - skills/brag-plus/references/vm-post.md
  - skills/brag-plus/references/vm-scenes.md
  - skills/brag-plus/scripts/display.js
  - skills/brag-plus/scripts/install.sh
  - skills/brag-plus/scripts/manifest.py
  - skills/brag-plus/scripts/preflight.sh
  - skills/brag-plus/scripts/stages.py
  - skills/brag-plus/scripts/vm/build-helpers.sh
  - skills/brag-plus/scripts/vm/check-guards.sh
  - skills/brag-plus/scripts/vm/doctor.sh
  - skills/brag-plus/scripts/vm/golden.sh
  - skills/brag-plus/scripts/vm/hold.sh
  - skills/brag-plus/scripts/vm/lib.sh
  - skills/brag-plus/scripts/vm/scene-lib.sh
  - skills/brag-plus/scripts/vm/session.sh
  - skills/brag-plus/scripts/vm/tartw.sh
  - skills/brag-plus/scripts/vm_compose.py
  - skills/brag-plus/scripts/vm_footage.py
  - skills/brag-plus/scripts/vm_grants.py
  - skills/brag-plus/scripts/vm_release.py
  - skills/brag-plus/scripts/vm_takes.py
  - skills/brag-plus/vm/scenes/finder.sh
  - skills/brag-plus/vm/scenes/textedit.sh
  - skills/brag-plus/vm/swift/demo-input.swift
  - skills/brag-plus/vm/swift/record-window.swift
  - tests/footage_fixture.py
  - tests/test_manifest.py
  - tests/test_setup_scripts.py
  - tests/test_skill_routing.py
  - tests/test_stages.py
  - tests/test_vm_compose.py
  - tests/test_vm_footage.py
  - tests/test_vm_golden.py
  - tests/test_vm_grants.py
  - tests/test_vm_guards.py
  - tests/test_vm_helpers.py
  - tests/test_vm_release.py
  - tests/test_vm_session.py
  - tests/test_vm_takes.py
  - tests/vm_fixture.py
  - tests/vm_session_stubs.py
findings:
  critical: 2
  warning: 12
  info: 8
  total: 22
  necessity: 0
status: issues_found
---

# Phase 5: Code Review Report

**Reviewed:** 2026-11-30
**Depth:** standard
**Files Reviewed:** 59 (production scripts, Swift sources, SKILL.md frontmatter and installers read in full or in the changed regions; tests, references and fixtures read selectively, as secondary)
**Status:** issues_found

## Summary

The VM safety layer is, on the whole, well built. I found no path by which `tartw.sh` starts, stops, deletes or modifies a VM that brag-plus did not register. Every forwarded call carries `TART_NO_AUTO_PRUNE=1`. The registry and clone checks are case-insensitive and also check the real folder, so APFS case and Unicode folding cannot alias another VM. `session.sh` cleanup runs in the right order and ignores a second signal. Leftover locks and run clones stop the run and are never auto-cleaned in `session.sh`. The sync gate is fail-closed on every path I traced. `demo-input` refuses to post anywhere but a brag-plus guest, and it does so before any event exists. No `shell=True`, `eval` on external data or non-atomic write of a gating file turned up in the Python.

Two things must be fixed before shipping. First, the two middle-wildcard `allowed-tools` rules for `golden.sh` and `hold.sh` are over-broad: `golden.sh run` can be pre-approved by a crafted path. Second, the known encode duration flake fails roughly one length in three, not occasionally. Both are findings below. The warnings are mostly fail-open edges (a newline slipping past the control-character filter, `vm_state` returning empty on any tart error, a doctor display check that passes on "unknown") and two places that clean up a lock or a clone on their own where the stated rule is stop-and-report.

Necessity: the rubric was read, and no necessity finding was raised (nothing runs that provably defends against nothing).

Structural findings (fallow) were not supplied for this review.

## Critical Issues

### CR-01: Middle-wildcard `golden.sh` / `hold.sh` rules pre-approve `run` and guest input

**File:** `skills/brag-plus/SKILL.md:39-41`
**Issue:** The rules are `golden.sh --data * --skill * plan --spec *`, `golden.sh --data * --skill * status --name *` and `hold.sh --data * --run * windows`. A `*` matches any text including spaces and quotes, so the sub-command word is only required to appear somewhere later in the string. I ran the repo's own matcher (`tests/test_skill_routing.py::rule_matches`, which mirrors Claude Code's). Each command below is pre-approved:

- `golden.sh --data "/d" --skill "/s" run --spec "/r/a plan --spec b.json"` matches the `plan --spec *` rule. The script receives `SPEC="/r/a plan --spec b.json"`, and Claude can create a file with that name with the Write tool. `golden.sh run` pulls a 30-35 GB image, clones, boots the golden and installs a downloaded app. That is exactly what `FORBIDDEN` and the standing invariant say must ask the user.
- `golden.sh --data "/d" --skill "/s" di --name brag-plus-golden-x-27 type "plan --spec x"` matches the same rule. It sends typed input to the golden's guest. `di` needs the golden to be up, but "up" was approved for booting, not for input.
- `hold.sh --data /d --run /r di type windows` matches, because the rule only requires the command to end in `windows`. It sends guest input.

Script-side argument parsing rejects most other smuggled shapes (for example `remove --name x status --name y` fails the name regex). That is luck, not a gate. `tests/test_skill_routing.py` never tries a smuggled form, and `test_golden_and_hold_rules_name_their_sub_command` bakes the weak shape into the test.

**Fix:** Take the wildcards out of the middle. `${CLAUDE_PLUGIN_DATA}` and `${CLAUDE_SKILL_DIR}` are substituted in the frontmatter, so the rule can name them literally. Move the sub-command to the front of the argument list and keep a single trailing `*`. Both scripts then validate everything after it.

```yaml
  - Bash(bash ${CLAUDE_SKILL_DIR}/scripts/vm/golden.sh plan --data ${CLAUDE_PLUGIN_DATA} --skill ${CLAUDE_SKILL_DIR} --spec *)
  - Bash(bash ${CLAUDE_SKILL_DIR}/scripts/vm/golden.sh status --data ${CLAUDE_PLUGIN_DATA} --skill ${CLAUDE_SKILL_DIR} --name *)
  - Bash(bash ${CLAUDE_SKILL_DIR}/scripts/vm/hold.sh windows --data ${CLAUDE_PLUGIN_DATA} --run *)
```

Accept the sub-command first in `golden.sh` and `hold.sh`, and update the reference docs. Reject whitespace in `--spec`, `--name` and `--run` values in the scripts. Add the three smuggled commands above to `FORBIDDEN` in `test_skill_routing.py`, and add a test that no rule has a `*` that is followed by more literal text.

### CR-02: encode duration gate fails for about one frame count in three (deferred-items.md)

**File:** `skills/brag-plus/scripts/encode.py:248` (gate) and `:293-352` (`second_pass`, `-af loudnorm`)
**Issue:** `loudnorm` pads the audio out to the next 100 ms boundary. `verify()` compares the container duration (the longer stream) with the master's duration and fails when the difference exceeds 1/30 s. A master of N frames at 30 fps lasts N/30 s.

- N mod 3 = 0: the length is a 100 ms multiple, so there is no padding and it passes.
- N mod 3 = 1: the audio is padded by 66.7 ms, which is over 33.3 ms, so it **fails**.
- N mod 3 = 2: the padding is exactly 33.3 ms, so the result sits on the `>` threshold and depends on float rounding.

This matches the logged runs: 475 and 400 frames fail, 401 and 402 pass. So roughly 1 run in 3 (any mode whose master length is N ≡ 1 mod 3 frames, and most obviously VM mode, where footage length varies with the real clock) would stop at the encode gate. The deferred note says "not reproduced outside the harness". The arithmetic says it is reproducible for any N ≡ 1 mod 3, and VM runs are the likeliest to hit it because their length is not fixed by narration. It is an honest stop, not a bad delivery, but a real user would see "duration 15.900 s, expected 15.833 s" on a perfectly good run.

**Fix:** Trim the encoded audio to the master's length in `second_pass`, and add a regression test. Pass the master duration (already returned by `check_master`) into `second_pass`:

```python
def second_pass(master, out, m, target, tp, duration: float) -> None:
    ...
    run(
        [
            *FFMPEG,
            ...,
            "-af",
            f"{loudnorm},atrim=end={duration:.6f}",
            "-c:a",
            "aac",
            ...,
            "-t",
            f"{duration:.6f}",
            ...,
            str(out),
        ]
    )
```

(`-t` alone is enough; `atrim` is belt and braces.) AAC priming adds at most about 21 ms, which is under the 33 ms tolerance. Add a case to `tests/test_encode.py` for a 475-frame and a 400-frame master, so a length that is one frame past a 100 ms multiple is covered. As a second line of defence, have `verify()` compare the video stream's duration and check the audio-minus-video skew separately.

## Warnings

### WR-01: `tartw.sh` control-character filter lets a newline through

**File:** `skills/brag-plus/scripts/vm/tartw.sh:41`
**Issue:** `$(printf '%s' "$a" | LC_ALL=C tr -d ' -~')` deletes printable ASCII and expects the remainder to be empty. Command substitution strips trailing newlines, so an argument whose only non-printable character is a newline produces an empty string and passes. I confirmed it with a stub `tart`: `tartw.sh --data D get $'x\ny'` and `list $'--format\n'` are forwarded unchanged. A newline cannot alias another VM, so I found no escalation. The stated guarantee ("any non-printable-ASCII argument is refused") is false, though, and the check-guards suite does not cover it.
**Fix:** Test the argument with a pattern instead of a substitution:
```bash
LC_ALL=C
case "$a" in *[!\ -~]*) refuse "non-ASCII or control character in an argument" ;; esac
```
Add `$'name\n'` and `$'a\nb'` cases to `check-guards.sh` section c or f.

### WR-02: `run`/`set`/`ip`/`stop` accept a pending registry entry and any extra flag

**File:** `skills/brag-plus/scripts/vm/tartw.sh:60-63, 106-108`
**Issue:** `need_owned` only calls `registry_has`, which is true for `status: pending` (a failed or interrupted clone). `check-guards` case j asserts "pending counts as owned" for `delete`, which is right. For `run` and `set` it is not: if the pending clone failed and the name is later taken by another VM, `tart run`/`tart set` would operate on a VM brag-plus did not create. Everything after the name is forwarded untouched. `tart run NAME --dir name:<host-folder>` shares a host folder into the guest (the guest runs a third-party app), and `--net-bridged`, `--root-disk-opts` and `--disk` change isolation. Only `--vnc*`, `--no-graphics` and `--stacked` are refused.
**Fix:** Require `registry_status = ok` for `run`, `set` and `ip` (keep pending allowed for `stop` and `delete`). Allowlist the flags the skill actually uses and refuse the rest:
```bash
run)  allowed='--no-audio --no-clipboard' ;;
set)  allowed='--display --no-display-refit' ;;   # values validated separately
stop) allowed='--timeout' ;;  ip) allowed='--wait' ;;
```

### WR-03: SSH and SCP honour the user's `~/.ssh/config` (agent forwarding into a third-party-app VM)

**File:** `skills/brag-plus/scripts/vm/lib.sh:192-194`; `skills/brag-plus/scripts/vm/golden.sh` (`guest_pw_sh`, `step_ssh_identity` lockdown probe)
**Issue:** `GOPTS` pins the key, the host key and password auth but does not pass `-F /dev/null`. A `Host *` block with `ForwardAgent yes`, `ControlMaster auto`, `ProxyCommand`, `SendEnv` or `LocalCommand` therefore applies to every guest connection. The guest runs a downloaded app and arbitrary scenes, so forwarding the user's agent into it is a real exposure. The same applies to `scp`.
**Fix:** Add `-F /dev/null -o ForwardAgent=no -o ForwardX11=no -o ClearAllForwardings=yes -o ControlMaster=no -o ControlPath=none -o ProxyCommand=none -o ProxyJump=none` to `GOPTS`, to the `guest_pw_sh` ssh call and to the lockdown probe. Add a test with a hostile config in a temp HOME.

### WR-04: `ensure_up` takes over a "stale" lock without checking that its owner is dead

**File:** `skills/brag-plus/scripts/vm/golden.sh:526-533`
**Issue:** When the lock's purpose is `golden-$NAME` and the VM is not running, the script calls `adopt_lock`, which overwrites the owner pid, then releases the lock and deletes `up.pid`. It never checks `kill -0` on the recorded owner. A second `golden.sh up/run` in the window after `vm_lock_acquire` and before the VM reaches `running` (the run takes up to 180 s to get an IP) would be seen as "stopped, stale" and would steal the lock from a live process. The rule for leftovers is stop-and-report. `session.sh` and `doctor.sh` follow it; this path auto-cleans.
**Fix:** Read the owner pid from the lock. If it is alive, exit 4 with "another golden.sh (pid N) is starting this VM". If it is dead and the VM is stopped, still stop and report ("a killed golden.sh left the lock; remove `$LOCK_DIR` yourself") to match the other scripts, or make the auto-release an explicit documented exception tied to the pid being dead.

### WR-05: `step_clone` deletes an interrupted clone automatically

**File:** `skills/brag-plus/scripts/vm/golden.sh:563-575`
**Issue:** If the registry entry exists and is not `ok`, the script runs `tw delete "$NAME"` and starts over. The delete is registry-guarded, so only brag-plus's own entries are at risk. But `pending` is also what a clone that is still in progress in a second `golden.sh run` looks like, and it is the one state where the stated policy (stop and report, never auto-clean) is skipped. There is no lock around the clone step.
**Fix:** Take the vm lock around the clone step, and refuse to delete a pending entry unless the lock is free. Alternatively, stop with a message that names the pending VM and gives the delete command.

### WR-06: `vm_takes.py verdict` ignores the golden's config-hash check

**File:** `skills/brag-plus/scripts/vm_takes.py:553-568`; written by `skills/brag-plus/scripts/vm/session.sh:188-193`
**Issue:** `session.txt` records `golden-sha-before` and `golden-sha-after`, and `session.sh` exits 5 with "RULE 0: the golden's config sha256 changed" when they differ. But `scene-exit` still reads 0 (`scene_rc` was set to 0), and `cmd_verdict` only reads `scene-exit` and `clone-deleted`. A take recorded while the golden changed would be recorded as `pass` if the caller does not honour exit 5, and it then flows to `vm_footage.py normalize`. `clone-deleted=no` is gated; the sha pair is not.
**Fix:** In `cmd_verdict`, require both keys, require them to be equal and non-empty, and record `aborted` with "the golden changed during the take" otherwise:
```python
before, after = session.get("golden-sha-before"), session.get("golden-sha-after")
if not before or before != after:
    return record_final(
        run, number, "aborted", "the golden's config changed during the take"
    )
```

### WR-07: The sync-gate tolerance is chosen in the Claude-written `vm.json`

**File:** `skills/brag-plus/scripts/vm_footage.py:138-157` (also `:46`, `:217-224`)
**Issue:** The gate is "never widened", but `max_gap` is read from `RUN/vm/vm.json`, which Claude writes, and is only capped at 1.0 s (the documented example uses 0.3). After a gate failure, nothing stops Claude from raising `max_gap` to 1.0 and re-running `normalize` (a pre-approved command). The failure message says "investigate", not "change the file". `footage.json` records the value used, but nothing compares it with an earlier attempt.
**Fix:** Make the tolerance a constant (`MAX_ANCHOR_GAP = 0.3`) and drop it from `vm.json`. If a per-scene value is genuinely needed, record the first value in the ledger and refuse any later value that is larger.

### WR-08: `doctor.sh` reports "awake and unlocked" when the session state is unknown

**File:** `skills/brag-plus/scripts/vm/doctor.sh:163-168`; `skills/brag-plus/scripts/display.js:10-22`
**Issue:** `display.js` returns `locked: null` and `onConsole: null` when the session dictionary is unavailable. Doctor tests `.locked != true` and `.onConsole != false`, so `null` passes both and the row says "awake and unlocked". That is the case where the state is unknown, for example an SSH or non-console session, and it records a black or wrong-size frame.
**Fix:** Treat `null` as a block, or at least a warn row with the real reason:
```bash
[ "$(jq -r '.locked' <<<"$disp")" = false ] || why="$why lock-state-unknown-or-locked"
[ "$(jq -r '.onConsole' <<<"$disp")" = true ] || why="$why not-on-console-or-unknown"
```
(`locked` is `false` once the session dictionary exists, because the code coerces it to a boolean.)

### WR-09: Keychain search-list assertion fails without restoring the list; `create-keychain` behaviour is unverified

**File:** `skills/brag-plus/scripts/vm/build-helpers.sh:77-80, 115, 162-168`
**Issue:** `assert_keychains` compares the list after the work and calls `fail`. It never restores the recorded list. `security create-keychain` can add the new keychain to the user's search list on some macOS versions. If it does here, the run exits 1 with the list still modified, which is the one thing the project promised never to leave. The tests drive `security` with a stub (owner decision OD-1: nothing here touches this Mac's keychains), so the real behaviour was never observed. The keychain password is also passed on the command line to `create-keychain`, `unlock-keychain` and `set-key-partition-list`, and the p12 password to `openssl -passout pass:...`, so both are visible in `ps` for a moment.
**Fix:** Record the search list as an array (`mapfile`-style, one entry per line with the quotes stripped) in `snapshot_keychains`. In `assert_keychains`, and in an EXIT trap armed right after the snapshot, restore it when it differs (`security list-keychains -d user -s "${saved[@]}"`), then fail. Do not rebuild it with `eval`. Use `-P`/stdin prompts where `security` supports them and `-passout file:` for openssl so no password is on a command line. Run the identity step once live and record what `create-keychain` does to the list on this macOS.

### WR-10: Claude-authored `scene.sh` runs unsandboxed on the host and is never shown at approval

**File:** `skills/brag-plus/scripts/vm/session.sh:86-92, 320-329`
**Issue:** `session.sh` checks `bash -n` and greps for two function names, then sources `RUN/vm/scene.sh` in a subshell that already has `tw`, the registry helpers, `rm` and the whole user environment. The documented "scene-lib.sh functions only" rule is not enforced. The scene is written from project facts that can contain injected text, and the user approves `session.sh --run RUN`, a command line that does not show the scene's content. `check-guards.sh` section o checks the scripts that ship, not the user's scene.
**Fix:** Lint the scene before sourcing it. For example, reject any line whose first word is not a scene-lib function, `local`, `read`, `if/for/while`-style keywords or a name defined in the scene; reject `$(`, backticks and redirections to paths outside `$TAKE_DIR`. Or interpret a declarative scene format (JSON steps) instead of sourcing bash. At minimum, print the scene file's sha256 and line count at approval time and in `session.txt`.

### WR-11: `vm_state` fails open on any tart error

**File:** `skills/brag-plus/scripts/vm/lib.sh:113-117`; used in `session.sh:241`, `hold.sh:90`, `golden.sh` (`ensure_up`, `vm_running`)
**Issue:** `out="$(tw get ...)" || return 0` returns an empty string for a missing VM and also for a tart or jq failure. Callers read "empty" as "does not exist". `hold.sh stop` then prints "the hold ended and $CLONE was deleted" after a failed lookup without having confirmed it. In `ensure_up` a transient error looks like "not running" and goes on to start the VM. The session cleanup itself uses `vm_local_names`, which is fail-closed, so the real take outcome is not wrong. The report line is, and the fail-open default is the opposite of the project's "fail closed" intent.
**Fix:** Distinguish "VM not found" from an error. For example, make `vm_state` print `missing` on a clean not-found (check `tart list` first) and return non-zero on tart/jq failure. Have `hold.sh stop` use `vm_local_names` (fail-closed) for its final check.

### WR-12: `gate()` accepts a footage file with no `start_time`

**File:** `skills/brag-plus/scripts/vm_footage.py:273`
**Issue:** `abs(float(stream.get("start_time", "nan"))) > 1e-6` is False for `nan`, so a stream with no `start_time` passes the "start_time is 0" gate. For H.264-in-MP4 the field is normally present, so this is unlikely, but it is a gate that fails open.
**Fix:**
```python
start = stream.get("start_time")
if start is None or abs(float(start)) > 1e-6:
    problems.append(f"start_time {start}, want 0")
```

## Info

### IN-01: `--idle 08`/`09` are read as octal in the hold loop

**File:** `skills/brag-plus/scripts/vm/session.sh:54, 308`
**Issue:** The regex `^[0-9]{1,3}$` accepts `08`. `$((IDLE * IDLE_UNIT))` then reads it as octal (an arithmetic error, so the hold ends and the clone is cleaned up), and `010` silently becomes 8.
**Fix:** Use `$((10#$IDLE * IDLE_UNIT))`, or tighten the regex to `^[1-9][0-9]{0,2}$`.

### IN-02: Display regex accepts leading zeros that `jq --argjson` rejects

**File:** `skills/brag-plus/scripts/vm/session.sh:78, 270`; `skills/brag-plus/scripts/vm/golden.sh:154` and `display_ok`
**Issue:** `^[0-9]{3,5}x[0-9]{3,5}$` accepts `0128x0072`. `--argjson w 0128` is invalid JSON, so the display check dies with "does not have a ... display", which is misleading.
**Fix:** Use `^[1-9][0-9]{2,4}x[1-9][0-9]{2,4}$`.

### IN-03: `APP_NAME` is assigned and never used

**File:** `skills/brag-plus/scripts/vm/session.sh:82`
**Issue:** Dead variable; `grep APP_NAME` finds a single occurrence (the `SC2034` disable hides it).
**Fix:** Remove it, or use it in the `take:` output line.

### IN-04: Snapshot output paths may be anywhere the user can write

**File:** `skills/brag-plus/scripts/vm/hold.sh:43-45`; `skills/brag-plus/scripts/vm/golden.sh:106`
**Issue:** `snapshot` only requires an absolute path ending in `.png` and passes it to `RecordWindow --out`, so it overwrites any existing `.png` the user owns. It is not pre-approved, so the user sees the path, but a project-controlled path is cheap to confine.
**Fix:** Require the path to be under `$RUN/` (hold) or `$VM_HOME/` (golden), and refuse an existing file.

### IN-05: `vm_release.py` leaves an unverified file under its real name and a half-made `--out`

**File:** `skills/brag-plus/scripts/vm_release.py:297-303, 327-338`; docstring lines 23-24
**Issue:** On exit 11 (no published hash) the downloaded file is already renamed to its real name and "kept for the confirmation call". But a second call with the same `--out` fails with "--out already exists", so the confirmation call must use a new folder and re-download. `golden.sh` copes with this by using a pid-suffixed folder, but the docstring is wrong. `--out` is also created before the release is resolved, so a release-not-found leaves an empty folder. The golden's downloads folders from failed attempts are only removed after a success.
**Fix:** Keep the unverified file under `.download.part` until confirmed, make `--out` reusable when it is empty or holds only `.download.part`, and correct the docstring.

### IN-06: RecordWindow installs its SIGINT/SIGTERM handlers after it reports "recording"

**File:** `skills/brag-plus/vm/swift/record-window.swift:276-285`
**Issue:** The pid file and `status: recording` are written before `waitForStop` installs the signal sources. A SIGINT in that few-millisecond window (for example the session cleanup) uses the default action and kills the process without finalising the .mov. The window is small, but `rec_start` returns as soon as it sees the status, so a fast failure in the scene's first line could hit it.
**Fix:** Install the handlers (as in `waitForStop`) before `startCapture` or at least before writing the pid file and report.

### IN-07: Window ownership is matched by process name, and `type` text starting with `--` is refused

**File:** `skills/brag-plus/vm/swift/record-window.swift:188-190`; `skills/brag-plus/vm/swift/demo-input.swift:98-99`
**Issue:** `isTart` accepts any app whose `applicationName` is `tart`, so a differently signed binary with that name would match. The title must still match `^brag-plus-(golden|run)-...`, so the practical risk is low. Separately, `demo-input type "--version"` fails with "unexpected option" because every `--`-prefixed argument is treated as an option, so narration text that starts with `--` cannot be typed.
**Fix:** Additionally require the owning process path to end in `/tart` (or `tart.app/Contents/MacOS/tart`), and accept `--` as an end-of-options marker in `demo-input`.

### IN-08: A stale `bootstrap_hostkey` makes an interrupted first SSH setup unrecoverable without `remove`

**File:** `skills/brag-plus/scripts/vm/golden.sh:360-374 (bootstrap_record), 619-632`
**Issue:** `bootstrap_record` is a no-op when the file is non-empty. If the first password session regenerates the host keys and the script is killed before `known_hosts` is written, every later run pins the old key, the password login fails host-key verification, and the message points at sudo, not at the stale pin.
**Fix:** In `step_ssh_identity`, when `known_hosts` is empty but `bootstrap_hostkey` exists, rescan and rewrite it first, or have the error say "run golden.sh remove and start over".

---

_Reviewed: 2026-11-30_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
