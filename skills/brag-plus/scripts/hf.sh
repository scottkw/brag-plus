#!/usr/bin/env bash
# The only way brag-plus scripts call the pinned HyperFrames binary.
# Usage: hf.sh --data DATA <subcommand> [args...]
# Exit codes: 0 ok (or the tool's own code), 2 usage, 3 HyperFrames not installed.
set -euo pipefail

if [ "${1:-}" != "--data" ] || [ -z "${2:-}" ]; then
  echo "usage: hf.sh --data DATA <subcommand> [args...]" >&2
  exit 2
fi
DATA=$2
shift 2
case "$DATA" in
  /*) ;;
  *) echo "hf.sh: --data must be an absolute path" >&2; exit 2 ;;
esac

# Allowlist: no sign-in, no events, no telemetry subcommands. Anything that downloads
# or installs (browser ensure, tts, transcribe's runtime install) is refused here, in
# code, unless install.sh set BRAG_PLUS_INSTALLING=1 after the user confirmed that tool.
# SKILL.md pre-approves this wrapper with a wildcard, so prose alone cannot enforce it.
args=("$@")
case "${1:-}" in
  check | snapshot | render | doctor | --version) ;;
  transcribe)
    # Without this flag transcribe would brew-install whisper-cpp itself.
    has_flag=0
    for a in "$@"; do [ "$a" != --no-runtime-install ] || has_flag=1; done
    [ "$has_flag" -eq 1 ] || args+=(--no-runtime-install) ;;
  tts | browser)
    if [ "${BRAG_PLUS_INSTALLING:-}" != 1 ] && { [ "$1" = tts ] || [ "${2:-}" != path ]; }; then
      echo "hf.sh: '$*' downloads or installs software; only install.sh may run it, after the user confirms" >&2
      exit 2
    fi ;;
  *) echo "hf.sh: subcommand not allowed: ${1:-<none>}" >&2; exit 2 ;;
esac

BIN="$DATA/hf/node_modules/.bin/hyperframes"
if [ ! -x "$BIN" ]; then
  echo "hf.sh: HyperFrames is not installed at the data dir (missing $BIN)" >&2
  exit 3
fi

export HYPERFRAMES_NO_TELEMETRY=1
export HYPERFRAMES_NO_UPDATE_CHECK=1
export HYPERFRAMES_CACHE_DIR="$DATA/hf-cache"
export HYPERFRAMES_PYTHON="$DATA/venv/bin/python"
exec "$BIN" "${args[@]}"
