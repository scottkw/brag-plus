# Phase 6: README and pre-publish scrub - Context

**Gathered:** 2026-11-29 (revised 2026-11-30 with the owner's binding decisions)
**Status:** Ready for planning (no research phase, owner decision: plans read the codebase directly)

<domain>
## Phase Boundary

Finish the README (how brag-plus was built, what it is for, how it works, install, use, honest limits, prominent /brag credit), scrub every tracked file (code, tests, docs, `.claude/`, `.planning/`) of machine and owner details, extend `scripts/leak-scan.sh` to prove it, replace the git history with one clean public commit after backing the old history up privately, and prove a fresh clone still validates, installs into a clean profile with /brag absent, and starts /brag-plus. Making the GitHub repo public is the owner's own step at the end, not automation.

</domain>

<decisions>
## Implementation Decisions

### Owner decisions (2026-11-30, binding)
- **D-01 Fresh history.** The public repo starts from ONE clean commit of the scrubbed tree. Before that, the full current history is preserved as a private backup: a `git bundle` written outside the repo and checked with `git bundle verify`. A separate private GitHub repo holds a copy only after the owner's explicit yes. The backup is NEVER kept as a branch or tag in this repo (it would go public). Replacing origin/main (force push) is a blocking human `checkpoint:decision` that shows the exact commands first. Making the repo public is not automated: the phase ends with the owner doing it.
- **D-02 `.planning/` stays public, scrubbed.** Every tracked `.planning` file (121 at planning time) loses local paths (absolute home paths, the home folder, other local repo names), the macOS username, host names, keychain paths and the owner's email, replaced by neutral forms (`<skill-dir>`, `$HOME`, `~/dev/<project>`, relative paths). The owner's existing VM names and other private project names must not appear either. Placeholders keep the docs readable.
- **D-03 The email is never written literally** into any plan, script, test or doc. Scans and tests read it from git config (or an env var) at run time.

### Claude's Discretion
- **D-04 Private names.** The owner asked for the two earlier hand-built pipelines to be described generically, so their project names count as private names everywhere (README, `.planning/`, `.claude/CLAUDE.md`, tests), the same as the owner's VM names and any other local project name. This replaces the wording in REL-01 and success criterion 1 that named them. Reason: adding a name back later is a one-line commit; a name leaked after the repo is public cannot be taken back.
- **D-05 Where the private terms live.** The curated list of private terms is in `.git/info/leak-terms` (one per line, untracked, never pushed; `LEAK_TERMS_FILE` overrides the path). The term-to-placeholder map for the scrub is in `.git/info/scrub-map`. Neither file is ever committed, and no plan, doc or test lists the terms. Other identity terms are built at scan time: the username and home folder name, host names (LocalHostName, ComputerName, `hostname`), every `user.email` value in git config, and local Tart VM names the skill did not create (`tart list --source local`, names outside `brag-plus-(golden|run)-*`).
- **D-06 Placeholders.**

  | Found | Becomes |
  |-------|---------|
  | absolute path of this checkout (and anything under it) | the path relative to the repo root (`<repo>` when the root itself is meant) |
  | absolute home path elsewhere | `$HOME/...` |
  | the first reference pipeline's project, repo and site names (the HyperFrames 0.7.5 composition the Phase 1 spike re-rendered) | `Reference A` in prose, `<reference-a>` in paths and code spans |
  | the second reference pipeline's project, repo and site names (where the recorder, synth, normalize and golden-VM tools that Phases 2 and 5 mined came from) | `Reference B` in prose, `<reference-b>` in paths and code spans |
  | any other local project | `<other-project>`, or `~/dev/<project>` in paths |
  | the owner's existing VM names | `<owner-vm>` (`<owner-vm-1>`, `<owner-vm-2>`, ... when a doc tells them apart) |
  | the username or first name in prose | "the owner" |
  | keychain file paths | plain words ("the login keychain", "a dedicated keychain in the plugin data folder") |
  | host names | `<host>` |

- **D-07 Commit identity.** The public root commit and every later commit use the name `scottkw` (the public handle the plugin metadata already uses) and the GitHub noreply email from `gh api user` at run time, set as repo-local git config at the force-push checkpoint. The owner can pick another identity there.
- **D-08 Backup location.** Default `$HOME/.claude/backups/brag-plus/` (the owner's example location), with a sha256 file and a test restore. The force-push checkpoint offers a different path and the optional private GitHub copy.
- **D-09 Scan details.** A short host name that is a generic word (on this Mac it is the product name, which today makes every local scan fail on ordinary prose) is skipped with a note; LocalHostName and ComputerName are still checked. Identity terms are never allowlisted. The home-relative dev-path pattern changes to need a name character after `dev/`, so the placeholder `~/dev/<project>` passes and a real folder name after `dev/` still fails. The only allowlist addition is the GitHub noreply address form.
- **D-10 Formatting gate.** `ruff format --check .` (the owner's gate) currently fails on Python code blocks in 8 `.planning` Markdown files. Plan 01 runs `ruff format` on those files (whitespace inside code blocks only) so the whole-tree gate is green from then on.
- **D-11 Old commit hashes.** Hashes cited in `.planning/` point into the private history. The README says the development history was squashed into one public commit and the planning trail is kept as written.

### Superseded
- The 2026-11-29 choice to rewrite history with git filter-repo is replaced by D-01.
- The 2026-11-29 CI note ("offer to re-enable the leak-guard workflow once public") is moot: the GitHub API showed Actions enabled at planning time, so leak-guard runs on every push. The three old workflow runs from the private history are deleted at the force-push step.

</decisions>

<code_context>
## Existing Code Insights

- `scripts/leak-scan.sh` (Phase 1) scans tracked plus untracked-not-ignored files against `scripts/leak-patterns.txt`, applies `scripts/leak-allow.txt` per match, and still excludes `.planning` and `.claude`. Locally it adds `$USER` and `hostname -s`; in CI it reads `LEAK_EXTRA_REGEX`. Run locally at planning time it FAILS, because the short host name is a generic word found all over the prose.
- Shipped code, scripts and tests are already clean of home paths. The remaining hits are in `.planning/` (about 80 home-path lines across 41 files, plus project and VM names), `.claude/CLAUDE.md`, and one test assertion that spells a private project name.
- `scripts/clean-install-test.sh` copies the tracked tree into a temp folder, validates it, installs it into a throwaway profile, and with `--live` runs the bare `/brag-plus`; it runs from any checkout, including a fresh clone.
- The remote has only `refs/heads/main`: no tags, no pull requests, no forks. The repo is private. Commit email at planning time is not a noreply address, so the new root commit must not inherit it.

</code_context>

<specifics>
## Specific Ideas

- The README install section keeps both the manual commands and the copy-paste Claude Code install prompt.
- README honesty points: VM mode is partly manual and per app; the macOS 27 guest switch is under Privacy & Security, Device Control and Data Access (Accessibility before macOS 27); VM mode was proven by one owner-present live smoke test (steps 1 to 6 passed; post-processing of a real take was not run live); ElevenLabs Free and trial output is not licensed for commercial use and the ElevenLabs path was tested against a mock server; a web app is recorded in Safari inside the VM; Linux VMs are not in this version.
- /brag and Shunit Haviv Hakimi are credited near the top with a link.

</specifics>

<deferred>
## Deferred Ideas

None. (Making the repo public is the owner's step after this phase, by D-01.)
</deferred>
