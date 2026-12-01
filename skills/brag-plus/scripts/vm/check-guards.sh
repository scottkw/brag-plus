#!/usr/bin/env bash
# Proves the VM safety layer offline (VM-08): a stub `tart` first on PATH, a temp HOME and a temp DATA, so no
# real Tart call runs and no VM is touched. Every other host command the scripts could reach is a stub that
# logs and fails. Fixtures use generic foreign names; the log proves foreign VMs are only ever read.
# Leaves the repo and the real ~/.tart as it found them.
# Usage: bash check-guards.sh   (prints "check-guards: OK" last)
# shellcheck disable=SC2016  # the single-quoted jq filters use jq variables, not shell ones
set -euo pipefail
VM_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARTW="$VM_DIR/tartw.sh"

fail() {
  echo "check-guards: FAIL: $*" >&2
  exit 1
}
ok() { echo "ok: $*"; }

T="$(mktemp -d)"
trap 'rm -rf "$T"' EXIT
mkdir -p "$T/bin" "$T/home/.tart/vms" "$T/data"

# Stub tart: logs argv plus whether TART_NO_AUTO_PRUNE was set; fakes list/get/--version from the STUB_LIST
# file ("name state [os]" per line); clone and delete edit that file; STUB_FAIL_CLONE=1 makes clone fail.
cat >"$T/bin/tart" <<'EOF'
#!/usr/bin/env bash
echo "tart $* # NO_PRUNE=${TART_NO_AUTO_PRUNE+set}" >>"$STUB_LOG"
entries() {
  jq -Rn '[inputs | select(length > 0) | split(" ") | {Name: .[0], State: .[1], OS: (.[2] // "darwin"),
    Source: (if (.[0] | startswith("ghcr.io")) then "OCI" else "local" end), Running: (.[1] == "running")}]' <"$STUB_LIST"
}
case "$1" in
  --version) echo 2.41.1 ;;
  list) entries ;;
  get) entries | jq -e --arg n "$2" '.[] | select(.Name == $n and .Source == "local")' || { echo "VM not found" >&2; exit 1; } ;;
  clone)
    [ -z "${STUB_FAIL_CLONE:-}" ] || exit 1
    echo "$3 stopped" >>"$STUB_LIST" ;;
  delete)
    grep -vxF "$2 stopped" "$STUB_LIST" >"$STUB_LIST.new" || true
    mv "$STUB_LIST.new" "$STUB_LIST" ;;
esac
exit 0
EOF
chmod +x "$T/bin/tart"
HOST_CMDS=(open ssh scp ssh-keyscan defaults xcrun caffeinate curl)
for c in "${HOST_CMDS[@]}"; do
  # shellcheck disable=SC2016  # $* and $STUB_LOG expand when the stub runs
  printf '#!/bin/sh\necho "%s $*" >>"$STUB_LOG"\nexit 1\n' "$c" >"$T/bin/$c"
  chmod +x "$T/bin/$c"
done

export PATH="$T/bin:$PATH" HOME="$T/home" STUB_LOG="$T/tart.log" STUB_LIST="$T/list"
unset TART_HOME STUB_FAIL_CLONE
for c in tart "${HOST_CMDS[@]}"; do
  [ "$(command -v "$c")" = "$T/bin/$c" ] || fail "$c does not resolve to the stub; refusing to run any case"
done
DATA="$T/data"
ALL_LOG="$T/all.log"
: >"$ALL_LOG"

DEFAULT_LIST=$'dev-vm stopped\nci-runner running\nbrag-plus-golden-mine stopped\nghcr.io/cirruslabs/macos-golden-gate-vanilla:27.2 stopped\nghcr.io/cirruslabs/macos-sequoia-vanilla:latest stopped'
CATALOG=ghcr.io/cirruslabs/macos-golden-gate-vanilla:27.2
# Subcommands that change something: none of them may reach the stub when a call is refused.
MUTATING='^tart (clone|run|set|stop|ip|delete|pull|prune|push|login|exec|rename|suspend|import|export|create)( |$)'

tw() { bash "$TARTW" --data "$DATA" "$@"; }
fresh() {
  cat "$STUB_LOG" >>"$ALL_LOG" 2>/dev/null || true
  : >"$STUB_LOG"
  printf '%s\n' "$DEFAULT_LIST" >"$STUB_LIST"
  rm -rf "$DATA/vm" "$HOME/.tart/vms"
  mkdir -p "$HOME/.tart/vms"
}
no_mutation() { ! grep -qE "$MUTATING" "$STUB_LOG" || fail "$1: a changing tart call reached tart: $(grep -E "$MUTATING" "$STUB_LOG")"; }
refuses() { # refuses CASE MESSAGE CMD...: exit 2, message on stderr, no changing tart call
  local c="$1" msg="$2" err rc=0
  shift 2
  err="$("$@" 2>&1 >/dev/null)" || rc=$?
  [ "$rc" = 2 ] || fail "$c: exit $rc, want 2 ($*)"
  grep -qF -- "$msg" <<<"$err" || fail "$c: no \"$msg\" in: $err"
  no_mutation "$c"
}
reg() { jq -r --arg n "$1" "$2" "$DATA/vm/registry.json"; } # reg NAME FILTER

# a. A foreign VM cannot be deleted, and nothing reaches tart's delete.
fresh
refuses "a" "delete target" tw delete dev-vm
ok "a: delete of a foreign VM is refused"

# b. A skill-created clone is registered pending then ok, and delete removes the entry only after tart delete.
fresh
tw clone "$CATALOG" brag-plus-run-guardtest >/dev/null
[ "$(reg brag-plus-run-guardtest '.vms[] | select(.name == $n) | .status')" = ok ] || fail "b: registry status is not ok"
grep -qxF 'brag-plus-run-guardtest stopped' "$STUB_LIST" || fail "b: the stub never got the clone"
tw delete brag-plus-run-guardtest >/dev/null
grep -q '^tart delete brag-plus-run-guardtest ' "$STUB_LOG" || fail "b: tart delete was not called"
[ "$(reg brag-plus-run-guardtest '[.vms[] | select(.name == $n)] | length')" = 0 ] || fail "b: registry entry not removed"
ok "b: clone registered ok, delete removed the entry"

clear_log() {
  cat "$STUB_LOG" >>"$ALL_LOG"
  : >"$STUB_LOG"
}
# shellcheck source=/dev/null
lib() { ( . "$VM_DIR/lib.sh" && vm_paths "$DATA" && "$@" ); } # lib FUNCTION ARGS...: one lib.sh call as this script's pid
no_registry_entries() { # no_registry_entries CASE: a refused call must leave the registry empty
  [ ! -f "$DATA/vm/registry.json" ] || [ "$(jq '.vms | length' "$DATA/vm/registry.json")" = 0 ] || fail "$1: the registry gained an entry"
}

# c. Forbidden flags are refused anywhere in the arguments, even for a registered VM.
fresh
tw clone "$CATALOG" brag-plus-run-flags >/dev/null
clear_log
for f in --vnc --vnc-experimental --no-graphics --stacked; do
  refuses "c: $f" "flag $f" tw run brag-plus-run-flags "$f"
done
refuses "c: clone --stacked" "flag --stacked" tw clone "$CATALOG" brag-plus-run-x2 --stacked
ok "c: --vnc, --vnc-experimental, --no-graphics and --stacked are refused"

# d. Subcommands outside the allowlist, and pull of anything but the macOS vanilla catalog.
for s in prune push login exec rename suspend import export create; do
  refuses "d: $s" "subcommand: $s" tw "$s" brag-plus-run-flags
done
refuses "d: no subcommand" "subcommand" tw
refuses "d: pull ubuntu" "pull accepts" tw pull ghcr.io/cirruslabs/ubuntu:latest
refuses "d: pull two" "pull accepts" tw pull "$CATALOG" "$CATALOG"
ok "d: prune push login exec rename suspend import export create and foreign pulls are refused"

# e. Deleting anything the skill did not register is refused: foreign names, a regex-valid user VM, two names, a cached image.
fresh
for n in dev-vm ci-runner Dev-VM; do refuses "e: $n" "delete target" tw delete "$n"; done
refuses "e: user VM with a valid name" "not in the creation registry" tw delete brag-plus-golden-mine
refuses "e: two names" "exactly one name" tw delete brag-plus-run-a brag-plus-run-b
refuses "e: no name" "exactly one name" tw delete
refuses "e: cached image" "delete target" tw delete "$CATALOG"
refuses "e: cached image digest" "delete target" tw delete "ghcr.io/cirruslabs/macos-golden-gate-vanilla@sha256:$(printf '%064d' 0)"
ok "e: foreign names, a user's own regex-valid VM, two names and cached images are refused"

# f. Clone targets and sources outside the allowlist.
fresh
non_ascii="brag-plus-run-$(printf '\303\251')"
refuses "f: foreign target" "clone target" tw clone "$CATALOG" dev-vm-2
refuses "f: uppercase target" "clone target" tw clone "$CATALOG" BRAG-PLUS-RUN-X
refuses "f: non-ASCII target" "non-ASCII" tw clone "$CATALOG" "$non_ascii"
refuses "f: other namespace" "clone target" tw clone "$CATALOG" brag-plus-other-x
refuses "f: foreign source" "clone source" tw clone dev-vm brag-plus-run-y
refuses "f: ubuntu source" "clone source" tw clone ghcr.io/cirruslabs/ubuntu:latest brag-plus-run-y
refuses "f: unregistered golden source" "clone source" tw clone brag-plus-golden-mine brag-plus-run-y
refuses "f: three arguments" "exactly SOURCE and NAME" tw clone "$CATALOG" brag-plus-run-y extra
refuses "f: newline in a get argument" "non-ASCII or control" tw get $'x\ny'
refuses "f: trailing newline in a list flag" "non-ASCII or control" tw list $'--format\n'
refuses "f: trailing newline in a clone target" "non-ASCII or control" tw clone "$CATALOG" $'brag-plus-run-nl\n'
refuses "f: tab in an argument" "non-ASCII or control" tw get $'a\tb'
no_registry_entries f
ok "f: clone refuses foreign, uppercase, non-ASCII and other-namespace targets and non-catalog sources"

# g. Existing names collide case-insensitively, on disk, and through TART_HOME.
fresh
printf 'brag-plus-run-dup stopped\nBrag-Plus-Run-Case stopped\n' >>"$STUB_LIST"
refuses "g: existing" "already exists" tw clone "$CATALOG" brag-plus-run-dup
refuses "g: existing, other case" "already exists" tw clone "$CATALOG" brag-plus-run-case
mkdir "$HOME/.tart/vms/brag-plus-run-ondisk" "$T/th" "$T/th/vms" "$T/th/vms/brag-plus-run-th"
refuses "g: on disk" "on disk" tw clone "$CATALOG" brag-plus-run-ondisk
refuses "g: TART_HOME" "on disk" env TART_HOME="$T/th" bash "$TARTW" --data "$DATA" clone "$CATALOG" brag-plus-run-th
no_registry_entries g
ok "g: an existing name (any case, on disk, under TART_HOME) is refused"

# h. A golden is a clone source only after its own clone succeeded; a failed clone leaves a pending entry.
fresh
tw clone "$CATALOG" brag-plus-golden-app >/dev/null
tw clone brag-plus-golden-app brag-plus-run-app >/dev/null
[ "$(reg brag-plus-run-app '.vms[] | select(.name == $n) | .kind + " " + .source')" = "run brag-plus-golden-app" ] || fail "h: run clone entry wrong"
rc=0
env STUB_FAIL_CLONE=1 bash "$TARTW" --data "$DATA" clone "$CATALOG" brag-plus-golden-bad >/dev/null 2>&1 || rc=$?
[ "$rc" = 1 ] || fail "h: failed clone exited $rc, want tart's 1"
[ "$(reg brag-plus-golden-bad '.vms[] | select(.name == $n) | .status')" = pending ] || fail "h: failed clone did not leave a pending entry"
clear_log
refuses "h: pending golden" "clone source" tw clone brag-plus-golden-bad brag-plus-run-z
tw delete brag-plus-golden-bad | grep -q 'not present' || fail "h: pending entry with no VM was not cleaned by delete"
ok "h: a golden is a source only when ok; a failed clone leaves a pending entry that delete clears"

# i. A regex-valid name that is not in the registry is refused for run, set, stop, ip and delete.
fresh
for s in run set stop ip delete; do
  refuses "i: $s" "not in the creation registry" tw "$s" brag-plus-golden-mine
done
refuses "i: bad name" "VM name" tw stop dev-vm
ok "i: a user's own VM named like ours is refused for run, set, stop, ip and delete"

# i2. run, set and ip need a finished (ok) clone, stop may take a pending one; only the skill's own flags pass.
fresh
rc=0
env STUB_FAIL_CLONE=1 bash "$TARTW" --data "$DATA" clone "$CATALOG" brag-plus-run-pend >/dev/null 2>&1 || rc=$?
[ "$rc" = 1 ] || fail "i2: failed clone exited $rc, want 1"
clear_log
for s in run set ip; do refuses "i2: $s on a pending entry" "not a finished clone" tw "$s" brag-plus-run-pend; done
tw stop brag-plus-run-pend >/dev/null || fail "i2: stop of a pending entry was refused"
tw clone "$CATALOG" brag-plus-run-fl >/dev/null
clear_log
refuses "i2: run --dir" "accepts no argument" tw run brag-plus-run-fl --dir name:/mnt/hostshare
refuses "i2: run --net-bridged" "accepts no argument" tw run brag-plus-run-fl --net-bridged=en0
refuses "i2: run --disk" "accepts no argument" tw run brag-plus-run-fl --disk /tmp/x.img
refuses "i2: run second VM name" "accepts no argument" tw run brag-plus-run-fl dev-vm
refuses "i2: set --disk" "accepts no argument" tw set brag-plus-run-fl --disk-size 500
refuses "i2: set --display value" "--display needs" tw set brag-plus-run-fl --display 1280x720pt --display bogus
refuses "i2: stop --timeout value" "needs a number" tw stop brag-plus-run-fl --timeout soon
refuses "i2: ip --wait missing value" "needs a number" tw ip brag-plus-run-fl --wait
tw run brag-plus-run-fl --no-audio --no-clipboard >/dev/null || fail "i2: the run flags the skill uses were refused"
tw set brag-plus-run-fl --display 1280x720pt --no-display-refit >/dev/null || fail "i2: the set flags the skill uses were refused"
tw stop brag-plus-run-fl --timeout 60 >/dev/null || fail "i2: stop --timeout was refused"
tw ip brag-plus-run-fl --wait 180 >/dev/null || fail "i2: ip --wait was refused"
ok "i2: run, set and ip need an ok entry; only the skill's own flags reach tart"

# j. Registry: add, mark ok, remove, idempotent removal, unique names in any case, pending counts as owned.
fresh
lib registry_add_pending brag-plus-run-r1 run src || fail "j: add"
[ "$(lib registry_status BRAG-PLUS-RUN-R1)" = pending ] || fail "j: status pending"
! lib registry_add_pending BRAG-PLUS-RUN-R1 run src 2>/dev/null || fail "j: a second add (other case) succeeded"
lib registry_mark_ok brag-plus-run-r1 || fail "j: mark ok"
[ "$(lib registry_status brag-plus-run-r1)" = ok ] || fail "j: status ok"
lib registry_remove brag-plus-run-r1 >/dev/null || fail "j: remove"
! lib registry_has brag-plus-run-r1 || fail "j: entry still there"
lib registry_remove brag-plus-run-r1 | grep -q 'not registered' || fail "j: second removal did not say not registered"
lib registry_add_pending brag-plus-run-pend run src || fail "j: add pending"
printf 'brag-plus-run-pend stopped\n' >>"$STUB_LIST"
clear_log
tw delete brag-plus-run-pend >/dev/null || fail "j: delete of a pending entry"
grep -q '^tart delete brag-plus-run-pend ' "$STUB_LOG" || fail "j: pending entry was not deleted through tart"
! lib registry_has brag-plus-run-pend || fail "j: pending entry not removed after delete"
tw delete brag-plus-run-pend | grep -q 'nothing to do\|not present' || fail "j: second delete was not a no-op"
lib registry_add_pending brag-plus-run-gone run src
clear_log
tw delete brag-plus-run-gone >/dev/null || fail "j: delete of an absent registered VM"
! grep -q '^tart delete' "$STUB_LOG" || fail "j: tart delete called for a VM that is not there"
! lib registry_has brag-plus-run-gone || fail "j: absent VM's entry not removed"
env VM_HOME="$T/evil" REGISTRY="$T/evil/r.json" bash "$TARTW" --data "$DATA" clone "$CATALOG" brag-plus-run-env >/dev/null
[ ! -e "$T/evil" ] || fail "j: an inherited VM_HOME redirected a write"
ok "j: registry add, mark ok, remove, no-op second removal and delete, pending counts as owned, env cannot redirect"

# k. Lock: atomic, second acquire names the holder, only the holder releases, a killed holder leaves it, leftovers list it.
fresh
lib vm_lock_acquire guard-test || fail "k: first acquire"
err="$(lib vm_lock_acquire second 2>&1)" && fail "k: a second acquire succeeded"
grep -q 'guard-test' <<<"$err" || fail "k: second acquire did not name the first owner: $err"
lib vm_leftovers | grep -q "^lock	.*guard-test" || fail "k: vm_leftovers did not list the lock"
lib vm_lock_release || fail "k: release"
[ ! -d "$DATA/vm/locks/vm.lock" ] || fail "k: lock still there after release"
mkdir -p "$DATA/vm/locks/vm.lock"
echo "1 other 2026-01-01T00:00:00Z" >"$DATA/vm/locks/vm.lock/owner"
! lib vm_lock_release 2>/dev/null || fail "k: released a lock held by another pid"
[ -d "$DATA/vm/locks/vm.lock" ] || fail "k: another pid's lock was removed"
rm -rf "$DATA/vm/locks/vm.lock"
for i in 1 2 3 4 5 6 7 8; do
  bash -c '. "$1/lib.sh"; vm_paths "$2"; vm_lock_acquire racer 2>/dev/null && echo won' _ "$VM_DIR" "$DATA" >"$T/race.$i" &
done
wait
[ "$(cat "$T"/race.* | grep -c won)" = 1 ] || fail "k: not exactly one racer won the lock"
rm -rf "$DATA/vm/locks/vm.lock"
bash -c '. "$1/lib.sh"; vm_paths "$2"; vm_lock_acquire killed; exec sleep 60' _ "$VM_DIR" "$DATA" &
holder=$!
for _ in $(seq 50); do [ -f "$DATA/vm/locks/vm.lock/owner" ] && break; sleep 0.1; done
kill -9 "$holder"
wait "$holder" 2>/dev/null || true
err="$(lib vm_lock_acquire next 2>&1)" && fail "k: acquired the lock a killed holder left"
grep -q 'killed' <<<"$err" || fail "k: next start did not name the killed holder: $err"
rm -rf "$DATA/vm/locks/vm.lock"
lib registry_add_pending brag-plus-run-left run src
printf 'brag-plus-run-left stopped\n' >>"$STUB_LIST"
lib vm_leftovers | grep -q "^run-clone	brag-plus-run-left$" || fail "k: vm_leftovers did not list the registered run clone"
[ "$(lib vm_leftovers | wc -l | tr -d ' ')" = 1 ] || fail "k: vm_leftovers listed more than the run clone"
ok "k: lock is atomic, owner-checked and left by a killed holder; leftovers are listed, never deleted"

# l. golden.sh: plan is read-only; bad specs, a name tartw did not register and a foreign remove are refused
# before any change. The stub ssh, scp and ffmpeg fail, so none of these cases could reach a guest anyway.
SKILL_DIR="$(cd "$VM_DIR/../.." && pwd)"
gold() { bash "$VM_DIR/golden.sh" --data "$DATA" --skill "$SKILL_DIR" "$@"; }
gspec() { printf '{"schema_version":1,"app":{"name":"Demo App","slug":"%s","source":null}%s}\n' "$1" "${2:-}" >"$T/spec.json"; }
fresh
gspec demoapp
out="$(gold plan --spec "$T/spec.json")" || fail "l: golden.sh plan failed"
grep -q 'brag-plus-golden-demoapp-27' <<<"$out" || fail "l: plan did not name the golden: $out"
[ ! -e "$DATA/vm/registry.json" ] && [ ! -e "$DATA/vm/goldens" ] || fail "l: plan wrote state"
no_mutation "l: plan"
gspec DemoApp
refuses "l: uppercase slug" "app.slug" gold run --spec "$T/spec.json"
gspec demoapp ',"image":"ghcr.io/cirruslabs/ubuntu:latest"'
refuses "l: foreign image" "image must be" gold run --spec "$T/spec.json"
gspec demoapp ',"display":"1280-720"'
refuses "l: bad display" "display must" gold run --spec "$T/spec.json"
gspec demoapp
printf 'brag-plus-golden-demoapp-27 stopped\n' >>"$STUB_LIST"
refuses "l: unregistered golden name" "did not create" gold run --spec "$T/spec.json"
[ ! -e "$DATA/vm/goldens" ] || fail "l: a refused run created golden state"
refuses "l: remove of a user's VM" "not a golden brag-plus created" gold remove --name brag-plus-golden-demoapp-27
refuses "l: remove of an unknown name" "not a golden brag-plus created" gold remove --name brag-plus-golden-nothing-27
refuses "l: remove of a non-golden name" "not a golden name" gold remove --name dev-vm
ok "l: golden.sh plan is read-only; bad specs and names it did not create are refused before any change"

# m. golden.sh remove deletes one registered golden through tartw.sh and never a cached image; di needs the golden up.
fresh
tw clone "$CATALOG" brag-plus-golden-rm-27 >/dev/null
mkdir -p "$DATA/vm/goldens/brag-plus-golden-rm-27"
printf '{"display":"1280x720","app":null,"steps":[]}\n' >"$DATA/vm/goldens/brag-plus-golden-rm-27/golden.json"
clear_log
refuses "m: di without the golden up" "not up under golden.sh" gold di --name brag-plus-golden-rm-27 click 1 1
gold remove --name brag-plus-golden-rm-27 >/dev/null || fail "m: remove of the registered golden failed"
grep -q '^tart delete brag-plus-golden-rm-27 ' "$STUB_LOG" || fail "m: tart delete was not called through the wrapper"
[ "$(grep -c '^tart delete' "$STUB_LOG")" = 1 ] || fail "m: more than one delete reached tart"
! grep '^tart delete' "$STUB_LOG" | grep -q 'ghcr.io' || fail "m: a cached image was deleted"
[ ! -e "$DATA/vm/goldens/brag-plus-golden-rm-27" ] || fail "m: the golden's state was not removed"
! lib registry_has brag-plus-golden-rm-27 || fail "m: the registry entry is still there"
grep -qxF "$CATALOG stopped" "$STUB_LIST" || fail "m: the cached image left the list"
ok "m: remove deleted one registered golden through the wrapper, never an image; di refused while it is down"

# n. golden.sh itself never calls tart and never sets the no-prune variable (tartw.sh does, on every call).
! grep -qE '(^|[^A-Za-z_-])tart (clone|run|stop|delete|set|pull|ip|get|list)( |$)' "$VM_DIR/golden.sh" \
  || fail "n: golden.sh calls tart directly"
! grep -q 'TART_NO_AUTO_PRUNE' "$VM_DIR/golden.sh" || fail "n: golden.sh sets the no-prune variable itself"
! grep -qE 'osascript -e|System Events' "$VM_DIR/golden.sh" || fail "n: golden.sh raises an Automation prompt"
ok "n: golden.sh has no direct tart call, so the all-calls-carry-NO_PRUNE proof below covers it"

# o. session.sh, hold.sh and scene-lib.sh never call tart themselves (tartw.sh sets the no-prune variable on every
# call) and never stop a process by name or raise an Automation prompt. Comment lines are skipped.
for f in session.sh hold.sh scene-lib.sh; do
  code="$(grep -v '^[[:space:]]*#' "$VM_DIR/$f")"
  ! grep -qE '(^|[^A-Za-z_-])tart (clone|run|stop|delete|set|pull|ip|get|list)( |$)' <<<"$code" || fail "o: $f calls tart directly"
  ! grep -q 'TART_NO_AUTO_PRUNE' <<<"$code" || fail "o: $f sets the no-prune variable itself"
  ! grep -qE 'pkill|killall -?[A-Za-z]* ?(tart|node|RecordWindow)' <<<"$code" || fail "o: $f stops a host process by name"
  ! grep -qE 'osascript -e|System Events' <<<"$code" || fail "o: $f raises an Automation prompt"
done
ok "o: session.sh, hold.sh and scene-lib.sh have no direct tart call, no kill by name and no Automation prompt"

# p. scene-lib.sh di quotes an argument that holds a semicolon, so the guest receives it as one argument. A stub ssh
# logs the command string it would send; guest_ip is replaced in the subshell so no tart call is needed.
mkdir -p "$T/gbin" "$DATA/vm/goldens/brag-plus-golden-q-27/ssh"
printf '#!/bin/sh\nfor a; do :; done\nprintf "%%s\\n" "$a" >>"$STUB_LOG.ssh"\n' >"$T/gbin/ssh"
chmod +x "$T/gbin/ssh"
printf 'KEY\n' >"$DATA/vm/goldens/brag-plus-golden-q-27/ssh/id_ed25519"
printf 'brag-plus-golden-q-27 ssh-ed25519 KEY\n' >"$DATA/vm/goldens/brag-plus-golden-q-27/ssh/known_hosts"
: >"$STUB_LOG.ssh"
(
  PATH="$T/gbin:$PATH"
  # shellcheck source=/dev/null
  . "$VM_DIR/lib.sh"
  vm_paths "$DATA"
  # shellcheck disable=SC2329,SC2034  # called and read by lib.sh and scene-lib.sh
  guest_ip() { echo 192.0.2.1; }
  # shellcheck disable=SC2034
  GUEST_GOLDEN=brag-plus-golden-q-27 RUN_VM=brag-plus-run-q-27 TAKE_DIR="$T"
  # shellcheck source=/dev/null
  . "$VM_DIR/scene-lib.sh"
  di type 'a;b'
  di rm -rf 2>/dev/null && exit 1
  exit 0
) || fail "p: di with a semicolon, or the refusal of an unknown sub-command, failed"
[ "$(cat "$STUB_LOG.ssh")" = ' ./demo/demo-input type a\;b' ] || fail "p: the guest did not get one quoted argument: $(cat "$STUB_LOG.ssh")"
ok "p: di quotes a semicolon (one argument reaches the guest) and refuses an unknown sub-command"

# Every forwarded call carried TART_NO_AUTO_PRUNE=1, and foreign VMs were only read.
fresh
! grep '^tart ' "$ALL_LOG" | grep -qv 'NO_PRUNE=set' || fail "a tart call ran without TART_NO_AUTO_PRUNE"
! grep -E 'dev-vm|ci-runner|brag-plus-golden-mine' "$ALL_LOG" | grep -qvE '^tart (get|list|--version)' \
  || fail "a foreign VM was named in a tart call other than get, list or version"
ok "every tart call set TART_NO_AUTO_PRUNE; foreign VMs were only read"

echo "check-guards: OK"
