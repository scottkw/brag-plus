#!/usr/bin/env bash
# Maintainer end-to-end harness for screenshot mode: the Tidy web app is served on loopback,
# captured by Playwright, composed into pan/zoom scenes and rendered, and pixel checks prove
# each scene shows the part of the screen it moves to. Needs the maintainer data dir
# (see 02-01-PLAN) plus Playwright 1.65.1 under $DATA/pw and its cached headless shell.
# Every delivery (deliver.py, tidy-shots in 16:9 and 9:16, tidy-masked, tidy-mac) comes after
# frame_scan.py scan; the masked one proves a planted email is flagged, blurred with shots.py
# mask at the hit's box, rebuilt and scanned clean.
# With --mac a final leg captures a real macOS test window with screencapture (needs Screen
# Recording for the app running this script; without it the run stops with exit 3).
# Usage: bash scripts/shots-pipeline-test.sh [--keep] [--mac]
# Exit: 0 ok (last stdout line "shots-pipeline: OK"), 2 usage, 3 missing tool or grant,
#       other = a stage failed.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"

KEEP=0 MAC=0
for arg in "$@"; do
  case "$arg" in
    --keep) KEEP=1 ;;
    --mac) MAC=1 ;;
    *) echo "usage: shots-pipeline-test.sh [--keep] [--mac]" >&2; exit 2 ;;
  esac
done

REPO=$(pwd)
DATA=${BRAG_PLUS_DATA:-$HOME/.claude/plugins/data/brag-plus-inline}
SKILL=$REPO/skills/brag-plus
MUSIC=music/happy-beats-business-moves-vol-12-by-ende-dot-app.mp3
BACKDROP=14151b

MODES=screenshots-web
[ "$MAC" -eq 0 ] || MODES=screenshots-web,screenshots-mac
PREFLIGHT=$(mktemp "${TMPDIR:-/tmp}/brag-preflight.XXXXXX")
bash "$SKILL/scripts/preflight.sh" --data "$DATA" --skill "$SKILL" --mode "$MODES" --voice kokoro >"$PREFLIGHT"
if ! tail -n 1 "$PREFLIGHT" | grep -qx $'summary\tmissing=0'; then
  echo "shots-pipeline: tools missing (run the skill's tools stage):" >&2
  awk -F'\t' 'NR > 2 && $1 != "summary" && $2 != "ok" { print "  " $1 ": " $2 " " $5 }' "$PREFLIGHT" >&2
  rm -f "$PREFLIGHT"
  exit 3
fi

ROOT=$(mktemp -d "${TMPDIR:-/tmp}/brag-shots.XXXXXX")
SERVER_PID="" LEAKY_PID="" FIXTURE_PID=""
cleanup() {
  rm -f "$PREFLIGHT"
  # Stopped by their PIDs, never by name (gotcha 30).
  [ -z "$SERVER_PID" ] || kill "$SERVER_PID" 2>/dev/null || true
  [ -z "$LEAKY_PID" ] || kill "$LEAKY_PID" 2>/dev/null || true
  [ -z "$FIXTURE_PID" ] || kill "$FIXTURE_PID" 2>/dev/null || true
  if [ "$KEEP" -eq 1 ]; then echo "shots-pipeline: kept $ROOT" >&2; else rm -rf "$ROOT"; fi
}
trap cleanup EXIT

PY=("$DATA/venv/bin/python" -I)
HF=(bash "$SKILL/scripts/hf.sh" --data "$DATA")
step() { echo "shots-pipeline: $*"; }
fail() { echo "shots-pipeline: $*" >&2; exit 1; }

step serve the Tidy app on loopback
mkdir "$ROOT/app"
cp tests/fixtures/tidy-app/src/* "$ROOT/app/"
PORT=$("${PY[@]}" -c 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])')
python3 -m http.server "$PORT" --bind 127.0.0.1 --directory "$ROOT/app" >/dev/null 2>&1 &
SERVER_PID=$!
for _ in $(seq 1 50); do
  curl -sf "http://127.0.0.1:$PORT/" >/dev/null && break
  sleep 0.1
done
curl -sf "http://127.0.0.1:$PORT/" >/dev/null || fail "the loopback server did not answer"

step run.json
ANSWERS=$ROOT/interview.json
printf '%s\n' '{"topic":"Tidy demo","tone":"default","tone_words":null,"visual_mode":"screenshots","voice":{"provider":"kokoro","voice":"am_puck","speed":0.95,"model":null},"length_s":12,"formats":["16:9","9:16","1:1"],"series":false,"site_url":null}' >"$ANSWERS"
RUN=$("${PY[@]}" "$SKILL/scripts/manifest.py" init --root "$ROOT" --answers-file "$ANSWERS")
cp -R tests/fixtures/tidy-run/. "$RUN/"
cp "$PREFLIGHT" "$RUN/preflight.tsv"
"${PY[@]}" "$SKILL/scripts/manifest.py" resolved --run "$RUN" --data "$DATA" --preflight "$RUN/preflight.tsv"

step cues, synth, transcribe, place
"${PY[@]}" "$SKILL/scripts/cues.py" --run "$RUN" --cps 13
"${PY[@]}" "$SKILL/scripts/synth.py" --data "$DATA" --run "$RUN" --voice am_puck --speed 0.95
"${PY[@]}" "$SKILL/scripts/timing.py" transcribe --data "$DATA" --skill "$SKILL" --run "$RUN"
"${PY[@]}" "$SKILL/scripts/timing.py" place --run "$RUN" --intro 2.5 --length 12
"${PY[@]}" "$SKILL/scripts/timing.py" vtt --run "$RUN"
"${PY[@]}" "$SKILL/scripts/timing.py" lanes --run "$RUN" --bed 0.30 --duck 0.10
jq -c '{video_end, scenes: [.scenes[] | {id, start, end}]}' "$RUN/timing.json"

step shots.py web
mkdir -p "$RUN/shots"
printf '%s\n' '{"base_url":"http://127.0.0.1:'"$PORT"'/","viewport":[1440,900],"color_scheme":"light","shots":[{"name":"today","path":"/","wait_for":"#tasks li","mask":[],"full_page":false}]}' >"$RUN/shots/web.json"
"${PY[@]}" "$SKILL/scripts/shots.py" web --run "$RUN" --data "$DATA"
[ "$(ffprobe -v error -select_streams v:0 -show_entries stream=width,height -of csv=p=0 "$RUN/shots/today.png")" = "2880,1800" ] ||
  fail "shots/today.png is not 2880x1800"
! compgen -G "$RUN/shots/.capture-*" >/dev/null || fail "capture left a job file or PNG behind"
jq -e '.shots | length == 1 and .[0].scale == 2 and (.[0] | has("url") | not)' "$RUN/shots/shots.json" >/dev/null ||
  fail "shots.json does not describe one 2x shot without a URL"

# Rectangles are source-normalized [x, y, w, h]. Each "to" is a window of panel size in source
# pixels, so no zoom needs scale above 1: S1 opens on the whole shot and lands on the header,
# S2 pans from the header window down to the task list. 9:16 (a 768x456 focus panel) and 1:1
# (1080x1080) get their own windows through per_shape; nothing is cropped from the 16:9 render.
step shots/plan.json
printf '%s\n' '{"schema_version":1,"backdrop":"#'"$BACKDROP"'","scenes":[
 {"scene":"S1","shot":"today","from":[0,0,1,1],"to":[0.1667,0.0333,0.6667,0.6],"ease":"power2.inOut",
  "per_shape":{"9:16":{"to":[0.3667,0.2067,0.2667,0.2533]},"1:1":{"to":[0.3125,0.0333,0.375,0.6]}}},
 {"scene":"S2","shot":"today","from":[0.1667,0.0333,0.6667,0.6],"to":[0.1667,0.2556,0.6667,0.6],"ease":"power2.inOut",
  "per_shape":{"9:16":{"from":[0.3667,0.2067,0.2667,0.2533],"to":[0.3667,0.3789,0.2667,0.2533]},
               "1:1":{"from":[0.3125,0.0333,0.375,0.6],"to":[0.3125,0.2,0.375,0.6]}}}]}' >"$RUN/shots/plan.json"

ssim() { # ssim A B: the SSIM "All" value of two same-size images
  ffmpeg -hide_banner -i "$1" -i "$2" -lavfi ssim -f null - 2>&1 | sed -n 's/.*All:\([0-9.]*\).*/\1/p' | tail -n 1
}
view_ssim() { # view_ssim FRAME STILL BX BY BW BH X Y SCALE: panel of FRAME vs the still placed at X Y SCALE
  local frame=$1 still=$2 bx=$3 by=$4 bw=$5 bh=$6 x=$7 y=$8 s=$9 dims sw sh
  dims=$(ffprobe -v error -select_streams v:0 -show_entries stream=width,height -of csv=p=0 "$still")
  sw=$(awk -v s="$s" -v w="${dims%,*}" 'BEGIN { printf "%d", w * s + 0.5 }')
  sh=$(awk -v s="$s" -v h="${dims#*,}" 'BEGIN { printf "%d", h * s + 0.5 }')
  x=$(awk -v x="$x" 'BEGIN { printf "%d", x + (x < 0 ? -0.5 : 0.5) }')
  y=$(awk -v y="$y" 'BEGIN { printf "%d", y + (y < 0 ? -0.5 : 0.5) }')
  ffmpeg -v error -y -i "$frame" -vf "crop=$bw:$bh:$bx:$by" -frames:v 1 "$ROOT/panel-actual.png"
  ffmpeg -v error -y -i "$still" -f lavfi -i "color=c=0x$BACKDROP:s=${bw}x$bh" \
    -filter_complex "[0:v]scale=$sw:$sh:flags=lanczos[a];[1:v][a]overlay=x=$x:y=$y:format=rgb" \
    -frames:v 1 "$ROOT/panel-expected.png"
  ssim "$ROOT/panel-actual.png" "$ROOT/panel-expected.png"
}
focus_ssim() { # focus_ssim FRAME LAYOUT SCENE-INDEX from|to: the focus panel vs the still moved to that view
  local frame=$1 layout=$2 i=$3 view=$4 bx by bw bh x y s
  read -r bx by bw bh <<<"$(jq -r ".scenes[$i].panels[-1].box | map(tostring) | join(\" \")" "$layout")"
  read -r x y s <<<"$(jq -r ".scenes[$i].$view | \"\(.x) \(.y) \(.scale)\"" "$layout")"
  view_ssim "$frame" "$RUN/shots/$(jq -r ".scenes[$i].shot" "$layout").png" "$bx" "$by" "$bw" "$bh" "$x" "$y" "$s"
}

shape_leg() { # shape_leg --shape S COMP-FOLDER CHECK-JSON-NAME: compose, scaffold, gate, snapshot, pixel-check one shape
  local shape=$2 comp=$3 tag=$4 layout times paths i scene frame to ctx bx by bw bh still
  step "shots.py compose --shape $shape"
  "${PY[@]}" "$SKILL/scripts/shots.py" compose --run "$RUN" --shape "$shape"
  layout=$RUN/$comp/shots-layout.json
  jq -e '.scenes | length == 2' "$layout" >/dev/null || fail "$shape: shots-layout.json does not list two scenes"
  step "scaffold $shape"
  "${PY[@]}" "$SKILL/scripts/scaffold.py" --skill "$SKILL" --data "$DATA" --run "$RUN" \
    --music "$MUSIC" --sfx "$RUN/sfx.json" --shape "$shape"
  "${PY[@]}" "$SKILL/scripts/shape_guard.py" comp --run "$RUN" --shape "$shape"
  step "check $shape"
  "${HF[@]}" check --json "$RUN/$comp" >"$RUN/$tag.json" 2>"$RUN/$tag.err" || true
  jq -e '.ok == true and .lint.errorCount == 0 and .browserSkipped == false
    and ([.layout.findings[]? | select(.code == "outside_safe_zone")] | length == 0)' "$RUN/$tag.json" >/dev/null ||
    { jq -c '.lint.findings, .layout.findings' "$RUN/$tag.json" >&2; fail "$shape: check failed"; }
  "${PY[@]}" "$SKILL/scripts/shape_guard.py" layout --shape "$shape" --check-json "$RUN/$tag.json"
  step "snapshot $shape at each hold time"
  times=$(jq -r '[.scenes[].hold_at | tostring] | join(",")' "$layout")
  "${HF[@]}" snapshot --at "$times" --json -o "$RUN/snap-$tag" "$RUN/$comp" >"$RUN/snap-$tag.log" 2>&1 ||
    { tail -n 20 "$RUN/snap-$tag.log" >&2; fail "$shape: snapshot failed"; }
  paths=$(sed -n '/^{$/,$p' "$RUN/snap-$tag.log" | jq -r '.frames[].path')
  for i in 0 1; do
    scene=$(jq -r ".scenes[$i].scene" "$layout")
    frame=$(printf '%s\n' "$paths" | sed -n "$((i + 1))p")
    to=$(focus_ssim "$frame" "$layout" "$i" to)
    echo "shots-pipeline: $shape $scene focus ssim(to)=$to"
    awk -v t="$to" 'BEGIN { exit !(t >= 0.85) }' || fail "$shape $scene: focus panel does not match the to rectangle"
    if [ "$(jq -r ".scenes[$i].panels | length" "$layout")" -eq 2 ]; then
      read -r bx by bw bh <<<"$(jq -r ".scenes[$i].panels[0].box | map(tostring) | join(\" \")" "$layout")"
      still=$RUN/shots/$(jq -r ".scenes[$i].shot" "$layout").png
      ctx=$(view_ssim "$frame" "$still" "$bx" "$by" "$bw" "$bh" 0 0 \
        "$(awk -v w="$bw" -v s="$(ffprobe -v error -select_streams v:0 -show_entries stream=width -of csv=p=0 "$still")" 'BEGIN { print w / s }')")
      echo "shots-pipeline: $shape $scene context ssim(whole shot)=$ctx"
      awk -v t="$ctx" 'BEGIN { exit !(t >= 0.85) }' || fail "$shape $scene: context panel does not show the whole shot"
    fi
  done
}

step shots.py compose 16:9
"${PY[@]}" "$SKILL/scripts/shots.py" compose --run "$RUN"
LAYOUT=$RUN/comp/shots-layout.json
jq -e '.scenes | length == 2' "$LAYOUT" >/dev/null || fail "shots-layout.json does not list two scenes"

step scaffold
"${PY[@]}" "$SKILL/scripts/scaffold.py" --skill "$SKILL" --data "$DATA" --run "$RUN" \
  --music "$MUSIC" --sfx "$RUN/sfx.json"
step shape_guard comp 16:9
"${PY[@]}" "$SKILL/scripts/shape_guard.py" comp --run "$RUN" --shape 16:9
step check
"${HF[@]}" check --json "$RUN/comp" >"$RUN/check.json" 2>"$RUN/check.err" || true
jq -e '.ok == true and .lint.errorCount == 0 and .browserSkipped == false' "$RUN/check.json" >/dev/null ||
  { jq -c '.lint.findings' "$RUN/check.json" >&2; fail "check failed"; }
"${PY[@]}" "$SKILL/scripts/shape_guard.py" layout --shape 16:9 --check-json "$RUN/check.json"

step render
mkdir -p "$RUN/render"
"${HF[@]}" render --quiet --fps 30 --quality delivery -o "$RUN/render/master.mp4" "$RUN/comp" \
  >"$RUN/render.log" 2>&1 || { tail -n 20 "$RUN/render.log" >&2; fail "render failed"; }
step encode
"${PY[@]}" "$SKILL/scripts/encode.py" --run "$RUN" --poster-at 8.5
step review frames
"${PY[@]}" "$SKILL/scripts/review.py" frames --run "$RUN"

step pixel check: each hold frame shows the to view, not the from view
for i in 0 1; do
  scene=$(jq -r ".scenes[$i].scene" "$LAYOUT")
  hold=$(jq -r ".scenes[$i].hold_at" "$LAYOUT")
  ffmpeg -v error -y -ss "$hold" -i "$RUN/encode/web.mp4" -frames:v 1 "$ROOT/hold-$scene.png"
  to=$(focus_ssim "$ROOT/hold-$scene.png" "$LAYOUT" "$i" to)
  from=$(focus_ssim "$ROOT/hold-$scene.png" "$LAYOUT" "$i" from)
  echo "shots-pipeline: $scene hold $hold s: ssim(to)=$to ssim(from)=$from"
  awk -v t="$to" -v f="$from" 'BEGIN { exit !(t >= 0.80 && t > f) }' ||
    fail "$scene: the hold frame does not match the to rectangle (need ssim(to) >= 0.80 and above ssim(from))"
done

# Shared by the delivery legs. gate_shape: scaffold and the gates for a composed shape.
# render_encode: master, encode, review frames. scan_deliver: the privacy scan must be clean
# and list the named still, then a stand-in review and a deliver.py run that must print the
# name and leave six files.
suffix() { if [ "$1" = 16:9 ]; then echo ""; else echo "-9x16"; fi; }
gate_shape() { # gate_shape SHAPE
  local shape=$1 sfx
  sfx=$(suffix "$shape")
  "${PY[@]}" "$SKILL/scripts/scaffold.py" --skill "$SKILL" --data "$DATA" --run "$RUN" \
    --music "$MUSIC" --sfx "$RUN/sfx.json" --shape "$shape"
  "${PY[@]}" "$SKILL/scripts/shape_guard.py" comp --run "$RUN" --shape "$shape"
  "${HF[@]}" check --json "$RUN/comp$sfx" >"$RUN/check-gate.json" 2>"$RUN/check-gate.err" || true
  jq -e '.ok == true and .lint.errorCount == 0 and .browserSkipped == false
    and ([.layout.findings[]? | select(.code == "outside_safe_zone")] | length == 0)' "$RUN/check-gate.json" >/dev/null ||
    { jq -c '.lint.findings, .layout.findings' "$RUN/check-gate.json" >&2; fail "$shape: check failed"; }
  "${PY[@]}" "$SKILL/scripts/shape_guard.py" layout --shape "$shape" --check-json "$RUN/check-gate.json"
}
render_encode() { # render_encode SHAPE
  local shape=$1 sfx
  sfx=$(suffix "$shape")
  "${HF[@]}" render --quiet --fps 30 --quality delivery -o "$RUN/render/master$sfx.mp4" "$RUN/comp$sfx" \
    >"$RUN/render-gate.log" 2>&1 || { tail -n 20 "$RUN/render-gate.log" >&2; fail "$shape: render failed"; }
  "${PY[@]}" "$SKILL/scripts/encode.py" --run "$RUN" --poster-at 8.5 --shape "$shape"
  "${PY[@]}" "$SKILL/scripts/review.py" frames --run "$RUN" --shape "$shape"
}
scan_deliver() { # scan_deliver SHAPE NAME STILL
  local shape=$1 name=$2 still=$3 sfx rc=0 base f
  sfx=$(suffix "$shape")
  step "frame_scan scan $shape"
  "${PY[@]}" "$SKILL/scripts/frame_scan.py" scan --run "$RUN" --shape "$shape" || rc=$?
  [ "$rc" -eq 0 ] || fail "$shape: the privacy scan did not exit 0 (exit $rc)"
  jq -e --arg a "assets/shots/$still.png" '.hits == [] and (.scanned.assets | has($a))' \
    "$RUN/review$sfx/leaks.json" >/dev/null ||
    fail "$shape: leaks.json is not clean or does not list assets/shots/$still.png"
  {
    echo "# HARNESS STAND-IN, NOT A REVIEW: written by shots-pipeline-test.sh without viewing any image."
    echo "encode_sha256: $(jq -r .sha256 "$RUN/encode$sfx/encode.json")"
    while IFS= read -r frame; do echo "viewed: $frame"; done <"$RUN/review$sfx/required.txt"
    jq -r '.frames | to_entries[] | select(.value.blank) | "blank_ack: " + .key' "$RUN/review$sfx/blank.json"
    printf 'dialogs: ok\nleaks: ok\nblank: ok\nstory: ok\n'
    [ "$shape" = 16:9 ] || echo "crop: ok"
    echo "verdict: PASS"
  } >"$RUN/review$sfx/review.txt"
  step "deliver $name"
  base=$("${PY[@]}" "$SKILL/scripts/deliver.py" --skill "$SKILL" --run "$RUN" --name "$name" \
    --music "$MUSIC" --sfx "$RUN/sfx.json" --shape "$shape")
  [ "$base" = "$name$sfx" ] || fail "delivery printed $base, expected $name$sfx"
  for f in mp4 poster.webp poster.jpg vtt embed.html json; do
    [ -s "$RUN/deliver/$base.$f" ] || fail "missing $base.$f"
  done
  echo "shots-pipeline: delivered $base"
}

shape_leg --shape 9:16 comp-9x16 check-9x16
shape_leg --shape 1:1 comp-1x1 check-1x1

# Delivery: the scanned stills reach delivery in 16:9 and 9:16 (the 16:9 and 9:16 compositions
# built above), then a capture that shows an email is masked, rebuilt and delivered clean.
scan_deliver 16:9 tidy-shots today
render_encode 9:16
scan_deliver 9:16 tidy-shots today

step mask flow: serve a copy of the app that shows an email
mkdir "$ROOT/leaky-app"
cp "$ROOT/app/"* "$ROOT/leaky-app/"
sed 's|<p class="date">Tuesday, 14 May</p>|&<p class="date">Signed in as ops@example.com</p>|' \
  "$ROOT/app/index.html" >"$ROOT/leaky-app/index.html"
grep -q 'ops@example.com' "$ROOT/leaky-app/index.html" || fail "the leaky copy has no email line"
LEAKY_PORT=$("${PY[@]}" -c 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])')
python3 -m http.server "$LEAKY_PORT" --bind 127.0.0.1 --directory "$ROOT/leaky-app" >/dev/null 2>&1 &
LEAKY_PID=$!
for _ in $(seq 1 50); do
  curl -sf "http://127.0.0.1:$LEAKY_PORT/" >/dev/null && break
  sleep 0.1
done
curl -sf "http://127.0.0.1:$LEAKY_PORT/" >/dev/null || fail "the leaky server did not answer"
printf '%s\n' '{"base_url":"http://127.0.0.1:'"$LEAKY_PORT"'/","viewport":[1440,900],"color_scheme":"light","shots":[{"name":"leaky","path":"/","wait_for":"#tasks li","mask":[],"full_page":false}]}' >"$RUN/shots/web.json"
"${PY[@]}" "$SKILL/scripts/shots.py" web --run "$RUN" --data "$DATA"
kill "$LEAKY_PID" 2>/dev/null || true
wait "$LEAKY_PID" 2>/dev/null || true
LEAKY_PID=""
jq '.scenes |= map(.shot = "leaky")' "$RUN/shots/plan.json" >"$RUN/shots/plan.leaky.json"
mv "$RUN/shots/plan.leaky.json" "$RUN/shots/plan.json"
"${PY[@]}" "$SKILL/scripts/shots.py" compose --run "$RUN"
gate_shape 16:9
render_encode 16:9
step frame_scan scan 16:9, expecting the email
rc=0
"${PY[@]}" "$SKILL/scripts/frame_scan.py" scan --run "$RUN" || rc=$?
[ "$rc" -eq 1 ] || fail "the scan of the leaky capture exited $rc, expected 1"
jq -e '[.hits[] | select(.kind == "email" and any(.where[]; .image == "comp:assets/shots/leaky.png"))] | length >= 1' \
  "$RUN/review/leaks.json" >/dev/null || fail "no email hit names comp:assets/shots/leaky.png"
BOX=$(jq -r '[.hits[] | select(.kind == "email") | .where[] | select(.image == "comp:assets/shots/leaky.png") | .box][0]
  | map(round | tostring) | join(",")' "$RUN/review/leaks.json")
step "shots.py mask at the hit's box $BOX"
"${PY[@]}" "$SKILL/scripts/shots.py" mask --run "$RUN" --shot leaky --box "$BOX"
"${PY[@]}" "$SKILL/scripts/shots.py" compose --run "$RUN"
gate_shape 16:9
render_encode 16:9
scan_deliver 16:9 tidy-masked leaky

if [ "$MAC" -eq 1 ]; then
  step macOS leg: capture a real window with screencapture
  "${PY[@]}" "$SKILL/scripts/capture_mac.py" apps >/dev/null || true # app names only, never titles
  osascript -l JavaScript tests/fixtures/capture-window.js 180 &
  FIXTURE_PID=$!
  printf '%s\n' '{"app":"osascript","title_contains":"brag-plus capture test"}' >"$RUN/shots/mac.json"
  for _ in $(seq 1 50); do
    osascript -l JavaScript "$SKILL/scripts/windows.js" |
      jq -e '.windows | any(.name == "brag-plus capture test")' >/dev/null 2>&1 && break
    sleep 0.2
  done
  rc=0
  "${PY[@]}" "$SKILL/scripts/capture_mac.py" shot --run "$RUN" --name win || rc=$?
  if [ "$rc" -eq 4 ]; then
    echo "shots-pipeline: Screen Recording is not granted (steps above); a missing grant is a missing tool" >&2
    exit 3
  fi
  [ "$rc" -eq 0 ] || fail "capture_mac.py shot exited $rc"
  kill "$FIXTURE_PID" 2>/dev/null || true
  wait "$FIXTURE_PID" 2>/dev/null || true
  FIXTURE_PID=""
  jq -e '.shots[] | select(.name == "win") | .source == "mac" and .scale == 2
    and .width == 2 * .window[0] and .height == 2 * .window[1]' "$RUN/shots/shots.json" >/dev/null ||
    fail "shots/win.png is not twice the window size"
  osascript -l JavaScript "$SKILL/scripts/ocr.js" "$RUN/shots/win.png" |
    jq -e 'any(.[0].lines[]; .text | contains("Tidy capture fixture"))' >/dev/null ||
    fail "Vision did not read Tidy capture fixture from shots/win.png"
  ! compgen -G "$RUN/shots/capture-*" >/dev/null || fail "capture left a temporary file behind"

  step plan and compose the window shot
  printf '%s\n' '{"schema_version":1,"backdrop":"#'"$BACKDROP"'","scenes":[
   {"scene":"S1","shot":"win","from":[0,0,1,1],"to":[0,0.3,1,0.4],"ease":"power2.inOut"},
   {"scene":"S2","shot":"win","from":[0,0.3,1,0.4],"to":[0.2,0.2,0.6,0.5],"ease":"power2.inOut"}]}' >"$RUN/shots/plan.json"
  "${PY[@]}" "$SKILL/scripts/shots.py" compose --run "$RUN" 2>/dev/null
  gate_shape 16:9
  render_encode 16:9
  scan_deliver 16:9 tidy-mac win
fi

echo "shots-pipeline: OK"
