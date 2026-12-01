#!/usr/bin/env bash
# Installs exactly one tool from the registry, then verifies it with preflight.sh.
# Usage: install.sh --data DATA --skill SKILL [--registry FILE] <id>
# Exit: 0 installed and verified, 1 install or verification failed, 2 usage or unknown id,
#       3 cannot be installed automatically (prints the manual step),
#       4 a requires id is not ok (names it).
# Methods: none, manual, brew, uv-python, venv, hyperframes, playwright, playwright-browser,
# grant (prints the Screen Recording steps and exits 3), download, browser, and the VM mode
# methods tart-image (tartw.sh pull of the row's catalog image), vm-identity (build-helpers.sh
# identity), vm-helpers (build-helpers.sh recorder, then driver) and vm-grant (vm_grants.py
# request; exit 3 is passed through). Each VM row is its own call, so each gets its own yes.
# A Tart the user already has is never touched: the brew method for tart exits 3 when tart exists.
# Install commands are fixed per method below. tools.json supplies data only (formula
# name, version, file list), read with jq and validated, never evaluated as shell.
# No privilege escalation, no download piped into a shell, no tool installs itself.
set -euo pipefail

usage() {
  echo "install.sh: $1" >&2
  echo "usage: install.sh --data DATA --skill SKILL [--registry FILE] <id>" >&2
  exit 2
}
step() { echo "[install] $*"; }
fail() { echo "install.sh: $*" >&2; exit 1; }

DATA="" SKILL="" REGISTRY="" ID=""
while [ $# -gt 0 ]; do
  case "$1" in
    --data | --skill | --registry)
      [ $# -ge 2 ] || usage "missing value for $1"
      case "$1" in --data) DATA=$2 ;; --skill) SKILL=$2 ;; *) REGISTRY=$2 ;; esac
      shift 2 ;;
    -*) usage "unknown argument: $1" ;;
    *)
      [ -z "$ID" ] || usage "exactly one tool id per call"
      ID=$1
      shift ;;
  esac
done
case "$DATA" in /*) ;; *) usage "--data must be an absolute path" ;; esac
case "$SKILL" in /*) ;; *) usage "--skill must be an absolute path" ;; esac
[ -n "$ID" ] || usage "exactly one tool id per call"
[ -n "$REGISTRY" ] || REGISTRY="$SKILL/assets/tools.json"
[ "$DATA" != / ] || usage "--data must not be the root directory"

command -v jq >/dev/null || fail "jq is required (macOS ships /usr/bin/jq)"
[ -f "$REGISTRY" ] || fail "registry not found: $REGISTRY"

# Refuse anything that is not a registry id before anything else runs.
case "$ID" in *[!a-z0-9-]*) usage "not in the registry: $ID" ;; esac
REC=$(jq -c --arg id "$ID" '.tools[] | select(.id == $id)' "$REGISTRY")
[ -n "$REC" ] || usage "not in the registry: $ID"
rec() { printf '%s' "$REC" | jq -r "$1"; }
METHOD=$(rec '.method')
LABEL=$(rec '.label')
REQUIRES=$(rec '.requires | join(",")')

PREFLIGHT="$SKILL/scripts/preflight.sh"
preflight() { bash "$PREFLIGHT" --data "$DATA" --skill "$SKILL" --registry "$REGISTRY" --only "$1"; }
# First row of a preflight report whose status is not ok, as "id is status: detail".
first_not_ok() { printf '%s\n' "$1" | awk -F'\t' 'NR > 2 && $1 != "summary" && $2 != "ok" { print $1 " is " $2 ": " $5; exit }'; }

if [ -n "$REQUIRES" ]; then
  step "checking prerequisites: $REQUIRES"
  # Status comes from preflight itself: a failure (unknown id, unreadable registry)
  # must stop here, not read as "no bad row".
  out=$(preflight "$REQUIRES") || fail "prerequisite check failed for: $REQUIRES"
  bad=$(first_not_ok "$out")
  if [ -n "$bad" ]; then
    echo "install.sh: cannot install $ID, a prerequisite is not ready: $bad" >&2
    exit 4
  fi
fi

CURRENT_PART=""
VENV_OLD=""
cleanup() {
  local rc=$?
  if [ "$rc" -ne 0 ] && [ -n "$CURRENT_PART" ]; then rm -f "$CURRENT_PART"; fi
  # A failed venv install puts the previous environment back (it is moved aside, not deleted).
  if [ "$rc" -ne 0 ] && [ -n "$VENV_OLD" ] && [ -d "$VENV_OLD" ]; then
    rm -rf "${DATA:?}/venv"
    mv "$VENV_OLD" "$DATA/venv"
  fi
}
trap cleanup EXIT
trap 'exit 130' INT TERM

sha256_of() { shasum -a 256 "$1" | cut -d' ' -f1; }

case "$METHOD" in
  none)
    echo "$LABEL cannot be installed by this skill. This version needs macOS on Apple silicon." >&2
    exit 3 ;;
  manual)
    echo "$LABEL is never installed automatically. Install it yourself from $(rec '.manual_url') and run the check again." >&2
    exit 3 ;;
  brew)
    formula=$(rec '.formula')
    # A formula name, or owner/tap/name for a third-party tap; nothing else (no dots-only parts, no paths).
    formula_re='^([a-z0-9][a-z0-9._-]*/[a-z0-9][a-z0-9._-]*/)?[a-z0-9@][a-z0-9@+._-]*$'
    [[ $formula =~ $formula_re ]] || fail "refusing formula name: $formula"
    if [ "$ID" = tart ] && command -v tart >/dev/null; then
      echo "install.sh: Tart is already installed ($(command -v tart)); upgrade Tart yourself if you want; this skill works with $(rec '.min_version') or newer" >&2
      exit 3
    fi
    step "brew install $formula"
    HOMEBREW_NO_AUTO_UPDATE=1 HOMEBREW_NO_INSTALL_UPGRADE=1 brew install "$formula" ;;
  uv-python)
    step "uv python install 3.12"
    env -u UV_PYTHON_DOWNLOADS uv python install 3.12 ;;
  venv)
    mkdir -p "$DATA"
    if [ -d "$DATA/venv" ]; then
      step "setting the old environment aside until the new one is verified"
      rm -rf "${DATA:?}/venv.old"
      mv "$DATA/venv" "$DATA/venv.old"
      VENV_OLD="$DATA/venv.old"
    fi
    step "creating the Python 3.12 environment (uv's own Python downloads stay off)"
    UV_PYTHON_DOWNLOADS=never uv venv --python 3.12 "$DATA/venv"
    step "installing the hash-locked, wheels-only requirements"
    UV_PYTHON_DOWNLOADS=never uv pip install --python "$DATA/venv/bin/python" \
      --require-hashes --only-binary :all: -r "$SKILL/assets/kokoro-requirements.lock" ;;
  hyperframes)
    version=$(rec '.version')
    version_re='^[0-9]+\.[0-9]+\.[0-9]+$'
    [[ $version =~ $version_re ]] || fail "refusing HyperFrames version: $version"
    mkdir -p "$DATA/hf"
    # Hand-written: pnpm's own init command would pick the directory name and add fields we do not want.
    [ -f "$DATA/hf/package.json" ] || printf '{"name":"brag-plus-hyperframes","private":true}\n' >"$DATA/hf/package.json"
    step "pnpm add hyperframes@$version (install scripts disabled)"
    pnpm --dir "$DATA/hf" add "hyperframes@$version" --ignore-scripts ;;
  playwright)
    version=$(rec '.version')
    version_re='^[0-9]+\.[0-9]+\.[0-9]+$'
    [[ $version =~ $version_re ]] || fail "refusing Playwright version: $version"
    mkdir -p "$DATA/pw"
    [ -f "$DATA/pw/package.json" ] || printf '{"name":"brag-plus-playwright","private":true}\n' >"$DATA/pw/package.json"
    step "pnpm add playwright@$version (install scripts disabled)"
    pnpm --dir "$DATA/pw" add "playwright@$version" --ignore-scripts ;;
  playwright-browser)
    # Playwright's own installer, headless shell only. --no-remove keeps browsers other
    # Playwright versions on this computer still use (install otherwise deletes unused ones).
    step "playwright install --only-shell chromium"
    node "$DATA/pw/node_modules/playwright/cli.js" install --only-shell --no-remove chromium ;;
  grant)
    cat >&2 <<EOF
$LABEL cannot be switched on by a script. Steps:
  1. Open System Settings, Privacy and Security, Screen and System Audio Recording.
  2. Turn on the app that runs Claude Code (Terminal, iTerm, Warp or the Claude app).
  3. Quit that app and open it again; the grant applies only to a new start.
  4. macOS asks again after some weeks; then confirm the same switch again.
EOF
    open "x-apple.systempreferences:com.apple.preference.security?Privacy_ScreenCapture" || true
    exit 3 ;;
  download)
    # shellcheck disable=SC2016 # a jq program, not a shell expansion
    files=$(rec '.files[] | [.path, .url, .sha256] | join("|")')
    while IFS='|' read -r path url want; do
      case "$path" in
        '' | /* | *..* | *[!A-Za-z0-9._/-]*) fail "refusing file path in the registry: $path" ;;
      esac
      case "$url" in https://*) ;; *) fail "refusing non-https url for $path" ;; esac
      case "$want" in *[!0-9a-f]* | '') fail "bad sha256 for $path" ;; esac
      [ "${#want}" -eq 64 ] || fail "bad sha256 for $path"
      dest="$DATA/$path"
      if [ -f "$dest" ] && [ "$(sha256_of "$dest")" = "$want" ]; then
        step "$path already present and verified"
        continue
      fi
      mkdir -p "$(dirname "$dest")"
      CURRENT_PART="$dest.part"
      step "downloading $path"
      curl --proto '=https' -fL --retry 2 -C - -o "$CURRENT_PART" "$url"
      got=$(sha256_of "$CURRENT_PART")
      if [ "$got" != "$want" ]; then
        rm -f "$CURRENT_PART"
        CURRENT_PART=""
        fail "sha256 mismatch for $path (got $got), download deleted"
      fi
      mv "$CURRENT_PART" "$dest"
      CURRENT_PART=""
    done <<<"$files" ;;
  browser)
    step "hyperframes browser ensure"
    BRAG_PLUS_INSTALLING=1 bash "$SKILL/scripts/hf.sh" --data "$DATA" browser ensure ;;
  tart-image)
    image=$(rec '.image')
    step "pulling $image ($(rec '.size_label'))"
    # tartw.sh refuses anything but a cirruslabs macOS vanilla catalog image.
    bash "$SKILL/scripts/vm/tartw.sh" --data "$DATA" pull "$image" ;;
  vm-identity)
    step "creating the signing identity (its own keychain under $DATA/vm/signing)"
    bash "$SKILL/scripts/vm/build-helpers.sh" --data "$DATA" --skill "$SKILL" identity ;;
  vm-helpers)
    step "building RecordWindow"
    bash "$SKILL/scripts/vm/build-helpers.sh" --data "$DATA" --skill "$SKILL" recorder
    step "building the demo input helper"
    bash "$SKILL/scripts/vm/build-helpers.sh" --data "$DATA" --skill "$SKILL" driver ;;
  vm-grant)
    rc=0
    "$DATA/venv/bin/python" -I "$SKILL/scripts/vm_grants.py" request --data "$DATA" || rc=$?
    # 3 is the manual step (the steps were printed); anything else non-zero is a failure.
    [ "$rc" -ne 3 ] || exit 3
    [ "$rc" -eq 0 ] || fail "vm_grants.py request exited $rc" ;;
  *) fail "unknown install method: $METHOD" ;;
esac

step "verifying $ID"
report=$(preflight "$ID")
bad=$(first_not_ok "$report")
[ -z "$bad" ] || fail "installed but not verified: $bad"
if [ -n "$VENV_OLD" ]; then
  rm -rf "$VENV_OLD"
  VENV_OLD=""
fi
step "$ID is installed and verified"
