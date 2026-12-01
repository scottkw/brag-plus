# Spike Verdicts — brag-plus

This file records the Phase 1 feasibility spikes. Later phases read it: S1 sets the Phase 2 composition engine pin, S2 decides whether the Phase 5 Linux target ships as experimental, and S3 sets the music credit wording. Each spike section ends with a `**Verdict:**` line. The summary table below gives each verdict and the later phase that reads it.

| Spike | Verdict | Read by |
|-------|---------|---------|
| S1 | pass — pin hyperframes@0.9.104 | Phase 2 composition engine pin |
| S2 | experimental — everything up to X and scripted input worked, but no 20 s take could be recorded (host recorder grant `denied`) and the window needs per-host geometry tuning (Tart 2.41.1) | Phase 5 Linux target (VM-04) |
| S3 | CC BY 4.0 — attribution required in every brag-plus credit, with an edited-use statement in every video credit | Phase 2 embed snippet music credit (DELIV-04) and CREDITS.md |

## S1 — HyperFrames 0.9.104 vs the 0.7.5 Reference A landscape composition

**Date:** 2026-11-28

**Environment:** hyperframes 0.9.104 (exact pin, installed with `--ignore-scripts`; its `scripts` block has no preinstall, install or postinstall entry), node v24.22.1, pnpm 12.6.0, ffmpeg 9.1, macOS 27.2.1 arm64. The render used HyperFrames' managed chrome-headless-shell (mac_arm-158.0.8127.88), screenshot capture mode, hardware GPU auto-selected. Telemetry and update checks were off on every call (`HYPERFRAMES_NO_TELEMETRY=1`, `HYPERFRAMES_NO_UPDATE_CHECK=1`).

**Method:** The Reference A landscape composition (owner's private reference repo) was copied to a scratch directory outside this repo, its `renders/` folder removed, its `package.json` replaced by a minimal private ES module manifest, and hyperframes@0.9.104 added there. Commands, in order: `check --json`, `render --fps 30 --quality delivery -o <scratch>/new.mp4`, `diff <reference 0.7.5 render> <new render> --json --out <scratch>`, `snapshot --at 1.5,12,24,40 --against <reference render> --json -o <scratch>`, `audio <file> --only loudness,silence --json` on both renders, and `ffmpeg -af ebur128=peak=true` on both. The reference render is the newest 0.7.5 output (rendered 2026-07-10). The scratch directory was deleted after this file was written.

### Results

| Check | Result |
|-------|--------|
| `check --json` | `ok: true`. Lint 0 errors / 13 warnings (`nested_structure_needs_subcomposition` x6, `overlapping_gsap_tweens` x4, `audio_volume_tween_overrides_gain` x1, `composition_file_too_large` x1, `timeline_track_too_dense` x1). Runtime 0 errors / 4 warnings (`clip_media_fit` x4). Layout 0 errors / 2 info. Contrast 54 of 54 passed. Craft 0 errors / 7 warnings (`line_unread` x3, `dead_stretch` x2, `first_frame_empty` x1, `text_below_floor` x1). Audio 0. Wall time 11 s. Composition duration 46.453 s. |
| `render --fps 30 --quality delivery` | Exit 0. 4.86 MB (4,859,840 bytes), 46.5 s, rendered in 1 m 35.7 s (compile 1.4 s, capture 42.6 s, encode 43.5 s, audio 30.1 s). ffprobe: h264 1920x1080 30 fps video plus AAC audio, both streams 46.467 s. |
| `diff` vs 0.7.5 render | `pass: true`. SSIM mean 0.9982, p05 0.9975, min 0.9969, cell_p05 0.9881 (thresholds 0.92 / 0.85 / 0.75). 1394 frames compared. Duration 46.467 s vs 46.467 s, pass. Cuts: none missing, none extra. Missing-content share 0. Sound offset -20 ms, match 0.82, pass. |
| Loudness, 0.7.5 reference render | -18.8 LUFS integrated, short-term max -16.7 LUFS, true peak -3.7 dBTP, LRA 4.0 LU. |
| Loudness, 0.9.104 render | -16.0 LUFS integrated, short-term max -14.1 LUFS, true peak -1.0 dBTP, LRA 3.8 LU. |

The two ffmpeg `ebur128` readings and the `hyperframes audio` readings agree to the displayed precision on both files.

### Visual check notes

The contact sheet of the new render at 1.5 s, 12 s, 24 s, 40 s and 46.2 s was read by eye next to the reference frames. 1.5 s: a dark title card with a wordmark and a one-line tagline over a soft blue glow. 12 s: a headline above a share dialog mock-up with three option tabs and a caption line below. 24 s: a headline above two side-by-side cards (a read-only card and a full-access card) with a caption line. 40 s: the wordmark with a short product-surface line. 46.2 s: the end card with the wordmark, an install command and a site address. Text was present and legible at every timestamp, and layout matched the reference. One on-screen label contains a real hostname; it is not reproduced here.

### Loudness note

The new render is 2.8 LU louder than the 0.7.5 render (-16.0 vs -18.8 LUFS integrated) and its true peak is 2.7 dB higher (-1.0 vs -3.7 dBTP). Windowed readings over the same time ranges show the shift is spread across the whole film rather than confined to one scene:

| Window | 0.7.5 render | 0.9.104 render | Shift |
|--------|--------------|----------------|-------|
| 0-3 s | -27.1 LUFS | -25.4 LUFS | +1.7 LU |
| 3-6 s | -17.9 LUFS | -14.9 LUFS | +3.0 LU |
| 20-24 s | -17.3 LUFS | -14.8 LUFS | +2.5 LU |
| 44-46 s | -22.5 LUFS | -19.6 LUFS | +2.9 LU |

**Cause: unknown.** Two candidates were looked at inside the 15-minute box and neither was confirmed:

1. The check finding `audio_volume_tween_overrides_gain` says that on 0.9.104 a GSAP `volume` tween value replaces a clip's `data-volume` gain instead of scaling it. In this composition the music bed has `data-volume="0.30"` and its tweens use the same 0.30 as the bed level, so the two readings differ only if the 0.7.5 engine scaled one by the other. This would affect the music bed only, but the shift also appears in windows that are mostly narration.
2. The integrated value landing on exactly -16.0 LUFS and the true peak on exactly -1.0 dBTP looks like a normalization or limiter step in the 0.9.104 render path. A string search of the installed package found no `loudnorm` in its code (only in bundled documentation); the search was not exhaustive.

Neither the 0.7.5 engine nor a second render with the tween changed was run, so neither candidate is confirmed. Phase 2 must measure the final MP4 itself and assume neither level (Pitfall 5).

### Caveats

- One composition, one render quality (`delivery`), one machine with hardware-GPU capture. A software-GPU or Linux render was not run here.
- The 13 lint warnings are advisory. The composition predates the 0.9 sub-composition guidance, and `check` still reports `ok: true`.
- The comparison reference is a 0.7.5 render made at an older quality setting (`--quality high`), so a small part of the pixel difference may come from the quality profile rather than the engine. SSIM stays above 0.996 on every frame, so this does not change the verdict.
- The loudness cause is open (see above).

### Phase 2 implications

- Compose and render with the exact pin hyperframes@0.9.104. Install it with `--ignore-scripts`, with telemetry and update checks disabled.
- Treat `check --json` as the single gate and always inspect `.ok`; do not rely on the exit code alone.
- Name the render quality explicitly on every render (`--quality delivery` was the one verified here).
- Measure the final MP4's integrated loudness and true peak. Do not assume the 0.7.5 level and do not double-normalize on top of an unknown 0.9.104 stage when targeting -16 LUFS (DELIV-02).
- Keep volume tweens and `data-volume` consistent on any audio clip: write absolute gains, per the `audio_volume_tween_overrides_gain` fix hint.

**Verdict:** pass — pin hyperframes@0.9.104

## S2 — Linux GUI guest on Tart

**Date:** 2026-11-29

**Host:** macOS 27.2.1 arm64, Tart 2.41.1 (not upgraded), 24 GiB RAM with almost no free pages at the start, 153 GiB free disk, two other macOS VMs already running (so both Apple macOS-VM slots were in use).

**Image:** `ghcr.io/cirruslabs/ubuntu:24.04`, digest `sha256:acb335175e2af99d50a57d57d18e1369a90edff3e7e6badb097b5e84cfe3acd8` (20 GB disk, guest kernel 7.0.0-44-generic, 2 CPU, 4096 MB, display 1280x720px).

**Time spent:** about 13 minutes of the 90-minute box (the 3 GB pull took 1 m 35 s).

**Method:** Every state-changing tart call went through `.planning/research/spikes/tartw.sh` (name allowlist `^brag-plus-spike-[a-z0-9-]+$`, refuses `prune`, `--vnc*`, `--no-graphics`, `--stacked`, sets `TART_NO_AUTO_PRUNE=1`; refusal of a non-spike name, `prune`, a mixed-name delete, `--vnc`, `--no-graphics` and a non-spike clone target was probed first, all exit 2). The guest was reached over SSH with the image's default throwaway credentials (host key kept in a scratch file). Steps: clone, `tart set` (display in pixels, `--no-display-refit`), `tart run --no-audio` in the background, SSH, `apt-get install xorg openbox xdotool xterm x11-utils`, X started over SSH with `xinit openbox-session -- :0 vt1 -ac`, a 20 s `xdotool` driver in three beats against an xterm, and an attempt to record the Tart window with the owner's prebuilt ScreenCaptureKit recorder, reused in place and never copied or rebuilt.

### Outcomes per step

| Step | Result |
|------|--------|
| Preflight | Disk 153 GiB free (floor 60 GiB), before listing saved: 9 entries (5 local, 4 OCI), 2 running |
| Clone, set, run | Started first time with both other VMs running; no capacity error |
| Guest address and SSH | Address found immediately, SSH worked with default credentials |
| Kernel GPU | `/dev/dri` (card0, renderD128) present and `virtio_gpu` loaded on the stock kernel; no `linux-modules-extra` fix was needed |
| Desktop stack | Packages from the Ubuntu archive installed cleanly; the plain image has no desktop |
| Start X | `xinit` over SSH started Xorg on vt1 with no console login and no manual console step; `xdpyinfo` reported `1280x720 pixels` |
| xdotool beats | 3 of 3 landed (see Evidence) |
| Recording | **Blocked**: the recorder exited with status `denied` ("Screen Recording is not granted to RecordWindow") on both attempts, before any window check |
| Cleanup | Spike VM and both OCI cache entries deleted; before and after name sets equal |

### Rubric

- **go:** X starts reliably on the virtio display; all three scripted xdotool beats land; a 20 s take records at the requested geometry with no black or blank frames; setup repeats from a clean clone without manual console steps.
- **experimental:** works with any of manual console steps, dropped inputs, per-host geometry tuning, cursor not capturable, or the time box exceeded or a capacity block.
- **unsupported:** no GPU/DRM device in the guest, or X cannot start after the kernel-module fix attempt.

### Evidence

- **Beats landed: 3 of 3**, checked inside the guest. (a) After `mousemove` plus click the pointer read back at the xterm centre exactly. (b) The typed command and its output were both present in the next X root snapshot. (c) A typed `xterm ... &` opened a second xterm, `xdotool windowmove` then moved it, and the reported window position and a later snapshot agreed. Beat (c) used typed keystrokes rather than a window-manager shortcut because Openbox has no default launcher binding.
- **Frame evidence is guest-side only.** Snapshots came from `xwd -root` inside the guest, so they prove the X server drew the content, not what the Tart window scanout shows. The xwd to PNG conversion on the host swapped colours (light background), which is a converter artifact; layout and text were readable. No black or blank frame was seen in the five snapshots read, but that is not the criterion the rubric names (a recorded take).
- **Geometry attempts: 2, both denied.** With the VM display set to `1280x720px` on this Retina host, the single Tart window measured 1600 x 928 pt (1600 x 900 content plus title bar). The recorder needs window width equal to `--display` width, so `--display 1280x720` would have exited 66 on geometry; the second attempt used `--display 1600x900`. Both attempts stopped earlier at the permission check, so whether 1600x900 passes the geometry check is untested. Per-host display tuning is therefore needed.
- **Recorder grant:** the recorder's cached access record says `ok` but a fresh launch from this session reported `denied`, so the existing grant is stale or does not apply to this launch context. No new grant was requested (that would raise a manual macOS prompt). Treated as a finding, not worked around.
- **Cursor:** not tested (no recording). The recorder is known to hide the cursor, so VM-05 would composite one.
- **Manual console steps:** none needed.
- **Repeat from a clean clone:** not exercised; one run only.

Other VMs untouched: yes. The name sets before and after were equal (diff clean), both previously running VMs were still running at the end, and no process of the spike VM remains.

### Phase 5 implications

- A Linux guest starts alongside two running macOS VMs, and the stock Ubuntu 24.04 kernel already exposes virtio GPU DRM, so the main risk from RESEARCH A2 did not occur.
- X can be started headlessly over SSH (`xinit` on vt1), so no console autologin recipe is needed to get a desktop; whether that desktop is what the Tart window shows is the part still unproven.
- Linux Tart displays are in pixels; on this Retina host a `1280x720px` display produced a 1600 x 900 pt window. The Phase 5 recorder wrapper must read the real window size (the report's `window_frame_pt`) instead of assuming the requested size.
- Phase 5 builds its own recorder with its own guided Screen Recording grant (T-01-29). It must also handle a stale grant: report `denied` clearly and guide the user instead of failing silently.
- Keep the `tartw.sh` allowlist pattern (name regex, flag refusal, per-name delete check) as the VM safety layer reference. `tart delete` accepts several names, so every positional must be checked.
- Before relying on this target, rerun the spike's record-and-review half once the recorder grant works, including one run from a clean clone.

**Verdict:** experimental — everything up to X and scripted input worked, but no 20 s take could be recorded (host recorder grant `denied`) and the window needs per-host geometry tuning (Tart 2.41.1)

## S3 — ende.app license re-read

**Date:** 2026-11-29 (the evidence was recorded on this date in `.planning/research/ende-license.md`).

**What was read:** the license statement in /brag v0.6.0's bundled music README, and the CC BY 4.0 legal code (creativecommons.org, fetched with curl).

**What was not read:** the ende.app license page itself. It answers automated clients with a Cloudflare challenge, and the owner chose no manual step (01-CONTEXT.md "Music sourcing", 2026-11-29). Any extra terms on that page are unseen. The owner accepted the substitute evidence on 2026-11-29 (01-CONTEXT.md "Music license evidence"); no page check is required.

**Key terms as found:** the five tracks ("Happy Beats / Business Moves" Vol. 1, 9, 10, 11, 12, by Sascha Ende, ende.app) are licensed CC BY 4.0, with the credit wording "Music: Sascha Ende, ende.app (CC BY 4.0)" and a statement that they are not covered by the repo's MIT license. CC BY 4.0 s3(a)(1) requires attribution when sharing, and s1(a) treats music synched with a moving image as Adapted Material.

**Provenance:** the five bundled tracks are byte-for-byte copies (`cmp` clean) of the tracks bundled in /brag v0.6.0. The files carry no embedded ID3 tags. The license grant is therefore second-hand (taken from /brag's README, not from ende.app).

**brag-plus interpretation:** attribution is always given, and every video credit carries an edited-use statement (trimmed, faded and mixed under voice-over).

**Evidence:** `.planning/research/ende-license.md`

**Verdict:** CC BY 4.0 — attribution required in every brag-plus credit, with an edited-use statement in every video credit
