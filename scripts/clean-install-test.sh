#!/usr/bin/env bash
# Throwaway-profile install test for brag-plus.
#
#   bash scripts/clean-install-test.sh                 staged working tree, empty profile
#   bash scripts/clean-install-test.sh --live          also run the bare /brag-plus command
#   bash scripts/clean-install-test.sh --source O/R    install from a GitHub marketplace instead
#
# Staged mode copies tracked plus untracked-not-ignored files, so it tests work
# before its commit while still missing anything git would not ship. The profile
# is a temp CLAUDE_CONFIG_DIR: /brag is absent by construction and the real
# profile is never modified. No credential is read, passed or written.
set -euo pipefail

SOURCE="" LIVE=0
while [ $# -gt 0 ]; do
  case "$1" in
    --source) SOURCE="${2:?--source needs OWNER/REPO}"; shift 2 ;;
    --live) LIVE=1; shift ;;
    *) echo "usage: $0 [--source OWNER/REPO] [--live]" >&2; exit 2 ;;
  esac
done
if [ "$LIVE" -eq 1 ] && [ -n "$SOURCE" ]; then
  echo "--live works in staged mode only" >&2; exit 2
fi

cd "$(git rev-parse --show-toplevel)"
T="$(mktemp -d)"
trap 'rm -rf "$T"' EXIT

# Print the init event of a stream-json file, selected by type and subtype
# (hook events can come first), or nothing when there is none.
init_event() { jq -s -c 'map(select(.type == "system" and .subtype == "init")) | .[0] // empty' "$1"; }

# Succeeds when the skills array has brag-plus:brag-plus and no /brag skill.
skills_ok() {
  jq -e '.skills | index("brag-plus:brag-plus") != null
         and all(.[]; . != "brag" and (startswith("brag:") | not))' >/dev/null
}

if [ -n "$SOURCE" ]; then
  MARKET="$SOURCE"
else
  mkdir "$T/repo"
  # Skip listed paths that no longer exist (deleted but not yet committed).
  while IFS= read -r -d '' f; do
    [ -e "$f" ] && printf '%s\0' "$f"
  done < <(git ls-files -z --cached --others --exclude-standard -- . ':!.claude/worktrees') >"$T/files.list"
  bsdtar --null -T "$T/files.list" -cf - | bsdtar -xf - -C "$T/repo"
  claude plugin validate "$T/repo" --strict
  MARKET="$T/repo"
fi

export CLAUDE_CONFIG_DIR="$T/cfg"
mkdir -p "$CLAUDE_CONFIG_DIR"

claude plugin marketplace add "$MARKET"
claude plugin install brag-plus@brag-plus
LIST="$(claude plugin list)"
printf '%s\n' "$LIST"
printf '%s\n' "$LIST" | grep -q 'brag-plus@brag-plus' || { echo "FAIL: brag-plus not installed" >&2; exit 1; }
if printf '%s\n' "$LIST" | grep -q -E '(^|[^A-Za-z0-9-])brag@'; then
  echo "FAIL: /brag present in the throwaway profile" >&2; exit 1
fi
claude plugin details brag-plus@brag-plus

# The init event needs no login. Capture to a file, not a pipe (SIGPIPE trips pipefail).
claude -p x --output-format stream-json --verbose --max-turns 1 >"$T/session.ndjson" 2>/dev/null || true
INIT="$(init_event "$T/session.ndjson")"
[ -n "$INIT" ] || { echo "FAIL: no init event in session output" >&2; exit 1; }
if ! printf '%s\n' "$INIT" | skills_ok; then
  echo "FAIL: skills list is wrong:" >&2
  printf '%s\n' "$INIT" | jq -c '.skills' >&2
  exit 1
fi
echo "clean-install: OK $(printf '%s\n' "$INIT" | jq -c '[.skills[] | select(contains("brag"))]')"

[ "$LIVE" -eq 1 ] || exit 0

# Live bare-command check. Default (logged-in) profile, nothing installed there.
# --setting-sources project,local drops user settings for this one session so no
# user-installed plugin (such as /brag) loads, whatever its enabled state;
# --plugin-dir still loads brag-plus and the keychain login still authenticates.
mkdir "$T/proj"
(
  unset CLAUDE_CONFIG_DIR
  cd "$T/proj"
  claude -p "/brag-plus a 30-second hero video for Tidy, a fictional to-do app" \
    --setting-sources project,local --plugin-dir "$T/repo" --add-dir "$T/repo" \
    --model haiku --max-turns 4 --output-format stream-json --verbose \
    --no-session-persistence >"$T/live.ndjson" 2>"$T/live.err"
) || true

LINIT="$(init_event "$T/live.ndjson")"
TOOLS="$(jq -s -c '[.[] | select(.type == "assistant") | .message.content[]? | select(.type == "tool_use") | {name, input}]' "$T/live.ndjson" 2>/dev/null || echo '[]')"
fail_live() {
  echo "FAIL (live): $1" >&2
  echo "init skills: $(printf '%s\n' "$LINIT" | jq -c '.skills' 2>/dev/null || echo none)" >&2
  echo "tool_use: $TOOLS" >&2
  if grep -q -i -E 'auth|login|401|api key' "$T/live.err" "$T/live.ndjson" 2>/dev/null; then
    echo "An authentication problem was seen. Log in with the claude CLI and rerun; do not pass credentials here." >&2
  fi
  exit 1
}
[ -n "$LINIT" ] || fail_live "no init event"
printf '%s\n' "$LINIT" | skills_ok || fail_live "init skills wrong: /brag present or brag-plus missing"
printf '%s\n' "$TOOLS" | jq -e 'any(.[]; .input | tojson | contains("skills/brag-plus/references/planning.md"))' >/dev/null \
  || fail_live "skill did not read skills/brag-plus/references/planning.md"
printf '%s\n' "$TOOLS" | jq -e 'any(.[]; .input | tojson | (contains("/plugins/marketplaces/brag/") or contains("/skills/brag/")))
                                | not' >/dev/null \
  || fail_live "a tool call touched another plugin's files"
echo "live: OK"
