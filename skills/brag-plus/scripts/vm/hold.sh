#!/usr/bin/env bash
# hold.sh - recon commands against the clone that `session.sh --hold` keeps up. Scenes are authored here, one tool call
# at a time, before the one recorded take.
# Usage: bash hold.sh windows --data DATA --run RUN   (the sub-command may also follow the options)
#        bash hold.sh --data DATA --run RUN di SUBCMD ARGS... | snapshot ABS.png | stop
#   windows          the guest's on-screen windows as JSON (owner, layer, bounds in guest points): measure, never assume
#   di ARGS...       one demo-input step in the clone (move, click, drag, key, type, wait, state)
#   snapshot ABS.png one still of the clone's window (RecordWindow), with its scale and title bar size
#   stop             ask the hold to end; waits until its cleanup has released the vm lock
# It works only while RUN/vm/hold.json exists, its pid owns the vm lock, and its clone is registered and running; it
# refuses (exit 2) otherwise, so another run folder, a finished hold or a stale file never reaches a VM. Every command
# refreshes the heartbeat, which is what keeps the idle timeout (20 minutes) away. This script never calls tart itself
# except through lib.sh (tartw.sh), and never stops or deletes anything: cleanup belongs to session.sh.
# Exit: 0 ok, 2 refused or usage, 1 a guest or recorder step failed. Bash 3.2 compatible.
# shellcheck disable=SC2034  # GUEST_* and DISPLAY_* are read by lib.sh
set -euo pipefail
# shellcheck source=/dev/null
. "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"

refuse2() {
  echo "hold.sh: $*" >&2
  exit 2
}
usage() { refuse2 "$1 (usage: hold.sh --data DATA --run RUN windows | di ARGS... | snapshot ABS.png | stop)"; }

DATA_ARG="" RUN="" SUB=""
# The sub-command comes first in the pre-approved form (SKILL.md) and may also follow the options.
case "${1:-}" in windows | stop | di | snapshot) SUB=$1 && shift ;; esac
while [ $# -gt 0 ]; do
  case "$1" in
    --data | --run)
      [ $# -ge 2 ] || usage "missing value for $1"
      # A repeated option could override the pre-approved value (rule ends in --run *).
      if [ "$1" = --data ]; then [ -z "$DATA_ARG" ] || usage "--data given twice"; DATA_ARG=$2
      else [ -z "$RUN" ] || usage "--run given twice"; RUN=$2; fi
      shift 2 ;;
    *) break ;;
  esac
done
if [ -z "$SUB" ]; then
  SUB="${1:-}"
  [ $# -eq 0 ] || shift
fi
case "$DATA_ARG" in /?*) ;; *) usage "--data must be an absolute path" ;; esac
case "$RUN" in /?*) ;; *) usage "--run must be an absolute path" ;; esac
vm_paths "$DATA_ARG"
case "$SUB" in
  windows | stop) [ $# -eq 0 ] || usage "$SUB takes no arguments" ;;
  di) [ $# -gt 0 ] || usage "di needs demo-input arguments" ;;
  snapshot)
    [ $# -eq 1 ] || usage "snapshot needs one ABS.png path"
    case "$1" in /?*.png) ;; *) usage "snapshot needs an absolute .png path" ;; esac ;;
  *) usage "unknown sub-command: ${SUB:-none}" ;;
esac

HJ="$RUN/vm/hold.json"
[ -f "$HJ" ] || refuse2 "no hold is running for this run (no $HJ); start one with session.sh --hold"
CLONE="$(jq -r '.clone // empty' "$HJ" 2>/dev/null || true)"
HPID="$(jq -r '.pid // empty' "$HJ" 2>/dev/null || true)"
[[ "$CLONE" =~ ^brag-plus-run-[a-z0-9-]+$ ]] && [[ "$HPID" =~ ^[0-9]+$ ]] || refuse2 "$HJ is not a hold record"
[ -d "$LOCK_DIR" ] && [ "$(awk '{ print $1 }' "$LOCK_DIR/owner" 2>/dev/null)" = "$HPID" ] \
  || refuse2 "the hold's pid $HPID does not own the vm lock: the hold has ended"
kill -0 "$HPID" 2>/dev/null || refuse2 "the hold's process $HPID is gone"
GOLDEN="$(registry_list | awk -F'\t' -v c="$CLONE" 'tolower($1) == tolower(c) && $2 == "run" { print $4 }')"
[ -n "$GOLDEN" ] || refuse2 "$CLONE is not a clone brag-plus created (it is not in the registry)"
[ "$(vm_state "$CLONE")" = running ] || refuse2 "$CLONE is not running"
GUEST_GOLDEN="$GOLDEN"
GUEST_CHECK_ID=1

if [ "$SUB" != stop ]; then
  jq --argjson t "$(date +%s)" '.heartbeat = $t' "$HJ" >"$HJ.hb.$$" && mv "$HJ.hb.$$" "$HJ"
fi

case "$SUB" in
  windows) guest_windows "$CLONE" ;;
  di)
    case "$1" in
      move | click | drag | key | type | wait | state) ;;
      *) usage "di: unknown sub-command '$1'" ;;
    esac
    guest "$CLONE" ./demo/demo-input "$@" ;;
  snapshot)
    cfg="$TART_HOME/vms/$CLONE/config.json"
    DISPLAY_W="$(jq -r .display.width "$cfg")"
    DISPLAY_H="$(jq -r .display.height "$cfg")"
    rec_snapshot "$CLONE" "$1"
    echo "snapshot: $1"
    jq -c '{scale, titlebar_px, content_px, output_px, display_pt}' "${1%.png}.json"
    echo "guest points = image pixels divided by scale; subtract the title bar (titlebar_px) from y first" ;;
  stop)
    touch "$RUN/vm/hold.stop"
    for _ in $(seq 600); do
      [ -d "$LOCK_DIR" ] || break
      sleep 0.5
    done
    [ ! -d "$LOCK_DIR" ] || { echo "hold.sh: the hold is still cleaning up after 5 minutes; check again before anything else" >&2; exit 1; }
    names="$(vm_local_names)" || { echo "hold.sh: RULE 0: the lock is released but tart's list could not be read, so $CLONE is not confirmed gone; stop and tell the user" >&2; exit 1; }
    ! grep -qixF -- "$CLONE" <<<"$names" || { echo "hold.sh: RULE 0: the lock is released but $CLONE still exists; stop and tell the user" >&2; exit 1; }
    echo "hold.sh: the hold ended and $CLONE was deleted" ;;
esac
