# brag-plus

Narrated, web-ready product and hero videos from one command. brag-plus is a Claude Code plugin: you type `/brag-plus`, answer a few questions, and get a short video with voice-over, music, captions, posters and an embed snippet for your site. The visuals come from an animated mock-up of your product, real screenshots, or a recording of a macOS app running in a Tart virtual machine.

Inspired by [/brag](https://github.com/latent-spaces/brag) by Shunit Haviv Hakimi (MIT). brag-plus is standalone; the adapted parts and the MIT notice are in [CREDITS.md](CREDITS.md).

## Contents

- [How it was built](#how-it-was-built)
- [What it does](#what-it-does)
- [How it works](#how-it-works)
- [Install](#install) · [Use](#use) · [Update and uninstall](#update-and-uninstall)
- [Requirements](#requirements)
- [Where files live and cleanup](#where-files-live-and-cleanup)
- [Limits and manual steps](#limits-and-manual-steps)
- [Troubleshooting](#troubleshooting)
- [Development](#development)
- [Credits](#credits) · [License](#license)

## How it was built

brag-plus was built with Claude Code using the [GSD](https://github.com/open-gsd/gsd-core) planning workflow. It generalizes two video pipelines the author had built by hand for earlier projects. The first made a narrated launch video as an animated HTML and GSAP mock-up, rendered with HyperFrames over an offline voice-over. The second made a product video recorded from a real app running in a Tart VM, with a ScreenCaptureKit window recorder, word-timed captions and a loudness-checked web encode. The interview-to-video flow was inspired by the /brag plugin's approach.

The full planning trail (roadmap, requirements, research, per-phase plans, summaries, reviews and verification) is in [`.planning/`](.planning/). The development history was squashed into one public commit before publishing, so commit hashes cited in `.planning/` refer to that private history.

## What it does

Version 1.1.0. From one command you get, in the run folder's `deliver/`:

- An H.264 MP4 ready for the web: fast start, loudness at -16 LUFS, metadata stripped.
- WebP and JPEG posters taken from the final encode.
- WebVTT captions with word-timed cues.
- A paste-ready, click-to-play embed snippet that carries the music credit.
- 16:9, 9:16 and square cuts from one narration, each laid out again for its own canvas, never cropped from the landscape one. The first format is built and signed off before the others.
- A series of short clips in one tabbed player when the video is long (separate script and stylesheet, captions on, nothing plays until clicked).
- Re-open: change a voice, reword one line or add a format on a finished run, and only the affected stages run again. Delivered files are never overwritten; a change is a new revision.
- Optional site-hero wiring: after delivery it can find your site's hero, show the exact diff and wire the video in. Your repo changes only after an explicit yes to the diff and a second approval to apply it; nothing is committed, pushed or deployed.

## How it works

The pipeline runs in this order:

1. Interview: topic, tone (one of seven presets: default, polished, yc-parody, chaotic, deadpan, cinematic, app-store; or your own words), visual mode, voice, length (default about 30 s; a series is suggested past about 45 s), one or more formats, single video or series, and product website.
2. Setup: it checks the tools the chosen mode and voice need and installs each missing one only after its own yes, showing the download size first.
3. Facts: it reads your project (and the product website, if you confirm one) and writes down facts; each narration line cites one.
4. Plan and a scene-by-scene storyboard.
5. Voice-over, then per-cue word timings for the captions.
6. Visuals, in the mode you picked (below).
7. A HyperFrames composition, with bundled music ducked under the voice and sound effects on the beats.
8. Render, then a review of frames taken from the final encode.
9. Privacy scan of every frame and image.
10. Delivery.

### Visual modes

- **Mock-up.** Claude recreates your product's UI as an animated HTML and GSAP mock-up from the project's own code.
- **Screenshots.** Screenshots of a web app (Playwright, from a clean browser with no saved login, sensitive fields masked) or of a macOS app window (the window only, never the rest of the screen). Each screenshot moves with a pan and zoom that lands on what the narration describes, in every format. Use demo data, never a signed-in real account.
- **VM recording.** You say what the demo should show; Claude scripts it from your words, drives the app in a throwaway copy of a prepared Tart VM, records the VM window, looks at the frames of each take, retakes up to three times (a fourth only if you say so) and reports how many takes it used. It then adds a cursor, key hints and a zoom on what the narration describes. This mode is partly manual: see [Limits and manual steps](#limits-and-manual-steps).

### Voice

- **Kokoro** is the default: offline, no key, no cost, running in a Python 3.12 environment the skill manages in the plugin's data folder.
- **ElevenLabs** is offered only when you have your own `ELEVENLABS_API_KEY`. Before any paid call it shows the exact character count and cost and waits for your yes.
- **Audition by ear (optional):** the video's real first line spoken by 4 Kokoro voices and up to 2 ElevenLabs voices, played aloud so you pick one.

### Privacy scan

Before any video is delivered, every frame and image is read on this computer with macOS's own text recognition. It stops and asks you about each email, host name, token or personal name it finds: mask it, capture again with demo data, or accept it as shown. Nothing is delivered until you have answered every hit, and accepting asks for your approval a second time. Nothing is downloaded for it and nothing is sent anywhere.

## Install

Manual, in a terminal:

```
claude plugin marketplace add scottkw/brag-plus
claude plugin install brag-plus@brag-plus
```

Or paste this prompt into Claude Code and let it do the install:

```
Install the brag-plus Claude Code plugin: add the marketplace scottkw/brag-plus, install brag-plus@brag-plus, then confirm /brag-plus is available.
```

Then type `/brag-plus` in Claude Code.

## Use

```
/brag-plus [topic] [tone] [length]
```

Anything you type after the command counts as interview answers; the rest it asks. Examples:

- `/brag-plus launch video for the sync feature, cinematic, 30s`
- "Make a 20-second hero video for this project from screenshots of the dashboard."
- "Make a narrated demo of this macOS app recorded in a VM, in 16:9 and 9:16."

Results land in `brag-plus-runs/<date>-<slug>/deliver/` under your project. The skill writes a `.gitignore` into `brag-plus-runs/` so captures are never committed; copy a deliverable out of `deliver/` to commit it.

Claude stops to ask before each install, before any paid voice call, about each privacy-scan hit, before each VM step (create, boot, record, build a helper, download), and before it changes your site for the hero wiring.

## Update and uninstall

Update to the latest release:

```
claude plugin marketplace update brag-plus
claude plugin update brag-plus@brag-plus
```

Uninstall:

```
claude plugin uninstall brag-plus@brag-plus
claude plugin marketplace remove brag-plus
```

Uninstalling removes the plugin, not the tools and models it installed or the VMs it prepared; see [Where files live and cleanup](#where-files-live-and-cleanup).

## Requirements

- Claude Code, on macOS with Apple Silicon and Homebrew.
- About 1.3 GB downloaded on first run: the Kokoro voice model (354 MB), the Whisper word-timing model (465 MB), plus the Kokoro Python environment and HyperFrames. Everything goes into the plugin's own data folder, or is installed by Homebrew for the command-line tools, and only after you confirm each tool. You can skip any tool.
- Web app screenshots: Playwright and its headless browser (about 210 MB on disk, asked about separately).
- macOS app screenshots: the Screen Recording permission for the app that runs Claude Code, which macOS makes you switch on yourself (the skill gives the steps and waits).
- VM recording (optional, per app): Tart 2.41 or newer (installed through Homebrew after your yes, never upgraded for you), Xcode or the Command Line Tools to build two small helpers, about 60 GB of free disk (the macOS image alone is 30 to 35 GB), and macOS 15 or newer on Apple silicon. The default guest image is macOS 27, and a guest cannot be newer than the Mac running it, so on an older Mac pick an older image when the VM is prepared (from research, not checked on a live Mac here). It also needs the two permissions described under Limits, which only you can switch on.

## Where files live and cleanup

- **Your videos:** `brag-plus-runs/<date>-<slug>/` in your project. `deliver/` holds the finished files; the rest of the run folder (captures, renders, review frames, privacy-scan results) stays on your machine and is git-ignored.
- **Tools and models:** the plugin's own data folder, `~/.claude/plugins/data/<plugin-id>/`: the Kokoro Python environment and model, the pinned HyperFrames install, Playwright, the built RecordWindow and input helpers, the signing keychain, and each prepared VM's keys and state. It survives plugin updates. Command-line tools (ffmpeg, whisper.cpp, webp, Node, pnpm, uv, Tart) are Homebrew packages and stay installed until you remove them with `brew uninstall`.
- **Prepared VMs:** Tart VMs named `brag-plus-golden-<app>-<macOS>`. Ask Claude to remove one, or run the skill's `golden.sh remove --name <name>`; it deletes only a VM brag-plus created. Throwaway take copies (`brag-plus-run-*`) are deleted after every take.
- **The macOS image cache** (30 to 35 GB under `~/.tart/cache/OCIs`) is shared with any other Tart VMs you have, so brag-plus never deletes it. Remove it yourself if you want the space back.
- **The signing identity:** the skill's `build-helpers.sh ... teardown` removes the dedicated keychain. After that, the Screen Recording permission for RecordWindow must be given again.

## Limits and manual steps

**VM mode is partly manual and per app, not automated end to end.**

- Each app needs its own prepared VM. The first build on a fresh Mac takes about 1 to 2 hours by estimate (not measured), most of it a 30 to 35 GB image download.
- There is one stop per prepared VM where you switch on two permissions yourself: Screen Recording for the RecordWindow helper on your Mac (macOS asks you to confirm it again about once a month), and, inside the VM, the switch for the input helper. On macOS 27 that switch is under System Settings, Privacy & Security, Device Control and Data Access; before macOS 27 it is under Accessibility.
- During a take, keep your hands off the VM window for a few minutes.
- Claude asks before it creates or boots a VM, records a take, builds a helper, creates the signing identity, downloads or installs anything, and before a fourth take. It never touches a VM it did not create.

**What was proven live.** VM mode was proven by one owner-present live smoke test on macOS 27 with Tart 2.41.1. These steps passed: the tool check, the signing identity and helper build, the host Screen Recording grant, building a prepared VM up to the human stop with the guest permission switched on, a throwaway copy recording one take, and the file check and cleanup. Six bugs found during that test were fixed. Post-processing of a real take (cursor, key hints, zoom, cuts) was not run live; it is covered by automated renders of synthetic footage. The rest of VM mode is tested with stand-ins for Tart, the recorder and the VM, so expect your first real take to need a careful look and maybe a retake or a fix to a wait or a position.

**Web apps** are recorded in Safari inside the VM. A dev server on your Mac is reached at the host's address on Tart's network, not localhost, and must listen on that interface.

**Linux VMs** are not in this version.

**ElevenLabs.** The Free plan and trial output are not licensed for commercial use, which a website hero video is, so check your plan before publishing. The ElevenLabs path was tested against a mock server, not a live account.

**Not run end to end live.** Square output, series and re-open have automated tests but were not run end to end through a live session.

**Privacy scan.** It reads text with OCR and can miss very small or fast-moving text, so look at the frames too.

## Troubleshooting

- **"Screen Recording is not granted" or a black capture.** macOS asks you to re-confirm about once a month, and a sleeping or locked display records nothing. Wake and unlock the Mac, then switch RecordWindow (VM mode) or the app running Claude Code (macOS screenshots) on again in System Settings, Privacy & Security, Screen & System Audio Recording. Claude can show when the next re-confirmation is due.
- **A VM step stops with "the host is not ready".** The message names the row: a locked or sleeping display, low disk space, or two macOS VMs already running (macOS allows two at a time). Fix that row and ask Claude to retry.
- **A VM step stops on a leftover lock or copy.** This is a deliberate stop after an interrupted take. The message names the leftover and prints the command to delete it; brag-plus does not delete it for you.
- **The input helper cannot type or click in the VM.** The switch for `sshd-keygen-wrapper` inside the VM is off: on macOS 27 it is under Privacy & Security, Device Control and Data Access; before 27, under Accessibility.
- **A tool install was skipped.** Run `/brag-plus` again: the setup step lists what is still missing and asks again, one tool at a time.
- **The privacy scan flags something.** Choose mask, capture again with demo data, or accept as shown. Nothing is delivered while a hit is unanswered.

## Development

The repository is the plugin: `.claude-plugin/` (manifest and marketplace), `skills/brag-plus/` (`SKILL.md`, `references/` loaded on demand, `scripts/`, bundled `assets/`, and the Swift helpers under `vm/`), `tests/`, and maintainer harnesses in `scripts/`. `.planning/` holds the full planning trail.

Checks, from a Python 3.12 virtual environment in `./venv` with ruff and mypy:

```
venv/bin/python -m unittest discover -s tests      # unit tests (about 10 minutes)
venv/bin/ruff check --select E,F,W,I,B,UP,ANN --target-version py310 .
venv/bin/ruff format --check .
venv/bin/mypy --strict skills/brag-plus/scripts tests
claude plugin validate . --strict
bash scripts/leak-scan.sh                          # also runs in CI (leak-guard)
```

End-to-end harnesses (they need the tools installed): `scripts/fixture-pipeline-test.sh` (mock-up pipeline on a fictional app), `scripts/shots-pipeline-test.sh` (screenshots), `scripts/vm-pipeline-test.sh` (VM post-processing on synthetic footage; `--session` adds the take runner against a stand-in Tart), `scripts/series-player-test.sh` (series player in a browser), `scripts/e2e-live-test.sh` (one real headless `/brag-plus` session), and `scripts/clean-install-test.sh` (install into a throwaway profile).

## Credits

brag-plus is inspired by [/brag](https://github.com/latent-spaces/brag) by Shunit Haviv Hakimi (MIT); the adapted parts and the MIT notice are in [CREDITS.md](CREDITS.md). Music by Sascha Ende from ende.app, under CC BY 4.0; the credit is included in every embed snippet. Sound effects by Kenney, under CC0. The runtime tools brag-plus installs are listed in [CREDITS.md](CREDITS.md).

## License

MIT, see [LICENSE](LICENSE). Bundled music (CC BY 4.0) and sound effects (CC0) keep their own licenses, listed in [CREDITS.md](CREDITS.md).
