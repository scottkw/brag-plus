---
phase: 03-voice-choice-formats-and-series
reviewed: 2026-11-29T22:08:02Z
depth: standard
files_reviewed: 50
files_reviewed_list:
  - .claude-plugin/marketplace.json
  - .claude-plugin/plugin.json
  - README.md
  - scripts/e2e-live-test.sh
  - scripts/fixture-pipeline-test.sh
  - scripts/leak-patterns.txt
  - scripts/series-player-test.sh
  - skills/brag-plus/SKILL.md
  - skills/brag-plus/assets/composition/index.skeleton.html
  - skills/brag-plus/assets/embed.template.html
  - skills/brag-plus/assets/player/player.css
  - skills/brag-plus/assets/player/player.js
  - skills/brag-plus/references/compose.md
  - skills/brag-plus/references/deliver.md
  - skills/brag-plus/references/formats.md
  - skills/brag-plus/references/length-and-series.md
  - skills/brag-plus/references/planning.md
  - skills/brag-plus/references/reopen.md
  - skills/brag-plus/references/review.md
  - skills/brag-plus/references/series.md
  - skills/brag-plus/references/voice.md
  - skills/brag-plus/references/wire.md
  - skills/brag-plus/scripts/audition.py
  - skills/brag-plus/scripts/deliver.py
  - skills/brag-plus/scripts/detect_site.py
  - skills/brag-plus/scripts/eleven.py
  - skills/brag-plus/scripts/encode.py
  - skills/brag-plus/scripts/manifest.py
  - skills/brag-plus/scripts/reopen.py
  - skills/brag-plus/scripts/review.py
  - skills/brag-plus/scripts/scaffold.py
  - skills/brag-plus/scripts/series.py
  - skills/brag-plus/scripts/shape_guard.py
  - skills/brag-plus/scripts/shapes.py
  - skills/brag-plus/scripts/stages.py
  - skills/brag-plus/scripts/wire_hero.py
  - tests/mock_eleven_server.py
  - tests/series_fixture.py
  - tests/test_audition.py
  - tests/test_deliver.py
  - tests/test_detect_site.py
  - tests/test_eleven.py
  - tests/test_encode.py
  - tests/test_manifest.py
  - tests/test_reopen.py
  - tests/test_review.py
  - tests/test_series.py
  - tests/test_shape_guard.py
  - tests/test_stages.py
  - tests/test_wire_hero.py
findings:
  critical: 2
  warning: 8
  info: 4
  total: 14
  necessity: 1
status: issues_found
---

# Phase 3: Code Review Report

**Reviewed:** 2026-11-29T22:08:02Z
**Depth:** standard
**Files Reviewed:** 50
**Status:** issues_found

## Summary

Source (scripts, player assets, SKILL.md, manifests) was read in full. The shell harnesses and reference docs were read for wrong commands and claims that contradict the code. The test files were skimmed for what they assert, not line by line. The necessity rubric (`necessity-review.md`) was read.

The security-critical design holds up in most places:
- **Paid calls:** `eleven.py synth` and `audition.py make` compute the billable count themselves and refuse on any mismatch before a request is built. Neither is pre-approved in SKILL.md.
- **Licence acknowledgement:** `eleven.py ack` is not pre-approved. No pre-approved command can write `commercial_ack`: `status` only preserves it, and `manifest.py` has no verb for it. `deliver.py` refuses on any failure to confirm the plan.
- **Site writes:** `wire_hero.py apply` is not pre-approved. `plan` writes only inside `RUN/wire/`. Hash-bound apply with undo, atomic JSON writes, no `shell=True`, and `createElement` plus `textContent` only in `player.js` are all sound.
- **Redirects:** the redirect refusal in `eleven.py` (`_NoRedirect`) is correct.

I confirmed two real defects by running them:
- The ElevenLabs key is printed to stderr by a malformed-key edge case.
- The series player's "Up next", Replay and error overlays are invisible and unclickable because the video element covers them. The browser test cannot catch this.

I also confirmed two path and markup escapes in the site-wiring path.

## Critical Issues

### CR-01: ElevenLabs API key is echoed to stderr when the key contains a CR/LF

**File:** `skills/brag-plus/scripts/eleven.py:139-141` (`api_key`), `:179-191` (`Client.request`), `:849-851` (`main`)
**Issue:** `api_key()` only `.strip()`s the ends. A key with an embedded newline or other illegal header byte reaches `urllib` unchanged. `http.client.putheader` then raises `ValueError("Invalid header value b'<the whole key>'")`. That exception is not a `URLError`, so `Client.request` does not wrap it. `main()` catches `ValueError` and prints `eleven: {exc}`, so the full key goes to stderr, which is the Claude transcript.

Reproduced:

```
ELEVENLABS_API_KEY=$'sk_abc123\ndef456' python3 -I eleven.py status
-> eleven: Invalid header value b'sk_abc123\ndef456'
```

The module docstring and the phase's central invariant ("never printed, logged or written") are violated. The same path is reachable through `audition.py` (`main` also prints `ValueError`), `voices`, `estimate` and `synth`.

**Fix:** validate the key shape without echoing it, and wrap `ValueError` from the transport.

```python
KEY_SHAPE = re.compile(r"[\x21-\x7e]{8,256}")


def api_key() -> str | None:
    key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    if not key:
        return None
    if not KEY_SHAPE.fullmatch(key):
        raise ValueError(
            "ELEVENLABS_API_KEY holds characters that cannot be sent"
        )  # no value
    return key
```

Also add to `Client.request`: `except ValueError: raise ElevenError(0, "bad_request") from None` around `self._opener.open(...)`. Add a test that sets a key containing `\n` and asserts the key text is absent from stdout and stderr.

### CR-02: Series player "Up next", Replay and "This clip did not load" are hidden behind the video

**File:** `skills/brag-plus/assets/player/player.css:7-13`, `skills/brag-plus/assets/player/player.js:132-151`; test gap in `scripts/series-player-test.sh:122-123,156,166`
**Issue:** `.bp-video` and `.bp-poster` are `position:absolute; inset:0`. The overlays `.bp-ended`, `.bp-error` and `.bp-duration` that `build()` appends to the panel have no CSS at all. They stay in normal flow, and positioned elements paint above non-positioned content. Once a video exists it covers the "Next: ..." and "Replay clip" buttons, and the failure message and its "Try again" button. The duration badge is likewise under the poster. The documented fixed behaviour ("every clip but the last offers an Up next button at its end") is therefore invisible and unclickable for a mouse user.

Reproduced in headless Chromium against a built series folder. After dispatching `ended` on clip 1, `document.elementFromPoint` at the centre of the "Next:" button returns the `VIDEO` element (`{"topTag":"VIDEO","topClass":"bp-video","isBtn":false}`).

The maintainer test misses this. `visibleButtons()` uses `offsetParent !== null`, which is true for covered elements, and the test clicks the button through `.click()` in JS rather than at its position.

**Fix:** give the overlays their own positioned, stacked boxes, and make the test hit-test.

```css
.bp-series .bp-ended, .bp-series .bp-error { position: absolute; inset: 0; z-index: 2; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 0.75rem; background: rgba(0,0,0,0.7); color: #fff; }
.bp-series .bp-duration { position: absolute; right: 0.6rem; bottom: 0.6rem; z-index: 1; color: #fff; }
```

Keep `.bp-series [hidden] { display: none; }` after them, and make sure it still wins. In `series-player-test.sh`, assert `document.elementFromPoint(centre of the button) === button` for the Next, Replay and failed overlays.

## Warnings

### WR-01: A symlinked static folder lets `wire_hero.py apply` write media outside the project

**File:** `skills/brag-plus/scripts/wire_hero.py:813-834` (`check_copy`), `:894-906` (`cmd_apply`)
**Issue:** `check_copy` tests `inside(dest, root / static_dir)`. `inside()` resolves both sides, so if `public` is a symlink to a folder outside the project, the base resolves to that outside folder and the destination "is inside" it. `dest.write_bytes` then writes the media files outside `--root`. The parent-folder creation check (`root in p.parents`) is lexical, so it does not catch this either. Verified with `root/public -> ../outside`: `inside(dest, root/"public")` is `True`, `inside(dest, root)` is `False`.

`references/wire.md:39` states apply refuses "when a copy destination ... leaves the project". Targets and deletes are checked against `root` (`read_target`, `check_delete`), so the copy path is the odd one out. Unwire then refuses to delete the same files, leaving them orphaned.

**Fix:** in `check_copy`, also require `inside(dest, root)`, and refuse when `(root / static_dir)` is a symlink or does not resolve under `root`:

```python
if not inside(dest, root) or not inside(dest, root / static_dir):
    raise Refusal(f"{item['dest']}: resolves outside the project")
```

### WR-02: `base_path` from the site config is injected unescaped into markup and the JSON clip list

**File:** `skills/brag-plus/scripts/detect_site.py:139-150` (`base_path`), `skills/brag-plus/scripts/wire_hero.py:728,268` (`prefix`, `series_source`)
**Issue:** `base_path()` accepts `(/[^'"]*)`, so `<`, `>`, `\`, spaces and newlines are allowed. `cmd_plan` builds `prefix` from it, and `series_source` substitutes it into the series fragment after `series.py` has escaped everything. That fragment includes the `<script type="application/json" data-bp-clips>` block.

For example, `base: '/</script><img src=x onerror=alert(1)>/'` is matched verbatim (verified), so it ends up raw inside the JSON script element and breaks out of it in `.html`, `.astro` and `.njk` targets. A backslash corrupts or breaks the JSON. The JSX path is only partly protected: `end_script` rejects `<` in the clip list, but only after the substitution. The skill's threat model treats repo contents as untrusted data, and the user would be approving a diff of a hostile config's own making. `series.py` already restricts `--base` with `BASE_RE`, so the two inputs are validated inconsistently.

**Fix:** validate `base_path` with the same rule as `series.BASE_RE` (`(?:https://[A-Za-z0-9.-]+)?(?:/[A-Za-z0-9._~-]+)*/?`) inside `detect_site.base_path`, returning `None` when it does not match. Do the same check on `prefix` in `wire_hero.cmd_plan`, and refuse otherwise.

### WR-03: `wire_hero.py apply` runs `git status` in the user's repo, against SKILL.md's rule and with no hardening

**File:** `skills/brag-plus/scripts/wire_hero.py:786-797` (`git_warning`); `skills/brag-plus/SKILL.md:150`
**Issue:** SKILL.md says "Never run git commands". The script runs `git -C <root> status` per target. Git reads repo-local config, and `core.fsmonitor` (or an `fsmonitor` hook command) in a hostile cloned repo executes arbitrary commands on `git status`. The skill's own premise is that the repo is data, not trusted. The script docstring documents the call as "read-only", which understates this.

**Fix:** drop the warning, or harden it and reconcile the rule text:

```python
[
    "git",
    "-c",
    "core.fsmonitor=false",
    "-c",
    "core.untrackedCache=false",
    "-C",
    str(root),
    "status",
    "--porcelain",
    "--",
    rel,
]
```

If kept, amend the SKILL.md rule to name this single exception.

### WR-04: `series.py` re-validation is partial, and malformed inputs crash with a traceback

**File:** `skills/brag-plus/scripts/series.py:238-275` (`read_series`), `:286-346` (`read_delivery`), `:370-371` (`check`), `:550-564` (`cmd_player`), `:622-631` (`main`)
**Issue:**
- `read_series` is documented as "re-validated: its text ends up in a public page", but it never validates `slug` or `formats`, and never checks that `clips` is a non-empty list.
- `fragment()` writes `slug` unescaped into `id="bp-{slug}-tab-..."` attributes.
- `read_delivery` uses `meta["base"]` from the deliver JSON verbatim as a file name. `copy_checked(..., folder / name)` could then write outside the series folder if `base` held `../`. This needs both the deliver JSON and its recorded sha in `run.json` to be altered, so it is defence in depth.
- An empty or non-list `clips` raises `StatisticsError` or `TypeError` in `check`.
- `timing["video_end"]`, `cues["cues"]` and similar read in `cmd_player` raise `KeyError` or `ValueError`. `main` only catches `FileNotFoundError`, `Refusal` and `ManifestError`, so these print a traceback and exit 1 with no explanation.

**Fix:** in `read_series` require `SLUG_RE.fullmatch(data["slug"])`, `data["formats"]` a subset of `shapes.CHOICES`, and `2 <= len(clips) <= 8` as a list. In `read_delivery` require `re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", base)`. Add `KeyError, ValueError, TypeError` to the `main` handler with a `series: cannot read ...` message.

### WR-05: `audition.py make` trusts `lineup.json` for path building and `rmtree`

**File:** `skills/brag-plus/scripts/audition.py:169-178` (`kokoro_sample`), `:205-244` (`cmd_make`)
**Issue:** `make` re-reads `RUN/audition/lineup.json` from disk and never re-validates it. For Kokoro entries `entry["voice"]` goes straight into `audition / f"tmp-{voice}"`, `mkdir(parents=True)`, a destination file name and `shutil.rmtree(tmp)`. A value such as `a/../../..` walks out of the audition folder, and the `rmtree` then deletes whatever lies there. `entry["model"]` flows into the ElevenLabs request body, and `entry["n"]` is used with `:02d`. The file is written by this tool, but it sits in a folder an agent can edit with the Write tool, and `make` is where the money is spent.

**Fix:** in `cmd_make`, rebuild the entry list from `build_lineup(args.run)` (or validate each entry). Kokoro voice must be in `KOKORO_VOICES`, ElevenLabs voice must pass `eleven.check_voice_id`, model must be in `eleven.PRICE_MICRO`, and `n` must be an int. Refuse otherwise.

### WR-06: One corrupt `series.json` makes `reopen.py list` fail for every run

**File:** `skills/brag-plus/scripts/reopen.py:143-146` (`run_row`), `:158-169`
**Issue:** `run_row` guards `read_doc` but reads `series.json` bare. A malformed file raises `ValueError`, which aborts the whole listing with exit 1. A `series.json` that is valid JSON but not an object raises `AttributeError`, which is uncaught and prints a traceback. `reopen.py list` is the first command SKILL.md runs when any `brag-plus-runs/*/run.json` exists, so one bad run blocks re-opening all of the others.

**Fix:** wrap that read in `try/except (OSError, ValueError, AttributeError)` and fall back to the `series` value derived from the interview (or `"unreadable"`).

### WR-07: A paid ElevenLabs POST is retried on 5xx, which can bill beyond the approved count

**File:** `skills/brag-plus/scripts/eleven.py:196-202` (`Client.request`)
**Issue:** The approval contract is "exactly `--approved-chars` characters". `request` retries every 429 up to three times and every 5xx up to twice, including the text-to-speech POST. A 5xx can come after the server has already generated, and possibly billed, the audio. Whether ElevenLabs bills 5xx responses is unverified (the module header lists billing behaviour as unverified). Each retry then bills again, past the approved total, and `voice.md` tells the agent never to retry by hand "because every request can spend credits".

**Fix:** only retry GETs on 5xx. For the POST, retry 429 (the request was not processed) but surface 5xx immediately.

```python
retriable = status == 429 or (status >= 500 and method == "GET")
```

### WR-08: `wire_hero.py apply` undoes partial work only for `OSError` and `ManifestError`

**File:** `skills/brag-plus/scripts/wire_hero.py:893-956`
**Issue:** `apply` is the only code that edits the user's site. The `try` that wraps the copy, edit and delete steps catches `(OSError, manifest.ManifestError)`. Any other exception (a `KeyError` or `TypeError` from a plan field, a `KeyboardInterrupt` from cancelling the tool) leaves the repo half-applied with copied media and some edited pages, and no undo. `write_atomic` already uses `except BaseException` for its own temp file, so the pattern is known here.

**Fix:** catch `BaseException`, run `undo(...)`, then re-raise or wrap in `Refusal`:

```python
except BaseException as exc:
    problems = undo(run, originals, created, removed, removed_dirs, applied_before)
    if not isinstance(exc, (OSError, manifest.ManifestError)):
        raise
    raise Refusal(...) from exc
```

## Info

### IN-01: Series child slugs collide when the parent slug is long

**File:** `skills/brag-plus/scripts/series.py:201-203`
**Issue:** `f"{doc['slug']}-{clip['id']}"[:manifest.MAX_SLUG].strip("-")` truncates to 40 characters. For a parent slug near the limit, several clips get the identical slug, and `manifest.validate` does not check uniqueness. Delivery names are chosen by `--name`, so nothing breaks today, but any later per-slug path (wiring markers, `brag/<slug>/`) would collide.
**Fix:** truncate the parent portion instead (`parent[: MAX_SLUG - len(id) - 1]`), or refuse in `init` when the child slugs are not unique.

### IN-02: `scaffold.py` writes files named from unvalidated cue ids

**File:** `skills/brag-plus/scripts/scaffold.py:309-310,223,229`
**Issue:** Scene composition ids are checked with `COMPOSITION_ID`, but `cue['id']` from `timing.json` goes into `comp/assets/vo/{id}.wav` (a copy destination) with no pattern check. `cues.py` and `timing.py` presumably restrict it upstream, but `scaffold.py` is a separate trust boundary (it reads `timing.json` from disk). `eleven.py` does enforce `CUE_ID` on the same value.
**Fix:** apply the `CUE_ID` pattern from `eleven.py` (`[A-Za-z0-9_-]{1,32}`) in `scaffold.build` before any copy.

### IN-03: `series.py init` deletes the clips file at any absolute path it is given

**File:** `skills/brag-plus/scripts/series.py:233`, `skills/brag-plus/SKILL.md:24`
**Issue:** `series.py *` is pre-approved, and `init --clips-file <abs path>` calls `unlink()` on that path after success. The file must parse as the `{"clips": [...]}` shape first, so the blast radius is small. A run-folder-only deletion (`clips.json` inside `--run`) matches the documented flow.
**Fix:** require `args.clips_file.resolve().parent == args.run.resolve()`, or leave the file in place and say so.

### IN-04: Phantom `--skill` argument on `wire_hero.py plan`

**File:** `skills/brag-plus/scripts/wire_hero.py:1010`
**Category:** necessity
**Issue:** `plan` accepts `--skill` ("accepted, unused") and nothing in `cmd_plan` reads it. The only reason is that `references/wire.md:25` and `:41` pass it, and `apply` has no such flag. The state it guards against, "the command needs the skill path", does not occur: the script locates its siblings through `Path(__file__)` (`load()`, lines 87-94). It is harmless but is a documented argument that does nothing, and it differs between `plan` and `apply`.
**Fix:** drop the flag from the parser and from the two `wire.md` command lines (or keep it deliberately and note why).

---

_Reviewed: 2026-11-29T22:08:02Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
