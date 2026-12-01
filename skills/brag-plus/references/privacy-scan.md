# Privacy scan (before delivery)

Videos are made to be shared, so nothing sensitive may reach a shipped frame. The scan reads the pixels of the final encode and of every raster image the composition ships, and `review.py gate` (which `deliver.py` runs before it writes anything) refuses until the scan is bound to this exact encode and the user has decided every hit. Use the values from SKILL.md.

## What the scan reads

- The review beat frames (`<review>/frames/`), a 2 frames per second grid of `<encode>/web.mp4`, and every raster image (PNG, JPEG, WebP, GIF, AVIF) under the composition's `assets/` (only the top-level vendor, vo, music and sfx folders are skipped; an SVG is vector and is covered by the frames). Screenshots are read at their full captured size, which reads small text far better than a video frame.
- It runs for every visual mode (mock-up, screenshots, VM), every shape and every series clip. A mock-up can hold pixels the text check in `scaffold.py` cannot see (an image, a script-built label), so no mode is exempt.
- Text recognition is Apple Vision, on this computer only. No frame, image or recognized text is sent anywhere.
- A line Vision reads with confidence below 0.5 also gets a relaxed token check, because one misread character defeats an exact token pattern: 12 or more key characters that start like a known token (`sk-`, `ghp_`, `AKIA`...) or mix letters and digits become a `token` hit. Its place in `leaks.json` carries `"low_confidence": true`; it is a guess for the user to decide, and the user may accept it as shown.
- It flags tokens and keys, email addresses, URLs, home-folder paths, the user's own login, full name and computer name, IP addresses, host names with ports, and anything shaped like a domain (so a product name such as "Node.js" is a hit the user accepts).

## 1. Run it

After `review.py frames` and before you look at the frames:

`<DATA>/venv/bin/python -I ${CLAUDE_SKILL_DIR}/scripts/frame_scan.py scan --run "<RUN>" --shape <S>`

It writes `<review>/leaks.json` (bound to the encode's sha256), `<review>/scan/` (the grid frames) and `<review>/leaks/<id>.png` (one crop per hit). The first scan after a restart takes about half a minute while macOS loads its text model; later ones take seconds.

## 2. Exit codes

- **0**: no hits. Go on with the review.
- **1**: hits, one line each on stdout: id, kind, an excerpt such as `op…om (15 chars)` and the places. The full text is never printed, so it stays out of the session transcript; it is in `leaks.json`. Go to section 3.
- **2**: the scanner failed (text recognition or frame extraction), or text recognition found no text in any image at all (every video has a title or captions, so that means recognition is not working, not that the video is clean). No `leaks.json` is left, so delivery stays blocked. Stop and tell the user what failed and what you do not know. Do not write `review.txt` and do not retry in a loop (gotcha 22). There is no way around the scan.
- **3**: a stage is missing or stale. Run `review.py frames` for this shape first, then scan again.

## 3. Show each hit and ask

For every hit in `leaks.json`:

1. Use the Read tool on `<review>/leaks/<id>.png` and on the first frame named in the hit's `where` list (a `frames/` or `scan/` image, or the composition image after `comp:`).
2. Tell the user the kind, what the crop shows and where it appears (the times, or the composition image). Say the full text only if the user needs it to decide (read it from `leaks.json` then).
3. Ask with AskUserQuestion, at most four hits per call, three options each: mask the region, re-capture with demo data, or accept as shown.

Never choose for the user and never continue without an answer, even when asked to go straight through. One text seen in many frames is one hit and one answer.

## 4. What each choice means

- **mask** or **recapture**: change what is on screen to neutral stand-in data. In mock-up mode that means editing the scene text or image. In screenshot mode, run `shots.py mask` with the hit's box on the still, or capture again with demo data (`screenshots.md`). Either way rebuild from compose: render, encode, `review.py frames`, `frame_scan.py scan`, then review again. Only `accept` can stand on the encode that ships, so a mask or recapture decision never passes the gate.
- **accept**: the user has seen it and wants it shown. Record it as in sections 5 and 6.

## 5. Record each answer with decide

Once the user has answered a hit, record the answer in `run.json`:

`<DATA>/venv/bin/python -I ${CLAUDE_SKILL_DIR}/scripts/frame_scan.py decide --run "<RUN>" --shape <S> --hit <id> [--hit <id> ...] --choice <accept|mask|recapture>`

- This command is not pre-approved on purpose, so Claude Code asks the user to approve it as well: a second consent, like the paid ElevenLabs steps. Never run it for a hit the user has not answered, and never choose for them.
- Record mask and recapture answers too, then rebuild. A record belongs to one encode: after a rebuild the same text is a new hit on a new encode and is asked about again; the earlier record stays as history.
- `run.json` keeps only an excerpt and a hash of each text (for example `op…om (15 chars)`), never the text. The full text is in `leaks.json` (and in the pixel crops under `leaks/` and `scan/`), which sits in the git-ignored `brag-plus-runs/` folder (`manifest.py init` writes a `.gitignore` there); do not copy it anywhere else.
- Exit 1 means the scan is for another encode or the hit id is unknown (scan again); 3 means `leaks.json` or `run.json` is missing.

## 6. Record the decisions in review.txt

Add one line per hit of the current `leaks.json`, next to the usual checklist lines:

```
leak_decision: <hit id> accept
```

`<hit id>` is `L01`, `L02` and so on. `leak_decision: <hit id> mask` and `... recapture` are valid but make the gate refuse with a rebuild instruction. Write `review.txt` after the scan (it must be newer than `leaks.json`). A hit with no line, two lines for one hit, a line for an unknown hit or a malformed line each refuse.

The gate also needs the `run.json` record from section 5 for every hit of the final scan, for this encode and this text, with the same choice as the `review.txt` line. A line with no record, or a record that disagrees with its line, refuses.

`leaks: ok` stays in the checklist and still means you looked at small text yourself: recognition can miss tiny, low-contrast or briefly shown text, so the scan narrows the look and does not replace it.
