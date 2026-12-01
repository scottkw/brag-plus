# Phase 5: Tart VM recording - Pattern Map

**Mapped:** 2026-11-30
**Scope:** SETUP-04, VM-01, VM-02, VM-05, VM-06, VM-07, VM-08 (VM-03 web-in-VM and VM-04 Linux are Phase 05.1; do not plan them here)
**Files analyzed:** 27 new, 6 modified
**Analogs found:** 31 / 33 (all analog paths verified git-tracked; the reference repo `~/dev/<reference-b>/video/` is read-only and outside this repo)

Paths below use `S=skills/brag-plus`, `R=~/dev/<reference-b>/video`. Research (05-RESEARCH.md) section names are cited as "Pattern N". File names are the planner's to finalize.

## Host state (read-only probes, 2026-11-30)

| Item | Finding | Consequence |
|------|---------|-------------|
| Tart | `$HOME/.local/bin/tart`, version 2.41.1 (tarball install, not brew) | Within supported range `>=2.41.0`. No upgrade needed. 2.42.0 is optional; offer it, never auto-upgrade, keep rollback copy. A `brew install openai/tools/tart` row must treat an existing `~/.local/bin/tart` as ok (detect by `command -v` + version, not by brew) |
| Existing VMs (`tart list`) | Local: `<owner-vm-1>`, `<owner-vm-2>`, `<owner-vm-3>`, `<owner-vm-4>`, `<owner-vm-5>` (all stopped, 31-39 GB). OCI: `macos-golden-gate-vanilla:27.2`, `macos-golden-gate-vanilla@sha256:b35695...`, `macos-sequoia-vanilla:latest`, `macos-sequoia-vanilla@sha256:57a83b...` | All foreign: none match `brag-plus-*`. The wrapper must never touch them. Both vanilla images are already cached, so a golden clone needs NO new multi-GB pull on this host (still show the size on a fresh host) |
| swiftc | `/usr/bin/swiftc`, Swift 6.4.2; `xcode-select -p` = `/Applications/Xcode.app/Contents/Developer` | Full Xcode present, no CLT install needed here. Preflight must still run `xcode-select -p` BEFORE any `swiftc`/`git`/`python3` (stub GUI dialog, Pitfall in research) |
| Signing identities | Login keychain has 5 Apple identities (Developer ID, Apple Distribution, expired ones). No brag-plus recorder keychain. `~/Library/Application Support/` has `Reference B` and `<reference-b>` (the reference's recorder keychain lives in the latter) | Do NOT reuse these. Generate a per-user self-signed identity in a dedicated keychain under a brag-plus dir, never in the search list (search list now = the login keychain only; assert unchanged). Never sign with the user's Developer ID |
| Disk | 157 GiB free on `/` | Enough for one APFS-cloned golden + run clone |
| Screen Recording grant | None for a brag-plus recorder (new bundle id) | First `--request-access` will return `denied` (expected); H-step for the user |

## Installs / downloads the plan must flag (each needs its own user confirmation, SETUP-02)

| Item | Needed on this host? | Size | Pattern |
|------|---------------------|------|---------|
| Tart install (`brew install openai/tools/tart`, depends on softnet) | No (2.41.1 present). Needed on a fresh host | small | `tools.json` method `brew`, formula `openai/tools/tart` |
| Tart upgrade 2.41.1 -> 2.42.0 | Optional, never automatic | small | offer only, rollback copy first |
| macOS guest image pull (`tart clone ghcr.io/cirruslabs/macos-*-vanilla ...`) | No (cached here). Fresh host: yes | ~30-35 GB on disk, long, background + poll | new tools.json method (e.g. `tart-image`) showing `size_label` before pull; never delete OCI cache entries |
| Xcode / Command Line Tools | No (Xcode present). Fresh host: human GUI install | ~1-10 GB | method `manual`; gate by `xcode-select -p` |
| Self-signed recorder identity + dedicated keychain | Yes (created by build step) | tiny | confirm before creating; explain security note and teardown (`tccutil reset ScreenCapture <bundle id>`) |
| Recorder app build (`xcrun swiftc`) | Yes | seconds | local build only |
| App release DMG/zip download into the guest | Per app | per app | checksum agreement gate (Pattern 6); trust-on-first-use needs explicit confirm |
| Human grants: host Screen Recording (RecordWindow.app, monthly), guest Accessibility (`sshd-keygen-wrapper`, once per golden), app first-run dialogs | Yes | n/a | guided checkpoints, never described as automated |

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match |
|-------------------|------|-----------|----------------|-------|
| `S/scripts/vm/tartw.sh` | utility/guard | request-response (allowlist) | `.planning/research/spikes/tartw.sh` + `R/vm/lib.sh` `vm_tart` | exact |
| `S/scripts/vm/lib.sh` | utility | request-response | `R/vm/lib.sh` | exact |
| `S/scripts/vm/session.sh` (+ `--hold`) | service | event-driven (lock, trap) | `R/vm/session.sh` | exact |
| `S/scripts/vm/golden.sh` | service | batch (resumable steps) | `R/vm/golden.sh` | exact |
| `S/scripts/vm/scene-lib.sh` | utility | request-response | `R/vm/lib.sh` (`rec_start`, `rec_stop`, `di`) | exact |
| `S/scripts/vm/build-recorder.sh` | config/build | file-I/O | `R/tools/build-recorder.sh` | exact |
| `S/scripts/vm/grants.sh` (or `grants.py`) | service | CRUD (json state) | `S/scripts/install.sh` `grant)` branch + `R/vm/lib.sh` `recorder_ready` | role-match |
| `S/scripts/vm/check-guards.sh` | test | request-response (stub PATH) | `R/vm/check-guards.sh` | exact |
| `S/vm/swift/record-window.swift` | service | streaming (SCStream to .mov) | `R/tools/record-window.swift` | exact |
| `S/vm/swift/demo-input.swift` | service | event-driven (CGEvent + jsonl log) | `R/tools/demo-input/main.swift` | exact |
| `S/scripts/vm/review_take.py` | utility | transform (frames, blank gate) | `R/tools/frames.sh` + `S/scripts/frame_scan.py` (`extract_grid`) + `S/scripts/review.py` | role-match |
| `S/scripts/vm/normalize.py` | utility | transform (ffmpeg CFR + gates) | `R/tools/normalize.sh` + `S/scripts/encode.py` | exact |
| `S/scripts/vm/align_footage.py` | utility | transform | `R/tools/build-clip.py` (mapping fn) + `S/scripts/timing.py` | role-match |
| `S/scripts/vm/overlays.py` (cursor, keycaps, zoom data) | utility | transform (jsonl to GSAP data) | `R/tools/build-clip.py` | exact |
| `S/vm/assets/cursor.svg`, `composition.vm.skeleton.html` | config/asset | file-I/O | `R/tools/cursor.svg`; `S/assets/composition/*` | role-match |
| `S/scripts/vm/takes.py` (take ledger `takes.jsonl`) | utility | CRUD (append log) | `S/scripts/manifest.py` + `S/scripts/stages.py` | role-match |
| `S/scripts/windows.js` (modify/reuse; add guard use) | utility | request-response | itself (already generic CGWindowList JXA) | exact |
| `S/assets/tools.json` (modify: rows `tart`, `tart-golden-image`, `swift-toolchain`, `recorder-app`, `vm-host-grant`) | config | CRUD | existing rows `screen-recording` (grant), `kokoro-model` (download), `whisper-cpp` (brew) | exact |
| `S/scripts/install.sh` (modify: new methods) | service | request-response | itself, `grant)` branch lines 138-147 | exact |
| `S/scripts/preflight.sh` (modify: new row checks, new mode `vm`) | service | request-response | itself | exact |
| `S/scripts/stages.py` / `manifest.py` (modify: vm mode, vm stage entries) | model | CRUD | itself (shots mode branches) | exact |
| `S/references/vm-grants.md`, `vm-golden.md`, `vm-scenes.md`, `vm-post.md` (task text names `references/vm.md`; research proposes four) | doc | n/a | `S/references/screenshots.md`, `S/references/setup.md` | role-match |
| `S/SKILL.md` (modify: routing + allowed-tools lines) | config | n/a | itself lines 1-40 | exact |
| `tests/test_vm_*.py` (tartw guard via stub tart, normalize, overlays, align, grants, takes) | test | request-response | `tests/test_setup_scripts.py`, `tests/test_capture_mac.py`, `tests/test_encode.py`, `tests/test_frame_scan.py` | exact |
| `scripts/vm-pipeline-test.sh` (maintainer harness) | test | batch | `scripts/shots-pipeline-test.sh` (`--mac` leg) | exact |

## Pattern Assignments

### `S/scripts/vm/tartw.sh` (guard, allowlist)

**Analog:** `.planning/research/spikes/tartw.sh` (tracked) merged with `R/vm/lib.sh:35-50`.

**Core pattern** (spike lines 6-8, 16-20, 22-38):
```bash
NAME_RE='^brag-plus-spike-[a-z0-9-]+$'
refuse() { echo "tartw: refuse $*" >&2; exit 2; }
for a in "$@"; do case "$a" in --vnc*|--no-graphics|--stacked) refuse "flag $a" ;; esac; done
case "$sub" in
  clone)  [[ "${2:-}" =~ $NAME_RE ]] || refuse "clone target: ${2:-}"
          TART_NO_AUTO_PRUNE=1 exec tart clone "$@" ;;
  delete) for a in "$@"; do [[ "$a" == -* ]] && refuse "delete flag $a"
            [[ "$a" =~ $NAME_RE || "$a" =~ $OCI_RE ]] || refuse "delete target: $a"; done
          TART_NO_AUTO_PRUNE=1 exec tart delete "$@" ;;
  set|run|ip|exec|stop) [[ "${1:-}" =~ $NAME_RE ]] || refuse "VM name: ${1:-}"; ... ;;
  list)   TART_NO_AUTO_PRUNE=1 exec tart list "$@" ;;
  *)      refuse "subcommand: $sub" ;;
esac
```
**Changes required (research Pattern 1):** names `^brag-plus-(golden|run)-[a-z0-9-]+$` lowercase ASCII only; ADD from reference `refuse_protected` the non-ASCII refusal (`case "$a" in *[![:ascii:]]*`) and case-insensitive clone-collision check (APFS case-insensitive, `R/vm/lib.sh:29-37`); ADD a creation registry (delete/stop/run require regex AND registry entry; spike has none); remove `exec` and `exec`-subcommand (spike allowed `exec`; research says refuse `exec`) ; clone source regex `^ghcr\.io/cirruslabs/(macos-[a-z-]+-vanilla|ubuntu):[A-Za-z0-9._-]+$` or `@sha256:`; keep `OCI_RE` out of `delete` (never delete shared OCI cache; the spike's cleanup exception must NOT be carried over). Keep the reference's `${2:-}` positional-check style and always `TART_NO_AUTO_PRUNE=1`. Resolve `${TART_HOME:-$HOME/.tart}` once rather than refusing when set (`R/vm/lib.sh:21` refuses).

### `S/scripts/vm/lib.sh` and `scene-lib.sh` (utility)

**Analog:** `R/vm/lib.sh` (194 lines). Bash 3.2 safe, plain assignments never read from env (`R/vm/lib.sh:11-14` comment: "so an exported GOLDEN or RUN_VM cannot redirect anything").

**Recorder start/stop** (`R/vm/lib.sh:150-189`, copy nearly verbatim, replace `$RUN_VM` title and constants):
```bash
recorder_ready() {
    rm -f "$BUILD_DIR/access.json"
    open -g -n -W "$RECORDER_APP" --args --request-access --report "$BUILD_DIR/access.json" || true
    [ "$(jq -r .status "$BUILD_DIR/access.json" 2>/dev/null)" = ok ] || die "grant Screen Recording to RecordWindow ..."
}
rec_start() { ... open -g -n -W --stdout "$TAKE_DIR/rec.out" --stderr "$TAKE_DIR/rec.err" "$RECORDER_APP" --args \
        --title "$RUN_VM" --display "${DISPLAY_W}x${DISPLAY_H}" --out "$TAKE_DIR/take.mov" --report "$r" --pidfile ... & ... }
rec_stop() { kill -INT "$pid"; ... wait; [ "$(jq -r .status "$r")" = ok ] || die ...; }
di() { guest "$RUN_VM" '"$HOME"/demo/demo-input'"$(printf ' %q' "$@")"; }   # %q-quote each arg, nothing eval'd
```
Add `beat NAME` / `beat_end NAME` (host-clock `beats.jsonl`), `guard` (distinct exit code), `windows`/`expect` via `S/scripts/windows.js` (measure, never assume). Drop all `<owner-vm-1>*`, `APP_LOCK`, `PANE_KEY`, `baseline_check` (replace with registry + golden `config.json` sha256 before/after, research Pattern 2). Use absolute paths everywhere for `open` (LaunchServices cwd is `/`).

### `S/scripts/vm/session.sh` (service, event-driven, lock + trap)

**Analog:** `R/vm/session.sh` (141 lines): lines 27-31, 99-100, 122.
```bash
mkdir "$DEMO_LOCK" 2>/dev/null || die "demo VM busy ($DEMO_LOCK exists)"
trap 'rmdir "$DEMO_LOCK"' EXIT
trap 'exit 130' HUP INT TERM
[ -z "$(vm_state "$RUN_VM")" ] || die "$RUN_VM already exists (a session died mid-cleanup?); inspect it and delete it yourself"
trap cleanup EXIT
vm_tart clone "$GOLDEN" "$RUN_VM"
vm_tart run "$RUN_VM" --no-audio >"$TAKE_DIR/tart-run.log" 2>&1 </dev/null &
```
Cleanup order (keep): recorder SIGINT, guest `sync`, `tart stop`, wait on `tart run` pid, `tart delete`, confirm gone, release lock; ignore second Ctrl-C (`trap '' HUP INT TERM`) during cleanup; write `session.txt` (`scene-exit`, `clone-deleted`). A leftover lock or clone = RULE 0 stop, not auto-cleaned. Additions: `--no-clipboard`, `caffeinate -d -i`, `--hold` mode (idle timeout 20 min or stop file), all backgrounded streams redirected `>/dev/null 2>&1 </dev/null &`.

### `S/scripts/vm/golden.sh` (service, batch, resumable)

**Analog:** `R/vm/golden.sh` (466 lines). Reuse: `identity()` SSH hardening (ed25519 key, `HostKeyAlias`, private `known_hosts`, `/etc/ssh/sshd_config.d/000-brag-plus.conf`, `sshd -t`, prove refusal with `Permission denied (publickey)`), neutral desktop commands (lines ~264-273: `sudo -n defaults write /Library/Preferences/com.apple.SoftwareUpdate`, `dscl ... RealName`, PROMPT), checksum gate (lines 170-186: DMG must agree with release `.sha256`, pinned hash, GitHub asset digest, pinned size) and install (`hdiutil attach -nobrowse -readonly -mountpoint`, `ditto`, `hdiutil detach`, `lsregister -f`, `tccutil reset All <bundle id>`; lines 244-253). `status_lines` reads state with no AppleScript. NEW (no reference): generic step runner with `golden.json` (`steps[]`, `grants[]{what,granted_on,next_due}`), human checkpoints H1-H4, bootstrap via `SSH_ASKPASS_REQUIRE=force`, release input as `owner/repo` + tag + asset pattern via `gh release view --json assets` (`digest` field). Replace the reference's hard-coded `<owner-vm-5>`, bundle ids, DMG constants with `golden.json` inputs.

### `S/scripts/vm/build-recorder.sh` (build, file-I/O)

**Analog:** `R/tools/build-recorder.sh` (82 lines): `/usr/bin/openssl` (not Homebrew), a dedicated recorder keychain file + 0600 pass file under a per-user dir (0700), `security import -T /usr/bin/codesign`, `set-key-partition-list -S apple-tool:,apple:,codesign:`, `security list-keychains -d user` captured at start and asserted unchanged at end, then:
```bash
xcrun swiftc -O -swift-version 5 -target arm64-apple-macos15.0 -o "$tmp/RecordWindow" ...
codesign --force --timestamp=none --keychain "$KC" --sign "$IDENTITY" --identifier "$BUNDLE_ID" "$APP"
# gate: codesign -d -r- prints  designated => identifier "<id>" and certificate leaf = H"<40 hex>"   (a cdhash line = FAIL)
```
Change: neutral bundle id and identity name (keep forever), dirs under `${CLAUDE_PLUGIN_DATA}` or a fixed per-user Application Support dir (NOT `${CLAUDE_PLUGIN_ROOT}`), rebuild only when source hash changes, `LSUIElement` Info.plist. Print `recorder: <path>` last (reference convention).

### `S/vm/swift/record-window.swift` (streaming)

**Analog:** `R/tools/record-window.swift` (258 lines). Port with the four recorder changes from research Pattern 3: replace width-equality gate (`guard f.width == CGFloat(displayW), titlebar >= 16, titlebar <= 80`, line 185) by content-aspect-equals-display within 1 px; record at real size; snapshot mode; warn when `output_px.w` < canvas width. Keep: exit codes line 7-8 (0 ok, 64 usage, 77 denied, 65 window-count, 66 geometry, 70 error) with `--report` JSON (status ok|usage|denied|window-count|geometry|error|recording) because `open -W` drops exit codes; `CGPreflightScreenCaptureAccess()` guard (150-152), `--request-access` branch with `CGRequestScreenCaptureAccess()` (251-255), `cfg.showsCursor = false` (line 200), SIGINT finalise.

### `S/vm/swift/demo-input.swift` (event-driven, guest)

**Analog:** `R/tools/demo-input/main.swift`. Built `-target arm64-apple-macos14.0`. Generalize the guard at lines 126-133 (`computerName == "<owner-vm-5>"` + `~/.<owner-vm-5>` marker) to the brag-plus marker; keep exit codes (0, 64, 2 not demo guest, 3 no PostEvent) and the input-hygiene invariants (lines 185, 242-255, 269: flags on every event, keyUp with no flags, 60 ms hold, typed text flags `[]`, 60 Hz eased path with exact last step). Log schema (lines 153-160, 186-200, 216, 242-258, 281-284): `{ev, wall, mono_ns, ...}` with `move/down/drag/up`, `key_down/key_up {key,name,flags}`, `type {text,enter,cps}`, `wait_start`, `cmd`. Add `state` (held modifiers) and `check` subcommands. Strip the Reference B-specific `fn` arrow-chord quirk.

### `S/scripts/vm/normalize.py` (transform)

**Analog:** `R/tools/normalize.sh:24-25,45-48,71-75`, ported to Python with synthetic-media unit tests. Style analog for Python gating/exit codes and ffprobe checks: `S/scripts/encode.py`, and `Stop(code, message)` exception pattern from `S/scripts/capture_mac.py:50-56`.
```
ffmpeg -nostdin -v error -y -i "$M" -vf "$crop,fps=30,trim=start=$IN:end=$OUT,setpts=PTS-STARTPTS,tpad=...,format=yuv420p" \
  -c:v libx264 -preset medium -crf 14 -g 30 -bf 0 -colorspace bt709 -color_primaries bt709 -color_trc bt709 -an "$O"
```
fps=30 over the WHOLE take before trim (VFR input). Required `take.json` keys all numeric: `output_px.{w,h}`, `display_pt.{w,h}`, `scale`, `titlebar_px`, `first_frame_wall`. Sync gate motion onset: `crop,scale=320:180,format=gray,tblend=all_mode=difference,signalstats,metadata=print:key=lavfi.signalstats.YAVG` first sample after `anchor-0.2` with YAVG > 0.2. Gate failure = stop, never widen. Module header docstring style (Usage, Exit codes, "Standard library only") copy from `capture_mac.py:1-24`.

### `S/scripts/vm/review_take.py` (transform) and retake loop

**Analogs:** `R/tools/frames.sh` (2 fps frames at 900/390 px, contact sheet, dense frames -0.5 to +1.5 s around key presses, blank count via `signalstats` YMAX < 40) and `S/scripts/frame_scan.py` `extract_grid` (line 300) / `scan` gate flow, `S/scripts/review.py` for the "Claude looks, records verdict" structure. Verdict + take count come from a `takes.jsonl` ledger (`take: N of M`, reasons, budget 3, 4th take is a user decision). Ledger writer analog: `S/scripts/manifest.py` validation helpers (`_exact_keys`, `_choice`, `_positive`, lines 178-210) and `stages.py` hashing (`file_hash`, line 99).

### `S/scripts/vm/overlays.py` and `align_footage.py` (transform)

**Analog:** `R/tools/build-clip.py` (not re-read in full; research cites lines 73-96 mapping, 290-291 zoom clamp). Single mapping function: `t = wall - first_frame_wall`; comp time `= FOOTAGE_START + head_freeze + (t - trim_in)`; footage px `(scale*x - inset, scale*y - yoff)`. Zoom clamp `x = min(max(OUT_W/2 - s*cx, OUT_W*(1-s)), 0)`; generalize to a list of non-overlapping segments, 0.8 s `power2.inOut`, ceiling = source_px / canvas_px. Keycaps: flag bits `0x40000` ctrl, `0x80000` opt, `0x20000` shift, `0x100000` cmd, `0x800000` fn; unknown bits fail the build. Cursor layer INSIDE the transformed wrapper, `ease: "none"`. Alignment anchors `start, beat:<n>, cmd:N, down:N, up:N, key_down:N, zoom_in` and first-cue-after `INTRO+0.15`: analog `S/scripts/timing.py` and `cues.py`. Composition skeleton analog: `S/assets/composition/` plus `S/scripts/shots.py compose` (pan/zoom wrapper rendering, `render --video-frame-format png`).

### `S/assets/tools.json`, `install.sh`, `preflight.sh` (modify)

**Analog rows:** `screen-recording` (method `grant`, needed_for `["screenshots-mac"]`, requires `["platform"]`), `kokoro-model` (method `download`), `whisper-cpp` (method `brew`). Row schema: `id, label, needed_for[], requires[], size_label, size_bytes, method` plus `formula`/`manual_url`. Add rows with `needed_for: ["vm"]`: `tart` (brew, formula `openai/tools/tart`, accept `~/.local/bin/tart`), `swift-toolchain` (manual; probe `xcode-select -p` first), `tart-golden-image` (new method, `size_label` "about 30-35 GB"), `recorder-app` (new method `build-recorder`), `vm-host-grant` (method `grant` with RecordWindow-specific text).

`install.sh` grant branch to copy and specialize (lines 138-147):
```bash
  grant)
    cat >&2 <<EOF
$LABEL cannot be switched on by a script. Steps:
  1. Open System Settings, Privacy and Security, Screen and System Audio Recording.
  ...
EOF
    open "x-apple.systempreferences:com.apple.preference.security?Privacy_ScreenCapture" || true
    exit 3 ;;
```
Note: the existing text tells the user to enable the TERMINAL app; VM mode must instead say to enable `RecordWindow` and pick "Later" at Quit and Reopen. Conventions to keep: one id per call, `case "$ID" in *[!a-z0-9-]*) usage ...`, jq-read data never eval'd, `--only` preflight verification after install, exit 3 = manual step, exit 4 = requires not ok. `preflight.sh` is bash 3.2 (no arrays), TSV `id status size label detail`, status `ok|missing|wrong-version|blocked|unsupported`; add `vm` to `mode_needed`. Existing grant check uses `windows.js` name visibility (`capture_mac.py`); for VM use `recorder_ready` JSON status instead.

### `S/scripts/stages.py` / `manifest.py` (modify)

Add a `vm` mode and stage entries beside the existing shots/mockup branches; reuse `inputs_for`, `input_hash`, `tree_hash` (lines 99-232) so `takes/` and `take.json` changes invalidate downstream compose/encode like screenshots do. Validation helpers in `manifest.py:178-273`.

### `tests/test_vm_*.py`, `S/scripts/vm/check-guards.sh`, `scripts/vm-pipeline-test.sh`

**Python tests analog:** `tests/test_setup_scripts.py:1-40`: stub binaries written to a temp dir, each stub logs `name argv` to `$STUB_LOG`, canned output via env vars; stdlib `unittest` only. Apply to tartw (stub `tart`, assert zero real calls) and install/preflight rows.

**Bash guard test analog:** `R/vm/check-guards.sh:8-47`: temp `HOME`, stub `tart` first on PATH (fakes `list --source local` from `STUB_LIST`, `--version` 2.41.1), every other host command (`open ssh scp ssh-keyscan defaults xcrun caffeinate gh ffmpeg`) stubbed to log and exit 1, and assert each resolves to the stub before cases run. Cases: foreign names (use this host's real foreign names `<owner-vm-1>`, `<owner-vm-5>` as fixtures), mixed-name delete, each forbidden flag, clone to existing name, uppercase/Unicode, registry miss, `exec`/`prune`/`push` refused.

**Harness analog:** `scripts/shots-pipeline-test.sh`: header comment contract (Usage, Exit: 0 ok with last stdout line `x: OK`, 2 usage, 3 missing tool or grant), `cd "$(git rev-parse --show-toplevel)"`, `DATA=${BRAG_PLUS_DATA:-$HOME/.claude/plugins/data/brag-plus-inline}`, `--keep`, and a live `--mac`-style optional leg (here `--live` recording TextEdit/Finder in a real clone, exit 3 without the grant). Also add the new scripts to `scripts/leak-scan.sh` coverage if they emit frames (privacy gate: no real hostnames or user names on screen; golden uses neutral identity).

### `S/SKILL.md` and references (modify/create)

SKILL.md frontmatter `allowed-tools` pattern (lines 6-40): one line per script, both `python3 -I ${CLAUDE_SKILL_DIR}/scripts/X *` and `${CLAUDE_PLUGIN_DATA}/venv/bin/python -I ...`; add `Bash(bash ${CLAUDE_SKILL_DIR}/scripts/vm/tartw.sh *)`, `session.sh`, `golden.sh`, `build-recorder.sh`, and the new python scripts. Do NOT allow raw `tart` or `open`. Reference docs follow `references/screenshots.md` (loaded on demand from SKILL.md routing).

## Shared Patterns

### Everything through one allowlist wrapper (VM-08)
**Source:** `.planning/research/spikes/tartw.sh` + `R/vm/lib.sh:41-51`. Apply to every script that touches tart (golden, session, hold, cleanup). Env `TART_NO_AUTO_PRUNE=1` on every call (Tart checks presence only; never set to 0).

### Lock + trap + RULE 0 on leftovers
**Source:** `R/vm/session.sh:27-31,99-100`. Leftover lock/clone = stop and report, never auto-delete. Long work runs with `run_in_background` (a killed foreground call skips the trap). Never `kill` by name.

### Results read from JSON reports, not exit codes
**Source:** `R/vm/lib.sh:150-189`, `record-window.swift:7-8`. `open -W` drops exit codes; `jq -r .status`.

### Python script conventions
**Source:** `S/scripts/capture_mac.py:1-56`: docstring with usage and exit codes, stdlib only, `Stop(code,msg)`, `load_sibling()` for importing sibling scripts, run as `python3 -I`. Bash scripts: `set -euo pipefail`, header comment (Usage/Exit), bash 3.2 compatible, `usage()`/`step()`/`fail()` helpers (`install.sh:13-20`).

### Window inspection without a prompt
**Source:** `S/scripts/windows.js` (CGWindowListCopyWindowInfo via JXA, no args, no network). Reuse for beat guards (layer-0 list, bounds tolerance). Names are matched in memory, never printed or stored (privacy).

### Per-user state location
Recorder, keychain, SSH keys, `golden.json`, `grants.json`, registry: under `${CLAUDE_PLUGIN_DATA}` (or fixed per-user support dir), never `${CLAUDE_PLUGIN_ROOT}` (CLAUDE.md STACK constraint).

## No Analog Found

| File | Role | Data Flow | Reason |
|------|------|-----------|--------|
| generic golden `golden.json` step runner with human checkpoints (H1-H4) | service | batch | Reference golden is a fixed recipe cloned from the app repo's pre-granted VM; use RESEARCH Pattern 5 table |
| `session.sh --hold` recon mode | service | event-driven | Reference authored scenes by repeated full sessions; use RESEARCH Pattern 7 |
| grants tracker with due dates (`grants.json` + `ScreenCaptureApprovals.plist` hint) | utility | CRUD | Nothing in repo tracks grant age; use RESEARCH Pattern 9 (30-day fallback, plist as hint only) |
| creation registry for tartw | utility | CRUD | Spike and reference both rely on regex or fixed deny-list only |

## Metadata

**Analog search scope:** `skills/brag-plus/scripts`, `skills/brag-plus/assets`, `skills/brag-plus/references`, `tests/`, `scripts/`, `.planning/research/spikes/`, and `~/dev/<reference-b>/video/{tools,vm}`.
**Tracked-source gate:** `git ls-files` confirmed `.planning/research/spikes/tartw.sh` and `skills/brag-plus/assets/tools.json` tracked; no `.gsd` mirror paths used.
**Not re-read in full (cite from research, verify when planning):** `R/tools/build-clip.py`, `R/tools/frames.sh`, `R/vm/golden.sh`, `R/vm/session.sh` beyond cited lines.
**Pattern extraction date:** 2026-11-30
