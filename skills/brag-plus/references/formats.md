# Formats: 16:9, 9:16 and square from one narration

The user picks one or more shapes in the interview (16:9 is the default). Every shape is its own composition on its own canvas, driven by the same narration. A shape is never made by cropping, scaling or letterboxing another shape's render.

## One narration, one composition per shape

Shared, byte for byte, across shapes:

- the voice files `<RUN>/voice/<ID>.wav` (each shape's `assets/vo/<ID>.wav` is a copy; `cmp` and `sha256` must agree, gotcha 12),
- `timing.json` (cue starts, scene windows, `video_end`), so every shape has the same length,
- the bed lane (`bed-lane.json`), the SFX list and their times,
- the one `captions.vtt`.

Re-authored for each shape:

- the layout: what sits where, which panels stack, how much text a beat carries,
- the type scale,
- the choreography inside each scene (entrances re-flowed for the canvas).

Scene composition ids and `window.__timelines` keys stay the same in every shape (`intro`, `scene-s1`, `scene-s2`). The files differ: each shape has its own `compositions/` folder with its own `data-width` and `data-height` on the sub-composition's root.

## Folders and names

These come from `scripts/shapes.py`; no script holds a literal size or folder name.

| Shape | Canvas | Composition | Master | Encode | Review | Delivered files |
|-------|--------|-------------|--------|--------|--------|-----------------|
| 16:9 | 1920 x 1080 | `comp/` | `render/master.mp4` | `encode/` | `review/` | `deliver/<name>.*` |
| 9:16 | 1080 x 1920 | `comp-9x16/` | `render/master-9x16.mp4` | `encode-9x16/` | `review-9x16/` | `deliver/<name>-9x16.*` |
| 1:1 | 1080 x 1080 | `comp-1x1/` | `render/master-1x1.mp4` | `encode-1x1/` | `review-1x1/` | `deliver/<name>-1x1.*` |

A second delivery of any shape becomes `<name>-9x16.r2` and never touches the first. The delivered `<base>.json` carries `"shape"` and `schema_version` 2. Captions are shared: every shape ships the run's one `captions.vtt`.

## Command sequence for one shape

Replace `S` with `16:9`, `9:16` or `1:1`; for 16:9 the flag may be left out. Every call uses absolute paths and the venv Python as in the other references.

1. Author `<comp>/compositions/intro.html` and `scene-<id>.html` for this canvas.
2. Scaffold: `scaffold.py --skill ... --data ... --run ... --music <path> --sfx <RUN>/sfx.json --shape S`. It writes `<comp>/index.html` and copies voice, music, SFX and GSAP into `<comp>/assets/`.
3. Gate the composition: `shape_guard.py comp --run <RUN> --shape S` (canvas on root, intro and scene hosts; one voice clip per cue; voice bytes equal to `voice/<ID>.wav` and to `durations.json`; no composition path outside the folder).
4. Check: `hf.sh check --json <comp> > <RUN>/check-<tag>.json`, then `shape_guard.py layout --shape S --check-json <RUN>/check-<tag>.json`. Layout refuses a lint error, `browserSkipped` and any `outside_safe_zone` finding, because `.ok` stays true when text sits under platform UI.
5. Render to the shape's master: `hf.sh render --quiet --fps 30 --quality delivery -o <RUN>/<master> <comp>`. No `--resolution` flag; the canvas on the root decides the size.
6. Encode: `encode.py --run <RUN> --poster-at T --shape S`.
7. Frames: `review.py frames --run <RUN> --shape S`, then look at every image in `<review>/required.txt`.
8. Write `<review>/review.txt`. For 9:16 and 1:1 it carries `crop: ok` besides the usual checklist.
9. Gate and deliver: `deliver.py ... --shape S` runs `review.py gate --shape S` first and refuses without a pass for that exact shape.

## Layout rules per shape

**16:9** is as the compose reference describes.

**9:16**

- Essential content (anything meant to be read or watched) sits inside x 120 to 888 and y 288 to 1248. Below y 840 the clear width narrows to about 780 px (the platform action rail). `check` audits this by default on a vertical canvas.
- Type is about 1.3 times the landscape size; nothing meant to be read is under 28 px.
- Panels that sat side by side become a vertical stack.
- Frame 0 shows the hook (wordmark and tagline), never black.
- Entrances are re-flowed: motion that crossed a wide frame becomes motion along the tall one, and starts inside the safe area.

**1:1**

- One centred column, or a 2 x 1 grid.
- Less text per beat than landscape.
- Keep content inside the 80 percent title-safe box (a 108 px inset on every edge). This is advice, not a gate; `check`'s ordinary errors still apply.

## No crop, scale or letterbox

A shape's master comes only from that shape's composition. `crop: ok` in `review.txt` asserts two things, after looking at the dense frames of that shape: every storyboard beat of the first shape is present as a re-laid-out equivalent (or listed as deliberately omitted), and nothing is cut at a frame edge. The mechanical half is `shape_guard.py`; the review line is the creative half.

## Order of work

Build and deliver the first shape listed in the interview formats. Then pause for the user's sign-off on that first cut (gotcha 23) before building the other shapes: a change after sign-off in the first shape would otherwise have to be redone in every shape. Authoring the next shape starts from the signed-off scenes' copy and timing, and changes only what the canvas needs.

## 9:16 from recorded footage (screenshots and VM mode)

**Decision: relayout is the default, a center crop is forbidden, and native portrait recording is an optional mode.** Relayout is built: `vm_compose.py compose` produces the 9:16 and 1:1 compositions from the recorded footage (`${CLAUDE_SKILL_DIR}/references/vm-post.md`), and `shots.py compose` does the same for screenshots. Arithmetic that backs it: a 16:9 frame cropped around its center to 9:16 keeps (9/16)/(16/9) = 31.6 percent of the width, so most of the interface is cut away. How the vertical composition is built from recorded footage:

- The 9:16 composition stacks two views of the **same footage file** (two `<video>` clips with the same `src`, each inside a wrapper `div` with `overflow: hidden`): a top context panel showing the whole window fitted to 1080 px wide (about 608 px tall, nothing cropped), and a bottom focus panel showing the beat's focus rectangle scaled to 1080 px wide. Headline and caption text sit in the safe band above or between the panels. Scale and translate on the wrapper elements only (the HyperFrames rule for animating media), never on the timed media element itself.
- The per-beat focus rectangle is the same data the scripted camera zoom needs: normalized x, y, w, h per beat in `anchors.json`, in source-normalized coordinates. The vertical layout reads it too, so there is no second authoring pass.
- Quality rule: the focus rectangle's source width must be at least 1080 px. Never upscale past source pixels. A 16 px inset crop of a 2560 px wide capture leaves 2528 px, so the smallest focus rectangle is about 43 percent of the width. A beat that needs a tighter focus falls back to the context panel alone for that beat, and the report flags it.
- Cursor and keycap overlays are composited in the composition, so they are positioned through the same rectangle-to-panel mapping in both panels. Keep overlay coordinates in source-normalized space, not pixel space.
- Native portrait recording (setting the guest display to a portrait size) is not built in this version and its feasibility is not verified; VM mode records the landscape display and relays out. Decide the aspect before recording, because it cannot be recovered afterwards.
- Screenshot mode follows the same rule: the pan and zoom regions are chosen per shape, never a crop of the landscape move. `shots.py compose` builds the context-and-focus panels for each shape (`${CLAUDE_SKILL_DIR}/references/screenshots.md`).
