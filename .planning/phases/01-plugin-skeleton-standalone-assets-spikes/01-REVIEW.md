---
phase: 01-plugin-skeleton-standalone-assets-spikes
reviewed: 2026-11-29T00:00:00Z
depth: standard
files_reviewed: 25
files_reviewed_list:
  - .claude-plugin/marketplace.json
  - .claude-plugin/plugin.json
  - .gitattributes
  - .github/workflows/leak-guard.yml
  - .gitignore
  - CREDITS.md
  - LICENSE
  - README.md
  - scripts/clean-install-test.sh
  - scripts/leak-allow.txt
  - scripts/leak-patterns.txt
  - scripts/leak-scan.sh
  - skills/brag-plus/SKILL.md
  - skills/brag-plus/assets/manifest.json
  - skills/brag-plus/assets/sfx/kenney-impact-sounds/License.txt
  - skills/brag-plus/assets/sfx/kenney-interface-sounds/License.txt
  - skills/brag-plus/assets/sources.json
  - skills/brag-plus/references/audio.md
  - skills/brag-plus/references/gotchas.md
  - skills/brag-plus/references/length-and-series.md
  - skills/brag-plus/references/planning.md
  - skills/brag-plus/references/storyboard.md
  - skills/brag-plus/references/tones.md
  - skills/brag-plus/scripts/build_assets_manifest.py
  - tests/test_build_assets_manifest.py
findings:
  critical: 1
  warning: 12
  info: 9
  total: 22
  necessity: 1
status: issues_found
---

# Phase 1: Code Review Report

**Reviewed:** 2026-11-29
**Depth:** standard
**Files Reviewed:** 25
**Status:** issues_found

## Summary

I read all 25 files and ran the checks that could be run locally. `leak-scan.sh` reports clean and `build_assets_manifest.py --check` reports OK for 30 assets. All 14 unit tests pass, and `shellcheck` is clean on both shell scripts. The `actions/checkout` SHA pin resolves to tag v7.0.1. The CREDITS music sha256 values match `manifest.json`. The 25 sound-effect filenames in `audio.md`, `tones.md` and `CREDITS.md` all exist in the manifest.

The problems are mostly in the leak guard itself and in doc/instruction consistency.

- **Leak guard fails open.** An invalid regex makes `leak-scan.sh` print "clean". I reproduced this.
- **Allow-list hides real leaks.** Its patterns suppress whole lines, so a leak that shares a line with an allowed token passes. I reproduced this too.
- **CI loses its host/user rule silently.** When the secret is absent, the scan reports clean with no notice.
- **Docs contradict each other.** README and SKILL.md disagree about whether the storyboard exists. The music slot names are ambiguous. The storyboard example row breaks its own timing rule.
- **Manifest tool gaps.** `build_assets_manifest.py` says every problem is an error, but it silently skips some inputs.

## Critical Issues

### CR-01: leak-scan fails open when any pattern fails to compile

**File:** `scripts/leak-scan.sh:22`
**Issue:** `grep -I -n -E -f "$extra" -- "$f" 2>/dev/null | grep -v -E -f "$ALLOW" || true` discards grep's stderr and its exit status. If the combined pattern file is invalid, grep exits 2 with no output, and the pipeline then reports "clean" with exit 0. In CI, a malformed `LEAK_EXTRA_REGEX` secret (for example an unbalanced paren) disables all the base patterns as well. Locally, a `$USER` or hostname containing regex metacharacters, such as `c++`, `(` or `[`, can do the same.

I reproduced it. A tree containing a planted macOS home-folder path fails normally (rc=1). The same tree with `CI=1 LEAK_EXTRA_REGEX='(unclosed'` prints `leak-scan: clean` with rc=0. A guard whose only job is to block leaks must not turn its own configuration errors into a pass.

**Fix:** Validate the pattern file once, before the loop, and distinguish "no match" (grep rc 1) from "error" (rc >= 2).
```bash
rc=0; grep -E -f "$extra" /dev/null 2>/dev/null || rc=$?
[ "$rc" -le 1 ] || { echo "leak-scan: invalid pattern file or LEAK_EXTRA_REGEX" >&2; exit 2; }
# in the loop: do not swallow grep errors
set +e; raw="$(grep -I -n -E -f "$extra" -- "$f")"; g=$?; set -e
[ "$g" -le 1 ] || { echo "leak-scan: grep failed on $f" >&2; exit 2; }
out="$(printf '%s\n' "$raw" | grep -v -E -f "$ALLOW" || true)"
```
Also escape the `$USER` and hostname words before embedding them, for example with `sed 's/[][\.*^$+?(){}|/]/\\&/g'`.

## Warnings

### WR-01: Allow-list suppresses whole lines, so a real leak can share a line with an allowed token

**File:** `scripts/leak-scan.sh:22`, `scripts/leak-allow.txt:1-4`
**Issue:** `grep -v -E -f "$ALLOW"` drops any matched line that contains any allow pattern anywhere. I reproduced it: a file holding a planted macOS home path and an example.com address on one line is not reported, while the same line without the example address is. The same applies to `/home/runner`, which is also unanchored, so a longer path that merely starts with it, and a line holding both it and another user's Linux home path, both pass.
**Fix:** Allow per match, not per line. Use `grep -o` with the patterns to extract matched substrings, filter those against an anchored allow-list (`^/home/runner$`, `^[^@]+@example\.(com|org|net|invalid)$`), and fail if any remain.

### WR-02: CI silently runs without the host/user rule when the secret is unset

**File:** `scripts/leak-scan.sh:11-13`, `.github/workflows/leak-guard.yml:15-16`
**Issue:** On fork PRs, and on any repo where `LEAK_EXTRA_REGEX` is not configured, the secret expands to an empty string. The script skips the extra rule with no output, and the job is green and says only "leak-scan: clean". The header comment promises an extra rule in CI, but nothing tells the reader whether it ran.
**Fix:** Print `leak-scan: note: LEAK_EXTRA_REGEX not set, user/host rule not applied` to stderr. Or require it (`exit 2`) on pushes to the default branch.

### WR-03: Workflow has no job timeout and no concurrency control

**File:** `.github/workflows/leak-guard.yml:8-10`
**Issue:** The `guard` job has no `timeout-minutes`, so a hang uses the 6-hour default. There is no `concurrency` group with `cancel-in-progress`, so every push to a PR branch stacks runs. Triggers on both `push` and `pull_request` also run the job twice for same-repo PR branches.
**Fix:** Add `timeout-minutes: 10` and `concurrency: { group: leak-guard-${{ github.ref }}, cancel-in-progress: true }`. Optionally restrict `push` to `branches: [main]`.

### WR-04: README says the storyboard "comes next"; SKILL.md and references already deliver it

**File:** `README.md:9`, `skills/brag-plus/SKILL.md:10,23,31-34`
**Issue:** README Status says "writes a plan (the storyboard comes next)". SKILL.md, storyboard.md, tones.md, length-and-series.md and audio.md all implement a working stage 2 that writes `storyboard.md`. One of the two is wrong, and users read README first.
**Fix:** Update README Status to say the version interviews, writes `facts.md` and `plan.md`, and writes `storyboard.md`; rendering, voice-over, captions and delivery are not included yet.

### WR-05: Skill and plugin descriptions promise a video that this version cannot produce

**File:** `skills/brag-plus/SKILL.md:3`, `.claude-plugin/marketplace.json:9`, `.claude-plugin/plugin.json:4`
**Issue:** The SKILL.md `description` is the auto-trigger text. It says "Make a narrated, web-ready ... video with voice-over and music" and triggers on "make a launch video". The body says the skill only plans and storyboards, and "Never claim that a video was produced". The marketplace description adds "voice-over, music and three visual modes". A user's "make a hero video" request will invoke a planning-only skill, which is a mismatch between the advertised and actual behavior.
**Fix:** Describe current capability in `description` (for example "Plan and storyboard a narrated product video ... (rendering not yet included)"), and widen it when later phases ship.

### WR-06: Music "slots" are ambiguous: four of five tracks carry the tag `upbeat`

**File:** `skills/brag-plus/references/audio.md:16-39`, `skills/brag-plus/assets/sources.json:14,28,54,67`
**Issue:** audio.md says slots are "chosen by tag, then by file" and maps presets to slots named `upbeat`, `bright` and `cinematic`. In the manifest, `upbeat` is on Vol 12, Vol 1, Vol 10 and Vol 11. `bright` (Vol 1) is also tagged `upbeat`, and Vol 10 and 11 share the identical tag set `upbeat, alternate`. A model following "tag upbeat" cannot tell Vol 12 (the default) from the other three, and `default`/`yc-parody` could legitimately get Vol 1, which is meant for `chaotic`/`app-store`. tones.md says "Prefer the upbeat slot" without a tiebreaker.
**Fix:** Define the slot rule in audio.md as the unique tag: `default` is the upbeat slot, `bright` is the bright slot, `cinematic` is the cinematic slot, and `alternate` is the rotation pool. Give the manifest a unique `slot` tag, or drop the shared `upbeat` tag.

### WR-07: Stage 2 "Read first" list omits `audio.md` and `gotchas.md`, which the stage depends on

**File:** `skills/brag-plus/SKILL.md:31-34`
**Issue:** The stage table lists `storyboard.md`, `tones.md` and `length-and-series.md` for stage 2. The storyboard's Music/SFX cue column requires `audio.md`, and SKILL.md rule 43 says music and SFX come only from the manifest, which `audio.md` is the only file that explains how to read. A model that follows the table literally never loads `audio.md` or the manifest, and the cues come from `tones.md` filenames alone. The credit rules and the manifest-only rule are then never in context.
**Fix:** Add `references/audio.md` (and `assets/manifest.json`) to the stage 2 row, and note the gotchas re-read in the table.

### WR-08: Run-folder slug has no sanitization rule

**File:** `skills/brag-plus/SKILL.md:25`
**Issue:** The skill creates `brag-plus-runs/{YYYY-MM-DD}-{slug}/` under the cwd. `{slug}` comes from the topic, which can be a user's argument or text read from project files (the file contents are treated as untrusted data elsewhere in the skill). Nothing says to restrict it to `[a-z0-9-]`. A topic containing `../` or path separators could make the model create or write files outside the intended folder.
**Fix:** State: "slug = lowercase topic, characters other than a-z, 0-9 and hyphen replaced by `-`, at most 40 characters; never contains `/` or `..`."

### WR-09: The storyboard example row breaks the file's own fit rule

**File:** `skills/brag-plus/references/storyboard.md:29,37`
**Issue:** Row S2 spans 4.5 - 9.5, which is 5.0 s. Its cue "Drag a task to Today and Tidy sorts the rest of the week around it." is 67 characters, which is 5.15 s at the default 13 characters per second. Line 37 says the cue must "fit inside the scene with a little air". The canonical example overruns its scene, and a model copying it will reproduce the error.
**Fix:** Extend the scene to about 6 s (4.5 - 10.5), or shorten the cue to 55 characters or fewer.

### WR-10: `.gitignore` omits `venv/` and `.venv/`, which the project's own convention creates

**File:** `.gitignore`, `scripts/leak-scan.sh:27`, `scripts/clean-install-test.sh:47`
**Issue:** The project instructions mandate `python3 -m venv venv`. Both scripts enumerate `--cached --others --exclude-standard`, so an unignored `venv/` is scanned (site-packages is full of emails, macOS home paths and local-network host names, so the local scan fails). `clean-install-test.sh` also copies the whole venv into the throwaway repo and then runs `plugin validate --strict` on it. A fresh clone that follows the project's environment rule breaks the local checks.
**Fix:** Add `venv/`, `.venv/`, `*.pyc` and `.pytest_cache/` to `.gitignore`.

### WR-11: The manifest builder silently skips hidden directories, dotfiles and every `License.txt`, contrary to its stated contract

**File:** `skills/brag-plus/scripts/build_assets_manifest.py:98-101`
**Issue:** The docstring says "Every problem is an error ... no silent defaults". `dirnames` drops any directory starting with `.` and `filenames` drops any name starting with `.`, with no error. A file such as `sfx/.cache/x.mp3` or `music/.hidden.mp3` ships with the plugin but is never manifested, hashed or license-checked. `License.txt` is skipped by name before the symlink check, so a symlinked `License.txt` is accepted silently. Nothing verifies that each CC0 pack folder actually has a `License.txt`, though CREDITS.md says one ships next to each folder.
**Fix:** Skip only an explicit allow-list of junk (`.DS_Store`) and error on any other hidden entry. Check symlinks before the name skip. Require `License.txt` in every sfx pack directory.

### WR-12: `--check` cannot detect duplicate or malformed entries in `manifest.json`

**File:** `skills/brag-plus/scripts/build_assets_manifest.py:186-190`
**Issue:** `have = {a.get("path"): a ...}` collapses duplicate path entries. A manifest with the same asset listed twice (a bad merge, for example) passes `--check` as long as the last copy matches. Extra top-level keys are ignored. A non-hashable `path` (for example `[]`) raises `TypeError` and a traceback instead of a clean `ERROR:` line. This is the CI gate that guards the license and attribution data.
**Fix:** Count paths before building the dict and report `DUPLICATE <path>`. Reject non-string paths and non-empty extra keys, or compare `serialize(expected)` to the file text for an exact check.

## Info

### IN-01: The `sed` file-name prefix breaks on `|`, `&` and `\` in names

**File:** `scripts/leak-scan.sh:24`
**Issue:** `sed "s|^|$f:|"` interpolates the file name into the script. I reproduced it with a file named `we|rd&name.txt`: sed errors with "bad flag in substitute command" and the real finding is not printed. The scan still fails closed, but the leak report is lost.
**Fix:** Use `grep -H -n` to get `file:line:` natively, or `awk -v f="$f" '{print f ":" $0}'`.

### IN-02: Cargo-culted pattern: the CI step creates a venv for stdlib-only scripts

**File:** `.github/workflows/leak-guard.yml:20-28`
**Category:** necessity
**Issue:** The step is named "Python venv (standard library only)". The scripts import only the standard library, and the invocations already use `python -I`. The venv isolates nothing, because no packages are installed (the global-install risk that the project rule targets does not occur here). It adds a step and a `$RUNNER_TEMP` dependency to every run. This rests on judgment, because the project convention could make it deliberate.
**Fix:** Call `python3 -I ...` directly, or keep the venv only to mirror local convention and say so in a comment.

### IN-03: `clean-install-test.sh` has an undocumented dependency and an exclusion mismatch with `leak-scan.sh`

**File:** `scripts/clean-install-test.sh:47-48`, `scripts/leak-scan.sh:27`
**Issue:**
- `bsdtar` is required but not listed in the header. It is present on macOS but usually absent on Linux. `jq` and `claude` are also assumed.
- Staged mode excludes only `.claude/worktrees`, so `.claude/` and `.planning/` (which leak-scan excludes) are copied into the "clean" repo.
- `--source` mode skips `plugin validate`.

**Fix:** Add a prerequisite check (`command -v bsdtar jq claude`) with a clear message, fall back to `tar` where available, and say in the header that `.planning` and `.claude` are copied.

### IN-04: audio.md says tones "may lower" mix levels, but `chaotic` raises them

**File:** `skills/brag-plus/references/audio.md:46`, `skills/brag-plus/references/tones.md:103`
**Issue:** audio.md sets bed 0.30 and duck 0.10 and says a tone "may lower these levels". The chaotic tone sets bed 0.38 and duck 0.14, which are higher. The sentence is wrong, and a model that treats the audio.md values as ceilings will clamp the chaotic tone.
**Fix:** Change to "may change these levels; use the tone's numbers when given".

### IN-05: The minimum of 3 scenes contradicts the per-scene range at short lengths

**File:** `skills/brag-plus/references/length-and-series.md:15`, `skills/brag-plus/references/tones.md:5-7`
**Issue:** The rule says scene count is "never fewer than 3" and also "if [seconds per scene] do not [stay in range], change the scene count, not the range". For deadpan (6 to 8 s scenes) at 15 s, three scenes gives 5 s each, which is out of range. The same applies to any tone at 10 s. The two constraints cannot both hold, and no precedence is given.
**Fix:** State which wins, for example "the range wins; use fewer than 3 scenes only below 12 s", or document the exception.

### IN-06: Source metadata fields have unclear or unvalidated semantics

**File:** `skills/brag-plus/assets/sources.json:13-14,81`, `skills/brag-plus/scripts/build_assets_manifest.py:20-31,51,162`
**Issue:**
- `downloaded: 2026-11-29` is set on files that were copied from /brag's bundle, not downloaded from ende.app or kenney.nl (CREDITS.md says so). The field name misstates provenance, and the value is not validated as a date.
- `modified: false` sits next to an attribution that says "Edited: trimmed, faded and mixed". The flag's meaning (the bundled file versus a derived video) is undocumented.
- `note` is an unvalidated extra key that flows into `manifest.json`, so a typo such as `licence` would pass silently.
- `schemaVersion: true` passes the `!= 1` check, because `True == 1` in Python.

**Fix:** Rename or document these fields (`bundled_on`, with a comment on what `modified` means). Validate the date format. Whitelist allowed keys. Check `type(v) is int`.

### IN-07: Music license evidence is second-hand and points to a path that is not shipped

**File:** `CREDITS.md:41`
**Issue:** The CC BY 4.0 claim for the five tracks rests on /brag's README, because the ende.app page was not reachable (CREDITS.md says so honestly). The evidence file `.planning/research/ende-license.md` is cited from a shipped document, but `.planning` is excluded from scans and planned to be cleaned up in Phase 6 (see the comment at `leak-scan.sh:19`). The reference will dangle, and the license risk will have no recorded basis.
**Fix:** Re-verify the license at the source before release and record the URL and date in CREDITS.md. Remove or inline the reference to the `.planning` file.

### IN-08: The audio.md music table hard-codes file names and lengths that are not checked

**File:** `skills/brag-plus/references/audio.md:12,18-24`
**Issue:** audio.md says "Never hard-code a track title", yet the table hard-codes tags, paths and lengths ("this table mirrors" the manifest). Nothing in CI compares the table to `manifest.json`, so a retag or rename drifts silently. The Length column has no source in the manifest.
**Fix:** Remove the table in favor of "select by the slot rule from manifest tags", or add a CI check that every path in audio.md exists in `manifest.json`.

### IN-09: Leak patterns are case-sensitive and have some noisy matches

**File:** `scripts/leak-patterns.txt:1-3,8`, `scripts/leak-scan.sh:14-16`
**Issue:**
- `/Users/` and `[A-Za-z]:\\Users\\` miss lower-case macOS and Windows user-folder paths, although macOS and Windows file systems are case-insensitive.
- Pattern 8 `[A-Za-z0-9-]+\.(local|lan|home\.arpa)` flags ordinary file names that end in `.local`, such as a dotenv override file.
- The local `$USER` rule is unescaped (a `.` in the name is a wildcard) and case-sensitive, and a short username matches ordinary words.

**Fix:** Run grep with `-i` (or add case variants), tighten pattern 8 to hostname-like use (`[A-Za-z0-9-]+\.local\b` outside file extensions), and escape the dynamic words (see CR-01).

---

_Reviewed: 2026-11-29_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
