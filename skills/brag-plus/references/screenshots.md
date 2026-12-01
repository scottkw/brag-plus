# Screenshots (visual mode: screenshots)

The video is built from real screenshots of the product, each one moving with a pan and zoom that lands on the part of the screen the narration is describing. The mock-up path (compose.md) recreates the UI from code; this path shows the UI as it really looks. Use the resolved values from SKILL.md for `<DATA>`, `<RUN>` and `${CLAUDE_SKILL_DIR}`. This file covers web captures first, then the macOS app capture.

## When this mode fits

- The product has a web interface you can run on this computer (a dev server on loopback) or a public https page that shows the product.
- You want the exact look of the product, and the screens can be shown with demo data.
- It does not fit a product with no screens worth showing (use the mock-up), or one that only looks right while moving (use a recording).

## Demo data only

Capture the product loaded with demo or fixture data, never a signed-in real account. Every capture starts from a fresh browser context with no cookies, storage or saved login, so a page behind a login cannot be captured as a logged-in user; start the app in its demo or seed mode instead. No real name, address, token or customer data may be on screen. Capture and composition run on this computer against the user's own app; nothing is sent to a screenshot or image service.

## Capture: shots/web.json and shots.py web

Write `<RUN>/shots/web.json` with the Write tool. It is the only file that holds the capture address; never put the address on a command line.

```json
{"base_url": "http://127.0.0.1:5173/", "viewport": [1440, 900], "color_scheme": "light",
 "shots": [{"name": "today", "path": "/", "wait_for": "#tasks li", "mask": [".avatar"], "full_page": false}]}
```

- `base_url`: `http` only for a loopback host (127.0.0.1, ::1, localhost); `https` only when every address the host resolves to is public. No user name or password, no other scheme, no path in `base_url` (the page goes in each shot's `path`).
- `viewport`: width 320 to 3840, height 240 to 2160. Pages are captured at device scale factor 2, so a 1440 x 900 viewport gives a 2880 x 1800 still.
- `shots`: 1 to 20. `name` matches `[a-z0-9][a-z0-9-]{0,39}`; `path` starts with one `/` (never `//`); `wait_for` is a selector (200 characters at most) that must be visible before the capture, or null; `mask` is at most 20 selectors; `full_page` captures the whole scrolling page and is refused above 10000 pixels tall.

Then capture:

`<DATA>/venv/bin/python -I ${CLAUDE_SKILL_DIR}/scripts/shots.py web --run "<RUN>" --data "<DATA>"` (add `--only <name>` to redo one shot). This command is not pre-approved on purpose: it captures whatever `web.json` points at, so say which port you are about to capture and let Claude Code ask the user.

Exit codes: 0 ok, 1 capture failed (a page that never reaches network idle fails after 30 s; tell the user), 2 invalid `web.json`, 3 a missing tool (`playwright` or `playwright-browser`: install it through the tools stage, one confirmation each), 4 refused address.

Each PNG lands in `<RUN>/shots/<name>.png` and is recorded, with its sha256 and size, in `<RUN>/shots/shots.json`. The address is never stored there.

Masks: password, email and telephone inputs, elements with `autocomplete` email or tel, and anything carrying a `data-brag-mask` attribute are always painted over (grey). Add your own selectors in `mask` for anything else personal (an avatar, a customer name). A `mask` selector that matches no element fails the capture (exit 1, the selector named), so a typo cannot leave the element unmasked. A page that navigates or redirects to a different origin than `base_url` is aborted before the request is sent. Every subrequest to a private, link-local or metadata address is blocked, for a loopback page too (which may still reach loopback hosts), and a WebSocket opens only from a loopback page to a loopback host. For an `https` page, Chromium is pinned to the address `shots.py` vetted for the page's host, so a DNS answer cannot change between the check and the capture. Residual risk: other hosts the page loads from (a CDN) are vetted by a separate lookup and are not pinned.

Look at every still with the Read tool before planning. Check for personal data, error banners, empty states and anything a mask missed. Every still also goes through the privacy scan (privacy-scan.md) before delivery.

## Plan the shots: shots/plan.json

Write `<RUN>/shots/plan.json` with the Write tool, one entry per storyboard scene that shows a screenshot. Rectangles are source-normalized `[x, y, w, h]` (fractions of the still, `x + w` and `y + h` at most 1).

```json
{"schema_version": 1, "backdrop": "#14151b",
 "scenes": [{"scene": "S1", "shot": "today", "from": [0, 0, 1, 1], "to": [0.2, 0.05, 0.6667, 0.6], "ease": "power2.inOut",
             "per_shape": {"9:16": {"to": [0.3, 0.2, 0.3, 0.3]}}}]}
```

- `scene` is a scene id from `timing.json`; `shot` is a name in `shots.json`; `backdrop` is `#rrggbb`.
- `from` is what the viewer sees when the scene opens (often the whole shot), `to` is the part of the screen the narration names. Choose both by looking at the still: the `to` rectangle is what the cue is talking about, so the narration lands on the screen it describes. The pan runs across the cue's own duration; before it the `from` view holds, after it the `to` view holds.
- `ease` is one of `none`, `sine.inOut`, `power1.inOut`, `power2.inOut`, `power3.inOut`, `power1.out`, `power2.out`, `power3.out`.
- `per_shape` replaces `from` and/or `to` for one shape only. Panels differ per shape, so a rectangle that frames well in 16:9 can be wrong in 9:16; plan each shape.

## Compose, then the usual gates

For each shape in `interview.formats`:

`<DATA>/venv/bin/python -I ${CLAUDE_SKILL_DIR}/scripts/shots.py compose --run "<RUN>" --shape <S>`

It writes `compositions/scene-<id>.html` for each scene in the plan (other scene files are untouched; the intro stays hand-authored as compose.md says), replaces `<comp>/assets/shots/` with the stills the plan uses, and writes `<comp>/shots-layout.json` (panels, from and to transforms, tween, the time each pan has settled). Scene files are generated: change the plan and compose again, never edit them. Then scaffold, the two shape gates, snapshots and render exactly as compose.md says. Open the snapshots with the Read tool and confirm each scene shows what its cue names.

Panels per shape:

- 16:9: one focus panel, the whole canvas (1920 x 1080).
- 1:1: one focus panel, the whole canvas (1080 x 1080).
- 9:16: a landscape shot (4:3 or wider) stacks a context panel above a focus panel, both inside the safe band (x 120 to 888, y 288 to 1248). The context panel shows the whole shot, still, so the viewer keeps their bearings; the focus panel does the pan. A portrait or near-square shot gets one focus panel across the band. A 9:16 video is never a crop of the 16:9 render.

## Never upscale

Nothing is zoomed past the source pixels. A rectangle smaller than the panel at full size cannot be shown larger, so it is held at scale 1, `shots.py compose` prints a warning on stderr, and `upscale_clamped` is true in `shots-layout.json`. If you want the part of the screen bigger, capture a larger viewport or `wait_for` a zoomed state of the app; do not ask the pan to magnify.

## macOS app (a desktop app instead of a web page)

When the product is a macOS desktop app, the user shows each screen and you capture that app's window alone with `screencapture`. Nothing else on the desktop is captured: not the whole screen, not a region, not another app's window.

`capture_mac.py` (`apps` and `shot`) is not pre-approved either: it captures a window of whatever app `mac.json` names, so say which app you are about to capture and let Claude Code ask the user.

Write `<RUN>/shots/mac.json` with the Write tool:

```json
{"app": "Tidy", "title_contains": null}
```

- `app`: the app's name as macOS lists it (1 to 80 characters). Not sure of it? Run `<DATA>/venv/bin/python -I ${CLAUDE_SKILL_DIR}/scripts/capture_mac.py apps` with the app open; it prints the names of the apps that have a window on screen, never their titles.
- `title_contains`: null, or text the window's title must contain (1 to 120 characters) when the app has several windows open.

For each screen the video needs:

1. Ask the user to show that screen with demo data, the window about 1440 by 900 points, and nothing private open in it. The title bar is captured too, so a document name or an account name in it must be demo data as well.
2. Capture it: `<DATA>/venv/bin/python -I ${CLAUDE_SKILL_DIR}/scripts/capture_mac.py shot --run "<RUN>" --name <name>`. It picks the frontmost window of that app, checks the PNG is the window's size at 2x (or 1x) and not blank, and records it in `shots/shots.json` with source `mac`. Look at the PNG with the Read tool before going on.
3. Repeat for each screen, using a different `--name` (same rules as web shots).

Exit codes: 0 ok, 1 failure (for example the capture is not the window's size), 2 invalid `mac.json`, 3 a missing tool, 4 Screen Recording is not granted (or the capture came out blank), 5 no window of that app on screen.

- Exit 4: give the user these steps word for word and wait; this is the one manual step macOS forces, and it cannot be automated:
  1. Open System Settings, Privacy and Security, Screen and System Audio Recording.
  2. Turn on the app that runs Claude Code (Terminal, iTerm, Warp or the Claude app).
  3. Quit that app and open it again; the grant applies only to a new start.
  4. macOS asks again after some weeks; then confirm the same switch again.
- Exit 5: ask the user to open the app's window on the current desktop (a minimized window or one on another desktop is not found), then capture again. The message lists app names only.

Only windows on the current desktop are found, and the window keeps the size the user gave it; this skill does not resize another app's window. After the shots are recorded, the same `plan.json`, compose, masks and privacy scan apply as for web shots: scenes run from each still exactly as above, and every still, the title bar included, goes through the scan before delivery.

## Masking a leak the scan found

If the privacy scan (or your own look) finds personal data in a still, either fix the demo data and capture again, or blur the box in the still in place:

`<DATA>/venv/bin/python -I ${CLAUDE_SKILL_DIR}/scripts/shots.py mask --run "<RUN>" --shot <name> --box X,Y,W,H`

The box is in source pixels. The still's masks list and sha256 in `shots.json` are updated; compose again so the scene files use the blurred still. Capturing again is the better fix when the data itself is wrong.
