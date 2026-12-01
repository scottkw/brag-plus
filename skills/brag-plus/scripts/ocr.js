// On-device text recognition for the privacy scan (Apple Vision, run through osascript).
//
// Usage: osascript -l JavaScript ocr.js <image> [<image> ...]
// Output (stdout): one JSON array, one object per argument in order:
//   {"image": "<argument as given>", "width": W, "height": H,
//    "lines": [{"text": str, "confidence": number, "box": [x, y, w, h],
//               "words": [{"text": str, "box": [x, y, w, h] | null}]}]}
// box is in image pixels with a top-left origin (Vision's normalized bottom-left box is
// converted here). words are the line's whitespace-separated pieces in order, each with
// the box Vision gives for that range of the line (boundingBoxForRange: a proportional
// font puts a span nowhere near its share of the line box). A null box means Vision gave
// none for that word. Exit is non-zero on any failure (unreadable image, Vision error).
//
// Image paths are argv data, never spliced into source. Nothing here opens a network
// connection or writes a file: recognition runs on this computer only.

ObjC.import("Foundation");
ObjC.import("AppKit");
ObjC.import("Vision");

function pixelBox(b, width, height) {
  return [
    Math.round(b.origin.x * width),
    Math.round((1 - b.origin.y - b.size.height) * height),
    Math.round(b.size.width * width),
    Math.round(b.size.height * height),
  ];
}

function wordBoxes(cand, width, height) {
  const text = ObjC.unwrap(cand.string);
  const words = [];
  for (const m of text.matchAll(/\S+/g)) {
    // JS indices are UTF-16 units, as are NSString ranges.
    const r = cand.boundingBoxForRangeError({ location: m.index, length: m[0].length }, Ref());
    words.push({ text: m[0], box: r.isNil() ? null : pixelBox(r.boundingBox, width, height) });
  }
  return words;
}

function recognize(path) {
  const rep = $.NSBitmapImageRep.imageRepWithContentsOfFile($(path));
  if (rep.isNil()) throw new Error("cannot read image: " + path);
  const width = Number(rep.pixelsWide);
  const height = Number(rep.pixelsHigh);
  const request = $.VNRecognizeTextRequest.alloc.init;
  request.recognitionLevel = $.VNRequestTextRecognitionLevelAccurate;
  request.usesLanguageCorrection = false;
  const handler = $.VNImageRequestHandler.alloc.initWithCGImageOptions(
    rep.CGImage,
    $({}),
  );
  const err = Ref();
  if (!handler.performRequestsError($([request]), err)) {
    throw new Error("text recognition failed for " + path + ": " + ObjC.unwrap(err[0].localizedDescription));
  }
  const lines = [];
  const results = request.results;
  for (let i = 0; i < Number(results.count); i++) {
    const obs = results.objectAtIndex(i);
    const top = obs.topCandidates(1);
    if (Number(top.count) === 0) continue;
    const cand = top.objectAtIndex(0);
    lines.push({
      text: ObjC.unwrap(cand.string),
      confidence: Number(cand.confidence),
      box: pixelBox(obs.boundingBox, width, height),
      words: wordBoxes(cand, width, height),
    });
  }
  return { image: path, width: width, height: height, lines: lines };
}

function run(argv) {
  return JSON.stringify(argv.map(recognize));
}
