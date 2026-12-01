#!/usr/bin/env bash
# Shared helpers for the VM-mode scripts: paths, die/step, the creation registry, the vm lock,
# vm_state and the leftover check. Every tart call goes through tartw.sh (the only door to tart).
# Usage: source it, then call vm_paths DATA. Callers set -euo pipefail themselves. Bash 3.2 compatible.
#
# Paths come from the --data argument and fixed constants, never from inherited environment
# variables other than TART_HOME and HOME, so an exported VM_HOME or REGISTRY cannot redirect a write.
#
# Registry ($DATA/vm/registry.json): {"schema_version":1,"vms":[{name,kind,source,status,created}]}.
# Names are unique case-insensitively (the Tart home is on case-insensitive APFS). Writes hold a short
# registry lock directory and replace the file atomically (temp file in the same folder, then mv).
# The vm lock ($DATA/vm/locks/vm.lock/) is an atomic mkdir with an owner file; a leftover lock or run
# clone is a stop for a human, never cleaned up here (RULE 0).

# shellcheck disable=SC2016,SC2034  # single-quoted jq filters use jq variables; the GS_ scripts are read by the sourcing scripts
VM_LIB_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARTW="$VM_LIB_DIR/tartw.sh"

die() {
  echo "vm: $*" >&2
  exit 1
}
step() { echo "[vm] $*"; }

# vm_paths DATA: sets DATA, VM_HOME, REGISTRY, LOCK_DIR, REG_LOCK, RECORDER_APP and TART_HOME. Creates nothing.
vm_paths() {
  case "${1:-}" in /?*) ;; *) die "--data must be an absolute path" ;; esac
  [ "$1" != / ] || die "--data must not be the root directory"
  DATA="$1"
  VM_HOME="$DATA/vm"
  REGISTRY="$VM_HOME/registry.json"
  LOCK_DIR="$VM_HOME/locks/vm.lock"
  REG_LOCK="$VM_HOME/locks/registry.lock"
  RECORDER_APP="$VM_HOME/helpers/RecordWindow.app"
  TART_HOME="${TART_HOME:-$HOME/.tart}"
}

# tw ARGS...: run tartw.sh for the current DATA.
tw() { bash "$TARTW" --data "$DATA" "$@"; }

_now() { date -u +%Y-%m-%dT%H:%M:%SZ; }

# _reg_modify JQ_FILTER [--arg k v ...]: apply a filter to the registry under the registry lock,
# creating the file when absent. Runs in a subshell so the lock is released on any exit.
_reg_modify() {
  (
    mkdir -p "$VM_HOME/locks"
    local tries=0
    until mkdir "$REG_LOCK" 2>/dev/null; do
      tries=$((tries + 1))
      [ "$tries" -le 100 ] || die "registry lock is held ($REG_LOCK); a killed run may have left it, check no vm script runs, then remove that folder"
      sleep 0.1
    done
    trap 'rmdir "$REG_LOCK"' EXIT
    local tmp
    tmp="$(mktemp "$VM_HOME/registry.XXXXXX")"
    [ -f "$REGISTRY" ] || printf '{"schema_version":1,"vms":[]}\n' >"$REGISTRY"
    jq "$@" "$REGISTRY" >"$tmp" || { rm -f "$tmp"; die "registry write failed"; }
    mv "$tmp" "$REGISTRY"
  )
}

# registry_has NAME: 0 when the registry holds NAME (any status, any case).
registry_has() {
  [ -f "$REGISTRY" ] || return 1
  jq -e --arg n "$1" '[.vms[] | select((.name | ascii_downcase) == ($n | ascii_downcase))] | length > 0' "$REGISTRY" >/dev/null
}

# registry_status NAME: prints pending or ok; empty when absent.
registry_status() {
  [ -f "$REGISTRY" ] || return 0
  jq -r --arg n "$1" '.vms[] | select((.name | ascii_downcase) == ($n | ascii_downcase)) | .status' "$REGISTRY"
}

# registry_add_pending NAME KIND SOURCE: fails when the name exists (any case). Written before the clone starts.
registry_add_pending() {
  if registry_has "$1"; then
    echo "vm: $1 is already registered" >&2
    return 1
  fi
  _reg_modify --arg n "$1" --arg k "$2" --arg s "$3" --arg t "$(_now)" \
    '.vms += [{name: $n, kind: $k, source: $s, status: "pending", created: $t}]'
}

registry_mark_ok() {
  registry_has "$1" || die "registry_mark_ok: $1 is not registered"
  _reg_modify --arg n "$1" '.vms |= map(if (.name | ascii_downcase) == ($n | ascii_downcase) then .status = "ok" else . end)'
}

# registry_remove NAME: a second removal is a no-op with a clear message.
registry_remove() {
  if ! registry_has "$1"; then
    echo "vm: $1 not registered (nothing to remove)"
    return 0
  fi
  _reg_modify --arg n "$1" '.vms |= map(select((.name | ascii_downcase) != ($n | ascii_downcase)))'
}

# registry_list: TSV name, kind, status, source (nothing when the registry is absent).
registry_list() {
  [ -f "$REGISTRY" ] || return 0
  jq -r '.vms[] | [.name, .kind, .status, .source] | @tsv' "$REGISTRY"
}

# vm_local_names: names of local VMs (one per line) through the wrapper; fails when tart or list fails.
vm_local_names() {
  local out
  out="$(tw list --format json)" || return 1
  printf '%s' "$out" | jq -r '.[] | select((.Source // "local") == "local") | .Name'
}

# vm_state NAME: the VM's state (running, stopped, ...), or "missing" when tart's list does not have it. Non-zero with
# nothing printed when tart or jq fails: an error is never read as "does not exist". Callers compare with "= missing".
vm_state() {
  local names out
  names="$(vm_local_names)" || return 1
  grep -qixF -- "$1" <<<"$names" || { echo missing; return 0; }
  out="$(tw get "$1" --format json 2>/dev/null)" || return 1
  printf '%s' "$out" | jq -r '.State // "unknown"'
}

# vm_lock_acquire PURPOSE: atomic mkdir; fails naming the holder when the lock exists.
vm_lock_acquire() {
  mkdir -p "$VM_HOME/locks"
  if ! mkdir "$LOCK_DIR" 2>/dev/null; then
    echo "vm: busy: the vm lock is held ($LOCK_DIR): $(_lock_owner)" >&2
    return 1
  fi
  printf '%s %s %s\n' "$$" "${1:-unknown}" "$(_now)" >"$LOCK_DIR/owner"
}

_lock_owner() { cat "$LOCK_DIR/owner" 2>/dev/null || echo "no owner file"; }

# vm_lock_release: removes the lock only when this process (pid $$) holds it.
vm_lock_release() {
  [ -d "$LOCK_DIR" ] || return 0
  local pid
  pid="$(awk '{ print $1 }' "$LOCK_DIR/owner" 2>/dev/null || true)"
  if [ "$pid" != "$$" ]; then
    echo "vm: not releasing the vm lock: held by pid ${pid:-unknown}, not $$" >&2
    return 1
  fi
  rm -f "$LOCK_DIR/owner"
  rmdir "$LOCK_DIR"
}

# vm_leftovers: prints "run-clone<TAB>NAME" for each registered run clone that still exists and
# "lock<TAB>owner line" when the lock is held. Empty output means none. Always returns 0 (a
# failing tart list is a hard stop, not "no leftovers").
vm_leftovers() {
  local names name kind
  names="$(vm_local_names)" || die "cannot list VMs through tartw.sh"
  while IFS="$(printf '\t')" read -r name kind _; do
    [ -n "$name" ] || continue
    [ "$kind" = run ] || continue
    if printf '%s\n' "$names" | grep -qixF -- "$name"; then
      printf 'run-clone\t%s\n' "$name"
    fi
  done <<EOF
$(registry_list)
EOF
  if [ -d "$LOCK_DIR" ]; then
    printf 'lock\t%s\n' "$(_lock_owner)"
  fi
}

# ---- guest access and the recorder (golden.sh now; session.sh and the scene scripts later) ----------------------
# The guest is reached only with the golden's own ed25519 key and its pinned host key (private known_hosts,
# HostKeyAlias = the golden's name). A run clone shares the golden's disk, so it shares both: set GUEST_GOLDEN to
# the golden's name when addressing a clone. Once the golden has its neutral identity, set GUEST_CHECK_ID=1 and
# every call first asserts it inside the same SSH session (exit 97), so a guest that is not the Demo VM never runs
# the command. Nothing is eval'd: guest quotes each argument with %q; guest_sh takes a script on stdin.
GUEST_USER="admin"
GUEST_CHECK_ID=0
GUEST_PREAMBLE='[ "$(scutil --get ComputerName)" = Demo ] && [ -f ~/.brag-plus-guest ] || { echo "vm: the guest identity check failed" >&2; exit 97; }'
# The user's ~/.ssh/config must not reach the guest (it runs a downloaded app and arbitrary scenes): no agent,
# X11 or other forwarding, no ControlMaster socket, no ProxyCommand/ProxyJump, no LocalCommand.
SSH_HARDEN=(-F /dev/null -o ForwardAgent=no -o ForwardX11=no -o ClearAllForwardings=yes -o ControlMaster=no
  -o ControlPath=none -o ProxyCommand=none -o ProxyJump=none -o PermitLocalCommand=no)
GOPTS=()

# guest_ip VM: the address Tart reports; fails when there is none (it can be empty after a sleep).
guest_ip() {
  local ip
  ip="$(tw ip "$1" 2>/dev/null)" || return 1
  [ -n "$ip" ] || return 1
  printf '%s\n' "$ip"
}

# _guest_opts VM: sets GOPTS (key, pinned host key, no password) or fails when the identity does not exist yet.
_guest_opts() {
  local g d
  g="${GUEST_GOLDEN:-$1}"
  d="$VM_HOME/goldens/$g/ssh"
  if [ ! -f "$d/id_ed25519" ] || [ ! -s "$d/known_hosts" ]; then
    echo "vm: no pinned SSH identity for $g yet" >&2
    return 1
  fi
  GOPTS=("${SSH_HARDEN[@]}" -i "$d/id_ed25519" -o IdentitiesOnly=yes -o BatchMode=yes -o PasswordAuthentication=no
    -o KbdInteractiveAuthentication=no -o StrictHostKeyChecking=yes -o "UserKnownHostsFile=$d/known_hosts"
    -o "HostKeyAlias=$g" -o ConnectTimeout=5 -o LogLevel=ERROR)
}

# guest VM CMD ARG...: run one command in the guest (stdin is /dev/null).
guest() {
  local vm="$1" ip cmd
  shift
  ip="$(guest_ip "$vm")" || { echo "vm: $vm has no IP address" >&2; return 1; }
  _guest_opts "$vm" || return 1
  cmd="$(printf ' %q' "$@")"
  if [ "$GUEST_CHECK_ID" = 1 ]; then cmd="$GUEST_PREAMBLE"$'\n'"exec$cmd"; fi
  ssh -n "${GOPTS[@]}" "$GUEST_USER@$ip" "$cmd"
}

# guest_sh VM < script: run a script in the guest with bash -s.
guest_sh() {
  local vm="$1" ip
  ip="$(guest_ip "$vm")" || { echo "vm: $vm has no IP address" >&2; return 1; }
  _guest_opts "$vm" || return 1
  ssh "${GOPTS[@]}" "$GUEST_USER@$ip" bash -s < <(
    if [ "$GUEST_CHECK_ID" = 1 ]; then printf '%s\n' "$GUEST_PREAMBLE"; fi
    cat
  )
}

# guest_put VM LOCAL REMOTE / guest_get VM REMOTE LOCAL: REMOTE is relative to the guest home folder.
guest_put() {
  local ip
  if [ "$GUEST_CHECK_ID" = 1 ]; then guest "$1" true || return 1; fi
  ip="$(guest_ip "$1")" || return 1
  _guest_opts "$1" || return 1
  scp -q "${GOPTS[@]}" "$2" "$GUEST_USER@$ip:$3"
}
guest_get() {
  local ip
  if [ "$GUEST_CHECK_ID" = 1 ]; then guest "$1" true || return 1; fi
  ip="$(guest_ip "$1")" || return 1
  _guest_opts "$1" || return 1
  scp -q "${GOPTS[@]}" "$GUEST_USER@$ip:$2" "$3"
}

# gsvars NAME VALUE ...: prints NAME='VALUE' lines to put above a guest script. A value may hold only
# letters, digits and . _ / @ : + = space -, so nothing can break out of the single quotes.
gsvars() {
  while [ $# -ge 2 ]; do
    case "$2" in *[!A-Za-z0-9._/@:+=\ -]*) die "refusing to send an unsafe value to the guest: $1" ;; esac
    printf "%s='%s'\n" "$1" "$2"
    shift 2
  done
}

# recorder_ready: 0 when RecordWindow may record (vm_grants.py request launches it through open, reads its
# report and records the grant); 3 and the steps on stdout when not. Needs PY and SKILL from the caller.
recorder_ready() {
  "${PY:?}" -I "${SKILL:?}/scripts/vm_grants.py" request --data "$DATA"
}

# rec_snapshot TITLE OUT.png: one still of the VM window. Needs DISPLAY_W and DISPLAY_H (points). The report
# lands next to the image as OUT.json. Every path is absolute because LaunchServices starts the recorder in /.
rec_snapshot() {
  local title="$1" out="$2" r
  : "${DISPLAY_W:?}" "${DISPLAY_H:?}"
  case "$out" in /*.png) ;; *) die "rec_snapshot needs an absolute .png path" ;; esac
  r="${out%.png}.json"
  rm -f "$r"
  open -g -n -W "$RECORDER_APP" --args --snapshot --title "$title" --display "${DISPLAY_W}x${DISPLAY_H}" \
    --out "$out" --report "$r" || true
  [ "$(jq -r .status "$r" 2>/dev/null)" = ok ] \
    || die "snapshot failed: $(jq -r '.status + ": " + (.message // "-")' "$r" 2>/dev/null || echo "no report")"
  [ -s "$out" ] || die "the recorder reported ok but $out is empty"
}

# rec_start / rec_stop: record the window titled REC_TITLE into TAKE_DIR (absolute) until rec_stop sends SIGINT.
# Needs TAKE_DIR, REC_TITLE, DISPLAY_W and DISPLAY_H. open -W drops the exit code, so every result is read from
# the report JSON; the recorder's own pid file is what rec_stop signals (its parent is launchd, so a zombie
# cannot fool the poll).
rec_start() {
  : "${TAKE_DIR:?}" "${REC_TITLE:?}" "${DISPLAY_W:?}" "${DISPLAY_H:?}"
  local r="$TAKE_DIR/take.json" _ st
  rm -f "$r" "$TAKE_DIR/rec.pid"
  open -g -n -W --stdout "$TAKE_DIR/rec.out" --stderr "$TAKE_DIR/rec.err" "$RECORDER_APP" --args \
    --title "$REC_TITLE" --display "${DISPLAY_W}x${DISPLAY_H}" --out "$TAKE_DIR/take.mov" --report "$r" \
    --pidfile "$TAKE_DIR/rec.pid" &
  echo $! >"$TAKE_DIR/rec.open.pid"
  for _ in $(seq 30); do
    st="$(jq -r .status "$r" 2>/dev/null || true)"
    [ "$st" != recording ] || return 0
    [ -z "$st" ] || break # any other status is final: the recorder has exited
    sleep 0.5
  done
  [ ! -f "$TAKE_DIR/rec.pid" ] || kill "$(cat "$TAKE_DIR/rec.pid")" 2>/dev/null || true
  kill "$(cat "$TAKE_DIR/rec.open.pid")" 2>/dev/null || true
  die "recorder did not start: $(jq -r '.status + ": " + (.message // "-")' "$r" 2>/dev/null || echo "no report in 15 s")"
}

rec_stop() {
  local pid _ r="$TAKE_DIR/take.json"
  pid="$(cat "$TAKE_DIR/rec.pid")" || die "the recorder is not running (no rec.pid)"
  kill -INT "$pid"
  for _ in $(seq 60); do kill -0 "$pid" 2>/dev/null || break; sleep 0.5; done
  ! kill -0 "$pid" 2>/dev/null || die "the recorder did not finish within 30 s of SIGINT"
  wait "$(cat "$TAKE_DIR/rec.open.pid")" 2>/dev/null || true
  [ "$(jq -r .status "$r")" = ok ] || die "recorder: $(jq -r '.status + ": " + (.message // "-")' "$r")"
  [ -s "$TAKE_DIR/take.mov" ] || die "the recorder reported ok but take.mov is empty"
  rm -f "$TAKE_DIR/rec.pid" "$TAKE_DIR/rec.open.pid"
}

# ---- guest scripts shared by golden.sh, session.sh and hold.sh (each carries a '# gs:<tag>' line the test stub answers by) ----
read -r -d '' GS_READY <<'EOS' || true
# gs:ready
who | grep -q console && pgrep -x Finder >/dev/null
EOS
# The window list runs in the user's GUI session (as the golden's other JXA helpers do) so CoreGraphics sees the
# windows. JXA only: no Apple events, so no Automation prompt (unverified live, owner decision OD-1).
read -r -d '' GS_WINDOWS <<'EOS' || true
# gs:windows
uid="$(id -u)"
sudo -n launchctl asuser "$uid" sudo -n -u "#$uid" osascript -l JavaScript "$HOME/demo/windows.js"
EOS

# guest_windows VM: the guest's on-screen window list as JSON (windows.js output; read it with jq on the host).
guest_windows() { printf '%s\n' "$GS_WINDOWS" | guest_sh "$1"; }
