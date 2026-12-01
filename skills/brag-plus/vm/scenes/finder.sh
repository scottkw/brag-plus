# shellcheck shell=bash
# Exemplar scene: Finder, an app every Mac has. Copy it to RUN/vm/scene.sh and change the story; do not run it directly.
# Only scene-lib.sh functions and plain bash belong here. Setup (unrecorded) makes a demo folder in the guest and opens a
# Finder window on it, so the recording never shows a window opening. Two recorded beats, each bracketed by beat and
# beat_end (beat:new-folder and beat:view are narration anchors) and followed by a guard on window state.

scene_setup() {
  guest mkdir -p Documents/Demo   # in the guest only: the folder lives in the throwaway clone
  guest open Documents/Demo       # a Finder window on that folder
  settle 1.5                      # Finder animates the window open
  guard "a Finder window is open" expect_window Finder
}

scene_beats() {
  settle 1 # a calm first second

  beat new-folder
  di key shift+cmd+n             # new folder, name field selected
  settle 0.6
  di type "Screenshots" --enter  # type the name, confirm
  settle 2
  guard "Finder still has a window after the new folder" expect_window Finder
  beat_end new-folder

  settle 0.5
  beat view
  di key cmd+2                   # list view
  settle 2
  guard "Finder still has a window after the view change" expect_window Finder
  beat_end view

  settle 1 # hold the last frame so the narration can finish
}
