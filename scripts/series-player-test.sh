#!/usr/bin/env bash
# Maintainer browser check of the series player: builds a two-clip series from synthetic
# media, serves the series folder on localhost and drives preview.html in a headless
# browser (dev-browser). Needs dev-browser, ffmpeg and cwebp.
# Usage: bash scripts/series-player-test.sh [--keep]
# Exit: 0 ok (last stdout line "series-player: OK"), 3 missing tool, other = a check failed.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"

KEEP=0
[ "${1:-}" != "--keep" ] || KEEP=1
for tool in dev-browser ffmpeg cwebp python3; do
  command -v "$tool" >/dev/null || { echo "series-player: $tool not found on PATH" >&2; exit 3; }
done

ROOT=$(mktemp -d "${TMPDIR:-/tmp}/brag-series.XXXXXX")
SERVER_PID=""
cleanup() {
  if [ -n "$SERVER_PID" ]; then
    kill "$SERVER_PID" 2>/dev/null || true
    wait "$SERVER_PID" 2>/dev/null || true
  fi
  if [ "$KEEP" -eq 1 ]; then echo "series-player: kept $ROOT" >&2; else rm -rf "$ROOT"; fi
}
trap cleanup EXIT

SKILL=$PWD/skills/brag-plus
PARENT=$(python3 -I tests/series_fixture.py "$ROOT" | tail -n 1)
FOLDER=$(python3 -I "$SKILL/scripts/series.py" player --skill "$SKILL" --run "$PARENT" --shape 16:9)
echo "series-player: folder built"

# The same preview with a strict policy, a broken clip list, and a page that adds the
# player markup after load.
python3 -I - "$FOLDER" <<'PY'
import re
import sys
from pathlib import Path

folder = Path(sys.argv[1])
preview = (folder / "preview.html").read_text(encoding="utf-8")
csp = '<meta http-equiv="Content-Security-Policy" content="script-src \'self\'; style-src \'self\'">'
(folder / "csp.html").write_text(
    preview.replace('<meta charset="utf-8">', '<meta charset="utf-8">' + csp), encoding="utf-8"
)
broken = re.sub(
    r'(<script type="application/json" data-bp-clips>).*?(</script>)',
    r"\1{oops\2",
    preview,
    flags=re.S,
)
(folder / "bad.html").write_text(broken, encoding="utf-8")
(folder / "late.html").write_text(
    """<!doctype html><html lang="en"><head><meta charset="utf-8"><link rel="icon" href="data:,">
<link rel="stylesheet" href="player.css"><title>late</title></head><body>
<script src="player.js" defer></script>
<script>
window.addEventListener('load', async () => {
  const text = await (await fetch('preview.html')).text();
  const section = new DOMParser().parseFromString(text, 'text/html').querySelector('.bp-series');
  setTimeout(() => document.body.append(document.importNode(section, true)), 300);
});
</script></body></html>
""",
    encoding="utf-8",
)
PY

# Captions do not load from file URLs, so the folder is served; localhost only, stopped by PID.
LOG=$ROOT/server.log
python3 -u -m http.server 0 --bind 127.0.0.1 --directory "$FOLDER" >"$LOG" 2>&1 &
SERVER_PID=$!
PORT=""
for _ in $(seq 1 50); do
  PORT=$(sed -n 's/^Serving HTTP on 127.0.0.1 port \([0-9]*\).*/\1/p' "$LOG")
  [ -z "$PORT" ] || break
  sleep 0.1
done
[ -n "$PORT" ] || { echo "series-player: the local server did not start" >&2; exit 1; }

SCRIPT=$ROOT/browser-check.js
{
  printf 'const BASE = "http://127.0.0.1:%s/";\n' "$PORT"
  cat <<'JS'
const page = await browser.getPage("series-player");
const errors = [];
page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
page.on("pageerror", (e) => errors.push(String(e)));
const ok = (cond, msg) => { if (!cond) throw new Error(msg); };
const tabs = () => page.evaluate(() => [...document.querySelectorAll('[role="tab"]')]
  .map((t) => [t.getAttribute("aria-selected"), t.tabIndex]));
const playing = (sel) => page.waitForFunction((s) => {
  const v = document.querySelector(s);
  return v && !v.paused && v.currentTime > 0;
}, { timeout: 10000 }, sel);

await page.goto(BASE + "preview.html", { waitUntil: "load" });
let state = await tabs();
ok(state.length === 2 && state[0][0] === "true" && state[1][0] === "false", "two tabs, first selected");

await page.click("#bp-demo-tab-two");
state = await tabs();
ok(state[0][0] === "false" && state[1][0] === "true", "selection moved to tab 2");
ok(await page.$eval("#bp-demo-panel-two", (e) => !e.hidden), "panel 2 visible");
ok(await page.$eval("#bp-demo-panel-one", (e) => e.hidden), "panel 1 hidden");

// The corner of the poster, away from the play button in the middle.
await (await page.$("#bp-demo-panel-two .bp-poster")).click({ offset: { x: 10, y: 10 } });
await playing("#bp-demo-panel-two video");
ok(await page.$eval("#bp-demo-panel-two video", (v) => v.textTracks[0].mode) === "showing", "captions showing");
ok(errors.length === 0, "console errors: " + errors.join(" | "));

const fresh = async (name) => {
  errors.length = 0;
  await page.goto(BASE + name, { waitUntil: "load" });
  await page.waitForFunction(() => document.querySelector("[data-bp-ready]"), { timeout: 5000 });
};
const selected = () => page.evaluate(() => {
  const on = [...document.querySelectorAll('[role="tab"]')].filter((t) => t.tabIndex === 0);
  return [on.length, on[0].getAttribute("aria-selected"), on[0].id, document.activeElement.id];
});
const corner = async (sel) => (await page.$(sel)).click({ offset: { x: 10, y: 10 } });
// Buttons a real pointer reaches: the element at the button's centre is the button itself.
// (offsetParent is true for a covered element, and a JS .click() ignores what is on top.)
const visibleButtons = (panel) => page.$eval(panel, (p) => [...p.querySelectorAll("button")]
  .filter((b) => {
    const r = b.getBoundingClientRect();
    if (r.width === 0 || r.height === 0) return false;
    const top = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    return top === b || b.contains(top);
  }).map((b) => b.textContent));

// Nothing plays or even loads on its own.
await fresh("preview.html");
ok(await page.evaluate(() => document.querySelectorAll("video").length) === 0, "no video before a click");

// Keyboard: arrows wrap, Home and End jump, focus and selection move together.
await page.focus("#bp-demo-tab-one");
for (const [key, id] of [["ArrowLeft", "bp-demo-tab-two"], ["ArrowRight", "bp-demo-tab-one"],
  ["End", "bp-demo-tab-two"], ["Home", "bp-demo-tab-one"], ["ArrowRight", "bp-demo-tab-two"]]) {
  await page.keyboard.press(key);
  const [count, aria, tabId, focusId] = await selected();
  ok(count === 1 && aria === "true" && tabId === id && focusId === id, `${key} should land on ${id}`);
}

// Only the selected clip's transcript shows.
const shown = () => page.evaluate(() => [...document.querySelectorAll(".bp-transcript")]
  .filter((d) => !d.hidden).map((d) => d.dataset.clip).join());
ok(await shown() === "two", "transcript follows tab 2");
await page.click("#bp-demo-tab-one");
ok(await shown() === "one", "transcript follows tab 1");

// Switching tabs pauses the playing clip.
await corner("#bp-demo-panel-one .bp-poster");
await playing("#bp-demo-panel-one video");
await page.click("#bp-demo-tab-two");
ok(await page.$eval("#bp-demo-panel-one video", (v) => v.paused), "clip 1 paused by the tab switch");

// Up next: ended shows the button, nothing plays until it is clicked.
await fresh("preview.html");
await corner("#bp-demo-panel-one .bp-poster");
await playing("#bp-demo-panel-one video");
await page.$eval("#bp-demo-panel-one video", (v) => v.dispatchEvent(new Event("ended")));
const upNext = await visibleButtons("#bp-demo-panel-one");
ok(upNext.includes("Next: Find them again \u2192") && upNext.includes("Replay clip"),
  "Next and Replay are reachable above the video: " + upNext);
ok(await page.evaluate(() => {
  const v = document.querySelector("#bp-demo-panel-two video");
  return v === null || v.paused;
}), "clip 2 does not start by itself");
await page.click("#bp-demo-panel-one .bp-next"); // a real pointer click: fails if covered
await playing("#bp-demo-panel-two video");
ok((await tabs())[1][0] === "true", "Next selected tab 2");
await page.$eval("#bp-demo-panel-two video", (v) => v.dispatchEvent(new Event("ended")));
const last = await visibleButtons("#bp-demo-panel-two");
ok(last.length === 1 && last[0].startsWith("Replay"), "the last clip offers Replay only: " + last);
await page.click("#bp-demo-panel-two .bp-replay");
await playing("#bp-demo-panel-two video");

// A failed clip shows its message and Try again above the video, and Try again is clickable.
await fresh("preview.html");
await corner("#bp-demo-panel-one .bp-poster");
await playing("#bp-demo-panel-one video");
await page.$eval("#bp-demo-panel-one video", (v) => v.dispatchEvent(new Event("error")));
const failed = await visibleButtons("#bp-demo-panel-one");
ok(failed.length === 1 && failed[0] === "Try again", "Try again is reachable above the video: " + failed);
await page.click("#bp-demo-panel-one .bp-error .bp-retry");
ok(await page.$eval("#bp-demo-panel-one .bp-error", (e) => e.hidden), "Try again hides the message");

// The duration badge is its own positioned box on top of the poster, bottom right.
await fresh("preview.html");
ok(await page.$eval("#bp-demo-panel-one .bp-duration", (d) => {
  const css = getComputedStyle(d);
  const p = d.parentElement.getBoundingClientRect();
  const r = d.getBoundingClientRect();
  return css.position === "absolute" && Number(css.zIndex) > 0 && r.right <= p.right && r.bottom <= p.bottom;
}), "duration badge is stacked inside the panel");

// A root added after load becomes interactive.
await page.goto(BASE + "late.html", { waitUntil: "load" });
await page.waitForFunction(() => document.querySelector("[data-bp-ready]"), { timeout: 5000 });
await page.click("#bp-demo-tab-two");
ok((await tabs())[1][0] === "true", "a late root selects tabs");

// A malformed clip list leaves the tabs working and shows an alert.
await page.goto(BASE + "bad.html", { waitUntil: "load" });
await page.waitForFunction(() => document.querySelector("[data-bp-ready]"), { timeout: 5000 });
await page.click("#bp-demo-tab-two");
ok((await tabs())[1][0] === "true", "tabs work with a bad clip list");
ok(await page.evaluate(() => [...document.querySelectorAll('[role="alert"]')].some((a) => !a.hidden)), "alert panel");

// The strict policy page: any blocked inline script or style is a console error.
await fresh("csp.html");
await page.click("#bp-demo-tab-two");
await corner("#bp-demo-panel-two .bp-poster");
await playing("#bp-demo-panel-two video");
ok(errors.length === 0, "console errors under the policy: " + errors.join(" | "));
console.log("series-player: browser checks passed");
JS
} >"$SCRIPT"

dev-browser --headless -t 90 run "$SCRIPT"
echo "series-player: OK"
