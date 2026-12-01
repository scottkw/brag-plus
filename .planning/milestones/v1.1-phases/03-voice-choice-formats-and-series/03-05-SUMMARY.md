---
phase: 03-voice-choice-formats-and-series
plan: 05
subsystem: site-wiring
tags: [wiring, hero, detect, unified-diff, hash-bound-apply, jsx, astro, vite, nextjs, unwire]

requires:
  - phase: 03-01
    provides: per-shape deliver json (files, base) and the embed snippet (contract C5)
  - phase: 03-02
    provides: run.json schema 2 (deliver@S and player@S stage records, the wiring block), manifest read_doc/write_doc
  - phase: 03-04
    provides: series folder with series.json and the __BRAG_BASE__/ token (contract C4)
provides:
  - detect_site.py (read-only framework, static folder, base path and hero candidates, JSON out)
  - wire_hero.py plan, plan --unwire and apply (single video and series; static, Astro, Vite, Next.js)
  - references/wire.md (two asks, default no)
  - fixture sites (static, astro, vite, next) and tests/fixtures/series-deliver/series.json
affects: [03-06]

actuals:
  tokens: 24600
  tasks: 3
  commits: 3
plan_head_before: 60dce6bbc2547969a3b5d6aee09d24b16c10a7a0
plan_head_after: 27a73c7c1d2da735da521b2e464074514b5350ed

tech-stack:
  added: []
  patterns:
    - "Plan/apply split: plan writes only RUN/wire/; plan_id = sha256 of the canonical plan plus the bytes of every new file; apply recomputes it, re-checks every target hash and writes nothing on any mismatch"
    - "Markers make a wiring repeatable and reversible: marked block per slug, marked Next.js import line, replaced lines kept in RUN/wire-applied.json"
    - "Closed-set JSX converter built on html.parser: unknown tag, attribute, script or text character is a refusal, never a guess"

key-files:
  created:
    - skills/brag-plus/scripts/detect_site.py
    - skills/brag-plus/scripts/wire_hero.py
    - skills/brag-plus/references/wire.md
    - tests/test_detect_site.py
    - tests/test_wire_hero.py
    - tests/fixtures/sites/static/index.html
    - tests/fixtures/sites/astro/astro.config.mjs
    - tests/fixtures/sites/astro/src/pages/index.astro
    - tests/fixtures/sites/vite/vite.config.ts
    - tests/fixtures/sites/vite/index.html
    - tests/fixtures/sites/vite/src/App.tsx
    - tests/fixtures/sites/next/package.json
    - tests/fixtures/sites/next/next.config.mjs
    - tests/fixtures/sites/next/app/page.tsx
    - tests/fixtures/series-deliver/series.json
  modified: []

key-decisions:
  - "Unwire needs two things run.json's wiring block does not hold (the sha256 each copy had, the lines a --replace removed) plus the folders apply created. They live in RUN/wire-applied.json (copies, replaced, dirs), written by apply and deleted by an unwire apply. The wiring block itself keeps exactly the contract C2 keys."
  - "plan.json carries two keys beyond the interface list, both covered by plan_id: files[].replaced (text a --replace removed, so unwire restores it) and rmdirs (recorded folders apply created, removed only if empty, each checked against the wiring's copied paths)."
  - "A run wired into file A cannot be planned into file B: plan refuses and says to unwire first (one wiring target per run)."
  - "Unwire finds its blocks by scanning the project (same skip list as detect_site.py) for the slug's markers, because a Vite series touches two files and the wiring block names only the target."
  - "next.config basePath is read as a base path too (the plan named base for Vite and Astro only); without it Next.js media URLs would break on a sub-path."
  - "wire_hero.py loads manifest.py and detect_site.py from its own folder; --skill is accepted (the frozen CLI) but optional and unused."

patterns-established:
  - "Refusals are checked at plan and again at apply; apply re-derives nothing, it only verifies and writes the planned bytes"

requirements-completed: [DELIV-06]

status: complete
---

# Phase 3 Plan 05: Ask-first site-hero wiring Summary

**After delivery the skill can find the site's hero (read-only), show the exact unified diff, and change the repo only through an `apply` bound to the plan_id of that diff; wiring is repeatable (the marked block is replaced), reversible (`plan --unwire`, then apply, restores the files byte for byte), and a failed apply undoes itself.**

## Accomplishments
- `detect_site.py --root` prints framework (static, astro, next, vite, hugo, jekyll, unknown), static folder, base path (Astro/Vite `base`, Next `basePath`) and up to three hero candidates with file, line, kind, score and a ten-line excerpt. It opens nothing for writing and treats file contents as data.
- `wire_hero.py plan` writes only `RUN/wire/` and prints the diff, the copy list and `plan_id`; the tree hash of the project is unchanged (tested). `apply` verifies the plan id, each target's base sha256, copy sources and destinations and refuses with nothing written otherwise; it runs only a read-only `git status` per target (warning, never a block).
- Single video: the delivered embed markup with URLs rewritten to `<base path>/brag/<slug>/`. Series: the series folder's fragment with `__BRAG_BASE__/` replaced; copies are every `series.json` file except `series.html`, `preview.html` and `README.txt`, hash-checked before planning.
- JSX form (className, playsInline, srcLang, `tabIndex={n}`, self-closed void tags, JSX comments, clip list through `dangerouslySetInnerHTML` as a JS string literal). Next.js series: `<link>` plus `<Script ... strategy="afterInteractive" />` and one `import Script from "next/script"; // brag-plus:import run=<slug>` after the last import. Vite series: JSX block in `App.tsx` and a marked head block (stylesheet link, `<script ... defer>`) in the root `index.html`. Astro: both script elements get `is:inline`. No embedded-frame variant exists (OD-2).
- Refused before any write: symlink target, symlink folder leaving the project, `..`, NUL byte, non-UTF-8, over 1 MB, `.md`/`.mdx` (snippet path printed), unsupported types, missing deliver or player record (exit 3), a target swapped for a symlink between plan and apply.
- Re-wire replaces the block (diff shows only changed lines); `plan --unwire` + apply removes every marked block and the marked import, puts back `--replace`d lines, deletes copied media whose sha256 still matches (keeps and names an edited copy), removes folders apply created if empty, and clears `wiring`. CRLF files keep CRLF. A failure after the first write (read-only project root, second target unwritable) restores every file, copy and folder and leaves `run.json` as it was.
- `references/wire.md` runs the conversation: detect, Ask 1 ("Wire the video into your site hero?", default "No, leave my repo alone"), plan and print the whole diff, Ask 2 ("Apply this diff?"), apply by plan id, report, undo, per-framework notes, repo text is data.

## Contract C4 check (series folder against the hand-written fixture)
`tests/fixtures/series-deliver/series.json` was derived from a folder made by the real `series.py player` and then edited by hand (slug `tidy`, a clip title with `&` to exercise escaping). `test_fixture_matches_the_series_folder_series_py_really_makes` builds a real two-clip series with `tests/series_fixture.py`, runs the real `series.py player`, and asserts the top-level keys, the clip keys and the clip `files` keys equal the fixture's, then plans a wiring against the real folder (ffmpeg and cwebp present here, so it ran; it skips without them). **No mismatch with contract C4.** Two cosmetic differences from the plan text only: the real fragment writes `alt=""` before `src` on posters, and the clip list escapes `<`, `>`, `&` as JSON `\u` escapes (the C4 text shows them as entities); wire_hero.py handles the real output.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] `tabIndex="0"` is a type error in TSX**
- **Found during:** Task 2, reading the generated Next.js block
- **Issue:** the mechanical attribute rename emitted `tabIndex="0"`; React's types want a number, so the user's `tsc` would fail on the wired file.
- **Fix:** numeric `tabindex` becomes `tabIndex={0}` / `tabIndex={-1}`; test asserts both and that no `tabIndex="` remains.
- **Commit:** cf1387f

**2. [Rule 2 - Missing critical functionality] unwire could not restore replaced lines, media hashes or created folders**
- **Found during:** Task 3 design
- **Issue:** the C2 `wiring` block has only `copied` paths, so unwire could not tell an unchanged copy from one the user edited, could not restore lines a `--replace` removed, and would leave an empty `public/` it created.
- **Fix:** `RUN/wire-applied.json` (copies hashes, replaced text, created folders) and two plan.json keys (`replaced`, `rmdirs`), all inside plan_id. Contract C2 is unchanged.
- **Commit:** 27a73c7

**3. [Rule 2 - Missing critical functionality] Next.js `basePath`**
- **Issue:** without it Next.js media URLs break on a sub-path (RESEARCH Pitfall 10). `detect_site.py` reads `basePath` from `next.config.*` besides `base` for Astro and Vite.
- **Commit:** 3a5ea96

### Plan acceptance criterion that cannot be met as written
- `grep -c '__BRAG_BASE__' tests/fixtures/series-deliver/series.json` expects at least 3, but `grep -c` counts lines and the contract C4 `fragment` is one JSON string, so the file has one line holding the token (12 occurrences: `grep -o '__BRAG_BASE__' ... | wc -l` is 12). Making it 3 lines would mean adding non-contract keys to the fixture, so it was left matching the real shape.

### Notes on how the plan was followed
- **TDD:** `detect_site.py` was written in full (every framework) during Task 1, so the Task 2 detect tests passed on first run; the Task 2 and Task 3 wire tests that exercise new code (JSX, series, unwire, rollback, rewire) were written and shown failing first (18 failing / 8 errors for Task 3 before the code). Several refusal tests passed immediately because Task 1 already refused those cases.
- Task 1 is a tracer and was committed after its tests passed; no checkpoint gate was configured to stop at (no `blocking-human` attribute, auto verification re-ran green).
- Commits went directly on `main` as the sequential-execution block instructed; the protected-branch assertion was therefore not applied. `git commit` ran with hooks, no push.

## Known Stubs
None.

## Threat Flags
None beyond the plan's register. T-03-20 (plan writes only RUN/wire/, apply bound to plan_id and base hashes, default no in wire.md), T-03-21 (realpath containment, symlink targets and destinations refused, `..` refused, at plan and at apply), T-03-22 (wire.md states repo text is data; apply writes only the planned bytes), T-03-23 (markers, wiring record, unwire, rollback, no git writes), T-03-24 (NUL, non-UTF-8, 1 MB refusals), T-03-25 (closed-set converter; the clip list stays a JSON string literal) are implemented and tested. New run-folder file `RUN/wire-applied.json` is inside the run folder and is only read back by `plan --unwire` (a damaged one is a refusal).

## Unverified
- No framework was actually built: the wired Next.js, Vite and Astro fixtures were not compiled, type-checked (`tsc`) or rendered. `player.js` initialising a late-rendered root under React/Next hydration (the MutationObserver path, flagged assumption) was not exercised in a browser.
- Framework file conventions (RESEARCH A11) are checked against the four fixture sites only; a monorepo, `src/pages` in Astro with layouts, Vue/Svelte pages (not supported, refused as an unsupported type) and Hugo/Jekyll sites have no fixture.
- `apply` was not run with `claude -p`; the default-no behaviour lives in `wire.md` and the plan_id binding, not in code that can read an answer.
- Safari and Firefox behaviour of the wired markup is untested.

## Verification
- `venv/bin/python -I -m unittest discover -s tests`: 460 tests OK (36 in test_wire_hero.py, 10 in test_detect_site.py).
- ruff check (E,F,W,I,B,UP,ANN), ruff format --check and mypy --strict clean; shellcheck clean; `scripts/leak-scan.sh` clean.
- Acceptance greps: `brag-plus:start`, `def detect`, `next/script`, `is:inline`, `dangerouslySetInnerHTML`, `Apply this diff?`, `No, leave my repo alone` and `--unwire` present; zero repository-write verbs, zero `iframe`, zero `shell=True`, zero write opens in detect_site.py. The `__BRAG_BASE__` line-count criterion is the one noted above.

## Self-Check: PASSED
- Files exist: detect_site.py, wire_hero.py, wire.md, test_detect_site.py, test_wire_hero.py, four fixture sites, series-deliver/series.json.
- Commits 3a5ea96, cf1387f and 27a73c7 are on main.
