#!/usr/bin/env bash
# Read-only host preflight for VM mode. Writes no file, changes no VM, never upgrades Tart.
# Usage: doctor.sh --data DATA --skill SKILL [--json]
# stdout (TSV): "check<TAB>status<TAB>detail" rows, then "summary<TAB>blocking=N".
#   status: ok | warn | block. --json prints {"checks":[...],"blocking":N} instead.
# Checks: host, tart, tart-home, xcode, disk, macos-vms, memory, display, lock, leftovers.
# Every tart call goes through tartw.sh and is one of version, list, get (all read-only).
# Exit: 0 no blocking row, 4 at least one (the row names the cause), 2 usage.
# A held vm lock or a registered run clone that still exists is a stop with names (RULE 0);
# this script never removes either. Bash 3.2 compatible.
set -euo pipefail

usage() {
  echo "doctor.sh: $1" >&2
  echo "usage: doctor.sh --data DATA --skill SKILL [--json]" >&2
  exit 2
}

DATA_ARG="" SKILL="" JSON=0
while [ $# -gt 0 ]; do
  case "$1" in
    --json)
      JSON=1
      shift ;;
    --data | --skill)
      [ $# -ge 2 ] || usage "missing value for $1"
      if [ "$1" = --data ]; then DATA_ARG=$2; else SKILL=$2; fi
      shift 2 ;;
    *) usage "unknown argument: $1" ;;
  esac
done
case "$DATA_ARG" in /?*) ;; *) usage "--data must be an absolute path" ;; esac
case "$SKILL" in /?*) ;; *) usage "--skill must be an absolute path" ;; esac
# --skill is accepted for the callers' sake and checked for shape only: display.js is read from this script's own
# folder (VM_LIB_DIR/../), so a pre-approved doctor call cannot make osascript run a file from a folder it names.

# shellcheck source=/dev/null
. "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"
vm_paths "$DATA_ARG"

ROWS=""
BLOCKING=0
TAB="$(printf '\t')"
row() { # row CHECK STATUS DETAIL
  ROWS="$ROWS$1$TAB$2$TAB$3"$'\n'
  [ "$2" != block ] || BLOCKING=$((BLOCKING + 1))
}

# ver_ge A B: dotted numeric versions, A >= B.
ver_ge() {
  local a1 a2 a3 b1 b2 b3
  IFS=. read -r a1 a2 a3 <<EOF
$1
EOF
  IFS=. read -r b1 b2 b3 <<EOF
$2
EOF
  a1=${a1:-0} a2=${a2:-0} a3=${a3:-0} b1=${b1:-0} b2=${b2:-0} b3=${b3:-0}
  [ "$a1" -gt "$b1" ] && return 0
  [ "$a1" -lt "$b1" ] && return 1
  [ "$a2" -gt "$b2" ] && return 0
  [ "$a2" -lt "$b2" ] && return 1
  [ "$a3" -ge "$b3" ]
}

# host
macos="$(sw_vers -productVersion 2>/dev/null || true)"
arch="$(uname -m)"
if [ "${macos%%.*}" -ge 15 ] 2>/dev/null && [ "$arch" = arm64 ]; then
  row host ok "macOS $macos on $arch"
else
  row host block "macOS 15 or newer on Apple Silicon (arm64) is required; found macOS ${macos:-unknown} on $arch"
fi

# xcode: first among the checks that could involve developer tools, so nothing opens the
# Command Line Tools install dialog before it.
if xcode_path="$(xcode-select -p 2>/dev/null)"; then
  row xcode ok "$xcode_path"
else
  row xcode block "Xcode Command Line Tools are not installed (needed to build the recorder); the skill asks before installing them"
fi

# tart
tart_ok=0
if command -v tart >/dev/null 2>&1; then
  tart_ver="$(tw version 2>/dev/null | awk 'NR == 1 { print $1 }' || true)"
  if [ -n "$tart_ver" ] && ver_ge "${tart_ver%%-*}" 2.41.0; then
    row tart ok "$tart_ver"
    tart_ok=1
  else
    row tart block "Tart 2.41.0 or newer is required; found ${tart_ver:-an unreadable version} (this script never upgrades it)"
  fi
else
  row tart block "tart is not installed"
fi

# tart-home
if [ -d "$TART_HOME" ]; then
  row tart-home ok "$TART_HOME"
else
  row tart-home warn "$TART_HOME does not exist yet (Tart creates it on first use)"
fi

# disk: the Tart home volume, or its nearest existing parent.
disk_dir="$TART_HOME"
while [ ! -d "$disk_dir" ] && [ "$disk_dir" != / ]; do disk_dir="$(dirname "$disk_dir")"; done
free_kib="$(df -k "$disk_dir" 2>/dev/null | awk 'NR == 2 { print $4 }' || true)"
if [ -n "$free_kib" ] && [ "$free_kib" -ge 0 ] 2>/dev/null; then
  free_gib=$((free_kib / 1048576))
  if [ "$free_gib" -lt 25 ]; then
    row disk block "$free_gib GiB free on the Tart home volume; at least 25 GiB are needed (60 GiB recommended)"
  elif [ "$free_gib" -lt 60 ]; then
    row disk warn "$free_gib GiB free on the Tart home volume; 60 GiB or more is recommended"
  else
    row disk ok "$free_gib GiB free on the Tart home volume"
  fi
else
  row disk warn "free space on the Tart home volume could not be read"
fi

# macos-vms: macOS guests are capped at two running at once; one slot is the skill's.
if [ "$tart_ok" = 1 ]; then
  if list_json="$(tw list --format json 2>/dev/null)"; then
    running="$(printf '%s' "$list_json" | jq -r '.[] | select((.Source // "local") == "local" and (.State == "running" or .Running == true)) | .Name')"
    mac_running=""
    count=0
    while IFS= read -r vm; do
      [ -n "$vm" ] || continue
      # list leaves OS null, so read it per running VM; an unreadable or absent OS counts as macOS (conservative).
      os="$(tw get "$vm" --format json 2>/dev/null | jq -r '.OS // "darwin"' 2>/dev/null || echo darwin)"
      if [ "$os" != linux ]; then
        count=$((count + 1))
        mac_running="$mac_running${mac_running:+, }$vm"
      fi
    done <<EOF
$running
EOF
    if [ "$count" -ge 2 ]; then
      row macos-vms block "$count macOS VMs are running ($mac_running); macOS allows two at once, stop one yourself (this skill never stops a VM it did not create)"
    else
      row macos-vms ok "$count running macOS VM(s)${mac_running:+: $mac_running}"
    fi
  else
    row macos-vms block "tart list failed"
  fi
else
  row macos-vms block "cannot count running VMs without a working Tart"
fi

# memory (warn only): free + inactive + speculative pages.
mem_gib="$(vm_stat 2>/dev/null | awk '/page size of/ { ps = $8 } /^Pages (free|inactive|speculative):/ { n += $NF + 0 } END { if (ps > 0) printf "%d", n * ps / 1073741824 }' || true)"
if [ -z "$mem_gib" ]; then
  row memory warn "free memory could not be read"
elif [ "$mem_gib" -lt 6 ]; then
  row memory warn "about $mem_gib GiB of memory is free; a macOS VM takes 8 GiB, close apps before recording"
else
  row memory ok "about $mem_gib GiB of memory is free"
fi

# display: an asleep or locked display records a black or wrong-size frame.
if disp="$(osascript -l JavaScript "$VM_LIB_DIR/../display.js" 2>/dev/null)" && printf '%s' "$disp" | jq -e . >/dev/null 2>&1; then
  why=""
  # Only an explicit awake, unlocked, on-console answer passes: null (no session dictionary) is unknown, not fine.
  [ "$(printf '%s' "$disp" | jq -r '.asleep')" = 0 ] || why="$why asleep-or-unknown"
  [ "$(printf '%s' "$disp" | jq -r '.main | if . == null then 0 else . end')" != 0 ] || why="$why no-main-display"
  [ "$(printf '%s' "$disp" | jq -r '.locked')" = false ] || why="$why locked-or-lock-state-unknown"
  [ "$(printf '%s' "$disp" | jq -r '.onConsole')" = true ] || why="$why not-on-console-or-unknown"
  if [ -n "$why" ]; then
    row display block "the display is not usable for recording:$why; wake and unlock it, and stay on the console session"
  else
    row display ok "awake and unlocked"
  fi
else
  row display block "the display state could not be read (a sandboxed shell blocks osascript); run this step outside the sandbox"
fi

# lock
if [ -d "$LOCK_DIR" ]; then
  row lock block "the vm lock is held ($LOCK_DIR): $(_lock_owner); another session may be running, or a killed one left it; check, then remove the folder yourself"
else
  row lock ok "not held"
fi

# leftovers: registered run clones that still exist.
if [ "$tart_ok" != 1 ]; then
  row leftovers block "cannot check leftover clones without a working Tart"
elif ! all_left="$(vm_leftovers)"; then
  row leftovers block "cannot list VMs to check for leftover clones"
else
  left="$(printf '%s\n' "$all_left" | awk -F'\t' '$1 == "run-clone" { printf "%s%s", sep, $2; sep = ", " }')"
  if [ -n "$left" ]; then
    row leftovers block "run clone(s) left by an earlier session: $left; inspect them and delete them yourself, this script never does"
  else
    row leftovers ok "none"
  fi
fi

if [ "$JSON" = 1 ]; then
  printf '%s' "$ROWS" | jq -R -s --argjson b "$BLOCKING" \
    '{checks: (split("\n") | map(select(length > 0) | split("\t") | {check: .[0], status: .[1], detail: .[2]})), blocking: $b}'
else
  printf '%s' "$ROWS"
  printf 'summary\tblocking=%s\n' "$BLOCKING"
fi
[ "$BLOCKING" -eq 0 ] || exit 4
