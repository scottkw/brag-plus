---
phase: 03-voice-choice-formats-and-series
plan: 03
subsystem: voice
tags: [elevenlabs, audition, commercial-warning, cost-guard, cache, mock-server]

requires:
  - phase: 03-02
    provides: run.json schema 2 (elevenlabs block, interview.voice.model), manifest read_doc/write_doc, stages.py voice-on-disk check
  - phase: 02-first-narrated-video-mock-up-kokoro
    provides: synth.py output contract (voice/<id>.wav mono 48 kHz, durations.json), deliver.py credits
provides:
  - eleven.py (status, voices, estimate, synth, ack; Client, cache_key, synthesize_cues, commercial_status, count_chars, cost_usd), stdlib only
  - audition.py (lineup, make, play, pick) with 4 Kokoro plus up to 2 ElevenLabs voices speaking cue 1
  - deliver.py ElevenLabs gate and credit line
  - tests/mock_eleven_server.py and eight fixtures; sk_ key-shape leak pattern
  - references/voice.md rewritten around provider choice, audition and both synthesis paths
affects: [03-04, 03-05, 03-06]

actuals:
  tokens: 33900
  tasks: 3
  commits: 3
plan_head_before: e47e5c62ebfcdefae183404278efcfc4d7291194
plan_head_after: e70f6f2d7f2a3649ba129c2082694eac185908d9

tech-stack:
  added: []
  patterns:
    - "Raw HTTPS with urllib, host as one code constant, no-redirect opener so the key header cannot travel"
    - "Content-hash audio cache; --approved-chars must equal the characters that would bill before any request"
    - "Library module loaded by path (audition loads synth and eleven; eleven loads manifest) so scripts run under python -I"

key-files:
  created:
    - skills/brag-plus/scripts/eleven.py
    - skills/brag-plus/scripts/audition.py
    - tests/mock_eleven_server.py
    - tests/fixtures/eleven/subscription_free.json
    - tests/fixtures/eleven/subscription_creator.json
    - tests/fixtures/eleven/voices_page1.json
    - tests/fixtures/eleven/voices_page2.json
    - tests/fixtures/eleven/err_401.json
    - tests/fixtures/eleven/err_402.json
    - tests/fixtures/eleven/err_422.json
    - tests/fixtures/eleven/err_429_concurrent.json
    - tests/test_eleven.py
    - tests/test_audition.py
  modified:
    - skills/brag-plus/scripts/deliver.py
    - tests/test_deliver.py
    - scripts/leak-patterns.txt
    - skills/brag-plus/references/voice.md

key-decisions:
  - "Commercial status follows the plan's table exactly: any tier with status active is commercial; unknown (lookup failed, restricted key, past_due, incomplete, missing fields) is recorded as unknown and gets the same strong warning as Free"
  - "Errors are built from the HTTP status and detail.code or detail.status only (sanitized to a safe pattern); a redirect is refused so the key header never goes to another host"
  - "estimate and synth treat an unreadable plan as credits unknown and ask (exceeds true / --over-quota-ok) rather than guessing"
  - "durations.json for ElevenLabs carries provider, voice, model, speed, settings, seed and per-cue cache_key; synth --only needs a full run with the same voice, model and speed first"
  - "audition make refuses the whole command (Kokoro included) when --approved-chars does not match, and makes Kokoro samples only when it is omitted"
  - "deliver reads the provider from the audio's own record (voice/durations.json), not the interview"

patterns-established:
  - "Wallet guard: exact-count binding, cache check before billing, pool of 2, retry caps (3 for 429, 2 for 5xx), quota stop-and-ask"
  - "Key hygiene test: plant a fake key, run every command including failures, scan all output and every file name and content under the temp tree"

requirements-completed: [VOICE-02, VOICE-03, VOICE-04]

status: complete
---

# Phase 3 Plan 03: ElevenLabs Voice, Audition and Commercial Gate Summary

**ElevenLabs is now an optional second voice that only appears for a user with a key, shows a fixed commercial-use warning and the exact character count and cost before any paid call, never re-bills an unchanged line, and can be auditioned by ear (3 to 6 voices saying the video's real first line) before one is picked. Everything was built and tested against a stdlib mock server: no live ElevenLabs call was made.**

## Accomplishments
- `eleven.py` (stdlib only, runs under plain `python3`): `status` (plan, credits, warning; records the `elevenlabs` block and keeps an existing `commercial_ack`; without `--run` it records nothing), `voices` (paginated, deduplicated by `voice_id`, sorted by `(name casefolded, voice_id)`, premade only unless the plan is commercial, two same-name voices stay separate, zero usable voices exits 1), `estimate`, `synth`, `ack`.
- Wallet and key guards: `synth` refuses with no request unless `--approved-chars` equals the uncached character count (code points as sent, neighbour text never sent); integer micro-dollar cost rounded up to 0.001 (0 chars 0.000, 1 char 0.001, 600 chars 0.048); equal-to-credits proceeds, one over needs `--over-quota-ok`; pool of at most 2; 429 retried 3 times with 2/4/8 s backoff plus jitter and `Retry-After` honoured, 5xx twice, 401/402/422 fail at once with a plain message; the key is read at one site, sent only in `xi-api-key`, redacted in `repr(Client)`.
- Cache: `<DATA>/cache/elevenlabs/<sha256>.mp3` written `.part` then `os.replace`; a re-run with unchanged text, voice, model and settings makes zero requests and leaves every `voice/<id>.wav` byte-identical; one changed line bills and re-times one cue. `durations.json` carries `provider: elevenlabs` (the orchestrator note from 03-02, so `reopen.py open` and the stages voice-on-disk check see an ElevenLabs baseline correctly).
- `audition.py`: `lineup` (4 Kokoro, +2 ElevenLabs only with a key and a voices file, deterministic picks preferring male narration voices, a one-voice listing gives 5, a key without a voices file gives 4 plus a note), `make` (Kokoro through `synth.synthesize`, ElevenLabs through `synthesize_cues` so the picked voice's cue 1 is a cache hit), `play` (afplay by argument list, 30 s timeout, a player that returns in under half the sample length counts as not played, always lists every path, exit 0), `pick` (records `interview.voice` through `read_doc`/`write_doc`).
- `deliver.py`: an ElevenLabs-voiced run (per `voice/durations.json`) is refused, nothing written, unless the plan is confirmed commercial or `commercial_ack` is `non-commercial`; the acknowledged path appends "Voice: ElevenLabs (elevenlabs.io), non-commercial use" to the snippet figcaption and the delivered json credits. Kokoro runs, with or without a `run.json`, are unchanged.
- `voice.md` rewritten: provider choice (status, exit 4 means do not mention ElevenLabs, the three-choice warning flow, model naming, beta-services caveat), optional audition, both synthesis paths, then the unchanged timing, placement, captions and ducking sections.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] HTTP error responses were left open**
- **Found during:** Task 2 test run (ResourceWarning on every 4xx/5xx test)
- **Fix:** `Client.request` closes the `HTTPError` after reading its body. **Commit:** 9f132df

**2. [Rule 3 - Blocking] Scripted mock responses were consumed by the quota lookup**
- **Found during:** Task 2 (a scripted 429 meant for the text-to-speech call hit the subscription GET that `synth` makes first)
- **Fix:** the mock gained a TTS-only queue (`script_tts`); endpoint-agnostic `script` remains for the others. **Commit:** 9f132df

**3. [Rule 3 - Blocking] test_deliver's fake skill needs manifest.py**
- **Fix:** the setUp copies `manifest.py` beside `review.py`, `cues.py` and `shapes.py`. **Commit:** e70f6f2

### Notes on how the plan was followed
- **TDD:** Tasks 2 and 3 were not run red first. The implementation was written, then the tests; the tests were run, fixed and shown green (34 in `test_eleven.py`, 16 in `test_audition.py`, 5 new in `test_deliver.py`).
- `audition.py make` has no `cues.json` in its one-cue Kokoro temp folder (the plan listed one): `synth.synthesize` takes the cue list directly, so the file would be unused.
- `estimate` and `voices` exit 4 with no key, and `synth` exits 4 only when it would actually send something (a fully cached run needs no key).
- `audition.py make` must run under the data-dir venv python (Kokoro loads inside it); `lineup`, `play`, `pick` and `eleven.py` run under plain `python3`. voice.md gives each its command form.

## Calibration (RESEARCH A8)
The silence trim (`silenceremove` at -50 dB, keeping 50 ms, applied from both ends with `areverse`) was measured on the generated test mp3 (0.3 s silence, 0.6 s tone, 0.3 s silence, 1.200 s encoded): the converted wav is 0.6997 s, so about 50 ms is kept on each side. The -50 dB threshold has not been tried on real ElevenLabs output (no key).

## Unverified (owner decision OD-1: no live call was made)
- eleven_v4 beta status and whether the licence's "Beta Services" exclusion applies to it (A1)
- per-character billing, and whether text sent as context would bill (A3; no context is sent here)
- plan strings of paid tiers (the table treats any tier with status `active` as commercial) and the `status` values actually returned
- real 402 and 429 bodies (the client keys off the HTTP status; fixtures are guesses except the verified 401 probe body)
- premade voice label keys (A5): the narration preference matches any label whose key contains "use"; the listing parser requires `labels` to be an object on every voice and treats a missing one as a bad response
- the key shape (A6): the `sk_[0-9a-f]{32,}` leak pattern is an assumption
- the speed range (A7): 0.7 to 1.2 is enforced before any request
- `eleven_v4` on the `/v2/voices` and subscription endpoints with a real key, and the `user_read` permission requirement

## Known Stubs
None.

## Threat Flags
None beyond the plan's register. T-03-08 (key never in output, files, cache names or repr; planted-key scan of every command path including failures), T-03-09 (host is one code constant, redirects refused, voice ids pattern-checked and URL-quoted), T-03-10 (exact-count binding, cache, pool of 2, retry caps, quota stop-and-ask, `chars_before` and `chars_after` recorded), T-03-11 (fail-safe `commercial_status`, fixed verbatim warning, recorded acknowledgement, deliver gate and credit), T-03-12 (strict field checks), T-03-13 (`.part` then `os.replace`), T-03-14 (afplay by argument list, never by name) are implemented and tested.

## Verification
- `venv/bin/python -I -m unittest discover -s tests`: 388 tests OK.
- ruff check (E,F,W,I,B,UP,ANN), ruff format --check, mypy --strict clean; shellcheck clean; `scripts/leak-scan.sh` clean; `claude plugin validate . --strict` passes.
- Acceptance greps: host once in eleven.py, `os.environ` once, `max_workers=2` present, no `with-timestamps`, no `shell=True` in either script, 8 fixtures, no media under `tests/`, `sk_` pattern present, both licence sentences in eleven.py, 4 required functions, `commercial_ack` in deliver.py; the old "this version still voices with Kokoro" sentence is gone; voice.md has `eleven.py status`, `audition.py play` and `--approved-chars` (4 times).
- Not exercised: real `afplay` playback, a real Kokoro audition (the model is stubbed in tests), `scripts/fixture-pipeline-test.sh` (a full render; the deliver changes are covered by unit tests), a live ElevenLabs call.

## Self-Check: PASSED
- Files exist: eleven.py, audition.py, mock_eleven_server.py, 8 fixtures, test_eleven.py, test_audition.py, voice.md (rewritten), deliver.py (modified).
- Commits b34f139, 9f132df and e70f6f2 are on main.
