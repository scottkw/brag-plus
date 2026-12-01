---
phase: 03-voice-choice-formats-and-series
fixed_at: 2026-11-29T23:30:00Z
review_path: .planning/phases/03-voice-choice-formats-and-series/03-REVIEW.md
iteration: 1
findings_in_scope: 10
fixed: 10
skipped: 0
status: all_fixed
---

# Phase 3: Code Review Fix Report

**Fixed at:** 2026-11-29T23:30:00Z
**Source review:** .planning/phases/03-voice-choice-formats-and-series/03-REVIEW.md
**Iteration:** 1

**Summary:**
- Findings in scope: 10 (CR-01, CR-02, WR-01 to WR-08)
- Fixed: 10
- Skipped: 0
- Out of scope (fix_scope critical_warning): IN-01, IN-02, IN-03 and IN-04 (the necessity finding). They stay open in REVIEW.md.

Every fix is one commit on `main`, made with normal hooks, not pushed. Each fix has a regression test, and each new test was checked to fail against the pre-fix code.

## Fixed Issues

### CR-01: ElevenLabs API key is echoed to stderr when the key contains a CR/LF

**Files modified:** `skills/brag-plus/scripts/eleven.py`, `tests/test_eleven.py`
**Commit:** b1f9b52
**Applied fix:** `api_key()` checks the key against `KEY_SHAPE` (printable ASCII, 8 to 256 characters) and raises a `ValueError` that names no part of the value. `Client.request` also catches the transport `ValueError` and re-raises `ElevenError(0, "bad_request")` with no cause chained, so `http.client`'s quoted header value cannot reach any message. The `KEY_SHAPE` pattern is marked `[ASSUMED]`; no live key was available to confirm the real shape (the module header already lists the key shape as unverified). Tests: a key `sk_abc123\ndef456` run through `status`, `voices` and `synth` leaves no fragment in stdout or stderr and sends no request; a direct `Client.request` with that key raises an error that does not quote it.

### CR-02: Series player "Up next", Replay and "This clip did not load" are hidden behind the video

**Files modified:** `skills/brag-plus/assets/player/player.css`, `scripts/series-player-test.sh`
**Commit:** 3a47880
**Applied fix:** `.bp-ended` and `.bp-error` inside the panel are now `position:absolute; inset:0; z-index:2` flex boxes with a dim background. `.bp-duration` is positioned bottom-right at `z-index:1` with `pointer-events:none`. The `[hidden]` rule moved to the end and was made as specific as the panel overlay rules (`.bp-series .bp-panel [hidden]`). An intermediate attempt left it less specific, so the hidden overlays showed and covered the poster; the browser test caught that. The page-level `.bp-error` (the clip-list problem alert, outside the panel) is deliberately not absolutely positioned.
`series-player-test.sh` now hit-tests: `visibleButtons` keeps a button only when `elementFromPoint` at its centre is the button. Next, Replay and Try again are clicked with real pointer clicks (`page.click`), not JS `.click()`. It also checks that Try again hides the error and that the duration badge is stacked inside the panel. The new assertions fail against the old CSS ("Next and Replay are reachable above the video:" with an empty list) and pass now.

### WR-01: A symlinked static folder lets `wire_hero.py apply` write media outside the project

**Files modified:** `skills/brag-plus/scripts/wire_hero.py`, `tests/test_wire_hero.py`
**Commit:** 132569f
**Applied fix:** `check_copy` now requires `inside(dest, root)` as well as `inside(dest, root / static_dir)`, and the refusal reads "resolves outside the project", matching `wire.md`. Test: `public` symlinked to a folder outside the project, plan, apply; apply exits 1, the outside folder stays empty and the project tree is unchanged.

### WR-02: `base_path` from the site config is injected unescaped into markup and the JSON clip list

**Files modified:** `skills/brag-plus/scripts/detect_site.py`, `skills/brag-plus/scripts/wire_hero.py`, `tests/test_detect_site.py`, `tests/test_wire_hero.py`
**Commit:** 61228af
**Applied fix:** `detect_site.base_path` returns `None` unless the value fullmatches `(?:/[A-Za-z0-9._~-]+)*/?` (the `series.BASE_RE` path rule). `wire_hero.cmd_plan` also refuses a prefix that is not `(?:/[A-Za-z0-9._~-]+)+/` before building any markup. Tests: hostile `basePath` values (a `</script>` payload, a backslash, a space, a newline) give no base path; a hostile `base_path` injected into `plan` is refused and writes nothing under `RUN/wire`. A config with a hostile base now behaves as if it had none, so the media prefix falls back to `/brag/<slug>/`.

### WR-03: `wire_hero.py apply` runs `git status` in the user's repo

**Files modified:** `skills/brag-plus/scripts/wire_hero.py`, `skills/brag-plus/references/wire.md`, `tests/test_wire_hero.py`
**Commit:** 1e807cb
**Applied fix:** I dropped the call rather than hardening it. `git_warning` and the `subprocess` import are gone. This changes one documented behaviour: the "target with uncommitted changes gives a warning" line in `wire.md` (and the docstring's "one read-only `git status`") no longer applies, and both now say apply never runs git and the user reviews with `git diff`. The SKILL.md and `wire.md` rule "never run git commands" now holds with no exception. I chose dropping over `-c core.fsmonitor=false` because hardening one config key leaves other repo-config execution paths (hooks, `core.pager`, `diff.external` and similar) and would still contradict the rule. Test: a repo with `core.fsmonitor` pointing at a script that touches a marker; apply succeeds and the marker never appears. The old `test_a_dirty_target_warns_and_still_applies` was replaced by this test.

### WR-04: `series.py` re-validation is partial, and malformed inputs crash with a traceback

**Files modified:** `skills/brag-plus/scripts/series.py`, `tests/test_series.py`
**Commit:** fac1265
**Applied fix:** `read_series` now requires `slug` to match `SLUG_RE` and be at most `MAX_SLUG`, `formats` a non-empty list inside `shapes.CHOICES`, and `clips` a list of `MIN_CLIPS` to `MAX_CLIPS` (2 to 8). `read_delivery` requires the deliver json `base` to be a plain file-name stem (`[A-Za-z0-9][A-Za-z0-9._-]*`). `main` catches `KeyError`, `ValueError` and `TypeError` and prints `series: cannot read a recorded file (...)` with exit 1, no traceback. Tests: bad slug, formats and clips fail `check` and `player` with a reason and no traceback; a deliver json `base` of `../../escape` (with its recorded sha updated to match) is refused; a `timing.json` without `video_end` gives the one-line message and leaves no half-built folder.

### WR-05: `audition.py make` trusts `lineup.json` for path building and `rmtree`

**Files modified:** `skills/brag-plus/scripts/audition.py`, `tests/test_audition.py`
**Commit:** 7e2c3d3
**Applied fix:** I added `read_lineup()` and used it in `cmd_make` and `cmd_pick` (pick copies the chosen voice and model into `run.json`). It validates each entry: Kokoro voice in `KOKORO_VOICES` with a null model; ElevenLabs voice matching `eleven.VOICE_ID` with a model in `eleven.PRICE_MICRO`; `n` an int (not a bool) from 1 to 99; `name` a string. I validated the file on disk instead of rebuilding it from `build_lineup`, because rebuilding could change the list the user was shown if the environment changed between `lineup` and `make`. Failures raise `ValueError`, so the command exits 1 with a message naming `lineup.json`. Test: entries with a voice of `a/../../victim`, an `n` of `"1/../../x"`, a voice of `../x` and an unpriced model are each refused by both `make` and `pick`, and no synth call, no request and no change to a sibling folder occurs.

### WR-06: One corrupt `series.json` makes `reopen.py list` fail for every run

**Files modified:** `skills/brag-plus/scripts/reopen.py`, `tests/test_reopen.py`
**Commit:** 5028c5f
**Applied fix:** `run_row` reads `series.json` inside `try/except (OSError, ValueError, AttributeError)`. A bad file keeps the interview-derived series value and appends ` (series.json unreadable)` to the row, so the corruption stays visible. Test: four bad contents (`{nope`, `[1, 2]`, `"x"`, `null`) each give exit 0, a full five-row listing and the marker.

### WR-07: A paid ElevenLabs POST is retried on 5xx, which can bill beyond the approved count

**Files modified:** `skills/brag-plus/scripts/eleven.py`, `skills/brag-plus/references/voice.md`, `tests/test_eleven.py`
**Commit:** 8a23bf5
**Applied fix:** `retriable = status == 429 or (status >= 500 and method == "GET")`. A 5xx on the text-to-speech POST now surfaces at once (stop and ask). 429 still retries up to three times, on the reviewer's reasoning that the request was refused before any audio was made; that is not verified against live billing, so say so if you want 429 to stop and ask too. `voice.md` tells the agent that a server error on a paid request is not retried and to ask the user before running it again. Tests: a 500 on `synth` and on `speak` makes exactly one request and sleeps zero times (it previously made three); GET still retries a 500 twice.

### WR-08: `wire_hero.py apply` undoes partial work only for `OSError` and `ManifestError`

**Files modified:** `skills/brag-plus/scripts/wire_hero.py`, `tests/test_wire_hero.py`
**Commit:** a4ba897
**Applied fix:** the `except` is now `BaseException`, and it always runs `undo(...)` first. An ordinary `Exception` becomes the existing `Refusal("apply failed (...); every change was undone")`. A non-`Exception` (`KeyboardInterrupt`, `SystemExit`) prints "interrupted; every change was undone" to stderr and re-raises, so cancelling is never swallowed. Tests inject a failure at the last step (`manifest.write_doc`): `KeyError` gives exit 1 and `KeyboardInterrupt` propagates; in both the project tree, `run.json` and `wire-applied.json` are back to their pre-apply state.

**Status note:** none of these changes is a logic-only fix that Tier 1 and Tier 2 cannot cover, but WR-02 (the validation patterns), WR-04 (the accepted ranges) and WR-07 (which statuses retry) are policy choices a human may want to confirm. They are marked fixed with tests.

## Skipped Issues

None.

## Verification

Run in the main checkout (`<repo>`), not an isolated worktree. You asked for commits on `main` and the gate needs `venv/`, which a fresh worktree does not have, so no worktree, temp branch or recovery sentinel was created. The numbers below reproduce from the tree you are looking at.

Final gate, run after all fixes, exit 0:

| Check | Result |
|-------|--------|
| `ruff check --select E,F,W,I,B,UP,ANN --target-version py310 skills/brag-plus/scripts tests` | All checks passed |
| `ruff format --check skills/brag-plus/scripts tests` | 47 files already formatted |
| `mypy --strict skills/brag-plus/scripts/*.py tests/*.py` | no issues in 42 source files |
| `python -I -m unittest discover -s tests` | Ran 473 tests, OK (none skipped) |
| `bash scripts/leak-scan.sh` | clean |
| `bash scripts/series-player-test.sh` | OK, including the new hit-test and real-click checks |

No live ElevenLabs call was made; the tests use the local mock server only. No package was installed.

Not done: IN-01 to IN-04 (out of scope for this run). The owner-check items from the plan summary are untouched.

---

_Fixed: 2026-11-29T23:30:00Z_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 1_

---

## Iteration 2 (info findings)

**Fixed at:** 2026-11-29
**Scope:** IN-01, IN-02, IN-03, IN-04 (the owner asked for these)
**Summary:** in scope 4, fixed 4, skipped 0. Commits are on `main`, with normal hooks and no push.

### IN-02: `scaffold.py` writes files named from unvalidated cue ids

**Files modified:** `skills/brag-plus/scripts/scaffold.py`, `tests/test_scaffold.py`
**Commit:** cafb586
**Applied fix:** `scaffold.py` now has its own `CUE_ID = [A-Za-z0-9_-]{1,32}`, the same pattern as `eleven.py`. `build` checks every `timing.json` cue id with it, right after the composition-id check and before any copy, and refuses with exit 1. Test: a cue id of `../../../escape` exits 1 and writes neither `comp/index.html` nor `comp/assets`.

### IN-01: Series child slugs collide when the parent slug is long

**Files modified:** `skills/brag-plus/scripts/series.py`, `tests/test_series.py`
**Commit:** 905765b
**Applied fix:** the child slug is now the parent slug cut to `MAX_SLUG - len("-<id>")` characters, with trailing hyphens stripped, plus `-<id>`. The clip id is never truncated, so distinct clip ids give distinct slugs. Test: a 40-character parent slug with clip ids `one` and 24 `b`s gives two distinct slugs, each ending in its clip id and within `MAX_SLUG`. It fails on the old code. Not added: a uniqueness check inside `init`. Distinct ids already give distinct suffixes, and a collision would need a parent slug and clip ids built to overlap on hyphens. Say if you want the explicit refusal anyway.

### IN-03: `series.py init` deletes the clips file at any absolute path

**Files modified:** `skills/brag-plus/scripts/series.py`, `tests/test_series.py`, `skills/brag-plus/references/series.md`
**Commit:** c2b463d
**Applied fix:** `init` now deletes the clips file only when `clips_file.resolve().parent == run.resolve()`, which is the documented `<RUN>/clips.json`. A clips file anywhere else is left in place. It does not refuse, so the call still succeeds. The `series.py` docstring and `references/series.md` say so. Tests: the existing delete test now puts the file in the run folder; a new test shows a file outside the run folder survives a successful `init`. The shared test helper `init_clips` writes outside the run folder, so those clips files are now left behind in temp dirs. That is harmless.

### IN-04: Phantom `--skill` argument on `wire_hero.py plan`

**Files modified:** `skills/brag-plus/scripts/wire_hero.py`, `skills/brag-plus/references/wire.md`
**Commit:** 48a9158
**Applied fix:** removed the `--skill` argument from the `plan` parser and from the two command lines in `wire.md` (plan, and the unwire plan). The script finds its siblings through `Path(__file__)`, so nothing depended on it. No new test: removing an argument leaves nothing worth asserting beyond the existing 40 wire tests, which pass. The `SKILL.md` pre-approval pattern `wire_hero.py plan *` is a wildcard and needed no change. This is a necessity finding (it removes an argument), so treat it as `fixed: requires human verification`. One consequence: an older command line that still passes `--skill` to `plan` now exits 2 (unknown argument).

### Verification (iteration 2)

Run in the main checkout (`<repo>`), not an isolated worktree, as in iteration 1. No worktree, temp branch or sentinel was created. Gate run after all four fixes:

| Check | Result |
|-------|--------|
| `ruff check --select E,F,W,I,B,UP,ANN --target-version py310 skills/brag-plus/scripts tests` | All checks passed |
| `ruff format --check skills/brag-plus/scripts tests` | 47 files already formatted |
| `mypy --strict skills/brag-plus/scripts/*.py tests/*.py` | no issues in 42 source files |
| `python -I -m unittest discover -s tests` | Ran 476 tests, OK |
| `bash scripts/leak-scan.sh` | clean |

No live ElevenLabs call was made and no package was installed. I did not touch `.planning/` except this file. A modified `01-VERIFICATION.md` in the working tree came from the Phase 1 verifier and was not staged by any of these commits.

_Fixed: 2026-11-29_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 2_
