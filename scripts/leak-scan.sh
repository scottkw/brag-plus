#!/usr/bin/env bash
# Exit 1 on any machine-specific leak in shipped files (tracked plus untracked-not-ignored).
# Two passes per file: the pattern pass (scripts/leak-patterns.txt, each match checked
# against scripts/leak-allow.txt) and the identity pass, whose matches are never allowlisted.
# Identity terms are built at run time and never written to a tracked file:
#   - the private terms file, ${LEAK_TERMS_FILE:-<git-common-dir>/info/leak-terms}
#     (untracked, one term per line, case-insensitive, blank and # lines skipped);
#   - local runs only: the username and home folder name (case-sensitive); the host
#     names from hostname and scutil (generic ones like "Mac" skipped with a note); every
#     git config user.email the allowlist does not accept; and local Tart VM names outside
#     brag-plus-(golden|run)-* (read-only `tart list`). These are case-insensitive.
# In CI identity terms come from LEAK_EXTRA_REGEX only, plus LEAK_TERMS_FILE when set.
# --history [<rev>...] scans every commit reachable from the revs (default all refs):
# file contents over the same pathspec, plus author, committer and message.
# Exit 0 clean, 1 leak found, 2 bad pattern, bad argument or unreadable input (never "clean").
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
mode=tree
case "${1:-}" in
  "") ;;
  --history) mode=history; shift; [ $# -gt 0 ] || set -- --all ;;
  *) echo "usage: leak-scan.sh [--history [<rev>...]]" >&2; exit 2 ;;
esac
PAT=scripts/leak-patterns.txt ALLOW=scripts/leak-allow.txt
extra="$(mktemp)" cs="$(mktemp)" ci="$(mktemp)"
trap 'rm -f "$extra" "$cs" "$ci"' EXIT
cat "$PAT" >"$extra"
# A fixed string as an ERE that must not touch a letter or digit on either side.
term_re() {
  printf '(^|[^A-Za-z0-9])%s([^A-Za-z0-9]|$)\n' \
    "$(printf '%s' "$1" | sed 's/[][\.*^$+?(){}|]/\\&/g')"
}
lower() { printf '%s' "$1" | tr '[:upper:]' '[:lower:]'; }

if [ -n "${CI:-}" ]; then
  if [ -n "${LEAK_EXTRA_REGEX:-}" ]; then
    printf '%s\n' "$LEAK_EXTRA_REGEX" >>"$extra"
  else
    echo "leak-scan: note: LEAK_EXTRA_REGEX not set, user/host rule not applied" >&2
  fi
  tf="${LEAK_TERMS_FILE:-}"
else
  tf="${LEAK_TERMS_FILE:-$(git rev-parse --git-common-dir)/info/leak-terms}"
  home="${HOME:-}"
  for word in "$(id -un 2>/dev/null || true)" "${USER:-}" "${home##*/}"; do
    [ -z "$word" ] || term_re "$word" >>"$cs"
  done
  seen=" "
  for h in "$(hostname -s 2>/dev/null || true)" "$(hostname 2>/dev/null || true)" \
    "$(scutil --get LocalHostName 2>/dev/null || true)" \
    "$(scutil --get ComputerName 2>/dev/null || true)"; do
    l="$(lower "$h")"
    [ -n "$h" ] || continue
    case "$seen" in *" $l "*) continue ;; esac
    seen="$seen$l "
    case "$l" in
      mac | macbook | macbook-air | macbook-pro | imac | mac-mini | mac-studio | mac-pro | localhost)
        echo "leak-scan: note: skipped generic host name $h" >&2 ;;
      *) if [ "${#h}" -lt 4 ]; then
           echo "leak-scan: note: skipped generic host name $h" >&2
         else
           term_re "$h" >>"$ci"
         fi ;;
    esac
  done
  while IFS= read -r e; do
    [ -n "$e" ] || continue
    printf '%s\n' "$e" | grep -q -E -f "$ALLOW" || term_re "$e" >>"$ci"
  done < <(git config --get-all user.email 2>/dev/null || true)
  if command -v tart >/dev/null 2>&1; then
    if vms="$(tart list --source local --quiet 2>/dev/null)"; then
      while IFS= read -r v; do
        [ -n "$v" ] || continue
        [[ "$v" =~ ^brag-plus-(golden|run)-[a-z0-9-]+$ ]] || term_re "$v" >>"$ci"
      done <<<"$vms"
    else
      echo "leak-scan: note: tart list failed, VM names come from the terms file only" >&2
    fi
  fi
fi
if [ -n "$tf" ]; then
  if [ -e "$tf" ]; then
    [ -r "$tf" ] || { echo "leak-scan: cannot read terms file $tf" >&2; exit 2; }
    while IFS= read -r t || [ -n "$t" ]; do
      case "$t" in '#'*) continue ;; esac
      [ -n "${t//[[:space:]]/}" ] || continue
      term_re "$t" >>"$ci"
    done <"$tf"
  elif [ -n "${LEAK_TERMS_FILE:-}" ]; then
    echo "leak-scan: terms file $tf not found" >&2; exit 2
  else
    echo "leak-scan: note: no terms file at $tf, private-term rule not applied" >&2
  fi
fi
# Fail closed: grep rc 1 means "no match", rc >= 2 means a bad pattern file. Never report clean on an error.
for pf in "$extra" "$ALLOW" "$cs" "$ci"; do
  rc=0
  grep -E -f "$pf" /dev/null 2>/dev/null || rc=$?
  [ "$rc" -le 1 ] || { echo "leak-scan: invalid pattern in $pf (or LEAK_EXTRA_REGEX)" >&2; exit 2; }
done
PATHSPEC=(. ':!scripts/leak-patterns.txt' ':!scripts/leak-allow.txt'
  ':!scripts/leak-scan.sh' ':!*.mp3' ':!*.ogg' ':!*.wav')
hits=0 RAW="" META=""
# Run a grep-like command into RAW; its exit 1 is "no match", >= 2 an error (exit 2, never clean).
run() {
  local g=0
  RAW="$("$@")" || g=$?
  [ "$g" -le 1 ] || { echo "leak-scan: $1 failed (exit $g)" >&2; exit 2; }
}
# Report each RAW line as "<$1><line>". $2 colon fields precede the match; $3=allow drops
# allowlisted matches (-o gives each matched substring, so it is per match, never per line).
emit() {
  local m x n
  while IFS= read -r m; do
    [ -n "$m" ] || continue
    x="$m" n="$2"
    while [ "$n" -gt 0 ]; do x="${x#*:}" n=$((n - 1)); done
    if [ "$3" = allow ] && printf '%s\n' "$x" | grep -q -E -f "$ALLOW"; then continue; fi
    printf '%s%s\n' "$1" "$m"
    hits=1
  done <<<"$RAW"
}
# Pattern pass (allowlisted) then identity passes (never allowlisted) over one target:
# "tree" (working tree plus untracked-not-ignored), "meta" ($META text) or a commit id.
scan_target() {
  local prefix="$1" skip="$2" t="$3" pf flag
  for pf in "$extra" "$cs" "$ci"; do
    [ -s "$pf" ] || continue
    flag=-E
    [ "$pf" != "$ci" ] || flag=-iE
    case "$t" in
      tree) run git grep -I -o -n "$flag" -f "$pf" --untracked -- "${PATHSPEC[@]}" ;;
      meta) run grep -o "$flag" -f "$pf" <<<"$META" ;;
      *) run git grep -I -o -n "$flag" -f "$pf" "$t" -- "${PATHSPEC[@]}" ;;
    esac
    if [ "$pf" = "$extra" ]; then emit "$prefix" "$skip" allow; else emit "$prefix" "$skip" no; fi
  done
}
if [ "$mode" = history ]; then
  commits="$(git rev-list "$@")" || { echo "leak-scan: bad revision: $*" >&2; exit 2; }
  n=0
  while IFS= read -r sha; do
    [ -n "$sha" ] || continue
    n=$((n + 1))
    short="$(git rev-parse --short "$sha")"
    # git grep prints "<short>:<path>:<line>:<match>", so three fields precede the match.
    scan_target "" 3 "$short"
    META="$(git log -1 --format='%an%n%ae%n%cn%n%ce%n%B' "$sha")"
    scan_target "$short:commit-metadata:" 0 meta
  done <<<"$commits"
  label="clean (history, $n commits)"
else
  scan_target "" 2 tree
  label=clean
fi
if [ "$hits" -eq 0 ]; then
  echo "leak-scan: $label"
else
  echo "leak-scan: FAILED" >&2
  exit 1
fi
