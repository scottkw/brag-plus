// RecordWindow: records, or takes one still of, the single Tart VM window of a brag-plus VM with
// ScreenCaptureKit, or asks for Screen Recording access. It captures no screen, region or other app.
// It runs as its own app bundle (built by scripts/vm/build-helpers.sh, bundle id dev.bragplus.RecordWindow),
// launched only through `open`, so the Screen Recording grant belongs to this app and not to a terminal.
// Every path is absolute (LaunchServices starts it with cwd /):
//   open -g -n -W RecordWindow.app --args --request-access --report /abs/R.json
//   open -g -n -W RecordWindow.app --args --title NAME --display WxH --out /abs/OUT.mov
//        --report /abs/R.json [--seconds N] [--pidfile /abs/P]
//   open -g -n -W RecordWindow.app --args --snapshot --title NAME --display WxH --out /abs/OUT.png
//        --report /abs/R.json
// NAME must match ^brag-plus-(golden|run)-[a-z0-9-]+$ and the window's owner must be tart.
// WxH is the VM display in points. The window is accepted when its content (the window minus a 16-80 pt
// title bar) has the display's aspect to within 1 px; it is recorded at its real pixel size, title bar
// included, and the report says how big the title bar and the content are.
// Exit codes (direct runs; `open -W` drops them, so callers read the report file):
//   0 ok, 64 usage, 77 denied, 65 window-count, 66 geometry, 70 error.
// Report keys: status (ok|usage|denied|window-count|geometry|error|recording), message, window_frame_pt,
//   titlebar_pt, scale, output_px, titlebar_px, display_pt, content_px, first_frame_wall, last_frame_wall,
//   started_wall, frames, warnings.
import AppKit
import AVFoundation
import CoreGraphics
import ImageIO
import ScreenCaptureKit

let titlePattern = "^brag-plus-(golden|run)-[a-z0-9-]+$"
let minOutputWidth = 1920

func log(_ s: String) { FileHandle.standardError.write(Data("RecordWindow: \(s)\n".utf8)) }

var report: [String: Any] = [:]
var reportPath: String?
var warnings: [String] = []

func writeReport(_ status: String, _ message: String? = nil) {
    guard let reportPath else { return }
    var r = report
    r["status"] = status
    r["warnings"] = warnings
    if let message { r["message"] = message }
    do {
        let data = try JSONSerialization.data(withJSONObject: r, options: [.prettyPrinted, .sortedKeys, .withoutEscapingSlashes])
        try data.write(to: URL(fileURLWithPath: reportPath), options: .atomic)
    } catch {
        log("cannot write report \(reportPath): \(error)")
    }
}

func finish(_ code: Int32, _ status: String, _ message: String? = nil) -> Never {
    if let message { log(message) }
    writeReport(status, message)
    exit(code)
}

// MARK: arguments, parsed before anything touches AppKit or ScreenCaptureKit

let args = Array(CommandLine.arguments.dropFirst())
if let i = args.firstIndex(of: "--report"), i + 1 < args.count, args[i + 1].hasPrefix("/") { reportPath = args[i + 1] }

var opts: [String: String] = [:]
var requestAccess = false
var snapshot = false
let valued: Set<String> = ["--title", "--display", "--out", "--report", "--seconds", "--pidfile"]
var i = 0
while i < args.count {
    let a = args[i]
    if a == "--request-access" { requestAccess = true; i += 1; continue }
    if a == "--snapshot" { snapshot = true; i += 1; continue }
    guard valued.contains(a) else { finish(64, "usage", "unknown argument \(a)") }
    guard i + 1 < args.count else { finish(64, "usage", "\(a) needs a value") }
    opts[a] = args[i + 1]
    i += 2
}
guard !(requestAccess && snapshot) else { finish(64, "usage", "--request-access and --snapshot cannot be combined") }
for key in ["--out", "--report", "--pidfile"] {
    if let p = opts[key], !p.hasPrefix("/") { finish(64, "usage", "\(key) must be an absolute path: \(p)") }
}
guard opts["--report"] != nil else { finish(64, "usage", "--report is required") }

let allowed: Set<String> = requestAccess ? ["--report"]
    : snapshot ? ["--title", "--display", "--out", "--report"] : valued
for key in opts.keys where !allowed.contains(key) { finish(64, "usage", "\(key) is not valid in this mode") }

var title = "", displayW = 0, displayH = 0, outPath = "", seconds: Double?
if !requestAccess {
    guard let t = opts["--title"], let d = opts["--display"], let o = opts["--out"] else {
        finish(64, "usage", "--title, --display, --out and --report are required")
    }
    // The match must span the whole string, so a trailing newline cannot slip past the $ anchor.
    guard t.range(of: titlePattern, options: .regularExpression) == t.startIndex..<t.endIndex else {
        finish(64, "usage", "--title must match \(titlePattern): \(t)")
    }
    let wh = d.split(separator: "x", omittingEmptySubsequences: false)
    guard wh.count == 2, let w = Int(wh[0]), let h = Int(wh[1]), w > 0, h > 0, String(w) == wh[0], String(h) == wh[1] else {
        finish(64, "usage", "--display must be WxH in points, e.g. 1600x900: \(d)")
    }
    if let s = opts["--seconds"] {
        guard let n = Double(s), n > 0, n.isFinite else { finish(64, "usage", "--seconds must be a positive number: \(s)") }
        seconds = n
    }
    (title, displayW, displayH, outPath) = (t, w, h, o)
}

// MARK: capture helpers

final class FrameCounter: NSObject, SCStreamOutput {
    let queue = DispatchQueue(label: "dev.bragplus.record-window.frames")
    var frames = 0
    var first: Double?
    var last: Double?

    func stream(_ stream: SCStream, didOutputSampleBuffer sb: CMSampleBuffer, of type: SCStreamOutputType) {
        guard type == .screen,
              let atts = CMSampleBufferGetSampleAttachmentsArray(sb, createIfNecessary: false) as? [[SCStreamFrameInfo: Any]],
              let raw = atts.first?[.status] as? Int, let status = SCFrameStatus(rawValue: raw),
              // .started is the stream's first newly generated frame, so it counts as complete.
              status == .complete || status == .started else { return }
        let now = Date().timeIntervalSince1970
        frames += 1
        if first == nil { first = now }
        last = now
    }
}

final class RecordingDelegate: NSObject, SCRecordingOutputDelegate {
    private let lock = NSLock()
    private var done = false
    private var failure: Error?
    private var waiter: CheckedContinuation<Error?, Never>?

    func recordingOutput(_ recordingOutput: SCRecordingOutput, didFailWithError error: Error) { complete(error) }
    func recordingOutputDidFinishRecording(_ recordingOutput: SCRecordingOutput) { complete(nil) }

    private func complete(_ error: Error?) {
        lock.lock()
        guard !done else { lock.unlock(); return }
        done = true
        failure = error
        let w = waiter
        waiter = nil
        lock.unlock()
        w?.resume(returning: error)
    }

    func wait() async -> Error? {
        await withCheckedContinuation { c in
            lock.lock()
            if done { lock.unlock(); c.resume(returning: failure) } else { waiter = c; lock.unlock() }
        }
    }
}

var signalSources: [DispatchSourceSignal] = []

// Returns on SIGINT, SIGTERM or after `seconds`. Every handler runs on the main queue, so `fired` needs no lock.
func waitForStop(_ seconds: Double?) async {
    await withCheckedContinuation { (c: CheckedContinuation<Void, Never>) in
        var fired = false
        let fire = { if !fired { fired = true; c.resume() } }
        for sig in [SIGINT, SIGTERM] {
            signal(sig, SIG_IGN)
            let src = DispatchSource.makeSignalSource(signal: sig, queue: .main)
            src.setEventHandler { log("signal \(sig), stopping"); fire() }
            src.resume()
            signalSources.append(src)
        }
        if let seconds { DispatchQueue.main.asyncAfter(deadline: .now() + seconds) { fire() } }
    }
}

// The one on-screen Tart window of the named VM, gated on geometry, with the stream configuration sized to it.
func locateWindow() async -> (filter: SCContentFilter, cfg: SCStreamConfiguration, pw: Int, ph: Int) {
    report["title"] = title
    report["display_pt"] = ["w": displayW, "h": displayH]
    report["out"] = outPath
    guard CGPreflightScreenCaptureAccess() else {
        finish(77, "denied", "Screen Recording is not granted to RecordWindow (System Settings > Privacy & Security)")
    }

    let content: SCShareableContent
    do {
        content = try await SCShareableContent.excludingDesktopWindows(false, onScreenWindowsOnly: true)
    } catch {
        finish(70, "error", "cannot list windows: \(error)")
    }
    // `tart` run from its CLI symlink is not launched through LaunchServices, so its bundle id reads empty; the
    // process name stands in for it.
    func isTart(_ a: SCRunningApplication?) -> Bool {
        a?.bundleIdentifier == "com.github.cirruslabs.tart" || a?.applicationName == "tart"
    }
    let matches = content.windows.filter { isTart($0.owningApplication) && $0.title == title }
    guard matches.count == 1 else {
        // Every Tart window, on screen or not, so a window-count failure says what was there instead.
        let all = (try? await SCShareableContent.excludingDesktopWindows(false, onScreenWindowsOnly: false))?.windows ?? []
        report["tart_windows"] = all.filter { $0.title == title || isTart($0.owningApplication) }.map {
            ["title": $0.title ?? NSNull(), "on_screen": $0.isOnScreen, "layer": $0.windowLayer,
             "app": $0.owningApplication?.applicationName ?? NSNull(), "bundle": $0.owningApplication?.bundleIdentifier ?? NSNull(),
             "pid": $0.owningApplication?.processID ?? -1,
             "frame_pt": ["x": $0.frame.origin.x, "y": $0.frame.origin.y, "w": $0.frame.width, "h": $0.frame.height]] as [String: Any]
        }
        report["windows_total"] = all.count
        finish(65, "window-count", "expected 1 on-screen Tart window titled \(title), found \(matches.count)")
    }
    let win = matches[0]

    // A restored or resized window scales the framebuffer, so the display's aspect is the invariant, not its width:
    // the content is the window width times the display aspect (to the point), and what is left over is the title bar.
    let f = win.frame
    let contentH = (f.width * CGFloat(displayH) / CGFloat(displayW)).rounded()
    let titlebar = f.height - contentH
    report["window_frame_pt"] = ["x": f.origin.x, "y": f.origin.y, "w": f.width, "h": f.height]
    report["titlebar_pt"] = titlebar
    guard titlebar >= 16, titlebar <= 80 else {
        finish(66, "geometry", "window is \(f.width)x\(f.height) pt; its content does not have the \(displayW)x\(displayH) aspect under a 16-80 pt title bar")
    }

    let filter = SCContentFilter(desktopIndependentWindow: win)
    let scale = CGFloat(filter.pointPixelScale)
    let pw = Int((filter.contentRect.width * scale).rounded()), ph = Int((filter.contentRect.height * scale).rounded())
    let titlebarPx = Int((titlebar * scale).rounded())
    // Image pixels per guest point. The Tart window is usually larger than the guest display in host points, so the
    // host's pointPixelScale (2 on Retina) is not this number (seen live: 3200 px for a 1280 pt display = 2.5).
    report["scale"] = Double(pw) / Double(displayW)
    report["output_px"] = ["w": pw, "h": ph]
    report["titlebar_px"] = titlebarPx
    report["content_px"] = ["w": pw, "h": ph - titlebarPx]
    if pw < minOutputWidth { warnings.append("output narrower than \(minOutputWidth) px") }

    let cfg = SCStreamConfiguration()
    cfg.width = pw  // sized from the filter, so the 1920x1080 default never rescales the capture
    cfg.height = ph
    cfg.minimumFrameInterval = CMTime(value: 1, timescale: 60)
    cfg.showsCursor = false  // host cursor only; a guest cursor, if drawn, is part of the VM framebuffer
    cfg.capturesAudio = false
    cfg.ignoreShadowsSingleWindow = true
    cfg.shouldBeOpaque = true
    return (filter, cfg, pw, ph)
}

func takeSnapshot() async {
    let (filter, cfg, pw, ph) = await locateWindow()
    let image: CGImage
    do {
        image = try await SCScreenshotManager.captureImage(contentFilter: filter, configuration: cfg)
    } catch {
        finish(70, "error", "cannot capture a frame: \(error)")
    }
    let out = URL(fileURLWithPath: outPath)
    guard let dest = CGImageDestinationCreateWithURL(out as CFURL, "public.png" as CFString, 1, nil) else {
        finish(70, "error", "cannot create \(out.path)")
    }
    CGImageDestinationAddImage(dest, image, nil)
    guard CGImageDestinationFinalize(dest) else { finish(70, "error", "cannot write \(out.path)") }
    report["frames"] = 1
    log("snapshot of \(title) at \(pw)x\(ph) px to \(out.path)")
    finish(0, "ok")
}

func record() async {
    let (filter, cfg, pw, ph) = await locateWindow()
    let out = URL(fileURLWithPath: outPath)
    let recCfg = SCRecordingOutputConfiguration()
    recCfg.outputURL = out
    recCfg.outputFileType = .mov
    recCfg.videoCodecType = .h264
    let recDelegate = RecordingDelegate()
    let recording = SCRecordingOutput(configuration: recCfg, delegate: recDelegate)
    let counter = FrameCounter()
    let stream = SCStream(filter: filter, configuration: cfg, delegate: nil)
    do {
        try stream.addStreamOutput(counter, type: .screen, sampleHandlerQueue: counter.queue)
        try stream.addRecordingOutput(recording)  // must be added before startCapture
        try await stream.startCapture()
    } catch {
        finish(70, "error", "cannot start capture: \(error)")
    }
    report["started_wall"] = Date().timeIntervalSince1970
    if let pidfile = opts["--pidfile"] {
        do { try "\(getpid())\n".write(toFile: pidfile, atomically: true, encoding: .utf8) } catch {
            try? await stream.stopCapture()
            finish(70, "error", "cannot write pidfile \(pidfile): \(error)")
        }
    }
    writeReport("recording")
    log("recording \(title) at \(pw)x\(ph) px to \(out.path)")

    await waitForStop(seconds)
    report["stopped_wall"] = Date().timeIntervalSince1970
    do { try await stream.stopCapture() } catch { finish(70, "error", "cannot stop capture: \(error)") }
    DispatchQueue.main.asyncAfter(deadline: .now() + 30) { finish(70, "error", "recording did not finish within 30 s of stop") }
    if let failure = await recDelegate.wait() { finish(70, "error", "recording failed: \(failure)") }

    counter.queue.sync {
        report["frames"] = counter.frames
        report["first_frame_wall"] = counter.first ?? NSNull()
        report["last_frame_wall"] = counter.last ?? NSNull()
    }
    // An empty capture must not pass as ok.
    guard (report["frames"] as? Int ?? 0) > 0 else { finish(70, "error", "no complete frames were captured") }
    finish(0, "ok")
}

// MARK: main

let app = NSApplication.shared
app.setActivationPolicy(.prohibited)  // never takes focus from the Tart window, no Dock icon

if requestAccess {
    if CGPreflightScreenCaptureAccess() { finish(0, "ok") }
    _ = CGRequestScreenCaptureAccess()  // adds RecordWindow to the Screen Recording list, switched off
    finish(77, "denied", "Screen Recording is not granted; switch on RecordWindow in System Settings > Privacy & Security > Screen & System Audio Recording")
}

if snapshot { Task { await takeSnapshot() } } else { Task { await record() } }
app.run()
