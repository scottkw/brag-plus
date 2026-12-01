# Deliver (stage 8)

Delivery runs the review gate first and writes nothing if it refuses. Each shape in `interview.formats` is its own delivery and its own revision series: run this stage once per shape, with `--shape <S>` (16:9 may leave it out), after that shape's review gate passed (`${CLAUDE_SKILL_DIR}/references/formats.md`). The captions are shared: every shape ships the run's one `captions.vtt`. It then runs `encode.py verify` again on the MP4 it ships, checks both posters against the hashes `encode.py` recorded, refuses captions older than `timing.json`, and scans the caption text for URLs, domains, IP addresses and emails; any of these also refuses without writing. Use the values from SKILL.md; `<name>` is the run slug, and the music and SFX choice must be the same as at the compose stage.

## Run it

`<DATA>/venv/bin/python -I ${CLAUDE_SKILL_DIR}/scripts/deliver.py --skill "${CLAUDE_SKILL_DIR}" --run "<RUN>" --name <name> --music music/<file>.mp3 --sfx "<RUN>/sfx.json" --shape <S>`

The credit is read from the audio clips `comp/index.html` plays, not from these flags; delivery refuses, naming the difference, when the flags disagree with the composition (a video with the bed delivered with `--no-music`, another track, a missing or extra sound effect). Use `--no-music` instead of `--music` when there is no bed, and leave `--sfx` out when there is no `sfx.json`. It prints the base name it chose: `<name>` for 16:9, `<name>-9x16` for 9:16 and `<name>-1x1` for 1:1. A later delivery of the same name and shape becomes `<name>.r2` (`<name>-9x16.r2`), then `.r3`, and so on, and nothing already delivered is ever overwritten (gotcha 24). Say which revision this is.

Claim a delivery only when `deliver.py` exited 0. A refusal or any other non-zero exit means the video was not delivered: report the reasons it printed and go back to the review stage.

## Tell the user what they have

Everything is in `<RUN>/deliver/`. For each shape delivered, list each file with its one-line purpose, then the numbers from that shape's `<base>.json`:

- `<base>.mp4`: the video, web-ready (H.264, starts playing before it finishes downloading).
- `<base>.poster.webp` and `<base>.poster.jpg`: the poster image, with a JPEG fallback for browsers that cannot show WebP.
- `<base>.vtt`: the captions, matching the narration.
- `<base>.embed.html`: the paste-ready snippet.
- `<base>.json`: file sizes, checksums, measured loudness, the music used and the credit text.

Give the duration, the size in megabytes and the measured loudness (integrated LUFS and true peak) from `<base>.json`, and say where the snippet is. Hosting the files is the user's job: they upload the MP4, both posters and the VTT, and keep the file names the snippet uses (or edit the four paths in it).

## VM mode: the report line

For a VM run the report names the take count exactly as `<DATA>/venv/bin/python -I ${CLAUDE_SKILL_DIR}/scripts/vm_takes.py report --run "<RUN>"` prints it ("take N of M", from the ledger, aborted takes included), says that the recording is of a prepared VM of the app and that every clone was removed (only after reading each take's `session.txt` for `clone-deleted=yes`), and reminds the user that VM mode is partly manual and that macOS will ask about monthly to confirm Screen Recording again. Never round the count down or leave out an aborted take.

## The credit

The snippet's caption line holds the music credit exactly as `manifest.json` gives it. For CC BY 4.0 music it says the track was edited (trimmed, faded and mixed under voice-over), and that statement is part of the credit (S3 verdict). It must stay next to the video wherever the video is shown, and go into the video description when the video is posted elsewhere (audio.md Credits). When effects were used, the Kenney credit follows it. Show the user the credit line as written, and do not shorten or reword it. It is page text, so it may contain the author's site and license links; that is required and is separate from the no-URL rule for the video, narration and captions.

## The snippet

- Captions are on by default and the viewer can still switch them off.
- The video starts only when the viewer clicks play; nothing autoplays.
- The WebP poster is shown first; the JPEG twin is named in the snippet's first comment as the fallback.
- If the captions file will be served from a different origin than the page (a CDN, say), add `crossorigin="anonymous"` to the `<video>` element, or the browser will not load the captions.

## First-cut sign-off

Ask the user to watch and listen to this first cut (the first shape listed in the interview) before anything else is built (gotcha 23): the pacing, the wording, the voice, the music level, whether every screen shows what it should. Do not start the other shapes in `interview.formats`, or other lengths, until they have signed off; then build each other shape from the same narration through its own compose, shape gates, render, encode, review and delivery (`formats.md`). Then map each change request to the stage to revisit:

- a line's wording: edit the storyboard, then re-voice that single cue;
- how a screen looks or moves: compose;
- music too loud or too quiet: the lane levels for the chosen tone;
- the poster frame: encode again with a new `--poster-at`.

Any change after compose needs a new render, a new encode and a new review. The result is delivered as the next revision (`<name>.r2`); the first one stays as it was.
