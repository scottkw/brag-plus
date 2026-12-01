#!/usr/bin/env bash
# Maintainer end-to-end harness: the Tidy fixture goes through every shipped stage script
# and comes out as the six delivered files. Needs the maintainer data dir (see 02-01-PLAN).
# Usage: bash scripts/fixture-pipeline-test.sh [--keep]
# Exit: 0 ok (last stdout line "fixture-pipeline: OK"), 3 missing tool, other = a stage failed.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"

KEEP=0
[ "${1:-}" != "--keep" ] || KEEP=1

REPO=$(pwd)
DATA=${BRAG_PLUS_DATA:-$HOME/.claude/plugins/data/brag-plus-inline}
SKILL=$REPO/skills/brag-plus
MUSIC=music/happy-beats-business-moves-vol-12-by-ende-dot-app.mp3

PREFLIGHT=$(mktemp "${TMPDIR:-/tmp}/brag-preflight.XXXXXX")
bash "$SKILL/scripts/preflight.sh" --data "$DATA" --skill "$SKILL" --mode mockup --voice kokoro >"$PREFLIGHT"
if ! tail -n 1 "$PREFLIGHT" | grep -qx $'summary\tmissing=0'; then
  echo "fixture-pipeline: tools missing (run the skill's tools stage):" >&2
  awk -F'\t' 'NR > 2 && $1 != "summary" && $2 != "ok" { print "  " $1 ": " $2 " " $5 }' "$PREFLIGHT" >&2
  rm -f "$PREFLIGHT"
  exit 3
fi

ROOT=$(mktemp -d "${TMPDIR:-/tmp}/brag-fixture.XXXXXX")
cleanup() {
  rm -f "$PREFLIGHT"
  if [ "$KEEP" -eq 1 ]; then echo "fixture-pipeline: kept $ROOT" >&2; else rm -rf "$ROOT"; fi
}
trap cleanup EXIT

PY=("$DATA/venv/bin/python" -I)
HF=(bash "$SKILL/scripts/hf.sh" --data "$DATA")
step() { echo "fixture-pipeline: $*"; }

step run.json
ANSWERS=$ROOT/interview.json
printf '%s\n' '{"topic":"Tidy demo","tone":"default","tone_words":null,"visual_mode":"mockup","voice":{"provider":"kokoro","voice":"am_puck","speed":0.95},"length_s":12,"format":"16:9","series":false,"site_url":null}' >"$ANSWERS"
RUN=$("${PY[@]}" "$SKILL/scripts/manifest.py" init --root "$ROOT" --answers-file "$ANSWERS")
[ ! -e "$ANSWERS" ] || { echo "fixture-pipeline: init left the interview file behind" >&2; exit 1; }
cp -R tests/fixtures/tidy-run/. "$RUN/"
cp "$PREFLIGHT" "$RUN/preflight.tsv"
"${PY[@]}" "$SKILL/scripts/manifest.py" resolved --run "$RUN" --data "$DATA" --preflight "$RUN/preflight.tsv"

step cues
"${PY[@]}" "$SKILL/scripts/cues.py" --run "$RUN" --cps 13
step synth
"${PY[@]}" "$SKILL/scripts/synth.py" --data "$DATA" --run "$RUN" --voice am_puck --speed 0.95
step transcribe
"${PY[@]}" "$SKILL/scripts/timing.py" transcribe --data "$DATA" --skill "$SKILL" --run "$RUN"
step place
"${PY[@]}" "$SKILL/scripts/timing.py" place --run "$RUN" --intro 2.5 --length 12
"${PY[@]}" "$SKILL/scripts/timing.py" vtt --run "$RUN"
"${PY[@]}" "$SKILL/scripts/timing.py" lanes --run "$RUN" --bed 0.30 --duck 0.10
jq -c '{video_end, drift}' "$RUN/timing.json"
step plant raster leak in 16:9 scene s2
# Pixels the scaffold text check cannot see; only the 16:9 composition gets it (tracked fixtures stay clean).
mkdir -p "$RUN/comp/assets/images"
cp tests/fixtures/leak-frames/planted-badge.png "$RUN/comp/assets/images/planted-badge.png"
awk '{ print } /data-composition-id="scene-s2"/ {
  print "    <img src=\"assets/images/planted-badge.png\" alt=\"\" style=\"position:absolute;left:1160px;top:940px;width:720px;height:120px\">" }' \
  "$RUN/comp/compositions/scene-s2.html" >"$RUN/scene-s2.planted"
mv "$RUN/scene-s2.planted" "$RUN/comp/compositions/scene-s2.html"
grep -q 'planted-badge.png' "$RUN/comp/compositions/scene-s2.html" ||
  { echo "fixture-pipeline: could not plant the badge in scene-s2.html" >&2; exit 1; }
step scaffold
"${PY[@]}" "$SKILL/scripts/scaffold.py" --skill "$SKILL" --data "$DATA" --run "$RUN" \
  --music "$MUSIC" --sfx "$RUN/sfx.json"
step shape_guard comp 16:9
"${PY[@]}" "$SKILL/scripts/shape_guard.py" comp --run "$RUN" --shape 16:9

step check
"${HF[@]}" check --json "$RUN/comp" >"$RUN/check.json" 2>"$RUN/check.err" || true
jq -e '.ok == true and .lint.errorCount == 0 and .browserSkipped == false' "$RUN/check.json" >/dev/null ||
  { echo "fixture-pipeline: check failed" >&2; jq -c '.lint.findings' "$RUN/check.json" >&2; exit 1; }
"${PY[@]}" "$SKILL/scripts/shape_guard.py" layout --shape 16:9 --check-json "$RUN/check.json"

step render
mkdir -p "$RUN/render"
t0=$(date +%s)
"${HF[@]}" render --quiet --fps 30 --quality delivery -o "$RUN/render/master.mp4" "$RUN/comp" \
  >"$RUN/render.log" 2>&1 || { tail -n 20 "$RUN/render.log" >&2; exit 1; }
echo "fixture-pipeline: render took $(($(date +%s) - t0)) s"

step encode
"${PY[@]}" "$SKILL/scripts/encode.py" --run "$RUN" --poster-at 8.5
step review frames
"${PY[@]}" "$SKILL/scripts/review.py" frames --run "$RUN"
step frame_scan scan
rc=0
"${PY[@]}" "$SKILL/scripts/frame_scan.py" scan --run "$RUN" >"$RUN/scan.out" || rc=$?
cat "$RUN/scan.out"
[ "$rc" -eq 1 ] || { echo "fixture-pipeline: the 16:9 scan exited $rc, expected 1 (the planted badge)" >&2; exit 1; }
jq -e '.hits | length == 1 and .[0].kind == "email" and .[0].text == "ops@example.com"
  and ([.[0].where[].image] | any(startswith("frames/") or startswith("scan/")))
  and ([.[0].where[].image] | any(. == "comp:assets/images/planted-badge.png"))' "$RUN/review/leaks.json" >/dev/null ||
  { echo "fixture-pipeline: the scan did not find the planted email in frames and in its source image:" >&2
    jq -c '.hits' "$RUN/review/leaks.json" >&2; exit 1; }
LEAK_ID=$(jq -r '.hits[0].id' "$RUN/review/leaks.json")
[ -s "$RUN/review/$(jq -r '.hits[0].crop' "$RUN/review/leaks.json")" ] ||
  { echo "fixture-pipeline: the planted hit has no crop image" >&2; exit 1; }
step planted email found: "$LEAK_ID"

# The user's answer goes through decide (04-05 leaves it un-pre-approved, so a real run asks twice).
step frame_scan decide "$LEAK_ID"
"${PY[@]}" "$SKILL/scripts/frame_scan.py" decide --run "$RUN" --hit "$LEAK_ID" --choice accept
jq -e --arg sha "$(jq -r .sha256 "$RUN/encode/encode.json")" --arg id "$LEAK_ID" \
  --arg th "$(jq -r '.hits[0].text_sha256' "$RUN/review/leaks.json")" \
  '.leaks | length == 1 and .[0].choice == "accept" and .[0].kind == "email" and .[0].hit == $id
    and .[0].encode_sha256 == $sha and .[0].text_sha256 == $th' "$RUN/run.json" >/dev/null ||
  { echo "fixture-pipeline: run.json does not hold the accept record for the planted hit:" >&2
    jq -c '.leaks' "$RUN/run.json" >&2; exit 1; }
[ "$(grep -c 'ops@example.com' "$RUN/run.json" || true)" = 0 ] ||
  { echo "fixture-pipeline: run.json holds the full matched text" >&2; exit 1; }

# Harness stand-in so delivery can run unattended. It is not a review: nobody viewed these frames.
{
  echo "# HARNESS STAND-IN, NOT A REVIEW: written by fixture-pipeline-test.sh without viewing any image."
  echo "encode_sha256: $(jq -r .sha256 "$RUN/encode/encode.json")"
  while IFS= read -r name; do echo "viewed: $name"; done <"$RUN/review/required.txt"
  jq -r '.frames | to_entries[] | select(.value.blank) | "blank_ack: " + .key' "$RUN/review/blank.json"
  echo "leak_decision: $LEAK_ID accept"
  printf 'dialogs: ok\nleaks: ok\nblank: ok\nstory: ok\nverdict: PASS\n'
} >"$RUN/review/review.txt"

deliver() {
  "${PY[@]}" "$SKILL/scripts/deliver.py" --skill "$SKILL" --run "$RUN" --name tidy-demo \
    --music "$MUSIC" --sfx "$RUN/sfx.json"
}
step deliver
base=$(deliver)
[ "$base" = "tidy-demo" ] || { echo "fixture-pipeline: expected base tidy-demo, got $base" >&2; exit 1; }
D=$RUN/deliver
for f in mp4 poster.webp poster.jpg vtt embed.html json; do
  [ -s "$D/tidy-demo.$f" ] || { echo "fixture-pipeline: missing tidy-demo.$f" >&2; exit 1; }
done

step run.json stage record
"${PY[@]}" "$SKILL/scripts/manifest.py" stage --run "$RUN" --name deliver --status "done" \
  --artifact deliver/tidy-demo.json --artifact deliver/tidy-demo.mp4
"${PY[@]}" "$SKILL/scripts/manifest.py" show --run "$RUN" >"$RUN/run.shown.json"
jq -e '.interview.visual_mode == "mockup" and .resolved.data_dir == "'"$DATA"'" and (.stages | map(.name) == ["deliver"])
  and (.stages[0].artifacts | length == 2) and (.leaks | length) == 1' "$RUN/run.shown.json" >/dev/null ||
  { echo "fixture-pipeline: run.json does not hold the interview, resolved tools and deliver record" >&2; exit 1; }

step verify delivered mp4
"${PY[@]}" "$SKILL/scripts/encode.py" verify "$D/tidy-demo.mp4" >"$RUN/verify.json"
jq -c '{integrated_lufs, true_peak_dbtp, duration}' "$RUN/verify.json"

cues=$(jq '.cues | length' "$RUN/cues.json")
vtt_cues=$(grep -c -e '-->' "$D/tidy-demo.vtt" || true)
[ "$vtt_cues" -eq "$cues" ] || { echo "fixture-pipeline: VTT has $vtt_cues cues, expected $cues" >&2; exit 1; }
tracks=$(grep -c '<track ' "$D/tidy-demo.embed.html" || true)
default_tracks=$(grep -c '<track default ' "$D/tidy-demo.embed.html" || true)
{ [ "$tracks" -eq 1 ] && [ "$default_tracks" -eq 1 ]; } ||
  { echo "fixture-pipeline: embed needs exactly one default track" >&2; exit 1; }

step revision naming
first_set() { shasum -a 256 "$D"/tidy-demo.{mp4,poster.webp,poster.jpg,vtt,embed.html,json}; }
before=$(first_set)
[ "$(deliver)" = "tidy-demo.r2" ] || { echo "fixture-pipeline: second delivery was not tidy-demo.r2" >&2; exit 1; }
[ "$(first_set)" = "$before" ] ||
  { echo "fixture-pipeline: second delivery touched tidy-demo" >&2; exit 1; }

refuses() { # refuses LABEL: delivery must exit non-zero and leave deliver/ unchanged
  local snap
  snap=$(find "$D" -type f -exec shasum -a 256 {} + | sort)
  if deliver >/dev/null 2>"$RUN/refusal.err"; then
    echo "fixture-pipeline: delivery accepted $1" >&2
    exit 1
  fi
  [ "$(find "$D" -type f -exec shasum -a 256 {} + | sort)" = "$snap" ] ||
    { echo "fixture-pipeline: refusal for $1 changed deliver/" >&2; exit 1; }
  echo "fixture-pipeline: refused $1"
}
step gate refusals
cp "$RUN/review/review.txt" "$RUN/review.good"
sed 's/^verdict: PASS$/verdict: FAIL/' "$RUN/review.good" >"$RUN/review/review.txt"
refuses "verdict FAIL"
sed 's/^encode_sha256: .*/encode_sha256: 0000000000000000000000000000000000000000000000000000000000000000/' \
  "$RUN/review.good" >"$RUN/review/review.txt"
refuses "another encode's sha256"
# Leak scan refusals, before the encode is touched: each review.txt below is newer than
# leaks.json and the encode, so only the named reason can refuse.
grep -v '^leak_decision:' "$RUN/review.good" >"$RUN/review/review.txt"
refuses "an undecided leak hit"
sed 's/^leak_decision: \(.*\) accept$/leak_decision: \1 mask/' "$RUN/review.good" >"$RUN/review/review.txt"
refuses "a hit marked mask"
cp "$RUN/review.good" "$RUN/review/review.txt"
"${PY[@]}" "$SKILL/scripts/frame_scan.py" decide --run "$RUN" --hit "$LEAK_ID" --choice mask >/dev/null
refuses "run.json disagreeing with review.txt"
"${PY[@]}" "$SKILL/scripts/frame_scan.py" decide --run "$RUN" --hit "$LEAK_ID" --choice accept >/dev/null
cp "$RUN/review.good" "$RUN/review/review.txt"
mv "$RUN/review/leaks.json" "$RUN/leaks.aside"
refuses "a missing leak scan"
cp "$RUN/leaks.aside" "$RUN/review/leaks.json"
touch "$RUN/review/review.txt" # newer than the restored leaks.json again
cp "$RUN/review.good" "$RUN/review/review.txt"
touch "$RUN/encode/web.mp4" # the encode is now newer than the review
refuses "a review older than the encode"
rm "$RUN/review/review.txt"
refuses "a missing review.txt"

# 9:16: the same narration, a composition authored for 1080x1920 (never a crop of the 16:9 render).
step scaffold 9:16
"${PY[@]}" "$SKILL/scripts/scaffold.py" --skill "$SKILL" --data "$DATA" --run "$RUN" \
  --music "$MUSIC" --sfx "$RUN/sfx.json" --shape 9:16
step shape_guard comp 9:16
"${PY[@]}" "$SKILL/scripts/shape_guard.py" comp --run "$RUN" --shape 9:16
step check 9:16
"${HF[@]}" check --json "$RUN/comp-9x16" >"$RUN/check-9x16.json" 2>"$RUN/check-9x16.err" || true
jq -e '.ok == true and .lint.errorCount == 0 and .browserSkipped == false
  and ([.layout.findings[]? | select(.code == "outside_safe_zone")] | length == 0)' "$RUN/check-9x16.json" >/dev/null ||
  { echo "fixture-pipeline: 9:16 check failed" >&2; jq -c '.lint.findings, .layout.findings' "$RUN/check-9x16.json" >&2; exit 1; }
"${PY[@]}" "$SKILL/scripts/shape_guard.py" layout --shape 9:16 --check-json "$RUN/check-9x16.json"
step render 9:16
"${HF[@]}" render --quiet --fps 30 --quality delivery -o "$RUN/render/master-9x16.mp4" "$RUN/comp-9x16" \
  >"$RUN/render-9x16.log" 2>&1 || { tail -n 20 "$RUN/render-9x16.log" >&2; exit 1; }
size=$(ffprobe -v error -select_streams v:0 -show_entries stream=width,height -of csv=p=0 "$RUN/render/master-9x16.mp4")
[ "$size" = "1080,1920" ] || { echo "fixture-pipeline: 9:16 master is $size, expected 1080,1920" >&2; exit 1; }
step voice bytes 9:16
for wav in "$RUN"/comp/assets/vo/*.wav; do
  name=$(basename "$wav")
  for other in "$RUN/comp-9x16/assets/vo/$name" "$RUN/voice/$name"; do
    cmp "$wav" "$other" || { echo "fixture-pipeline: $name differs between shapes" >&2; exit 1; }
  done
done
step encode 9:16
"${PY[@]}" "$SKILL/scripts/encode.py" --run "$RUN" --poster-at 8.5 --shape 9:16
step review frames 9:16
"${PY[@]}" "$SKILL/scripts/review.py" frames --run "$RUN" --shape 9:16
step frame_scan scan 9:16
"${PY[@]}" "$SKILL/scripts/frame_scan.py" scan --run "$RUN" --shape 9:16 ||
  { echo "fixture-pipeline: the unplanted 9:16 scan did not exit 0" >&2; exit 1; }
jq -e '.hits == []' "$RUN/review-9x16/leaks.json" >/dev/null ||
  { echo "fixture-pipeline: the 9:16 scan reported hits" >&2; exit 1; }
{
  echo "# HARNESS STAND-IN, NOT A REVIEW: written by fixture-pipeline-test.sh without viewing any image."
  echo "encode_sha256: $(jq -r .sha256 "$RUN/encode-9x16/encode.json")"
  while IFS= read -r name; do echo "viewed: $name"; done <"$RUN/review-9x16/required.txt"
  jq -r '.frames | to_entries[] | select(.value.blank) | "blank_ack: " + .key' "$RUN/review-9x16/blank.json"
  printf 'dialogs: ok\nleaks: ok\nblank: ok\nstory: ok\ncrop: ok\nverdict: PASS\n'
} >"$RUN/review-9x16/review.txt"
step deliver 9:16
base=$("${PY[@]}" "$SKILL/scripts/deliver.py" --skill "$SKILL" --run "$RUN" --name tidy-demo \
  --music "$MUSIC" --sfx "$RUN/sfx.json" --shape 9:16)
[ "$base" = "tidy-demo-9x16" ] || { echo "fixture-pipeline: expected base tidy-demo-9x16, got $base" >&2; exit 1; }
for f in mp4 poster.webp poster.jpg vtt embed.html json; do
  [ -s "$D/tidy-demo-9x16.$f" ] || { echo "fixture-pipeline: missing tidy-demo-9x16.$f" >&2; exit 1; }
done
grep -q 'width="1080" height="1920"' "$D/tidy-demo-9x16.embed.html" ||
  { echo "fixture-pipeline: 9:16 embed is not 1080x1920" >&2; exit 1; }
[ "$(grep -c '<track default ' "$D/tidy-demo-9x16.embed.html" || true)" -eq 1 ] ||
  { echo "fixture-pipeline: 9:16 embed needs exactly one default track" >&2; exit 1; }
[ "$(jq -r '.shape, .schema_version' "$D/tidy-demo-9x16.json" | paste -sd, -)" = "9:16,2" ] ||
  { echo "fixture-pipeline: 9:16 delivery json has the wrong shape or schema_version" >&2; exit 1; }
step verify delivered 9:16 mp4
"${PY[@]}" "$SKILL/scripts/encode.py" verify "$D/tidy-demo-9x16.mp4" >"$RUN/verify-9x16.json"
jq -c '{integrated_lufs, true_peak_dbtp, duration}' "$RUN/verify-9x16.json"

# Re-open on the real artifacts: record every stage, then add a format and see exactly its stages go missing.
step reopen.py plan on the recorded run
cp "$RUN/review.good" "$RUN/review/review.txt" # the refusal checks above left no review.txt
printf '%s\n' '# Tidy demo' 'A twelve second tour of the Tidy task list.' >"$RUN/plan.md"
ANSWERS2=$ROOT/interview-formats.json
write_formats() { # write_formats JSON-ARRAY: the interview with that formats list, applied through manifest.py
  printf '%s\n' '{"topic":"Tidy demo","tone":"default","tone_words":null,"visual_mode":"mockup","voice":{"provider":"kokoro","voice":"am_puck","speed":0.95,"model":null},"length_s":12,"formats":'"$1"',"series":false,"site_url":null}' >"$ANSWERS2"
  "${PY[@]}" "$SKILL/scripts/manifest.py" interview --run "$RUN" --answers-file "$ANSWERS2"
}
write_formats '["16:9","9:16"]'
record() { # record NAME [--shape S] ARTIFACT...: manifest.py stage, status done
  local name=$1 shape=() args=()
  shift
  if [ "${1:-}" = "--shape" ]; then shape=(--shape "$2"); shift 2; fi
  for a in "$@"; do args+=(--artifact "$a"); done
  "${PY[@]}" "$SKILL/scripts/manifest.py" stage --run "$RUN" --name "$name" --status "done" ${shape[@]+"${shape[@]}"} "${args[@]}"
}
record facts facts.md
record plan plan.md
record storyboard storyboard.md
record cues cues.json
record voice voice/durations.json
record timing timing.json captions.vtt bed-lane.json
record compose --shape 16:9 comp/index.html
record render --shape 16:9 render/master.mp4
record encode --shape 16:9 encode/encode.json encode/web.mp4
record review --shape 16:9 review/review.txt
record deliver --shape 16:9 deliver/tidy-demo.r2.json
record compose --shape 9:16 comp-9x16/index.html
record render --shape 9:16 render/master-9x16.mp4
record encode --shape 9:16 encode-9x16/encode.json encode-9x16/web.mp4
record review --shape 9:16 review-9x16/review.txt
record deliver --shape 9:16 deliver/tidy-demo-9x16.json
reopen_plan() { "${PY[@]}" "$SKILL/scripts/reopen.py" plan --run "$RUN" --json; }
rows=$(reopen_plan)
printf '%s\n' "$rows" | jq -e 'length == 16 and all(.[]; .state == "fresh")' >/dev/null ||
  { echo "fixture-pipeline: re-open: a fully recorded run must show every row fresh:" >&2
    printf '%s\n' "$rows" | jq -c '.[] | select(.state != "fresh") | {name, shape, state, reasons}' >&2; exit 1; }
write_formats '["16:9","9:16","1:1"]'
rows=$(reopen_plan)
printf '%s\n' "$rows" | jq -e '[.[] | select(.state != "fresh") | .name + "@" + .shape + ":" + .state] | sort
  == ["compose@1:1:missing","deliver@1:1:missing","encode@1:1:missing","render@1:1:missing","review@1:1:missing"]' >/dev/null ||
  { echo "fixture-pipeline: re-open: adding 1:1 must list exactly its five stages as missing:" >&2
    printf '%s\n' "$rows" | jq -c '.[] | select(.state != "fresh") | {name, shape, state, reasons}' >&2; exit 1; }
printf '%s\n' "$rows" | jq -e '[.[] | select(.state == "fresh")] | length == 16' >/dev/null ||
  { echo "fixture-pipeline: re-open: every other row must stay fresh" >&2; exit 1; }
step reopen: 1:1 adds exactly five stages

echo "fixture-pipeline: OK"
