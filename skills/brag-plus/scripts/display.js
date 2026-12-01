// Prints {"main": int, "asleep": 0|1, "locked": bool|null, "onConsole": bool|null} for the current login session.
// Read-only: no arguments, no writes, no network. Run: osascript -l JavaScript display.js
// main is 0 when no display is attached or awake; locked and onConsole are null when the session
// dictionary is unavailable (for example in a sandboxed shell).
ObjC.import('CoreGraphics');

function run() {
  var main = Number($.CGMainDisplayID());
  var asleep = $.CGDisplayIsAsleep(main) ? 1 : 0;
  var locked = null;
  var onConsole = null;
  var session = null;
  try {
    session = ObjC.deepUnwrap(ObjC.castRefToObject($.CGSessionCopyCurrentDictionary()));
  } catch (e) {
    session = null; // no session dictionary (sandboxed shell, no login session): report null, not a guess
  }
  if (session) {
    // The lock key is absent while the screen is unlocked.
    locked = session.CGSSessionScreenIsLocked === true || session.CGSSessionScreenIsLocked === 1;
    onConsole = session.kCGSSessionOnConsoleKey === true || session.kCGSSessionOnConsoleKey === 1;
  }
  return JSON.stringify({ main: main, asleep: asleep, locked: locked, onConsole: onConsole });
}
