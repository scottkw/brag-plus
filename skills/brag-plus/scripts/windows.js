// On-screen window list for macOS window capture (CoreGraphics, run through osascript).
//
// Usage: osascript -l JavaScript windows.js
// Output (stdout): {"self_pid": <this osascript's pid>, "windows": [{"id", "owner", "pid",
//   "name" (null when macOS withholds it), "layer", "bounds": [x, y, w, h]}]} front to back,
//   on-screen windows only, desktop elements excluded.
//
// No arguments, no file write, no network. Another process's window name is readable only
// when Screen Recording is granted to the app running this script, so capture_mac.py and
// preflight.sh use that as the grant check. Names are for matching in memory; callers must
// not print or store them.

ObjC.import("Foundation");
ObjC.import("CoreGraphics");

function run() {
  const options = $.kCGWindowListOptionOnScreenOnly | $.kCGWindowListExcludeDesktopElements;
  const info = ObjC.deepUnwrap(ObjC.castRefToObject($.CGWindowListCopyWindowInfo(options, $.kCGNullWindowID)));
  const windows = info.map((w) => ({
    id: w.kCGWindowNumber,
    owner: w.kCGWindowOwnerName === undefined ? "" : w.kCGWindowOwnerName,
    pid: w.kCGWindowOwnerPID,
    name: w.kCGWindowName === undefined ? null : w.kCGWindowName,
    layer: w.kCGWindowLayer,
    bounds: [w.kCGWindowBounds.X, w.kCGWindowBounds.Y, w.kCGWindowBounds.Width, w.kCGWindowBounds.Height],
  }));
  return JSON.stringify({ self_pid: Number($.NSProcessInfo.processInfo.processIdentifier), windows: windows });
}
