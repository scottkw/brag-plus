# shellcheck shell=bash
# Exemplar scene: TextEdit, an app every Mac has. Copy it to RUN/vm/scene.sh and change the story; do not run it
# directly. session.sh sources scene-lib.sh and then this file, so only scene-lib.sh functions and plain bash belong here
# (guest, di, open_app, windows, expect_window, beat, beat_end, guard, settle). Three recorded beats, each wrapped in
# beat and beat_end (the beat name becomes a narration anchor, beat:type) and followed by one guard that reads window
# state only. A beat that goes wrong ends the take (exit 75); there is no retry inside a take, because a retried input
# shows in the footage as a double action. Waits are sized for the narration: each beat lasts at least as long as the
# sentence spoken over it, plus 0.3 s.

# window_bounds OWNER: "x y w h" of the first layer-0 window, in guest points. Measured, never assumed.
window_bounds() {
  windows | jq -r --arg o "$1" \
    '[.windows[] | select(.owner == $o and .layer == 0)][0].bounds | "\(.[0] | floor) \(.[1] | floor) \(.[2] | floor) \(.[3] | floor)"'
}

# near X Y: true when the two whole numbers are within 40 points (a dragged window slips a little from the pointer).
near() {
  local d=$(($1 - $2))
  [ "${d#-}" -le 40 ]
}

scene_setup() {
  local x y w h
  open_app com.apple.TextEdit 30
  settle 1 # TextEdit draws its first window slowly; nothing before this is recorded
  # macOS 27 opens an Untitled document; older releases show an Open panel instead.
  expect_window TextEdit 2>/dev/null || { di key cmd+n && settle 1; }
  guard "TextEdit has a window" expect_window TextEdit
  # Place the window: drag its title bar so the window starts at (160, 90), then check where it landed.
  read -r x y w h <<<"$(window_bounds TextEdit)"
  di drag $((x + w / 2)) $((y + 12)) $((160 + w / 2)) $((90 + 12)) --dur 0.4
  settle 0.5
  read -r x y w h <<<"$(window_bounds TextEdit)"
  guard "TextEdit's window is where the scene placed it" near "$x" 160
  guard "TextEdit's window is where the scene placed it (vertically)" near "$y" 90
}

scene_beats() {
  local x y w h
  read -r x y w h <<<"$(window_bounds TextEdit)"
  settle 1 # a calm first second; the narration starts with the first beat

  beat type
  di click $((x + w / 2)) $((y + h / 2)) # into the document, at its measured centre
  settle 0.5
  di type "Tidy keeps your whole day in one list."
  settle 2
  guard "TextEdit still has exactly one window" expect_window TextEdit 1
  beat_end type

  settle 0.5
  beat bold
  di key cmd+a
  settle 0.4
  di key cmd+b
  settle 2
  guard "TextEdit still has exactly one window after bold" expect_window TextEdit 1
  beat_end bold

  settle 0.5
  beat save
  di key cmd+s
  settle 1.2
  di type "demo-notes" --enter
  settle 2
  guard "TextEdit still has a window after saving" expect_window TextEdit
  beat_end save

  settle 1 # hold the last frame so the narration can finish
}
