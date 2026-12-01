#!/usr/bin/env bash
# Read-only report of the tools a visual mode and voice need. Writes no file.
# Usage: preflight.sh --data DATA --skill SKILL --mode MODE --voice VOICE [--only id,id] [--registry FILE]
#   MODE is mockup, screenshots-web, screenshots-mac or vm; a comma list selects every listed mode.
#   --only selects exactly those ids and makes --mode/--voice optional.
# stdout (TSV): "data_dir<TAB>DATA", header "id status size label detail", one row per
# selected tool in registry order, then "summary<TAB>missing=N" (N counts rows whose
# status is missing, wrong-version or unsupported; blocked rows have a counted cause).
# status: ok | missing | wrong-version | blocked | unsupported
# Exit: 0 report printed, 1 registry unreadable or jq missing, 2 usage.
# Bash 3.2 compatible (macOS /bin/bash): no arrays, no associative arrays.
set -euo pipefail

usage() {
  echo "preflight.sh: $1" >&2
  echo "usage: preflight.sh --data DATA --skill SKILL (--mode MODE --voice VOICE | --only id,id) [--registry FILE]" >&2
  exit 2
}

DATA="" SKILL="" MODE="" VOICE="" ONLY="" REGISTRY=""
while [ $# -gt 0 ]; do
  [ $# -ge 2 ] || usage "missing value for $1"
  case "$1" in
    --data) DATA=$2 ;;
    --skill) SKILL=$2 ;;
    --mode) MODE=$2 ;;
    --voice) VOICE=$2 ;;
    --only) ONLY=$2 ;;
    --registry) REGISTRY=$2 ;;
    *) usage "unknown argument: $1" ;;
  esac
  shift 2
done
case "$DATA" in /*) ;; *) usage "--data must be an absolute path" ;; esac
case "$SKILL" in /*) ;; *) usage "--skill must be an absolute path" ;; esac
# Every helper this script runs (hf.sh, windows.js, tartw.sh, build-helpers.sh, vm_grants.py, tools.json) comes from the
# folder this script lives in, never from --skill: a pre-approved call must not run a file from a folder the caller names.
SELF="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if [ -z "$ONLY" ] && { [ -z "$MODE" ] || [ -z "$VOICE" ]; }; then
  usage "give --mode and --voice, or --only"
fi
[ -n "$REGISTRY" ] || REGISTRY="$SELF/assets/tools.json"

JQ=$(command -v jq) || { echo "preflight.sh: jq is required (macOS ships /usr/bin/jq)" >&2; exit 1; }
[ -f "$REGISTRY" ] || { echo "preflight.sh: registry not found: $REGISTRY" >&2; exit 1; }

# One record per line: id|label|needed_for|requires|size_label|method
RECORDS=$("$JQ" -r '.tools[] | [.id, .label, (.needed_for | join(",")), (.requires | join(",")), .size_label, .method] | join("|")' "$REGISTRY")

has_item() { case ",$1," in *",$2,"*) return 0 ;; esac; return 1; }
# True when the needed_for list $1 names any mode of the comma list in $MODE.
mode_needed() {
  local m
  for m in $(printf '%s' "$MODE" | tr , ' '); do
    has_item "$1" "$m" && return 0
  done
  return 1
}
field() { printf '%s\n' "$RECORDS" | awk -F'|' -v id="$1" -v n="$2" '$1 == id { print $n }'; }

if [ -n "$ONLY" ]; then
  for id in $(printf '%s' "$ONLY" | tr , ' '); do
    [ -n "$(field "$id" 1)" ] || usage "--only: not in the registry: $id"
  done
fi

# shellcheck disable=SC2016 # a jq program, not a shell expansion
JQ_FILES='.tools[] | select(.id == $id) | .files[] | [.path, .sha256] | join("|")'

# NODE_DISABLE_COMPILE_CACHE: HyperFrames' node would otherwise write a compile cache into DATA.
hf() { NODE_DISABLE_COMPILE_CACHE=1 bash "$SELF/scripts/hf.sh" --data "$DATA" "$@"; }

# version_ge A B: true when the dotted version A is at least B (numeric parts, three at most).
version_ge() {
  awk -v a="$1" -v b="$2" 'BEGIN {
    split(a, x, "."); split(b, y, ".")
    for (i = 1; i <= 3; i++) { if (x[i] + 0 > y[i] + 0) exit 0; if (x[i] + 0 < y[i] + 0) exit 1 }
    exit 0 }'
}
# helper_row NAME: "state detail" of one row of the last build-helpers.sh status report ($out).
helper_row() { printf '%s\n' "$out" | awk -F'\t' -v n="$1" '$1 == n { print $2 " " $3; exit }'; }

# Sets D_STATUS and D_DETAIL from this one tool's own probe (requires not considered).
detect() {
  local id=$1 p v major enc file want got out rec drv
  D_STATUS=ok D_DETAIL=""
  case "$id" in
    platform)
      v=$(uname -sm)
      if [ "$v" = "Darwin arm64" ]; then
        D_DETAIL="$v, jq at $JQ"
      else
        D_STATUS=unsupported D_DETAIL="$v is not supported, this skill needs macOS on Apple silicon"
      fi ;;
    homebrew | pnpm | webp | uv | whisper-cpp)
      case "$id" in
        homebrew) v=brew ;; webp) v=cwebp ;; whisper-cpp) v=whisper-cli ;; *) v=$id ;;
      esac
      if p=$(command -v "$v"); then D_DETAIL=$p; else D_STATUS=missing D_DETAIL="$v not found on PATH"; fi ;;
    node)
      if p=$(command -v node); then
        v=$(node -v 2>/dev/null || true)
        major=${v#v}
        major=${major%%.*}
        case "$major" in
          '' | *[!0-9]*) D_STATUS=wrong-version D_DETAIL="$p printed no version" ;;
          *)
            D_DETAIL="$p $v"
            [ "$major" -ge 22 ] || { D_STATUS=wrong-version; D_DETAIL="$D_DETAIL (needs 22 or newer)"; } ;;
        esac
      else
        D_STATUS=missing D_DETAIL="node not found on PATH"
      fi ;;
    ffmpeg)
      if ! p=$(command -v ffmpeg); then
        D_STATUS=missing D_DETAIL="ffmpeg not found on PATH"
      elif ! command -v ffprobe >/dev/null; then
        D_STATUS=missing D_DETAIL="ffprobe not found on PATH"
      else
        enc=$(ffmpeg -hide_banner -encoders 2>&1 || true)
        case "$enc" in
          *libx264*) D_DETAIL=$p ;;
          *) D_STATUS=wrong-version D_DETAIL="$p has no libx264 encoder" ;;
        esac
      fi ;;
    python312)
      if ! command -v uv >/dev/null; then
        D_STATUS=missing D_DETAIL="uv not found on PATH"
      elif p=$(UV_PYTHON_DOWNLOADS=never uv python find 3.12 2>/dev/null); then
        D_DETAIL=$p
      else
        D_STATUS=missing D_DETAIL="no Python 3.12 found by uv"
      fi ;;
    venv)
      if [ ! -x "$DATA/venv/bin/python" ]; then
        D_STATUS=missing D_DETAIL="no environment at $DATA/venv"
      elif "$DATA/venv/bin/python" -I -B -c 'import sys,kokoro_onnx,soundfile; assert sys.version_info[:2]==(3,12)' >/dev/null 2>&1; then
        D_DETAIL="$DATA/venv"
      else
        D_STATUS=wrong-version D_DETAIL="$DATA/venv is not Python 3.12 with kokoro_onnx and soundfile"
      fi ;;
    hyperframes)
      want=$("$JQ" -r '(.tools[] | select(.id == "hyperframes") | .version) // empty' "$REGISTRY")
      if [ ! -x "$DATA/hf/node_modules/.bin/hyperframes" ]; then
        D_STATUS=missing D_DETAIL="not installed at $DATA/hf"
      else
        got=$(hf --version 2>/dev/null || true)
        if [ -n "$want" ] && [ "$got" = "$want" ]; then
          D_DETAIL=$got
        else
          D_STATUS=wrong-version D_DETAIL="found '$got', needs $want"
        fi
      fi ;;
    chrome)
      if hf browser path >/dev/null 2>&1; then D_DETAIL="found"; else D_STATUS=missing D_DETAIL="no browser found by HyperFrames"; fi ;;
    playwright)
      want=$("$JQ" -r '(.tools[] | select(.id == "playwright") | .version) // empty' "$REGISTRY")
      p=$DATA/pw/node_modules/playwright/package.json
      if [ ! -f "$p" ]; then
        D_STATUS=missing D_DETAIL="not installed at $DATA/pw"
      else
        got=$("$JQ" -r '.version // empty' "$p" 2>/dev/null || true)
        if [ -n "$want" ] && [ "$got" = "$want" ]; then
          D_DETAIL=$got
        else
          D_STATUS=wrong-version D_DETAIL="found '$got', needs $want"
        fi
      fi ;;
    playwright-browser)
      # The revision is the one this Playwright version names; a browser of another revision does not count.
      want=$("$JQ" -r '[.browsers[] | select(.name == "chromium-headless-shell") | .revision][0] // empty' \
        "$DATA/pw/node_modules/playwright/../playwright-core/browsers.json" 2>/dev/null || true)
      case "$want" in
        '' | *[!0-9]*) D_STATUS=missing D_DETAIL="no headless shell revision found for Playwright under $DATA/pw" ;;
        *)
          file=${PLAYWRIGHT_BROWSERS_PATH:-$HOME/Library/Caches/ms-playwright}/chromium_headless_shell-$want
          if [ -f "$file/INSTALLATION_COMPLETE" ]; then
            D_DETAIL="chromium_headless_shell-$want"
          else
            D_STATUS=missing D_DETAIL="chromium_headless_shell-$want is not in the Playwright browser cache"
          fi ;;
      esac ;;
    screen-recording)
      # macOS shows another app's window title only when Screen Recording is granted; the title is never kept.
      # shellcheck disable=SC2016 # a jq program, not a shell expansion
      if osascript -l JavaScript "$SELF/scripts/windows.js" 2>/dev/null | "$JQ" -e \
        '. as $d | any($d.windows[]; .layer == 0 and .pid != $d.self_pid and (.name | type == "string" and . != ""))' \
        >/dev/null 2>&1; then
        D_DETAIL="another app's window title is readable"
      else
        D_STATUS=missing D_DETAIL="Screen Recording is not granted to the app running Claude Code"
      fi ;;
    tart)
      # Never upgraded by this skill: an older Tart is reported, the user decides. The version read
      # goes through tartw.sh (version is read-only), like every other tart call.
      want=$("$JQ" -r '(.tools[] | select(.id == "tart") | .min_version) // empty' "$REGISTRY")
      if ! p=$(command -v tart); then
        D_STATUS=missing D_DETAIL="tart not found on PATH"
      else
        got=$(bash "$SELF/scripts/vm/tartw.sh" --data "$DATA" version 2>/dev/null |
          sed -n '1s/^\([0-9][0-9]*\.[0-9][0-9]*\.[0-9][0-9]*\).*/\1/p' || true)
        if [ -z "$got" ]; then
          D_STATUS=wrong-version D_DETAIL="$p printed no version"
        elif version_ge "$got" "$want"; then
          D_DETAIL="$p $got"
        else
          D_STATUS=wrong-version D_DETAIL="$p $got, needs $want or newer"
        fi
      fi ;;
    xcode-tools)
      # xcode-select -p first: xcrun alone can open the Command Line Tools install dialog.
      if ! p=$(xcode-select -p 2>/dev/null); then
        D_STATUS=missing D_DETAIL="no Xcode or Command Line Tools selected (xcode-select -p fails)"
      elif xcrun --find swiftc >/dev/null 2>&1; then
        D_DETAIL="$p"
      else
        D_STATUS=missing D_DETAIL="$p has no swiftc"
      fi ;;
    macos-guest-image)
      want=$("$JQ" -r '(.tools[] | select(.id == "macos-guest-image") | .image) // empty' "$REGISTRY")
      # shellcheck disable=SC2016 # a jq program, not a shell expansion
      if ! out=$(bash "$SELF/scripts/vm/tartw.sh" --data "$DATA" list --format json 2>/dev/null); then
        D_STATUS=missing D_DETAIL="tart list failed"
      elif printf '%s' "$out" | "$JQ" -e --arg n "$want" 'any(.[]; .Name == $n)' >/dev/null 2>&1; then
        D_DETAIL="$want is pulled"
      else
        D_STATUS=missing D_DETAIL="$want is not pulled ($(field "$id" 5))"
      fi ;;
    vm-signing-identity | vm-helpers)
      out=$(bash "$SELF/scripts/vm/build-helpers.sh" --data "$DATA" --skill "$SELF" status 2>/dev/null || true)
      if [ "$id" = vm-signing-identity ]; then
        v=$(helper_row identity)
        case "$v" in
          ok*) D_DETAIL="signing identity present" ;;
          *) D_STATUS=missing D_DETAIL="no signing identity (${v:-no status row})" ;;
        esac
      else
        rec=$(helper_row recorder)
        drv=$(helper_row driver)
        case "$rec" in
          ok*) v=ok ;;
          *) v=no ;;
        esac
        case "$drv" in
          ok*) [ "$v" = ok ] || v=no ;;
          *) v=no ;;
        esac
        if [ "$v" = ok ]; then
          D_DETAIL="recorder and driver are built"
        else
          D_STATUS=missing D_DETAIL="recorder: ${rec:-unknown}; driver: ${drv:-unknown}"
        fi
      fi ;;
    vm-screen-recording)
      # vm_grants.py status is read-only; it exits 4 when a grant is not ok, so the exit code is ignored.
      out=$("$DATA/venv/bin/python" -I "$SELF/scripts/vm_grants.py" status --data "$DATA" --json 2>/dev/null || true)
      v=$(printf '%s' "$out" | "$JQ" -r '.rows[0] | "\(.state)|\(.next_due)"' 2>/dev/null || true)
      case "$v" in
        ok\|*) D_DETAIL="granted, next confirmation due ${v#*|}" ;;
        due\|*) D_DETAIL="granted, confirm again by ${v#*|}" ;;
        *) D_STATUS=missing D_DETAIL="Screen Recording for RecordWindow is not granted or is past due" ;;
      esac ;;
    *)
      if [ "$(field "$id" 6)" = download ]; then
        while IFS='|' read -r file want; do
          if [ ! -f "$DATA/$file" ]; then
            D_STATUS=missing D_DETAIL="absent: $file"
            break
          fi
          got=$(shasum -a 256 "$DATA/$file" | cut -d' ' -f1)
          if [ "$got" != "$want" ]; then
            D_STATUS=missing D_DETAIL="sha256 mismatch: $file"
            break
          fi
          D_DETAIL="$D_DETAIL$file "
        done < <("$JQ" -r --arg id "$id" "$JQ_FILES" "$REGISTRY")
      else
        D_STATUS=missing D_DETAIL="no detection defined for $id"
      fi ;;
  esac
}

MEMO="" # lines: id<TAB>status<TAB>detail
memo_get() { printf '%s' "$MEMO" | awk -F'\t' -v id="$1" -v n="$2" '$1 == id { print $n; exit }'; }

# Fills MEMO for id. An id that is not ok but has a requires id that is not ok is blocked.
resolve() {
  local id=$1 st dt r
  [ -z "$(memo_get "$id" 1)" ] || return 0
  detect "$id"
  st=$D_STATUS dt=$D_DETAIL
  if [ "$st" != ok ]; then
    for r in $(field "$id" 4 | tr , ' '); do
      resolve "$r"
      if [ "$(memo_get "$r" 2)" != ok ]; then
        st=blocked dt="needs $r, which is $(memo_get "$r" 2)"
        break
      fi
    done
  fi
  MEMO="$MEMO$id	$st	$dt
"
}

printf 'data_dir\t%s\n' "$DATA"
printf 'id\tstatus\tsize\tlabel\tdetail\n'
missing=0
while IFS='|' read -r id label needed requires size method; do
  : "$requires" "$method"
  if [ -n "$ONLY" ]; then
    has_item "$ONLY" "$id" || continue
  else
    has_item "$needed" all || mode_needed "$needed" || has_item "$needed" "$VOICE" || continue
  fi
  resolve "$id"
  st=$(memo_get "$id" 2)
  printf '%s\t%s\t%s\t%s\t%s\n' "$id" "$st" "$size" "$label" "$(memo_get "$id" 3)"
  case "$st" in missing | wrong-version | unsupported) missing=$((missing + 1)) ;; esac
done <<<"$RECORDS"
printf 'summary\tmissing=%s\n' "$missing"
