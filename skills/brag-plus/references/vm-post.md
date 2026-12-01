# VM footage post: anchors, alignment, cursor, keycaps, zoom and relayout

The recorded take is normalized footage plus an input log. This file turns them into the narrated video: you write `<RUN>/vm/anchors.json`, then `vm_compose.py align` places every cue on the footage and writes `timing.json`, and `vm_compose.py compose` writes the scene compositions with a cursor, key hints and a zoom per beat. Use the resolved values from SKILL.md for `<DATA>`, `<RUN>` and `${CLAUDE_SKILL_DIR}`. Everything downstream (`timing.py vtt` and `lanes`, `scaffold.py`, the two shape gates, render, review, encode) runs unchanged.

## What the inputs are

- `<RUN>/vm/footage.json` and `vm/footage.mp4`: the normalized footage (30 fps, a frozen head, a frozen tail). `footage.json` also holds the sha256 of the accepted take's `input.jsonl` and `beats.jsonl`.
- `<RUN>/vm/takes/NN/input.jsonl`: the pointer path, key presses and clicks the driver logged. `beats.jsonl` in the same folder: the `beat NAME` and `beat_end NAME` markers the scene wrote. Both are on the host clock.
- `<RUN>/cues.json`, `voice/durations.json` and the per-cue words: the narration, exactly as for the other visual modes.

Overlays come only from those two logs. A cursor position, key pill or zoom that the take did not log is never drawn, and if either log changed after normalize, both commands stop (the sha256 no longer matches; normalize and review the take again).

## Write anchors.json

Write `<RUN>/vm/anchors.json` with the Write tool. It has one entry for every cue in `cues.json`, and optional beat and keycap settings:

```json
{"schema_version": 1,
 "cues": {"C1": {"anchor": "beat:open", "offset": 0.2},
          "C2": {"anchor": "key_down:1", "offset": 0.1}},
 "beats": {"open": {"focus": [0.04, 0.05, 0.5, 0.55]},
           "save": {"focus": [0.46, 0.28, 0.44, 0.5], "zoom": 1.25}},
 "keycaps": {"position": "bottom", "labels": {"cmd+s": "Save"}}}
```

**Anchors.** A cue starts at its anchor plus its `offset` (seconds, may be negative). The anchor is one of:

- `start`: the first frame of the footage (the end of the intro).
- `beat:<name>` and `beat_end:<name>`: the moment the scene logged that marker. Prefer these: they are named in the scene, so a retake with different waits still lands the cue on the right moment.
- `down:<n>`, `up:<n>`, `key_down:<n>`, `cmd:<n>`: the n-th mouse press, release, key press or command in the log, counted from 1 over the events inside the trim window (events cut off by the trim do not count). Use these when the scene has no marker for the moment.

A cue that cannot be placed fails the build with the cue named: a beat that is not in the trim window, an n-th event the take does not have (the count is printed), a cue with no entry, a first cue earlier than the intro end plus 0.15 s, two cues closer than 0.25 s, a last cue that ends less than 0.5 s before the footage ends, or a last cue that ends within 1.5 s of the footage end (the music bed fades out over that last second and a half, and `timing.py lanes` needs the room).

**Fix order when a cue does not fit.** First the cue's `offset` in anchors.json. Then a longer tail: normalize again with a longer tail freeze. Then the scene itself: longer waits in the scene script and a retake. The footage is never retimed: the narration moves to the footage, never the other way round (never retime the footage to fit a sentence).

## Zoom: one per beat

`"zoom"` in a beat entry is a magnification of 1 or more (1 means none) and needs that beat's `"focus"` rectangle: `[x, y, w, h]` normalized to the footage, all inside 0 to 1. The camera centres on the rectangle, tweened in over 0.8 s (power2.inOut) when the beat starts and out over 0.8 s ending when `beat_end` is logged, clamped so no edge of the footage ever shows.

- At most one zoom per beat, and a beat needs both its `beat` and `beat_end` markers when it zooms. A segment shorter than 1.6 s (two tweens) fails, and two zoom segments may not overlap.
- A zoom never exceeds the native-pixel ceiling: the footage's pixel width divided by the canvas width (2560 over 1920 is 1.333). A bigger request is capped and the cap is printed; do not ask for more sharpness than the recording has.
- A zoom belongs to one beat inside one scene. Scenes start 0.3 s before their cue, so a zoom that would cross a scene boundary fails with the beat and scene named; move the cue's offset or shorten the beat instead.
- 9:16 and 1:1 do not zoom. Their focus panel shows the beat's focus rectangle instead (next section), and the build prints that the zoom was not drawn.

Choose the focus rectangle around what the narration is describing, not around the cursor, with a little air on every side. A rectangle that is too tight to reach the zoom's ceiling is fine in 16:9 (it is capped).

## Focus rectangles for 9:16 and 1:1

A vertical or square cut is a re-layout of the same footage, never a centre crop (a 16:9 frame cropped to 9:16 keeps less than a third of its width). 9:16 stacks the whole window (the context panel) above the focus panel; 1:1 has the focus panel alone on the whole canvas. Both read the same `"focus"` rectangles as the zoom, in order of the beats in the log: the first beat with a focus is the opening view, and each later one pans in over 0.8 s when its beat starts.

- A focus rectangle must be at least as wide in source pixels as the focus panel (768 px in 9:16, 1080 px in 1:1; 43 percent of a 2560 px footage for 1:1). A narrower one would be an upscale, so that scene falls back: 9:16 shows the context panel alone, 1:1 shows the whole footage fitted. `vm-layout.json` records `focus_fallback: true` for the scene; look at those scenes in review, and widen the rectangle if the fallback hides what the sentence is about.
- A pan never crosses a scene boundary (same rule as the zoom).
- A beat with no focus entry keeps the previous view.

## Keycaps

Every logged key press with a modifier (control, option, shift, command, fn) shows one pill, and so do these bare keys: arrows, return, escape, tab, space and delete. The pill holds 1.2 s with 150 ms fades, only one at a time (a second press replaces the first), and sits in the safe band above the caption band (`"position"` is `top` or `bottom`). Modifier order is control, option, shift, command, then the key.

- Typed text never makes a pill, so a password or a long string typed into the guest is never echoed on screen. A bare letter shows nothing.
- `"labels"` replaces the text for a chord: the key is the chord in the order fn, ctrl, opt, shift, cmd, then the key name from the log (`cmd+s`, `shift+cmd+period`), the value is up to 24 letters, digits, spaces and `.,+/=-`. A label that matches no press is reported and ignored.
- A flag bit outside control, option, shift, command and fn stops the build with the event named. Fix the driver call that set it; do not edit the log.
- The glyphs (the command, option, control and shift symbols, arrows) render in the video's font: look for empty boxes in the review frames.

## Cursor

The recorder does not capture the guest pointer, so an arrow is drawn from the logged path: one linear tween per logged step, held at the last position logged before the trim, hidden during the intro. It is always an arrow: the real pointer changes shape over text and links, and that is not reproduced. It moves inside the same wrapper as the footage, so the zoom and the vertical panels carry it with no extra work.

## Run it

1. `<DATA>/venv/bin/python -I ${CLAUDE_SKILL_DIR}/scripts/vm_compose.py align --run "<RUN>" --intro 2.5`: writes `timing.json`, prints `align: video_end <s>, <k> cues`. Then `timing.py vtt` and `timing.py lanes` as for the other modes.
2. Write the intro (`compositions/intro.html`), then for each shape: `<DATA>/venv/bin/python -I ${CLAUDE_SKILL_DIR}/scripts/vm_compose.py compose --run "<RUN>" --skill "${CLAUDE_SKILL_DIR}" --data "<DATA>" --shape <S>`. It writes `compositions/scene-<id>.html` for every scene, copies the footage (sha256 checked) and `cursor.svg` to `<comp>/assets/footage/`, and writes `<comp>/vm-layout.json` (per scene: media start, zoom segments, panels and their views, keycaps, `focus_fallback`, `hold_at`, the pointer point count).
3. `scaffold.py`, the shape gates, `hf.sh check`, snapshot at each `hold_at`, render with `--video-frame-format png`, as in compose.md.

Exit codes for both commands: 0 ok, 1 a build failure with the cue, beat or scene named, 2 usage or an invalid `anchors.json`, 3 a missing input.

Generated scene files say `Generated by vm_compose.py` and are never hand-edited: change `anchors.json` and run compose again. `hf.sh check` may warn `duplicate_media_discovery_risk` in 9:16, where two panels deliberately play the same footage; it is a warning, not a fault.
