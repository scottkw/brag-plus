# Encode and review (stage 7)

Nothing is delivered until the frames of the final encode have been looked at and passed. Use the values from SKILL.md. Every frame comes from `encode/web.mp4`, never from the render or the composition, because the encode is the file the user receives.

This file describes one shape (the default 16:9). Each shape in `interview.formats` gets its own encode, frames, review and gate, never shared: a 9:16 or 1:1 shape takes `--shape <S>` on every command below and uses its own folders (`encode-9x16/`, `review-9x16/`, `encode-1x1/`, `review-1x1/`; `${CLAUDE_SKILL_DIR}/references/formats.md` has the table). A pass for one shape never counts for another.

## 0. VM mode only: review every take first

In VM mode each recorded take is judged before anything is composed, and again as part of the final-encode review below. The full flow, the take ledger and the retake ladder are in `${CLAUDE_SKILL_DIR}/references/vm-scenes.md` (section "Judging a take" and "The retake ladder and the budget"); in short:

1. `<DATA>/venv/bin/python -I ${CLAUDE_SKILL_DIR}/scripts/vm_takes.py frames --run "<RUN>" --take N` writes the take's review frames and `review/required.txt`. Look at every image it lists with the Read tool, as in section 3.
2. Write `<RUN>/vm/takes/NN/verdict.txt` with the Write tool, after looking: `take: N of M`, `verdict: pass` or `fail`, `dialogs:` (none, or what you saw), `beats:`, `cursor:` and `reasons:`. Then run `vm_takes.py verdict --run "<RUN>" --take N`; it records `aborted` itself for a guard failure, a denied recorder or a clone that was not deleted, whatever the file says.
3. The ledger counts every started take, aborted ones too. A failed take is retaken by the ladder in vm-scenes.md; a fourth take is the user's decision, never yours. A sync gap that fails is a stop for investigation, never a tolerance to widen.
4. Only an accepted take goes on to `vm_footage.py normalize` (vm-post.md). The scan and the gate below still run on the final encode of every shape: a clean take does not replace them.

## 1. Encode with a settled poster time

Pick the poster time `<T>` in seconds: a moment inside a scene where the key UI is fully shown, no transition or entrance animation is running, and nothing important sits under the centre play button. Mid-motion frames make a poor thumbnail, and so do frames where the title has not arrived yet. Check the beats you already looked at in compose to choose; the last second of a scene is usually settled.

`<DATA>/venv/bin/python -I ${CLAUDE_SKILL_DIR}/scripts/encode.py --run "<RUN>" --poster-at <T> --shape <S>`

It checks the master (the shape's canvas, 1920x1080 for 16:9, 30 fps, H.264 and AAC, same length as `timing.json`), normalizes loudness in two passes, strips metadata, writes `<encode>/web.mp4`, `<encode>/poster.webp`, `<encode>/poster.jpg` and `<encode>/encode.json`, then measures the final file: codec, `moov` before `mdat`, loudness and true peak, size, duration, tags and a byte scan.

A failure prints the measured numbers. Report them to the user plainly, as measured. If loudness missed, the script already tried one corrective pass before failing. If the cause is not obvious from the message, stop and tell the user what you know and what you do not know (the user's RULE 0, gotcha 22); do not retry in a loop and do not loosen a gate.

## 2. Extract the frames

`<DATA>/venv/bin/python -I ${CLAUDE_SKILL_DIR}/scripts/review.py frames --run "<RUN>" --shape <S>`

For every cue it takes frames just before the cue starts, shortly after it starts, at its middle and just before it ends; at every scene boundary a little before and after; plus the first frame, the poster frame and the last moments. It also writes contact sheets (`sheet-1.png`, `sheet-2.png`, ...) with two frames per second. The list of everything you must look at is `<RUN>/<review>/required.txt`; frames are in `<review>/frames/`, sheets in `<review>/` (`<review>` is `review` for 16:9).

Then run the privacy scan on this shape, before you look at any frame (command form and exit codes in `${CLAUDE_SKILL_DIR}/references/privacy-scan.md`):

`<DATA>/venv/bin/python -I ${CLAUDE_SKILL_DIR}/scripts/frame_scan.py scan --run "<RUN>" --shape <S>`

Exit 0 means no hits. Exit 1 means hits: follow privacy-scan.md for every one (show its crop, ask the user, record the answer with `decide`) before you write `review.txt`. Never skip this step, in any visual mode or shape.

## 3. Look at every image

Use the Read tool on each image named in `required.txt`: the contact sheets first (they show the whole arc and any gap), then every beat frame. Do not skip any and do not look at some and guess the rest: `review.txt` must carry a `viewed:` line per image, and writing one without viewing the image defeats the purpose of the gate. Then read `review/blank.json`. It lists each frame's brightness range; a frame flagged `blank: true` is nearly one flat colour. Decide for each flagged frame whether it is a real empty frame (fix it) or a brief transition you accept. The gate refuses while any flagged frame lacks its own `blank_ack: <image name>` line in `review.txt` (section 5), and you tell the user which flagged frames you accepted.

## 4. The four checks (and a fifth for 9:16 and 1:1)

Each becomes one line in `review.txt`.

- **dialogs**: no stray UI chrome, system prompts, permission dialogs, debug overlays or unfinished filler text ("lorem ipsum", "TODO") anywhere.
- **leaks**: no URL, domain, email address, hostname, access token or real personal data anywhere on screen, per the owner's rule. `frame_scan.py scan` (requirement DELIV-07) reads the frames of the encode and the composition's images; every hit it found was shown to the user and decided (`privacy-scan.md`). `scaffold.py` also refuses a composition whose visible text holds a URL, domain, IP address, host:port or email, and `deliver.py` scans the caption text the same way. Recognition can still miss tiny, low-contrast or briefly shown text, so `leaks: ok` also means you read small text yourself.
- **blank**: no blank or black frames, and the title is visible at the first frame (the first frame is the default thumbnail on many sites).
- **story**: each cue's described action is visible inside its own window, in storyboard order, and the end card shows the product name.
- **crop** (9:16 and 1:1 only): after looking at the dense frames of this shape, every storyboard beat of the first shape is present as a re-laid-out equivalent (or is listed as deliberately omitted), and nothing is cut at a frame edge. It asserts a purpose-built layout, never a crop, scale or letterbox of another shape's render (`formats.md`). The gate refuses these shapes without `crop: ok`.

## 5. Write review.txt

Write `<RUN>/<review>/review.txt` in exactly this format. Blank lines and lines starting with `#` are ignored; every other line must be one of these keys:

```
encode_sha256: <sha256 of <encode>/web.mp4, also in <encode>/encode.json>
viewed: <image name>       (one line for every name in required.txt)
dialogs: ok
leaks: ok
blank: ok
blank_ack: <image name>    (one line for each frame blank.json flags; none when nothing is flagged)
story: ok
crop: ok                (9:16 and 1:1 only)
leak_decision: <hit id> accept   (one line for each hit of the final scan; none when the scan is clean)
verdict: PASS
```

Be honest. If a check fails, write the real value (for example `leaks: issue`) and `verdict: FAIL`. A FAIL means: fix the composition or the voice, re-render, re-encode, extract the frames and look again. A new encode has a new sha256, so it needs a new review. Never edit `review.txt` to make the gate pass, never copy an old one forward, and never touch the images or `required.txt`.

## 6. Run the gate

`<DATA>/venv/bin/python -I ${CLAUDE_SKILL_DIR}/scripts/review.py gate --run "<RUN>" --shape <S>`

It exits 0 only when: `<encode>/encode.json` exists and its sha256 is that of `<encode>/web.mp4` (the file `encode.py` verified); `<review>/leaks.json` is bound to this encode, newer than it and covers the frames the gate recomputes; `required.txt` is exactly the list that `timing.json` and `encode.json` demand (the gate recomputes it, so a shortened list is refused); `timing.json` is not newer than the encode; `review.txt` is a regular file newer than the encode, `required.txt` and `blank.json`, names this exact encode's sha256, has a `viewed:` line for every image (and every image exists), has a `leak_decision: <hit id> accept` line for every hit of the final scan (and a matching `run.json` record from `frame_scan.py decide` for this encode), has all four checks `ok` (and `crop: ok` for 9:16 and 1:1), has a `blank_ack:` line for every frame `blank.json` flags, and says `verdict: PASS`. On refusal it prints every reason at once; fix them all, then run it again. Only an exit 0 lets you go on to delivery.
