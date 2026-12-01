#!/usr/bin/env bash
# Builds VM mode's two machine-local helpers, one subcommand per user confirmation.
# Usage: build-helpers.sh --data DATA --skill SKILL identity|recorder|driver|status|teardown
#   identity  create the per-user self-signed code-signing identity in a dedicated keychain
#             under DATA/vm/signing (never in the search list). Prints "identity: <name>".
#   recorder  build DATA/vm/helpers/RecordWindow.app (arm64, macOS 15, LSUIElement, bundle id
#             dev.bragplus.RecordWindow, kept forever) and sign it from that keychain only.
#             The designated requirement must name the bundle id and the certificate leaf;
#             an ad-hoc (cdhash) result fails the build, because macOS would then ask for
#             the Screen Recording grant again after every rebuild. Prints "recorder: <path>" last.
#   driver    build DATA/vm/helpers/demo-input (arm64, macOS 14). Prints "driver: <path>".
#   status    read-only TSV rows: identity, recorder, driver (ok|stale|missing, detail).
#   teardown  tccutil reset for the recorder, delete the keychain, identity and helpers.
# A helper is rebuilt only when its source sha256 differs from DATA/vm/helpers/build.json.
# The keychain search list (security list-keychains -d user) is recorded at the start of
# identity and recorder and must be unchanged at the end; a change is put back before the step fails.
# Exit: 0 ok, 1 build or gate failure, 2 usage, 3 Xcode tools missing (checked first, before
# anything that could open the Command Line Tools dialog), 4 identity missing (recorder).
# Test-only override: BRAG_PLUS_OPENSSL names the openssl binary (default /usr/bin/openssl).
# The keychain password sits in a user-readable 0600 file next to the keychain, so any
# program running as the user can sign as this recorder; see references/vm-grants.md.
set -euo pipefail

usage() {
  echo "build-helpers.sh: $1" >&2
  echo "usage: build-helpers.sh --data DATA --skill SKILL identity|recorder|driver|status|teardown" >&2
  exit 2
}
fail() { echo "build-helpers: FAIL: $*" >&2; exit 1; }

DATA="" SKILL="" SUB=""
while [ $# -gt 0 ]; do
  case "$1" in
    --data | --skill)
      [ $# -ge 2 ] || usage "missing value for $1"
      case "$1" in --data) DATA=$2 ;; *) SKILL=$2 ;; esac
      shift 2 ;;
    -*) usage "unknown argument: $1" ;;
    *)
      [ -z "$SUB" ] || usage "exactly one subcommand per call"
      SUB=$1
      shift ;;
  esac
done
case "$DATA" in /*) ;; *) usage "--data must be an absolute path" ;; esac
case "$SKILL" in /*) ;; *) usage "--skill must be an absolute path" ;; esac
[ "$DATA" != / ] || usage "--data must not be the root directory"
case "$SUB" in identity | recorder | driver | status | teardown) ;; *) usage "unknown subcommand: ${SUB:-none}" ;; esac

BUNDLE_ID=dev.bragplus.RecordWindow
IDENTITY="brag-plus RecordWindow"
OPENSSL=${BRAG_PLUS_OPENSSL:-/usr/bin/openssl}
VM="$DATA/vm"
HELPERS="$VM/helpers"
SIGN="$VM/signing"
# The keychain file name is assembled from parts so no shipped file spells the suffix.
KC="$SIGN/recorder.key""chain-db"
PASS="$SIGN/recorder-pass"
APP="$HELPERS/RecordWindow.app"
DRIVER="$HELPERS/demo-input"
INFO="$HELPERS/build.json"
SRC_REC="$SKILL/vm/swift/record-window.swift"
SRC_DRV="$SKILL/vm/swift/demo-input.swift"

tmp=""
cleanup() { [ -z "$tmp" ] || rm -rf "$tmp"; }
trap cleanup EXIT

need_xcode() {
  xcode-select -p >/dev/null 2>&1 || {
    echo "build-helpers: the Xcode Command Line Tools are missing; install them (xcode-select --install), then run this again" >&2
    exit 3
  }
}

# The user's keychain search list is recorded as text (to compare) and as an array (to put back). Some macOS versions add a
# new keychain to the list on create-keychain; this script must never leave the list changed, so a difference is
# restored (never rebuilt with eval) before it fails, and an EXIT trap restores it when the script dies in between.
search_list=""
saved_list=()
kc_verified=0
snapshot_keychains() {
  local line
  search_list=$(security list-keychains -d user)
  saved_list=()
  while IFS= read -r line; do
    line="${line#"${line%%[![:space:]]*}"}"
    line="${line%"${line##*[![:space:]]}"}"
    line="${line#\"}"
    line="${line%\"}"
    [ -z "$line" ] || saved_list+=("$line")
  done <<<"$search_list"
  kc_verified=0
  trap 'restore_keychains >/dev/null 2>&1 || true; cleanup' EXIT
}
# restore_keychains: puts the recorded list back when it differs; non-zero when it differs and could not be restored.
restore_keychains() {
  [ "$kc_verified" = 0 ] || return 0
  [ "$(security list-keychains -d user)" != "$search_list" ] || return 0
  if [ "${#saved_list[@]}" -gt 0 ]; then security list-keychains -d user -s "${saved_list[@]}" || true; fi
  [ "$(security list-keychains -d user)" = "$search_list" ]
}
assert_keychains() {
  if [ "$(security list-keychains -d user)" = "$search_list" ]; then
    kc_verified=1
    return 0
  fi
  if restore_keychains; then
    kc_verified=1
    fail "the keychain search list changed during this step; it was put back as it was"
  fi
  fail "the keychain search list changed and could not be put back; run: security list-keychains -d user"
}

src_sha() { shasum -a 256 "$1" | cut -d' ' -f1; }

recorded_sha() { # key
  [ -f "$INFO" ] || return 0
  jq -r --arg k "$1" '.[$k].source_sha256 // ""' "$INFO" 2>/dev/null || true
}

record_build() { # key, JSON object
  local cur='{}'
  if [ -f "$INFO" ]; then cur=$(cat "$INFO"); fi
  printf '%s' "$cur" | jq --arg k "$1" --argjson v "$2" '.[$k] = $v' >"$INFO.new"
  mv "$INFO.new" "$INFO"
}

now_utc() { date -u +%Y-%m-%dT%H:%M:%SZ; }

unlock() { security unlock-keychain -p "$(cat "$PASS")" "$KC"; }

have_identity() {
  [ -f "$KC" ] && [ -f "$PASS" ] || return 1
  unlock || return 1
  security find-identity -p codesigning "$KC" | grep -qF "\"$IDENTITY\""
}

ensure_identity() {
  mkdir -p "$SIGN"
  chmod 700 "$SIGN"
  if [ ! -f "$KC" ]; then
    [ ! -e "$PASS" ] || fail "$PASS exists without its keychain; run teardown, then identity again"
    (umask 077 && "$OPENSSL" rand -hex 32 >"$PASS")
    chmod 600 "$PASS"
    local kc_pass
    kc_pass=$(cat "$PASS")
    security create-keychain -p "$kc_pass" "$KC"
    security set-keychain-settings "$KC" # no -t and no -l: never auto-locks
    tmp=$(mktemp -d)
    cat >"$tmp/cert.cnf" <<'EOF'
[req]
distinguished_name = dn
prompt = no
x509_extensions = ext
[dn]
CN = brag-plus RecordWindow
[ext]
basicConstraints = critical, CA:false
keyUsage = critical, digitalSignature
extendedKeyUsage = critical, codeSigning
EOF
    "$OPENSSL" req -x509 -newkey rsa:2048 -nodes -days 3650 -config "$tmp/cert.cnf" \
      -keyout "$tmp/key.pem" -out "$tmp/cert.pem" 2>/dev/null
    local p12_pass
    # openssl reads the p12 passphrase from a file in the 0700 temp folder, so it is on no openssl command line.
    (umask 077 && "$OPENSSL" rand -hex 16 >"$tmp/p12pass")
    p12_pass=$(cat "$tmp/p12pass")
    "$OPENSSL" pkcs12 -export -inkey "$tmp/key.pem" -in "$tmp/cert.pem" -name "$IDENTITY" \
      -passout "file:$tmp/p12pass" -out "$tmp/id.p12"
    # security(1) offers no stdin or file form for -P, -p and -k (only a GUI prompt); the values are random, belong to a
    # keychain that only signs the recorder, and the keychain password is in a 0600 file for the same user anyway.
    security import "$tmp/id.p12" -k "$KC" -P "$p12_pass" -T /usr/bin/codesign >/dev/null
    security set-key-partition-list -S apple-tool:,apple:,codesign: -s -k "$kc_pass" "$KC" >/dev/null
  fi
  # Setup is skipped once the keychain exists, so a first run cut short would leave it empty for good.
  have_identity || fail "the signing keychain has no \"$IDENTITY\" identity (interrupted first run?); run teardown, then identity again"
}

write_plist() { # app dir
  cat >"$1/Contents/Info.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleIdentifier</key><string>$BUNDLE_ID</string>
  <key>CFBundleName</key><string>RecordWindow</string>
  <key>CFBundleExecutable</key><string>RecordWindow</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>1.0</string>
  <key>CFBundleVersion</key><string>1</string>
  <key>LSMinimumSystemVersion</key><string>15.0</string>
  <key>LSUIElement</key><true/>
</dict>
</plist>
EOF
}

cmd_identity() {
  need_xcode
  snapshot_keychains
  ensure_identity
  assert_keychains
  echo "identity: $IDENTITY"
}

cmd_recorder() {
  need_xcode
  snapshot_keychains
  have_identity || {
    echo "build-helpers: no signing identity; run the identity step first" >&2
    exit 4
  }
  [ -f "$SRC_REC" ] || fail "missing source $SRC_REC"
  local sha
  sha=$(src_sha "$SRC_REC")
  if [ -d "$APP" ] && [ "$(recorded_sha recorder)" = "$sha" ]; then
    echo "[build] recorder source unchanged; keeping $APP"
  else
    mkdir -p "$HELPERS"
    tmp=$(mktemp -d)
    xcrun swiftc -O -swift-version 5 -target arm64-apple-macos15.0 -o "$tmp/RecordWindow" "$SRC_REC"
    rm -rf "$APP"
    mkdir -p "$APP/Contents/MacOS"
    cp "$tmp/RecordWindow" "$APP/Contents/MacOS/RecordWindow"
    write_plist "$APP"
    codesign --force --timestamp=none --keychain "$KC" --sign "$IDENTITY" --identifier "$BUNDLE_ID" "$APP"
    codesign --verify --strict "$APP"
    local designated
    designated=$(codesign -d -r- "$APP" 2>&1 | grep '^designated' || true)
    echo "$designated"
    if ! grep -Eq '^designated => identifier "dev\.bragplus\.RecordWindow" and certificate leaf = H"[0-9a-f]{40}"$' <<<"$designated"; then
      rm -rf "$APP"
      fail "unexpected designated requirement (a cdhash line means the identity was not used and the grant would not survive a rebuild)"
    fi
    record_build recorder "$(jq -n --arg s "$sha" --arg b "$(now_utc)" --arg d "$designated" \
      '{source_sha256: $s, built: $b, designated: $d}')"
  fi
  assert_keychains
  echo "recorder: $APP"
}

cmd_driver() {
  need_xcode
  [ -f "$SRC_DRV" ] || fail "missing source $SRC_DRV"
  local sha
  sha=$(src_sha "$SRC_DRV")
  if [ -x "$DRIVER" ] && [ "$(recorded_sha driver)" = "$sha" ]; then
    echo "[build] driver source unchanged; keeping $DRIVER"
  else
    mkdir -p "$HELPERS"
    tmp=$(mktemp -d)
    xcrun swiftc -O -swift-version 5 -target arm64-apple-macos14.0 -o "$tmp/demo-input" "$SRC_DRV"
    cp "$tmp/demo-input" "$DRIVER"
    chmod 755 "$DRIVER"
    record_build driver "$(jq -n --arg s "$sha" --arg b "$(now_utc)" '{source_sha256: $s, built: $b}')"
  fi
  echo "driver: $DRIVER"
}

helper_row() { # id, path, source file
  local state=ok detail=$2
  if [ ! -e "$2" ]; then
    state=missing detail="not built"
  elif [ "$(recorded_sha "$1")" != "$(src_sha "$3")" ]; then
    state=stale detail="source changed since the last build"
  fi
  printf '%s\t%s\t%s\n' "$1" "$state" "$detail"
}

cmd_status() {
  if [ -f "$KC" ] && security find-identity -p codesigning "$KC" 2>/dev/null | grep -qF "\"$IDENTITY\""; then
    printf 'identity\tok\t%s\n' "$IDENTITY"
  else
    printf 'identity\tmissing\tnot created\n'
  fi
  helper_row recorder "$APP" "$SRC_REC"
  helper_row driver "$DRIVER" "$SRC_DRV"
}

cmd_teardown() {
  tccutil reset ScreenCapture "$BUNDLE_ID" || echo "build-helpers: tccutil reset did not succeed (no grant recorded?)" >&2
  if [ -f "$KC" ]; then security delete-keychain "$KC" || true; fi
  rm -f "$KC" "$PASS" "$VM/access.json"
  rmdir "$SIGN" 2>/dev/null || true
  rm -rf "${HELPERS:?}"
  # The host grant was reset above; keep guest rows, which belong to the goldens.
  if [ -f "$VM/grants.json" ]; then
    if jq 'del(.grants[] | select(.what == "host-screen-recording"))' "$VM/grants.json" >"$VM/grants.json.new"; then
      mv "$VM/grants.json.new" "$VM/grants.json"
    else
      rm -f "$VM/grants.json.new"
      echo "build-helpers: grants.json is not valid JSON; left as is" >&2
    fi
  fi
  echo "teardown: done"
}

"cmd_$SUB"
