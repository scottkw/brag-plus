# API Coverage — ElevenLabs

> Full coverage by default. Opt-outs are explicit, reasoned decisions.

Scope: the ElevenLabs HTTP API as used by brag-plus Phase 3 (plan 03-03, `skills/brag-plus/scripts/eleven.py`). It is called over raw HTTPS with the standard library, with no SDK (CONTEXT decision DA-1). The owner has no API key (owner decision OD-1). Every integrated capability is built and tested only against fixtures and a local stdlib mock server, and the live-only facts are recorded as unverified in 03-03-SUMMARY.

| capability | decision | reason |
|---|---|---|
| text_to_speech.convert (POST /v1/text-to-speech/{id}) | INTEGRATE | |
| voices.search (GET /v2/voices, premade, paginated) | INTEGRATE | |
| user.subscription.get (GET /v1/user/subscription) | INTEGRATE | |
| text_to_speech.convert_with_timestamps | OPT-OUT | explicitly out of scope: locked decision DA-2 makes per-cue Whisper the only timing path |
| text_to_speech.stream | OPT-OUT | not needed: narration is rendered offline in batch, so nothing plays in real time |
| text_to_speech websocket (stream-input) | OPT-OUT | not needed: batch synthesis per cue, no incremental text |
| models.list (GET /v1/models) | OPT-OUT | not needed yet: two pinned model ids, and an unavailable model fails with a plain 4xx message; the field values (including any beta flag) cannot be checked without a key (OD-1) |
| voices.get (GET /v1/voices/{voice_id}) | OPT-OUT | not needed: the search listing already returns voice_id, name, category and labels |
| voices.settings (get and edit) | OPT-OUT | not needed: settings are sent per request, and editing them would change the user's account state |
| voice library (shared voices search, add shared voice) | OPT-OUT | not needed: Free-plan keys cannot use library voices through the API; premade only (DA-1) |
| voice cloning (instant and professional) | OPT-OUT | explicitly out of scope: REQUIREMENTS Out of Scope "Voice cloning" (consent and legal risk) |
| voice design / text-to-voice | OPT-OUT | explicitly out of scope: not requested; providers are limited to Kokoro and ElevenLabs premade or user-owned voices |
| voice previews (preview_url mp3) | OPT-OUT | not needed: the audition must use the run's real first line through the production path (CONTEXT CD-2, RESEARCH Pitfall 3) |
| speech-to-speech | OPT-OUT | explicitly out of scope: not requested |
| speech-to-text (Scribe) | OPT-OUT | explicitly out of scope: word timing uses local Whisper (DA-2) |
| sound effects generation | OPT-OUT | explicitly out of scope: sound effects come only from the bundled CC0 set (PKG-05) |
| music generation | OPT-OUT | explicitly out of scope: music comes only from the bundled CC BY set (PKG-05) |
| dubbing | OPT-OUT | explicitly out of scope: not requested |
| audio isolation | OPT-OUT | explicitly out of scope: not requested |
| history (list, get, download, delete generated items) | OPT-OUT | not needed: the local content-hash cache is the record, and deleting history would change the user's account state |
| pronunciation dictionaries | OPT-OUT | not needed yet: mispronunciations are fixed by rewording the line (gotcha 10) |
| user.get (GET /v1/user) | OPT-OUT | not needed: the subscription endpoint carries tier, status and character counts |
| usage / character stats | OPT-OUT | not needed: chars_before and chars_after come from two subscription reads |
| conversational AI / agents | OPT-OUT | explicitly out of scope: not requested |
| workspace and admin APIs | OPT-OUT | explicitly out of scope: not requested |
