#!/usr/bin/env bash
# tartw.sh - every state-changing tart call in the Linux spike goes through here.
# Reference for the Phase 5 VM safety layer; spike-only, never shipped.
set -euo pipefail

NAME_RE='^brag-plus-spike-[a-z0-9-]+$'
# Cleanup-only exception: the pulled OCI cache entry of the spike image (tag or digest form).
OCI_RE='^ghcr\.io/cirruslabs/ubuntu(:24\.04|@sha256:[0-9a-f]{64})$'

refuse() { echo "tartw: refuse $*" >&2; exit 2; }

sub="${1:-}"
[[ $# -gt 0 ]] && shift

# Flags that lose the window the recorder captures, or share disks with other VMs.
for a in "$@"; do
  case "$a" in
    --vnc*|--no-graphics|--stacked) refuse "flag $a" ;;
  esac
done

case "$sub" in
  clone)  # tart clone <source> <name>; the target (second argument) must be namespaced
    [[ "${2:-}" =~ $NAME_RE ]] || refuse "clone target: ${2:-}"
    TART_NO_AUTO_PRUNE=1 exec tart clone "$@" ;;
  delete) # tart delete accepts several names: every positional must be allowed
    [[ $# -ge 1 ]] || refuse "delete without a name"
    for a in "$@"; do
      [[ "$a" == -* ]] && refuse "delete flag $a"
      [[ "$a" =~ $NAME_RE || "$a" =~ $OCI_RE ]] || refuse "delete target: $a"
    done
    TART_NO_AUTO_PRUNE=1 exec tart delete "$@" ;;
  set|run|ip|exec|stop)
    [[ "${1:-}" =~ $NAME_RE ]] || refuse "VM name: ${1:-}"
    TART_NO_AUTO_PRUNE=1 exec tart "$sub" "$@" ;;
  list)   TART_NO_AUTO_PRUNE=1 exec tart list "$@" ;;
  *)      refuse "subcommand: $sub" ;;
esac
