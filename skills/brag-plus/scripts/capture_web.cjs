#!/usr/bin/env node
// Capture one web page to a PNG with Playwright, from a clean browser context.
//
// Usage: node capture_web.cjs <job file>. shots.py web writes the job (mode 0600), runs
// this once per shot and deletes the job afterwards.
// Job fields: playwright_dir (the folder whose node_modules holds playwright), url,
// origin (the only origin the page may end on), pin_address (the address shots.py vetted
// for the origin's host, or null: Chromium is made to use it, so it cannot re-resolve
// the name to somewhere else), viewport [w, h], scale (device scale
// factor), color_scheme, wait_for (selector or null), mask (extra selectors),
// full_page (bool), out (absolute PNG path).
// Exit codes: 0 PNG written at out; 1 failure, reason on stderr ("playwright-browser
// missing" when the browser executable is not installed).
// Nothing but the page's own address (and what that page loads) is contacted. Every
// capture starts from a new context with no cookies, storage or saved login.
// Every request is vetted: only public unicast hosts, plus loopback hosts when the page
// itself is on loopback. WebSockets are refused unless both ends are loopback. A main
// frame navigation or redirect to another origin is aborted before it is sent. Residual
// risk: a subresource host (not the page's own) is vetted by a separate lookup, so a
// hostile DNS server could answer differently to Chromium; only the page's host is pinned.

"use strict";

const fs = require("node:fs");
const path = require("node:path");
const net = require("node:net");
const dns = require("node:dns").promises;

const DEFAULT_MASKS = [
  'input[type="password"]',
  'input[type="email"]',
  'input[type="tel"]',
  '[autocomplete~="email"]',
  '[autocomplete~="tel"]',
  "[data-brag-mask]",
];
const MASK_COLOR = "#8a8f98";
const MAX_FULL_PAGE_PIXELS = 10000;

// Same intent as fetch_site.address_refused: anything but a public unicast address.
function ipv4Refused(text) {
  const [a, b, c] = text.split(".").map(Number);
  return (
    a === 0 || a === 10 || a === 127 || a >= 224 ||
    (a === 100 && b >= 64 && b <= 127) ||
    (a === 169 && b === 254) ||
    (a === 172 && b >= 16 && b <= 31) ||
    (a === 192 && b === 0 && c <= 2) ||
    (a === 192 && b === 168) ||
    (a === 198 && (b === 18 || b === 19 || (b === 51 && c === 100))) ||
    (a === 203 && b === 0 && c === 113)
  );
}

// shortcut: IPv6 is allowed only inside 2000::/3 (global unicast) minus the documentation
// range, 6to4 (2002::/16) and Teredo (2001::/32), which tunnel to an embedded IPv4
// address; upgrade if a legitimate public host ever sits outside it.
function ipv6Refused(text) {
  const lower = text.toLowerCase().split("%")[0];
  const mapped = lower.match(/^::ffff:(\d+\.\d+\.\d+\.\d+)$/);
  if (mapped) return ipv4Refused(mapped[1]);
  const groups = lower.split(":");
  const first = parseInt(groups[0] || "0", 16);
  const second = parseInt(groups[1] || "0", 16);
  return (
    !(first >= 0x2000 && first <= 0x3fff) ||
    first === 0x2002 ||
    (first === 0x2001 && (second === 0 || second === 0xdb8))
  );
}

function addressRefused(text) {
  return net.isIPv4(text) ? ipv4Refused(text) : ipv6Refused(text);
}

async function hostRefused(host, lookup = (name) => dns.lookup(name, { all: true })) {
  const bare = host.replace(/^\[|\]$/g, "");
  if (net.isIP(bare)) return addressRefused(bare);
  try {
    const found = await lookup(bare);
    return found.length === 0 || found.some((entry) => addressRefused(entry.address));
  } catch {
    return true; // a lookup failure aborts the request
  }
}

function isLoopbackHost(hostname) {
  const host = hostname.replace(/^\[|\]$/g, "");
  return host === "localhost" || host === "::1" || /^127\./.test(host);
}

function isLoopbackOrigin(origin) {
  return isLoopbackHost(new URL(origin).hostname);
}

// Whether a request must be aborted. Loopback hosts pass only for a loopback page.
async function requestRefused(urlText, loopbackOrigin, lookup) {
  const url = new URL(urlText);
  if (!["http:", "https:"].includes(url.protocol)) return false;
  if (loopbackOrigin && isLoopbackHost(url.hostname)) return false;
  return hostRefused(url.hostname, lookup);
}

// A page may open a WebSocket only to a loopback host, and only from a loopback page.
function webSocketHandler(loopbackOrigin) {
  return (ws) => {
    if (loopbackOrigin && isLoopbackHost(new URL(ws.url()).hostname)) {
      ws.connectToServer();
    } else {
      ws.close({ code: 1008, reason: "blocked by capture_web" });
    }
  };
}

// The selectors in `selectors` that match no element: a mask over nothing hides nothing.
async function unmatched(page, selectors) {
  const missing = [];
  for (const selector of selectors) {
    if ((await page.locator(selector).count()) === 0) missing.push(selector);
  }
  return missing;
}

// Chromium resolves `host` to the vetted address itself, with no lookup of its own.
function pinArgs(origin, address) {
  if (!address) return [];
  const host = new URL(origin).hostname;
  if (/[\s,]/.test(host) || /[\s,]/.test(address)) throw new Error("bad pin");
  const shown = net.isIPv6(address) ? `[${address}]` : address;
  return [`--host-resolver-rules=MAP ${host} ${shown}`];
}

function fail(message) {
  process.stderr.write(`capture_web: ${message}\n`);
  process.exitCode = 1;
}

async function main() {
  const job = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
  const { chromium } = require(path.join(job.playwright_dir, "node_modules", "playwright"));
  let browser;
  try {
    try {
      browser = await chromium.launch({
        headless: true,
        args: pinArgs(job.origin, job.pin_address),
      });
    } catch (error) {
      if (/Executable doesn't exist|playwright install/i.test(String(error.message))) {
        return fail("playwright-browser missing");
      }
      throw error;
    }
    const context = await browser.newContext({
      viewport: { width: job.viewport[0], height: job.viewport[1] },
      deviceScaleFactor: job.scale,
      locale: "en-US",
      timezoneId: "UTC",
      colorScheme: job.color_scheme,
      reducedMotion: "reduce",
      serviceWorkers: "block",
      acceptDownloads: false,
    });
    const page = await context.newPage();
    const loopbackOrigin = isLoopbackOrigin(job.origin);
    // The page must not reach into this machine or its network, and a redirect of the
    // page itself to another origin is stopped before the request is sent.
    await context.route("**/*", async (route) => {
      const request = route.request();
      const url = new URL(request.url());
      if (
        ["http:", "https:"].includes(url.protocol) &&
        request.isNavigationRequest() &&
        request.frame() === page.mainFrame() &&
        url.origin !== job.origin
      ) {
        return route.abort();
      }
      const refused = await requestRefused(request.url(), loopbackOrigin);
      return refused ? route.abort() : route.continue();
    });
    await context.routeWebSocket(/.*/, webSocketHandler(loopbackOrigin));
    await page.goto(job.url, { waitUntil: "networkidle", timeout: 30000 });
    if (new URL(page.url()).origin !== job.origin) {
      return fail(`the page ended on another origin (${new URL(page.url()).origin})`);
    }
    if (job.wait_for) {
      await page.waitForSelector(job.wait_for, { state: "visible", timeout: 15000 });
    }
    if (job.full_page) {
      const height = await page.evaluate(() => document.documentElement.scrollHeight);
      if (height * job.scale > MAX_FULL_PAGE_PIXELS) {
        return fail(`full page is ${height * job.scale} px tall, limit ${MAX_FULL_PAGE_PIXELS}`);
      }
    }
    const missing = await unmatched(page, job.mask);
    if (missing.length > 0) {
      return fail(`mask selector matches nothing: ${missing.join(", ")}`);
    }
    await page.screenshot({
      path: job.out,
      scale: "device",
      animations: "disabled",
      caret: "hide",
      fullPage: job.full_page,
      mask: [...DEFAULT_MASKS, ...job.mask].map((selector) => page.locator(selector)),
      maskColor: MASK_COLOR,
    });
  } catch (error) {
    fail(String(error.message || error).split("\n")[0]);
  } finally {
    if (browser) await browser.close();
  }
}

if (require.main === module) {
  main().catch((error) => fail(String(error.message || error).split("\n")[0]));
}
module.exports = { addressRefused, hostRefused, requestRefused, webSocketHandler, unmatched, pinArgs };
