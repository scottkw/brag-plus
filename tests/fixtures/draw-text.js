// Draws one line of text (Helvetica, black on white) into a PNG without any window or
// display, so a test can feed Apple Vision a proportional-font line.
//
// Usage: osascript -l JavaScript draw-text.js <out.png> <points> <text>
// JXA hides setFill and saveGraphicsState, hence drawSwatchInRect and no state stack.
ObjC.import("Foundation"); ObjC.import("AppKit");
function run(argv) {
  const out = argv[0], pt = Number(argv[1]), text = argv[2];
  const font = $.NSFont.fontWithNameSize("Helvetica", pt);
  const attrs = $.NSDictionary.dictionaryWithObjectForKey(font, $.NSFontAttributeName);
  const str = $(text);
  const size = str.sizeWithAttributes(attrs);
  const W = Math.ceil(size.width) + 80, H = Math.ceil(size.height) + 60;
  const rep = $.NSBitmapImageRep.alloc.initWithBitmapDataPlanesPixelsWidePixelsHighBitsPerSampleSamplesPerPixelHasAlphaIsPlanarColorSpaceNameBytesPerRowBitsPerPixel(
    $(), W, H, 8, 4, true, false, $.NSDeviceRGBColorSpace, 0, 0);
  const ctx = $.NSGraphicsContext.graphicsContextWithBitmapImageRep(rep);
  $.NSGraphicsContext.setCurrentContext(ctx);
  $.NSColor.whiteColor.drawSwatchInRect($.NSMakeRect(0, 0, W, H));
  str.drawAtPointWithAttributes($.NSMakePoint(40, 30), attrs);
  const png = rep.representationUsingTypeProperties($.NSBitmapImageFileTypePNG, $({}));
  png.writeToFileAtomically($(out), true);
  return "";
}
