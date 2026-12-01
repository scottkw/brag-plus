---
phase: "05"
slug: "tart-vm-recording"
status: passed
type: live-smoke-test
date: "2026-11-30"
host: "macOS 27.2.1 arm64, Tart 2.41.1, image macos-golden-gate-vanilla:27.2 (cached)"
audit_acknowledged:
  milestone: v1.1
  at: 2026-11-30
  gap_snapshot: "passed::scenarios=0"
---

# Phase 05 — Live smoke test (UAT)

Owner decision OD-1: VM mode is built and verified with stubs, then proven by ONE owner-present live smoke test.
The owner was at the Mac for the identity, grant and hands-off steps. Owner's VMs were never touched.
Run folder: a scratch project with a base golden (`source: null`, TextEdit), so nothing was downloaded.

## Checklist (from 05-VERIFICATION.md human_verification)

| # | Check | Result | Evidence |
|---|-------|--------|----------|
| 1 | doctor on the real host | pass | blocking=0; tart 2.41.1 JSON field names parsed; display awake; 0 VMs running |
| 2 | signing identity, recorder, driver | pass | DR names `dev.bragplus.RecordWindow` + certificate leaf; keychain search list unchanged before/after (WR-09 live) |
| 3 | host Screen Recording grant | pass | request denied → owner switched RecordWindow on → request exit 0; due date 2026-12-30 shown. Grant survived a recorder rebuild (stable identity) |
| 4 | golden build to exit 10, guest grant | pass after fixes | build reached the human stop; owner switched on sshd-keygen-wrapper; grants-verify passed; desktop-clicks done by snapshot+click; `golden.sh … is done` |
| 5 | clone → one take → record | pass after fixes | take 2: scene-exit=0, both beats, window placed at (160,90), typed line, ⌘S, saved as demo-notes; 16.7 s, 3200x1856 h264, 0 blank frames |
| 6 | file and cleanup | pass | take.mov plays; take.json status ok, scale 2.5; input.jsonl has the ⌘S key_down; clone-deleted=yes; golden sha identical before/after; no run clone, no lock left |
| 7 | post-processing a real take | not run | owner chose to stop after 6. Covered by test_vm_compose real-render tests; take 2 ledger status is `fail` because the orchestrator's verdict file said `dialogs: none (…)` (the gate accepts only `none`) |
| 8 | which commands asked | partial | run from the orchestrator's shell, not through SKILL.md allowed-tools, so middle-wildcard matching is still only proven by the routing test |
| 9 | judgment calls | accepted | grants are the user's; guest shows only the Demo identity; VM mode is described as partly manual |

## Bugs found live and fixed (stubs could not show them)

| Commit | Bug | Effect if shipped |
|--------|-----|-------------------|
| 2291edf | `ssh-keyscan` prints a `# host:22 SSH-2.0-…` comment first on macOS 27; line 1 was pinned as the host key | golden never got past `up` ("no GUI session") |
| 14aa0a3 | wallpaper set ~1 s after login did not read back | golden stopped at desktop-scripted |
| 72ed57a | recorder reported the host pointPixelScale (2), not image px per guest point (3200/1280 = 2.5) | footage cropped to the left 80 %, cursor/zoom overlays misplaced, Claude's snapshot clicks miss; vm_takes now refuses a scale that does not reach the window width |
| 72ed57a | macOS 27 moved the guest switch to Privacy & Security → Device Control and Data Access | wrong instructions |
| b27a316 | `lsappinfo info -only name` prints `"TextEdit" ASN:…` on macOS 27 | `open_app` never saw any app's window; every scene failed in setup |
| b27a316 | TextEdit opens an Untitled document on macOS 27; the exemplar sent ⌘N anyway | second window, guard failure |

## Follow-ups (non-blocking)

- Guest auto-capitalised typed text (`brag-plus` → `Brag-plus`). The golden should switch off automatic capitalisation, spelling correction and smart quotes/dashes.
- Middle-wildcard allowed-tools rules are still unproven against the live permission prompt.
- The smoke golden `brag-plus-golden-smoke-27` is kept (APFS clone of the cached image); remove with `golden.sh remove --name brag-plus-golden-smoke-27`.

## Sign-off

Owner chose "Stop here" after steps 1–6 passed live (2026-11-30).
