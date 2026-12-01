# Series: several short clips and one tabbed player

A series is several short feature clips on one page, one tab per clip. Offer it when the requested length is above about 45 seconds (see `${CLAUDE_SKILL_DIR}/references/length-and-series.md`); honor the answer, and never push it on a user who asked for one long video.

`<PY>` is `${CLAUDE_PLUGIN_DATA}/venv/bin/python`, `<RUN>` is the series parent run (the folder `manifest.py init` made) and `<SKILL>` is `${CLAUDE_SKILL_DIR}` from SKILL.md's "Resolved paths for this run". Every script exits 0 on success, 1 on a refusal it explains, 2 on a bad argument and 3 on a missing input.

## How it is built

The parent run holds the shared work: `facts.md`, `plan.md`, the interview and the finished player. Each clip is a complete run of its own in `<RUN>/clips/NN-<id>/` with its own storyboard, cues, voice, timing, compositions, render, encode, review and delivery. Every script in this skill works on a clip folder exactly as it works on a single run, so re-open, formats, the review gate and the commercial-use gate all apply per clip.

`reopen.py plan` on the parent run lists only `facts`, `plan` and `player`: the stages from `storyboard` to `deliver` live in the clip runs, so the parent does not list them as missing. Run `reopen.py plan` on a clip folder to see that clip's stages.

## 1. Plan the series

1. Run the interview as usual with `series` true and the lengths the user wants. Run `facts` and `plan` on the parent run.
2. `plan.md` gets one beat list per clip, each with its own hook, highlights and outro, and a note on the shared opening look and end card. Each clip must stand alone: a viewer who sees only clip 3 still understands what the product is. Use 2 to 8 clips; one clip per distinct feature that has its own facts.
3. Author the shared opening look and the shared end card once. Copy them into each clip's compositions so the clips look like one set.
4. ElevenLabs only: run `python3 -I <SKILL>/scripts/eleven.py status --run "<RUN>"` on the parent before the next step, so every clip run inherits the acknowledged `elevenlabs` block (and the user answers the commercial-use question once). Each clip then gets its own `eleven.py estimate` and its own exact `--approved-chars` approval before its paid call; no combined estimate is claimed.

## 2. Make the clip runs

Write the clips file with the Write tool (never put titles on a command line) to `<RUN>/clips.json`:

```
{"clips": [{"id": "drag", "title": "Drag files in", "tab_label": "Drag", "length_s": 20},
           {"id": "find", "title": "Find them again", "tab_label": "Find", "length_s": 20}]}
```

An id is a-z, 0-9 and hyphens, at most 24 characters. A title is at most 60 characters and a tab label at most 24, with no `<`, `>`, `{` or `}` and no web address, domain or email (none is shown anywhere). Then:

`<PY> -I <SKILL>/scripts/series.py init --run "<RUN>" --clips-file "<RUN>/clips.json"`

It makes `<RUN>/clips/01-<id>/`, `02-<id>/` and so on, each a schema-2 run with the parent's voice, formats and `facts.md`, `series` off and its own `length_s`, plus `<RUN>/series.json` (the clips in tab order), and deletes the clips file (only when it is directly inside `<RUN>`, as above; a clips file anywhere else is left in place). It refuses when `clips/` or `series.json` already exists: a clip is re-made through `reopen.py` on its own folder, never by running `init` again.

## 3. Build each clip

Build every clip as a normal run in its own folder (`<CLIP>` is `<RUN>/clips/NN-<id>`), with the same voice and the same formats: storyboard, cues, voice, timing, compose, render, encode, review, deliver, recording each stage in the clip's `run.json`. Name each delivery distinctly (for example `<slug>-<id>`) so the files in the series folder cannot collide.

Sign off the first clip's first cut before building the others (gotcha 23): a mistake in the shared look is cheaper to fix once than in every clip.

## 4. Check, then build the player

For each shape the series is delivered in:

`<PY> -I <SKILL>/scripts/series.py check --run "<RUN>" --shape 16:9`

It reads each clip's current delivery for the shape from the clip's own `run.json`, checks every delivered file against its deliver json, and prints each clip's loudness. It refuses when a clip has no delivery for the shape, when a file changed, when a true peak is above -1.5 dBTP, or when the integrated loudness of the clips differs by more than 1.0 LU (clips that jump in loudness between tabs sound broken). The refusal names the clip furthest from the median and prints the corrective sequence: re-encode that clip with `encode.py --run <CLIP> --shape <S> --poster-at <T> --target-lufs <median>` (the target must be between -18.0 and -14.0), view the new review frames, run the review again and deliver again as a new revision. Then run `check` again.

`<PY> -I <SKILL>/scripts/series.py player --skill "<SKILL>" --run "<RUN>" --shape 16:9 [--base /brag/<slug>/]`

It runs `check` first and prints the new folder, `<RUN>/deliver/series-<tag>/` (`series-<tag>.r2` and so on when it exists; nothing is overwritten). A series in two shapes gives two folders. The folder holds `player.js` and `player.css` (byte copies), every clip's MP4, posters and captions, `series.html` (the markup to paste), `preview.html`, `README.txt` and `series.json`.

Record the parent's player stage so a later `reopen.py plan` can see it:

`<PY> -I <SKILL>/scripts/manifest.py stage --run "<RUN>" --name player --shape 16:9 --input clips/01-<id>/deliver/<base>.json --input clips/01-<id>/run.json (repeat both for every clip) --artifact deliver/series-16x9/series.json`

Passing each clip's `run.json` as an input makes the player stale when a clip is delivered again.

## 5. Open the preview, then hand over

Open `preview.html` from the series folder through a local web server (captions do not load from `file:` URLs) before any wiring or install, and look at it: the tabs, the first clip's poster, a clip playing with captions showing, and the Up next button at the end of the first clip.

What the user gets and how to install it:

- Copy every file in the folder except `series.json`, `preview.html` and `README.txt` to one static folder their site serves at the base path (default `/brag/<slug>/`), and paste `series.html` where the clips should go. `README.txt` says the same.
- It needs no inline script and no inline style, so it works under a strict content security policy (`script-src 'self'; style-src 'self'`). The clip list is a script element of type `application/json`, which is data, not script.
- React and JSX sites put `player.js` and `player.css` in their public or static folder and render the same markup (no iframe); a player added to the page after load is picked up.
- Fixed behavior, not options: playback starts only after a viewer click, a clip never starts another clip, captions are on by default, switching tabs pauses the playing clip, only the selected clip's transcript shows, every clip but the last offers an "Up next" button ("Next: <title> →") at its end, and the last clip offers Replay only.
- The credit line (music, sound effects, and an ElevenLabs voice credit when it applies) is part of `series.html`; keep it on the page.
