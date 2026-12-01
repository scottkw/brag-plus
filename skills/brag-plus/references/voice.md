# Voice and timing (stage 5)

The voice is the clock: the storyboard times are targets, and the real cue windows come from the measured audio. Run these in order with the absolute `<DATA>`, `<RUN>` and `${CLAUDE_SKILL_DIR}` values from SKILL.md's "Resolved paths for this run". Every script exits 0 on success, 1 on a failure it explains, 2 on a bad argument (paths must be absolute) and 3 on a missing input. `eleven.py` and `audition.py` also exit 4 when no ElevenLabs key is set.

Kokoro is the default voice: it runs offline from the data dir with no key and no cost. ElevenLabs is an optional second voice that exists only for a user who already has a key.

## 1. Choose the provider

`python3 -I ${CLAUDE_SKILL_DIR}/scripts/eleven.py status --run "<RUN>"`

- Exit 4 and the line "ElevenLabs is not configured." means there is no key (unset or blank). Use Kokoro and say nothing about ElevenLabs: do not offer it, do not mention it, and skip every ElevenLabs step below.
- Otherwise it prints JSON with `tier`, `status`, `commercial` (`commercial`, `not_commercial` or `unknown`), `credits_left` and `warning`, and records the plan in `run.json`. Tell the user their plan and credits in plain words.
- When `warning` is not empty, show it verbatim and softened by nothing: a website hero video is commercial use, and the Free plan, trial and grant tiers (and any plan we could not confirm) are not licensed for it. Offer exactly three choices: switch to Kokoro (the default), continue for non-commercial use, or cancel. On "continue", run `python3 -I ${CLAUDE_SKILL_DIR}/scripts/eleven.py ack --run "<RUN>" --non-commercial`; the delivered snippet will then credit ElevenLabs. Delivery refuses an ElevenLabs voice whose plan is not confirmed commercial and not acknowledged.
- Name the model: `eleven_v4` by default, `eleven_multilingual_v2` if the user prefers the older stable model or `eleven_v4` is refused for their account (the script never switches model by itself; the cost you showed names the model that bills). ElevenLabs licence terms exclude beta services, so tell the user to check their plan before publishing.

`eleven.py status`, `voices` and `estimate` and `audition.py lineup`, `play` and `pick` are pre-approved in SKILL.md. `eleven.py synth` and `ack` and `audition.py make` are deliberately not, because they can spend money or record a licence acknowledgement: Claude Code asks once more for each, after the user's own yes in the conversation.

Kokoro stays the default even when a key exists. The choice is recorded as `interview.voice` in `run.json` (`provider`, `voice`, `speed`, `model`).

## 2. Audition by ear (optional)

A user who says "go" with the defaults skips this. Otherwise, with ElevenLabs available, list the voices first:

`python3 -I ${CLAUDE_SKILL_DIR}/scripts/eleven.py voices --run "<RUN>"`

Then build the lineup, which is the video's real first line (cue 1 exactly as written) spoken by 4 Kokoro voices and up to 2 ElevenLabs premade voices:

`<DATA>/venv/bin/python -I ${CLAUDE_SKILL_DIR}/scripts/audition.py lineup --data "<DATA>" --run "<RUN>"`

It prints the numbered list. When ElevenLabs voices are in it, it also prints their character count and cost: show both and ask before spending anything. Then make the samples:

`<DATA>/venv/bin/python -I ${CLAUDE_SKILL_DIR}/scripts/audition.py make --data "<DATA>" --run "<RUN>" --approved-chars <n>`

`<n>` is exactly the character count the lineup printed. Without the user's yes, leave `--approved-chars` off: only the Kokoro samples are made. A different number is refused and nothing is made. Exit 3 naming the setup stage means the Kokoro model is missing (`references/setup.md`).

Say the numbered order in chat before playing, because Bash output is not shown while it runs. Then:

`<DATA>/venv/bin/python -I ${CLAUDE_SKILL_DIR}/scripts/audition.py play --run "<RUN>"`

It plays each sample aloud with `afplay`, in order. A sample it prints as "could not play aloud" is one to replay yourself, using `afplay` and the listed path; every sample's path is listed at the end either way. Ask which voice in plain text ("reply with a number, or say replay N") or with AskUserQuestion offering the top four and Other. Record the answer:

`<DATA>/venv/bin/python -I ${CLAUDE_SKILL_DIR}/scripts/audition.py pick --run "<RUN>" --n <k>`

A picked ElevenLabs voice makes cue 1 a cache hit in the synthesis step, so the audition is not paid for twice.

## 3. Synthesis

Read the run's recorded choice with `manifest.py show --run "<RUN>"`: `interview.voice.provider`, `.voice`, `.speed` and `.model`.

**Kokoro** (by default `am_puck` at `0.95`). Whatever the voice, the script speeds every cue up by 1.07 and resamples to 48 kHz mono, so the numbers in `durations.json` are the real lengths.

`<DATA>/venv/bin/python -I ${CLAUDE_SKILL_DIR}/scripts/synth.py --data "<DATA>" --run "<RUN>" --voice <voice> --speed <speed>`

It checks the sha256 of both Kokoro files before loading anything. Exit 3 with a message naming the setup stage means a model file is missing or does not match: run the setup stage (`references/setup.md`), never copy a file in by hand. It writes `voice/<id>.wav`, `voice/durations.json` (each cue's duration after the speed-up and its sha256) and `voice/phonemes.txt`. Cues are made one at a time, so expect about 5 to 15 s per cue.

**ElevenLabs.** First the estimate:

`python3 -I ${CLAUDE_SKILL_DIR}/scripts/eleven.py estimate --data "<DATA>" --run "<RUN>"`

Show the user `characters` (only cues not already made are billed), `cost_usd` (with the `price_note`: a dated list price, their plan may bill differently) and `credits_left`. When `exceeds` is true, stop and ask: the run needs more characters than the plan has left. Then, with the user's yes:

`python3 -I ${CLAUDE_SKILL_DIR}/scripts/eleven.py synth --data "<DATA>" --run "<RUN>" --approved-chars <characters>`

`--approved-chars` must equal `characters` from the estimate or the script refuses without sending anything. Add `--over-quota-ok` only after the user has said yes to going over their credits. A second run with unchanged lines, voice, model and speed sends nothing and changes no file; one changed line bills and re-times that one cue (`--only <id>` limits it to named cues). It writes `voice/<id>.wav` and `voice/durations.json` in the same shape as Kokoro, with `provider` set. A failure prints a plain message (401 the key was rejected, 402 the voice or model needs a paid plan, 422 the request was rejected, 429 retried up to three times; a server error on a paid request is not retried, so stop and ask the user before running it again); never retry by hand in a loop, because every request can spend credits. ElevenLabs writes no `phonemes.txt`, so the mispronunciation pass in section 5 relies on check-words alone.

## 4. Word timings

One call per cue for both providers, each into its own folder `voice/words/<id>/`, never the whole track (gotcha 9). The script always passes the flag that stops HyperFrames from installing its own speech runtime, so nothing is installed behind the user's back; the first call takes about 20 s while the model warms up.

`<DATA>/venv/bin/python -I ${CLAUDE_SKILL_DIR}/scripts/timing.py transcribe --data "<DATA>" --skill "${CLAUDE_SKILL_DIR}" --run "<RUN>"`

Then compare what was heard with what was written:

`<DATA>/venv/bin/python -I ${CLAUDE_SKILL_DIR}/scripts/timing.py check-words --run "<RUN>"`

It writes `voice/word-check.json` and prints each cue where more than about 30 percent of the words differ. The check is advice only (it always exits 0); a flagged cue is one to listen to, because the transcriber can be wrong too.

## 5. Mispronunciation pass (gotchas 10 and 11)

For Kokoro, read `voice/phonemes.txt` once; for both providers read `voice/word-check.json`. For every flagged or odd-sounding cue, play the WAV if you can, or (Kokoro) read its phonemes for the suspect word. Fix it by rewording the storyboard line, never by respelling the word. Then run `cues.py` again and redo that cue alone:

`<DATA>/venv/bin/python -I ${CLAUDE_SKILL_DIR}/scripts/synth.py --data "<DATA>" --run "<RUN>" --voice <voice> --speed <speed> --only <id>`

`<DATA>/venv/bin/python -I ${CLAUDE_SKILL_DIR}/scripts/timing.py transcribe --data "<DATA>" --skill "${CLAUDE_SKILL_DIR}" --run "<RUN>" --only <id>`

For ElevenLabs the first command is the `eleven.py estimate` then `eleven.py synth` pair from section 3, which bills only the changed cue. Use the same voice and speed as the full run (the scripts refuse otherwise). Never regenerate unchanged cues: their WAVs are reused byte for byte, and `durations.json` records each sha256 so you can prove it (gotcha 12). Check with `shasum -a 256 "<RUN>/voice/"*.wav` before and after if in doubt, then repeat check-words (section 4) and sections 6 to 8 for the changed cue.

## 6. Placement

`<DATA>/venv/bin/python -I ${CLAUDE_SKILL_DIR}/scripts/timing.py place --run "<RUN>" --intro 2.5 --length <length>`

`<length>` is the target length in seconds: `interview.length_s` in `run.json`. Rules, in two lines: cue 1 starts 0.15 s after the 2.5 s intro and each later cue at its storyboard start plus 0.3 s, or 0.25 s after the previous cue ends if that is later. Each scene starts 0.3 s before its cue and runs to the next scene's start; the video ends 2.0 s after the last cue.

Tell the user the drift in plain words from `timing.json`: how many seconds the video end is from the requested length, and every scene whose cue started later than its storyboard start or ran past its storyboard end (`drift.per_scene`, the `overrun` field). Never retime silently. When a cue does not fit, adjust in gotcha 13's order: the cue's anchor offset in the composition, then a hold on the last frame, then the scene itself; never the footage speed or the audio.

## 7. Captions

`<DATA>/venv/bin/python -I ${CLAUDE_SKILL_DIR}/scripts/timing.py vtt --run "<RUN>"`

Writes `captions.vtt`: one cue per narration line, the storyboard text verbatim (never the transcript), at most two lines of 42 characters, ending 0.2 s after the voice or at the next cue. A cue that cannot wrap exits 1 naming it: split that line in the storyboard into two cues, run `cues.py` again, and redo sections 3 to 8 in full, because the cue ids are renumbered.

## 8. Ducking

Take the bed and duck levels from the chosen tone's Music + SFX line in `references/tones.md`:

| Tone | Bed | Duck |
|------|-----|------|
| default | 0.30 | 0.10 |
| polished | 0.22 | 0.08 |
| yc-parody | 0.20 | 0.08 |
| chaotic | 0.38 | 0.14 |
| deadpan | 0.12 | 0.05, or no music |
| cinematic | 0.30 | 0.10 |
| app-store | 0.28 | 0.10 |
| freeform | use the default row unless `plan.md` says otherwise | |

`<DATA>/venv/bin/python -I ${CLAUDE_SKILL_DIR}/scripts/timing.py lanes --run "<RUN>" --bed <bed> --duck <duck>`

Writes `bed-lane.json`. The lane ducks over the 0.25 s before every cue and stays ducked through it, recovers only across a gap longer than 1.0 s, never recovers after the last cue (gotcha 15), and fades to silence over the last 1.5 s (gotcha 16). A deadpan video with no music skips this step and passes `--no-music` to compose (`scaffold.py`) and deliver.

## 9. What compose reads next

`timing.json` holds the cue starts, the scene windows and the absolute word times; compose anchors each visual to the word times of its cue. Whisper word ends run late, so they place visuals but never set a caption end. `bed-lane.json`, `captions.vtt` and `voice/durations.json` are read by the scaffold and deliver steps as they are, whichever provider made the voice.
