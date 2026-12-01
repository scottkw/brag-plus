# Re-open a previous run

Offer this when the project already has `brag-plus-runs/` and the user wants to change a finished video (another voice, one line reworded, a second format) instead of making a new one. Only the stages the change touches run again; everything else is reused.

`<PY>` is `${CLAUDE_PLUGIN_DATA}/venv/bin/python`, and `<RUNS>` is the project root (the folder that holds `brag-plus-runs/`). `reopen.py` only reads run files and writes `run.json` through `manifest.py`; it never touches the video, audio, composition or delivery files.

## The conversation

1. List the runs: `<PY> -I ${CLAUDE_SKILL_DIR}/scripts/reopen.py list --root "<RUNS>"`. It prints one row per run, newest first: created date, slug, formats, voice, whether it is a series (with its clip count), the last finished stage and the path. A run whose `run.json` cannot be read is listed with the reason; tell the user, and do not open it. Ask which run to re-open.
2. Baseline it before anything changes: `<PY> -I ${CLAUDE_SKILL_DIR}/scripts/reopen.py open --run "<RUN>"`. A run from the first version has no record of what fed each stage. `open` migrates it to the current record and fills that in, but only where every artifact recorded for a stage still matches its checksum and the voice on disk is the recorded voice. A stage that fails either check stays `unknown` (with the reason printed), and so does everything after it; those stages run again. Run `open` first: baselining after a change would record the change as if the old outputs had been made with it.
3. Ask what the user wants to change, and apply it as the table below says.
4. Show the plan: `<PY> -I ${CLAUDE_SKILL_DIR}/scripts/reopen.py plan --run "<RUN>"`. Each row is a stage (and its shape), its state, why, any recorded file that changed on disk, and the action. Say in plain words which stages will run and which are reused, then confirm before running anything.
5. Run the listed stages in the order shown, each through its own reference (planning, storyboard, voice, compose, review, deliver, formats, series). Record each stage again as SKILL.md describes, with `--shape` for the per-shape stages, so the record holds what fed the new output.
6. Run `plan` again. Repeat from step 5 until every row is `fresh`. Rows marked `dropped` stay as reported.

| State | Meaning |
|-------|---------|
| fresh | Recorded, and nothing that feeds it has changed. Reuse it. |
| stale | An input changed (the reasons name it: a file, a setting, a cue as `cue:C2`) or an upstream stage is stale. Run the action. |
| missing | Never recorded, or recorded as failed or skipped. Run it. |
| unknown | Recorded before inputs were tracked and `open` could not baseline it. Run it. |
| dropped | Recorded for a format the run no longer lists. Reported only; its files are kept. |

## Applying a change

Write the whole interview object again with the Write tool to `<RUN>/interview.json` (never put its text on a command line), then `<PY> -I ${CLAUDE_SKILL_DIR}/scripts/manifest.py interview --run "<RUN>" --answers-file "<RUN>/interview.json"`. Change only the field the user named. A line is different: edit `storyboard.md`, run `cues.py`, and record the `storyboard` and `cues` stages.

| User change | How to apply it | Goes stale | Reused |
|-------------|-----------------|------------|--------|
| Voice, provider, speed or model | Rewrite the interview | `voice` (all cues), then `timing`, and `compose`, `render`, `encode`, `review`, `deliver` in every shape | facts, plan, storyboard, cues |
| One narration line | Edit `storyboard.md`, run `cues.py` | `cues`; `voice` for that cue (`cue:<ID>`); `timing`; `compose` (author the scene of that line, then re-scaffold); `render` to `deliver` | every other cue's audio and words |
| Add a format | Rewrite the interview with the new shape in `formats` | `compose`, `render`, `encode`, `review`, `deliver` for the new shape only | all voice and timing, every existing shape |
| Remove a format | Rewrite the interview without it | nothing; its rows show as `dropped` | everything; the files stay |
| Music track | Run `scaffold.py` again for each shape with the new `--music`, and record `compose` again | `render`, `encode`, `review`, `deliver` for each shape (the plan shows them once `scaffold.py` has rewritten the composition; it cannot see the choice before) | voice, timing |
| Length or tone | Rewrite the interview | `plan`, then `storyboard` onward: a new length or tone is a redo from the plan, said honestly, not a retime | facts |

Notes on the table:

- Re-scaffolding replaces retiming. `scaffold.py` rewrites every start and duration in `<comp>/index.html` from `timing.json` and never touches the scene files. When a compose row says `re-scaffold`, run it and nothing else; if the row lists scenes whose length moved by more than 15 percent, look at those scenes again (the threshold is advice, and the review gate still decides).
- When a compose row says `author`, edit the scene files it names (in every shape), then re-scaffold.
- One changed line with Kokoro runs `synth.py --only <ID>` and `timing.py transcribe --only <ID>`, with the same voice and speed as the full run. If the number of cues changed, ids are renumbered, so every cue after the change shows as changed; that is more re-synthesis than one line, and the plan says so by listing them.
- A VM-mode run (`visual_mode` `vm`) times and builds its scenes from the recorded take, not with `timing.py transcribe` and hand-authored scenes. After any change that makes `timing` stale (voice, a narration line), run `vm_compose.py align` again (then `timing.py vtt` and `lanes`), and for each shape `vm_compose.py compose` again before re-scaffolding, as in vm-post.md; generated scene files are never hand-edited. A changed line still has to fit its beat: if it no longer fits, fix `anchors.json` first, then a longer tail, and only then a new take. A change to what is done on screen (a beat, an action, a window) is a new take through vm-scenes.md and counts against the take budget; say so before starting. Music and format changes work as in the table.
- A voice change on Kokoro or ElevenLabs redoes every cue. With ElevenLabs, show the fresh character count and cost first (`eleven.py estimate`, then `eleven.py synth` with the approved count): only cues whose text or voice settings are not already cached are billed, so a one-line change costs one line.

## Never overwrite a delivery

A re-delivery is always a new revision (`.rN`), because published files are cached by viewers and networks (gotcha 24). Never overwrite or replace a file in `deliver/`, and never delete one: the plan never proposes either, and `dropped` shapes keep their files. After a re-delivery, tell the user which names are new and that the earlier ones still exist, so a page that links the old file keeps working until they change the link.
