# Audio: music, sound effects, mix and credits

Read this when the storyboard needs music slots and sound-effect cues, and again when a deliverable needs its credit line.

## Source of truth

Read `${CLAUDE_SKILL_DIR}/assets/manifest.json` at run time. It lists every bundled asset. Use only these records:

- Records with `kind` "music": each has `path`, `title`, `tags` and `attribution`.
- Records with `kind` "sfx": each has `path`, `title`, `license` and `attribution`.

Never hard-code a track title or an attribution string; take them from the record. Paths are relative to `${CLAUDE_SKILL_DIR}/assets/`. If a music file named below is not present in the manifest, tell the user and plan the video without music rather than reaching for audio from anywhere else.

## Music slots

A slot is a tag that appears on exactly one music record (or, for `alternate`, on the rotation pool). Choose the record whose `tags` contain the slot name; no other tag decides a slot. The tags come from each music record in `manifest.json`, and this table mirrors them:

| Slot tag | Other tags | File | Length |
|----------|------------|------|--------|
| upbeat | | `music/happy-beats-business-moves-vol-12-by-ende-dot-app.mp3` | 1:58 |
| bright | | `music/happy-beats-business-moves-vol-1-by-ende-dot-app.mp3` | 2:44 |
| cinematic | calm | `music/happy-beats-business-moves-vol-9-by-ende-dot-app.mp3` | 1:54 |
| alternate | | `music/happy-beats-business-moves-vol-10-by-ende-dot-app.mp3` | 1:00 |
| alternate | | `music/happy-beats-business-moves-vol-11-by-ende-dot-app.mp3` | 1:28 |

The calm track was chosen for the least treble energy over its first 60 s, measured when the tracks were bundled.

Alternate tracks are for variety, and `alternate` is the only slot with more than one track: take the first one in manifest order that the series has not used yet. Use one when the user asks for a different track, or for the second and later clips of a series, at the same tone levels as the slot they replace. Each clip's credit uses its own track's attribution.

Preset to slot:

| Preset | Slot |
|--------|------|
| default, yc-parody | upbeat |
| chaotic, app-store | bright |
| polished, cinematic | cinematic |
| deadpan | cinematic at a very low bed, or no music at all |

A freeform tone uses the slot of its base preset.

## Mix

- Bed level 0.30.
- Duck to 0.10 under narration, with about 0.25 s ramps down and up.
- A 1.5 s fade-out at the end of the video.
- A tone's section in `${CLAUDE_SKILL_DIR}/references/tones.md` may lower these levels; use the tone's numbers when it gives them.
- The bed is shorter than a long video: loop it to cover the full length, and start the fade-out 1.5 s before the end.
- The ducking is a volume lane on the looping bed clip (`data-automation`): `timing.py lanes` computes it from the tone's levels and scaffold embeds it, and the bed's own `data-volume` stays 1. Never tween the bed's volume separately in a scene; a second control double-applies the gain.
- Keep the bed ducked through the final line of narration, so the music never swells over the voice at the end.
- Do not assume a render comes out at any particular loudness. The final level depends on the engine version, so measure the finished file and adjust from the measurement (see `${CLAUDE_SKILL_DIR}/references/gotchas.md`).

## SFX use map

All SFX are the bundled files from the manifest, identified by filename. The lengths below were measured with ffprobe on the bundled files, in seconds, listed in the same order as the files; scaffold sets each clip's length from the file itself, so a clip never claims more than the file holds.

| Files | Length (s) | Use |
|-------|------------|-----|
| select_008, drop_001, drop_002, switch_005 | 0.047, 0.110, 0.191, 0.612 | A UI action: a selection, a drop, a switch. Audible effects first; select_008 is the shortest of them |
| click_002, click_003, click_004, click_005 | 0.010, 0.010, 0.010, 0.010 | Counter ticks only: a 10 ms tick is barely audible under a music bed, so never use one as the accent for a UI action |
| switch_005, switch_002, switch_007 | 0.612, 0.611, 0.614 | A state change: a toggle or switch flipping |
| switch_006, drop_003 | 0.611, 0.191 | Transition accents (these packs have no whoosh) |
| impactSoft_medium_000, impactSoft_medium_001, impactSoft_medium_004, impactSoft_heavy_000 | 0.118, 0.183, 0.147, 0.505 | A hard transition or a reveal |
| impactBell_heavy_000, impactBell_heavy_003 | 1.480, 0.654 | A logo payoff or a success moment |
| drop_001, drop_002 | 0.110, 0.191 | A completed action |
| glitch_002, error_005, error_006 | 0.030, 0.500, 0.500 | Chaotic accent only |
| bong_001, click_001, impactGeneric_light_000, impactPlate_light_000 | 0.123, 0.100, 0.139, 0.542 | Light accents |

How many SFX to use comes from the tone: see its Music + SFX line in tones.md. Place an SFX at the moment the visual it matches appears, never ahead of it.

## Credits

- Every deliverable that uses a bundled music track carries that track's `attribution` string from `manifest.json`, verbatim. The string says the track was edited: music synced to a video is Adapted Material under CC BY 4.0, so the credit must say it was modified.
- Credit Kenney for the SFX as well, using the SFX records' `attribution`. The CC0 license does not require it, but it is given anyway.
- Put the credit where the video is shown: in the embed snippet or page text next to the video, and in the video description when posting elsewhere.

## Other audio

At run time, use only the bundled files listed in the manifest. Never read or copy audio from another installed plugin: the bundled tracks are brag-plus's own copies. Never use audio from outside `assets/` unless the user confirms its license.
