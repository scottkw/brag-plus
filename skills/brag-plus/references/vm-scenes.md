# VM mode: turning a plain-words demo into a scene, recording it, judging it and retaking it

A scene is a short bash file you write for one demo. A session runs it once in a throwaway clone of the golden VM, records the clone's window, and leaves a take folder. VM mode is partly manual and per app, so never describe it to the user as fully automated: they build the golden with you, give macOS two permissions by hand, keep their hands off the Tart window during each take, and the first real take on a Mac may need a retake or a fix to a wait or a position. Use the resolved values from SKILL.md for `<DATA>`, `<RUN>` and `${CLAUDE_SKILL_DIR}`. `<PY>` is `<DATA>/venv/bin/python -I`.

## Order of work

1. Facts and storyboard first, as for every mode. The storyboard says what is on screen for each sentence.
2. Voice first: write the cues and synthesize them (`cues.py`, `synth.py`) before the scene, so every cue's duration is known.
3. Then the scene. Size each beat's waits from the cue spoken over it: the beat lasts at least the cue's duration plus 0.3 s. The footage is fitted to the narration by waiting longer in the scene; it is never retimed. If a sentence does not fit, fix the offset in `anchors.json` first (see vm-post.md), then a longer tail, then the scene's waits and a retake.
4. Record, review, retake if needed, then the post steps in vm-post.md.

## Recon with a held clone

Writing a scene blind costs a full session per mistake. `session.sh --hold` keeps a clone up so you can look and try, one tool call at a time, and `hold.sh` drives it. Run the hold in the background (Bash `run_in_background`), because a foreground call that times out is killed and its cleanup never runs:

```
bash ${CLAUDE_SKILL_DIR}/scripts/vm/session.sh --data "<DATA>" --skill "${CLAUDE_SKILL_DIR}" --run "<RUN>" --hold
```

Write `<RUN>/vm/vm.json` first (next section). When `<RUN>/vm/hold.json` appears, the clone is up:

| Command (after `bash ${CLAUDE_SKILL_DIR}/scripts/vm/hold.sh --data "<DATA>" --run "<RUN>"`; `windows` alone is pre-approved, and only in the form `bash ${CLAUDE_SKILL_DIR}/scripts/vm/hold.sh windows --data ${CLAUDE_PLUGIN_DATA} --run "<RUN>"` with the real value for the variable) | What it gives you |
|---|---|
| `windows` | the guest's on-screen windows as JSON: owner, layer, bounds in guest points |
| `di click X Y`, `di key cmd+n`, `di type "text"`, `di drag ...` | one input step, exactly as a scene will send it |
| `snapshot /abs/path/shot.png` | one still of the clone's window, plus its scale and title bar size; look at it |
| `stop` | ends the hold and cleans up |

The hold ends by itself after 20 minutes without a `hold.sh` command, or on `stop`. It records nothing and uses none of the three takes. If the hold is killed instead of stopped, the next session stops on the leftover lock and clone: that is a RULE 0 stop, tell the user, do not delete anything yourself.

Measure, never assume. Read window positions from `windows` and screen pixels from a snapshot (guest points = image pixels divided by the scale, after subtracting the title bar height from y). A position copied from another Mac, another macOS version or another window size will click the wrong thing.

## vm.json and scene.sh

Write both with the Write tool, never on a command line. Anything the user said stays in these files.

`<RUN>/vm/vm.json`:

```json
{"schema_version": 1,
 "golden": "brag-plus-golden-textedit-27",
 "app": {"name": "TextEdit", "bundle_id": "com.apple.TextEdit"},
 "display": "1280x720",
 "anchor": {"event": "down", "n": 1}}
```

`golden` must be a golden this skill built (it is checked against the registry); `display` is the golden's points size; `anchor` is the first visible reaction to an input the sync gate times (see vm-post.md). Its tolerance (0.3 s) is fixed in the script: vm.json has no `max_gap`, and a file that sets one is refused.

`<RUN>/vm/scene.sh` defines exactly two functions, `scene_setup` (not recorded: open the app, arrange windows, warm caches) and `scene_beats` (recorded). It is bash against `scene-lib.sh`, nothing else, no other DSL. Two working examples live next to this skill, copy one and change the story: `${CLAUDE_SKILL_DIR}/vm/scenes/textedit.sh` (type, bold, save) and `${CLAUDE_SKILL_DIR}/vm/scenes/finder.sh` (new folder, view).

| Function | What it does |
|---|---|
| `guest CMD...` | run one command in the clone; each argument is quoted, nothing is evaluated |
| `di SUBCMD ARGS...` | the input driver: `move`, `click`, `drag`, `key` (for example `cmd+s`), `type`, `wait`, `state` |
| `open_app BUNDLE_ID [SECS]` | open the app and wait for one of its windows |
| `windows` | the window list as JSON; pipe it to `jq` |
| `expect_window OWNER [COUNT]` | succeeds when the app has that many windows (at least one without COUNT) |
| `beat NAME` / `beat_end NAME` | mark a moment on the host clock; NAME is `[a-z0-9-]`, 1 to 32 characters |
| `guard DESC CMD...` | run CMD; if it fails the take ends with exit 75 and DESC is recorded |
| `settle SECONDS` | wait for the app to finish drawing |

Rules for a good scene:

- Beat names become narration anchors. `beat type` is `beat:type` in `anchors.json`, and a retake with different waits still puts the cue on the right moment. Name beats for what the viewer sees, and close every beat you open.
- One guard per beat, from read-only window state (`expect_window`, or a `windows | jq` check): the app still has its window, the dialog opened, the window is near where the scene put it (allow 40 points). A guard that fails is an honest stop; a guard that cannot fail is noise.
- No retry of a lost input inside a take. A retried click or key shows in the footage as a double action. Abort and retake.
- Do not park the cursor where hover states show, unless that is the point of the beat.
- Never type or show anything personal in the guest: the golden has a neutral identity (Demo) on purpose, and videos are made to be shared.

## A web app in the VM

A web demo is an ordinary scene with Safari as the app: every golden has it, so a base golden (`source: null`) is enough. Use `open_app com.apple.Safari`, then `di key cmd+l`, `di type "<url>" --enter`, and guard on Safari's window. Inside the VM, `localhost` is the VM itself: a dev server on this Mac is reached at the host's address on Tart's network (usually `192.168.64.1`; read it in `scene_setup` with `guest route -n get default | awk '/gateway:/ { print $2 }'`), as `http://<that address>:<port>`, and the server must listen on that interface (for example `--host 0.0.0.0`), not only on 127.0.0.1. Show only demo data in the page; the privacy scan runs on the footage as for every take.

## Recording a take

Run the session in the background and wait for its completion notice. Tell the user first: "Please keep your hands off this computer for the next few minutes, keep the Tart window on the current Space, and do not let the display sleep." Host keystrokes and mouse motion over the Tart window go to the guest.

```
bash ${CLAUDE_SKILL_DIR}/scripts/vm/session.sh --data "<DATA>" --skill "${CLAUDE_SKILL_DIR}" --run "<RUN>"
```

Never pre-approve this command; each take asks the user. The scene is bash that runs on this Mac as the user and the approval prompt shows only the command line, so before you run it, print the whole of `<RUN>/vm/scene.sh` in your message and say what it does in one sentence. `session.sh` prints the scene's sha256 and line count first and keeps both in `session.txt` (`scene-sha256`, `scene-lines`); a scene that is not only `scene-lib.sh` functions and plain waits is a reason to stop and ask. Exit codes:

| Exit | Meaning | What to do |
|---|---|---|
| 0 | take recorded, verdict pending | judge it (next section) |
| 75 | a guard failed; the take exists and will be recorded as aborted | read the guard text in `session.txt` and the output, fix the scene or the waits, retake |
| 3 | a Screen Recording or Accessibility grant is missing; the steps are printed | give the user the steps word for word, then retake |
| 4 | the host is not ready (the blocked row is printed), or the take budget is spent | fix what the row says; at the budget, ask the user (below) |
| 5 | RULE 0 stop: a leftover lock or clone, a changed golden, or a clone that could not be deleted | stop, tell the user exactly what was named, delete nothing yourself |
| 130 | interrupted; cleanup still ran | retake |

The take folder `<RUN>/vm/takes/NN/` holds `take.mov`, `take.json`, `input.jsonl`, `beats.jsonl`, `tart-run.log` and `session.txt` (`scene-exit`, `clone-deleted`, `guard`, the golden's config hash before and after, and the scene's `scene-sha256` and `scene-lines`).

## Judging a take

1. `<PY> ${CLAUDE_SKILL_DIR}/scripts/vm_takes.py frames --run "<RUN>" --take N` writes review frames and `review/required.txt`.
2. Look at every file listed in `required.txt` with the Read tool. Nothing in the file list may be skipped.
3. Write `<RUN>/vm/takes/NN/verdict.txt` with the Write tool, after looking: `take: N of M`, `verdict: pass` or `fail`, `dialogs:` (none, or what you saw: a permission prompt, a Tips banner, an update nag), `beats:` (each beat visible), `cursor:` (`ok`, or the cursor parked on a subject), and `reasons:`.
4. `<PY> ${CLAUDE_SKILL_DIR}/scripts/vm_takes.py verdict --run "<RUN>" --take N` records it. It also records `aborted` for a guard failure, a denied recorder, or a clone that was not deleted, whatever the verdict file says.

Then the post steps in vm-post.md run on the accepted take.

## The retake ladder and the budget

- A guard trips: read the guard text and the frames, fix the wait or the layout, retake.
- The same beat fails three times: change the scene (longer waits, a different layout or window position), do not loop on the same one.
- A sync gap that fails, or a leftover clone: stop and investigate (RULE 0). Never widen the gap to make a take pass.
- The budget is three takes, counted from the ledger: every started take counts, aborted ones too. Before a fourth, tell the user how many takes were used and why, and ask. Only with their yes, write the reason to a file with the Write tool and run `<PY> ${CLAUDE_SKILL_DIR}/scripts/vm_takes.py extend --run "<RUN>" --budget N --reason-file <file>`. Never run `vm_takes.py extend` on your own judgment and never pre-approve it.
- Report the honest count in the end: `<PY> ${CLAUDE_SKILL_DIR}/scripts/vm_takes.py report --run "<RUN>"` prints "take N of M" from the ledger. Say that number.

## What this build has not verified

The session, hold and scene library are proven against stubs (a stub Tart, guest, recorder and doctor), not against a live VM. Not yet exercised on a real Mac: Tart's real timing, a macOS VM slot being released after a stop, inputs dropped in real takes, TextEdit and Finder shortcuts on macOS 27.2, the guest's notification and Tips behavior, and the guest window list under `launchctl asuser`. A user's first take is their first live run: expect to look at it carefully, and say so.
