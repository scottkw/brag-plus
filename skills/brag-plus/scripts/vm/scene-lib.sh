#!/usr/bin/env bash
# scene-lib.sh - the only functions a scene.sh uses. session.sh sources it, then the scene, inside a background
# subshell, so nothing here leaks into session.sh's own cleanup. Bash 3.2 compatible. A scene is plain bash
# against these functions: scene_setup (unrecorded) and scene_beats (recorded); there is no other DSL.
#   guest CMD...            run one command in the clone (each argument %q-quoted, nothing eval'd)
#   di SUBCMD ARGS...       demo-input in the clone: move, click, drag, key, type, wait, state
#   open_app BUNDLE [SECS]  open -b in the guest, then wait for a layer-0 window of that app (default 30 s)
#   windows                 the guest's on-screen windows as JSON (measure positions with this, never assume them)
#   expect_window OWNER [N] succeeds when OWNER has exactly N layer-0 windows (at least one without N)
#   beat NAME / beat_end NAME   mark a moment in beats.jsonl on the host clock; NAME is [a-z0-9-]{1,32}; a beat name
#                           becomes a narration anchor (beat:NAME, beat_end:NAME)
#   guard DESC CMD...       run CMD; if it fails, end the take with exit 75 and DESC in session.txt
#   settle SECONDS          wait, so the app has finished drawing before the next step
# Test-only: BRAG_PLUS_TEST_SETTLE_SCALE multiplies every settle (0 makes the stub scenes instant); BRAG_PLUS_POLL_SECS
# shortens the open_app poll. Needs RUN_VM and TAKE_DIR from session.sh, and lib.sh already sourced.
# shellcheck shell=bash
: "${RUN_VM:?run a scene through session.sh}" "${TAKE_DIR:?run a scene through session.sh}"

# lib.sh's guest takes the VM first; a scene calls it without. The original stays callable as vm_guest, and a call that
# does name the clone (guest_put and guest_get in lib.sh do) still works.
eval "vm_guest() $(declare -f guest | tail -n +2)"
guest() {
  if [ "${1:-}" = "$RUN_VM" ]; then vm_guest "$@"; else vm_guest "$RUN_VM" "$@"; fi
}

di() {
  case "${1:-}" in
    move | click | drag | key | type | wait | state) ;;
    *)
      echo "di: unknown sub-command '${1:-}' (move, click, drag, key, type, wait, state)" >&2
      return 2 ;;
  esac
  guest ./demo/demo-input "$@"
}

windows() { guest_windows "$RUN_VM"; }

expect_window() {
  local owner="${1:?expect_window needs an owner name}" want="${2:-}" out n
  case "$want" in *[!0-9]*) echo "expect_window: COUNT must be a whole number" >&2; return 2 ;; esac
  out="$(windows)" || return 1
  n="$(printf '%s' "$out" | jq -r --arg o "$owner" '[.windows[] | select(.owner == $o and .layer == 0)] | length')" || return 1
  if [ -n "$want" ]; then [ "$n" = "$want" ]; else [ "$n" -ge 1 ]; fi
}

open_app() {
  local id="${1:?open_app needs a bundle id}" timeout="${2:-30}" end owner
  case "$id" in *[!A-Za-z0-9.-]*) echo "open_app: bad bundle id" >&2; return 2 ;; esac
  guest open -b "$id"
  end=$((SECONDS + timeout))
  while [ "$SECONDS" -le "$end" ]; do
    # lsappinfo prints "LSDisplayName"="TextEdit" (older macOS) or "TextEdit" ASN:... (27, seen live); the window
    # list names a window's owner the same way.
    owner="$(guest lsappinfo info -only name -app "$id" 2>/dev/null \
      | sed -n -e 's/^"LSDisplayName"="\(.*\)"$/\1/p' -e 's/^"\([^"]*\)" ASN:.*/\1/p' | head -n 1)" || owner=""
    if [ -n "$owner" ] && expect_window "$owner" 2>/dev/null; then return 0; fi
    sleep "${BRAG_PLUS_POLL_SECS:-1}"
  done
  echo "open_app: no window for $id within $timeout s" >&2
  return 1
}

_beat_mark() { # _beat_mark EV NAME
  case "$2" in '' | *[!a-z0-9-]*) echo "$1: name must be [a-z0-9-]{1,32}: '$2'" >&2; exit 2 ;; esac
  [ "${#2}" -le 32 ] || { echo "$1: name must be at most 32 characters: '$2'" >&2; exit 2; }
  # jq's now is the host clock in epoch seconds, the same clock input.jsonl uses.
  jq -nc --arg ev "$1" --arg n "$2" '{ev: $ev, name: $n, wall: now}' >>"$TAKE_DIR/beats.jsonl"
}
beat() { _beat_mark beat "${1:-}"; }
beat_end() { _beat_mark beat_end "${1:-}"; }

guard() {
  local desc="${1:?guard needs a description}"
  shift
  [ $# -gt 0 ] || { echo "guard: needs a command to run" >&2; exit 2; }
  if ! "$@"; then
    # One line, no newline: session.txt is key=value and vm_takes quotes this text in the ledger.
    printf '%s\n' "$desc" | tr -d '\r' | head -n 1 | cut -c 1-200 >"$TAKE_DIR/guard.txt"
    echo "guard: $desc" >&2
    exit 75
  fi
}

settle() {
  local k="${BRAG_PLUS_TEST_SETTLE_SCALE:-1}"
  case "${1:-}" in '' | *[!0-9.]*) echo "settle: needs a number of seconds" >&2; return 2 ;; esac
  case "$k" in '' | *[!0-9.]*) k=1 ;; esac
  sleep "$(awk -v s="$1" -v k="$k" 'BEGIN { printf "%.3f", s * k }')"
}
