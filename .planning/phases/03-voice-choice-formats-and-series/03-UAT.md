---
status: complete
phase: 03-voice-choice-formats-and-series
source: [03-VERIFICATION.md]
started: 2026-11-29T22:29:48Z
updated: 2026-11-29T22:56:49Z
---

## Current Test

number: 1
name: Audition by ear
expected: |
  The four Kokoro samples in $HOME/Desktop/brag-plus-phase3-check/audition/ (Puck, Michael, George, Heart) speak the video's real first line clearly; owner can pick one by ear.
awaiting: none

## Tests

### 1. Audition by ear
expected: Four Kokoro WAVs (Puck, Michael, George, Heart) speak the real first line; owner can pick one by ear.
result: pass (owner, 2026-11-29)

### 2. Shapes look right
expected: tidy-16x9.mp4 and tidy-9x16.mp4 are each laid out for their shape (9:16 is a stacked re-layout, nothing cut at the edges); the empty lower third of the 9:16 frame is acceptable.
result: pass (owner, 2026-11-29)

### 3. Series player
expected: series-preview/ served on 127.0.0.1:8765 shows tabs, click-to-play, captions on, Up next / Next button visible and clickable (synthetic clips; Chrome only tested).
result: pass (owner, 2026-11-29)

### 4. Wiring diff
expected: wiring-plan-diff.txt shows only the hero block and media copies the owner would accept; music credit links (ende.app, creativecommons.org) in the page figcaption are acceptable.
result: pass (owner, 2026-11-29)

### 5. Accept ElevenLabs as mock-only
expected: Owner accepts shipping the ElevenLabs path verified only against fixtures and a mock server (OD-1), with live-only facts in 03-03-SUMMARY marked unverified.
result: pass (owner, 2026-11-29)

## Summary

total: 5
passed: 5
issues: 0
pending: 0
skipped: 0
blocked: 0

## Gaps
