# API Coverage — GitHub Releases REST API (read-only, unauthenticated)

> Full coverage by default. Opt-outs are explicit, reasoned decisions.
> Detector result over the Phase 5 scope: `detected: false`. This matrix is written anyway because `vm_release.py` (plan 05-01) calls one public GitHub endpoint to download an app release and read its published hash (decision D-01). Everything else in Phase 5 drives local tools (Tart, ScreenCaptureKit, ssh, ffmpeg, HyperFrames); Tart's own image pulls from ghcr.io are Tart's behavior, not an API this skill integrates.

| capability | decision | reason |
|---|---|---|
| get release by tag (`GET /repos/{owner}/{repo}/releases/tags/{tag}`) | INTEGRATE | |
| read release asset metadata (`name`, `size`, `digest`, `browser_download_url`) | INTEGRATE | |
| download a release asset (browser_download_url, https redirects only) | INTEGRATE | |
| read a `.sha256` / `.sha256sum` sidecar asset of the same release | INTEGRATE | |
| get latest release (`GET /repos/{owner}/{repo}/releases/latest`) | OPT-OUT | not needed: the user names an exact tag so the pinned hash and Team ID stay meaningful |
| list releases (`GET /repos/{owner}/{repo}/releases`) | OPT-OUT | not needed: an exact tag is required |
| authenticated requests (token, higher rate limit, private repos) | OPT-OUT | not needed yet: public releases only, 60 requests per hour is ample for one golden; a 403 rate limit is reported, never retried silently |
| create, edit or delete releases; upload or delete assets | OPT-OUT | explicitly out of scope: the skill never writes to GitHub |
| release notes / body text | OPT-OUT | not needed, and treated as untrusted data (prompt-injection risk); never acted on |
| artifact attestations / provenance API | OPT-OUT | not needed yet: hash agreement plus the code-signing Team ID pin is the v1 trust model; tracked as a possible hardening |
