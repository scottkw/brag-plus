# Phase 5: Tart VM recording - Research

**Researched:** 2026-11-29
**Domain:** Claude-scripted real-app recording in Tart VMs (macOS guest first, then web-in-VM, then Linux), host ScreenCaptureKit recorder, guest CGEvent input driver, footage post-processing into the Phase 2 narrated pipeline
**Confidence:** MEDIUM-HIGH for the macOS core (a working reference exists and its sources build on this host's toolchain); MEDIUM-LOW for golden-VM generalization, guest grants, web-in-VM and Linux (no reference or only one spike)

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions
### App source
- The app under demo is installed into the VM from a published release (DMG/zip, e.g. a GitHub release), with checksum verification before install (the Reference B way). Building from the repo is out of scope for v1

### Claude's Discretion (owner said "You decide")
- Golden VM setup: guided and Claude-driven. Claude creates the golden from a cirruslabs image, sets display/identity, installs the release over SSH, configures the app and desktop (neutral user name, solid wallpaper, no notifications), and stops ONLY for steps macOS forces a human to click (Screen Recording / Accessibility grants, first-run dialogs that cannot be scripted). Resumable, with explicit human checkpoints; never described as fully automated

### Decided autonomously
- [Safety] Q: "Tart calls" → Selected: "all through a namespaced allowlist wrapper (extend the Phase 1 spike tartw.sh), TART_NO_AUTO_PRUNE=1, no --vnc/--no-graphics, lock + trap cleanup, background sessions" — wrapper script
- [Vertical] Q: "9:16 from footage" → Selected: "relayout of the landscape take by default (Phase 3 decision); native portrait recording optional" — per Phase 3 context
- [Tart version] Q: "Pin" → Selected: "re-verify on the host's installed Tart (2.41.1 at Phase 1) vs 2.42.0 from openai/tools/tart during research; do not auto-upgrade" — research item

### Deferred Ideas (OUT OF SCOPE)
- Building the app from the repo for unreleased demos (v2)

(Phase boundary, verbatim: Claude-scripted demo recording in Tart VMs: guided manual-grant flow with due-date tracking, golden VM per app per macOS version, clone-per-take, CGEvent input driver over SSH, host ScreenCaptureKit window recorder (stable self-signed helper app), frame review with up to ~3 retakes and take-count reporting, constant-30fps normalize and sync gate, composited cursor from the input log, keycap overlays, scripted per-beat zoom, footage-led narration alignment, safe cleanup that never touches VMs the skill did not create. Order: macOS app first, then web app in a browser in the VM, then Linux (experimental per S2 verdict).)
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| SETUP-04 | User is guided through the manual macOS permission grants (Screen Recording, Accessibility) and told when re-confirmation is due | Grants tracker; host Screen Recording belongs to a self-signed helper app (Standard Stack, Pattern 3); guest Accessibility belongs to `sshd-keygen-wrapper` (Pattern 4); due dates from a 30-day policy and the replayd approvals plist (Pitfall 2); guided checkpoint flow (Golden flow H1-H4) |
| VM-01 | User describes a demo in plain words; Claude scripts it, drives a macOS app inside a Tart VM, and records it | Deterministic vs Claude-authored split (Architecture); golden builder, session runner, scene helper library, recon-hold mode (Patterns 1, 2, 5, 6) |
| VM-02 | Frame review, retake failed beats up to ~3 takes, report take count | Per-beat guards, take ledger `takes.jsonl`, review rubric, retake ladder (Pattern 7, Pitfall 5) |
| VM-03 | Record a web app running in a browser inside the VM | Safari on a macOS guest, chrome crop, host reachability, URL-leak rule (Pattern 10) |
| VM-04 | Record a Linux app in a Tart Linux VM (experimental if the spike failed) | S2 recipe, xdotool shim emitting the same log schema, recorder geometry fix, graduation criteria (Pattern 11) |
| VM-05 | Visible cursor composited from the input log | One mapping function, cursor layer inside the transformed wrapper (Pattern 8, Code Examples) |
| VM-06 | Pressed shortcuts shown as keycap overlays | Generic keycap formatter from `key_down` events (Pattern 8) |
| VM-07 | Scripted per-beat camera zoom | Zoom segment math and native-pixel ceiling (Pattern 8, Code Examples) |
| VM-08 | Cleans up its VM clones, never modifies VMs it did not create | Allowlist wrapper plus creation registry, lock, trap cleanup, stub-tart guard tests (Pattern 1, Pitfall 6) |
</phase_requirements>

## Summary

The macOS-guest path is a port, not an invention. Reference B's golden/session/scene machinery (bash `lib.sh`/`session.sh`/`golden.sh`, Swift `record-window` and `demo-input`, ffmpeg `normalize.sh`, Python `build-clip.py`) already works end to end on macOS 27.2. This session compiled both Swift sources on this host's toolchain with no changes (swiftc 6.4.2; `demo-input` came out with `minos 14.0`) [VERIFIED: ran `xcrun swiftc ... -target arm64-apple-macos14.0` and `...macos15.0`, both rc 0]. What does NOT exist anywhere is a user-facing "create a golden for my app" flow: the reference golden was cloned from the app repo's own pre-granted test VM. A generic golden starts from a cirruslabs `vanilla` image, which ships with SSH, auto-login, passwordless sudo and `admin`/`admin`, but with NO Accessibility or Screen Recording grants and with Gatekeeper assessments globally disabled [CITED: macos-image-templates `vanilla-tahoe.pkr.hcl`]. That gap is where the human checkpoints live, and it is the main risk.

The S2 "recorder denied" finding is explained, and neither cause is a code bug. (1) The reused recorder belonged to Reference B, whose GOLDEN.md instructs revoking its grant after the video work; this host's replayd approvals plist now has no entry for that bundle id, and the "cached access record says ok" was a file written 2026-11-09 [VERIFIED: plist read and `ls -la` this session]. (2) The grant is only meaningful if the helper is launched through LaunchServices (`open -g -n -W`), so TCC attributes it to the app and not to the terminal or Claude Code [CITED: reference `lib.sh` comment; Apple forum answer that a CLI tool's responsible code is its parent app]. The S2 "geometry needs per-host tuning" finding is Tart's one shared saved window frame: this host's `tart` defaults still hold `110 0 1600 928 0 0 1710 1074`, exactly the 1600 x 928 window S2 measured for a 1280x720px display [VERIFIED: `defaults export tart` this session]. A 1280x720 guest scaled into a 1600x928 window is still exactly 16:9 content (1600x900), so the recorder should accept any window whose content aspect matches the display and record its real size, instead of demanding width equality.

Phase 5 is two risk bands. Band A (macOS app): recorder + grants, input driver, golden builder, session runner, post-processing, overlays, integration. Band B (web-in-VM on a macOS guest, Linux): additive and separable. Do not describe VM mode as automated anywhere: it needs one-time human grants per golden (guest Accessibility at minimum), one host Screen Recording grant that re-prompts about monthly, and per-scene retakes (the reference needed 8 takes for one clip).

**Primary recommendation:** Port the reference layers nearly verbatim into `skills/brag-plus/` (bash 3.2-compatible VM control + stub-tested allowlist wrapper, Swift helpers built on the user's machine, Python 3.12 stdlib post-processing), generalize only what the reference hard-coded (VM names, bundle ids, app/guest identity, display, the app install recipe), build the golden as a resumable idempotent step list with `golden.json` state and exactly the human checkpoints macOS forces, and keep the scene as Claude-authored bash against a small tested helper library. Split Band B into its own plans at the end so it can move to a 5.1 phase without rework.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Tart VM lifecycle, allowlist, locks, cleanup | Host shell (`vm/*.sh`) | Registry file in plugin data | Tart is a host CLI; safety must hold even if the model errs, so it is deterministic script, never prose |
| Screen capture of the VM window | Host helper app (`RecordWindow.app`) | - | ScreenCaptureKit and the Screen Recording grant live on the host; helper identity keeps the grant stable |
| Input injection | Guest (CGEvent CLI over SSH; xdotool on Linux) | Host orchestrates via SSH | Events must originate inside the guest so the app sees real input; host cursor would pollute the footage |
| Guest identity, hardening, app install | Guest, driven over SSH by host scripts | Human checkpoints for macOS-forced clicks | Per-golden recipe with state file |
| Scene (what to click, when) | Claude-authored bash per run | Helper library (tested) | Demo content is creative and per-app; guards and timing primitives are deterministic |
| Frame review, verdicts | Claude (looks at PNGs) | Scripts extract frames and gate blanks | Lint passed on visibly wrong video three times in the owner's projects |
| CFR normalize, sync gate, crop | Host Python/ffmpeg | - | Pure math on files, unit-testable with synthetic media |
| Cursor, keycaps, zoom, relayout | HyperFrames composition (HTML/GSAP) fed by JSON | Python builder | Same render path as every other visual mode |
| Narration alignment (footage-led) | Python align step | Phase 2 voice stage supplies durations | Footage is never retimed; cues placed on anchors |

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| Tart | host has 2.41.1; latest 2.42.0 (released 17 Nov, `openai/tart`, FSL-1.1-ALv2) | VM runner | Reference runs on 2.41.1. The 2.42.0 notes list no change to clone/run/set/ip/stop/delete flags used here; 2.41.0 is the release that keeps display refit when `tart set` changes other options [CITED: github.com/openai/tart/releases; Formula/tart.rb]. Pin supported range `>=2.41.0`; never auto-upgrade; keep a rollback copy before any upgrade |
| macOS guest image | `ghcr.io/cirruslabs/macos-golden-gate-vanilla:27.2` (macOS 27), `ghcr.io/cirruslabs/macos-sequoia-vanilla:latest` (macOS 15); `macos-tahoe-vanilla` also exists | Golden base | Both names are in this host's OCI cache right now: `tart list` shows `ghcr.io/cirruslabs/macos-golden-gate-vanilla:27.2` (disk 50 GB, size 34 GB) and `ghcr.io/cirruslabs/macos-sequoia-vanilla:latest` (size 30 GB) [VERIFIED: `tart list --format json`]. Package family names (`macos-{golden-gate,tahoe,sequoia,sonoma}-{vanilla,base}`) [CITED: github.com/orgs/cirruslabs/packages]. `vanilla` = clean OS, SSH on, auto-login, `admin`/`admin`, passwordless sudo, Gatekeeper assessments disabled, no TCC grants, no guest agent confirmed [CITED: vanilla-tahoe.pkr.hcl]. Guest macOS must not be newer than the host |
| Ubuntu guest image | `ghcr.io/cirruslabs/ubuntu:24.04` | Linux target (experimental) | Used in S2: 20 GB disk, 2 CPU, 4096 MB, display 1280x720px, `virtio_gpu` + `/dev/dri` present on the stock kernel [VERIFIED: SPIKE-VERDICTS.md S2] |
| Swift toolchain (`xcrun swiftc`) | 6.4.2 on this host | Builds `RecordWindow.app` (`-target arm64-apple-macos15.0`) and `demo-input` (`-target arm64-apple-macos14.0`) on the user's machine | Reference build lines; compiled here in 2.8 s and 4.5 s. Needs Xcode or CLT (`xcode-select -p` prints a path here) |
| ScreenCaptureKit (`SCStream` + `SCRecordingOutput`) | macOS 15+ API | Window capture to `.mov` | Reference recorder; host minimum for VM mode is macOS 15 [CITED: STACK.md; record-window.swift builds with macos15.0] |
| ffmpeg / ffprobe | 9.1 on host | CFR normalize, crop, frame extract, motion-onset sync gate | Reference `normalize.sh`/`frames.sh` recipes |
| HyperFrames | 0.9.104 exact (Phase 1 S1 pass) | Compose and render | `render --video-frame-format png` exists in 0.9.104: help text says "Use png for UI recordings, screen captures..." [VERIFIED: ran `hyperframes render --help` this session] |
| OpenSSH | 10.5p1 on host | Drive guest | `SSH_ASKPASS_REQUIRE=force` is documented in `man ssh` here [VERIFIED: man page line 729-735], so the one-time password bootstrap needs no `sshpass` install |
| bash | 3.2.57 (`/bin/bash`) | VM control scripts | macOS default; reference scripts are 3.2-safe (no `${a,,}`, no associative arrays) [VERIFIED: `/bin/bash --version`] |
| jq | 1.8.x | Parse recorder/Tart JSON in shell | Reference pattern |
| Python | 3.12 skill venv from Phase 2 (stdlib only for these scripts) | normalize, align, builder, tests | Phase 2 convention; unittest with synthetic ffmpeg media |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| `gh` | 2.106.0 here | Download release assets and read GitHub asset `digest` | App-from-release when the source is GitHub; plain `curl` + user-supplied hash otherwise |
| Safari (preinstalled in guest) | guest's | Web-in-VM target | VM-03 |
| xdotool, xorg, openbox, xterm, x11-utils (apt in the Ubuntu guest) | Ubuntu 24.04 archive | Linux desktop + input | VM-04 only; installed cleanly in S2 |
| `security`, `codesign`, `openssl` (system) | system | Self-signed recorder identity in a dedicated keychain | Reference `build-recorder.sh`; use `/usr/bin/openssl` because Homebrew OpenSSL 3 writes PKCS#12 that `security import` rejects without `-legacy` |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Self-signed identity in a dedicated keychain | Ad-hoc signing (`codesign -s -`) | Designated requirement becomes a cdhash; a recompile that changes bits loses the grant. Rejected by CONTEXT ("stable self-signed helper") |
| `vanilla` image | `base` image (Homebrew + Tart guest agent, so `tart exec` works) | `base` adds junk to a "neutral desktop" and the SSH path is needed for Linux anyway. Use `vanilla`; use SSH everywhere |
| `sshpass` for the one-time bootstrap | `SSH_ASKPASS_REQUIRE=force` helper script | No third-party tap dependency. `sshpass` happens to exist on this host but must not be assumed |
| Mutating Tart's shared window-frame default before each run (reference) | Record whatever window opens, derive crop from the recorder's report | The reference trick is proven (3 sessions incl. double SIGINT left it byte-identical) but writes shared state used by VMs the skill does not own, and this host has two foreign macOS VMs running. Default to measure-and-map; use the reset only as a consented fallback when the aspect check fails |
| `tart run --vnc` / `--no-graphics` | - | Forbidden: they remove the window the recorder captures |
| In-guest recording | - | Needs guest TCC plus the guest's monthly replayd re-confirmation; adds failure modes |

**Installation (each step behind its own confirmation, SETUP-02):**
```bash
brew install openai/tools/tart            # formula depends on openai/tools/softnet, requires macOS Ventura+
# images are pulled by `tart clone <ghcr image> <brag-plus name>`; show the size first (about 30-35 GB each on disk)
# Swift: nothing to install if `xcode-select -p` succeeds; otherwise a human installs Command Line Tools (GUI dialog)
```
Never run `swiftc`, `git`, `python3` or `strings` before `xcode-select -p` succeeds: the CLT stubs pop a GUI install dialog that nothing can close (two incidents in the reference).

**Version verification:** `tart --version` printed `2.41.1`; `tart run --help`, `tart set --help`, `tart clone --help`, `tart ip --help`, `tart stop --help`, `tart prune --help` were read this session and every flag used in this document exists [VERIFIED].

## Package Legitimacy Audit

No npm, PyPI or crates packages are added by this phase (HyperFrames, Kokoro and Python tooling are pinned by Phase 2). The external software below is not covered by the `package-legitimacy` seam (npm/pypi/crates only), so provenance is stated per source. Per SETUP-02 each install still gets its own user confirmation.

| Package | Registry | Age | Downloads | Source Repo | Verdict | Disposition |
|---------|----------|-----|-----------|-------------|---------|-------------|
| tart | Homebrew tap `openai/tools` (formula read) | 2022-present | n/a | github.com/openai/tart | n/a (seam not applicable) | Approved; formula fetched and read: v2.42.0, FSL-1.1-ALv2, dep `openai/tools/softnet` [CITED: raw Formula/tart.rb] |
| softnet | Homebrew tap `openai/tools` (formula dependency) | n/a | n/a | github.com/openai | n/a | Approved as Tart's declared dependency; not used by our flags (we use default NAT networking) |
| xorg, openbox, xdotool, xterm, x11-utils | Ubuntu 24.04 archive (apt, inside the guest) | n/a | n/a | Ubuntu | n/a | Approved; installed cleanly in S2 [VERIFIED: SPIKE-VERDICTS S2 "Desktop stack"]. Installed in the guest only, never on the host |
| sshpass | Homebrew third-party tap | n/a | n/a | n/a | n/a | NOT recommended; use `SSH_ASKPASS_REQUIRE=force` instead |

**Packages removed due to [SLOP] verdict:** none
**Packages flagged as suspicious [SUS]:** none

## Architecture Patterns

### System Architecture Diagram

```
User: "demo X in my app"  (/brag-plus, VM mode)
   |
   v
[Interview] --> run.json (mode=vm, app/release, macOS version, display, formats, demo description)
   |
   v
[vm preflight: bp vm doctor]  host macOS>=15, Tart>=2.41, swiftc, disk, running-macOS-VM count < 2,
   |            recorder built + Screen Recording grant (grants.json), golden exists for (app, macOS)?
   |  no golden --> [GOLDEN BUILDER, resumable, golden.json state]
   |                 clone image -> set display -> boot -> SSH identity -> driver -> H1 human: guest Accessibility
   |                 -> neutral desktop -> release download + checksum -> install in guest -> app first-run -> H2..H4
   |                 -> finish: quit app, sync, stop, record config sha256 + grant dates
   v
[facts -> script (cues with anchors) -> voice]  (Phase 2) -> durations.json sizes the scene waits
   |
   v
[RECON session, held clone]  Claude measures windows (CGWindowList via JXA), looks at host snapshots,
   |                         writes scene.sh against the helper library
   v
[SESSION per take, background, lock + trap]
   lock -> preflight -> tart clone golden run -> tart set display (refit off) -> tart run (window, --no-audio)
   -> wait console session -> display gate -> push demo-input -> scene.sh:
        setup (unrecorded) -> rec_start -> beats (di click/key/type + guards + beat markers) -> rec_stop
   -> pull input.jsonl -> trap: stop recorder, sync, tart stop, delete clone, release lock
   |
   v
[REVIEW: frames.py -> contact sheet, 2 fps frames, dense frames per key, blank check; Claude looks -> review verdict]
   fail --> retake (<=3 default, reasons in takes.jsonl; 4th is a user decision)   pass --v
[NORMALIZE: crop title bar+inset from take.json, fps=30 over WHOLE take, then trim/freeze; ffprobe gates; SYNC GATE]
   |
   v
[ALIGN footage-led: cue = anchor + offset; never retime footage; overlap/out-of-window fails]
   |
   v
[COMPOSE (HyperFrames 0.9.104): footage wrapper (zoom/ROI), cursor layer (inside wrapper), keycap pills, captions, VO, music]
   -> check --json -> draft render -> render --video-frame-format png -> Phase 2 encode/review gate/deliver
```

### Recommended Project Structure
```
skills/brag-plus/
├── references/
│   ├── vm-grants.md        # guided grants + due dates (SETUP-04)
│   ├── vm-golden.md        # golden recipe, checkpoints H1-H4, deviations learned
│   ├── vm-scenes.md        # helper library, 2 annotated exemplar scenes, guard rules, retake ladder
│   └── vm-post.md          # normalize, sync gate, overlays, zoom, relayout
├── vm/
│   ├── swift/record-window.swift, demo-input.swift
│   ├── guest/xdotool-shim.sh           # Band B
│   └── assets/cursor.svg, composition.vm.skeleton.html
└── scripts/vm/
    ├── tartw.sh            # generalized allowlist wrapper (extends the S2 spike)
    ├── lib.sh              # locks, ssh/guest, recorder helpers, bash 3.2 safe
    ├── golden.sh           # resumable steps + `status` (no AppleScript)
    ├── session.sh          # clone-per-take + --hold (recon) mode, trap cleanup
    ├── scene-lib.sh        # di, guest, open_wait, beat, guard, rec_start/rec_stop
    ├── build-recorder.sh, grants.sh
    ├── check-guards.sh     # stub-tart offline proof of every refusal
    └── review_take.py, normalize.py, align_footage.py, overlays.py (stdlib)
tests/                      # unittest + synthetic ffmpeg media; stub tart on PATH
```
Names are the planner's to finalize; the shape (bash for VM control, stdlib Python for math, Swift built on the user's machine, nothing stateful under the plugin root) follows Phase 2's layout. Keep the recorder, keychain, SSH keys and `golden.json` under the plugin data dir or a fixed per-user support dir, never under `${CLAUDE_PLUGIN_ROOT}`.

### Deterministic script vs Claude-authored (the split)

| Deterministic, tested, shipped | Claude-authored per run |
|---|---|
| Allowlist wrapper, name regex, flag refusal, registry, lock, trap cleanup | Facts, cue script, narration wording |
| `doctor` preflight, grants tracker and due dates | The recon: reading windows and snapshots of the app |
| Golden step runner, `status`, release download + checksum, SSH hardening, neutral-desktop commands | App-specific first-run handling and app preferences for the golden (`defaults write <bundle id> ...`) |
| Recorder, input driver, `input.jsonl` schema, guest identity gates | `scene.sh`: setup, beats, waits, per-beat guards' expected layouts |
| Frame extraction, blank gate, CFR normalize, sync gate, align, overlay data (cursor/keycaps/zoom) | Frame review verdict, retake decision and what to change, composition layout choices (ROIs, caption placement) |

Do not invent a scene DSL: the reference has six real scenes, all bash, all with app-specific setup (Premature Abstraction rule needs 3 real examples; a DSL built from one app's idiom is the failure case). Ship a documented helper library plus two annotated exemplar scenes. Exemplars should use apps present on every macOS (TextEdit, Finder, Safari) so tests need no third-party app.

### Pattern 1: Generalized allowlist wrapper (VM-08)
**What:** One wrapper, `tartw.sh`, is the only way any script reaches `tart`. Extend the S2 spike [VERIFIED: tartw.sh:6-8,16-20,22-38], quoted:
```bash
NAME_RE='^brag-plus-spike-[a-z0-9-]+$'
OCI_RE='^ghcr\.io/cirruslabs/ubuntu(:24\.04|@sha256:[0-9a-f]{64})$'
--vnc*|--no-graphics|--stacked) refuse "flag $a" ;;
clone)  # tart clone <source> <name>; the target (second argument) must be namespaced
[[ "${2:-}" =~ $NAME_RE ]] || refuse "clone target: ${2:-}"
```
Generalize to: names `^brag-plus-(golden|run)-[a-z0-9-]+$` (lowercase only); `clone` source must match a catalog regex for cirruslabs images (`^ghcr\.io/cirruslabs/(macos-[a-z-]+-vanilla|ubuntu):[A-Za-z0-9._-]+$`, or `@sha256:` form) or an existing allowed golden name; `delete`, `run`, `stop`, `set`, `ip`, `get` check every positional; `list` and `get` read-only. Refuse everything else (`prune`, `push`, `pull` direct, `login`, `exec`, `rename`, `suspend`, `import`, `export`, `create`, `--overwrite`). Always `TART_NO_AUTO_PRUNE=1` (Tart checks only the variable's presence, so never set it to `0` expecting "enabled").

Add what the S2 spike did not need and the reference solved with a fixed deny-list: a **creation registry**. A regex alone cannot prove the skill created a VM (a user could own `brag-plus-golden-foo`). Rule: `delete`/`stop`/`run` on a name require regex AND an entry in the registry written at creation time; `clone` refuses a target that already exists (case-insensitively, because `~/.tart/vms` is case-insensitive APFS, so `BRAG-PLUS-X` collides with `brag-plus-x`) and refuses non-ASCII. Never delete OCI cache entries: they are shared with the user's other VMs (this host's `macos-golden-gate-vanilla:27.2` was the base of its other VMs); report their size and let the user remove them.

Auto-prune facts: `Prune.reclaimIfNeeded` returns immediately when `TART_NO_AUTO_PRUNE` is present; otherwise it only builds candidates from `[try VMStorageOCI(), try IPSWCache()]`, i.e. OCI and IPSW caches, never local VMs [CITED: raw Prune.swift]. `tart clone` limits auto-prune to 100 GB by default via `TART_CLONE_PRUNE_LIMIT` [CITED: raw Clone.swift]. So the harm of leaving auto-prune on is losing cached images other VMs came from, which is why the env var is set on every call.

Respect `TART_HOME` (the reference refuses when it is set because its baseline check hard-codes `~/.tart/vms`; generalize by resolving `${TART_HOME:-$HOME/.tart}` once and using `tart get --format json` instead of reading `config.json` where possible; `tart get` prints `OS`, `Display` (for example `1280x720pt`), `State`, `Running`, `MACAddress`, `CPU`, `Memory`, `Disk` [VERIFIED: ran on the reference VM]; refit state is only in `config.json`, so keep one read-only `config.json` check for it).

Tests: reuse the reference's offline method, quoted [VERIFIED: check-guards.sh:21-24,36-47]: a stub `tart` first on PATH, a temp `HOME`, and every other host command (`open`, `ssh`, `scp`, `defaults`, `xcrun`, `gh`, `ffmpeg`) stubbed to log and fail, with an assertion that each resolves to the stub before any case runs. Cases: foreign names, mixed-name delete, each forbidden flag, clone to existing name, uppercase/Unicode spellings, registry miss.

### Pattern 2: Golden image + clone-per-take + lock + trap (port of reference)
**What:** The golden is never booted for a take. Port `session.sh` and `lib.sh` structure, quoted key lines [VERIFIED: session.sh:27-31,99-100,122; lib.sh:41-51]:
```bash
mkdir "$DEMO_LOCK" 2>/dev/null || die "demo VM busy ($DEMO_LOCK exists)"
trap 'rmdir "$DEMO_LOCK"' EXIT
trap 'exit 130' HUP INT TERM
[ -z "$(vm_state "$RUN_VM")" ] || die "$RUN_VM already exists (a session died mid-cleanup?); inspect it and delete it yourself"
trap cleanup EXIT
vm_tart clone "$GOLDEN" "$RUN_VM"
vm_tart run "$RUN_VM" --no-audio >"$TAKE_DIR/tart-run.log" 2>&1 </dev/null &
```
Keep: atomic `mkdir` lock; a leftover lock or run clone is a RULE 0 stop, not auto-cleaned; cleanup order is recorder SIGINT (an unfinalised `.mov` is unusable) then guest `sync` then `tart stop` then wait on the `tart run` pid then `tart delete` then confirm gone then release lock; second Ctrl-C ignored during cleanup (`trap '' HUP INT TERM`); `session.txt` records `scene-exit`, `clone-deleted`. Generalize names: golden `brag-plus-golden-<app>-<macos major>`, run clone `brag-plus-run-<app>`. Add `--no-clipboard` to `tart run` (harmless privacy) and `caffeinate -d -i` around the scene (a sleeping host leaves `tart ip` empty).

Replace the reference's `pane-baseline` check with the registry plus a golden `config.json` sha256 check before and after a session (the golden must not change), and drop all `<owner-vm-1>*` and app-repo-lock logic.

### Pattern 3: Host recorder as a self-signed app with a stable identity (SETUP-04)
**What:** Port `record-window.swift` and `build-recorder.sh`. Exit codes and statuses quoted [VERIFIED: record-window.swift:7-8]:
```
// Exit codes (direct runs; `open -W` drops them, so callers read the report):
//   0 ok, 64 usage, 77 denied, 65 window-count, 66 geometry, 70 error.
```
`open -W` drops exit codes, so every result is read from the `--report` JSON (`status`: `ok`, `usage`, `denied`, `window-count`, `geometry`, `error`, `recording`). The grant check, quoted [VERIFIED: record-window.swift:150-152,251-255]:
```swift
guard CGPreflightScreenCaptureAccess() else {
    finish(77, "denied", "Screen Recording is not granted to RecordWindow (System Settings > Privacy & Security)")
if requestAccess {
    if CGPreflightScreenCaptureAccess() { finish(0, "ok") }
    _ = CGRequestScreenCaptureAccess()  // adds RecordWindow to the Screen Recording list, switched off
```
Build and sign, quoted [VERIFIED: build-recorder.sh:61,74-79]: `xcrun swiftc -O -swift-version 5 -target arm64-apple-macos15.0 -o "$tmp/RecordWindow" ...`, `codesign --force --timestamp=none --keychain "$KC" --sign "$IDENTITY" --identifier "$BUNDLE_ID" "$APP"`, then gate that `codesign -d -r-` prints `designated => identifier "<id>" and certificate leaf = H"<40 hex>"` (a `cdhash` line means the identity was not used and the grant would not survive a rebuild).

Generalize: pick one neutral bundle id and keep it forever (TCC keys on it plus the certificate leaf); per-user certificate generated once (RSA 2048, `codeSigning` EKU, `/usr/bin/openssl`), imported with `security import ... -T /usr/bin/codesign` and `security set-key-partition-list -S apple-tool:,apple:,codesign:`; keychain never added to the search list (assert the list is unchanged, as the reference does); rebuild only when the source hash changes; if the keychain is deleted the identity changes and the grant must be redone (say so). Security note to ship in the reference doc: any process running as the user can sign as the recorder and capture the screen without a prompt, because the keychain password sits in a user-readable file (reference GOLDEN.md "Recorder signing key"); ship a teardown command (`tccutil reset ScreenCapture <bundle id>`, delete keychain and identity, remove the app).

Recorder changes for the skill (all derive from S2 evidence):
1. Replace the strict width-equality geometry gate with: window content aspect equals display aspect within 1 px, record at the window's real pixel size, and report `window_frame_pt`, `titlebar_pt`, `scale`, `output_px`, `titlebar_px` as the reference already does. The reference gate was `guard f.width == CGFloat(displayW), titlebar >= 16, titlebar <= 80` [VERIFIED: record-window.swift:185]. A 1280x720px Linux display in a 1600x928 window passes the aspect rule.
2. Add a one-frame snapshot mode (or document a 1-second take plus `ffmpeg -frames:v 1`) so Claude can see the guest during golden checkpoints with only the host grant.
3. Read-only grants command: launch via `open -g -n -W <app> --args --request-access --report <abs path>` (all paths absolute, LaunchServices starts it with cwd `/`).
4. Warn when `output_px.w` is below the output canvas width (a non-Retina main display yields a 1x capture; assumption A6).

The host minimum is macOS 15. The guided flow is: run the request, status `denied` on first run is expected (it adds the app to the list switched off), open the Screen Recording pane, tell the user exactly what to toggle and to pick "Later" at any Quit & Reopen prompt, poll the request every few seconds from fresh processes (a fresh process sees the new state), record `granted_on` in `grants.json`.

### Pattern 4: Guest input driver over SSH (macOS), log schema
**What:** Port `demo-input` (Swift, built `-target arm64-apple-macos14.0` so the guest's dyld always accepts it, pushed to the guest each session). Posting works because the SSH-spawned process's responsible process is `sshd-keygen-wrapper`, which needs **Accessibility in the guest** (reference GOLDEN.md: "sshd-keygen-wrapper was confirmed to hold Accessibility"). Guards, quoted [VERIFIED: main.swift:126-133]:
```swift
guard computerName == "<owner-vm-5>", FileManager.default.fileExists(atPath: home.appendingPathComponent(".<owner-vm-5>").path) else {
    fail("refusing: not the <owner-vm-5> guest", 2)
guard CGPreflightPostEventAccess() else {
    fail("sshd-keygen-wrapper lacks Accessibility in the guest (AXIsProcessTrusted: \(AXIsProcessTrusted()))", 3)
```
Generalize the two literals to the brag-plus guest marker (ComputerName plus a marker file) so the driver never posts on the host. Exit codes [VERIFIED: main.swift:12]: 0 ok, 64 usage, 2 not the demo guest, 3 no PostEvent access.

Input-hygiene invariants already in the reference and required by Pitfall 8 (keep them all, quoted where short) [VERIFIED: main.swift:185,242-255,269]: flags set on every event (`e.flags = flags`); keyUp posted with no flags (`let posted: CGEventFlags = down ? flags : []`); 60 ms hold between key down and up (`if down { usleep(60_000) }`); typed text posts `e.flags = []`; a 60 Hz eased pointer path with the last step landing exactly on target; window-under-pointer fields set on clicks and drags. App-specific quirks stay out of the driver (for example the reference's arrow chords carrying `fn` is a Reference B quirk, passed by the scene as `fn`).

`input.jsonl` schema (one JSON object per line, guest clock; Python/Align read only this, never the driver) [VERIFIED: main.swift:153-160,186-200,216,242-258,281-284]:
```swift
r["ev"] = ev
r["wall"] = Date().timeIntervalSince1970
r["mono_ns"] = now()
let names: [CGEventType: String] = [.mouseMoved: "move", .leftMouseDown: "down", .leftMouseDragged: "drag", .leftMouseUp: "up"]
emit(down ? "key_down" : "key_up", ["key": code, "name": name, "flags": posted.rawValue])
emit("type", ["text": text, "enter": enter, "cps": cps])
emit("wait_start", ["s": s])
emit("cmd", ["argv": argv])
```
Mouse events add `x`, `y`, `flags` (and `window` when set), in guest global points, origin top-left.

Additions the skill needs (small, deterministic): a `state` subcommand printing held modifiers (`CGEventSource.flagsState`, assumption A12) so every beat can assert "no modifier held"; a `check` subcommand returning 0/3 for PostEvent access (used by the golden's H1 verification); no in-take retry of a lost input (a retry shows as a visible double action; abort and retake).

Dropped-input mitigation (the reference's single most valuable pattern): after each beat, a guard asserts expected guest state from read-only sources that raise no TCC prompt (layer-0 window list via `osascript -l JavaScript` calling `CGWindowListCopyWindowInfo`, frontmost app, window count, window bounds within tolerance) and stops the take with a distinct exit code. The reference took up to 8 takes for one clip with a budget of 3; report take count and cost per take, make exceeding the budget a user decision.

### Pattern 5: Golden builder: resumable, idempotent, honest about humans
**What:** `golden.sh run` executes the next incomplete step; every step has a `check` that reads real state (idempotent) and writes `golden.json` (`steps[]`, `grants[] {what, granted_on, next_due}`, base image digest, macOS version, display, app name/version/sha256/TeamID, tart version, config sha256). `status` reads everything back without AppleScript (reference `status_lines` pattern: no AppleScript so it never raises an Automation prompt). If the plugin data dir is wiped the golden is still recoverable from VM name + guest marker; treat `golden.json` as a cache of facts, not the only copy.

| # | Step | Automated? | Notes |
|---|------|-----------|-------|
| 0 | Preflight | yes | host macOS >= 15 and >= guest; Tart >= 2.41.0; `xcode-select -p`; free disk (image size x2 + 20 GB headroom, A9); running-macOS-VM count (see Pitfall 3); recorder grant; no existing name collision |
| 1 | Clone image to `brag-plus-golden-...` | yes (confirm size first) | pull is about 30-35 GB; progress is long, so run in background and poll |
| 2 | `tart set <golden> --display 1280x720pt --no-display-refit` | yes | macOS units default to points (guest sees 2560x1440 Retina); set only while stopped |
| 3 | Boot under lock, wait for console session | yes | `tart run --no-audio`, window opens on the host; `tart ip --wait 180`; ready = `who | grep -q console && pgrep -x Finder` |
| 4 | SSH identity | yes | one-time bootstrap with the public default password via `SSH_ASKPASS_REQUIRE=force` (the password `admin` is the image's published default [CITED: vanilla-tart template], not a secret; never write it into logs); per-golden ed25519 key (0600, 0700 dir), regenerate guest host keys and pin the new one in a private `known_hosts` with `HostKeyAlias`, `authorized_keys` reduced to that key, `/etc/ssh/sshd_config.d/000-brag-plus.conf` with `PasswordAuthentication no` and `KbdInteractiveAuthentication no` (`000-` because sshd keeps the first value read), `sshd -t`, then PROVE the refusal: a no-key login must fail with `Permission denied (publickey).` (reference `identity()`); neutral names via `scutil` (ComputerName, HostName, LocalHostName) and a marker file |
| 5 | Driver push + verify | yes | per session, sha256 check |
| **H1** | **Guest Accessibility for `sshd-keygen-wrapper`** | **HUMAN** | Chicken-and-egg: nothing can click until this exists. The user toggles it in System Settings inside the VM window (admin password: the public default). Verify with `demo-input check` over SSH (exit 0). After H1, Claude can click the rest by scripted input using host snapshots |
| 6 | Neutral desktop | yes (Claude-driven clicks where scripting fails) | see list below; some items raise an Automation prompt (**H2**: "Allow" clicks, batched in one consent queue like the reference) |
| 7 | App install from release | yes | see Pattern 6 |
| 8 | App first run and preferences | Claude-driven; **H3** for first-run dialogs or app grants that cannot be scripted; **H4** if the app itself needs guest Screen Recording | the guest's monthly replayd re-confirmation matters only if the app captures the screen |
| 9 | Finish | yes | quit app by AppleEvent (not a hotkey for menu-bar apps), `sync`, `tart stop`, wait for the `tart run` pid, `state == stopped`, golden config sha256 recorded |

Neutral desktop settings that worked on 27.2, quoted [VERIFIED: golden.sh:264-273] and GOLDEN.md "App setup":
```bash
sudo -n defaults write /Library/Preferences/com.apple.SoftwareUpdate "$k" -bool false
sudo -n dscl . -create "/Users/$(id -un)" RealName Demo
grep -qxF "PROMPT='%1~ %# '" ~/.zshrc 2>/dev/null || printf '%s\n' "PROMPT='%1~ %# '" >>~/.zshrc
```
plus `com.apple.WindowManager` `StandardHideWidgets` and `StageManagerHideWidgets` true, `com.apple.dock show-recents false`, Do Not Disturb on with no end time (scripted Focus-menu clicks; fragile per macOS version), solid wallpaper PNG generated on the host with ffmpeg `color=c=0xE6E6E2:s=3200x1800,format=rgb24` (the default yuv path rounds E6E6E2 to E5E6E1) and set through System Events. macOS 27 keeps re-writing some Software Update keys (`AutomaticCheckEnabled` could not be held at 0) and the wallpaper set via System Events failed with -609 once; the read-back decides, not the call's return. Untried, flagged A8: set the wallpaper with an `NSWorkspace` helper run via `sudo launchctl asuser <uid>` (avoids the Automation prompt entirely).

Guest hygiene rules from the reference (Pitfall 7): never use `python3`, `git`, `strings` in the guest unless CLT exists (the stub opens an uncloseable GUI dialog); read JSON on the host with `jq`; `system_profiler SPDisplaysDataType` returns an empty list in the macOS 27.2 guest, so read the display through AppKit (`NSScreen` via JXA, printing `UI Looks like` and `Resolution`).

### Pattern 6: App from a published release with checksum (locked decision)
**What:** Download on the host into a fresh empty directory (downloaded files are untrusted), verify, `scp` into the guest, verify again inside the guest, mount the DMG ONLY inside the guest (the host never opens it). Reference rule, quoted [VERIFIED: golden.sh:170-171,181-186]:
```
# T-02-07: the DMG must agree with the release .sha256, the pinned hash, GitHub's asset digest and the pinned size
# before anything reaches the guest.
if [ "$check" != "$DMG: OK" ] || [ "$computed" != "$DMG_SHA256" ] || [ "$digest" != "$DMG_SHA256" ] \
    || [ "$size" != "$DMG_SIZE" ]; then
```
Generalize: inputs are `owner/repo` plus tag plus asset pattern (or a direct URL). Required agreement: computed sha256 equals the sidecar `.sha256` file (when the release has one) AND equals GitHub's asset `digest` (from `gh release view --json assets`, field `digest` as `sha256:<hex>`) when available. When neither exists, show the computed hash and require explicit user confirmation, then pin it in `golden.json` (trust-on-first-use, recorded, never silent). State the limit honestly: a checksum from the same release page does not defend against a compromised release; the pin plus the Developer ID TeamID recorded on first install is what detects a later swap.

Install in the guest (DMG or ZIP in v1; PKG optional): reference commands, quoted [VERIFIED: golden.sh:244-247,251-253]: `hdiutil attach -nobrowse -readonly -mountpoint /tmp/<fixed> "$DMG"`, `ditto /tmp/<fixed>/App.app /Applications/App.app`, `hdiutil detach`, `lsregister -f`, then `sudo -n tccutil reset All <bundle id>` and `tccutil reset All <bundle id>` so grants from another signature cannot leave a stale state. `hdiutil` prints a deprecation notice on 27.2 but works. Because `vanilla` disables Gatekeeper assessments globally, `spctl -a` is meaningless there; verify with `codesign --verify --deep --strict` and compare `TeamIdentifier` and `Identifier` from `codesign -dv` (the reference's `status_lines` reads exactly these). Files copied with `scp` carry no quarantine attribute. Disable the app's own auto-updater in the golden (Sparkle-style `SUEnableAutomaticChecks` is an assumption, A11).

### Pattern 7: Session, recon-hold, takes, review, retake ladder
**What:** Background everything long: sessions and renders run with `run_in_background` and Claude waits for the completion notice, because a foreground tool call with a shorter limit gets killed and a killed `session.sh` skips its cleanup trap. Never kill by name (`pkill node`, `killall`): stop by PID. Backgrounded guest processes must redirect all three streams (`>/dev/null 2>&1 </dev/null &`): S2 left an SSH session attached to backgrounded xterms after the VM was deleted.

Add a **hold mode** (`session.sh --hold`, no reference): the same lock, preflight, clone and trap, but the clone stays up for an idle-timeout (default 20 min) or a stop file, so Claude can run `guest`, `di`, window listing and snapshot commands across many tool calls while authoring the scene. The reference authored scenes by repeated 2-4 minute full sessions; hold mode is the fast loop, with full sessions as the fallback if the hold design misbehaves. It must be stub-tested like everything else, and a leftover clone after a hold remains a RULE 0 stop.

Scene library (`scene-lib.sh`, sourced by Claude-written scenes): `guest`, `guest_put/get`, `di` (each argument quoted with `%q`, nothing eval'd), `open_wait`, `windows`/`expect` (measured bounds, never assumed), `rec_start`/`rec_stop` (JSON-report based, exit paths as in the reference `lib.sh:159-189`), `guard` (abort the take with a distinct exit code), and new `beat NAME` / `beat_end NAME` markers that append to a **host-clock** `beats.jsonl`. Host-clock beat markers give narration anchors (`beat:<name>`) that need no guest-clock reasoning; the guest `input.jsonl` stays the source for cursor, keycaps and the sync gate. Order of work in a run, per ARCHITECTURE.md: facts, script, voice (durations), then the scene, with scene waits sized from cue durations plus 0.3 s (the footage is fitted to the narration, never retimed).

Review (VM-02): script extracts 2 fps frames at 900 and 390 px wide, a contact sheet, every frame from -0.5 s to +1.5 s around each key press, and a blank-frame count (`signalstats` YMAX below 40 at 2 fps), exactly the reference `frames.sh` method; Claude then looks at the images and writes a verdict recording `take: N of M`, dialogs/notifications/Tips banner/permission prompt (none), each beat visible, cursor never parked on a subject, plus reasons on failure. The take ledger `takes.jsonl` is the source of the "take count" in the final report. Retake ladder: guard trip -> read output -> new take; same beat failing 3 times -> change the scene (waits/layout), not loop; sync gap or leftover clone -> RULE 0.

### Pattern 8: Post-processing: normalize, sync gate, cursor, keycaps, zoom, relayout
**Normalize before trim (Pitfall 11).** SCK emits frames only when pixels change, so the `.mov` is VFR. Quoted [VERIFIED: normalize.sh:45-48]:
```
# fps=30 over the whole take before trim: an input seek on the VFR take shifts start_time (RESEARCH Pitfall 2).
ffmpeg -nostdin -v error -y -i "$M" -vf \
    "$crop,fps=30,trim=start=$IN:end=$OUT,setpts=PTS-STARTPTS,tpad=start_mode=clone:start_duration=$HEAD:stop_mode=clone:stop_duration=$TAIL,format=yuv420p" \
    -c:v libx264 -preset medium -crf 14 -g 30 -bf 0 -colorspace bt709 -color_primaries bt709 -color_trc bt709 -an "$O"
```
Gate with ffprobe: size, `30/1` for both rates, `start_time == 0`, frame count equals `(head + span + tail) * 30`. `trim_in`, `trim_out`, `tail_freeze` are whole multiples of 1/30 s. Crop geometry comes only from `take.json` (no defaults): `crop=$W:$H:0:$TB` (title bar from `titlebar_px`), then an optional inset crop to a 16:9 box. Required `take.json` keys, quoted [VERIFIED: normalize.sh:24-25]: `.status == "ok"` and `.output_px.w`, `.output_px.h`, `.display_pt.w`, `.display_pt.h`, `.scale`, `.titlebar_px`, `.first_frame_wall` all numbers. Port to Python so the mapping and gates are unit-testable on synthetic media; keep the crop chain identical between `frames` and `normalize`.

**Sync gate (a failure is a stop-and-investigate condition, never a widened gap).** The scene declares one anchor event (`event`, `n`, `max_gap`) that produces visible motion; the first visible motion after the n-th such event logged after `first_frame_wall` must come 0 to `max_gap` s later. Motion onset method, quoted [VERIFIED: normalize.sh:71-75]: `crop=...,scale=320:180,format=gray,tblend=all_mode=difference,signalstats,metadata=print:key=lavfi.signalstats.YAVG:file=-` then the first sample after `anchor - 0.2` with YAVG above 0.2. The reference measured 0.006 s on a drag; app animations lag input by 0.3-0.6 s (Reference B's camera move), so `max_gap` is per beat type, set from measured takes. Use only `first_frame_wall` as take time zero (mixing it with `started_wall` shifted the cursor by a beat). NTP keeps guest and host within milliseconds in the reference; do not add an offset-measurement step in v1, rely on the gate, and add a `clock` probe only if the gate trips repeatedly (A13).

**One mapping function** (reference `build-clip.py:73-96`): take time `t = wall - first_frame_wall (+ sync_offset, always 0)`, composition time `= FOOTAGE_START + head_freeze + (t - trim_in)`; guest point to footage pixel `(scale * x - inset, scale * y - yoff)`. Every logged event passes through it, nowhere else.

**Cursor (VM-05).** SCK records with `cfg.showsCursor = false` [VERIFIED: record-window.swift:200] and the guest cursor is not in the capture, so composite one: an arrow SVG layer positioned by one GSAP `to` per logged mouse sample, `ease: "none"` (the driver already eases at 60 Hz), starting at the last position logged before `trim_in`, equal-time samples collapsed. Hidden before the footage starts. Put the cursor layer INSIDE the same transformed wrapper as the video, in footage-pixel coordinates, so zoom and relayout transforms carry it with no per-frame recomputation. The composited cursor is always an arrow (the real one becomes an I-beam over text): accept it, and make the Linux/X cursor invisible in the guest if it shows (A14).

**Keycaps (VM-06).** One pill per `key_down` (and per modified mouse down that the scene labels), faded in and out over 150 ms, held 1.2 s, steps merged so one pill shows at a time. The reference looked chords up in an app-specific "Appendix A" table; generically derive text from flags and key name: modifiers in macOS canonical order (control, option, shift, command) from the `CGEventFlags` bits the reference maps (`0x40000` control, `0x80000` option, `0x20000` shift, `0x100000` command, `fn` `0x800000`), key names from the log (`period` to `.`, arrows to arrows, letters uppercased), bare keys only for a short list (arrows, return, escape, tab). Allow a scene-supplied label override per key. Unknown flag bits stop the build rather than render a wrong pill. Render glyphs in a face that has them (the reference verified "every glyph in the Menlo face, no tofu box"); put "no tofu" in the review checklist. Position per clip (`top` or `bottom`), never over the beat's subject, bottom 20% free for captions.

**Zoom (VM-07).** The reference supports one zoom with `{scale, in, out, target_pt}`. Generalize to a list of non-overlapping segments, one per beat that asks for it. Clamp so no edge shows (quoted [VERIFIED: build-clip.py:290-291]): `x = min(max(OUT_W / 2 - s * cx, OUT_W * (1 - s)), 0)` and the same for y; tween `scale, x, y` over 0.8 s `power2.inOut` in and out. Never exceed the native-pixel ceiling: with 2528 px of source across a 1920 canvas the ceiling is 1.317x (reference), in general `source_px_width / canvas_px_width_of_the_shown_region`. Put the transform on a wrapper div around the video, not on the timed media element (Phase 4 decision; the reference tweened `#take` directly under 0.7.5). Confirm with `hyperframes check --json` on 0.9.104 in the first composition task (A5).

**Relayout for 9:16 and square (Phase 3 decision).** Default is relayout of the landscape take, never a center crop (a 16:9 capture center-cropped to 9:16 keeps about 32% of the width). Per-beat `roi` (guest points) comes from the scene; the portrait template shows one ROI at a time scaled to the canvas width with the caption area below, optionally stacked panels at Claude's discretion. Same footage file, same wrapper-transform mechanism, same cursor-in-wrapper rule; keycaps and captions live in canvas space inside the Phase 3 safe areas. Native portrait recording is the optional alternative: set a portrait guest display before recording; for macOS guests that means a portrait `tart set --display` (A15, untested) and the window must still fit the host screen.

**Footage-led alignment.** Policy from ARCHITECTURE.md: `videoEnd = lead-in + trimmed footage (+ tail)`, each cue placed at its anchor plus offset, overlap or out-of-window fails the build, footage never retimed. Anchor names from the architecture contract [VERIFIED: ARCHITECTURE.md:140]: ``(`start`, `beat:2`, `shot:3`, `cmd:6`, `down:1`, `key_down:1`, `zoom_in`)``; VM mode uses `start`, `beat:<n or name>`, `cmd:N`, `down:N`, `up:N`, `key_down:N`, `zoom_in`. Fix order when a cue does not fit: cue offset, then `tail_freeze`, then scene waits and a new take. Reuse Phase 2's intro (first cue after `INTRO + 0.15`) and its per-cue Whisper words and ducking lanes unchanged. Render with `--video-frame-format png`; render in the background; `hyperframes render` waits on a render lock by default (renders side by side starve each other).

### Pattern 9: Grants tracker and re-confirmation due dates (SETUP-04)
**What:** `grants.json` stores `{what, scope: host|guest, granted_on, next_due}`; `bp vm doctor` prints days left and blocks shoots inside a safety window rather than discovering it in frame review. Two sources of truth for host due date, use both:
- Conservative default: `granted_on + 30 days`.
- Read-only hint: `~/Library/Group Containers/group.com.apple.replayd/ScreenCaptureApprovals.plist` is readable by an ordinary process here and holds, per bundle id, `kScreenCaptureApprovalLastAlerted`, `kScreenCaptureApprovalLastUsed`, `kScreenCapturePrivacyHintDate` and `kScreenCapturePrivacyHintPolicy` plus `kScreenCaptureAlertableUsageCount`; policy values seen on this macOS 27.2.1 host are `2592000` (30 days) and `7776000` (90 days), and the hint date equals last-alerted plus the policy [VERIFIED: plist read this session; per-app values deliberately not copied here]. There is no entry for a bundle id until the OS has tracked it (this host has none for the old Reference B recorder). Treat the plist as a hint with the 30-day fallback, because its format could change per macOS release.
- Guest: the same plist lives in the guest and matters only when the demoed app captures the screen (reference: replayd answered 2026-11-09, next due 2026-12-09). Check a clone's first frames for the prompt before every take regardless.
- macOS 15.1 reduced re-prompt frequency for regularly used apps [CITED: macrumors.com 2024-10-07], so 30 days is an upper bound on how often, not a promise.
- Host Accessibility is NOT needed by the host (all input posts in the guest). Tell the user honestly: host Screen Recording (monthly), guest Accessibility (once per golden), plus whatever the demoed app needs.

### Pattern 10: Web app in a browser in the macOS guest (VM-03)
**What:** A golden variant with no app install; Safari is preinstalled and the `vanilla` image already ran `safaridriver --enable` [CITED: vanilla-tahoe.pkr.hcl], but drive the page with the CGEvent driver (real cursor, real clicks, same log schema), not WebDriver, so cursor/keycap/zoom machinery is shared. Navigate with `open -a Safari <url>`.
- Reachability: the guest's `localhost` is the guest. A host dev server must bind `0.0.0.0` and be reached at the router IP from `netstat -nr | awk '/default/{print $2; exit}'` inside the guest, only on default NAT networking [CITED: tart.run/faq]. Tell the user it exposes the server to the VM subnet. Default recommendation: a deployed URL the user already has, since the guest has internet. No in-guest servers (no `python3` without CLT, no node).
- Privacy: Phase 2's owner rule says never show URLs. The address bar and Safari's hover status bar show them, so crop the browser chrome in `normalize` with a measured `crop_top_px` (measure once at golden time from a snapshot), keep the status bar off, and let the Phase 4 leak scan check the result. Pre-seed Safari (first-run dialogs, default-browser, tips) in the golden; Safari's labels move between macOS versions and some Safari consents need the admin password sheet where unicode key events do not reach (the reference QA had to use real key codes).
- Host-side Playwright capture remains the cheap alternative for web apps (Phase 4); the VM path exists for real OS chrome or isolation.

### Pattern 11: Linux guest, experimental (VM-04)
**What:** S2's recipe worked up to X and scripted input; the recorder was the blocker. Recipe: `ubuntu:24.04`, `apt-get install xorg openbox xdotool xterm x11-utils`, start X over SSH with `xinit openbox-session -- :0 vt1 -ac` (no console login needed), display set in pixels, `xdotool` beats [VERIFIED: SPIKE-VERDICTS S2]. Input shim: a thin wrapper emitting the SAME `input.jsonl` schema (a single chained `xdotool` invocation can carry an eased `mousemove ... sleep 0.016 ...` sequence; log timestamps are then scheduled, not measured per event, so the Linux sync gate tolerance is looser, A16). Keep Wayland unsupported.
- Geometry (now explained): Tart window size in points equals the display's width/height numbers regardless of `pt`/`px` [CITED: Run.swift `WindowGroup(vm!.name)` and `.frame(...display.width...)`; consistent with S2's 1600 x 928 pt window for a 1280x720px display on a host whose saved frame is 1600x928]. On a Retina host a 1280x720px Linux display is upscaled about 2x in the capture (soft but readable). Pick the largest 16:9 whose window (display + title bar) fits the host's visible screen (this host: 1710 x 1074 pt visible, so 1600x900 fits and 1920x1080 would be clamped), measured by `NSScreen`, never assumed.
- Linux VMs do not count against Apple's two-macOS-VM cap [CITED: Apple DTS reply in developer.apple.com/forums/thread/845455], so a Linux take can run beside two foreign macOS VMs; S2 did exactly that.
- Graduation from "experimental": a 20 s take recorded with the new recorder and reviewed with no black frames, a repeat from a clean clone with no manual console step, and the cursor behavior known. Until the owner says otherwise it ships labeled experimental regardless, never worded as supported.

### Anti-Patterns to Avoid
- **Launching the recorder directly from the Bash tool.** The grant then attaches to the terminal or Claude Code. Always `open -g -n -W` the app.
- **Trusting a cached `access.json`.** It was the stale file in S2. Always re-request.
- **`ssh`/`tart` calls built by string concatenation from user text.** Arrays and `%q` only.
- **A scene DSL, or abstracting the input schema further.** Two drivers (macOS, X11) are two examples, not three; keep the Linux shim thin.
- **Silent fallbacks** (`|| echo ok`, `or {}` in Python): a hard failure here is the informative one.
- **Auto-fixing a leftover clone, lock, or sync gap.** RULE 0: report and ask.
- **Retiming footage to fit narration.** Fix offsets, then freezes, then retake.
- **Naive center crop for 9:16.** Relayout.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Per-guest key management | Custom key exchange | `ssh-keygen`, OpenSSH `StrictHostKeyChecking=yes` + private `known_hosts` + `HostKeyAlias`, `SSH_ASKPASS_REQUIRE=force` for the one-time bootstrap | Host-key pinning and refusal checks are subtle; the reference proved the recipe |
| Password-free bootstrap | `sshpass` install | OpenSSH askpass | One less third-party dependency |
| Checksum agreement | Ad hoc hash compare | `shasum -a 256 -c` plus GitHub asset `digest` plus pinned value | Reference agreement matrix |
| DMG handling | Custom image parser | `hdiutil attach -nobrowse -readonly -mountpoint` + `ditto` inside the guest | Isolation and correctness |
| VFR to CFR, crop, trim, freeze | Frame-level Python | ffmpeg `fps=30,trim,setpts,tpad` chain | Reference-proven; `-ss` before `-i` on VFR input shifts `start_time` |
| Motion onset | Pixel diff code | ffmpeg `tblend` + `signalstats` | Reference sync gate |
| Atomic lock | PID files | `mkdir` | Atomic on APFS, no stale-PID logic |
| Window geometry in guest | AX scraping | `CGWindowListCopyWindowInfo` via JXA | No TCC prompt; AX/System Events raise Automation prompts |
| Key code table | Hand-typed codes | Carbon `kVK_*` constants (reference imports `Carbon.HIToolbox`) | Layout-correct |
| Code signing identity | Shipped certificate | Per-user generated cert in a dedicated keychain, `codesign` | Cannot ship a private key; TCC needs a stable DR |
| Composition, render, captions | Own renderer | HyperFrames 0.9.104 + Phase 2 encode/review/deliver | Same gates for every mode |

**Key insight:** every piece that "looks simple" in this phase (a lock, a checksum, a pointer path, a crop) has an edge case the reference already paid for; port with the reference's comments, not a clean-room rewrite.

## Runtime State Inventory

Not a rename/refactor phase. Greenfield additions only. Note one state item the skill creates and must account for: Tart's shared saved window-frame default (see Pitfall 4), the recorder keychain/identity, per-golden SSH keys, `golden.json`, `grants.json`, the creation registry, and take directories. Each needs a documented teardown (the reference's "After the video work" section is the model).

## Common Pitfalls

### Pitfall 1: Recorder "denied" that is not a code bug (S2)
**What goes wrong:** `status: denied` before any window check. **Why:** stale or reset grant for a different helper; or the helper launched in a way that makes the terminal the responsible process. **How to avoid:** brag-plus builds its own helper with its own bundle id, always launches it through `open`, re-requests access every time, and treats `denied` as a guided checkpoint with the exact Settings path. **Warning signs:** 0-byte `.mov`, all-black frames, session dying at `window-count`. Gate on a non-empty `.mov` and non-blank first frames so a missing grant never yields a "successful" black take.

### Pitfall 2: Monthly re-confirmation lands mid-shoot
**How to avoid:** Pattern 9 due dates; run `--request-access` immediately before each session; first-frame prompt check on every take; scripted "re-answer the golden" routine for the guest prompt (boot golden, Allow click by CGEvent at snapshot coordinates, finish). **Warning signs:** a system dialog in the first seconds; yesterday's shoot works, today's does not, no code changed.

### Pitfall 3: Two-macOS-VM cap on a busy host
**What goes wrong:** the third macOS VM fails to start. This host has two foreign macOS VMs running right now (`tart list` shows `<owner-vm-3>` and `<owner-vm-4>` as `running`), so a macOS golden or take cannot start here until the owner stops one [VERIFIED: `tart list --format json`]. **Why:** Virtualization enforces the cap for Mac VMs (`VZMacPlatformConfiguration`), not Linux [CITED: Apple DTS, forums thread 845455]; Tart catches `VZError` `virtualMachineLimitExceeded` and appends "(other running VMs: ...)" to the error [CITED: raw Run.swift]. macOS 27's EULA still says up to two additional instances; no change found [CITED: same thread]. **How to avoid:** preflight by listing running VMs (`tart list --format json`, then `tart get <name> --format json` for each running one to read `OS`, which the list output leaves null) and stopping with the names, NEVER stopping a VM the skill did not create; also handle the runtime error. After `tart stop`, wait until `state` is `stopped` before cloning the next: users report a slot sometimes not released after stop/guest shutdown (anecdotal, A10). Mac VM cap, not host RAM: this host has 24 GB with two 8 GB-class VMs up already, so also warn on low free memory.

### Pitfall 4: Tart's single shared saved window frame
**What goes wrong:** a clone opens at the last VM's window size and the guest is scaled. **Evidence:** `defaults export tart` here still holds `NSWindow Frame SwiftUI.WindowGroup<...tart.VMView...>-1-AppWindow-1` = `110 0 1600 928 0 0 1710 1074` [VERIFIED]. **How to avoid:** measure-and-map by default (aspect gate, real window size, crop from the report); if the aspect does not match, offer the reference's reset as a consented step: save every `NSWindow Frame ...tart.VMView...` key to the take dir, delete them, run, restore in the exit trap, and document the manual restore (`defaults write tart "<key>" -string "<value>"`) if a session is killed before its trap. The window must also be on the host's current Space (a recorder `window-count` error while the user is on another Space is a transient: re-run when they are back).

### Pitfall 5: Dropped input, stuck modifiers, hover
**What goes wrong:** the reference lost whole hotkeys and mouse-downs in recorded takes that probes never dropped; a keyUp carrying flags left control stuck so a later click became a right-click; some app hotkeys ignore synthetic arrows without `fn`; parked cursors light hover states; dragged windows slip about 20 pt from the logged pointer. **How to avoid:** Pattern 4 invariants plus per-beat guards; never park the cursor where hover shows unless that is the point; tolerate placement by near-checks (40 pt in the reference); budget retakes honestly.

### Pitfall 6: Cleaning up what you did not create / leaving what you did
**What goes wrong:** a crashed session leaves a `...-run` clone (RULE 0 in the reference); a reaper that deletes by regex alone can delete a user's VM. **How to avoid:** registry plus regex, lock, trap, `tart list` before and after, report `clone-deleted`, offer a guided cleanup after the user confirms names from the registry. Disk: this host's `~/.tart` is 231 GB; the free-space preflight must print the numbers in the confirm prompt.

### Pitfall 7: Tips banner, notifications, update nags, first-run state in the footage
**What goes wrong:** the golden raises a Tips banner about a minute after boot; Software Update keys get rewritten; first-run dialogs and Do Not Disturb drift. **How to avoid:** restart `NotificationCenter` in the clone before `rec_start`; warm app caches with unrecorded opens (the reference warmed Reference B's snapshot cache or the first overview drew colour tiles); first-frame and dialog checks in review; `hyperframes`-side nothing can fix a dialog in pixels.

### Pitfall 8: Host interference and host cursor
**What goes wrong:** the Tart window takes keyboard focus; host keystrokes and mouse motion over the window go to the guest; a sleeping display or host leaves `CGMainDisplayID()` at 0 and every frame wrong. **How to avoid:** tell the user to keep hands off for the 2-4 minutes a take runs, wake the guest display (`caffeinate -u -t 2` in the guest), `caffeinate -d -i` on the host, `showsCursor = false` in the recorder.

### Pitfall 9: Machine-specific strings in shipped scripts (leak scan)
**What goes wrong:** `scripts/leak-patterns.txt` flags absolute macOS home paths, home-relative dev-folder paths, the user keychain folder and keychain file names [VERIFIED: leak-patterns.txt:1-7]. The reference `build-recorder.sh` names a keychain file and an Application Support directory, and the reference docs cite home-relative dev-folder paths. **How to avoid:** derive every path from `$HOME`, `${CLAUDE_PLUGIN_DATA}` or `<skill-dir>`; build the keychain file name at run time from parts, or add one narrowly scoped entry to `scripts/leak-allow.txt` in plan 05-02 (do not weaken the global pattern); keep the owner's app, repo, hostnames and the public default password out of shipped files except as documented constants. Do not copy reference-repo paths into skill files.

### Pitfall 10: Sandbox and permission surface of the agent's shell
**What goes wrong:** Claude Code's sandbox blocked a Firefox helper and returned -1743 for `osascript` in the reference; `open`, `defaults`, writes under the Tart home, SSH and Virtualization entitlements may all be restricted in a sandboxed shell (A17). **How to avoid:** the doctor detects a sandboxed shell, names the step that needs an unsandboxed run, and the skill's `allowed-tools` pre-approves only the shipped scripts, never `bash -c`.

### Pitfall 11: Prompt injection through what the agent reads
**What goes wrong:** release notes, an app's UI text, a web page in the guest browser, or frames Claude reads can contain instructions. **How to avoid:** treat all of it as data; no step takes an action because guest content says to; the golden's shell commands are built only from the recipe, not from page text.

## Code Examples

All values below appear in the verbatim quotes above.

### Allowlisted clone (wrapper core)
```bash
# Source: extension of the S2 spike (tartw.sh:12-26); names generalized per Pattern 1
NAME_RE='^brag-plus-(golden|run)-[a-z0-9-]+$'
sub="${1:-}"; [[ $# -gt 0 ]] && shift
for a in "$@"; do case "$a" in --vnc*|--no-graphics|--stacked) refuse "flag $a" ;; esac; done
case "$sub" in
  clone) [[ "${2:-}" =~ $NAME_RE ]] || refuse "clone target: ${2:-}"
         TART_NO_AUTO_PRUNE=1 exec tart clone "$@" ;;
esac
```

### Recorder invocation and report check (host)
```bash
# Source: reference lib.sh recorder_ready / rec_start (read this session)
open -g -n -W "$RECORDER_APP" --args --request-access --report "$BUILD_DIR/access.json" || true
[ "$(jq -r .status "$BUILD_DIR/access.json" 2>/dev/null)" = ok ] || die "grant Screen Recording to the recorder"
open -g -n -W --stdout "$TAKE_DIR/rec.out" --stderr "$TAKE_DIR/rec.err" "$RECORDER_APP" --args \
    --title "$RUN_VM" --display "${DISPLAY_W}x${DISPLAY_H}" --out "$TAKE_DIR/take.mov" --report "$r" \
    --pidfile "$TAKE_DIR/rec.pid" &
```

### Cursor + zoom + keycap composition core (HyperFrames, GSAP)
```javascript
// Source: reference composition.src.html (read this session), with the wrapper change from Pattern 8
var tl = gsap.timeline({ paused: true });
tl.set("#cur", { width: D.cursorSize[0], height: D.cursorSize[1], x: P[0][1] - HX, y: P[0][2] - HY, opacity: 0 }, 0);
for (var i = 1; i < P.length; i++) {
  tl.to("#cur", { x: P[i][1] - HX, y: P[i][2] - HY, duration: P[i][0] - P[i - 1][0], ease: "none" }, P[i - 1][0]);
}
tl.to("#stage", { scale: Z.scale, x: Z.x, y: Z.y, duration: 0.8, ease: "power2.inOut" }, Z["in"]);  // #stage wraps video + cursor
window.__timelines = window.__timelines || {};
window.__timelines["main"] = tl;
```

### Normalize gate (shape)
```bash
# Source: reference normalize.sh:45-57. Rates, start_time and frame count are gated after the encode.
[ "$rate" = 30/1 ] && [ "$avg" = 30/1 ] || fail "footage rates are $rate and $avg, expected 30/1"
awk -v s="$start" 'BEGIN { exit !(s + 0 == 0) }' || fail "footage start_time is $start, expected 0"
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| `brew install cirruslabs/cli/tart` | `brew install openai/tools/tart` (FSL-1.1-ALv2) | Cirrus joined OpenAI, April 2026 | Old tap formula removed; images stay under `ghcr.io/cirruslabs/` |
| Weekly then monthly screen-recording prompts | Monthly, reduced for regularly used apps (macOS 15.1) | 2024 | Plan for about 30 days, read the plist hint |
| `tart set` could drop display refit | 2.41.0 keeps refit when other options change | 2.41.0 | Still pass `--no-display-refit` explicitly |
| `system_profiler SPDisplaysDataType` for guest resolution | AppKit `NSScreen` via JXA | macOS 27.2 guest returns an empty list | Reference `guest_display` |
| Plain executables in the Screen Recording list | App bundle required to appear (reported on macOS 26.1) | 2025 | Another reason for the `.app` helper [CITED: Apple forum thread 807898, anecdotal] |

**Deprecated/outdated:** `hdiutil` prints a deprecation notice on 27.2 but works; Homebrew OpenSSL 3 PKCS#12 breaks `security import`; Tart website licensing page is stale (read `LICENSE` in the repo).

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | The S2 denial was a revoked/stale grant plus possibly a non-`open` launch; both rest on circumstantial evidence (plist has no entry, `access.json` dated 2026-11-09, reference doc says to revoke) | Summary, Pitfall 1 | If the real cause is different, the new recorder could fail the same way; mitigation is a Wave-1 spike on the NEW recorder before building on it |
| A2 | `open`-launched app is its own TCC responsible process on macOS 27 (supported by the reference's working setup and Apple forum remarks, not independently tested here) | Pattern 3 | Grant attaches to the terminal; recorder denied for a different reason |
| A3 | Guest Accessibility prompt can be raised for `sshd-keygen-wrapper` from an SSH-launched helper (via a PostEvent access request) on a vanilla image; vanilla SIP state assumed enabled so TCC.db cannot be edited | Pattern 5 H1 | H1 may need a different manual path (add via Settings "+" and file dialog) |
| A4 | Deep link `x-apple.systempreferences:com.apple.preference.security?Privacy_ScreenCapture` opens the right pane on macOS 27 | Pattern 3 | Fall back to printing the textual Settings path |
| A5 | HyperFrames 0.9.104 lint/check accepts a GSAP transform on a wrapper div around a `<video class="clip">` | Pattern 8 | Rework zoom markup; verify in the first composition task |
| A6 | A non-Retina main display yields a 1x capture (`pointPixelScale` 1) | Pattern 3 | Footage softer than expected on some hosts; the `output_px` warning covers it |
| A7 | `tart clone <ghcr image> <name>` generates a fresh MAC for the golden, so `--random-mac` is unnecessary | Pattern 5 | Duplicate-MAC DHCP collisions; add `--random-mac` (cheap) |
| A8 | Wallpaper can be set without an Automation prompt via an `NSWorkspace` helper under `launchctl asuser` | Pattern 5 | Falls back to the consent queue (H2) |
| A9 | Disk floor of image size x2 + 20 GB headroom is adequate | Pattern 5 | A pull or clone fails mid-way; tune from the first real golden |
| A10 | A macOS VM slot is sometimes not released after `tart stop` / guest shutdown (CI anecdotes) | Pitfall 3 | Next clone fails with the limit error; wait-for-stopped plus retry handles it |
| A11 | Sparkle-style auto-update keys exist for the target app and can be disabled by `defaults write` | Pattern 6 | App updates itself mid-demo; app-specific, handled during golden setup |
| A12 | `CGEventSource.flagsState(.hidSystemState)` reports held modifiers inside the SSH-launched driver | Pattern 4 | Use a different stuck-modifier assertion |
| A13 | NTP keeps guest and host clocks within the sync-gate tolerance without measuring an offset | Pattern 8 | Gate trips repeatedly; add a clock probe |
| A14 | The X cursor is not captured by the Tart window on Linux (or can be hidden) | Pattern 11 | Double cursor in Linux footage |
| A15 | A portrait `tart set --display` works for native portrait capture on macOS guests | Pattern 8 | Native portrait stays unsupported; relayout remains the path |
| A16 | `xdotool` chained moves are accurate enough that scheduled timestamps suffice for Linux | Pattern 11 | Add a measured-timestamp shim |
| A17 | Claude Code's sandbox may block parts of this surface (open, defaults, ssh, Tart home) | Pitfall 10 | Doctor must detect; steps need approved unsandboxed runs |
| A18 | A first golden takes about 1-2 hours of wall clock including the pull and 3-4 human checkpoints (reference needed 13 deviations in one plan) | Summary | Sets user expectations; not measured here |
| A19 | Phase 2/3/4 contracts (`run.json`, `anchors.json`, relayout templates, safe areas, leak scan) will exist as ARCHITECTURE.md describes; none is executed yet (STATE: Phase 2 not started) | Pattern 8 | Plans 05-07/05-08 must re-read those phases' SUMMARYs and adapt |

## Open Questions

1. **Is the new recorder, launched through `open` from a Claude Code Bash call, granted and recording on this host?**
   - What we know: the reference works; S2 failed with a different helper.
   - What's unclear: whether Claude Code's runtime changes TCC attribution.
   - Recommendation: first task of 05-02 is a spike: build, request, human grant checkpoint, 5 s recording of a stopped-state check on a non-VM window or the golden later. Gate everything after it.
2. **Can any guest grant besides Accessibility be avoided entirely?** Unknown until H1 is exercised on a fresh vanilla clone; record real checkpoint counts in `golden.json`.
3. **Linux: does the Tart window capture include a usable cursor and 20 s of non-black frames?** Untested because S2 never recorded; first task of 05-10.
4. **Which macOS version does the user want the golden for?** Default newest guest not newer than the host (27 here); older guests (15) are already cached on this host.
5. **Host cooperation:** the two foreign macOS VMs currently running block any macOS take on this host. The integration plan needs a checkpoint for the owner to stop them (the skill must never do it).
6. **Tart 2.42.0:** not exercised (no upgrade performed, per the locked decision). Support `>=2.41.0`; test on 2.42.0 only if the owner upgrades.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Tart | all VM work | yes | 2.41.1 (`~/.local/bin/tart` symlink to a tarball-installed app; rollback copy 2.40.1 beside it) | `brew install openai/tools/tart` (confirm first) |
| macOS host | recorder (macOS 15+), guest ≤ host | yes | 27.2.1 arm64 | none |
| swiftc / Xcode | build recorder and driver | yes | 6.4.2, `xcode-select -p` ok | human installs CLT |
| ffmpeg / ffprobe | normalize, frames, sync gate | yes | 9.1 | confirm-and-install (Phase 2) |
| jq | JSON reports in shell | yes | 1.8.2 | confirm-and-install |
| gh | release download | yes | 2.106.0 | curl + user hash |
| OpenSSH | guest access | yes | 10.5p1 | none |
| bash 3.2 | scripts | yes | 3.2.57 | none (do not require bash 4) |
| HyperFrames 0.9.104 | compose/render | via Phase 2 pin (a scratch install ran `render --help` here) | 0.9.104 | none |
| Free disk | images, clones, takes | yes | 165 GiB free of 926 (Tart home is 231 GB already) | stop and ask |
| macOS VM slots | any macOS golden or take | **no, currently 2 of 2 in use** by foreign VMs `<owner-vm-3>`, `<owner-vm-4>` | n/a | wait for the owner to stop one; Linux unaffected |
| Cached images | no-download dev | yes | `macos-golden-gate-vanilla:27.2`, `macos-sequoia-vanilla:latest` | pull (about 30-35 GB) |
| Recorder Screen Recording grant | every take | no (nothing built yet; old helper has no approvals entry) | n/a | guided checkpoint |

**Missing dependencies with no fallback:** a free macOS VM slot on this host (owner action) for any live macOS test.
**Missing dependencies with fallback:** recorder grant (guided human checkpoint).

## Security Domain

`security_enforcement` is enabled, ASVS level 1.

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | yes | SSH key-only to guests, password/keyboard-interactive off, refusal proven; the public default password only for the one-time bootstrap and never logged |
| V3 Session Management | no | No user sessions |
| V4 Access Control | yes | Allowlist wrapper + creation registry: only `brag-plus-*` VMs the skill created; refuse flags; never stop or delete foreign VMs; guest identity gate on every SSH |
| V5 Input Validation | yes | VM names, app slugs, asset names, URLs, checksums validated by regex; `basename` and allowlist on release asset names; arrays and `%q` instead of string-built shell; reject non-ASCII names |
| V6 Cryptography | yes | `shasum -a 256`, `ssh-keygen -t ed25519`, system `openssl`/`security`/`codesign`; never hand-roll |
| V7 Error Handling and Logging | yes | No secrets in logs or `golden.json`; fail loudly (no silent fallbacks) |
| V8 Data Protection | yes | Footage can leak hostnames, paths, URLs: neutral names, crop browser chrome and title bar, leak scan (Phase 4) before delivery; per-take directories kept out of the repo |
| V10 Malicious Code | yes | Release assets untrusted: separate download dir, checksum agreement, DMG mounted only in the guest, TeamID pin |
| V12 Files and Resources | yes | Downloads in their own new empty directory, scripts elsewhere; no interpreter run from inside it |
| V14 Configuration | yes | sshd hardening drop-in (`000-` ordering, `sshd -t`), Xorg `-ac` only in a NAT-private guest, `--no-clipboard`, host dev servers bound to `0.0.0.0` only with explicit consent |

### Known Threat Patterns for this stack

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Command injection through VM name, app name, URL, asset name | Tampering | Regex allowlists, argument arrays, `printf %q`, nothing eval'd |
| Operating on someone else's VM (name collision, case-insensitive APFS) | Tampering | Lowercase-only regex + registry + target-exists refusal + case-insensitive comparison |
| Tampered or swapped release asset | Tampering | Hash agreement (sidecar, API digest, pin), TeamID pin, install only inside the guest |
| Signing key abuse (any process as the user can sign as the recorder) | Elevation of Privilege | Document it, per-user identity, teardown command, offer revoke after the shoot |
| Prompt injection from release notes, app UI, guest browser content, frames | Tampering / Elevation | Treat as data; recipe-built commands only |
| Secret or personal data in footage, captions, metadata | Information Disclosure | Neutral identity, crop, leak scan, metadata strip (Phase 2) |
| Dev server exposed to the VM subnet | Information Disclosure | Explicit user consent, bind note, default to a deployed URL |
| Leftover clone/lock/key material | Denial of Service / Information Disclosure | Trap cleanup, RULE 0 on leftovers, documented teardown |

## Suggested Plan Decomposition

One phase, ordered so Band B can move to a `5.1` phase unchanged if macOS-core execution runs long (Phase 5 depends on Phases 3 and 4, which are not executed yet; plans 05-07 and 05-08 must read their SUMMARYs first).

| Wave | Plan | Scope | Reqs | Checkpoints |
|------|------|-------|------|-------------|
| 1 | 05-01 VM safety layer | `tartw.sh` generalized, registry, `lib.sh` core, `check-guards.sh` stub tests, `doctor` preflight (Tart range, macOS-VM count, disk, swiftc, sandbox detect), tool-registry entries (per-tool confirm) | VM-08 | none (offline tests) |
| 1 | 05-02 Recorder + grants | `record-window.swift` generalized (aspect gate, snapshot), `build-recorder.sh` with identity + leak-scan-safe naming, `grants.json` + guided flow reference, teardown | SETUP-04 | **human**: Screen Recording grant; first spike proves S2 cause (Open Question 1) |
| 1 | 05-03 Input driver + schema | `demo-input.swift` generalized (guest marker, `check`, `state`), `input.jsonl` schema doc, key/modifier label formatter (Python) | VM-01, VM-06 | none (guard exit codes testable on host; live post needs a guest) |
| 2 | 05-04 Golden builder (macOS) | `golden.sh` steps + `status`, SSH identity, release download + checksum agreement, neutral desktop, install, finish, `golden.json`, `references/vm-golden.md` | VM-01, SETUP-04 | **human H1-H4** on a real vanilla clone; needs a free macOS slot (owner stops a foreign VM) |
| 3 | 05-05 Session runner + scene library | `session.sh` (+ `--hold`), `scene-lib.sh` (`di`, `beat`, `guard`, rec), 2 exemplar scenes (TextEdit/Finder), take ledger | VM-01, VM-02, VM-08 | none beyond a live run on the golden from 05-04 |
| 3 | 05-06 Post-processing | frames/review extraction, `normalize.py` (CFR-first, crop, gates, sync gate), tests with synthetic ffmpeg media | VM-02 | none |
| 4 | 05-07 Overlays, alignment, composition | `overlays.py` (cursor/keycaps/zoom segments, one mapping function), `align_footage.py` (footage-led), VM composition skeleton, relayout for 9:16/square, hook into Phase 2 render/review/encode | VM-05, VM-06, VM-07, VM-01 | none |
| 5 | 05-08 Integration + SKILL routing | VM-mode interview and stage routing in SKILL.md, retake and take-count reporting, cleanup report, end-to-end tracer on a real app, README stub note on manual steps | VM-01, VM-02, VM-08, SETUP-04 | **human-verify (end-of-phase)**: first full recorded demo reviewed by the owner |
| 6 | 05-09 Web-in-VM | web golden variant, Safari prep, chrome crop, host reachability, URL-leak rule | VM-03 | human H3-style Safari first-run if needed |
| 6 | 05-10 Linux (experimental) | Ubuntu golden recipe from S2, xdotool shim, geometry from the new recorder, re-run the S2 record-and-review half including a clean-clone repeat, label experimental | VM-04 | none (Linux unaffected by the macOS cap) |

Risks: golden generalization (H1 uncertainty, A3); the macOS slot on this host; dropped inputs inflating takes; guest monthly prompts; Phase 2-4 contracts not yet built (A19); first end-to-end pass likely needs several golden iterations (A18). Honest scoping: the README and SKILL.md must say VM mode is partly manual and per app, never "fully automated".

## Project Constraints (from CLAUDE.md)

- Python: always a virtual environment, never global installs; `ruff`, `black`/`mypy` for maintainer Python; type hints, `snake_case`. These scripts run from the Phase 2 skill venv (3.12), stdlib-first.
- Package managers: Python `uv` or `pip`, Node `pnpm`; Go not relevant.
- Testing: 80%+ coverage in critical components (the allowlist wrapper, mapping math and gates are the critical parts); integration tests for the VM path where a live VM is available.
- Core principles that bind this phase: "Silent Fallbacks: `or {}` converts hard failures into silent corruption. Let it crash"; "Premature Abstraction: need 3 real examples before abstracting" (no scene DSL, thin Linux shim); "Chesterton's Fence" (do not delete reference guards without knowing why they exist); RULE 0 (stop on unknown failure, inconsistent state, or risk of data loss: leftover clones, sync gate failures).
- Safety: NEVER kill node (Claude Code runs on it); stop processes by PID only.
- Workflow: GSD entry points for file changes; dev-browser for any browser UAT of web demos.
- Project: every tool install gated by its own confirmation; manual macOS grants guided, never claimed automated; no machine-specific paths, usernames, hostnames, keychain paths or emails in shipped files (`scripts/leak-scan.sh`); recorded footage must not show real personal data or secrets.

## Sources

### Primary (HIGH confidence)
- Reference implementation read this session (working code): `video/vm/{lib.sh,session.sh,golden.sh,GOLDEN.md,check-guards.sh,scenes/smoke.sh,scenes/keyboard.sh}`, `video/tools/{record-window.swift,build-recorder.sh,demo-input/main.swift,normalize.sh,frames.sh,build-clip.py}`, `video/RUNBOOK.md`, `video/clips/drag-to-dock/{composition.src.html,clip.json}`, `.planning/RETROSPECTIVE.md`
- This repo: `05-CONTEXT.md`, `REQUIREMENTS.md`, `STATE.md`, `ROADMAP.md`, `research/{SPIKE-VERDICTS,PITFALLS,ARCHITECTURE,STACK,SUMMARY}.md`, `research/spikes/tartw.sh`, Phase 2/3/4 CONTEXT and Phase 2 RESEARCH, `scripts/leak-patterns.txt`, `scripts/leak-allow.txt`
- Local runs this session (2026-11-29): `tart --version`, `tart list --format json`, `tart get <reference VM> --format json`, `tart {run,set,clone,ip,stop,pull,prune,exec} --help`, `defaults export tart`, `NSScreen` via JXA, `xcrun swiftc` builds of both Swift sources, `hyperframes render --help` (0.9.104), `man ssh`, `/bin/bash --version`, replayd approvals plist read for keys and policy values
- Tart source and docs: raw `Prune.swift` (auto-prune scope and `TART_NO_AUTO_PRUNE`), `Clone.swift` (prune limit, remote pull), `Run.swift` (limit error handling, window title), `Formula/tart.rb` (2.42.0, FSL-1.1-ALv2, softnet), github.com/openai/tart/releases (2.40.1 to 2.42.0), tart.run/faq (host service reachability, DHCP lease, 100 GB prune cap)
- cirruslabs macos-image-templates `vanilla-tahoe.pkr.hcl` (admin/admin, SSH, auto-login, passwordless sudo, Gatekeeper disabled, no TCC or SIP changes), github.com/orgs/cirruslabs/packages (image family names)

### Secondary (MEDIUM confidence)
- Apple developer forums thread 845455 (DTS: cap applies to Mac VMs, not Linux; macOS 27 EULA two-VM wording), 830383/729580 (limit error), 805245 and the responsible-process discussion
- macrumors.com 2024-08-15 and 2024-10-07, 9to5mac, tidbits (monthly screen-recording re-prompt, reduced frequency in 15.1)

### Tertiary (LOW confidence)
- CI reports of a macOS VM slot not released after `tart stop` (A10); Apple forum thread 807898 (plain executables absent from the Screen Recording list on 26.1)

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH for Tart/Swift/ffmpeg/HyperFrames (run or read this session); MEDIUM for image names beyond the two cached tags
- Architecture: HIGH for macOS session/recorder/driver/post (working reference, sources compile here); MEDIUM-LOW for golden generalization (H1, desktop settings, no reference)
- Pitfalls: HIGH for reference-derived ones; MEDIUM for TCC attribution and slot-release claims

**Research date:** 2026-11-29
**Valid until:** 2026-12-29 (Tart releases monthly; macOS TCC behavior moves with point releases)
