// Test window for the macOS capture path: a titled 640x432 window "brag-plus capture test"
// showing "Tidy capture fixture", on screen for N seconds (first argument, default 20).
//
// Usage: osascript -l JavaScript capture-window.js [seconds]

ObjC.import("AppKit");

function run(argv) {
  const seconds = argv.length > 0 ? Number(argv[0]) : 20;
  if (!(seconds > 0 && seconds <= 600)) throw new Error("seconds must be 1 to 600");
  const app = $.NSApplication.sharedApplication;
  app.setActivationPolicy($.NSApplicationActivationPolicyAccessory);
  const style = $.NSWindowStyleMaskTitled | $.NSWindowStyleMaskClosable;
  const win = $.NSWindow.alloc.initWithContentRectStyleMaskBackingDefer(
    $.NSMakeRect(200, 200, 640, 432), style, $.NSBackingStoreBuffered, false);
  win.title = "brag-plus capture test";
  win.backgroundColor = $.NSColor.whiteColor;
  const label = $.NSTextField.labelWithString("Tidy capture fixture");
  label.font = $.NSFont.boldSystemFontOfSize(36);
  label.textColor = $.NSColor.blackColor;
  label.frame = $.NSMakeRect(40, 180, 560, 60);
  win.contentView.addSubview(label);
  win.makeKeyAndOrderFront(null);
  const until = $.NSDate.dateWithTimeIntervalSinceNow(seconds);
  while ($.NSDate.date.compare(until) === $.NSOrderedAscending) {
    $.NSRunLoop.currentRunLoop.runUntilDate($.NSDate.dateWithTimeIntervalSinceNow(0.1));
  }
  return "";
}
