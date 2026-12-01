# Storyboard

Stage 4 turns `plan.md` into `storyboard.md`: a scene-by-scene table where every spoken line is tied to a fact and to something on screen.

## Inputs

- `plan.md` (angle, tone, target length, beats) and `facts.md` from stage 3.
- The tone's section in `${CLAUDE_SKILL_DIR}/references/tones.md`.
- The length rules in `${CLAUDE_SKILL_DIR}/references/length-and-series.md`. This version renders one video: if the user chose a series, write the one scene table for the video they picked (see that file).

## Scene table

One row per scene, with these columns:

| Column | What goes in it |
|--------|-----------------|
| Scene ID | S1, S2, S3 and so on (restart per clip in a series, prefixed by the clip number, for example C2-S1); only letters, digits, `-` and `_`, at most 32 characters |
| Start - End | Seconds from the start of the video, for example 6.0 - 11.0. The intro occupies 0 to 2.5 s, so the first scene starts at 2.5 or later; scenes never overlap and each ends after it starts |
| Beat | hook, problem, highlight or outro |
| Visual | What is on screen, by visual mode: mock-up = an HTML recreation of a named UI view; screenshots = which screen, plus the pan or zoom target; VM footage = which recorded action |
| Narration cue | One cue per scene: the exact spoken words in quotation marks, at most 84 characters (two caption lines), followed outside the quotes by the fact IDs they rest on, such as [F2]. Split a longer line across two scenes. Only the quoted text is ever sent to a voice, so it holds spoken words only: no brackets, fact IDs, URLs, domain names, email addresses, stage directions or tags a voice could read aloud |
| On-screen text | The words shown on screen, if any. No URL, domain name or email address |
| Transition in | From the tone: type and seconds |
| Music/SFX cue | Pick the music slot and the SFX per `${CLAUDE_SKILL_DIR}/references/audio.md` |
| Camera move | none, push-in, pan, or the zoom target |

Example row, default tone, for Tidy, a fictional to-do app:

| S2 | 4.5 - 10.5 | highlight | Mock-up: the Today view with one task being dragged in | "Drag a task to Today and Tidy sorts the rest of the week around it." [F2] | "Drag. Done." | crossfade 0.4 s | upbeat bed ducked, drop_001 on the drop | slow push-in on the task |

## Duration math

- Narration budget = the tone's characters per second times the target seconds.
- Scene windows plus the intro and the end air add up to the target within 1 second.
- The intro occupies 0 to 2.5 s and the first scene starts at 2.5. The video ends 2.0 s after the last cue ends (music fade-out), so the scenes cover the target length minus about 4.5 s.
- Scene count comes from the tone's pacing, scaled by length (see `length-and-series.md`).
- Check each cue's length against its scene: characters in the cue divided by the tone's characters per second should fit inside the scene with a little air.

## Cue-to-visual rule

- A cue starts no earlier than the visual it describes appears, and ends before that visual leaves.
- No cue describes anything that is not on screen at that moment.
- Real cue durations are measured one by one when the audio is generated. The storyboard timings are targets, so leave a little slack in every scene.

## Checklist before writing the file

1. Every cue cites at least one fact from `facts.md`, and no cue states more than that fact says.
2. On-screen text has no personal data, hostnames, email addresses or tokens.
3. The length rule was applied: scene count and narration budget match the target; a series was suggested above about 45 s and the user's choice honored.
4. Cue text contains only words to be spoken, each cue is at most 84 characters, and neither the cues nor the on-screen text hold a URL, domain name or email address.

## Output

Write `storyboard.md` in the run folder, then ask the user whether they want changes before any later stage (skip the question if they asked to go straight through). After the file is written, `cues.py --run <RUN> --cps <the tone's characters per second>` must exit 0 before the voice stage starts (run it as `<DATA>/venv/bin/python -I ${CLAUDE_SKILL_DIR}/scripts/cues.py --run "<RUN>" --cps <number>`). It writes `cues.json`. Exit 1 means fix the storyboard: a cue that cites no fact or a fact missing from `facts.md`, spoken text holding brackets, fact IDs, a URL, a domain name, an IP address, a host with a port or an email (fullwidth and other look-alike dots count), on-screen text holding any of those but brackets, a cue over 84 characters or empty, a scene starting before 2.5 s or overlapping the one before, a repeated scene id (case ignored), a scene id with anything but letters, digits, hyphen and underscore or over 32 characters (it becomes a file name), or a scene table without a `Start - End` column. Each message names the scene. A warning on stderr (a cue too long for its scene, or total narration over the tone's budget) still exits 0: check that scene's fit and lengthen the scene or shorten the cue.
