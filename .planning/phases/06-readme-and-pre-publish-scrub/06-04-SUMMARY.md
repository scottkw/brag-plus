---
phase: "06"
plan: "04"
status: complete
completed: "2026-11-30"
requirements: [REL-02]
---

# 06-04 Summary: fresh public history

Run inline by the orchestrator (the executor sandbox cannot write outside the repo).

- **Backup:** `$HOME/.claude/backups/brag-plus/brag-plus-full-history-20261130-215047.bundle`, all 329 private commits; `git bundle verify` ok, sha256 file matches, test restore matched the old head and count. `publish.env` (mode 600) holds OLD, ROOT, BUNDLE, NOREPLY, LOGIN.
- **Root:** `39dd2c1` "brag-plus 0.5.0", parentless, tree identical to the gated HEAD, author and committer `scottkw` with the GitHub noreply address. `leak-scan --history ROOT`: clean.
- **Gate before the root:** 934 unit tests OK, ruff, mypy --strict, ruff format, leak-scan (real tart list and CI=1), plugin validate --strict.
- **Checkpoint:** owner chose "Push" (2026-11-30).
- **Published:** `git reset --keep`, repo-local noreply identity, `git push --force-with-lease=main:<old>`; origin has only HEAD and main at the root, 1 commit, no tags. The 3 old workflow runs were deleted.
- **Fresh clone from GitHub:** 1 commit; `claude plugin validate . --strict` passed; `leak-scan --history` clean; `clean-install-test.sh --live` OK (clean profile, /brag absent, /brag-plus starts); `clean-install-test.sh --source scottkw/brag-plus` OK.

## Deviations

- No leak-guard workflow run appeared for the root: GitHub Actions does not start on this private repo (billing block noted in Phase 1). It will run once the repo is public; check its first run then.
- The run deletion first failed because the id list was passed as one word; the three runs were then deleted one by one.

## Hand-off (owner)

The repo is ready. Making it public is the owner's step, for example:
`gh repo edit scottkw/brag-plus --visibility public --accept-visibility-change-consequences`.
GitHub may keep the old commits reachable by exact hash for a while (never public; no forks, PRs or tags).
