# Deferred items (found during 05-08, out of its scope)

## encode.py duration gate vs loudnorm padding (pre-existing, Phase 2 code)

- **Where:** `skills/brag-plus/scripts/encode.py` (the final `abs(duration - expect_duration) > 1 / FPS` check) with the `loudnorm` audio filter in the encode command.
- **What happens:** ffmpeg 9.1's `loudnorm` pads the audio to the next 100 ms boundary. For a master whose length is not within one frame (1/30 s) below a 100 ms multiple, the encoded file's audio is longer than the video and the gate fails with `duration 15.900 s, expected 15.833 s`. Measured on a kept harness master: video 475 frames (15.8333 s), audio 15.8333 s before the filter, 15.9000 s after `loudnorm=I=-16:TP=-3:LRA=11` then AAC, 15.8333 s without it.
- **Why it showed up now:** `scripts/vm-pipeline-test.sh --session` builds the take from the stub session's real clock, so the footage (and so `video_end`) varies by a few frames between runs. A length that is one frame past a multiple of 0.1 s (here 475 frames) fails; footage of 401 and 402 frames passed on re-runs (05-07 saw 402); 400 frames failed twice in a row. The fixture, shots and offline VM harnesses (fixed lengths) pass.
- **Not caused by 05-08** (this plan changes docs, metadata and one test file; `git diff 7c7ff77 -- skills/brag-plus/scripts scripts` is empty). Not fixed here because it is in shared Phase 2 code outside this plan's files.
- **Suggested fix for a later plan:** trim the encoded audio to the video's duration (an `atrim`/`-t` of the master duration after `loudnorm`), with a unit test in `tests/test_encode.py` for a length one frame past a 100 ms multiple; or make the harness's take length deterministic.
- **User impact:** a real run whose `video_end` lands on such a length would be expected to fail the encode gate with the numbers printed (an honest stop, not a bad delivery); not reproduced outside the harness.
  status: acknowledged
