# Length and series

## The rule

- When the user gives no length, aim for about 30 seconds.
- Any length is allowed. There is no cap: never refuse a length and never silently shorten one.
- Above about 45 seconds, suggest a series instead of one long video: 3 to 5 clips of 15 to 30 seconds each, one feature per clip, with a shared opening look and a shared end card. Say why in one sentence (short clips hold attention and each one is easy to reuse on its own), then ask the user to choose.
- Honor the answer. If the user wants one long video, plan one long video.
- The series and formats answers are recorded in `run.json` (now `interview.series` and `interview.formats`). A chosen series is built as clips, each a normal run, then shipped in the tabbed player: read `${CLAUDE_SKILL_DIR}/references/series.md`. The shapes come from `interview.formats`: read `${CLAUDE_SKILL_DIR}/references/formats.md`. Then plan exactly what the user chose.

## Formulas

Both numbers come from the chosen tone (see `${CLAUDE_SKILL_DIR}/references/tones.md`):

- Narration characters = the tone's characters per second times the target seconds.
- Scene count = the tone's 30 s scene count times seconds / 30, rounded, never fewer than 3. Seconds per scene stay inside the tone's range; if they do not, change the scene count, not the range.

## Worked table, default tone (13 characters per second, 6 scenes per 30 s)

| Target | Narration characters | Scenes | Series suggested |
|--------|----------------------|--------|------------------|
| 15 s | about 195 | 3 | no |
| 30 s | about 390 | 6 | no |
| 45 s | about 585 | 9 | no (at the threshold) |
| 60 s | about 780 | 12 | yes |
| 90 s | about 1170 | 18 | yes |

## Series planning

A series is rendered as one clip run per clip (see `${CLAUDE_SKILL_DIR}/references/series.md`). These rules plan the clips.

- `plan.md` gets one beat list per clip, each with its own hook, highlights and outro, and a note on the shared opening look and end card.
- `storyboard.md` gets one scene table per clip, each following `${CLAUDE_SKILL_DIR}/references/storyboard.md`. The length and narration budget apply per clip.
- Each clip must stand alone: a viewer who sees only clip 3 still understands what the product is.
- The clip count and each clip's length are chosen from the facts: one clip per distinct feature that has its own facts in `facts.md`.
