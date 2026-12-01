---
phase: 05-tart-vm-recording
plan: 04
subsystem: video-composition
tags: [hyperframes, gsap, footage, cursor, keycaps, zoom, relayout, timing]

requires:
  - phase: 02-core-pipeline
    provides: timing.json schema, timing.py vtt and lanes, scaffold.py, shape gates
  - phase: 04-screenshot-mode-and-privacy-gate
    provides: shots.py panels() and pan(), shapes.py, the context and focus panel layout
provides:
  - vm_compose.py align (footage-led timing.json) and compose (scene compositions per shape)
  - map_event, the one mapping from a logged event to composition time and footage pixels
  - scene-footage skeleton, cursor.svg, references/vm-post.md
  - tests/footage_fixture.py, synthetic footage and logs with no VM
affects: [05-06 vm-pipeline harness, 05-07 session flow and scene library, 05-08 SKILL.md routing]

actuals:
  tokens: 26336
  tasks: 3
  commits: 2
plan_head_before: 2af21d96bfa14ec21590b4d31dbba837eea667a2
plan_head_after: 0f5363244a3e13c33b7ca08fec52649d061f61e2

tech-stack:
  added: []
  patterns:
    - "one mapping function: cursor, keycaps, zoom and alignment all call map_event"
    - "transform wrapper (.zoom) around an untimed fit wrapper around the timed muted video, cursor inside the fit"
    - "pixel-checked renders of synthetic footage instead of JavaScript-only checks"

key-files:
  created:
    - skills/brag-plus/scripts/vm_compose.py
    - skills/brag-plus/assets/composition/scene-footage.skeleton.html
    - skills/brag-plus/assets/cursor.svg
    - skills/brag-plus/references/vm-post.md
    - tests/footage_fixture.py
    - tests/test_vm_compose.py
  modified: []

key-decisions:
  - "The last cue must end more than timing.py's 1.5 s bed fade-out before the footage ends (stricter than the plan's 0.5 s), so timing.py lanes never fails downstream"
  - "A zoom or focus pan must lie inside one scene (tween window), otherwise compose refuses and names the beat and scene"
  - "1:1 has one focus panel (shots.panels gives no context panel there); its fallback is the whole footage fitted, not a hidden panel"
  - "Zoom is not drawn in 9:16 and 1:1; the focus panel carries the beat's focus rectangle and the build prints that the zoom was not drawn"

requirements-completed: [VM-05, VM-06, VM-07]

coverage:
  - id: D1
    description: "Cursor composited from the input log, positioned by the one mapping function, inside the transformed wrapper"
    requirement: VM-05
    verification:
      - kind: automated_ui
        ref: "tests/test_vm_compose.py#Tracer16x9.test_cursor_sits_on_the_mapped_pointer_at_two_pauses"
        status: pass
      - kind: automated_ui
        ref: "tests/test_vm_compose.py#Vertical.test_9x16_cursor_in_both_panels_and_nothing_cropped"
        status: pass
    human_judgment: false
  - id: D2
    description: "Keycap pills from key_down with modifiers or a listed bare key, one at a time, above the caption band, typed text never shown"
    requirement: VM-06
    verification:
      - kind: unit
        ref: "tests/test_vm_compose.py#Keycaps"
        status: pass
      - kind: automated_ui
        ref: "tests/test_vm_compose.py#Tracer16x9.test_the_keycap_pill_reads_save_above_the_caption_band"
        status: pass
    human_judgment: false
  - id: D3
    description: "Scripted per-beat zoom on the wrapper, clamped, capped at the native-pixel ceiling, one per beat inside one scene"
    requirement: VM-07
    verification:
      - kind: unit
        ref: "tests/test_vm_compose.py#Zoom"
        status: pass
      - kind: automated_ui
        ref: "tests/test_vm_compose.py#Tracer16x9.test_the_save_zoom_shows_the_marker_at_the_clamped_scaled_position"
        status: pass
    human_judgment: false
  - id: D4
    description: "Footage-led alignment writing the Phase 2 timing.json, refusing cues that do not fit, footage never retimed"
    requirement: VM-05
    verification:
      - kind: unit
        ref: "tests/test_vm_compose.py#Align"
        status: pass
    human_judgment: false
  - id: D5
    description: "9:16 and 1:1 re-layout (context plus focus panels, cursor in both, tiny focus falls back), never a centre crop"
    requirement: VM-07
    verification:
      - kind: automated_ui
        ref: "tests/test_vm_compose.py#Vertical"
        status: pass
    human_judgment: false

duration: 75min
completed: 2026-11-30
status: complete
---

# Phase 5 Plan 04: Footage compose, align, cursor, keycaps and zoom Summary

**Footage-led cue alignment into the Phase 2 timing.json plus HyperFrames scene compositions that draw the cursor, key pills and per-beat zoom from the take's own logs, in 16:9 and re-laid out for 9:16 and 1:1, every overlay checked in rendered pixels of synthetic footage.**

Owner decision OD-1 applied: no VM, recorder, keychain, grant or awake display was used. Footage, input log and beats are synthetic (`tests/footage_fixture.py`); the renders are real HyperFrames 0.9.104 draft renders read frame by frame.

## Performance

- **Duration:** about 75 min
- **Tasks:** 3 of 3
- **Files:** 6 created, none modified

## Accomplishments

- `vm_compose.py align` places each cue at its anchor plus offset (`start`, `beat:`, `beat_end:`, `down:`, `up:`, `key_down:`, `cmd:`) and writes `timing.json` with exactly the keys `timing.place_cues` writes. `timing.py vtt` and `lanes` and `scaffold.py` run on it unchanged (tested). Footage is never retimed: `video_end` is the footage's end.
- `vm_compose.py compose` writes a scene per timing scene: a timed muted video inside untimed wrappers, the cursor layer inside the footage-pixel wrapper, keycap pills in canvas space, and the zoom tween on the `.zoom` wrapper only. `hf.sh check --json` passes with no errors in all three shapes (`.ok`, `lint.errorCount 0`, not browser-skipped, no `outside_safe_zone`), and `shape_guard.py comp` and `layout` exit 0.
- Assumption A5 (HyperFrames 0.9.104 accepts a GSAP transform on an untimed wrapper around a timed muted video and seeks `data-media-start` correctly in render) is confirmed by the renders below.

## Measured pixel offsets (tracer render, 1920x1080 draft, 2560x1440 synthetic footage)

All from rendered frames read as raw gray bytes; expected points computed from `footage.json` and the logged guest points by an independent path in the test, never from `vm-layout.json` alone.

| Check | Measured | Limit |
|-------|----------|-------|
| Cursor tip vs mapped point, pause A (comp 3.0 s) | (0.0, +1.0) px | 6 px |
| Cursor tip vs mapped point, pause B (comp 5.0 s) | (0.0, +1.0) px | 6 px |
| Dark pixels in the cursor box before the footage starts (intro frame) | none | none |
| Keycap "Save" read by Apple Vision | box x 907, y 781, w 109, h 40 (bottom 821, under 864 = 80 percent of 1080) | above the bottom 20 percent |
| Zoom hold (comp 6.85 s): marker centre vs clamped scaled position | (-0.3, -0.2) px | 6 px |
| Zoom hold vs unzoomed marker position | moved by more than 100 px | visible |
| Scene boundary (frame 170 vs 171) mean absolute difference | 0.098 | at most 2 x footage frame-to-frame 0.245 |

Vertical shapes (draft renders):

| Check | Measured | Limit |
|-------|----------|-------|
| 9:16 cursor tip, context panel (pause A) | (0.0, +1.0) px | 6 px |
| 9:16 cursor tip, focus panel (pause A) | (+0.4, +0.8) px | 6 px |
| 9:16 focus panel marker vs `shots.pan` position (7.0 s) | (-0.5, -0.7) px | 6 px |
| 1:1 cursor tip, single focus panel | (+0.1, +0.5) px | 6 px |
| Tiny focus (512 source px) in 9:16 | `focus_fallback: true`, only the context panel emitted, focus area is pure backdrop | n/a |

A mutation check confirmed the cursor test has teeth: moving `CURSOR_HOTSPOT` by 7.5 units made it fail at 8 px off.

## Task Commits

1. **Task 1 and Task 2: align, compose, cursor, keycaps, zoom, 9:16 and 1:1 relayout** - `f8790b7` (feat). The implementation was written in one pass, so Task 2's vertical code and its render tests landed in the same commit as the tracer; the vertical tests were run and passed before that commit.
2. **Task 3: overlay and alignment edge tests, vm-post.md** - `0f53632` (test)

## Files Created

- `skills/brag-plus/scripts/vm_compose.py`: align, compose, `map_event`, `keycap_text`, `keycaps`, `cursor_samples`, `cursor_at`, `zoom_segments`
- `skills/brag-plus/assets/composition/scene-footage.skeleton.html` and `skills/brag-plus/assets/cursor.svg`
- `skills/brag-plus/references/vm-post.md`
- `tests/footage_fixture.py` and `tests/test_vm_compose.py` (49 tests: 39 fast, 10 render)

## Decisions Made

- Hotspot of the arrow is (1.5, 1.5) cursor.svg units, drawn at footage scale times (18, 26) footage pixels, so it matches the guest pointer's size relative to the UI.
- Pill geometry: 84 px tall, bottom position ends 24 px above the caption band (bottom 20 percent of the canvas); in 9:16 pills sit inside the safe band (y 304 top, 1148 bottom) and may overlay the context or focus panel edge.
- Focus pans follow the order of logged beats that have a focus: the first is the opening view, each later one pans over 0.8 s from its beat start.
- `compose --skill` defaults to the skill folder next to the script and `--data` is accepted but unused, so callers can pass the same trio as `scaffold.py`.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Last-cue margin incompatible with `timing.py lanes`**
- **Found during:** Task 1 (first tracer run: `timing: lane times are not strictly increasing`)
- **Issue:** The plan pins a 0.5 s margin between the last cue and `video_end`. `timing.py lane_points` fades the bed out over the last `FADE_OUT` (1.5 s) and needs those times to follow the last cue's end, so any last cue ending within 1.5 s of `video_end` passes align and then fails in lanes with a cryptic message.
- **Fix:** After the pinned 0.5 s check, align also refuses a last cue that ends within `timing.FADE_OUT` of the footage end, naming the cue, the bed fade-out and the fix order. Fixture cue durations became 1.5 s and 1.4 s so the last cue ends 1.6 s before the end. Behaviours the plan lists are unchanged (a cue ending 0.3 s before still fails); only a cue ending between 0.5 and 1.5 s before the end now fails earlier than the plan says.
- **Files modified:** `skills/brag-plus/scripts/vm_compose.py`, `tests/footage_fixture.py`, `tests/test_vm_compose.py` (`test_last_cue_inside_the_bed_fade_out_fails_here_not_in_lanes`)
- **Commit:** `f8790b7`

**2. [Rule 2 - Missing critical functionality] Generated-file marker enforced**
- **Found during:** Task 3 acceptance greps
- **Issue:** The acceptance grep expects the string `Generated by vm_compose.py` in `vm_compose.py`; it lived only in the skeleton, so nothing guaranteed generated scenes carried it.
- **Fix:** `vm_compose.py` holds the marker as a constant and compose refuses a skeleton that lost it.
- **Commit:** `0f53632`

### Other departures (not bugs)

- Tasks 1 and 2 share one commit (see Task Commits).
- The skeleton's `data-media-start` text is in its header comment; the `<video>` markup itself is built in `vm_compose.py panel_html` because one scene holds one to two panels. The acceptance grep passes on the comment, so it is not evidence of the attribute by itself; the generated scene files and the render prove it.
- `hf.sh check` emits `duplicate_media_discovery_risk` warnings in 9:16 (two panels play the same footage on purpose, per formats.md). Warnings only; the gates require zero errors. Documented in vm-post.md.
- For a 16:9 canvas, footage that is not 16:9 is refused (exit 1) instead of letterboxed; normalize is expected to crop to 16:9.

## Flagged assumptions (carried unchanged, per OD-1 not exercised on a real VM)

- **VM-05, cursor:** always an arrow (the real pointer changes shape over text); hidden during the intro and shown from the footage start at the last logged position; the guest's own cursor is assumed absent from the capture (`showsCursor` false), to be checked on the first real take in 05-07.
- **VM-06, keycaps:** typed text (`type` events) never produces a pill, and a bare letter shows nothing; only chords and the listed bare keys (arrows, return, escape, tab, space, delete) show. Glyph rendering was looked at in the rendered frames (the shift, command symbols and period drew with no empty box in the 16:9 and 9:16 frames) but only with the HyperFrames-bundled Inter and system fallback; review must still check for tofu boxes on a real take.
- **VM-07, zoom:** at most one zoom per beat, none crosses a scene boundary, the native ceiling is never exceeded, and 9:16 and 1:1 use the focus rectangle instead of a zoom (the build prints that the zoom was not drawn). Asserted by tests, not widened.
- **Consequence of the unknown-flag rule:** any bit outside control, option, shift, command and fn stops the build (including caps lock 0x10000 and device-dependent low bits). 05-02's driver posts only the flags it sets, so a clean take should not carry others; if a real log does, the build stops naming the event rather than guessing.
- **Key names:** `keycap_text` assumes the driver's `name` values follow the reference driver (single letters, `period`, `comma`, `minus`, `equal`, `slash`, `left`, `right`, `up`, `down`, `return`, `escape`, `tab`, `space`, `delete`). A name outside `[A-Za-z0-9_]{1,16}` stops the build.
- **Footage `trim_in` of 0 in the tracer fixture** (per plan); `trim_in` above 0 is covered by fast tests of `map_event`, `cursor_samples` and `keycaps`.

## Known limits (shortcuts, not stubs)

- A key pill that began in the previous scene is simply fully visible at the next scene's start (no half-faded frame); matters only when a key press lands within 150 ms before a scene boundary.
- Per scene, a focus rectangle narrower in source pixels than the focus panel sends the whole scene to the fallback, not just that beat.
- Cursor tweens are one per logged step and per panel; no plateau compression (a 30 s take at 60 Hz moving the whole time is about 1800 tweens per panel).
- Real-guest items not exercised (OD-1): pointer or key mismatch against a real recording, caps-lock-style stray flags, guest cursor leakage into the capture.

## Known Stubs

None.

## Threat Flags

None. Mitigations in the plan's register: T-05-13 (every number through `fmt`, labels matched against a strict class and HTML-escaped, composition ids from `scaffold.COMPOSITION_ID`), T-05-14 (typed text never a pill, unknown flags stop the build, tested), T-05-15 (both logs and the footage are sha256-checked against `footage.json`; tested with a changed log and a changed movie).

## Verification

- `venv/bin/python -I -m unittest discover -s tests -p 'test_vm_compose.py'`: 49 tests, render tests ran (not skipped; precondition `preflight.sh ... summary missing=0` held).
- `ruff check --select E,F,W,I,B,UP,ANN --target-version py310`, `ruff format --check`, `mypy --strict skills/brag-plus/scripts/*.py tests/*.py`, `shellcheck hf.sh fixture-pipeline-test.sh`, `bash scripts/leak-scan.sh`: clean.
- Full `unittest discover -s tests`: Ran 689 tests, OK (210 s, exit 0 captured), including the 10 render tests here.
- Acceptance greps: `def map_event` 1, `data-media-start` in the skeleton 1, `Generated by vm_compose.py` 1 in the script, `focus_fallback` 1, `panels` 11, centre-crop pattern 0, `def test_` 49 (at least 18), `anchors.json` and `never retime` in vm-post.md present.


## Self-Check: PASSED

All six created files exist; commits f8790b7 and 0f53632 are ancestors of HEAD; the working tree held nothing uncommitted besides this SUMMARY.
