---
phase: "05"
slug: "tart-vm-recording"
status: verified
# threats_open = count of OPEN threats at or above workflow.security_block_on severity (the blocking gate)
threats_open: 0
asvs_level: 1
block_on: high
created: "2026-11-30"
---

# Phase 05 — Security

> Per-phase security contract: threat register, accepted risks, and audit trail.
> Register from the eight PLAN `<threat_model>` blocks (05-01..05-08). The gsd-security-auditor ran at b177671 and read the code without running any VM. Line references in its report are from that commit. The code-review fixes 1ace1fc..bb7d8d9 (05-REVIEW-FIX.md) then tightened several controls; the Mitigation column describes the code after those fixes.
> Per owner decision OD-1, live tart/recorder/permission behaviour is tested by one owner-present smoke test at phase end, not by this audit. That is a documented residual, not an open threat.

---

## Trust Boundaries

| Boundary | Description | Data Crossing |
|----------|-------------|---------------|
| Skill → tart | Every call through `tartw.sh` (name regex, flag allowlist, creation registry, `TART_NO_AUTO_PRUNE=1`) | VM names, catalog image refs |
| Network → host | `vm_release.py` app download; catalog image pull | Release assets, digests, OCI images |
| Host → guest | SSH with a per-golden key and pinned host key (`-F /dev/null`, no forwarding) | Commands, plugin-owned files |
| Guest window → recorder | `RecordWindow.app` (SCK), one Tart window matched by title and owner | Window pixels |
| Recorder/input helpers → TCC | Self-signed identity in a dedicated keychain; user grants by hand | Code-signing identity, grants |
| Take ledger → delivery | `vm_takes.py` append-only `takes.jsonl`, `footage.json` sha checks | Take status, footage hashes |
| Claude → pre-approved commands | SKILL.md allowed-tools: 11 VM rules, read-only or run-folder-only | Command lines |

---

## Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation | Status |
|-----------|----------|-----------|----------|-------------|------------|--------|
| T-05-01 | Tampering | tartw.sh | high | mitigate | Name regex, non-ASCII refused, forbidden flags, no-prune on every call, case-insensitive collision check, registry needed for run/set/stop/ip/delete with status `ok` (WR-02), flag allowlist, other subcommands refused; check-guards cases a–k on foreign names | closed |
| T-05-02 | DoS | tartw.sh delete/pull | high | mitigate | Delete needs NAME_RE so an OCI ref never matches; pull only from the catalog; never deletes cached images (check-guards e, m) | closed |
| T-05-03 | Tampering | vm_release.py | high | mitigate | Fresh 0700 folder, https only incl. redirects, exact asset name, size cap, digest/sidecar/spec/pin agreement, trust-on-first-use only with the user's exact hash, stdlib only | closed |
| T-05-04 | Tampering | subprocess / guest quoting | medium | mitigate | No shell=True; list argv; `"$@"` forwarding; `%q` per guest argument; `gsvars` character limits | closed |
| T-05-SC-01 | Tampering | supply chain (05-01) | low | accept | vm_release.py imports only the standard library | closed |
| T-05-05 | Info disclosure | record-window.swift | high | mitigate | Whole-string title regex, owner must be tart, exactly one window, window-only filter, `showsCursor=false`, argument allowlist | closed |
| T-05-06 | EoP | demo-input.swift | high | mitigate | Hypervisor flag, ComputerName `Demo` and marker file checked before any event is created; source order pinned by test | closed |
| T-05-07 | EoP | build-helpers.sh signing | medium | mitigate | Dedicated keychain; search list recorded, asserted and restored on change and in an EXIT trap (WR-09); signs only from that keychain; designated-requirement gate; teardown; p12 passphrase via file | closed |
| T-05-08 | Spoofing | grants | medium | mitigate | No TCC.db writes and no tccutil grants (`tccutil reset` only revokes the plugin's own entries at teardown and app removal); vm_grants.py reads a fresh report each request; grants are the user's | closed |
| T-05-09 | Tampering | helper build | low | accept | Compiles only repo Swift sources with xcrun; nothing fetched | closed |
| T-05-SC-02 | Tampering | supply chain (05-02) | low | accept | Xcode tools probed with `xcode-select -p` only | closed |
| T-05-10 | Repudiation | vm_takes.py ledger | medium | mitigate | Append-only, sole writer, unknown keys/statuses refused, one final status per take, report from ledger alone, extend needs a reason file; new/extend not pre-approved | closed |
| T-05-11 | Tampering | take.json / input.jsonl / footage.json | medium | mitigate | Numeric and status checks, list args to ffmpeg/ffprobe, exact footage.json keys, sha check; stream with no start_time fails (WR-12) | closed |
| T-05-12 | Info disclosure | take folders | low | accept | Under RUN/vm/takes; runs folder git-ignored; privacy scan rule | closed |
| T-05-SC-03 | Tampering | supply chain (05-03) | low | accept | vm_takes.py and vm_footage.py import only the standard library | closed |
| T-05-13 | Tampering | vm_compose.py | medium | mitigate | Non-finite numbers refused, LABEL class/length, `html.escape` on pills, composition id check, KEY_NAME/BEAT_NAME | closed |
| T-05-14 | Info disclosure | key pills | medium | mitigate | Pills from key_down only; bare letters show nothing; unknown flag bits stop the build | closed |
| T-05-15 | Repudiation | compose inputs | low | mitigate | Logs sha-checked against footage.json; sync tolerance is a constant, `max_gap` in vm.json refused (WR-07) | closed |
| T-05-SC-04 | Tampering | supply chain (05-04) | low | accept | vm_compose.py imports the standard library plus sibling modules | closed |
| T-05-16 | Spoofing | golden SSH | high | mitigate | Per-golden ed25519 key, pinned host key, one authorized key, password and keyboard-interactive off, `sshd -t`, no-key login must fail, askpass used once; `-F /dev/null` and forwarding off (WR-03) | closed |
| T-05-17 | Tampering | app install in golden | high | mitigate | Host and guest hash, image opened only in guest, codesign verify, Team ID present and pinned, minimum macOS, copy removed on failure | closed |
| T-05-18 | EoP | privacy prompts | medium | mitigate | Human stop (exit 10); SKILL.md "Never answer a privacy prompt yourself" | closed |
| T-05-19 | Info disclosure | golden identity | medium | mitigate | Neutral identity set and read back, generated wallpaper, only plugin-owned files copied | closed |
| T-05-20 | Tampering | golden spec | medium | mitigate | Schema with unknown keys refused, regexes on load, `send` via `gsvars`, guest app name/bundle id checked | closed |
| T-05-21 | DoS | doctor.sh | medium | mitigate | Low disk and two running macOS VMs block; null display/session state blocks (WR-08); helpers resolved from the script's own folder, not `--skill` (cb022b8) | closed |
| T-05-22 | Tampering | golden drift | low | mitigate | session.sh compares the golden's config hash with golden.json `config_sha256` before the lock or any clone (exit 5 on mismatch or missing, c54ba35), and before/after each take | closed |
| T-05-SC-05 | Tampering | app download (05-05) | high | mitigate | Only through vm_release.py with hash agreement or confirmation; no npm/PyPI/crates; tests use a 127.0.0.1 mock. The catalog image pull is covered by T-05-02 and T-05-SC-06 | closed |
| T-05-23 | Tampering | install.sh | high | mitigate | Tap-form formula regex, catalog regex for the image, fixed command per method, no sudo or pipe-to-shell, not pre-approved, one confirmation per row | closed |
| T-05-24 | Tampering | Tart upgrade | medium | mitigate | Existing Tart left alone (exit 3), `HOMEBREW_NO_INSTALL_UPGRADE=1`, no upgrade commands anywhere | closed |
| T-05-25 | Repudiation | stages | medium | mitigate | stages.py VM stage records; tests/test_stages.py | closed |
| T-05-26 | Info disclosure | vm-pipeline-test.sh | low | mitigate | Temp root, trap, stub sandbox, frame_scan `hits == []` | closed |
| T-05-SC-06 | Tampering | tools.json VM rows | high | mitigate | Formula `openai/tools/tart`, cirruslabs vanilla image, catalog regex, helpers built from own Swift | closed |
| T-05-27 | Tampering | session.sh clone | high | mitigate | Golden registered and ok, only the clone runs, golden stopped and hashed; a live lock owner exits 4, a pending clone exits 5 with the delete command and nothing is deleted (WR-04/05); vm_state fails closed on tart errors (WR-11) | closed |
| T-05-28 | EoP | scene-lib.sh | high | mitigate | `di` allowlist; guest wrapper over `%q`; di/stop/snapshot in no rule; scene sha256 and line count shown before and after the take (WR-10, partial: scene still unsandboxed — residual) | closed |
| T-05-29 | DoS | session cleanup | medium | mitigate | Fixed-order cleanup, signals ignored during it, PID-targeted stops, traps; background-run rule | closed |
| T-05-30 | Info disclosure | recording target | medium | mitigate | REC_TITLE is the run clone; recorder regex and owner check; scan rule; gitignore | closed |
| T-05-SC-07 | Tampering | supply chain (05-07) | low | accept | No brew/pip/npm/curl/wget in session.sh, scene-lib.sh or hold.sh | closed |
| T-05-31 | EoP | SKILL.md allowed-tools | high | mitigate | 11 VM rules, read-only or run-folder-only. Sub-command first (`golden.sh plan|status …`, `hold.sh windows …`), extra arguments refused, no `*` followed by more text (test). Smuggling shapes incl. `hold.sh --data /d --run /r di type --enter windows` are FORBIDDEN cases in tests/test_skill_routing.py (CR-01, db3f68b) | closed |
| T-05-32 | Repudiation | delivery claims | medium | mitigate | SKILL.md and deliver.md quote `vm_takes.py report`, require `clone-deleted=yes` | closed |
| T-05-33 | Info disclosure | repo / publishing | medium | mitigate | leak-scan clean; no local paths in README/CREDITS/plugin JSON/SKILL.md; demo-data rule | closed |
| T-05-34 | Spoofing | claims about VM mode | low | mitigate | README states partly manual and tested with stand-ins | closed |
| T-05-SC-08 | Tampering | supply chain (05-08) | low | accept | 05-08 changed no scripts | closed |

*Status: open · closed · open — below high threshold (non-blocking)*

---

## Accepted Risks Log

| Risk ID | Threat Ref | Rationale | Accepted By | Date |
|---------|------------|-----------|-------------|------|
| AR-05-01 | T-05-SC-01 | vm_release.py imports only the standard library | Plan-time disposition (05-01), basis checked by auditor | 2026-11-30 |
| AR-05-02 | T-05-09 | Helpers compile from repo sources with xcrun; nothing is fetched | Plan-time disposition (05-02), basis checked | 2026-11-30 |
| AR-05-03 | T-05-SC-02 | Xcode tools are only probed (`xcode-select -p`), never installed by the skill | Plan-time disposition (05-02), basis checked | 2026-11-30 |
| AR-05-04 | T-05-12 | Take folders stay in the git-ignored run folder and pass the privacy scan before delivery | Plan-time disposition (05-03), basis checked | 2026-11-30 |
| AR-05-05 | T-05-SC-03 | vm_takes.py and vm_footage.py import only the standard library | Plan-time disposition (05-03), basis checked | 2026-11-30 |
| AR-05-06 | T-05-SC-04 | vm_compose.py imports the standard library and its own sibling modules | Plan-time disposition (05-04), basis checked | 2026-11-30 |
| AR-05-07 | T-05-SC-07 | Session scripts install nothing | Plan-time disposition (05-07), basis checked | 2026-11-30 |
| AR-05-08 | T-05-SC-08 | 05-08 is docs/tests only | Plan-time disposition (05-08), basis checked | 2026-11-30 |

### Residual risks (documented, non-blocking)

- **Live behaviour untested (OD-1):** real tart, SCK recorder, signing identity, keychain search list and TCC grants are exercised only by stubs until the owner-present smoke test.
- **Scene scripts run unsandboxed on the host (WR-10 partial):** the scene's sha256 and line count are printed and recorded, and the user is shown the scene before a take. A declarative step format would be the real fix (owner decision, deferred).
- **`security(1)` passwords on argv (WR-09):** `-p/-P/-k` have no stdin or file form; the keychain is dedicated and short-lived.
- **Middle-wildcard rules** are tested with the routing test's own matcher, not against the live Claude Code permission prompt.
- **Catalog image pinned by tag, not digest:** pull goes through the catalog regex and the `golden.sh run` prompt (not pre-approved).
- **Published default guest password** is printed in the human-stop text so the user can unlock Settings in the guest (public, documented constant).

---

## Security Audit Trail

| Audit Date | Threats Total | Closed | Open | Run By |
|------------|---------------|--------|------|--------|
| 2026-11-30 | 42 | 42 | 0 | gsd-security-auditor at b177671 (verdict SECURED; Notes 1–3 raised) |
| 2026-11-30 | 42 | 42 | 0 | orchestrator after review fixes 1ace1fc..bb7d8d9 (Notes 1–3 fixed in db3f68b, cb022b8, c54ba35); gate re-run on cb45a3c |

---

## Sign-Off

- [x] All threats have a disposition (mitigate / accept / transfer)
- [x] Accepted risks documented in Accepted Risks Log
- [x] `threats_open: 0` confirmed
- [x] `status: verified` set in frontmatter

**Approval:** verified 2026-11-30
