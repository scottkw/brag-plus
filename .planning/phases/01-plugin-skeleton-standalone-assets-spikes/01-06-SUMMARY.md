---
phase: 01-plugin-skeleton-standalone-assets-spikes
plan: 06
subsystem: infra
tags: [tart, linux-guest, xorg, xdotool, spike, vm-safety]
requires:
  - phase: 01-plugin-skeleton-standalone-assets-spikes
    provides: SPIKE-VERDICTS.md with the S1 section (plan 01-02)
provides:
  - Allowlist wrapper for Tart calls (reference for the Phase 5 VM safety layer)
  - S2 Linux GUI guest verdict (experimental) with rubric and evidence
affects: [phase-5-vm-recording, 01-07-spike-summary]
tech-stack:
  added: []
  patterns: [namespaced allowlist wrapper for shared-host VM calls]
key-files:
  created: [.planning/research/spikes/tartw.sh]
  modified: [.planning/research/SPIKE-VERDICTS.md]
key-decisions:
  - "S2 verdict is experimental: guest, X and scripted input all work, but no take could be recorded because the reused recorder reported Screen Recording denied"
  - "No new Screen Recording grant was requested; the stale grant is recorded as a finding"
requirements-completed: [PKG-05]
status: complete
duration: 13 min of the 90-minute box
completed: 2026-11-29
actuals:
  tokens: 6000
  tasks: 2
  commits: 2
plan_head_before: aa14be1ae0e65a6dc90bbe6a7bcd5e87144b4487
plan_head_after: 374c316c7378dd845be37884c2f9048324b56ec4
---

# Phase 1 Plan 06: Linux GUI guest feasibility spike Summary

**Ubuntu 24.04 guest on Tart 2.41.1 boots beside two running macOS VMs, starts Xorg over SSH and lands 3 of 3 xdotool beats, but no 20 s take was recorded (host recorder grant denied), so the S2 verdict is experimental.**

`commits` and `plan_head_after` are measured at the last task commit; the SUMMARY commit follows it.

## Performance

- Time spent: about 13 minutes of the 90-minute box (the 3 GB image pull took 1 m 35 s).
- Tasks: 2 of 2. Files: 1 created, 1 modified.

## Accomplishments

- `tartw.sh` allowlist wrapper: VM name regex `^brag-plus-spike-[a-z0-9-]+$`, refuses `prune`, `--vnc*`, `--no-graphics`, `--stacked`, sets `TART_NO_AUTO_PRUNE=1`, checks every positional of `delete` (Tart's delete takes several names), allows deleting only the spike image's OCI entry. shellcheck clean; refusal probes (non-spike name, prune, mixed-name delete, `--vnc`, `--no-graphics`, non-spike clone target, stop of another VM) all exit 2.
- Real attempt run: clone, set, run, SSH, apt install of the X stack, X over SSH on vt1 (no manual console step), `/dev/dri` and `virtio_gpu` present on the stock kernel (no kernel fix needed), xdotool driver with three beats verified inside the guest.
- S2 section appended to SPIKE-VERDICTS.md (S1 unchanged) with the rubric, evidence, Phase 5 implications and the verdict line naming Tart 2.41.1.

## Task Commits

1. Task 1: wrapper and guest bring-up. `322df44` (only `tartw.sh` is committed; the guest work is recorded in S2)
2. Task 2: record attempt, review, cleanup, S2 verdict. `374c316` (only SPIKE-VERDICTS.md)

## Verdict

**experimental.** Rubric criteria met: X starts on the virtio display, 3 of 3 beats land, no manual console steps, no capacity block. Criteria not met or not shown: no 20 s take recorded (the owner's prebuilt recorder reported `denied` on both launches, before any window check; its cached access record says ok, so the grant is stale for this launch context), and the Tart window measured 1600 x 928 pt for a `1280x720px` display, so the recorder's width match needs per-host tuning. The cursor and repeat-from-clean-clone checks were not exercised.

## VM safety record

- `tart list` before: 9 entries (5 local, 4 OCI); running: two macOS VMs (not named here beyond the owner's test VMs).
- `tart list` after: 9 entries; `diff` of the before and after name lists is empty ("NAMES_EQUAL"); both previously running VMs still running; no brag-plus-spike VM remains.
- Image digest: `sha256:acb335175e2af99d50a57d57d18e1369a90edff3e7e6badb097b5e84cfe3acd8` (tag `ghcr.io/cirruslabs/ubuntu:24.04`). Both OCI cache entries (tag and digest) were absent before and are gone after (deleting the tag removed the digest alias too; the second delete reported "does not exist").
- Scratch directory (snapshots, recorder reports, listings, known_hosts) deleted; no media or log files in the repo.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing critical functionality] Wrapper rejects extra names and `--stacked`**
- **Found during:** Task 1
- **Issue:** The RESEARCH sample checked only the first name, but `tart delete` accepts several names, so `delete brag-plus-spike-x other-vm` would have passed. The sample also did not refuse `--stacked` (refused in the reference helper).
- **Fix:** `delete` checks every positional; `--stacked` added to the refused flags.
- **Files modified:** `.planning/research/spikes/tartw.sh`
- **Commit:** `322df44`

**2. [Recorder step blocked, not a code deviation] No take recorded**
- **Found during:** Task 2
- **Issue:** The recorder returned `denied` (Screen Recording not granted). Per the safety rules no new grant was triggered and no workaround was attempted.
- **Fix:** Substituted guest-side `xwd` snapshots to check that the beats landed; recorded the missing take and the stale grant as findings and set the verdict to experimental.
- **Files modified:** `.planning/research/SPIKE-VERDICTS.md`

**3. [Minor] Beat (c) uses typed keystrokes** (Openbox has no default launcher binding), and `x11-apps` was added in the guest for `xwd`. Both are inside the throwaway VM.

## Known Stubs

None.

## Threat Flags

None. The guest used the image's default throwaway credentials, the host key stayed in a scratch file, and no host install was made.

## Issues Encountered

- A background SSH session from the driver run stayed attached to the guest's backgrounded xterms and was still listed by `pgrep` after the VM was deleted. The kill was denied by the permission classifier, so it was left to time out. It holds no VM and no files.

## Self-Check: PASSED

- `tartw.sh` found; `322df44` and `374c316` are ancestors of HEAD; S1 and S2 headings and the verdict line present; `/Users/` count in SPIKE-VERDICTS.md is 0; `tart list --quiet` shows no brag-plus-spike VM.
