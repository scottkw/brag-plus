#!/usr/bin/env bash
# Maintainer end-to-end harness for VM mode, offline leg: a SYNTHETIC recorded take (made by
# tests/vm_fixture.py with ffmpeg, no VM, recorder, keychain or grant) goes through every VM
# post step and then the same delivery gates as every other mode: vm_takes.py frames and
# verdict, vm_footage.py normalize, vm_compose.py align and compose, timing.py vtt and lanes,
# scaffold.py, shape_guard.py, hf.sh check and render, encode.py, review.py frames, frame_scan.py scan, a
# stand-in review, review.py gate and deliver.py, in 16:9 and 9:16. Each stage is recorded through
# manifest.py (including the record stage), then manifest.py show and reopen.py plan must
# find the run valid and every stage fresh. This proves the post path and the gates, not the
# recording: the recording itself is first exercised by a user's first run (owner decision
# OD-1: no leg of this phase records a real VM).
# With --session the take is not synthesized up front: session.sh runs the TextEdit exemplar scene against
# the stubs of tests/vm_session_stubs.py (stub tart, guest over ssh, recorder, caffeinate, doctor, in a temp
# HOME and data dir, so nothing real is touched), and the take it leaves (real beats.jsonl and input.jsonl from the
# scene's own timing, a synthetic take.mov and take.json from the stub recorder) goes through the same post path.
# Needs the maintainer data dir (see 02-01-PLAN): Kokoro, Whisper, HyperFrames and Chrome.
# Usage: bash scripts/vm-pipeline-test.sh [--session] [--keep]
# Exit: 0 ok (last stdout line "vm-pipeline: OK"), 2 usage, 3 missing tool,
#       other = a stage failed.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"

KEEP=0 SESSION=0
for arg in "$@"; do
  case "$arg" in
    --keep) KEEP=1 ;;
    --session) SESSION=1 ;;
    *) echo "usage: vm-pipeline-test.sh [--session] [--keep]" >&2; exit 2 ;;
  esac
done

REPO=$(pwd)
DATA=${BRAG_PLUS_DATA:-$HOME/.claude/plugins/data/brag-plus-inline}
SKILL=$REPO/skills/brag-plus
MUSIC=music/happy-beats-business-moves-vol-12-by-ende-dot-app.mp3

PREFLIGHT=$(mktemp "${TMPDIR:-/tmp}/brag-preflight.XXXXXX")
bash "$SKILL/scripts/preflight.sh" --data "$DATA" --skill "$SKILL" --mode mockup --voice kokoro >"$PREFLIGHT"
if ! tail -n 1 "$PREFLIGHT" | grep -qx $'summary\tmissing=0'; then
  echo "vm-pipeline: tools missing (run the skill's tools stage):" >&2
  awk -F'\t' 'NR > 2 && $1 != "summary" && $2 != "ok" { print "  " $1 ": " $2 " " $5 }' "$PREFLIGHT" >&2
  rm -f "$PREFLIGHT"
  exit 3
fi

ROOT=$(mktemp -d "${TMPDIR:-/tmp}/brag-vm.XXXXXX")
cleanup() {
  rm -f "$PREFLIGHT"
  if [ "$KEEP" -eq 1 ]; then echo "vm-pipeline: kept $ROOT" >&2; else rm -rf "$ROOT"; fi
}
trap cleanup EXIT

PY=("$DATA/venv/bin/python" -I)
HF=(bash "$SKILL/scripts/hf.sh" --data "$DATA")
step() { echo "vm-pipeline: $*"; }
fail() { echo "vm-pipeline: $*" >&2; exit 1; }

step run.json
ANSWERS=$ROOT/interview.json
printf '%s\n' '{"topic":"Tidy demo","tone":"default","tone_words":null,"visual_mode":"vm","voice":{"provider":"kokoro","voice":"am_puck","speed":0.95,"model":null},"length_s":16,"formats":["16:9","9:16"],"series":false,"site_url":null}' >"$ANSWERS"
RUN=$("${PY[@]}" "$SKILL/scripts/manifest.py" init --root "$ROOT" --answers-file "$ANSWERS")
# Only the narration inputs: the fixture's mock-up scene files would be refused by compose.
cp tests/fixtures/tidy-run/facts.md tests/fixtures/tidy-run/storyboard.md tests/fixtures/tidy-run/sfx.json "$RUN/"
printf '%s\n' '# Tidy demo' 'A tour of the Tidy task list, recorded.' >"$RUN/plan.md"
cp "$PREFLIGHT" "$RUN/preflight.tsv"
"${PY[@]}" "$SKILL/scripts/manifest.py" resolved --run "$RUN" --data "$DATA" --preflight "$RUN/preflight.tsv"

record() { # record NAME [--shape S] ARTIFACT...: manifest.py stage, status done
  local name=$1 shape_arg=() args=()
  shift
  if [ "${1:-}" = "--shape" ]; then shape_arg=(--shape "$2"); shift 2; fi
  for a in "$@"; do args+=(--artifact "$a"); done
  "${PY[@]}" "$SKILL/scripts/manifest.py" stage --run "$RUN" --name "$name" --status "done" ${shape_arg[@]+"${shape_arg[@]}"} "${args[@]}"
}
record facts facts.md
record plan plan.md
record storyboard storyboard.md

step cues, synth, transcribe
"${PY[@]}" "$SKILL/scripts/cues.py" --run "$RUN" --cps 13
"${PY[@]}" "$SKILL/scripts/synth.py" --data "$DATA" --run "$RUN" --voice am_puck --speed 0.95
"${PY[@]}" "$SKILL/scripts/timing.py" transcribe --data "$DATA" --skill "$SKILL" --run "$RUN"
record cues cues.json
record voice voice/durations.json

if [ "$SESSION" -eq 1 ]; then
  step "stub session: vm.json, the TextEdit scene and session.sh on stubs"
  mkdir -p "$RUN/vm"
  printf '%s\n' '{"schema_version":1,"golden":"brag-plus-golden-textedit-27","app":{"name":"TextEdit","bundle_id":"com.apple.TextEdit"},"display":"1280x720","anchor":{"event":"down","n":1}}' >"$RUN/vm/vm.json"
  cp "$SKILL/vm/scenes/textedit.sh" "$RUN/vm/scene.sh"
  SBX=$ROOT/sandbox
  # A temp HOME, data dir and skill copy; stub tart, ssh, scp, open, caffeinate and doctor first on PATH.
  "${PY[@]}" "$REPO/tests/vm_session_stubs.py" install "$SBX" "${PY[0]}" >/dev/null
  # The sync gate needs a block that moves a 2560 px frame's mean luma by 0.2, and a take the size of a 1280x720pt guest.
  jq '.size = [2560, 1468] | .block = 480' "$SBX/stub/state.json" >"$SBX/stub/state.new"
  mv "$SBX/stub/state.new" "$SBX/stub/state.json"
  rc=0
  env PATH="$SBX/bin:$PATH" HOME="$SBX/home" STUB_DIR="$SBX/stub" STUB_TESTS_DIR="$REPO/tests" \
    BRAG_PLUS_POLL_SECS=0 LANG=C \
    bash "$SBX/skill/scripts/vm/session.sh" --data "$SBX/data" --skill "$SBX/skill" --run "$RUN" --python "${PY[0]}" \
    >"$ROOT/session.log" 2>&1 || rc=$?
  if [ "$rc" -ne 0 ]; then
    tail -n 30 "$ROOT/session.log" >&2
    fail "session.sh exited $rc on stubs"
  fi
  TAKE=$RUN/vm/takes/01
  grep -qx 'scene-exit=0' "$TAKE/session.txt" || fail "session.txt does not say scene-exit=0"
  grep -qx 'clone-deleted=yes' "$TAKE/session.txt" || fail "session.txt does not say clone-deleted=yes"
  [ ! -d "$SBX/data/vm/locks/vm.lock" ] || fail "the stub session left the vm lock"
  jq -e '[.[] | select(.ev == "beat")] | map(.name) == ["type", "bold", "save"]' -s "$TAKE/beats.jsonl" >/dev/null ||
    fail "beats.jsonl does not hold the three TextEdit beats"
  # Trim to the story: half a second before the first beat to half a second after the last, on the 30 fps grid.
  FIRST=$(jq -r .first_frame_wall "$TAKE/take.json")
  LAST=$(jq -r .last_frame_wall "$TAKE/take.json")
  read -r TRIM_IN TRIM_OUT <<<"$(jq -rs --argjson f "$FIRST" --argjson l "$LAST" '
    ([.[] | select(.ev == "beat")][0].wall - $f) as $a | ([.[] | select(.ev == "beat_end")][-1].wall - $f) as $b |
    [(([$a - 0.5, 0] | max) * 30 | floor) / 30, (([$b + 0.5, $l - $f] | min) * 30 | floor) / 30] | map(tostring) | join(" ")' \
    "$TAKE/beats.jsonl")"
  HEAD_S=0.5 TAIL_S=2.0
  ANCHORS='{"schema_version":1,"cues":{"C1":{"anchor":"beat:type","offset":0.0},"C2":{"anchor":"beat:save","offset":0.0}},
 "beats":{"type":{"focus":[0.1,0.1,0.55,0.62]},"save":{"focus":[0.1,0.1,0.55,0.62],"zoom":1.25}},
 "keycaps":{"position":"bottom","labels":{"cmd+b":"Bold","cmd+s":"Save"}}}'
else
step vm/vm.json and a placeholder scene.sh
mkdir -p "$RUN/vm"
printf '%s\n' '{"anchor":{"event":"down","n":1}}' >"$RUN/vm/vm.json"
printf '%s\n' '#!/usr/bin/env bash' '# placeholder: the offline harness never runs a scene' >"$RUN/vm/scene.sh"

step "vm_takes.py new, then a synthetic take"
TAKE=$("${PY[@]}" "$SKILL/scripts/vm_takes.py" new --run "$RUN")
# A 2560x1440 guest screen at 2x under a 28 px title bar, 14 s: the pointer goes down at 1.95 s,
# motion starts at 2.0 s, cmd+s is pressed at 7.0 s. Beats "open" and "save" split the story
# into the two scenes (a zoom must lie inside one scene).
"${PY[@]}" -c '
import json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import vm_fixture
from vm_fixture import FIRST_WALL, make_take

# The sync gate sees motion as a mean luma change of 0.2 or more per frame; the fixture
# block (80 px) is too small to do that on a 2560 px frame, so the moving block is bigger.
vm_fixture.BLOCK = 480
take = Path(sys.argv[2])
make_take(take, seconds=14.0, motion_at=2.0, anchor_at=1.95, titlebar_px=28, scale=2.0,
          size=(2560, 1468), extra_events=[("key_down", 7.0)])
lines = []
for line in (take / "input.jsonl").read_text().splitlines():
    event = json.loads(line)
    if event["ev"] == "key_down":
        event.update(name="s", flags=0x100000)  # cmd+s
    lines.append(json.dumps(event))
(take / "input.jsonl").write_text("\n".join(lines) + "\n")
beats = [("beat", "open", 1.5), ("beat_end", "open", 6.5), ("beat", "save", 7.2), ("beat_end", "save", 12.5)]
(take / "beats.jsonl").write_text(
    "".join(json.dumps({"ev": ev, "name": name, "wall": FIRST_WALL + at}) + "\n" for ev, name, at in beats))
' "$REPO/tests" "$TAKE"
TRIM_IN=1.0 TRIM_OUT=13.0 HEAD_S=0.5 TAIL_S=1.0
ANCHORS='{"schema_version":1,"cues":{"C1":{"anchor":"beat:open","offset":0.2},"C2":{"anchor":"key_down:1","offset":0.1}},
 "beats":{"open":{"focus":[0.04,0.05,0.5,0.55]},"save":{"focus":[0.46,0.28,0.44,0.5],"zoom":1.25}},
 "keycaps":{"position":"bottom","labels":{"cmd+s":"Save"}}}'
fi

step vm_takes.py frames and verdict
"${PY[@]}" "$SKILL/scripts/vm_takes.py" frames --run "$RUN" --take 1
[ -s "$TAKE/review/required.txt" ] || fail "frames wrote no required.txt"
# Harness stand-in, not a review: nobody viewed these frames.
printf '%s\n' 'take: 1 of 3' 'verdict: pass' 'dialogs: none' 'beats: open and save visible' 'cursor: ok' 'reasons: harness stand-in, nothing was viewed' >"$TAKE/verdict.txt"
"${PY[@]}" "$SKILL/scripts/vm_takes.py" verdict --run "$RUN" --take 1

step vm_footage.py normalize
"${PY[@]}" "$SKILL/scripts/vm_footage.py" normalize --run "$RUN" --trim-in "$TRIM_IN" --trim-out "$TRIM_OUT" --head "$HEAD_S" --tail "$TAIL_S"
jq -e --argjson i "$TRIM_IN" --argjson o "$TRIM_OUT" --argjson h "$HEAD_S" --argjson t "$TAIL_S" \
  '.fps == 30 and .frames == (($h + ($o - $i) + $t) * 30 | round) and .sync.gap <= 0.3' "$RUN/vm/footage.json" >/dev/null ||
  fail "footage.json is not the expected frame count at 30 fps inside the sync gap"
"${PY[@]}" "$SKILL/scripts/vm_footage.py" probe --run "$RUN"
record record vm/footage.json vm/takes.jsonl

step anchors.json, align, vtt, lanes
printf '%s\n' "$ANCHORS" >"$RUN/vm/anchors.json"
"${PY[@]}" "$SKILL/scripts/vm_compose.py" align --run "$RUN" --intro 2.5
"${PY[@]}" "$SKILL/scripts/timing.py" vtt --run "$RUN"
"${PY[@]}" "$SKILL/scripts/timing.py" lanes --run "$RUN" --bed 0.30 --duck 0.10
jq -c '{video_end, scenes: [.scenes[] | {id, start, end}]}' "$RUN/timing.json"
record timing timing.json captions.vtt bed-lane.json

suffix() { if [ "$1" = 16:9 ]; then echo ""; else echo "-9x16"; fi; }
comp_dir() { if [ "$1" = 16:9 ]; then echo comp; else echo comp-9x16; fi; }
shape_leg() { # shape_leg SHAPE: compose, scaffold, gate, render, encode, scan, review, deliver, record
  local shape=$1 sfx comp base rc=0 f
  sfx=$(suffix "$shape")
  comp=$(comp_dir "$shape")
  step "compose $shape"
  mkdir -p "$RUN/$comp/compositions"
  cp "tests/fixtures/tidy-run/$comp/compositions/intro.html" "$RUN/$comp/compositions/intro.html"
  "${PY[@]}" "$SKILL/scripts/vm_compose.py" compose --run "$RUN" --skill "$SKILL" --data "$DATA" --shape "$shape"
  jq -e '.scenes | length == 2' "$RUN/$comp/vm-layout.json" >/dev/null || fail "$shape: vm-layout.json does not list two scenes"
  "${PY[@]}" "$SKILL/scripts/scaffold.py" --skill "$SKILL" --data "$DATA" --run "$RUN" \
    --music "$MUSIC" --sfx "$RUN/sfx.json" --shape "$shape"
  "${PY[@]}" "$SKILL/scripts/shape_guard.py" comp --run "$RUN" --shape "$shape"
  step "check $shape"
  "${HF[@]}" check --json "$RUN/$comp" >"$RUN/check$sfx.json" 2>"$RUN/check$sfx.err" || true
  jq -e '.ok == true and .lint.errorCount == 0 and .browserSkipped == false
    and ([.layout.findings[]? | select(.code == "outside_safe_zone")] | length == 0)' "$RUN/check$sfx.json" >/dev/null ||
    { jq -c '.lint.findings, .layout.findings' "$RUN/check$sfx.json" >&2; fail "$shape: check failed"; }
  "${PY[@]}" "$SKILL/scripts/shape_guard.py" layout --shape "$shape" --check-json "$RUN/check$sfx.json"
  step "render $shape"
  mkdir -p "$RUN/render"
  "${HF[@]}" render --quiet --fps 30 --quality delivery --video-frame-format png \
    -o "$RUN/render/master$sfx.mp4" "$RUN/$comp" >"$RUN/render$sfx.log" 2>&1 ||
    { tail -n 20 "$RUN/render$sfx.log" >&2; fail "$shape: render failed"; }
  step "encode, review frames, frame_scan scan $shape"
  "${PY[@]}" "$SKILL/scripts/encode.py" --run "$RUN" --poster-at 8.5 --shape "$shape"
  "${PY[@]}" "$SKILL/scripts/review.py" frames --run "$RUN" --shape "$shape"
  "${PY[@]}" "$SKILL/scripts/frame_scan.py" scan --run "$RUN" --shape "$shape" || rc=$?
  [ "$rc" -eq 0 ] || fail "$shape: the privacy scan did not exit 0 (exit $rc)"
  jq -e '.hits == []' "$RUN/review$sfx/leaks.json" >/dev/null || fail "$shape: leaks.json is not clean"
  {
    echo "# HARNESS STAND-IN, NOT A REVIEW: written by vm-pipeline-test.sh without viewing any image."
    echo "encode_sha256: $(jq -r .sha256 "$RUN/encode$sfx/encode.json")"
    while IFS= read -r f; do echo "viewed: $f"; done <"$RUN/review$sfx/required.txt"
    jq -r '.frames | to_entries[] | select(.value.blank) | "blank_ack: " + .key' "$RUN/review$sfx/blank.json"
    printf 'dialogs: ok\nleaks: ok\nblank: ok\nstory: ok\n'
    [ "$shape" = 16:9 ] || echo "crop: ok"
    echo "verdict: PASS"
  } >"$RUN/review$sfx/review.txt"
  "${PY[@]}" "$SKILL/scripts/review.py" gate --run "$RUN" --shape "$shape"
  step "deliver $shape"
  base=$("${PY[@]}" "$SKILL/scripts/deliver.py" --skill "$SKILL" --run "$RUN" --name vm-demo \
    --music "$MUSIC" --sfx "$RUN/sfx.json" --shape "$shape")
  [ "$base" = "vm-demo$sfx" ] || fail "delivery printed $base, expected vm-demo$sfx"
  for f in mp4 poster.webp poster.jpg vtt embed.html json; do
    [ -s "$RUN/deliver/$base.$f" ] || fail "missing $base.$f"
  done
  echo "vm-pipeline: delivered $base"
  record compose --shape "$shape" "$comp/index.html"
  record render --shape "$shape" "render/master$sfx.mp4"
  record encode --shape "$shape" "encode$sfx/encode.json" "encode$sfx/web.mp4"
  record review --shape "$shape" "review$sfx/review.txt"
  record deliver --shape "$shape" "deliver/$base.json"
}

shape_leg 16:9
shape_leg 9:16

step manifest.py show and reopen.py plan
"${PY[@]}" "$SKILL/scripts/manifest.py" show --run "$RUN" >"$RUN/run.shown.json"
jq -e '.interview.visual_mode == "vm" and ([.stages[] | select(.name == "record")] | length == 1)' \
  "$RUN/run.shown.json" >/dev/null || fail "run.json does not hold the vm interview and one record stage"
rows=$("${PY[@]}" "$SKILL/scripts/reopen.py" plan --run "$RUN" --json)
printf '%s\n' "$rows" | jq -e 'length == 17 and any(.[]; .name == "record") and all(.[]; .state == "fresh")' >/dev/null ||
  { printf '%s\n' "$rows" | jq -c '.[] | select(.state != "fresh") | {name, shape, state, reasons}' >&2
    fail "re-open: every one of the 17 stages must be fresh"; }

step vm_takes.py report
"${PY[@]}" "$SKILL/scripts/vm_takes.py" report --run "$RUN" | tee "$RUN/report.txt"
grep -q 'take 1 of 3' "$RUN/report.txt" || fail "the take report does not say take 1 of 3"

echo "vm-pipeline: OK"
