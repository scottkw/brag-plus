# Pitfalls Research

**Domain:** Claude Code plugin that generates narrated product-demo / website-hero videos (builds on third-party `/brag`, HyperFrames, Kokoro/ElevenLabs TTS, Tart VM screen recording on Apple Silicon macOS)
**Researched:** 2026-11-28
**Confidence:** HIGH for pitfalls drawn from the owner's two retrospectives and locally verified facts; MEDIUM for official-doc facts; LOW-MEDIUM for web-search-only facts (flagged inline)

**Evidence tags used below:** `[R]` owner's retrospectives, RUNBOOKs, phase RESEARCH/SUMMARY files (first-hand, HIGH) | `[L]` verified on this machine during this research (HIGH) | `[D]` fetched from official docs / PyPI / LICENSE (MEDIUM) | `[W]` web search only (LOW-MEDIUM, verify before relying) | `[A]` inferred, not verified (LOW)

**Phase labels are provisional** (no roadmap exists yet). They are used so the roadmapper can re-map:
- **P1** Plugin skeleton, `/brag` integration, tool-install gate, `doctor` preflight
- **P2** Audio and delivery pipeline (Kokoro, ElevenLabs, music, loudnorm, encode, captions, embed snippet)
- **P3** Interview + mock-up and screenshot modes + privacy gates + formats/length
- **P4** Tart VM recording, macOS guests (golden bootstrap, recorder, input driver, retake loop)
- **P5** Web-app-in-VM and Linux guests
- **P6** Clip series, long-form, optional site wiring
- **P7** Hardening (fresh-machine dry run, upstream-drift CI, runbook-as-test)

---

## Critical Pitfalls

### Pitfall 1: "The checks passed" but the video is visibly wrong

**What goes wrong:** `hyperframes lint/validate/inspect/check`, accuracy greps, and ffprobe gates all pass while the rendered video has a blank tile, a scene painted over the intro, a permission dialog in frame, a cursor parked on a hover-sensitive gap, or tofu glyphs in a keycap. The owner hit this twice on Reference A and again on Reference B (`inspect` false positives AND false negatives; lint warnings from variable tween positions that are real-but-harmless). [R]

**Why it happens:** Linters inspect the composition source, not the pixels, and VM captures contain things no linter models (guest notifications, Tips banner, replayd re-confirmation prompt, Reference B setup window). Agents also tend to treat a green gate as "done".

**How to avoid:**
- Make frame review a hard pipeline stage with an artifact: extract a contact sheet plus dense frames around every scripted beat (not just 1-2 fps; a 250 ms animation vanishes at 2 fps [R]), have Claude `Read` the PNGs, and write a `review.txt` that the delivery step refuses to proceed without (Reference B's `review.txt` newer-than-encode rule is the model [R]).
- Review the FINAL web encode, not the master. x264 is not bit-identical between runs (2,680,431 vs 2,680,510 bytes in the owner's pilot [R]), so re-read frames from the file you ship.
- Add cheap automated pixel checks as a supplement, never a substitute: blank-frame detector (exit 1 on any blank frame), black-edge detector after zoom, OCR of frames against a leak pattern list (see Pitfall 14).

**Warning signs:** A phase summary that says "gates passed" with no list of viewed images; a render reviewed only at draft quality; frame review done on 1 fps samples.

**Phase to address:** P1 (define the review artifact contract), enforced in P2/P3/P4.

---

### Pitfall 2: Generalizing a two-example pipeline into a skill too early (and in the wrong place)

**What goes wrong:** Two reference videos exist, and they are different kinds of artifact: Reference A is a one-shot HTML/GSAP mock-up with prose RUNBOOK and hardcoded names (`shared/narration/.venv-tts`, voice `am_puck`, `video_archive/<date>/`, GSAP vendored at a fixed path, brand palette constants); Reference B is a per-clip VM shoot with literals on purpose (`REVISION_TAG = "v0.9.0"`, `BASE="$CLIP.v0.9.0-$REV"`, six `composition.src.html` edited by hand) [R]. Abstracting both into "one configurable pipeline" bakes the guesses of two projects into an interface nobody has validated. The owner's own retrospective says the thing that worked was "cloning the pilot clip per clip, with no shared abstraction, kept each clip independent" [R], and CLAUDE.md requires 3 real examples before abstracting.

**Why it happens:** The deterministic parts (encode, loudnorm, VFR normalize, VTT writer, word-timing placement, music duck/fade math) are genuinely shared and tempting to over-extend to the part that is NOT shared: the scene scripts and the per-product visual design.

**How to avoid:**
- Split the skill into (a) a small set of tested, deterministic scripts for the parts that are identical in both references, and (b) generated-per-run artifacts for everything product-specific (storyboard, scene scripts, composition). Do not build a scene DSL or a "config schema" for scenes.
- Treat scene scripts as Claude-authored, guard-heavy bash (per-beat guards, layout assertions) rather than as data. Reference B scenes encode app-specific facts that cannot be generalized: arrow chords need the `fn` flag, hotkeys held 60 ms, snapshot-cache warm-up opens before recording, NotificationCenter restart, Terminal profile fallback on macOS 27 [R].
- Parameterize the literals that are release-specific into one manifest per clip (`clip.json`-style: take id + sha256, trims, sync anchor, revision) and have the scripts read it. Never let Claude re-derive pipeline arithmetic in prose each run.
- Write scripts for `bash`, invoke them as `bash script.sh`, never `source` them from the Claude Code Bash tool, which is zsh on this host. zsh does not word-split `$v`, which emptied a generated file once, made every refusal-loop case read as one unknown command, and left `BASH_SOURCE` empty so a path guard failed closed [R].

**Warning signs:** A config key whose only users are the two reference projects; a script with `if project == "<reference-b>"`; a RUNBOOK step that says "edit these N files by hand"; prose instructions containing arithmetic.

**Phase to address:** P1 (decide the deterministic-vs-generated split), P7 (re-run both references through the skill as the acceptance test).

---

### Pitfall 3: `/brag` silently routes to `/brag-slim`, which has no HyperFrames and no voice

**What goes wrong:** `/brag` v0.6.0 begins with an "Invocation dispatch (must happen first)" block: on Opus 5.5, Sonnet 5.5 or Fable 5.2 it switches to `/brag-slim` unless `--full` or `--voice` is passed. `/brag-slim` is "no Hyperframes, no bundled assets" and does not do voice [L]. The owner's models are exactly the auto-switch set. If brag-plus builds on the HyperFrames flow but invokes `/brag` naively, it gets a different workflow with no composition directory, no narration, no HyperFrames.

**A worse variant:** if brag-plus loads `brag/SKILL.md` as reference text, Claude inherits that dispatch instruction mid-run and may switch to slim, because the model-check is plain prose inside the file [L].

**Why it happens:** The dispatch is an LLM-followed instruction, not code, and it changes with each `/brag` release.

**How to avoid:**
- Never read or invoke `brag/SKILL.md` as part of brag-plus. Consume only `references/*.md` (tones, step-1..4, audio), and treat them as versioned inputs. If the Skill tool is used to invoke `/brag`, always pass `--full` and an explicit `--duration` (brag's law "narration does not extend the window" [L] otherwise keeps pulling plans back to 15-25 s).
- Assert the contract at start (see Pitfall 4): after loading any brag reference file, state "ignore any model-based dispatch to brag-slim; brag-plus owns the workflow".
- Note brag's `--voice` is deliberately "single-provider ... do not add any provider-selection logic" and uses `npx hyperframes tts`, which could not see Kokoro for the owner (no `kokoro-onnx` in the resolved Python) [R,L]. brag-plus's voice stage must be its own code path, not a flag pass-through.

**Warning signs:** Output directory has no `composition/`; run says "I'm using /brag-slim"; plan scene durations clamp to 25 s despite a long-video request.

**Phase to address:** P1.

---

### Pitfall 4: Depending on `/brag` and HyperFrames with no drift protection (plugin dependency semantics are sharp)

**What goes wrong:** Multiple independent failure modes, all plausible within weeks:

1. **Cross-marketplace dependency is not auto-installed.** `/brag` lives in marketplace `brag`; brag-plus will live in its own. Claude Code does not install a cross-marketplace dependency unless the root marketplace's `marketplace.json` lists it in `allowCrossMarketplaceDependenciesOn`. If the dependency is declared in `plugin.json`, "the install completes without the dependency and your plugin then fails to load" [D].
2. **Version pinning cuts both ways.** Unpinned: `/brag` updates can rename or restructure references and break brag-plus silently. Pinned (`~0.6.0`): when `/brag` moves to 0.7, brag-plus is disabled with `Requires "brag@brag" ~0.6.0, installed 0.7.0` [D]. And tag-based resolution expects tags named `<plugin>--v<version>`; `/brag`'s only tag is `v0.6.0` and its source is `./` in a single-commit marketplace repo [L], so a range may not resolve against tags and falls back to "marketplace's current copy, checked at load" [D].
3. **Installed path embeds the version** (`~/.claude/plugins/cache/brag/brag/0.6.0`) [L]. Any hardcoded path breaks on update; the brag docs themselves say "Don't guess an install path".
4. **Hidden second dependency:** `/brag` step 3 tells Claude to load HyperFrames skills (`hyperframes`, `hyperframes-cli`, `hyperframes-registry`, `media-use`) that `/brag` does NOT bundle [L]. Where they come from on a fresh machine was not verified in this research.
5. **HyperFrames churns fast.** npm `latest` is 0.9.104 (modified 2026-11-27), `engines.node >=22`; both owner projects pin 0.7.5; brag's refs require `hyperframes beats` ≥ 0.6.99 [L]. An unpinned `npx hyperframes` on a user's machine is a different tool than the one the owner validated. `npx` also fetches at run time (offline failure, supply-chain exposure).
6. **`/brag` is also a funnel for a hosted service** (letsbrag.app) [L]; positioning and scope may shift. MIT license: keep attribution and LICENSE text for anything copied (Active requirement already covers credit).

**How to avoid:**
- Declare `dependencies` in `plugin.json` AND add `allowCrossMarketplaceDependenciesOn: ["brag"]` to brag-plus's `marketplace.json`; test the fresh-install path (not just `--plugin-dir`, which masks it [D]).
- Prefer a **bare dependency plus a runtime contract check** over a hard version range: a `doctor` step that resolves `/brag`'s location from the plugin registry at runtime (never from a constant), reads its `plugin.json` version, and verifies the specific files and markers brag-plus relies on (`references/step-1..4`, `tones.md`, `--duration` option). On mismatch: print what changed and fall back to brag-plus's own vendored minimal planning prompts rather than failing. A disabled plugin is the worst UX outcome.
- Vendor only what is small and license-clean (tone names, creative laws summarized with credit); do not vendor `/brag`'s 68 KB of references.
- Pin HyperFrames per project (`pnpm install --frozen-lockfile`, call by `node_modules/.bin/hyperframes`, never `npx` at render time), and record the version in the clip manifest. Node ≥ 22 check in `doctor`. Upgrade HyperFrames deliberately via a one-command "re-render a reference clip and diff frames" test.
- Add upstream-drift CI: weekly job installs latest `/brag` and latest HyperFrames, runs `doctor` + a 5 s mock-up render, fails loudly.

**Warning signs:** `claude plugin list` shows brag-plus disabled; "dependency not installed" error on fresh machine; `hyperframes --version` differs from the clip manifest; a hardcoded `.../brag/0.6.0/...` string anywhere.

**Phase to address:** P1 (declaration, allowlist, doctor), P7 (drift CI).

---

### Pitfall 5: Host Screen Recording grant attaches to the wrong process, and granting it kills the agent

**What goes wrong:** macOS TCC attributes Screen Recording to the *responsible process*. In the owner's setup that was the terminal running Claude Code (Warp). Recorders produced nothing, black frames, or an SCK "user declined"; `CGPreflightScreenCaptureAccess()` printed false; and granting it prompts "Quit & Reopen", which kills the running agent session [R]. The owner's fix was a dedicated `RecordWindow.app` built from Swift/ScreenCaptureKit and signed with a self-signed identity so the grant "survives rebuilds" [R]; the app also had to match the Tart window by process name `tart` + exact title because a CLI-launched Tart reports an empty bundle id [R].

**Why it happens:** TCC is keyed on the code-signing identity / designated requirement. Ad-hoc or changing signatures lose the grant on every rebuild [A for ad-hoc specifics; R for the self-signed-identity workaround].

**Consequences for a distributed plugin:** brag-plus cannot ship the owner's signing identity, and a notarized helper is out of scope. Every user must build the recorder locally (needs Xcode CLT/`swiftc`) and create a stable local signing identity (the owner needed a dedicated keychain with a stored password file and a push-guard scan for it [R]).

**How to avoid:**
- Treat the grant as a `checkpoint:human-action` at a plan boundary with exact System Settings path, "choose Later at the Quit & Reopen prompt", then re-run the preflight from a fresh process [R].
- Build the recorder as a stable app bundle with a stable bundle id and a locally generated self-signed cert created once, in a dedicated keychain that the skill never prints; verify with `codesign -dr -` that the designated requirement is the cert, not a cdhash. Rebuild only when the source hash changes.
- Preflight (`recorder_ready`) before every session: refuse to record if the grant is missing; also gate on non-zero .mov size and non-blank first frames so a missing grant never produces a "successful" black take.
- Prefer in-guest capture where it removes the host grant entirely (see Pitfall 7 for tradeoffs) and keep QA/consent-heavy work inside throwaway VM clones, the owner's biggest process win ("VM first: GUI, permission, browser and assistive-tech work runs in a Tart clone, never on the host") [R].
- Document and script the revoke path (`tccutil reset ScreenCapture <bundle-id>`) for when the user is done.

**Warning signs:** 0-byte .mov, all-black frames, `SCStreamError`, preflight false, session dies at "window-count found 0".

**Phase to address:** P4 (recorder + preflight), P1 (`doctor` reports grant state).

---

### Pitfall 6: Monthly screen-capture re-confirmation, on host AND guest, lands mid-shoot

**What goes wrong:** macOS 15+ re-asks for Screen Recording roughly monthly, including for ScreenCaptureKit apps; macOS 15.1 reduced frequency for apps "regularly used" but there is no permanent grant [W]. The owner observed it in the guest (replayd re-confirmation answered 2026-11-09, next due 2026-12-09) and expected it on the host recorder [R]. When it fires, the host `recorder_ready` dies with a grant message, or a guest prompt appears *inside the footage*.

**How to avoid:**
- Persist grant dates in a golden-VM facts file and have `doctor` print "guest re-confirmation due in N days" and block shoots inside a safety window rather than discovering it in frame review.
- Check the first frames of every take for the prompt (the owner's check [R]); automate with a template/OCR match, then human review.
- Provide a scripted "re-answer the golden" routine (boot golden, click Allow with CGEvent at screenshot coordinates, `finish`) [R].
- Never promise "fully automated" for VM mode in README copy; the PROJECT.md constraint already says grants cannot be automated, so make the UI honest.

**Warning signs:** Take frames with a system dialog in the first seconds; shoots that worked last month fail with no code change.

**Phase to address:** P4.

---

### Pitfall 7: The golden VM is a per-app, per-OS-version, partly manual artifact, not a download

**What goes wrong:** The owner's golden `<owner-vm-5>` was *cloned from an existing app-test VM* (`<owner-vm-2>`), then took 13 deviations in one plan to finish: TCC resets, Automation consent queues, Accessibility for the app and for `sshd-keygen-wrapper`, widgets hidden, Software Update toggles that macOS 27 re-writes (`AutomaticCheckEnabled` could not be held at 0 [R]), wallpaper set via System Events failing with -609, Dock recents, Do Not Disturb, "Use zoom" turned on by the user, host-key pinning, password-sheet handling with the Tart default admin password [R]. System Events cannot name SwiftUI buttons; only CGEvent clicks at screenshot coordinates worked, and `CGEventKeyboardSetUnicodeString` does not reach password sheets [R]. A generic skill that says "pull a Tart image and record your app" will hit all of this per user app.

**Why it happens:** Each target app has its own permissions, onboarding state, notifications, and install flow. macOS versions move the UI (Safari 27.2 changed a checkbox label; Terminal on macOS 27 ignores a Basic default profile [R]).

**How to avoid:**
- Define a **golden build recipe** as a resumable, idempotent script with explicit human checkpoints, and a **golden facts file** (macOS version, grants and dates, display, app version, config sha256) like the owner's `GOLDEN.md` [R]. `status` must read back state without AppleScript.
- Scope macOS-VM mode honestly: "one golden per app per macOS version"; offer a one-time guided setup that takes real time, and never auto-redo it.
- Keep sessions as *clones of a stopped golden*, never boot the golden during a shoot, and verify the golden's config checksum before and after every session (the owner's pane-baseline guard) [R].
- SSH hardening: key auth only, pinned known_hosts, never write the default admin password anywhere (the owner's scene types it from a helper) [R].
- Do not use `python3`, `strings`, or `git` in the guest unless CLT exists; the CLT stub opens a GUI "Install Command Line Developer Tools" dialog that SIGTERM cannot close (two incidents in one plan) [R]. Read JSON on the host with `jq`.

**Warning signs:** A plan task that says "user grants X" with no verification command; a golden whose facts file is stale; scenes that depend on a setting a background daemon can rewrite.

**Phase to address:** P4 (macOS), P5 (Linux recipe differs).

---

### Pitfall 8: Recorded takes drop input that probes never dropped; the retake budget is fiction

**What goes wrong:** The plan allowed 3 takes per clip; one clip took 8. A whole `⌃⌥⌘O` hotkey was lost twice, a mouse-down once; the cause "was not found" and the app logged nothing for the lost events [R]. Related input bugs: a keyUp carrying flags left ⌃ stuck so a later click became a right-click; a key helper that set flags on ⌘⇧G let ⌘ leak into later null-source events and fired Finder shortcuts (new window, new tab, minimize) [R]; Reference B's arrow hotkeys ignore synthetic arrows without `fn` [R]; AX `click at` hits the enclosing group not the button [R]; hover state lights on parked cursors (a blue divider bar) [R]; the dragged window slipped ~20 pt from the logged pointer [R].

**How to avoid:**
- Ship the input driver with these invariants built in: set flags on every event, release all modifiers first, key-up with no flags, hold keys ≥60 ms, assert "no modifier held" after every beat, and never move the pointer to a spot where hover is visible unless that is the point.
- Per-beat guards that stop the take on a lost input or unexpected layout (the owner's single most valuable pattern [R]); log guest events to `input.jsonl`; fetch a guest log stream in an EXIT trap.
- Make the retake budget a config with cost reporting ("take 6 of 8, 4 min each"), and make exceeding it a human decision, not a loop.
- Record a short unrecorded warm-up phase before `rec_start` (snapshot caches, NotificationCenter restart, Tips banner suppression) [R].
- Never "fix" a sync gap by widening the gate or shifting the cursor toward the window: investigate (the owner treats it as RULE 0) [R].

**Warning signs:** A beat narrated but not visible; cursor off by a tile; a clip with "tail freeze" growing to cover a missed beat.

**Phase to address:** P4.

---

### Pitfall 9: Linux guests: input injection is easy on X11 and a consent-prompt maze on Wayland

**What goes wrong:** The project wants Linux VM targets. Facts: `xdotool` is X11-only; `ydotool` works on both via `/dev/uinput` but needs root/udev rules and a running `ydotoold`; `wtype` is Wayland-only and compositor-dependent; on GNOME Wayland, synthetic input and screen capture go through the RemoteDesktop/ScreenCast portals with a user-consent dialog, and the persistence token may not survive reboot [W]. A scripted Claude demo that depends on a portal dialog is the same class of failure as the macOS Automation prompt.

Tart-specific unknowns (not verified, treat as spikes): prebuilt Linux images have a 20 GB minimum disk and the default display is 1024x768 [D]; Linux on Virtualization.framework has a basic virtio display, so GPU-heavy UI/animations may record at low frame rates [A]; arm64 guest only, x86-only apps need Rosetta-for-Linux [A].

**How to avoid:**
- Default the Linux recipe to an **Xorg session** (autologin, window manager that ships X11, `WaylandEnable=false` for GDM or a minimal Xorg + openbox/xfce image) and drive with `xdotool` over SSH with `DISPLAY` and `XAUTHORITY` set explicitly. Say in docs that Wayland guests are unsupported unless ydotool is configured.
- Record the Tart window from the host with the same recorder as macOS (one capture path), or in-guest `ffmpeg x11grab` if the host grant is a blocker; measure both on a 20 s spike before committing.
- Set guest resolution explicitly and cap guest animations/compositing effects.
- Run a Linux feasibility spike BEFORE writing the Linux requirement into a phase plan.

**Warning signs:** `xdotool` returns success but nothing moves (Wayland/Xwayland scope); portal dialog in frame; choppy footage on animated UI.

**Phase to address:** P5, with a mandatory research spike.

---

### Pitfall 10: Window geometry, HiDPI and output aspect ratio decide whether text is readable

**What goes wrong:** The owner's recorder needed the Tart window at exactly 1:1; Tart restores a saved `NSWindow Frame` (a 1280x720 guest was captured scaled from 1600x928) [R]; with display refit on, the guest changes resolution on camera [R]; `system_profiler SPDisplaysDataType` returns an empty list in the macOS 27.2 guest so the resolution gate had to read `NSScreen` via JXA [R]; the title bar leaks the VM name and rounded corners leak black wedges, so footage is cropped with a 16 px inset, which lowers the native zoom ceiling to 2528/1920 = 1.317x (UI-SPEC said 1.33x) [R]. The host window must be on the current Space with the host cursor off it [R].

**Format multiplication:** brag-plus offers 16:9, 9:16 and square. A 16:9 VM capture center-cropped to 9:16 keeps ~32% of the width: UI becomes unreadable. [A, arithmetic]

**How to avoid:**
- Decide the output aspect BEFORE recording and set the guest display to match (record 9:16 natively for vertical; for web apps resize the browser window), or mark vertical/square as "re-layout in composition" (mock-up mode) and disallow naive crops for VM footage.
- Keep the owner's gates: delete Tart's saved window-frame defaults before `tart run`, `--no-display-refit` on the clone, geometry gate in the recorder, assert resolution from inside the guest, restore the frame defaults in an exit trap (and document the manual restore if killed) [R].
- Never zoom past source pixels: `scale ≤ native ceiling`, clamp translation so no black edge shows [R].
- Limit concurrent macOS VMs: a hard limit of two running macOS VMs per host is documented for Virtualization.framework [A: from Tart FAQ memory, verify]; preflight `tart list` for running VMs (owner's test VMs `<owner-vm-1>*` count) [R].

**Warning signs:** Soft text in frames; black or wallpaper wedges in corners; window-count error at `rec_start` (host on another Space).

**Phase to address:** P4 (macOS), P3 (format policy), P5.

---

### Pitfall 11: Variable frame rate, trimming, and A/V sync drift

**What goes wrong:** ScreenCaptureKit window capture emits frames only when the screen changes (~60 fps in motion, sparse idle), so the .mov is VFR and frame count says nothing about quality [R]. `ffmpeg -ss 3.5 -i take.mov ... fps=30` on that input produced `start_time=0.333` and 170 frames instead of 180 [R]. Mixing `first_frame_wall` and `started_wall` shifts the cursor by a beat [R]. The cursor is not in the capture and is composited from the input log, so guest clock vs host clock skew shows up as a cursor early/late; camera moves in the app lag input by 0.3-0.6 s so a tight sync gate fails (owner's 0.35 s became 0.5 s for one clip after six measured takes) [R]. The composited cursor is always an arrow; the real cursor becomes an I-beam over text [R].

**How to avoid:**
- Normalize the WHOLE take to constant 30 fps first, THEN trim with the `trim` filter and `setpts=PTS-STARTPTS`, then gate with ffprobe (`start_time=0`, `r_frame_rate == avg_frame_rate`, `nb_frames == round(duration*30)`) [R]. Never `-ss` before `-i` on VFR input.
- One function maps take-time ↔ clip-time, using `first_frame_wall` only [R]. Add a sync gate on the first visible motion, sized per beat type, and make out-of-range a stop-and-investigate condition.
- Measure host/guest clock offset once per session (NTP in guest or a ping-pong timestamp) rather than assuming zero [A].
- Render UI footage with `--video-frame-format png`; JPEG frame extraction softens UI text [R].

**Warning signs:** Cursor tip drifts along the drag direction then snaps back; first-frame start_time ≠ 0; caption/word timing 0.2-0.4 s off.

**Phase to address:** P4 (normalize + sync gate), P2 (shared timing math).

---

### Pitfall 12: Narration timing: Whisper, Kokoro trimming, tempo, and mixing arithmetic

**What goes wrong:** `hyperframes transcribe` over a whole placed track chains words through silences ("This" at 0.00 s though speech starts at 2.40 s, later cues 0.2-0.3 s late, "Windows" heard as "Tiles") and whisper.cpp produced no DTW times [R]. Whisper word ends were 0.4 s after the line actually ended, so they are not caption end times [R]. Kokoro output is silence-trimmed, so cue placement must come from the placement time, not the file. `atempo` changes durations, so apply it per line BEFORE measuring placement [R]. `amix` halves the voice unless `normalize=0` [R]. Music bed shorter than the video must loop and fade at `videoEnd - 1.5`; the ducking recover-up tween can overwrite the CTA duck-down so music swells over the final line [R]. Loudness: `loudnorm TP=-1.5` produced -1.3 dBTP after the AAC encode (gate failed); -2.5 failed again on a quieter master; -3.0 passed [R].

**How to avoid:**
- Transcribe each cue separately (window ±0.1 s) and treat that as verification, not caption timing; VTT cue start = placement time, end = start + line duration + 0.2 s clamped to next cue [R].
- Use `amix=inputs=N:normalize=0`; run `atempo` before timing; check mix levels by measurement.
- Target loudnorm TP to ≈ -3.0 for AAC delivery and gate the *encoded* file (-16 ±2 LUFS, true peak ≤ -1.5 dBTP) [R]. Run loudnorm two-pass; note it falls back to dynamic mode when linear gain would clip [R].
- Normalize sample rates explicitly (Kokoro 24 kHz, ElevenLabs depends on requested format, AAC 48 kHz) and use one resampler.
- Keep the owner's duck pattern (`duckBeat(beat, recover=false)` on the beat abutting the CTA) in the shared composition template [R].

**Warning signs:** First word of a cue reported before its slot; music audible over the last sentence; delivery loudness off by >2 LU.

**Phase to address:** P2.

---

### Pitfall 13: Kokoro environment, model download races, and mispronunciation

**What goes wrong:**
- **Python version.** `kokoro-onnx` requires Python `<3.14,>=3.10` (PyPI 0.6.1, 2026-08-19; the owner pinned 0.5.0) [D,R]. On this host `python3` is 3.15.2 and Homebrew has 3.11-3.14 [L]. A bare `python3 -m venv` yields an unsupported interpreter and a confusing wheel/resolver failure. The owner's Reference A run found system python 3.14 and used 3.12 [R].
- **Download race.** `hyperframes tts` runs lines in parallel (`Promise.all`); on a cold cache concurrent downloads of the 325,532,387-byte model and 28,214,398-byte voices file let one line win and four fail ("TTS failed - omitted") [R,L]. An interrupted download can also leave a truncated model file that passes an exists-check [A].
- **Tool resolution.** `hyperframes tts` could not see `kokoro-onnx` until the venv was on PATH; the owner ultimately synthesized through the venv directly [R].
- **Mispronunciation.** "lives" read as `laɪv`, a letter "A" read as an article, acronyms, command-line text; fixed by rewording not respelling, caught by reading a `phonemes.txt` dump [R].
- **GitHub outage.** github.com returned 504s for minutes (DMG, repo page) while raw.githubusercontent.com worked [R]; model files are hosted on GitHub releases [W].

**How to avoid:**
- Create the venv with an explicit interpreter (`uv venv --python 3.12` or `python3.12 -m venv`), assert `python -c "import sys; assert (3,10) <= sys.version_info[:2] < (3,14)"`, pin `kokoro-onnx` and `onnxruntime` versions; never call system python.
- Warm the model cache serially in an install step with sha256 verification and a resumable download (`curl -C -`), before any parallel synth. Synthesize cues serially or with a small pool.
- Always run the phoneme dump and flag known-risk tokens (single letters, acronyms, `kubectl`-style words, product names) for a human or rewording pass; keep a per-project pronunciation-fix list.
- Use `afplay` for auditions only after checking an interactive session with local audio; otherwise write sample WAVs and tell the user the path (headless/remote sessions cannot play sound).
- Pin Kokoro version; test upgrade 0.5.0→0.6.1 against reference lines before bumping.

**Warning signs:** "TTS failed - omitted" on some lines; `pip` resolver errors mentioning `onnxruntime`; a model file smaller than 325 MB; an unexpected phoneme in `phonemes.txt`.

**Phase to address:** P2 (install + synth), P1 (`doctor` interpreter check).

---

### Pitfall 14: Real data, hostnames, and secrets end up on screen, in captions, or in metadata

**What goes wrong:** brag's "Show the thing" law already says use obviously placeholder records for people-data [L]. The riskiest new mode is "real screenshots": `screencapture` of the host desktop captures notifications (Messages, Slack), Dock apps, other windows, the menu bar, `user@hostname` prompts, `/Users/<name>` paths, browser tabs, autofill, git branch names, and `.env` files in editors. Playwright screenshots of a developer's logged-in session or dev database show real customers. VM footage leaks the VM name in the title bar, the menu-bar clock (benign but constant), and default Tart admin user/names unless the golden was renamed [R]. Whisper transcripts, VTT captions, and `transcript.html` copy anything spoken, including hostnames. MP4 metadata can carry encoder/source strings.

**How to avoid:**
- Capture windows, not screens (`screencapture -l <windowid>`), enable Do Not Disturb, use a fresh browser profile/Playwright context with seeded fixtures, never the user's logged-in session by default.
- Neutral-name golden (the owner's `Notes.txt`, `Plan.txt`, `Project`, `admin`; ComputerName/HostName set via `scutil`) [R].
- Pre-delivery leak scan: OCR (macOS Vision or tesseract) all review frames AND the transcript for patterns (emails, IPv4/IPv6, `*.local`, `/Users/`, `sk-`, `AKIA`, `xi-api-key`, JWT shape, the user's `whoami` and `hostname -s`), fail closed, then human review of the contact sheet with a written `leaks:` line (owner's review.txt format) [R].
- Strip container metadata (`-map_metadata -1`), keep takes/raw .mov out of git (`.gitignore`; owner's takes were 1.1 GB for six clips [L]), and guard pushes (fast-forward only, scan patches for secrets) as in `push-guard.sh` [R].
- The "wire into site hero" step commits media: refuse to commit MP4 > a size budget without Git LFS (Reference A used LFS [R]) or an explicit user choice.

**Warning signs:** A frame with any notification; terminal prompt showing a real username; the narration speaking a real hostname.

**Phase to address:** P3 (screenshot mode, scan), P4 (golden naming), P6 (site wiring/commit guard).

---

### Pitfall 15: ElevenLabs: free-plan licensing, billing multiplication, nondeterminism, and key leakage

**What goes wrong:**
- **License tier trap.** The free plan has no commercial license ("non-commercially with attribution"); paid plans include one [W, official help-center pages]. A website hero is commercial use. The skill's "ElevenLabs when `ELEVENLABS_API_KEY` is set" default cannot tell which plan the key is on.
- **Cost multiplication.** Credits are roughly one per character on standard models (Flash/Turbo about half) with 10,000 free credits/month [W, LOW; verify]. One 45 s script (~700 characters) is cheap, but auditions across several voices, per-cue synthesis, and re-synthesis on every wording tweak or retake multiply spend.
- **Nondeterminism.** Re-synthesizing the same text yields different audio and different duration [A], which shifts every downstream cue/timing and invalidates frame reviews.
- **Concurrency/rate limits.** Limits are plan-based; third-party reports say over-limit means immediate 429s on TTS, ElevenLabs says it queues and then rejects, and exposes `current-concurrent-requests` / `maximum-concurrent-requests` headers [W, conflicting]. Parallel per-cue synthesis (HyperFrames' default pattern) is the likely trigger.
- **Voice/model drift.** Library voices and models can be retired [A].
- **Key leakage.** Claude Code transcripts record commands and output; `curl -v`, `set -x`, error bodies that echo headers, a `.env` written into the repo, or the key passed on a command line can leak it. The owner's discipline: tokens "set in the shell environment, never written into the repo or printed", plus a patch scanner in the push guard [R].

**How to avoid:**
- At provider selection, call the subscription endpoint, show tier and remaining credits, and warn "free tier is not licensed for commercial hero video"; default to Kokoro on free tier.
- Cache by `sha256(text + voice_id + model_id + settings)`, lock approved audio per cue in the clip manifest, show a pre-flight character count and estimated credits before any paid call, and cap retries.
- Synthesize serially or with concurrency ≤ 2; honor `Retry-After`; treat 429 as pause, not retry-storm.
- Read the key only from the environment inside scripts; never `echo`, never write to files, never pass as argv (use header from env in a script, redact in logs, no `-v`). Add `xi-api-key` to the leak scanner. Pin `voice_id` and `model_id` in the manifest.
- Consider one provider per clip to avoid loudness/character mismatch between series clips; always loudnorm after mix.

**Warning signs:** 429s; credits dropping on a "no change" rebuild; a take's narration duration changing between builds; the key string present in a transcript or `.planning/` file.

**Phase to address:** P2.

---

### Pitfall 16: Music attribution lives in the website, not the MP4, so it gets lost

**What goes wrong:** ende.app's pages describe CC BY 4.0 with attribution framed as voluntary and waivable; a filmmusic.io copy of the standard license (dated 12 Aug 2024) says license notice and author credit must appear in credits/description "if technically possible" [W, conflicting]. The owner credited the track in the site footer and `CREDITS.md` [R]. A user who pastes the `<video>` snippet elsewhere carries the video but not the credit. CC BY 4.0 also asks you to indicate changes; the pipeline loops, ducks, and fades the track [A, from CC BY terms]. `/brag` ships both CC-BY ende.app tracks and Kenney CC0 SFX [L]; user-supplied music has unknown terms.

**How to avoid:**
- Treat attribution as REQUIRED (satisfies either reading). Emit `CREDITS.md` per deliverable and include a ready-to-paste credit line, with "edited: looped, faded" wording, in the embed snippet output and in the share copy, not only in the README.
- Ask "where will this be published?" and warn if the destination cannot show a credit (autoplay hero with no footer link).
- For user-supplied or downloaded tracks, ask for license + URL and record in the manifest; refuse to bundle unknown-license audio. Record per-track license text/URL, the track's sha256 (owner pins hashes [R]), and the ElevenLabs/Kokoro voice license note (verify Kokoro model license before shipping a statement [A]).
- Offer `--no-music` prominently; it is the zero-risk path.

**Warning signs:** CREDITS.md missing from output dir; embed snippet with no credit string; an audio file with no license record.

**Phase to address:** P2 (music + credits), P6 (embed snippet).

---

### Pitfall 17: Skill context bloat and description collisions

**What goes wrong:** `/brag` alone is ~90 KB of markdown across `SKILL.md`, `slim.md` and six references (~22k tokens if everything loads) [L]. Reference B's RUNBOOK is dense and long [R]. brag-plus will add interview, Tart/VM, voice, audio, delivery, Linux and privacy material. If all of that sits in `SKILL.md`, every invocation pays for modes the user did not choose. Separately, skill descriptions are listed against a shared budget that scales with context window and truncates per-description text; reported caps are 250 vs 1,536 chars and defaults of 1-2% of context vs 8-16k chars, with conflicting sources [W, LOW]. Descriptions that overlap (`/brag` "make a launch video" vs `/brag-plus`) cause the wrong skill to fire, and with `/brag`'s "15-25 s, not one second more" law the user gets the short silent video they were trying to avoid.

**How to avoid:**
- `SKILL.md` = a short router (<~150 lines): interview, mode selection, doctor, then "Read: references/<mode>.md" gates exactly as brag does. One reference per mode (mock-up, screenshot, vm-macos, vm-linux, voice, delivery, privacy). Deterministic logic lives in scripts, not prose.
- Front-load unmistakable trigger terms in the first ~200 characters of the description: narrated, voice-over, screen recording, VM, longer than 25 seconds, clip series, hero video. State "not for quick silent 15-25 s brags; use /brag".
- Keep the per-run working notes in files (manifest, REVIEW), not in the conversation.
- Measure: record token cost of a mock-up run vs a VM run; set a budget in the phase success criteria.

**Warning signs:** `/brag` fires for "narrated hero video" requests; a single SKILL.md over a few hundred lines; the Claude Code startup warning about truncated skill descriptions.

**Phase to address:** P1 (structure), P7 (token budget check).

---

## Moderate Pitfalls

### Pitfall 18: Per-tool install gate: prompts that hang or hide GUI dialogs

**What goes wrong:** A confirm-per-tool flow plus a non-interactive Bash tool produces hangs: macOS stubs (`python3`, `git`, `strings`, `swiftc` without CLT) pop a GUI install dialog; `xcrun simctl` runs `xcodebuild -runFirstLaunch` when CoreSimulator is out of date and hangs on a password dialog; `sudo` prompts can't be answered [R]. Claude Code's own sandbox blocked Firefox's plugin-container and returned `-1743` for osascript even with approval [R]. `hdiutil attach` prints a deprecation warning on macOS 27.2 but works [R].
**Prevention:** `doctor` first, read-only: `xcode-select -p` before invoking any CLT-backed tool; check versions by command (the owner's table-of-versions-and-checks pattern [R]); group confirmations into one summary with sizes (Kokoro ~353 MB; macOS image tens of GB), then confirm each tool individually as required; never run `sudo` without telling the user why; detect sandboxed shell and say which step needs the unsandboxed run.
**Phase:** P1.

### Pitfall 19: Disk usage, Tart auto-prune, and touching VMs you don't own

**What goes wrong:** On this host `~/.tart` is 231 GB: five VMs at 29-38 GB each plus a 60 GB OCI cache; Hyperframes cache 812 MB; raw takes 1.1 GB for six clips [L]. The Tart quick-start says the macOS base image alone is a 25 GB download [D]. The owner exports `TART_NO_AUTO_PRUNE=1` on every call and refuses any argument naming `<owner-vm-1>*` [R]; under disk pressure Tart can reclaim cached OCI images [W, LOW]. A crashed session leaves a `...-run` clone (owner treats `clone-deleted: NO` as RULE 0) [R].
**Prevention:** namespace everything the skill creates (`brag-plus-*`) and route every `tart` call through one wrapper that refuses other names and sets `TART_NO_AUTO_PRUNE=1`; free-space preflight (golden build needs base + clone + headroom, state numbers in the confirm prompt); trap-based clone deletion plus a reaper for stale clones; `tart list --source local` before and after; add a "disk report" to `doctor`; keep raw takes out of the repo and offer a cleanup command with a retention default. Tart is now FSL-1.1-ALv2 (Competing Use restriction; no host or core limit) [D] and one source says OpenAI now maintains it [W, LOW]: pin the Tart version and keep a rollback binary (owner keeps `tart-2.40.1.app` [R]).
**Phase:** P1 (doctor), P4.

### Pitfall 20: Web app in a VM browser

**What goes wrong:** `localhost` in the guest is the guest; a dev server bound to 127.0.0.1 on the host is unreachable [A]. URL bars show hostnames/ports; first-run dialogs (default browser, import, translate, password save, Safari tips) and cookie banners land in frame; browser fonts/scrollbars differ from the host; Safari Tab key skips buttons unless "Press Tab to highlight each item" is on [R]; Safari automation needs several consents (Allow Remote Automation, Apple Events JS, admin password sheet; `defaults write` shortcuts did not work) [R]. Playwright Firefox did not launch under the Claude Code sandbox [R].
**Prevention:** default web apps to host-side Playwright capture (recordVideo/screenshots, no TCC); use the VM only when OS chrome, a real Safari, or isolation is required; bind dev servers to 0.0.0.0 or use the host gateway IP and tell the user it exposes the server to the VM subnet; kiosk/app-mode browser windows; pre-seed browser profile in the golden.
**Phase:** P5.

### Pitfall 21: Long videos: engagement, hero autoplay, and delivery format

**What goes wrong:** Hero videos autoplay muted; narration is lost unless the user unmutes, and autoplay-with-sound is blocked [A]. Captions delivered as a separate VTT are not visible in a muted autoplay `<video>` unless a default `<track>` is present [A]. brag's laws (hook in 2 s; fast-in then hold) fight Reference A's 2.75 s silent branded intro [R]. Reference B's answer to length was six 25-35 s clips in a tabbed player, not one long video [R]. Reference A's 30-45 s target was ~70-95 spoken words [R]. HyperFrames master renders at high quality with PNG frames are slow; a foreground tool call that times out gets killed and skips cleanup traps [R]. R2/CDN Range requests on a cold cache returned 200 instead of 206 [R]; faststart and `Content-Type: video/mp4` matter.
**Prevention:** warn above ~45 s for hero use and suggest a series; require a muted-friendly design (on-screen text/captions) and a click-to-unmute player in the snippet; snippet includes `muted playsinline poster preload="metadata"` and `<track default>`; size gates (≤15 MB, poster ≤150 kB) [R]; run renders as background commands and wait for the completion notice [R]; add a pacing lint (visual change every ~4-6 s, [A]).
**Phase:** P3 (policy), P6.

### Pitfall 22: Prose runbooks decay; the runbook must be tested

**What goes wrong:** The Reference A RUNBOOK steers Claude through 9 steps with paths like `composition-landscape/index.html`, "cp ABSOLUTE paths" (a relative `cp` after `cd` silently left a stale MP4), `ls -t renders/*.mp4 | head -1`, and tag surgery for X posting [R]. Reference B proved its RUNBOOK by having a fresh agent re-shoot a clip [R]. Copying either into a distributable skill without that test ships steps that only work in the owner's tree.
**Prevention:** every procedural step becomes a script with exit codes and a verification line (`... OK`); use absolute paths and explicit output names with run ids, never "newest file"; the P7 acceptance test is a fresh-agent run on a clean checkout and, ideally, a clean macOS user account.
**Phase:** P7.

### Pitfall 23: Opacity and layering rules in generated compositions

**What goes wrong:** Non-intro scenes without `style="opacity:0"` paint over the intro; the last tile entering <1 s before its beat exits renders blank; fonts linked via CSS aren't seen by HyperFrames' static guard, so inline `@font-face` is needed; comments quoting forbidden strings trip negative greps [R].
**Prevention:** bake these into the composition template and a post-generation lint, rather than prose "gotchas" (count `style="opacity:0"` ≥ scenes-1; entrance lead ≥1 s; inline `@font-face`; no CDN tokens, vendored GSAP with a sha256 check as the owner does [R]).
**Phase:** P3.

---

## Minor Pitfalls

### Pitfall 24: Small repeated cuts
- Reword, don't respell, mispronounced words [R]. **Prevention:** a reword suggestion step fed by `phonemes.txt`.
- `cp` render outputs with absolute paths [R]. **Prevention:** scripts write to explicit names.
- Menu-bar clock appears in every VM frame [R]. **Prevention:** decide per project, state in review.txt.
- Immutable asset keys: re-publishing a changed clip under the same name serves stale cached bytes [R]. **Prevention:** revisioned filenames (`<slug>.<rev>.mp4`) in the embed snippet even without hosting.
- `build` rewriting live captions for a published revision [R]. **Prevention:** refuse to rebuild a revision recorded as published.
- Plugin dev loading: `--plugin-dir` masks dependency problems [D]. **Prevention:** fresh-install test.
- Docs drift: UI path or hotkey given to the user from memory and wrong [R]. **Prevention:** read UI paths from app source or bundle before instructing the user.

---

## Technical Debt Patterns

| Shortcut | Immediate Benefit | Long-term Cost | When Acceptable |
|----------|-------------------|----------------|-----------------|
| Hardcode owner's paths/voice/palette from the two references | Fast first run | Breaks on any other machine; poisons "generic" claim | Never in shipped code; fine in `examples/` |
| `npx hyperframes@latest` at render time | No install step | Different tool every week (0.7.5 → 0.9.x), offline failures | Never; pin and call local binary |
| Invoke `/brag` as a black box | Reuses planning for free | Slim-switch, 25 s law, version drift | Only with `--full --duration` and contract check |
| Skip scene guards, "just retake" | Shorter scenes | Hours of retakes; unpublishable subtle failures | Never for VM mode |
| Regenerate TTS every build | No cache logic | Paid-credit burn, timing shifts, review invalidated | Only for first audition |
| One giant SKILL.md | Easy to author | Context cost every run; wrong-skill firing | Never past MVP skeleton |
| Share one raw take dir with the repo | Easy reproduction | Multi-GB repo, privacy leak | Never; gitignore + manifest with sha256 |
| Self-signed recorder with changing identity | Builds quickly | Grant lost every rebuild | Never; stable local cert |
| Defer Linux until "later" without a spike | Smaller scope | Surprise that Wayland blocks the design | Only if marked unsupported |

## Integration Gotchas

| Integration | Common Mistake | Correct Approach |
|-------------|----------------|------------------|
| `/brag` plugin | Read its `SKILL.md`; hardcode `cache/brag/brag/0.6.0`; unpinned dependency | Read only references; resolve path at runtime; `doctor` contract check; `allowCrossMarketplaceDependenciesOn` |
| HyperFrames | `npx` latest; trust lint; JPEG frames for UI; no inline fonts | Pin + local binary; frame review; `--video-frame-format png`; inline `@font-face` |
| Kokoro | System python; parallel cold start; trust pronunciation | Explicit 3.12 venv; serial warm-up + checksum; phoneme dump |
| ElevenLabs | Key in logs/files; parallel calls; free-tier use; re-synth on retake | Env-only key; concurrency ≤2; tier check; cache and lock audio |
| Whisper (`transcribe`) | Whole-track transcription; use word ends as caption ends | Per-cue windows; placement-based VTT |
| Tart | Touch non-owned VMs; auto-prune; boot golden to shoot; localhost assumptions | Namespaced wrapper, `TART_NO_AUTO_PRUNE=1`, clone per take, host gateway IP |
| ScreenCaptureKit recorder | Ad-hoc signing; grant on terminal; record when grant missing | Stable cert app bundle; `recorder_ready` preflight; blank-frame gate |
| ffmpeg | `-ss` before `-i` on VFR; `amix` default normalize; loudnorm TP -1.5 | Normalize CFR first; `normalize=0`; TP ≈ -3.0, gate encoded file |
| GitHub downloads | Assume availability | Retries, sha256, resumable, cached |
| Site wiring | Commit large MP4 and takes | Size gate, LFS or explicit user choice, push guard |

## Performance Traps

| Trap | Symptoms | Prevention | When It Breaks |
|------|----------|------------|----------------|
| Foreground render/session in a time-limited tool call | Killed process, skipped cleanup trap, orphan clone | `run_in_background`, wait for completion notice, PID-only kill | Any render > few minutes; 2-4 min VM sessions are borderline [R] |
| Serial plans on one VM | 11 plans x 25-60 min each | One clone at a time by design (demo lock); batch clips per boot; document expected duration | Series of ≥4 clips [R] |
| Master render at high quality with PNG frames per iteration | Slow review loop | Draft render for review, master once [R] | Videos > ~30 s |
| Raw .mov at 2x HiDPI | GBs per series | Retention policy, cleanup command | After ~5 clips |
| Disk at ~100 GB+ for Tart | Clone/pull failures; auto-prune | Free-space preflight, namespacing, reaper | Second golden or macOS version bump [L] |
| Parallel per-cue TTS | 429s, download races | Pool size ≤2 | Cold cache or free ElevenLabs tier |

## Security Mistakes

| Mistake | Risk | Prevention |
|---------|------|------------|
| API key echoed, in argv, or in a file | Key in transcript/repo (HIGH) | Env-only; scanner with `xi-api-key`; never `-v`/`set -x` |
| Default Tart admin credentials left on SSH | Guest compromise via NAT neighbors (MED) | Key-only auth, `PasswordAuthentication no`, pinned known_hosts [R] |
| Dev server bound to 0.0.0.0 for VM access | Exposes dev data on LAN (MED) | Bind to the VM bridge IP only; tell the user |
| Host Accessibility/Screen Recording granted to the terminal | Every process in that terminal can capture (HIGH) | Dedicated helper app; revoke after use via `tccutil` [R] |
| Real data in frames, captions, metadata | Privacy breach, irreversible once published (HIGH) | Fixture data, OCR leak scan, human review, metadata strip |
| Pushing media to a public repo | Leak, repo bloat (MED) | Push guard, size gate, LFS |
| Unverified downloaded artifacts (models, DMGs, GSAP, music) | Supply chain (MED) | sha256 pins checked before use (owner pins all of these [R]) |
| Running `curl | sh` installers in the per-tool gate | Unreviewed code execution (MED) | Prefer brew/pinned package managers; show the command before confirming |

## UX Pitfalls

| Pitfall | User Impact | Better Approach |
|---------|-------------|-----------------|
| 6+ questions up front | Interview fatigue | Ask 3-4 essential questions (topic, visual mode, voice, length); infer format; defaults visible |
| Per-tool confirm storm | Abandon at step 3 | One summary list with sizes, then individual confirmations |
| Silent 20-min VM bootstrap | Looks hung | Progress lines with expected durations; explicit human checkpoints with exact click paths |
| Voice audition impossible (remote/no audio) | User picks blind | Detect; write WAV paths; offer text-only choice |
| Promise "any app, any OS" | Disappointment on first Wayland or odd app | State supported matrix per mode; mark Linux/Wayland experimental |
| Wrong UI path in instructions | Several rounds of failed Settings clicks (-1743) [R] | Verify every path against source/bundle first |
| Output buried | User can't find deliverables | One dated output dir with MP4, poster, VTT, snippet, CREDITS.md, review.txt, a README of what is where |
| Autoplay-with-sound snippet | Hero appears broken (silent) | Muted autoplay + unmute button snippet |

## "Looks Done But Isn't" Checklist

- [ ] **Render passes `check`:** often missing visual review. Verify a `review.txt` lists every viewed frame image, `leaks:` and `dialogs:` lines.
- [ ] **VM take "ok":** often missing a prompt/notification in the first seconds or a lost input. Verify first-frame scan and per-beat guard log, `scene-exit: 0`, `clone-deleted: yes`, golden checksum unchanged.
- [ ] **Narration synthesized:** often missing mispronunciation checks and timing verification. Verify `phonemes.txt` reviewed, per-cue Whisper offsets within 0.2 s.
- [ ] **Loudness set:** often wrong after AAC. Verify measured LUFS/true peak on the *shipped* MP4.
- [ ] **Poster created:** often contains a pill/card/caption/cursor. Verify manually.
- [ ] **Captions written:** often missing from muted autoplay. Verify `<track default>` renders in a real browser.
- [ ] **Music credited:** often only in the README. Verify credit line in the embed snippet output and `CREDITS.md`.
- [ ] **Fresh-install works:** often only tested with `--plugin-dir`. Verify install from marketplace on a machine/profile without `/brag`.
- [ ] **Tools "installed":** often only on the author's PATH (nvm vs Homebrew node mismatch [R]). Verify `doctor` on a clean profile.
- [ ] **Vertical/square formats:** often just crops. Verify readable text at phone size in frames.
- [ ] **Series clips consistent:** often drift in loudness/voice. Verify per-clip LUFS and same voice/model IDs in manifests.
- [ ] **Raw takes ignored by git:** often not. Verify `git status` clean of `.mov`.

## Recovery Strategies

| Pitfall | Recovery Cost | Recovery Steps |
|---------|---------------|----------------|
| `/brag` update breaks contract | LOW-MED | `doctor` reports diff; fall back to vendored planning prompt; patch references map; tag brag-plus release |
| Plugin disabled by version range | LOW | Widen range or switch to bare dependency; `claude plugin update`; `/reload-plugins` |
| Host grant revoked/re-asked | LOW | Human re-grant; rerun preflight from fresh process |
| Guest replayd prompt in footage | MED | Boot golden, answer prompt, `finish`, update facts date, retake |
| Corrupt Kokoro model | LOW | Delete cache entry, re-download serially with checksum |
| ElevenLabs credits burned / key leaked | MED-HIGH | Rotate key, purge transcripts/files, tighten cache; request credits support |
| Leak published in video | HIGH | Take down, re-encode with new revision, rotate secrets; add pattern to scanner |
| Stale/orphan VM clone or low disk | MED | Inspect then delete via wrapper only; check `tart list`; restore Tart window-frame defaults by hand if killed [R] |
| Lost input during take | LOW per take | Re-run scene; look at guard log; raise warm-up; escalate after N takes |
| Wrong aspect recorded | HIGH (re-shoot) | Re-record at target aspect; reuse script and narration |
| Published asset needs fix | LOW | New revision name, never overwrite [R] |

## Pitfall-to-Phase Mapping

| Pitfall | Prevention Phase | Verification |
|---------|------------------|--------------|
| 1 Checks pass, video wrong | P1 contract; P2-P4 enforce | Delivery refuses without `review.txt` newer than encode |
| 2 Premature generalization | P1 split; P7 acceptance | Both references reproduce via the skill with no owner-path literals (`grep` for `<reference-a>`, `<reference-b>`) |
| 3 Slim auto-switch | P1 | Run on Sonnet 5.5: composition dir exists, `--full` honored, 40 s plan not clamped |
| 4 `/brag`+HyperFrames drift | P1 declare/doctor; P7 CI | Fresh-install test; CI green against latest brag + HyperFrames |
| 5 Host grant on wrong process | P4 | `recorder_ready` fails closed with no grant; stable DR via `codesign -dr -` across rebuild |
| 6 Monthly re-confirmation | P4 | `doctor` prints due dates; first-frame prompt scan |
| 7 Golden is per-app/manual | P4 | `golden status` read-back without AppleScript; facts file fresh |
| 8 Dropped input / retake budget | P4 | Guard log; no-modifier-held assertion; take-count report |
| 9 Linux input/Wayland | P5 (spike first) | 20 s Xorg+xdotool take recorded and frame-reviewed |
| 10 Geometry/aspect | P3 policy; P4/P5 gates | Window 1:1 gate; text legible at 9:16 for the format chosen |
| 11 VFR/sync | P4 + P2 | ffprobe CFR gate; sync gap within gate; dense-frame cursor check |
| 12 Narration timing/mix | P2 | Per-cue offsets ≤0.2 s; loudness gate on encoded file |
| 13 Kokoro env/download/pronunciation | P2 (P1 doctor) | Interpreter assertion; model size+sha; phoneme review artifact |
| 14 Privacy/leaks | P3, P4, P6 | OCR scan result + `leaks:` line; metadata stripped; push guard PASS |
| 15 ElevenLabs | P2 | Tier warning shown; cache hit on rebuild; key absent from logs/files |
| 16 Music attribution | P2, P6 | CREDITS.md and snippet credit present |
| 17 Context bloat/collision | P1, P7 | SKILL.md < ~150 lines; description trigger test; token budget |
| 18 Install gate hangs | P1 | `doctor` run on clean profile with no CLT: no hang, clear message |
| 19 Disk/Tart ownership | P1, P4 | Free-space preflight; wrapper refuses foreign VMs; no leftover clone |
| 20 Web-in-VM | P5 | Playwright default path works; VM path reaches host server via gateway IP |
| 21 Long video/hero | P3, P6 | Snippet muted-autoplay + captions tested in Chrome/Safari; size gates |
| 22 Prose runbooks | P7 | Fresh-agent re-shoot passes |
| 23 Composition rules | P3 | Post-generation lint counts and font/CDN checks |

## Sources

- Owner's retrospectives and runbooks `[R]`: `~/dev/<reference-b>/.planning/RETROSPECTIVE.md`; `~/dev/<reference-b>/video/RUNBOOK.md`; `~/dev/<reference-b>/video/vm/GOLDEN.md`; phase RESEARCH and SUMMARY files under `~/dev/<reference-b>/.planning/milestones/v0.9.0-phases/` (02-RESEARCH pitfalls 1-11, 03-RESEARCH pitfalls 1-13, 04-RESEARCH pitfalls 1-12, 02-01..02-04, 03-01/03-02, 04-01/04-03/04-05/04-06/04-08/04-10 summaries); `~/dev/<reference-a>/RUNBOOK.md`; `~/dev/<reference-a>/.planning/milestones/v4.0-phases/01-foundation/01-01..01-03` and `02-landscape-cut/02-01, 02-02` summaries.
- `/brag` v0.6.0 as installed `[L]`: `$HOME/.claude/plugins/marketplaces/brag/skills/brag/SKILL.md`, `.claude-plugin/plugin.json`, `README.md`, `skills/brag/references/step-3-compose.md`; git tag `v0.6.0`.
- Local measurements `[L]` (2026-11-28): `du -sh ~/.tart` 231 GB; Kokoro model 325,532,387 B and voices 28,214,398 B; system `python3` 3.15.2; `npm view hyperframes` latest 0.9.104, node >=22; Tart 2.41.1.
- [Claude Code: plugin dependencies](https://code.claude.com/docs/en/plugin-dependencies) `[D]` (dependency syntax, cross-marketplace allowlist, tag format, version-mismatch behavior).
- [kokoro-onnx on PyPI JSON](https://pypi.org/pypi/kokoro-onnx/json) `[D]` (requires_python `<3.14,>=3.10`, version 0.6.1, 2026-08-19) and [kokoro-onnx project page](https://pypi.org/project/kokoro-onnx/) `[W]` (manual model downloads).
- [Tart quick start](https://tart.run/quick-start/) `[D]` (25 GB image, Linux requirements, 20 GB prebuilt Linux disk, default 1024x768); [Tart LICENSE (FSL-1.1-ALv2)](https://raw.githubusercontent.com/cirruslabs/tart/main/LICENSE) `[D]`.
- [9to5Mac: Sequoia monthly screen recording prompt](https://9to5mac.com/2024/08/14/macos-sequoia-screen-recording-prompt-monthly/), [TidBITS](https://tidbits.com/2024/08/19/apple-reduces-excessive-sequoia-permission-requests-shifts-to-monthly) `[W]`.
- [ElevenLabs billing](https://elevenlabs.io/docs/overview/administration/billing), [Can I publish content I generate](https://elevenlabs.io/docs/help-center/legal/can-i-publish-the-content-i-generate-on-the-platform), [TTS request/concurrency limits](https://elevenlabs.io/docs/help-center/technical/how-many-text-to-speech-requests-can-i-make-and-can-i-increase-it.md), [rate limiting blog](https://elevenlabs.io/blog/ai-rate-limiting-for-voice) `[W]`; Deepgram comparisons are a competitor `[W, LOW]`.
- [ende.app standard license](https://ende.app/standard-license), [ende.app FAQ](https://ende.app/faq), [filmmusic.io standard license (CC BY 4.0, 2024-08-12)](https://filmmusic.io/index.php/fr/standard-license) `[W, conflicting on whether credit is mandatory]`.
- Wayland input: [semicomplete: xdotool and Wayland fragmentation](https://semicomplete.com/blog/xdotool-and-exploring-wayland-fragmentation/), [GNOME Mutter RemoteDesktop](https://live.gnome.org/Projects/Mutter/RemoteDesktop), [KDE Connect portal-token bug](https://bugs.kde.org/show_bug.cgi?id=479013) `[W]`.
- Skill-listing budget: [Claude Code skill listing budget articles](https://dev.to/rulestack/too-many-claude-code-skills-how-the-listing-budget-decides-which-descriptions-claude-sees-4a6m), [classmethod](https://dev.classmethod.jp/en/articles/claude-code-skill-context-budget/) `[W, LOW; numbers conflict]`.

## Open items needing verification (do not treat as settled)

- Where HyperFrames skills (`hyperframes`, `hyperframes-cli`, `hyperframes-registry`, `media-use`) are installed from on a fresh machine, and whether they can be a plugin dependency.
- Whether the macOS-VM concurrency limit (two) and `tart` auto-prune behavior still hold on Tart 2.41.1 / macOS 27.
- Current ElevenLabs free-tier concurrency and character-to-credit rates; whether the `with-timestamps` endpoint can replace Whisper alignment.
- Kokoro model/voice license wording before shipping a "free for commercial use" statement.
- Tart Linux guest: GPU/frame-rate behavior and an Xorg-based image recipe (spike).
- Whether `screencapture -l <id>` plus a guest-side capture could replace the custom Swift recorder for non-VM modes.

---
*Pitfalls research for: narrated product-demo / hero-video Claude Code plugin (brag-plus)*
*Researched: 2026-11-28*
