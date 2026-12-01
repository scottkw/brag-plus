#!/usr/bin/env bash
# tartw.sh - the only door to tart. Every tart call the skill makes goes through here (VM-08).
# Usage: bash tartw.sh --data DATA <sub> [args]
#   read-only: version | list [flags] | get NAME [flags] (any name) | owned (registry as TSV:
#              name, kind, status, exists yes|no)
#   pull IMAGE          IMAGE must be a cirruslabs macOS vanilla catalog image; never deletes a cached image
#   clone SOURCE NAME   SOURCE is a catalog image or a registered golden; NAME must be new
#   set|run|stop|ip NAME [flags]   NAME must be in the creation registry (status ok, except for stop);
#                                  flags: run --no-audio --no-clipboard | set --display WxH[pt|px] --no-display-refit |
#                                  stop --timeout N | ip --wait N; anything else is refused
#   delete NAME         exactly one registry name; the entry is removed only after tart delete succeeded
# Names are lowercase ASCII brag-plus-(golden|run)-<x>. A regex alone cannot prove the skill created
# a VM (a user may own brag-plus-golden-x), so run/set/stop/delete also need a registry entry written
# when the skill cloned it. Nothing here ever deletes a cached OCI image (other VMs came from it).
# Refused everywhere: --vnc*, --no-graphics, --stacked, any non-printable-ASCII argument (a newline included) (APFS folds
# Unicode, so a lookalike name could open another VM), and every subcommand not listed above
# (prune, push, login, exec, rename, suspend, import, export, create, ...).
# Every forwarded call runs as TART_NO_AUTO_PRUNE=1 (tart checks only that the variable exists).
# Exit: 2 on any refusal ("tartw: refuse <why>" on stderr), otherwise tart's own exit code.
set -euo pipefail

refuse() {
  echo "tartw: refuse $*" >&2
  exit 2
}

[ "${1:-}" = --data ] && [ -n "${2:-}" ] || refuse "usage: tartw.sh --data DATA <sub> [args]"
DATA_ARG="$2"
shift 2
case "$DATA_ARG" in /?*) ;; *) refuse "--data must be an absolute path" ;; esac
# shellcheck source=/dev/null
. "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"
vm_paths "$DATA_ARG"

NAME_RE='^brag-plus-(golden|run)-[a-z0-9-]+$'
CATALOG_RE='^ghcr\.io/cirruslabs/macos-[a-z]+(-[a-z]+)*-vanilla(:[A-Za-z0-9._-]+|@sha256:[0-9a-f]{64})$'

sub="${1:-}"
[ $# -eq 0 ] || shift

for a in "$@"; do
  # Anything outside space..tilde in the C locale is non-ASCII or a control character, a newline included
  # (a command substitution would strip a trailing newline and let it through).
  LC_ALL=C bash -c 'case "$1" in *[!\ -~]*) exit 1 ;; esac' _ "$a" || refuse "non-ASCII or control character in an argument"
  # --vnc and --no-graphics lose the window the recorder captures; --stacked shares disks with other VMs.
  case "$a" in --vnc* | --no-graphics | --stacked) refuse "flag $a" ;; esac
done

# fwd ARGS...: the one place tart is called.
fwd() { TART_NO_AUTO_PRUNE=1 tart "$@"; }

# all_names: every name tart lists (local and cached OCI), one per line; non-zero when tart or jq fails.
all_names() { fwd list --format json | jq -r '.[].Name'; }

# name_exists NAME: case-insensitive. Fails closed: an unreadable list is a refusal, never "absent".
# (Called directly, never inside $(...) or a pipeline, so refuse exits the whole script.)
name_exists() {
  local n
  n="$(all_names)" || refuse "cannot read tart list"
  printf '%s\n' "$n" | grep -qixF -- "$1"
}

need_owned() { # need_owned NAME: regex and registry
  [[ "${1:-}" =~ $NAME_RE ]] || refuse "VM name: ${1:-}"
  registry_has "$1" || refuse "$1 is not in the creation registry (the skill did not create it)"
}

# check_flags SUB ARGS...: the arguments after the VM name; only the flags the skill uses, with checked values
# (tart run --dir would share a host folder into the guest; --net-bridged and --disk change its isolation).
check_flags() {
  local sub="$1"
  shift
  while [ $# -gt 0 ]; do
    case "$sub $1" in
      "run --no-audio" | "run --no-clipboard" | "set --no-display-refit") shift ;;
      "set --display")
        [[ "${2:-}" =~ ^[1-9][0-9]{2,4}x[1-9][0-9]{2,4}(pt|px)?$ ]] || refuse "--display needs WxH, WxHpt or WxHpx"
        shift 2 ;;
      "stop --timeout" | "ip --wait")
        [[ "${2:-}" =~ ^[0-9]{1,4}$ ]] || refuse "$1 needs a number of seconds"
        shift 2 ;;
      *) refuse "$sub accepts no argument or flag like: $1" ;;
    esac
  done
}

case "$sub" in
  version) exec env TART_NO_AUTO_PRUNE=1 tart --version ;;
  list) exec env TART_NO_AUTO_PRUNE=1 tart list "$@" ;;
  get)
    [[ "${1:-}" =~ ^[A-Za-z0-9] ]] || refuse "get needs a VM name first"
    exec env TART_NO_AUTO_PRUNE=1 tart get "$@" ;;
  owned)
    names="$(vm_local_names)" || refuse "cannot read tart list"
    while IFS="$(printf '\t')" read -r name kind status _; do
      [ -n "$name" ] || continue
      if printf '%s\n' "$names" | grep -qixF -- "$name"; then exists=yes; else exists=no; fi
      printf '%s\t%s\t%s\t%s\n' "$name" "$kind" "$status" "$exists"
    done <<EOF
$(registry_list)
EOF
    ;;
  pull)
    [ $# -eq 1 ] && [[ "$1" =~ $CATALOG_RE ]] || refuse "pull accepts exactly one cirruslabs macOS vanilla image: ${1:-}"
    exec env TART_NO_AUTO_PRUNE=1 tart pull "$1" ;;
  clone)
    [ $# -eq 2 ] || refuse "clone needs exactly SOURCE and NAME"
    src="$1" target="$2"
    [[ "$target" =~ $NAME_RE ]] || refuse "clone target: $target"
    if [[ "$src" =~ $CATALOG_RE ]]; then
      :
    elif [[ "$src" =~ ^brag-plus-golden-[a-z0-9-]+$ ]] && [ "$(registry_status "$src")" = ok ]; then
      :
    else
      refuse "clone source: $src"
    fi
    # Case-insensitive on tart's names, plus the real folder (APFS folds case and Unicode there).
    name_exists "$target" && refuse "clone target already exists: $target"
    [ ! -e "$TART_HOME/vms/$target" ] || refuse "clone target already exists on disk: $target"
    kind=run
    case "$target" in brag-plus-golden-*) kind=golden ;; esac
    registry_add_pending "$target" "$kind" "$src" || refuse "clone target is already registered: $target"
    rc=0
    fwd clone "$src" "$target" || rc=$?
    # A failed clone leaves the pending entry: it still marks the name as ours for cleanup.
    [ "$rc" -ne 0 ] || registry_mark_ok "$target"
    exit "$rc" ;;
  set | run | stop | ip)
    need_owned "${1:-}"
    # A pending entry is a clone that failed or is still being made: it may be deleted, never run, set or looked up.
    case "$sub" in
      stop) ;;
      *) [ "$(registry_status "$1")" = ok ] || refuse "$1 is not a finished clone (registry status: $(registry_status "$1"))" ;;
    esac
    check_flags "$sub" "${@:2}"
    exec env TART_NO_AUTO_PRUNE=1 tart "$sub" "$@" ;;
  delete)
    [ $# -eq 1 ] || refuse "delete takes exactly one name"
    [[ "$1" =~ $NAME_RE ]] || refuse "delete target: $1"
    if name_exists "$1"; then
      registry_has "$1" || refuse "$1 is not in the creation registry (the skill did not create it)"
      rc=0
      fwd delete "$1" || rc=$?
      [ "$rc" -eq 0 ] || exit "$rc"
      registry_remove "$1"
    elif registry_has "$1"; then
      echo "tartw: $1 is not present (already deleted); removing its registry entry"
      registry_remove "$1"
    else
      echo "tartw: $1 is not present and not registered; nothing to do"
    fi ;;
  *) refuse "subcommand: ${sub:-<none>}" ;;
esac
