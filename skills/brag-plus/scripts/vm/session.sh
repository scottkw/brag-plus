#!/usr/bin/env bash
# session.sh - records ONE take of a scene in a disposable clone of the registered golden, or (--hold) keeps such a
# clone up for recon. The golden is never booted. Run it in the background (Bash run_in_background): a foreground
# tool call that times out is killed and a killed session skips its cleanup trap.
# Usage: bash session.sh --data DATA --skill SKILL --run RUN [--python PY] [--hold [--idle MINUTES]]
#   RUN/vm/vm.json  {"schema_version": 1, "golden": "brag-plus-golden-<slug>-<major>", "app": {"name", "bundle_id"},
#                    "display": "WxH", "anchor": {...}}   (Claude writes it with the Write tool; anchor is for vm_footage.py)
#   RUN/vm/scene.sh defines scene_setup (unrecorded) and scene_beats (recorded) with scene-lib.sh functions only.
# Take mode, in order: leftover check, doctor, grant request, the golden (registered, stopped, config sha256), the vm
# lock, vm_takes.py new (the budget), clone, display, run, ready check, driver, scene_setup, rec_start, scene_beats,
# rec_stop, input.jsonl pulled, cleanup. Writes in the take folder: tart-run.log, take.mov, take.json, input.jsonl,
# beats.jsonl, session.txt (scene-exit=, clone-deleted=yes|no, guard=, golden-sha-before=, golden-sha-after=,
# scene-sha256=, scene-lines=).
# Cleanup always runs from the trap in this order, with HUP INT TERM ignored from its first line: recorder SIGINT (an
# unfinalised .mov is unusable), guest sync, tart stop, wait for the tart run PID, tart delete, confirm the clone is gone,
# check the golden's config sha256, write session.txt, release the lock. Processes are stopped by PID, never by name.
# --hold: the same lock, checks, clone and trap, but no take; RUN/vm/hold.json {clone, pid, started, heartbeat (epoch
#   seconds)} appears and hold.sh windows|di|snapshot|stop drive the clone. It ends on hold.sh stop, or after
#   --idle minutes (default 20) without a hold.sh command. No take is started, so the budget is untouched.
# Exit: 0 take recorded (verdict pending) or hold ended, 75 a guard failed (take recorded, will be aborted), 3 a recorder
#   grant or helper is missing (steps printed), 4 doctor blocked or the take budget is reached (ask the user),
#   5 RULE 0 stop (leftover lock or run clone, golden changed (also since finish) or not stopped, clone not deleted), 130 interrupted,
#   2 usage or a refused vm.json, 1 anything else. A RULE 0 stop deletes and stops nothing.
# Test-only: BRAG_PLUS_POLL_SECS shortens the ready wait; BRAG_PLUS_TEST_IDLE_UNIT_SECS is the length of an idle "minute".
# Bash 3.2 compatible: no heredoc sits inside a command substitution.
# shellcheck disable=SC2016,SC2034  # guest scripts are single-quoted; the globals are read by lib.sh and scene-lib.sh
set -euo pipefail
# shellcheck source=/dev/null
. "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"

usage() {
  echo "session.sh: $1" >&2
  echo "usage: session.sh --data DATA --skill SKILL --run RUN [--python PY] [--hold [--idle MINUTES]]" >&2
  exit 2
}

# Plain assignments from arguments only: an inherited DATA, RUN or TAKE_DIR cannot redirect anything.
DATA_ARG="" SKILL="" RUN="" PY="" HOLD=0 IDLE=20
while [ $# -gt 0 ]; do
  case "$1" in
    --hold)
      HOLD=1
      shift ;;
    --data | --skill | --run | --python | --idle)
      [ $# -ge 2 ] || usage "missing value for $1"
      case "$1" in --data) DATA_ARG=$2 ;; --skill) SKILL=$2 ;; --run) RUN=$2 ;; --python) PY=$2 ;; *) IDLE=$2 ;; esac
      shift 2 ;;
    *) usage "unknown argument: $1" ;;
  esac
done
case "$DATA_ARG" in /?*) ;; *) usage "--data must be an absolute path" ;; esac
case "$DATA_ARG" in *[[:space:]]*) usage "--data must not contain spaces" ;; esac
case "$SKILL" in /?*) ;; *) usage "--skill must be an absolute path" ;; esac
case "$RUN" in /?*) ;; *) usage "--run must be an absolute path" ;; esac
[[ "$IDLE" =~ ^[0-9]{1,3}$ ]] && [ "$IDLE" -ge 1 ] || usage "--idle must be 1 to 999 minutes"
vm_paths "$DATA_ARG"
[ -n "$PY" ] || PY="$DATA/venv/bin/python"
POLL="${BRAG_PLUS_POLL_SECS:-5}"
case "$POLL" in '' | *[!0-9.]*) POLL=5 ;; esac
IDLE_UNIT="${BRAG_PLUS_TEST_IDLE_UNIT_SECS:-60}"
case "$IDLE_UNIT" in '' | *[!0-9]*) IDLE_UNIT=60 ;; esac

# ---- vm.json and the scene: refused before any tart call ---------------------------------------------------------
VMJ="$RUN/vm/vm.json"
SCENE="$RUN/vm/scene.sh"
HOLD_JSON="$RUN/vm/hold.json"
HOLD_STOP="$RUN/vm/hold.stop"
if [ ! -f "$VMJ" ] || ! jq -e 'type == "object"' "$VMJ" >/dev/null 2>&1; then
  usage "$VMJ must be a JSON object (write it with the Write tool)"
fi
GOLDEN="$(jq -r '.golden // empty' "$VMJ")"
[[ "$GOLDEN" =~ ^brag-plus-golden-[a-z0-9-]+$ ]] \
  || usage "vm.json golden must be a registered brag-plus-golden-<slug>-<major> name (not a run clone, not a VM you made yourself)"
registry_list | awk -F'\t' -v g="$GOLDEN" 'tolower($1) == tolower(g) && $2 == "golden" && $3 == "ok" { f = 1 } END { exit !f }' \
  || usage "$GOLDEN is not a golden brag-plus created (it is not in the registry, or its clone did not finish)"
DISPLAY_SPEC="$(jq -r '.display // empty' "$VMJ")"
[ -n "$DISPLAY_SPEC" ] || DISPLAY_SPEC="$(jq -r '.display // empty' "$VM_HOME/goldens/$GOLDEN/golden.json" 2>/dev/null || true)"
[ -n "$DISPLAY_SPEC" ] || DISPLAY_SPEC=1280x720
[[ "$DISPLAY_SPEC" =~ ^[0-9]{3,5}x[0-9]{3,5}$ ]] || usage "vm.json display must look like 1280x720 (points), not $DISPLAY_SPEC"
DISPLAY_W="${DISPLAY_SPEC%x*}"
DISPLAY_H="${DISPLAY_SPEC#*x}"
# Both are only data for the scene (open_app "$APP_BUNDLE_ID"); the characters are restricted anyway.
APP_NAME="$(jq -r '.app.name // empty' "$VMJ")"
APP_BUNDLE_ID="$(jq -r '.app.bundle_id // empty' "$VMJ")"
case "$APP_BUNDLE_ID" in *[!A-Za-z0-9.-]*) usage "vm.json app.bundle_id may hold only letters, digits, . and -" ;; esac
RUN_VM="brag-plus-run-${GOLDEN#brag-plus-golden-}"
SCENE_SHA="" SCENE_LINES=""
if [ "$HOLD" = 0 ]; then
  [ -f "$SCENE" ] || usage "missing $SCENE (write it with the Write tool)"
  bash -n "$SCENE" 2>/dev/null || usage "$SCENE has a bash syntax error (bash -n)"
  for fn in scene_setup scene_beats; do
    grep -Eq "^(function[[:space:]]+)?${fn}[[:space:]]*(\\(\\))?" "$SCENE" || usage "$SCENE must define scene_setup and scene_beats"
  done
  # The scene is Claude-written bash that runs here as the user, and the approved command line does not show it:
  # its hash and length are printed first and kept in session.txt, so the take is tied to the exact text that ran.
  # shortcut: the scene is not linted or sandboxed, so the user reads it before approving (vm-scenes.md); build a
  # JSON-step interpreter if scenes ever come from anyone but Claude.
  SCENE_SHA="$(shasum -a 256 "$SCENE" | cut -d' ' -f1)"
  SCENE_LINES="$(wc -l <"$SCENE" | tr -d ' ')"
  echo "scene: $SCENE sha256 $SCENE_SHA, $SCENE_LINES lines"
fi

# ---- the guest is reached with the golden's key; a clone shares the golden's disk, so its key and host key --------------
GUEST_GOLDEN="$GOLDEN"
GUEST_CHECK_ID=1
GCFG="$TART_HOME/vms/$GOLDEN/config.json"

read -r -d '' GS_SESSION_PREP <<'EOF' || true
# gs:session-prep
set -eu
mkdir -p "$HOME/demo"
: > "$HOME/demo/input.jsonl"
killall NotificationCenter >/dev/null 2>&1 || true
caffeinate -u -t 2 >/dev/null 2>&1 || true
EOF

stop_here() { # stop_here CODE MESSAGE: a stop before anything exists; nothing to clean up
  echo "session.sh: $2" >&2
  exit "$1"
}

grant_steps() {
  echo "session.sh: Screen Recording is not granted to RecordWindow. Give the user these steps, word for word:"
  echo "  1. Open System Settings, Privacy and Security, Screen and System Audio Recording."
  echo "  2. Turn on RecordWindow (never the terminal app). If macOS offers Quit and Reopen, choose Later."
  echo "  3. Say done, then record the take again."
}

# ---- state the cleanup reads ------------------------------------------------------------------------------------------
TAKE_DIR="" cloned=0 run_pid="" caff_pid="" scene_pid="" scene_rc="" input_pulled="" guard_text="" sha_before="" REC_TITLE="$RUN_VM"

sha_of() { shasum -a 256 "$1" 2>/dev/null | cut -d' ' -f1; }

abort_take() { # abort_take CODE REASON: the take ends here; cleanup records it
  scene_rc="$1"
  guard_text="$2"
  echo "session.sh: $2" >&2
  exit "$1"
}

cleanup() {
  local rc=$? deleted=no pid after="" final names _
  # A second interrupt must not abandon cleanup: the clone would keep running and the lock would leak.
  trap '' HUP INT TERM
  set +e
  rm -f "$HOLD_JSON" # first: hold.sh refuses from here on
  # Still "running" here means a signal cut the scene short; the take is never reported as a clean exit.
  if [ "$scene_rc" = running ]; then
    scene_rc=130
    guard_text="interrupted"
  fi
  if [ -n "$scene_pid" ]; then
    for pid in $(pgrep -P "$scene_pid" 2>/dev/null); do kill "$pid" 2>/dev/null; done
    kill "$scene_pid" 2>/dev/null
  fi
  # A .mov that is not finalised is unusable, so the recorder stops before the VM does.
  if [ -n "$TAKE_DIR" ] && [ -f "$TAKE_DIR/rec.pid" ]; then
    pid="$(cat "$TAKE_DIR/rec.pid" 2>/dev/null)"
    if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then
      kill -INT "$pid"
      for _ in $(seq 60); do kill -0 "$pid" 2>/dev/null || break; sleep 0.5; done
    fi
  fi
  if [ "$cloned" = 1 ]; then
    if [ -n "$TAKE_DIR" ] && [ -z "$input_pulled" ]; then
      guest_get "$RUN_VM" demo/input.jsonl "$TAKE_DIR/input.jsonl" >/dev/null 2>&1
    fi
    # tart stop loses what the guest has not written out.
    guest "$RUN_VM" sync >/dev/null 2>&1
    tw stop "$RUN_VM" --timeout 60 >/dev/null 2>&1
    if [ -n "$run_pid" ]; then
      for _ in $(seq 180); do kill -0 "$run_pid" 2>/dev/null || break; sleep 0.5; done
      kill "$run_pid" 2>/dev/null
      wait "$run_pid" 2>/dev/null
    fi
    tw delete "$RUN_VM" >/dev/null 2>&1
    # An unreadable list is "not confirmed gone".
    if names="$(vm_local_names 2>/dev/null)" && ! grep -qixF -- "$RUN_VM" <<<"$names"; then deleted=yes; fi
    after="$(sha_of "$GCFG")"
  else
    deleted=yes # no clone was ever made
  fi
  if [ -n "$caff_pid" ]; then
    kill "$caff_pid" 2>/dev/null
    wait "$caff_pid" 2>/dev/null
  fi
  if [ -z "$guard_text" ] && [ -n "$TAKE_DIR" ] && [ -s "$TAKE_DIR/guard.txt" ]; then guard_text="$(head -n 1 "$TAKE_DIR/guard.txt")"; fi
  if [ -z "$scene_rc" ] && [ -n "$TAKE_DIR" ] && [ "$(jq -r .status "$TAKE_DIR/take.json" 2>/dev/null)" = denied ]; then
    scene_rc=3
    guard_text="recorder denied: Screen Recording is not granted to RecordWindow"
    grant_steps
  fi
  final="${scene_rc:-$rc}"
  [ "$final" != 0 ] || final=$rc
  if [ -n "$TAKE_DIR" ]; then
    {
      printf 'scene-exit=%s\n' "${scene_rc:-$rc}"
      printf 'clone-deleted=%s\n' "$deleted"
      printf 'guard=%s\n' "$guard_text"
      printf 'golden-sha-before=%s\n' "$sha_before"
      printf 'golden-sha-after=%s\n' "$after"
      printf 'scene-sha256=%s\n' "$SCENE_SHA"
      printf 'scene-lines=%s\n' "$SCENE_LINES"
    } >"$TAKE_DIR/session.txt"
  fi
  if [ "$deleted" != yes ]; then
    echo "session.sh: RULE 0: $RUN_VM was NOT deleted. Stop here, tell the user, and inspect it (is it listed, is it running); do not retry in a loop." >&2
    final=5
  fi
  if [ "$cloned" = 1 ] && [ "$after" != "$sha_before" ]; then
    echo "session.sh: RULE 0: the golden's config sha256 changed during the session (before $sha_before, after ${after:-unreadable}); stop and tell the user." >&2
    final=5
  fi
  vm_lock_release || true
  [ -z "$TAKE_DIR" ] || echo "take: $TAKE_DIR"
  exit "$final"
}

# ---- before anything exists: leftovers, doctor, helpers, grants, the golden -----------------------------------------------
left="$(vm_leftovers)"
if [ -n "$left" ]; then
  echo "session.sh: RULE 0: an earlier session left something behind; nothing was started and nothing was deleted:" >&2
  printf '%s\n' "$left" | awk -F'\t' '{ print "  " $1 ": " $2 }' >&2
  echo "Tell the user. A held lock may be a session that is still running; a run clone may hold a take. They inspect it and remove it themselves." >&2
  exit 5
fi

doctor_rc=0
doctor_out="$(bash "$VM_LIB_DIR/doctor.sh" --data "$DATA" --skill "$SKILL" 2>&1)" || doctor_rc=$?
if [ "$doctor_rc" -ne 0 ]; then
  echo "session.sh: the host is not ready for VM mode:" >&2
  printf '%s\n' "$doctor_out" | awk -F'\t' '$2 == "block" { print "  - " $1 ": " $3 }' >&2
  [ "$doctor_rc" -eq 4 ] || printf '%s\n' "$doctor_out" >&2
  exit 4
fi
if [ ! -d "$RECORDER_APP" ] || [ ! -x "$VM_HOME/helpers/demo-input" ]; then
  stop_here 3 "RecordWindow or the input driver is not built; run build-helpers.sh recorder and driver first"
fi
rc=0
recorder_ready || rc=$?
[ "$rc" -eq 0 ] || exit "$rc"

gstate="$(vm_state "$GOLDEN")" || stop_here 1 "cannot read the state of $GOLDEN from tart; nothing was started"
[ "$gstate" = stopped ] || stop_here 5 "RULE 0: $GOLDEN is $gstate; it must exist and be stopped, and this script never stops it"
[ -f "$GCFG" ] || stop_here 5 "RULE 0: cannot read the golden's config at $GCFG"
sha_before="$(sha_of "$GCFG")"
# The config hash recorded when the golden was finished: a change between finish and now (a boot, an edit) is a stop,
# not just a change during this session.
finished_sha="$(jq -r '.config_sha256 // empty' "$VM_HOME/goldens/$GOLDEN/golden.json" 2>/dev/null || true)"
[ -n "$finished_sha" ] || stop_here 5 "RULE 0: $GOLDEN has no config sha256 recorded at finish; finish the golden (golden.sh finish) before a take"
[ "$finished_sha" = "$sha_before" ] \
  || stop_here 5 "RULE 0: the golden's config changed since it was finished (recorded $finished_sha, now $sha_before); stop and tell the user"

vm_lock_acquire "$([ "$HOLD" = 1 ] && echo hold || echo session)-$RUN_VM" || exit 5
trap cleanup EXIT
trap 'exit 130' HUP INT TERM
# Checked under the lock, so any $RUN_VM that exists from here on is this run's and cleanup may delete it.
[ "$(vm_state "$RUN_VM" || echo unreadable)" = missing ] \
  || stop_here 5 "RULE 0: $RUN_VM already exists or its state could not be read (a session died mid-cleanup?); inspect it and delete it yourself"

if [ "$HOLD" = 0 ]; then
  rc=0
  TAKE_DIR="$("$PY" -I "$SKILL/scripts/vm_takes.py" new --run "$RUN")" || rc=$?
  [ "$rc" -eq 0 ] || { TAKE_DIR=""; exit "$rc"; } # 4 is the take budget: ask the user
  echo "take: $TAKE_DIR"
  LOG="$TAKE_DIR/tart-run.log"
else
  rm -f "$HOLD_STOP"
  LOG="$RUN/vm/hold-tart-run.log"
fi

# ---- the clone -----------------------------------------------------------------------------------------------------------
wait_console() {
  local rc _
  for _ in $(seq 1 60); do
    rc=0
    printf '%s\n' "$GS_READY" | guest_sh "$RUN_VM" >/dev/null 2>&1 || rc=$?
    [ "$rc" != 0 ] || return 0
    [ "$rc" != 97 ] || die "the guest identity check failed for $RUN_VM (it is not the Demo VM)"
    sleep "$POLL"
  done
  die "$RUN_VM had no GUI session after 5 minutes"
}

cloned=1 # set first: a clone that fails half way still leaves a registry entry for cleanup to clear
tw clone "$GOLDEN" "$RUN_VM"
tw set "$RUN_VM" --display "${DISPLAY_SPEC}pt" --no-display-refit
jq -e --argjson w "$DISPLAY_W" --argjson h "$DISPLAY_H" '.display.width == $w and .display.height == $h' \
  "$TART_HOME/vms/$RUN_VM/config.json" >/dev/null 2>&1 || die "$RUN_VM does not have a $DISPLAY_SPEC display after setting it"
# The built-in window is what gets recorded: never headless, never VNC. HUP is ignored so the VM outlives a closed shell.
# All three streams are redirected so nothing keeps this script's tool call attached.
( trap '' HUP; tw run "$RUN_VM" --no-audio --no-clipboard ) >"$LOG" 2>&1 </dev/null &
run_pid=$!
# A sleeping host leaves tart ip empty and every frame wrong.
caffeinate -d -i >/dev/null 2>&1 </dev/null &
caff_pid=$!
tw ip "$RUN_VM" --wait 180 >/dev/null || die "$RUN_VM got no IP address in 180 s"
wait_console

drv="$VM_HOME/helpers/demo-input"
want="$(sha_of "$drv")"
guest "$RUN_VM" mkdir -p demo
guest_put "$RUN_VM" "$drv" demo/demo-input
guest "$RUN_VM" chmod 755 demo/demo-input
got="$(guest "$RUN_VM" shasum -a 256 demo/demo-input | cut -d' ' -f1)"
[ "$got" = "$want" ] || die "the driver in $RUN_VM hashes to $got, the built one to $want; nothing was run"
guest_put "$RUN_VM" "$SKILL/scripts/windows.js" demo/windows.js
printf '%s\n' "$GS_SESSION_PREP" | guest_sh "$RUN_VM" || die "preparing the guest failed in $RUN_VM"
rc=0
guest "$RUN_VM" ./demo/demo-input check >/dev/null 2>&1 || rc=$?
if [ "$rc" -ne 0 ]; then
  [ "$HOLD" = 0 ] || die "demo-input check failed in $RUN_VM (exit $rc): Accessibility is not granted in the golden"
  abort_take 3 "Accessibility is not granted to sshd-keygen-wrapper in the golden (demo-input check exit $rc); finish the golden's grants step"
fi

# ---- hold: the clone stays up for recon -------------------------------------------------------------------------------------
if [ "$HOLD" = 1 ]; then
  jq -n --arg c "$RUN_VM" --argjson p "$$" --arg s "$(_now)" --argjson h "$(date +%s)" \
    '{clone: $c, pid: $p, started: $s, heartbeat: $h}' >"$HOLD_JSON.new"
  mv "$HOLD_JSON.new" "$HOLD_JSON"
  echo "hold: $RUN_VM is up; drive it with hold.sh --data $DATA --run $RUN windows|di|snapshot|stop (idle timeout $IDLE minutes)"
  while :; do
    [ ! -f "$HOLD_STOP" ] || { echo "hold: stop requested"; break; }
    kill -0 "$run_pid" 2>/dev/null || { echo "hold: the VM runner exited"; break; }
    hb="$(jq -r .heartbeat "$HOLD_JSON" 2>/dev/null || echo 0)"
    if [ $(($(date +%s) - hb)) -ge $((IDLE * IDLE_UNIT)) ]; then echo "hold: idle timeout"; break; fi
    sleep 1
  done
  exit 0
fi

# ---- the take --------------------------------------------------------------------------------------------------------------
# The scene runs in a background subshell and the shell waits for it, because a trapped signal interrupts `wait` but not a
# foreground child. The scene library is sourced inside the subshell, so its guest() never replaces lib.sh's.
# The scene's exit code lands in scene_result; the function is called plainly, never in an || list, because bash would
# then ignore errexit inside the scene and a failed step would not end it.
scene_result=0
run_scene() { # run_scene FUNCTION
  scene_result=0
  scene_rc=running
  # shellcheck source=/dev/null
  ( set -e; . "$VM_LIB_DIR/scene-lib.sh"; . "$SCENE"; "$1" ) &
  scene_pid=$!
  wait "$scene_pid" || scene_result=$?
  scene_pid=""
  scene_rc=""
}

run_scene scene_setup
rc=$scene_result
[ "$rc" -eq 0 ] || { scene_rc=$rc; exit "$rc"; }
rec_start
run_scene scene_beats
rc=$scene_result
scene_rc=$rc
[ "$rc" -eq 0 ] || exit "$rc" # cleanup stops the recorder first
rec_stop
guest_get "$RUN_VM" demo/input.jsonl "$TAKE_DIR/input.jsonl"
input_pulled=1
