#!/usr/bin/env bash
# golden.sh - builds the per-app golden VM a user's demos are recorded from. Guided and resumable: it runs a
# list of steps, each one checks real state before it acts, and it stops only where macOS forces a person to
# click (grants) or where Claude must look at the screen and click (snapshot, then di). VM mode is partly manual.
# Usage: bash golden.sh --data DATA --skill SKILL [--python PY] <sub> [args]
#   plan --spec F                  read-only: name, steps, whether the image is cached, free disk
#   run  --spec F [--confirm-sha256 HEX] [--mark STEP]
#                                  run the steps until done or a stop; --mark records a Claude-driven step as
#                                  done (desktop-clicks or app-first-run) and exits; run again to continue
#   status --name N                read-back of golden.json and, when the VM is up, of the guest (no AppleScript)
#   up --name N | down --name N    start the golden under the vm lock | stop it and release the lock
#   snapshot --name N --out ABS.png  one still of the VM window (RecordWindow) plus its scale and title bar size
#   di --name N <demo-input args>  one input step in the guest, only while that golden is up under this lock
#   finish --name N                quit the app, stop the VM, record the config sha256 (also the last run step)
#   remove --name N                delete one registered golden with its keys and state; never a cached image
# Exit: 0 done (or the sub-command's result), 1 a step failed and stays pending, 2 usage or a refusal,
#   3 a helper is not built (RecordWindow, demo-input), 4 doctor blocked or the vm lock is held by something else,
#   5 RULE 0 stop: an earlier clone did not finish (nothing is deleted; the user removes it),
#   10 a person is needed (numbered steps printed), 11 hash confirmation needed (trust on first use),
#   12 a Claude-driven step is waiting (which one is printed).
# spec.json (written by Claude with the Write tool; user text lives only there): {"schema_version": 1,
#   "app": {"name", "slug", "source": {github: repo, tag, asset} | {url, sha256} | null}, "image", "display"}.
# State: DATA/vm/goldens/<name>/{spec.json, golden.json, ssh/, up.pid, tart-run.log}. Every tart call goes through
# tartw.sh (this file never calls tart and never sets the no-prune variable). The guest is reached only with the
# golden's own key and pinned host key; the image's public default password is used once, through askpass, to
# install that key, and is never logged or stored. Test-only: BRAG_PLUS_POLL_SECS shortens the wait loops.
# Bash 3.2 compatible: no heredoc sits inside a command substitution (bash 3.2 mis-parses those).
# shellcheck disable=SC2016,SC2034  # jq filters and guest scripts are single-quoted; the globals are read by lib.sh
set -euo pipefail
# shellcheck source=/dev/null
. "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"

# The published default of the cirruslabs vanilla images (a documented constant, not a secret).
IMAGE_PW="admin"
DEFAULT_IMAGE="ghcr.io/cirruslabs/macos-golden-gate-vanilla:27.2"
CATALOG_RE='^ghcr\.io/cirruslabs/macos-[a-z]+(-[a-z]+)*-vanilla(:[A-Za-z0-9._-]+|@sha256:[0-9a-f]{64})$'
NAME_RE='^brag-plus-golden-[a-z0-9-]+$'
STEP_IDS="preflight clone display up ssh-identity identity driver grants-request desktop-scripted app-install human-grants grants-verify desktop-clicks app-first-run finish"
POLL="${BRAG_PLUS_POLL_SECS:-5}"
case "$POLL" in '' | *[!0-9.]*) POLL=5 ;; esac

usage() {
  echo "golden.sh: $1" >&2
  echo "usage: golden.sh --data DATA --skill SKILL [--python PY] plan|run|status|up|down|snapshot|di|finish|remove ..." >&2
  exit 2
}
refuse2() {
  echo "golden.sh: $*" >&2
  exit 2
}

# ---- arguments ------------------------------------------------------------------------------------------------
DATA_ARG="" SKILL="" PY="" SUB=""
# The sub-command comes first in the pre-approved forms (SKILL.md) and may also follow the global options.
case "${1:-}" in plan | run | status | up | down | snapshot | di | finish | remove) SUB=$1 && shift ;; esac
while [ $# -gt 0 ]; do
  case "$1" in
    --data | --skill | --python)
      [ $# -ge 2 ] || usage "missing value for $1"
      case "$1" in --data) DATA_ARG=$2 ;; --skill) SKILL=$2 ;; *) PY=$2 ;; esac
      shift 2 ;;
    *) break ;;
  esac
done
if [ -z "$SUB" ]; then
  SUB="${1:-}"
  [ $# -eq 0 ] || shift
fi
case "$DATA_ARG" in /?*) ;; *) usage "--data must be an absolute path" ;; esac
case "$DATA_ARG" in *[[:space:]]*) usage "--data must not contain spaces" ;; esac
case "$SKILL" in /?*) ;; *) usage "--skill must be an absolute path" ;; esac
vm_paths "$DATA_ARG"
[ -n "$PY" ] || PY="$DATA/venv/bin/python"

SPEC="" CONFIRM="" MARK="" NAME="" OUT=""
case "$SUB" in
  plan | run)
    while [ $# -gt 0 ]; do
      case "$1" in
        --spec | --confirm-sha256 | --mark)
          [ $# -ge 2 ] || usage "missing value for $1"
          case "$1" in --spec) SPEC=$2 ;; --confirm-sha256) CONFIRM=$2 ;; *) MARK=$2 ;; esac
          shift 2 ;;
        *) usage "unknown argument: $1" ;;
      esac
    done
    [ -n "$SPEC" ] || usage "$SUB needs --spec FILE"
    # plan is pre-approved and read-only: it takes the spec and nothing else.
    [ "$SUB" = run ] || [ -z "$CONFIRM$MARK" ] || usage "plan takes only --spec"
    if [ -n "$CONFIRM" ]; then
      [[ "$CONFIRM" =~ ^[0-9a-fA-F]{64}$ ]] || usage "--confirm-sha256 must be 64 hex characters"
    fi
    case "$MARK" in '' | desktop-clicks | app-first-run) ;; *) usage "--mark takes desktop-clicks or app-first-run" ;; esac ;;
  status | up | down | finish | remove | snapshot | di)
    while [ $# -gt 0 ]; do
      case "$1" in
        --name)
          [ $# -ge 2 ] || usage "missing value for --name"
          NAME=$2
          shift 2 ;;
        --out)
          [ "$SUB" = snapshot ] && [ $# -ge 2 ] || usage "unexpected --out"
          OUT=$2
          shift 2 ;;
        *)
          [ "$SUB" = di ] || usage "unknown argument: $1"
          break ;;
      esac
    done
    [ -n "$NAME" ] || usage "$SUB needs --name NAME"
    [[ "$NAME" =~ $NAME_RE ]] || usage "not a golden name: $NAME"
    if [ "$SUB" = snapshot ]; then
      case "$OUT" in /?*.png) ;; *) usage "snapshot needs --out with an absolute .png path" ;; esac
    fi
    [ "$SUB" != di ] || [ $# -gt 0 ] || usage "di needs demo-input arguments" ;;
  *) usage "unknown sub-command: ${SUB:-none}" ;;
esac

# ---- the spec ---------------------------------------------------------------------------------------------------
SPEC_CHECK='
def srcerr($s):
  if $s == null then ""
  elif ($s | type) != "object" then "app.source must be null or an object"
  elif $s.kind == "github" then
    if (($s | keys) != ["asset","kind","repo","tag"]) then "a github source needs exactly kind, repo, tag and asset"
    elif ([$s.repo, $s.tag, $s.asset] | all(type == "string") | not) then "source.repo, tag and asset must be strings"
    elif ($s.repo | test("^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$") | not) then "source.repo must look like owner/name"
    elif ($s.tag | test("^[A-Za-z0-9][A-Za-z0-9._+-]{0,99}$") | not) then "source.tag must be 1 to 100 characters of letters, digits and . _ + -"
    elif ($s.asset | test("^[A-Za-z0-9][A-Za-z0-9._+ ()@-]{0,199}$") | not) then "source.asset must be a plain file name (letters, digits and . _ + - ( ) @ space)"
    else "" end
  elif $s.kind == "url" then
    if (($s | keys) != ["kind","sha256","url"]) then "a url source needs exactly kind, url and sha256"
    elif ([$s.url, $s.sha256] | all(type == "string") | not) then "source.url and sha256 must be strings"
    elif ($s.url | test("^https://[^\\s\\x00-\\x1f@]+$") | not) then "source.url must be an https URL without credentials"
    elif ($s.sha256 | test("^[0-9a-fA-F]{64}$") | not) then "source.sha256 must be 64 hex characters"
    else "" end
  else "source.kind must be github or url" end;
if type != "object" then "the spec must be a JSON object"
else
  (.app // null) as $a |
  if (((keys) - ["schema_version","app","image","display"]) | length) > 0 then "unknown key: " + (((keys) - ["schema_version","app","image","display"]) | join(", "))
  elif .schema_version != 1 then "schema_version must be 1"
  elif ($a | type) != "object" then "app must be an object"
  elif ((($a | keys) - ["name","slug","source"]) | length) > 0 then "unknown key in app: " + ((($a | keys) - ["name","slug","source"]) | join(", "))
  elif (($a.name | type) != "string") or (($a.name | length) < 1) or (($a.name | length) > 60) or ($a.name | test("[\\x00-\\x1f\\x7f]")) then "app.name must be 1 to 60 characters without control characters"
  elif (($a.slug | type) != "string") or ($a.slug | test("^[a-z0-9-]{1,24}$") | not) then "app.slug must be 1 to 24 characters of a-z, 0-9 and -"
  elif ($a | has("source") | not) then "app.source is required (an object, or null for a base golden)"
  elif srcerr($a.source) != "" then srcerr($a.source)
  elif has("image") and ((.image | type) != "string") then "image must be a string"
  elif has("display") and ((.display | type) != "string") then "display must be a string like 1280x720"
  else "" end
end'

# macos_major IMAGE: the macOS major version from the catalog release name (or a numeric tag); nothing if unknown.
macos_major() {
  local rest tag=""
  rest="${1#ghcr.io/cirruslabs/macos-}"
  case "$rest" in *:*) tag="${rest#*:}" ;; esac
  case "$rest" in
    golden-gate-*) echo 27 ;;
    tahoe-*) echo 26 ;;
    sequoia-*) echo 15 ;;
    sonoma-*) echo 14 ;;
    ventura-*) echo 13 ;;
    *) case "$tag" in [0-9]*) echo "${tag%%.*}" ;; esac ;;
  esac
}

set_paths() {
  GDIR="$VM_HOME/goldens/$NAME"
  GJ="$GDIR/golden.json"
  UP_PID_FILE="$GDIR/up.pid"
}

# load_spec FILE: validates, then sets APP_NAME SLUG SRC_KIND TAG IMAGE DSPEC DW DH MAJOR NAME GDIR GJ.
load_spec() {
  local f="$1" msg
  [ -f "$f" ] || refuse2 "cannot read the spec file: $f"
  jq -e . "$f" >/dev/null 2>&1 || refuse2 "the spec is not valid JSON"
  msg="$(jq -r "$SPEC_CHECK" "$f")"
  [ -z "$msg" ] || refuse2 "spec: $msg (fix spec.json and run again)"
  APP_NAME="$(jq -r '.app.name' "$f")"
  SLUG="$(jq -r '.app.slug' "$f")"
  SRC_KIND="$(jq -r '.app.source.kind // "none"' "$f")"
  TAG="$(jq -r '.app.source.tag // "url"' "$f")"
  IMAGE="$(jq -r --arg d "$DEFAULT_IMAGE" '.image // $d' "$f")"
  DSPEC="$(jq -r '.display // "1280x720"' "$f")"
  [[ "$IMAGE" =~ $CATALOG_RE ]] || refuse2 "spec: image must be a cirruslabs macOS vanilla image (ghcr.io/cirruslabs/macos-<name>-vanilla:<tag>), not $IMAGE"
  [[ "$DSPEC" =~ ^[0-9]{3,5}x[0-9]{3,5}$ ]] || refuse2 "spec: display must look like 1280x720 (points), not $DSPEC"
  DW="${DSPEC%x*}"
  DH="${DSPEC#*x}"
  MAJOR="$(macos_major "$IMAGE")"
  [ -n "$MAJOR" ] || refuse2 "spec: cannot tell the macOS version of $IMAGE; use a tag that starts with the version number"
  NAME="brag-plus-golden-$SLUG-$MAJOR"
  [[ "$NAME" =~ $NAME_RE ]] || refuse2 "spec: the golden name $NAME is not valid"
  set_paths
}

# load_named: for the sub-commands that take --name; the golden must be registered and have its state file.
load_named() {
  registry_has "$NAME" || refuse2 "$NAME is not a golden brag-plus created (it is not in the registry)"
  set_paths
  [ -f "$GJ" ] || refuse2 "$NAME has no golden.json; build it with golden.sh run --spec FILE"
  DSPEC="$(jq -r .display "$GJ")"
  DW="${DSPEC%x*}"
  DH="${DSPEC#*x}"
  HAS_APP="$(jq -r 'if .app == null then "no" else "yes" end' "$GJ")"
}

# ---- golden.json ------------------------------------------------------------------------------------------------
gj_write() { # gj_write JQ_ARGS...: replace golden.json atomically
  local tmp
  tmp="$(mktemp "$GDIR/golden.json.XXXXXX")"
  jq "$@" "$GJ" >"$tmp" || { rm -f "$tmp"; die "golden.json write failed"; }
  mv "$tmp" "$GJ"
}
step_status() { jq -r --arg i "$1" '.steps[] | select(.id == $i) | .status' "$GJ"; }
step_set() { # step_set ID STATUS [NOTE]
  gj_write --arg i "$1" --arg s "$2" --arg n "${3:-}" --arg t "$(_now)" \
    '.steps |= map(if .id == $i then .status = $s | .at = (if $s == "done" then $t else .at end) | .note = (if $n == "" then null else $n end) else . end)'
}
first_pending() {
  local id
  for id in $STEP_IDS; do
    if [ "$(step_status "$id")" != "done" ]; then
      echo "$id"
      return 0
    fi
  done
  return 0
}
init_golden() {
  mkdir -p "$GDIR/ssh"
  chmod 700 "$GDIR" "$GDIR/ssh"
  [ ! -f "$GJ" ] || return 0
  jq -n --arg n "$NAME" --arg img "$IMAGE" --arg d "$DSPEC" --arg ids "$STEP_IDS" --arg an "$APP_NAME" \
    --arg kind "$SRC_KIND" '{schema_version: 1, name: $n, image: $img, macos: null, display: $d, tart_version: null,
      steps: [($ids | split(" "))[] | {id: ., status: "pending", at: null, note: null}], grants: [],
      app: (if $kind == "none" then null else {name: $an, version: null, sha256: null, team_id: null, identifier: null, path: null} end),
      config_sha256: null, human_stops: 0}' >"$GJ.new"
  mv "$GJ.new" "$GJ"
}

# ---- tart helpers (always through tartw.sh) ------------------------------------------------------------------------
vm_all_names() { tw list --format json | jq -r '.[].Name'; }
# The list is captured first: grep -q closing the pipe early would make pipefail report a false "absent".
vm_exists() {
  local n
  n="$(vm_local_names)" || die "cannot list VMs through tartw.sh"
  grep -qixF -- "$1" <<<"$n"
}
vm_has_image() {
  local n
  n="$(vm_all_names)" || die "cannot list VMs through tartw.sh"
  grep -qxF -- "$1" <<<"$n"
}
vm_running() { [ "$(vm_state "$NAME")" = running ]; }
lock_purpose() { awk '{ print $2 }' "$LOCK_DIR/owner" 2>/dev/null || true; }
adopt_lock() { printf '%s %s %s\n' "$$" "golden-$NAME" "$(_now)" >"$LOCK_DIR/owner"; }
config_json() { echo "$TART_HOME/vms/$NAME/config.json"; }

run_doctor() {
  local out rc=0
  out="$(bash "$VM_LIB_DIR/doctor.sh" --data "$DATA" --skill "$SKILL" 2>&1)" || rc=$?
  if [ "$rc" -ne 0 ]; then
    echo "golden.sh: the host is not ready for VM mode:" >&2
    printf '%s\n' "$out" | awk -F'\t' '$2 == "block" { print "  - " $1 ": " $3 }' >&2
    [ "$rc" -eq 4 ] || printf '%s\n' "$out" >&2
    exit 4
  fi
}

# ---- the guest scripts (tag lines are what the test stub answers by; every script reads its own state back) ---------
read -r -d '' GS_OSVER <<'EOF' || true
# gs:osver
sw_vers -productVersion
EOF
read -r -d '' GS_BOOTSTRAP <<'EOF' || true
# gs:bootstrap
set -euo pipefail
sudo -n true
sudo -n sh -c 'rm -f /etc/ssh/ssh_host_*'
sudo -n ssh-keygen -A >/dev/null
mkdir -p ~/.ssh && chmod 700 ~/.ssh
printf '%s\n' "$PUB" >> ~/.ssh/authorized_keys
chmod 600 ~/.ssh/authorized_keys
cat /etc/ssh/ssh_host_ed25519_key.pub
EOF
read -r -d '' GS_LOCKDOWN <<'EOF' || true
# gs:lockdown
set -euo pipefail
printf '%s\n' "$PUB" > ~/.ssh/authorized_keys.new
chmod 600 ~/.ssh/authorized_keys.new
mv ~/.ssh/authorized_keys.new ~/.ssh/authorized_keys
[ "$(grep -c . ~/.ssh/authorized_keys)" = 1 ] || { echo "authorized_keys does not hold exactly one key" >&2; exit 1; }
# sshd keeps the first value it reads, hence 000-. macOS starts sshd per connection, so the next login sees it.
printf 'PasswordAuthentication no\nKbdInteractiveAuthentication no\n' | sudo -n tee /etc/ssh/sshd_config.d/000-brag-plus.conf >/dev/null
sudo -n /usr/sbin/sshd -t
echo lockdown=ok
EOF
read -r -d '' GS_IDENTITY <<'EOF' || true
# gs:identity
set -euo pipefail
sudo -n scutil --set ComputerName Demo
sudo -n scutil --set HostName demo
sudo -n scutil --set LocalHostName demo
sudo -n dscl . -create "/Users/$(id -un)" RealName Demo
printf '%s\n' "$GOLDEN" > ~/.brag-plus-guest
grep -qxF "PROMPT='%1~ %# '" ~/.zshrc 2>/dev/null || printf '%s\n' "PROMPT='%1~ %# '" >> ~/.zshrc
EOF
read -r -d '' GS_IDENTITY_CHECK <<'EOF' || true
# gs:identity-check
echo "ComputerName=$(scutil --get ComputerName)"
echo "HostName=$(scutil --get HostName)"
echo "LocalHostName=$(scutil --get LocalHostName)"
echo "RealName=$(id -F)"
echo "marker=$(cat ~/.brag-plus-guest 2>/dev/null)"
echo "prompt=$(grep -cxF "PROMPT='%1~ %# '" ~/.zshrc 2>/dev/null || true)"
EOF
read -r -d '' GS_DESKTOP <<'EOF' || true
# gs:desktop
set -euo pipefail
for k in AutomaticCheckEnabled AutomaticDownload CriticalUpdateInstall ConfigDataInstall AutomaticallyInstallMacOSUpdates; do
  sudo -n defaults write /Library/Preferences/com.apple.SoftwareUpdate "$k" -bool false
done
sudo -n defaults write /Library/Preferences/com.apple.commerce AutoUpdate -bool false
defaults write com.apple.WindowManager StandardHideWidgets -bool true
defaults write com.apple.WindowManager StageManagerHideWidgets -bool true
defaults write com.apple.dock show-recents -bool false
killall Dock || true
EOF
read -r -d '' GS_DESKTOP_CHECK <<'EOF' || true
# gs:desktop-check
r() { defaults read "$@" 2>/dev/null || echo unset; }
echo "widgets_standard=$(r com.apple.WindowManager StandardHideWidgets)"
echo "widgets_stage=$(r com.apple.WindowManager StageManagerHideWidgets)"
echo "dock_recents=$(r com.apple.dock show-recents)"
echo "su_check=$(r /Library/Preferences/com.apple.SoftwareUpdate AutomaticCheckEnabled)"
echo "su_download=$(r /Library/Preferences/com.apple.SoftwareUpdate AutomaticDownload)"
echo "su_critical=$(r /Library/Preferences/com.apple.SoftwareUpdate CriticalUpdateInstall)"
echo "su_config=$(r /Library/Preferences/com.apple.SoftwareUpdate ConfigDataInstall)"
echo "su_macos=$(r /Library/Preferences/com.apple.SoftwareUpdate AutomaticallyInstallMacOSUpdates)"
echo "store_update=$(r /Library/Preferences/com.apple.commerce AutoUpdate)"
EOF
read -r -d '' GS_WALLPAPER <<'EOF' || true
# gs:wallpaper
WALL="$HOME/Pictures/brag-plus-wallpaper-E6E6E2.png"
uid="$(id -u)"
got="$(sudo -n launchctl asuser "$uid" sudo -n -u "#$uid" osascript -l JavaScript "$HOME/brag-plus-setup/wallpaper.js" "$WALL" 2>/dev/null || true)"
bad="$(printf '%s\n' "$got" | grep -vxF "$WALL" || true)"
if [ -n "$got" ] && [ -z "$bad" ]; then echo wallpaper=ok; else echo "wallpaper=not-set"; fi
EOF
read -r -d '' GS_APP_INSTALL <<'EOF' || true
# gs:app-install
set -euo pipefail
cd ~/brag-plus-setup
MP=/tmp/brag-plus-app-mount
if [ "$EXT" = dmg ]; then
  hdiutil attach -nobrowse -readonly -mountpoint "$MP" app.dmg >/dev/null
  trap 'hdiutil detach "$MP" >/dev/null 2>&1 || true' EXIT
else
  rm -rf "$MP"; mkdir -p "$MP"
  ditto -x -k app.zip "$MP"
fi
n="$(find "$MP" -maxdepth 1 -name '*.app' | wc -l | tr -d ' ')"
[ "$n" = 1 ] || { echo "expected exactly one .app in the release, found $n" >&2; exit 1; }
APP="$(find "$MP" -maxdepth 1 -name '*.app' -print | head -n 1)"
base="$(basename "$APP")"
case "$base" in *[!A-Za-z0-9\ ._+-]*) echo "unsupported characters in the app name" >&2; exit 1 ;; esac
ditto "$APP" "/Applications/$base"
if [ "$EXT" = dmg ]; then hdiutil detach "$MP" >/dev/null; trap - EXIT; else rm -rf "$MP"; fi
rm -f "app.$EXT"
/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister -f "/Applications/$base"
echo "app=$base"
EOF
read -r -d '' GS_APP_VERIFY <<'EOF' || true
# gs:app-verify
A="/Applications/$APP"
if codesign --verify --deep --strict "$A" >/dev/null 2>&1; then echo codesign=ok; else echo codesign=fail; fi
cs="$(codesign -dv "$A" 2>&1 || true)"
echo "team=$(printf '%s\n' "$cs" | sed -n 's/^TeamIdentifier=//p')"
echo "identifier=$(printf '%s\n' "$cs" | sed -n 's/^Identifier=//p')"
P="$A/Contents/Info.plist"
echo "version=$(plutil -extract CFBundleShortVersionString raw -o - "$P" 2>/dev/null || true)"
echo "minos=$(plutil -extract LSMinimumSystemVersion raw -o - "$P" 2>/dev/null || true)"
echo "guestos=$(sw_vers -productVersion)"
EOF
read -r -d '' GS_APP_REMOVE <<'EOF' || true
# gs:app-remove
rm -rf "/Applications/$APP"
EOF
read -r -d '' GS_TCC_RESET <<'EOF' || true
# gs:tcc-reset
tccutil reset All "$ID" >/dev/null 2>&1 || true
EOF
read -r -d '' GS_APP_QUIT <<'EOF' || true
# gs:app-quit
uid="$(id -u)"
sudo -n launchctl asuser "$uid" sudo -n -u "#$uid" osascript -l JavaScript "$HOME/brag-plus-setup/quit.js" "$ID" 2>/dev/null || echo quit=error
EOF
read -r -d '' GS_STATUS <<'EOF' || true
# gs:status
echo "guest ComputerName: $(scutil --get ComputerName 2>/dev/null || echo unset)"
echo "guest macOS: $(sw_vers -productVersion)"
echo "guest apps: $(ls /Applications | grep -v '^\.' | paste -sd, -)"
EOF
# NSWorkspace only: no Apple events, so no Automation prompt (research A8, unverified live).
read -r -d '' JS_WALLPAPER <<'EOF' || true
ObjC.import("AppKit");
function run(argv) {
  var url = $.NSURL.fileURLWithPath(argv[0]);
  var ws = $.NSWorkspace.sharedWorkspace;
  var screens = $.NSScreen.screens;
  var out = [];
  for (var i = 0; i < screens.count; i++) {
    var s = screens.objectAtIndex(i);
    ws.setDesktopImageURLForScreenOptionsError(url, s, $({}), $());
    out.push(ObjC.unwrap(ws.desktopImageURLForScreen(s).path));
  }
  return out.join("\n");
}
EOF
read -r -d '' JS_QUIT <<'EOF' || true
ObjC.import("AppKit");
function run(argv) {
  var find = function () { return $.NSRunningApplication.runningApplicationsWithBundleIdentifier(argv[0]); };
  var apps = find();
  for (var i = 0; i < apps.count; i++) { apps.objectAtIndex(i).terminate; }
  for (var n = 0; n < 20 && find().count > 0; n++) { $.NSThread.sleepForTimeInterval(0.5); }
  return find().count === 0 ? "quit=ok" : "quit=timeout";
}
EOF

# send SCRIPT [NAME VALUE ...]: the script text with its variable lines on top, for guest_sh or guest_pw_sh.
send() {
  local s="$1"
  shift
  gsvars "$@"
  printf '%s\n' "$s"
}

# ---- reaching the guest before and after the key is installed -------------------------------------------------------
# guest_pw_sh < script: password login with the image default, through a one-time askpass script. Used only to
# wait for the first boot and to install our key; the host key record is the one scanned at first boot.
guest_pw_sh() {
  local ip askdir rc=0
  ip="$(guest_ip "$NAME")" || { echo "vm: $NAME has no IP address" >&2; return 1; }
  askdir="$(mktemp -d)"
  chmod 700 "$askdir"
  printf '#!/bin/sh\nprintf "%%s\\n" %s\n' "$IMAGE_PW" >"$askdir/askpass"
  chmod 700 "$askdir/askpass"
  SSH_ASKPASS="$askdir/askpass" SSH_ASKPASS_REQUIRE=force DISPLAY="" ssh "${SSH_HARDEN[@]}" -o PreferredAuthentications=password \
    -o PubkeyAuthentication=no -o NumberOfPasswordPrompts=1 -o StrictHostKeyChecking=yes \
    -o "UserKnownHostsFile=$GDIR/ssh/bootstrap_hostkey" -o "HostKeyAlias=$NAME" -o ConnectTimeout=5 \
    -o LogLevel=ERROR "$GUEST_USER@$ip" bash -s || rc=$?
  rm -rf "$askdir"
  return "$rc"
}
# guest_any_sh < script: key login once the host key is pinned, password login before.
guest_any_sh() {
  if [ -s "$GDIR/ssh/known_hosts" ]; then guest_sh "$NAME"; else guest_pw_sh; fi
}

bootstrap_record() {
  local f="$GDIR/ssh/bootstrap_hostkey" ip i
  [ ! -s "$f" ] || return 0
  ip="$(guest_ip "$NAME")" || die "$NAME has no IP address"
  for _ in $(seq 1 60); do
    if ssh-keyscan -t ed25519 "$ip" >"$f.tmp" 2>/dev/null && [ -s "$f.tmp" ]; then
      # ssh-keyscan prints "# host:22 SSH-2.0-..." comment lines before the key on current macOS.
      awk -v a="$NAME" '!/^#/ && NF >= 3 { print a, $2, $3; exit }' "$f.tmp" >"$f"
      rm -f "$f.tmp"
      [ ! -s "$f" ] || return 0
    fi
    sleep "$POLL"
  done
  rm -f "$f.tmp"
  die "no SSH host key from $ip after 5 minutes"
}

wait_console() {
  local i rc
  for _ in $(seq 1 60); do
    rc=0
    printf '%s\n' "$GS_READY" | guest_any_sh >/dev/null 2>&1 || rc=$?
    [ "$rc" != 0 ] || return 0
    [ "$rc" != 97 ] || die "the guest identity check failed for $NAME (it is not the Demo VM)"
    sleep "$POLL"
  done
  die "$NAME had no GUI session after 5 minutes"
}

# ---- the VM under the vm lock -------------------------------------------------------------------------------------------
UP_OK=0
up_abort() {
  trap '' HUP INT TERM
  tw stop "$NAME" >/dev/null 2>&1 || true
  rm -f "$UP_PID_FILE"
  vm_lock_release || true
}

start_vm() {
  run_doctor
  vm_lock_acquire "golden-$NAME" || exit 4
  trap up_abort EXIT
  trap 'exit 130' HUP INT TERM
  mkdir -p "$GDIR"
  # The window opens on this Mac (never headless, never VNC). HUP is ignored so the VM outlives this shell.
  ( trap '' HUP; tw run "$NAME" --no-audio --no-clipboard ) >"$GDIR/tart-run.log" 2>&1 </dev/null &
  echo $! >"$UP_PID_FILE"
  disown 2>/dev/null || true
  step "waiting for $NAME to get an IP address"
  tw ip "$NAME" --wait 180 >/dev/null || die "$NAME got no IP address in 180 s"
  bootstrap_record
  wait_console
  trap - EXIT HUP INT TERM
}

ensure_up() {
  [ "$UP_OK" = 0 ] || return 0
  local state purpose pid owner
  state="$(vm_state "$NAME")" || die "cannot read the state of $NAME from tart"
  if [ -d "$LOCK_DIR" ]; then
    purpose="$(lock_purpose)"
    if [ "$purpose" != "golden-$NAME" ]; then
      echo "golden.sh: the vm lock is held by something else ($(_lock_owner)); finish or clean up that run first" >&2
      exit 4
    fi
    # A live owner is another golden.sh (a start in progress): its lock is never taken over.
    owner="$(awk '{ print $1 }' "$LOCK_DIR/owner" 2>/dev/null || true)"
    if ! [[ "$owner" =~ ^[0-9]+$ ]] || { [ "$owner" != "$$" ] && kill -0 "$owner" 2>/dev/null; }; then
      echo "golden.sh: another golden.sh (pid ${owner:-unknown}) holds the vm lock for $NAME; wait for it to finish, then run again" >&2
      exit 4
    fi
    pid="$(cat "$UP_PID_FILE" 2>/dev/null || true)"
    if [ "$state" = running ] && [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then
      adopt_lock
      wait_console
      UP_OK=1
      return 0
    fi
    [ "$state" != running ] || { echo "golden.sh: $NAME is running but its runner is gone; stop it yourself, then run again" >&2; exit 4; }
    # The one automatic release, and only with all of it proven: the lock's purpose is this golden, its owner process
    # is dead (checked above), the VM is stopped and its runner is gone. Anything less stops and reports.
    if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then
      echo "golden.sh: the runner of $NAME (pid $pid) is still alive although the VM is not running; check it yourself, then run again" >&2
      exit 4
    fi
    step "releasing the stale vm lock of $NAME (owner pid $owner is gone, the VM is stopped)"
    adopt_lock
    vm_lock_release
    rm -f "$UP_PID_FILE"
  elif [ "$state" = running ]; then
    echo "golden.sh: $NAME is running but not under golden.sh; stop it yourself, then run again" >&2
    exit 4
  fi
  start_vm
  UP_OK=1
}

# stop_vm: guest sync, stop through the wrapper, wait for the runner, confirm stopped, release the lock.
stop_vm() {
  local pid _
  guest "$NAME" sync || echo "golden.sh: warning: the guest sync failed; unwritten guest data may be lost" >&2
  tw stop "$NAME" --timeout 60
  pid="$(cat "$UP_PID_FILE" 2>/dev/null || true)"
  if [ -n "$pid" ]; then
    for _ in $(seq 1 180); do kill -0 "$pid" 2>/dev/null || break; sleep 0.5; done
    ! kill -0 "$pid" 2>/dev/null || die "the VM runner (pid $pid) is still alive after the stop"
  fi
  [ "$(vm_state "$NAME")" = stopped ] || die "$NAME did not stop"
  rm -f "$UP_PID_FILE"
  if [ -d "$LOCK_DIR" ] && [ "$(lock_purpose)" = "golden-$NAME" ]; then
    adopt_lock
    vm_lock_release
  fi
}

# ---- steps ----------------------------------------------------------------------------------------------------------------
step_preflight() { run_doctor; }

step_clone() {
  local status
  if registry_has "$NAME"; then
    status="$(registry_status "$NAME")"
    if vm_exists "$NAME"; then
      [ "$status" != ok ] || return 0
    fi
    # A pending entry is a clone that failed or one that is still being made by another golden.sh: nothing here can
    # prove which, so nothing is deleted. The user checks and removes it (tartw.sh deletes only registered names).
    echo "golden.sh: RULE 0: the clone of $NAME is not usable (registry status ${status:-unknown}, VM $(vm_exists "$NAME" && echo present || echo absent)); it may still be running in another golden.sh. Nothing was deleted. Tell the user; once they have checked that no golden.sh is running, they remove it with: bash $VM_LIB_DIR/tartw.sh --data $DATA delete $NAME" >&2
    exit 5
  fi
  if ! vm_has_image "$IMAGE"; then
    step "downloading $IMAGE (about 30 to 35 GB; this takes a while)"
    tw pull "$IMAGE"
  fi
  tw clone "$IMAGE" "$NAME"
}

display_ok() {
  local cfg
  cfg="$(config_json)"
  jq -e --argjson w "$DW" --argjson h "$DH" '.display.width == $w and .display.height == $h' "$cfg" >/dev/null 2>&1 \
    && jq -e '[.. | objects | to_entries[] | select(.key | test("refit"; "i")) | .value] == [false]' "$cfg" >/dev/null 2>&1
}
step_display() {
  local s
  if display_ok; then return 0; fi
  s="$(vm_state "$NAME")" || die "cannot read the state of $NAME from tart"
  [ "$s" = stopped ] || die "$NAME is $s; the display can only be set while it is stopped (golden.sh down)"
  tw set "$NAME" --display "${DSPEC}pt" --no-display-refit
  display_ok || die "$NAME does not have a $DSPEC display with refit off after setting it"
}

step_up() {
  local v
  ensure_up
  v="$(printf '%s\n' "$GS_OSVER" | guest_any_sh | tr -d '\r')" || die "could not read the macOS version of $NAME"
  [ -n "$v" ] || die "$NAME reported no macOS version"
  gj_write --arg m "$v" --arg t "$(tw version)" '.macos = $m | .tart_version = $t'
}

step_ssh_identity() {
  local key="$GDIR/ssh/id_ed25519" kh="$GDIR/ssh/known_hosts" pub newkey out ip
  [ -f "$key" ] || ssh-keygen -q -t ed25519 -N '' -f "$key" -C "brag-plus $NAME"
  chmod 600 "$key"
  pub="$(cat "$key.pub")"
  [[ "$pub" =~ ^ssh-ed25519\ [A-Za-z0-9+/=]+(\ [A-Za-z0-9._\ -]*)?$ ]] || die "unexpected public key text in $key.pub"
  if [ ! -s "$kh" ]; then
    bootstrap_record
    # One trusted password session: new host keys (the image's are public), our key, nothing else.
    newkey="$(send "$GS_BOOTSTRAP" PUB "$pub" | guest_pw_sh | tail -n 1)" \
      || die "the first SSH session in $NAME failed (sudo may need the admin password; see golden.sh status)"
    [[ "$newkey" =~ ^ssh-ed25519\ [A-Za-z0-9+/=]+ ]] || die "unexpected host key output from $NAME: $newkey"
    printf '%s %s\n' "$NAME" "$(cut -d' ' -f1,2 <<<"$newkey")" >"$kh.tmp"
    mv "$kh.tmp" "$kh"
  fi
  guest "$NAME" true || die "the new host key is not in use yet: run golden.sh down, golden.sh up, then run again"
  out="$(send "$GS_LOCKDOWN" PUB "$pub" | guest_sh "$NAME")" || die "could not turn off SSH password login in $NAME"
  grep -qx 'lockdown=ok' <<<"$out" || die "the SSH lock-down in $NAME did not report ok"
  # Prove it: a login with no key must be refused with nothing but publickey on offer.
  ip="$(guest_ip "$NAME")" || die "$NAME has no IP address"
  if out="$(env -u SSH_ASKPASS -u SSH_ASKPASS_REQUIRE ssh "${SSH_HARDEN[@]}" -o PubkeyAuthentication=no \
    -o PreferredAuthentications=password,keyboard-interactive -o BatchMode=yes -o "HostKeyAlias=$NAME" \
    -o "UserKnownHostsFile=$kh" -o StrictHostKeyChecking=yes -o ConnectTimeout=5 "$GUEST_USER@$ip" true 2>&1)"; then
    die "a login with no key got into $NAME: password login is still on"
  fi
  grep -qF 'Permission denied (publickey).' <<<"$out" || die "sshd in $NAME still offers more than a key: $out"
  guest "$NAME" true || die "the golden's own key no longer gets into $NAME"
}

step_identity() {
  local out k v kv
  send "$GS_IDENTITY" GOLDEN "$NAME" | guest_sh "$NAME" || die "setting the neutral identity in $NAME failed"
  out="$(printf '%s\n' "$GS_IDENTITY_CHECK" | guest_sh "$NAME")" || die "could not read the identity back from $NAME"
  for kv in ComputerName=Demo HostName=demo LocalHostName=demo RealName=Demo "marker=$NAME" prompt=1; do
    k="${kv%%=*}"
    v="${kv#*=}"
    grep -qxF -- "$k=$v" <<<"$out" || die "identity read-back: $k is not $v in $NAME ($(grep -- "^$k=" <<<"$out" || echo unset))"
  done
}

step_driver() {
  local drv="$VM_HOME/helpers/demo-input" want got
  if [ ! -x "$drv" ]; then
    echo "golden.sh: the input driver is not built ($drv); run build-helpers.sh driver first" >&2
    exit 3
  fi
  want="$(shasum -a 256 "$drv" | cut -d' ' -f1)"
  guest "$NAME" mkdir -p demo
  guest_put "$NAME" "$drv" demo/demo-input
  guest "$NAME" chmod 755 demo/demo-input
  got="$(guest "$NAME" shasum -a 256 demo/demo-input | cut -d' ' -f1)"
  [ "$got" = "$want" ] || die "the driver in $NAME hashes to $got, the built one to $want; nothing was run"
}

step_grants_request() {
  local rc=0
  if [ ! -d "$RECORDER_APP" ]; then
    echo "golden.sh: RecordWindow is not built ($RECORDER_APP); run build-helpers.sh recorder first" >&2
    exit 3
  fi
  # The first request adds RecordWindow to the Screen Recording list (switched off); denied is expected.
  "$PY" -I "$SKILL/scripts/vm_grants.py" request --data "$DATA" >/dev/null || rc=$?
  case "$rc" in 0 | 3) ;; *) die "vm_grants.py request failed (exit $rc)" ;; esac
  # Posting an event is what lists sshd-keygen-wrapper under Accessibility; exit 3 is expected until it is on.
  rc=0
  guest "$NAME" ./demo/demo-input check >/dev/null 2>&1 || rc=$?
  case "$rc" in 0 | 3) ;; *) die "demo-input check failed in $NAME (exit $rc)" ;; esac
}

step_desktop_scripted() {
  local out png k v kv want
  printf '%s\n' "$GS_DESKTOP" | guest_sh "$NAME" || die "the desktop settings failed in $NAME"
  out="$(printf '%s\n' "$GS_DESKTOP_CHECK" | guest_sh "$NAME")" || die "could not read the desktop settings back from $NAME"
  for kv in widgets_standard=1 widgets_stage=1 dock_recents=0; do
    k="${kv%%=*}"
    want="${kv#*=}"
    grep -qxF -- "$k=$want" <<<"$out" || die "desktop read-back: $k is not $want in $NAME ($(grep -- "^$k=" <<<"$out" || echo unset))"
  done
  # macOS 27 keeps rewriting some of these keys; the read-back decides, and a key that will not hold is a note, not a stop.
  for k in su_check su_download su_critical su_config su_macos store_update; do
    v="$(sed -n "s/^$k=//p" <<<"$out")"
    [ "$v" = 0 ] || echo "golden.sh: note: $k reads '$v' in $NAME (macOS may keep this one on); it is not a recording problem"
  done
  # A solid wallpaper made here (rgb24 keeps the colour exact) and set through NSWorkspace in the console user's
  # session, so no Automation prompt is raised.
  png="$GDIR/wallpaper-E6E6E2.png"
  [ -s "$png" ] || ffmpeg -v error -f lavfi -i "color=c=0xE6E6E2:s=3200x1800,format=rgb24" -frames:v 1 "$png"
  [ -s "$png" ] || die "could not generate the wallpaper"
  printf '%s\n' "$JS_WALLPAPER" >"$GDIR/wallpaper.js"
  guest "$NAME" mkdir -p Pictures brag-plus-setup
  guest_put "$NAME" "$png" Pictures/brag-plus-wallpaper-E6E6E2.png
  guest_put "$NAME" "$GDIR/wallpaper.js" brag-plus-setup/wallpaper.js
  # Right after login the desktop may not take it yet (seen live on 27.2), so try a few times.
  for _ in 1 2 3 4 5 6; do
    out="$(printf '%s\n' "$GS_WALLPAPER" | guest_sh "$NAME")" || die "setting the wallpaper failed in $NAME"
    ! grep -qx 'wallpaper=ok' <<<"$out" || break
    sleep "$POLL"
  done
  grep -qx 'wallpaper=ok' <<<"$out" || die "the wallpaper did not read back as set in $NAME; set it in the VM window (System Settings, Wallpaper, Colors) and say so"
}

step_app_install() {
  local ext dl tagsafe spec_tmp rc=0 res file sha base got pin out team ident ver minos guestos d
  local args=()
  [ "$SRC_KIND" != none ] || { step "no app in this golden (base golden)"; return 0; }
  tagsafe="$(printf '%s' "$TAG" | tr -c 'A-Za-z0-9._-' '_')"
  dl="$VM_HOME/downloads/$SLUG-$tagsafe.$$"
  mkdir -p "$VM_HOME/downloads"
  spec_tmp="$GDIR/release-spec.json"
  jq -c '.app.source' "$GDIR/spec.json" >"$spec_tmp"
  args=(fetch --spec "$spec_tmp" --out "$dl")
  pin="$(jq -r '.app.sha256 // empty' "$GJ")"
  [ -z "$pin" ] || args+=(--pin "$pin")
  [ -z "$CONFIRM" ] || args+=(--confirm-sha256 "$CONFIRM")
  res="$("$PY" -I "$SKILL/scripts/vm_release.py" "${args[@]}")" || rc=$?
  if [ "$rc" -eq 11 ]; then
    sha="$(jq -r .sha256 <<<"$res")"
    echo "golden.sh: the release publishes no checksum, so nothing can vouch for the download."
    echo "golden.sh: computed sha256 $sha"
    echo "golden.sh: show it to the user; if they confirm that exact hash, run again with --confirm-sha256 $sha"
    exit 11
  fi
  [ "$rc" -eq 0 ] || die "the release download failed (vm_release.py exit $rc); nothing was copied to the guest"
  file="$(jq -r .file <<<"$res")"
  sha="$(jq -r .sha256 <<<"$res")"
  base="$(basename "$file")"
  case "$base" in
    *.dmg) ext=dmg ;;
    *.zip) ext=zip ;;
    *) die "only .dmg and .zip releases are supported, not $base" ;;
  esac
  guest "$NAME" mkdir -p brag-plus-setup
  guest_put "$NAME" "$file" "brag-plus-setup/app.$ext"
  got="$(guest "$NAME" shasum -a 256 "brag-plus-setup/app.$ext" | cut -d' ' -f1)"
  if [ "$got" != "$sha" ]; then
    guest "$NAME" rm -f "brag-plus-setup/app.$ext" || true
    die "the file in the guest hashes to $got but the host computed $sha; nothing was installed"
  fi
  # The disk image is opened only inside the guest.
  out="$(send "$GS_APP_INSTALL" EXT "$ext" | guest_sh "$NAME")" || die "installing the app in $NAME failed"
  base="$(sed -n 's/^app=//p' <<<"$out" | tail -n 1)"
  [[ "$base" =~ ^[A-Za-z0-9\ ._+-]+\.app$ ]] || die "unexpected app name from the guest: $base"
  out="$(send "$GS_APP_VERIFY" APP "$base" | guest_sh "$NAME")" || die "could not verify the app in $NAME"
  team="$(sed -n 's/^team=//p' <<<"$out" | head -n 1)"
  ident="$(sed -n 's/^identifier=//p' <<<"$out" | head -n 1)"
  ver="$(sed -n 's/^version=//p' <<<"$out" | head -n 1)"
  minos="$(sed -n 's/^minos=//p' <<<"$out" | head -n 1)"
  guestos="$(sed -n 's/^guestos=//p' <<<"$out" | head -n 1)"
  d=""
  if ! grep -qx 'codesign=ok' <<<"$out"; then
    d="codesign --verify --deep --strict failed for $base in the guest"
  elif [ -z "$team" ] || [ "$team" = "not set" ]; then
    d="$base has no Team ID, so its signature cannot be pinned; VM mode needs a signed release"
  elif ! [[ "$ident" =~ ^[A-Za-z0-9.-]+$ ]]; then
    d="$base reported an unusable bundle identifier: $ident"
  elif [ -n "$(jq -r '.app.team_id // empty' "$GJ")" ] && [ "$(jq -r .app.team_id "$GJ")" != "$team" ]; then
    d="the Team ID of this release ($team) differs from the one pinned for this golden ($(jq -r .app.team_id "$GJ")); a swapped release is not installed"
  elif [ -n "$minos" ] && [ "$(printf '%s\n%s\n' "$minos" "$guestos" | sort -V | head -n 1)" != "$minos" ]; then
    d="$base needs macOS $minos or newer, but the golden runs macOS $guestos"
  fi
  if [ -n "$d" ]; then
    send "$GS_APP_REMOVE" APP "$base" | guest_sh "$NAME" || true
    die "$d; the copy was removed from /Applications"
  fi
  send "$GS_TCC_RESET" ID "$ident" | guest_sh "$NAME" || die "could not reset the permissions of $ident in $NAME"
  gj_write --arg v "$ver" --arg s "$sha" --arg t "$team" --arg i "$ident" --arg p "/Applications/$base" \
    '.app.version = $v | .app.sha256 = $s | .app.team_id = $t | .app.identifier = $i | .app.path = $p'
  for d in "$VM_HOME/downloads/$SLUG-$tagsafe."*; do
    if [ -d "$d" ]; then rm -rf -- "$d"; fi
  done
  return 0
}

print_human_steps() {
  cat <<EOF
golden.sh: a person is needed here; macOS only lets a person switch these on.
  1. On this Mac: System Settings, Privacy and Security, Screen and System Audio Recording, turn on RecordWindow, choose Later if asked to quit and reopen.
  2. In the VM window (the Demo desktop): System Settings, Privacy and Security, Device Control and Data Access (called Accessibility before macOS 27), turn on sshd-keygen-wrapper (if it is not listed: plus button, Command-Shift-G, /usr/libexec/sshd-keygen-wrapper, Open). The admin password is $IMAGE_PW (the published default of this image).
  3. Say done.
If the app raised a privacy prompt of its own, switch that on in the VM window too before you say done.
EOF
}

grants_ok() {
  guest "$NAME" ./demo/demo-input check >/dev/null 2>&1 || return 1
  "$PY" -I "$SKILL/scripts/vm_grants.py" request --data "$DATA" >/dev/null 2>&1 || return 1
}
step_human_grants() {
  if grants_ok; then return 0; fi
  if [ "$(step_status human-grants)" != human ]; then gj_write '.human_stops += 1'; fi
  step_set human-grants human "waiting for the user"
  print_human_steps
  exit 10
}

step_grants_verify() {
  local rows
  grants_ok || die "the grants no longer check out; run golden.sh run again"
  "$PY" -I "$SKILL/scripts/vm_grants.py" record-guest --data "$DATA" --golden "$NAME" >/dev/null \
    || die "vm_grants.py record-guest failed"
  rows="$("$PY" -I "$SKILL/scripts/vm_grants.py" status --data "$DATA" --json --golden "$NAME" || true)"
  [ -n "$rows" ] || die "vm_grants.py status printed nothing"
  gj_write --argjson r "$rows" '.grants = [$r.rows[] | select(.state == "ok") | {what: .what, granted_on: .granted_on}]'
}

# claude_step ID TEXT: the step waits for Claude (snapshot, di, snapshot, then --mark); exit 12.
claude_step() {
  step_set "$1" pending "waiting for Claude"
  echo "golden.sh: step $1 waits for Claude (the VM is up; use golden.sh snapshot, then golden.sh di; never click a privacy prompt):"
  echo "  $2"
  echo "golden.sh: when it is done and confirmed by a snapshot: golden.sh run --spec FILE --mark $1"
  exit 12
}
step_desktop_clicks() {
  claude_step desktop-clicks "turn Do Not Disturb on with no end time, dismiss first-boot windows and banners, leave the desktop empty and solid."
}
step_app_first_run() {
  [ "$HAS_APP" = yes ] || { step "no app in this golden (base golden)"; return 0; }
  claude_step app-first-run "open the app once, handle its first-run windows and preferences; a privacy prompt is the user's to answer in the VM window."
}

step_finish() {
  local state sha id out
  state="$(vm_state "$NAME")" || die "cannot read the state of $NAME from tart"
  if [ "$state" = running ]; then
    ensure_up
    id="$(jq -r '.app.identifier // empty' "$GJ")"
    if [ -n "$id" ]; then
      printf '%s\n' "$JS_QUIT" >"$GDIR/quit.js"
      guest "$NAME" mkdir -p brag-plus-setup
      guest_put "$NAME" "$GDIR/quit.js" brag-plus-setup/quit.js
      out="$(send "$GS_APP_QUIT" ID "$id" | guest_sh "$NAME")" || die "could not ask the app to quit in $NAME"
      grep -qx 'quit=ok' <<<"$out" || die "the app did not quit within 10 s in $NAME; quit it in the VM window and run again"
    fi
    stop_vm
  elif [ "$state" != stopped ]; then
    die "$NAME is ${state:-missing}; cannot finish"
  fi
  sha="$(shasum -a 256 "$(config_json)" | cut -d' ' -f1)"
  gj_write --arg s "$sha" '.config_sha256 = $s'
}

needs_guest() {
  case "$1" in
    ssh-identity | identity | driver | grants-request | desktop-scripted | app-install | human-grants | grants-verify | desktop-clicks | app-first-run) return 0 ;;
  esac
  return 1
}

run_steps() {
  local id
  for id in $STEP_IDS; do
    [ "$(step_status "$id")" != "done" ] || continue
    [ "$(step_status identity)" != "done" ] || GUEST_CHECK_ID=1
    if needs_guest "$id"; then ensure_up; fi
    "step_${id//-/_}"
    [ "$id" != identity ] || GUEST_CHECK_ID=1
    step_set "$id" "done"
  done
}

# ---- sub-commands --------------------------------------------------------------------------------------------------------
cmd_plan() {
  local cached="no" reg="no" ex="no" free
  load_spec "$SPEC"
  if vm_has_image "$IMAGE"; then cached="yes"; fi
  if registry_has "$NAME"; then reg="yes"; fi
  if vm_exists "$NAME"; then ex="yes"; fi
  free="$(df -Pk "$HOME" | awk 'NR == 2 { printf "%.0f", $4 / 1048576 }')"
  echo "golden: $NAME"
  echo "app: $APP_NAME ($(jq -c '.app.source' "$SPEC"))"
  echo "image: $IMAGE (cached on this Mac: $cached; if not, the download is about 30 to 35 GB)"
  echo "display: $DSPEC points"
  echo "registered: $reg; exists in tart: $ex"
  echo "free disk: about $free GB (a golden needs room for the image twice plus 20 GB)"
  echo "steps: $STEP_IDS"
}

cmd_run() {
  local first
  load_spec "$SPEC"
  if ! registry_has "$NAME"; then
    if vm_exists "$NAME" || [ -e "$TART_HOME/vms/$NAME" ]; then
      refuse2 "a VM named $NAME already exists but brag-plus did not create it (it is not in the registry); pick another slug in the spec, or remove or rename that VM yourself"
    fi
  fi
  if [ -f "$GDIR/spec.json" ] && ! cmp -s "$SPEC" "$GDIR/spec.json"; then
    refuse2 "$NAME was built from a different spec; use a new slug for a different build, or golden.sh remove --name $NAME first"
  fi
  if [ -n "$MARK" ]; then
    [ -f "$GJ" ] || refuse2 "nothing to mark: $NAME has no golden.json yet; run golden.sh run first"
    first="$(first_pending)"
    [ "$first" = "$MARK" ] || refuse2 "cannot mark $MARK: the next step is ${first:-none (all done)}"
    step_set "$MARK" "done" "confirmed by Claude"
    echo "golden.sh: $MARK marked done; run golden.sh run again to continue"
    return 0
  fi
  mkdir -p "$VM_HOME"
  init_golden
  cmp -s "$SPEC" "$GDIR/spec.json" || cp "$SPEC" "$GDIR/spec.json"
  HAS_APP="yes"
  [ "$SRC_KIND" != none ] || HAS_APP="no"
  if [ -z "$(first_pending)" ]; then
    echo "golden.sh: $NAME is already complete"
    return 0
  fi
  run_steps
  echo "golden.sh: $NAME is done"
}

cmd_status() {
  local s
  load_named
  s="$(vm_state "$NAME" 2>/dev/null)" || s="unknown (tart could not be read)"
  echo "golden: $NAME"
  jq -r '"image: \(.image)   macOS: \(.macos // "unknown")   display: \(.display)   tart: \(.tart_version // "unknown")"' "$GJ"
  echo "vm: $s   registered: $(registry_status "$NAME")"
  jq -r 'if .app == null then "app: none (base golden)" else "app: \(.app.name) version \(.app.version // "-") team \(.app.team_id // "-") id \(.app.identifier // "-") sha256 \(.app.sha256 // "-")" end' "$GJ"
  echo "steps:"
  jq -r '.steps[] | "  \(.id)\t\(.status)\t\(.at // "-")\t\(.note // "")"' "$GJ"
  jq -r '.grants[] | "grant: \(.what) \(.granted_on)"' "$GJ"
  echo "human stops: $(jq -r .human_stops "$GJ")   config sha256: $(jq -r '.config_sha256 // "not recorded"' "$GJ")"
  echo "next: $(first_pending)"
  if [ -d "$LOCK_DIR" ] && [ "$(lock_purpose)" = "golden-$NAME" ] && [ "$s" = running ]; then
    [ "$(step_status identity)" != "done" ] || GUEST_CHECK_ID=1
    printf '%s\n' "$GS_STATUS" | guest_any_sh || true
  fi
  return 0
}

# need_up: this golden is up under the vm lock.
need_up() {
  if [ ! -d "$LOCK_DIR" ] || [ "$(lock_purpose)" != "golden-$NAME" ] || ! vm_running; then
    refuse2 "$NAME is not up under golden.sh; start it with golden.sh up --name $NAME"
  fi
  [ "$(step_status identity)" != "done" ] || GUEST_CHECK_ID=1
  return 0
}

cmd_up() {
  load_named
  ensure_up
  echo "golden.sh: $NAME is up at $(guest_ip "$NAME"); stop it with golden.sh down --name $NAME"
}

cmd_down() {
  load_named
  need_up
  adopt_lock
  stop_vm
  echo "golden.sh: $NAME is stopped"
}

cmd_snapshot() {
  load_named
  need_up
  DISPLAY_W="$DW"
  DISPLAY_H="$DH"
  rec_snapshot "$NAME" "$OUT"
  echo "snapshot: $OUT"
  jq -c '{scale, titlebar_px, content_px, output_px, display_pt}' "${OUT%.png}.json"
  echo "guest points = image pixels divided by scale; subtract the title bar (titlebar_px) from y first"
}

cmd_di() {
  load_named
  need_up
  guest "$NAME" ./demo/demo-input "$@"
}

cmd_finish() {
  local first
  load_named
  first="$(first_pending)"
  case "$first" in
    finish | "") ;;
    *) refuse2 "cannot finish $NAME: the next step is $first (golden.sh run --spec FILE)" ;;
  esac
  [ "$(step_status identity)" != "done" ] || GUEST_CHECK_ID=1
  step_finish
  step_set finish "done"
  echo "golden.sh: $NAME is finished and stopped; config sha256 $(jq -r .config_sha256 "$GJ")"
}

cmd_remove() {
  local kind cache kb
  registry_has "$NAME" || refuse2 "$NAME is not a golden brag-plus created (it is not in the registry); nothing was touched"
  kind="$(registry_list | awk -F'\t' -v n="$NAME" 'tolower($1) == tolower(n) { print $2 }')"
  [ "$kind" = golden ] || refuse2 "$NAME is registered as a $kind, not a golden; nothing was touched"
  set_paths
  if [ -d "$LOCK_DIR" ] && [ "$(lock_purpose)" = "golden-$NAME" ]; then
    echo "golden.sh: $NAME is up under golden.sh; stop it first (golden.sh down --name $NAME)" >&2
    exit 4
  fi
  if vm_running; then
    echo "golden.sh: $NAME is running; stop it first (golden.sh down --name $NAME)" >&2
    exit 4
  fi
  tw delete "$NAME"
  rm -rf -- "${VM_HOME:?}/goldens/$NAME"
  if [ -f "$VM_HOME/grants.json" ]; then
    jq --arg n "$NAME" '.grants |= map(select((.what == "guest-accessibility" and .subject == $n) | not))' \
      "$VM_HOME/grants.json" >"$VM_HOME/grants.json.new" && mv "$VM_HOME/grants.json.new" "$VM_HOME/grants.json"
  fi
  echo "golden.sh: removed $NAME with its keys and state"
  cache="$TART_HOME/cache/OCIs"
  kb="$(du -sk "$cache" 2>/dev/null | cut -f1 || true)"
  echo "golden.sh: the downloaded image cache ($((${kb:-0} / 1048576)) GB at $cache) is shared with your other VMs and was not touched; remove it yourself if you want the space"
}

"cmd_$SUB" "$@"
