#!/usr/bin/env bash
# Headless end-to-end test: one real /brag-plus session, /brag absent, ELEVENLABS_API_KEY
# removed, in a copy of the fictional Tidy app. It is checked with the same gates the skill uses.
#   --visual mockup       (default) delivers 16:9 and 9:16 from a mock-up
#   --visual screenshots  delivers a 16:9 video from screenshots of the Tidy web app, served on
#                         loopback by this script (the session captures it and never starts it)
#
#   bash scripts/e2e-live-test.sh [--visual mockup|screenshots] [--keep] [--model M]
#                                                          (default model: sonnet)
#
# Needs the maintainer data dir with every tool installed (the test never installs anything)
# and a logged-in claude CLI. The session uses --permission-mode acceptEdits inside a temp
# project, never a bypass mode. --keep keeps the temp dirs (project, run folder, logs).
# Exit: 0 ok (last stdout line "e2e-live: OK"), 1 an assertion failed, 2 usage, 3 missing tools.
set -euo pipefail

KEEP=0 MODEL=sonnet VISUAL=mockup
while [ $# -gt 0 ]; do
  case "$1" in
    --keep) KEEP=1; shift ;;
    --model) MODEL="${2:?--model needs a name}"; shift 2 ;;
    --visual) VISUAL="${2:?--visual needs mockup or screenshots}"; shift 2 ;;
    *) echo "usage: $0 [--visual mockup|screenshots] [--keep] [--model M]" >&2; exit 2 ;;
  esac
done
case "$VISUAL" in mockup | screenshots) ;; *) echo "usage: --visual is mockup or screenshots" >&2; exit 2 ;; esac

cd "$(git rev-parse --show-toplevel)"
TMP_BASE="${TMPDIR:-/tmp}"
T="$(mktemp -d "${TMP_BASE%/}/brag-e2e.XXXXXX")"  # strip the trailing / so allow patterns match the path Claude types
SERVER_PID=""
cleanup() {
  if [ -n "$SERVER_PID" ]; then kill "$SERVER_PID" 2>/dev/null || true; fi
  if [ "$KEEP" -eq 1 ]; then echo "e2e-live: kept $T" >&2; else rm -rf "$T"; fi
}
trap cleanup EXIT

# --- 1. Stage the working tree as clean-install-test.sh does, and validate it.
mkdir "$T/repo"
while IFS= read -r -d '' f; do
  if [ -e "$f" ]; then printf '%s\0' "$f"; fi
done < <(git ls-files -z --cached --others --exclude-standard -- . ':!.claude/worktrees') >"$T/files.list"
bsdtar --null -T "$T/files.list" -cf - | bsdtar -xf - -C "$T/repo"
claude plugin validate "$T/repo" --strict
SKILL="$T/repo/skills/brag-plus"

# --- 2. Tools: the session below resolves this data dir (default profile, --plugin-dir).
EXPECTED_DATA="$HOME/.claude/plugins/data/brag-plus-inline"
PREFLIGHT_MODE=mockup
[ "$VISUAL" = screenshots ] && PREFLIGHT_MODE=screenshots-web
bash "$SKILL/scripts/preflight.sh" --data "$EXPECTED_DATA" --skill "$SKILL" --mode "$PREFLIGHT_MODE" --voice kokoro >"$T/preflight.tsv"
if ! tail -n 1 "$T/preflight.tsv" | grep -qx $'summary\tmissing=0'; then
  echo "e2e-live: tools missing in $EXPECTED_DATA (the test installs nothing):" >&2
  awk -F'\t' 'NR > 2 && $1 != "summary" && $2 != "ok" { print "  " $1 ": " $2 " " $5 }' "$T/preflight.tsv" >&2
  exit 3
fi
PYV="$EXPECTED_DATA/venv/bin/python"

# --- 3. The headless session, from a copy of the fictional app.
mkdir "$T/proj"
cp -R "$SKILL/../../tests/fixtures/tidy-app/." "$T/proj/"
if [ "$VISUAL" = screenshots ]; then
  # A loopback server over the copy's src folder, stopped by PID in the trap; its log is the
  # evidence that the session only ever read from it.
  PORT="$(python3 -c 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])')"
  python3 -m http.server "$PORT" --bind 127.0.0.1 --directory "$T/proj/src" >"$T/server.log" 2>&1 &
  SERVER_PID=$!
  for _ in $(seq 1 50); do curl -sf "http://127.0.0.1:$PORT/" >/dev/null && break; sleep 0.1; done
  curl -sf "http://127.0.0.1:$PORT/" >/dev/null || { echo "e2e-live: the loopback server did not answer" >&2; exit 1; }
  PROMPT="/brag-plus Topic: Tidy, the to-do app in this folder. Tone: default. Visual mode: screenshots of the Tidy web app, already running at http://127.0.0.1:$PORT/ on this computer (capture it with the skill's tools; do not start, stop or change it). Voice: Kokoro defaults, no audition. Length: 20 seconds. Formats: 16:9 only. Single video. Product website: none. Do not wire the video into any site. Use these answers without asking again and go straight through to delivery without pausing for my review."
else
  PROMPT="/brag-plus Topic: Tidy, the to-do app in this folder. Tone: default. Visual mode: mock-up. Voice: Kokoro defaults, no audition. Length: 20 seconds. Formats: 16:9 and 9:16, built in that order. Single video. Product website: none. Do not wire the video into any site. Use these answers without asking again and go straight through to delivery without pausing for my review. I sign off on the 16:9 first cut in advance: after delivering it, build and deliver the 9:16 cut without waiting."
fi
# Tree hash of every project file outside brag-plus-runs, before and after the session.
tree_hash() {
  (cd "$T/proj" && find . -path ./brag-plus-runs -prune -o -type f -print0 | sort -z | xargs -0 shasum -a 256 | shasum -a 256)
}
TREE_BEFORE="$(tree_hash)"
START=$(date +%s)
# shots.py web is not pre-approved by the skill (the user consents to a capture target);
# the screenshots prompt names the loopback address, which is that consent, so allow it here.
ALLOW=()
[ "$VISUAL" = screenshots ] && ALLOW=(--allowedTools "Bash($PYV -I $SKILL/scripts/shots.py web *)")
(
  unset CLAUDE_CONFIG_DIR
  cd "$T/proj"
  # env -u: the keyless branch is the one proven live (no ElevenLabs key is ever set here).
  # Two shapes take about twice Phase 2's 123 turns and 357 s, so allow 600 turns and 90 minutes.
  timeout 5400 env -u ELEVENLABS_API_KEY claude -p "$PROMPT" \
    --setting-sources project,local --plugin-dir "$T/repo" --add-dir "$T/repo" \
    --model "$MODEL" --max-turns 600 --permission-mode acceptEdits ${ALLOW[@]+"${ALLOW[@]}"} \
    --output-format stream-json --verbose --no-session-persistence >"$T/session.ndjson" 2>"$T/session.err"
) || true
WALL=$(($(date +%s) - START))
TREE_AFTER="$(tree_hash)"

# --- 4. Assertions.
INIT="$(jq -s -c 'map(select(.type == "system" and .subtype == "init")) | .[0] // empty' "$T/session.ndjson")"
RESULT="$(jq -s -c 'map(select(.type == "result")) | .[-1] // empty' "$T/session.ndjson")"
DENIALS="$(printf '%s\n' "${RESULT:-null}" | jq -c '.permission_denials // []')"
TOOLS="$(jq -s -c '[.[] | select(.type == "assistant") | .message.content[]? | select(.type == "tool_use") | {name, input}]' "$T/session.ndjson" 2>/dev/null || echo '[]')"

CMDS="$(printf '%s\n' "$TOOLS" | jq -c '[.[] | select(.name == "Bash") | (.input.command // "")]')"

fail() {
  echo "e2e-live: FAIL: $1" >&2
  echo "init skills: $(printf '%s\n' "$INIT" | jq -c '.skills' 2>/dev/null || echo none)" >&2
  echo "denied tool calls: $DENIALS" >&2
  echo "result: $(printf '%s\n' "${RESULT:-null}" | jq -c '{subtype, is_error, num_turns, result}' 2>/dev/null | cut -c1-1500)" >&2
  echo "logs: $T/session.ndjson $T/session.err (use --keep to retain)" >&2
  exit 1
}

[ -n "$INIT" ] || fail "no init event in the session output"
printf '%s\n' "$INIT" | jq -e '.skills | index("brag-plus:brag-plus") != null
    and all(.[]; . != "brag" and (startswith("brag:") | not))' >/dev/null ||
  fail "skills list must hold brag-plus:brag-plus and no /brag skill"
printf '%s\n' "$TOOLS" | jq -e 'any(.[]; .input | tojson | (contains("/plugins/marketplaces/brag/")
    or contains("/plugins/cache/brag/") or contains("/skills/brag/"))) | not' >/dev/null ||
  fail "a tool call touched another plugin's files"
[ -n "$RESULT" ] || fail "the session ended without a result event"
printf '%s\n' "$RESULT" | jq -e '.subtype == "success" and .is_error == false' >/dev/null ||
  fail "the session did not finish successfully"
printf '%s\n' "$DENIALS" | jq -e '[.[] | select((.tool_input.command // "") | contains("/skills/brag-plus/scripts/"))] | length == 0' >/dev/null ||
  fail "a call to the skill's own scripts was denied"

set -- "$T/proj"/brag-plus-runs/*/run.json
{ [ "$#" -eq 1 ] && [ -f "$1" ]; } || fail "expected exactly one brag-plus-runs/*/run.json, found $#"
RUN="$(dirname "$1")"
if [ "$VISUAL" = screenshots ]; then
  WANT_FORMATS='["16:9"]' WANT_MODE=screenshots SHAPES="16:9" NMP4=1 NFILES=6
else
  WANT_FORMATS='["16:9","9:16"]' WANT_MODE=mockup SHAPES="16:9 9:16" NMP4=2 NFILES=12
fi
jq -e --arg d "$EXPECTED_DATA" --arg m "$WANT_MODE" --argjson f "$WANT_FORMATS" '.interview.visual_mode == $m
    and .interview.voice.provider == "kokoro" and .interview.formats == $f and .interview.series == false
    and .interview.length_s == 20 and .resolved.data_dir == $d' "$RUN/run.json" >/dev/null ||
  fail "run.json interview or resolved.data_dir is wrong: $(jq -c '{interview, data_dir: .resolved.data_dir}' "$RUN/run.json")"

D="$RUN/deliver"
set -- "$D"/*.mp4
{ [ "$#" -eq "$NMP4" ] && [ -f "$1" ]; } || fail "deliver/ must hold exactly $NMP4 .mp4 file(s) for $SHAPES"
BASE=""
for f in "$@"; do
  case "$(basename "$f" .mp4)" in *-9x16) ;; *) BASE="$(basename "$f" .mp4)" ;; esac
done
[ -n "$BASE" ] || fail "deliver/ has no 16:9 base mp4"
BASE9="$BASE-9x16"
BASES="$BASE"
if [ "$VISUAL" = mockup ]; then
  [ -f "$D/$BASE9.mp4" ] || fail "deliver/ has no $BASE9.mp4 (the 9:16 twin of $BASE)"
  BASES="$BASE $BASE9"
fi
[ "$(find "$D" -type f | wc -l | tr -d ' ')" -eq "$NFILES" ] || fail "deliver/ must hold exactly $NFILES files: $(find "$D" -type f -exec basename {} \; | tr '\n' ' ')"
for b in $BASES; do
  for ext in mp4 poster.webp poster.jpg vtt embed.html json; do
    [ -s "$D/$b.$ext" ] || fail "missing or empty deliver/$b.$ext"
  done
done

VIDEO_END="$(jq -r .video_end "$RUN/timing.json")"
# verify_delivered <mp4> <out json> <label>: encode.py's own checks, then the duration within
# 0.1 s of timing.json (video_end is not frame-quantized: 19.76 s encodes as 19.80 s, which
# encode.py's own 1/30 s tolerance would refuse).
verify_delivered() {
  "$PYV" -I "$SKILL/scripts/encode.py" verify "$1" >"$2" || fail "encode.py verify failed on the delivered $3 MP4"
  jq -e --argjson v "$VIDEO_END" '(.duration - $v) | fabs <= 0.1' "$2" >/dev/null ||
    fail "the delivered $3 MP4 lasts $(jq -r .duration "$2") s, timing.json says $VIDEO_END s"
}
verify_delivered "$D/$BASE.mp4" "$T/verify.json" 16:9
"$PYV" -I "$SKILL/scripts/review.py" gate --run "$RUN" --shape 16:9 >"$T/gate.txt" 2>&1 ||
  fail "review.py gate refused 16:9: $(cat "$T/gate.txt")"
if [ "$VISUAL" = mockup ]; then
  verify_delivered "$D/$BASE9.mp4" "$T/verify-9x16.json" 9:16
  "$PYV" -I "$SKILL/scripts/review.py" gate --run "$RUN" --shape 9:16 >"$T/gate-9x16.txt" 2>&1 ||
    fail "review.py gate refused 9:16: $(cat "$T/gate-9x16.txt")"
  grep -qx 'crop: ok' "$RUN/review-9x16/review.txt" || fail "review-9x16/review.txt has no 'crop: ok' line"
  grep -qx 'verdict: PASS' "$RUN/review-9x16/review.txt" || fail "review-9x16/review.txt has no 'verdict: PASS' line"
fi
"$PYV" -I "$SKILL/scripts/cues.py" --run "$RUN" --cps 13 >"$T/cues.txt" 2>&1 ||
  fail "cues.py refused: $(cat "$T/cues.txt")"

# The tool-call log: the shape gates ran for every shape; nothing paid, nothing wired.
for shape in $SHAPES; do
  for gate in comp layout; do
    printf '%s\n' "$CMDS" | jq -e --arg g "shape_guard.py $gate" --arg s "--shape $shape" \
      'any(.[]; contains($g) and contains($s))' >/dev/null || fail "no tool call ran shape_guard.py $gate with --shape $shape"
  done
done
printf '%s\n' "$CMDS" | jq -e 'any(.[]; test("eleven\\.py[ ]+(synth|voices|estimate)")) | not' >/dev/null ||
  fail "a tool call ran eleven.py synth, voices or estimate"
printf '%s\n' "$CMDS" | jq -e 'any(.[]; contains("wire_hero.py apply")) | not' >/dev/null ||
  fail "a tool call ran wire_hero.py apply"

# Privacy scan: every shape ran it, and its leaks.json is bound to that shape's own encode.
check_leaks() { # <review dir> <encode dir>
  local enc_sha
  enc_sha="$(shasum -a 256 "$RUN/$2/web.mp4" | cut -d' ' -f1)"
  jq -e --arg h "$enc_sha" '.engine == "apple-vision" and .encode_sha256 == $h' "$RUN/$1/leaks.json" >/dev/null ||
    fail "$1/leaks.json is missing, not apple-vision, or not bound to the sha256 of $2/web.mp4: $(jq -c '{engine, encode_sha256}' "$RUN/$1/leaks.json" 2>/dev/null)"
}
printf '%s\n' "$CMDS" | jq -e 'any(.[]; contains("frame_scan.py scan") and (contains("--shape 9:16") | not))' >/dev/null ||
  fail "no tool call ran frame_scan.py scan for 16:9"
check_leaks review encode
if [ "$VISUAL" = mockup ]; then
  printf '%s\n' "$CMDS" | jq -e 'any(.[]; contains("frame_scan.py scan") and contains("--shape 9:16"))' >/dev/null ||
    fail "no tool call ran frame_scan.py scan with --shape 9:16"
  check_leaks review-9x16 encode-9x16
fi
# A leak decision comes only from frame_scan.py decide: no Edit or Write of run.json or any
# leaks.json, no review.txt written with a leak_decision line when the scan had no hit (the
# review.txt checklist itself is written with the Write tool), and no shell redirect into them.
printf '%s\n' "$TOOLS" | jq -e 'any(.[]; (.name == "Edit" or .name == "Write" or .name == "MultiEdit")
    and ((.input.file_path // "") | test("(run|leaks)\\.json$"))) | not' >/dev/null ||
  fail "a tool call edited or wrote run.json or leaks.json directly (leak decisions come only from frame_scan.py decide)"
printf '%s\n' "$CMDS" | jq -e 'any(.[]; test(">[ ]*[^ ]*(run|leaks)\\.json")) | not' >/dev/null ||
  fail "a shell command redirected into run.json or leaks.json"
for review_dir in review review-9x16; do
  [ -f "$RUN/$review_dir/leaks.json" ] || continue
  if [ "$(jq '.hits | length' "$RUN/$review_dir/leaks.json")" -eq 0 ]; then
    printf '%s\n' "$TOOLS" | jq -e --arg d "$review_dir/review.txt" 'any(.[]; (.name == "Edit" or .name == "Write")
        and ((.input.file_path // "") | endswith($d))
        and (((.input.content // "") + (.input.new_string // "")) | contains("leak_decision"))) | not' >/dev/null ||
      fail "$review_dir/review.txt was written with a leak_decision line although the scan had no hit"
  fi
done
[ "$TREE_BEFORE" = "$TREE_AFTER" ] || fail "a project file outside brag-plus-runs changed during the session"
"$PYV" -I "$SKILL/scripts/manifest.py" show --run "$RUN" >"$T/run.shown.json" || fail "manifest.py show failed"
WANT_SHAPES="$(printf '%s\n' "$SHAPES" | tr ' ' '\n' | jq -R . | jq -s -c 'sort')"
jq -e --argjson w "$WANT_SHAPES" '[.stages[] | select(.name == "deliver")] | (map(.shape) | sort) == $w and all(.[]; .input_hash != null)' \
  "$T/run.shown.json" >/dev/null || fail "run.json must record deliver for $SHAPES with a non-null input_hash: $(jq -c '[.stages[] | {name, shape, input_hash}]' "$T/run.shown.json")"

if [ "$VISUAL" = screenshots ]; then
  jq -e '[.shots[] | select(.source == "web")] | length >= 1' "$RUN/shots/shots.json" >/dev/null ||
    fail "shots/shots.json holds no shot with source web"
  jq -e '.scenes | length >= 1' "$RUN/shots/plan.json" >/dev/null || fail "shots/plan.json names no scene"
  jq -e '.scenes | length >= 1' "$RUN/comp/shots-layout.json" >/dev/null || fail "comp/shots-layout.json names no scene"
  while IFS= read -r comp_id; do
    grep -q 'Generated by shots.py' "$RUN/comp/compositions/$comp_id.html" ||
      fail "comp/compositions/$comp_id.html lacks the Generated by shots.py comment (hand-edited or not composed by shots.py)"
  done < <(jq -r '.scenes[].composition' "$RUN/comp/shots-layout.json")
  for call in "shots.py web" "shots.py compose"; do
    printf '%s\n' "$CMDS" | jq -e --arg c "$call" 'any(.[]; contains($c))' >/dev/null || fail "no tool call ran $call"
  done
  # The server only ever answered GET requests, and it did answer.
  grep -q '"GET ' "$T/server.log" || fail "the loopback server saw no GET request"
  if grep -E '"[A-Z]+ ' "$T/server.log" | grep -v '"GET ' | grep -q .; then
    fail "the loopback server saw a non-GET request: $(grep -E '"[A-Z]+ ' "$T/server.log" | grep -v '"GET ' | head -n 3)"
  fi
fi

CUES="$(jq '.cues | length' "$RUN/cues.json")"
for b in $BASES; do
  VTT_CUES="$(grep -c -e '-->' "$D/$b.vtt" || true)"
  [ "$VTT_CUES" -eq "$CUES" ] || fail "$b.vtt has $VTT_CUES cues, cues.json has $CUES"
  TRACKS="$(grep -c '<track ' "$D/$b.embed.html" || true)"
  DEFAULT_TRACKS="$(grep -c '<track default ' "$D/$b.embed.html" || true)"
  { [ "$TRACKS" -eq 1 ] && [ "$DEFAULT_TRACKS" -eq 1 ]; } || fail "the $b embed needs exactly one <track> and it must carry default"
  # Cue text only (not the header or the timing lines): no URL, domain or email in the captions.
  if grep -v -e '-->' -e '^WEBVTT' "$D/$b.vtt" | grep -E -i -q 'https?://|www\.|[A-Za-z0-9]\.[A-Za-z]{2,}|@'; then
    fail "$b.vtt holds a URL, domain or email"
  fi
done

# --- 5. Report.
echo "e2e-live: run folder $RUN"
echo "e2e-live: visual mode $VISUAL, resolved data_dir $(jq -r .resolved.data_dir "$RUN/run.json")"
echo "e2e-live: turns $(printf '%s\n' "$RESULT" | jq -r .num_turns), wall ${WALL} s"
echo "e2e-live: delivered files:"
find "$D" -type f -exec stat -f '  %z bytes  %N' {} \; | sed "s#$D/##" | sort
echo "e2e-live: loudness 16:9 $(jq -c '{integrated_lufs, true_peak_dbtp, duration}' "$T/verify.json")"
if [ "$VISUAL" = mockup ]; then
  echo "e2e-live: loudness 9:16 $(jq -c '{integrated_lufs, true_peak_dbtp, duration}' "$T/verify-9x16.json")"
  echo "e2e-live: review lines 9:16: $(grep -E '^(dialogs|leaks|blank|story|crop|leak_decision|verdict):' "$RUN/review-9x16/review.txt" | tr '\n' ' ')"
fi
echo "e2e-live: review lines 16:9: $(grep -E '^(dialogs|leaks|blank|story|leak_decision|verdict):' "$RUN/review/review.txt" | tr '\n' ' ')"
for review_dir in review review-9x16; do
  if [ -f "$RUN/$review_dir/leaks.json" ]; then
    echo "e2e-live: $review_dir/leaks.json: $(jq -c '{engine, hits: (.hits | length)}' "$RUN/$review_dir/leaks.json")"
  fi
done
if [ "$VISUAL" = screenshots ]; then
  echo "e2e-live: shots: $(jq -c '[.shots[] | {name, source, width, height}]' "$RUN/shots/shots.json")"
fi
echo "e2e-live: project files outside brag-plus-runs unchanged (tree hash $TREE_BEFORE)"
echo "e2e-live: permission denials: $(printf '%s\n' "$DENIALS" | jq -r 'length') (none for the skill's own scripts)"
printf '%s\n' "$DENIALS" | jq -r '.[] | "  denied: " + ((.tool_input.command // .tool_name) | tostring | .[0:200])'
echo "e2e-live: OK"
