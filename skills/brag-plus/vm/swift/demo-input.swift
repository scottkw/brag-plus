// demo-input: posts eased mouse moves, clicks, drags and key chords in a brag-plus macOS guest, and logs every posted event.
// Built on the host for macOS 14 (scripts/vm/build-helpers.sh driver), copied into the guest and run over SSH, where
// sshd-keygen-wrapper's Accessibility grant lets it post.
// Usage:
//   demo-input move X Y [--dur S]
//   demo-input click X Y [--dur S] [--mods LIST]
//   demo-input drag X1 Y1 X2 Y2 [--dur S] [--hold S] [--mods LIST]
//   demo-input key CHORD          e.g. ctrl+alt+cmd+o, ctrl+alt+cmd+period, escape
//   demo-input type TEXT [--cps N] [--enter]   one Unicode key down/up per character, no modifiers; Return with --enter
//   demo-input wait S
//   demo-input check              exit 0 when this process may post events, 3 when not; posts nothing
//   demo-input state              prints {"flags": int, "held": ["cmd", ...]}, the modifiers the HID system state holds
// LIST is a comma list of ctrl, alt, shift, cmd, fn. Coordinates are guest global points, origin top-left.
// Log: ~/demo/input.jsonl, appended, one JSON object per line with ev, wall and mono_ns; events are move, down, drag,
// up (x, y, flags, optional window), key_down and key_up (key, name, flags), type (text, enter, cps), wait_start (s),
// wait_end (s) and cmd (argv).
// It refuses to run anywhere but a brag-plus guest, checked before any event exists: inside a virtual machine
// (sysctl kern.hv_vmm_present is 1), ComputerName is Demo, and ~/.brag-plus-guest exists.
// Exit codes: 0 ok, 64 usage, 2 not the brag-plus guest, 3 no PostEvent access, 1 other failure.
import ApplicationServices
import Carbon.HIToolbox
import CoreGraphics
import Foundation
import SystemConfiguration

let usage = """
usage: demo-input move X Y [--dur S]
       demo-input click X Y [--dur S] [--mods LIST]
       demo-input drag X1 Y1 X2 Y2 [--dur S] [--hold S] [--mods LIST]
       demo-input key CHORD
       demo-input type TEXT [--cps N] [--enter]
       demo-input wait S
       demo-input check
       demo-input state
"""

func fail(_ message: String, _ code: Int32) -> Never {
    FileHandle.standardError.write(Data("demo-input: \(message)\n".utf8))
    exit(code)
}

// MARK: parsing, before anything touches the window server

let modifierFlags: [String: CGEventFlags] = [
    "ctrl": .maskControl, "alt": .maskAlternate, "cmd": .maskCommand, "shift": .maskShift, "fn": .maskSecondaryFn,
]
let modifierOrder = ["ctrl", "alt", "shift", "cmd", "fn"]
let keyCodes: [String: Int] = [
    "a": kVK_ANSI_A, "b": kVK_ANSI_B, "c": kVK_ANSI_C, "d": kVK_ANSI_D, "e": kVK_ANSI_E, "f": kVK_ANSI_F,
    "g": kVK_ANSI_G, "h": kVK_ANSI_H, "i": kVK_ANSI_I, "j": kVK_ANSI_J, "k": kVK_ANSI_K, "l": kVK_ANSI_L,
    "m": kVK_ANSI_M, "n": kVK_ANSI_N, "o": kVK_ANSI_O, "p": kVK_ANSI_P, "q": kVK_ANSI_Q, "r": kVK_ANSI_R,
    "s": kVK_ANSI_S, "t": kVK_ANSI_T, "u": kVK_ANSI_U, "v": kVK_ANSI_V, "w": kVK_ANSI_W, "x": kVK_ANSI_X,
    "y": kVK_ANSI_Y, "z": kVK_ANSI_Z,
    "0": kVK_ANSI_0, "1": kVK_ANSI_1, "2": kVK_ANSI_2, "3": kVK_ANSI_3, "4": kVK_ANSI_4,
    "5": kVK_ANSI_5, "6": kVK_ANSI_6, "7": kVK_ANSI_7, "8": kVK_ANSI_8, "9": kVK_ANSI_9,
    "comma": kVK_ANSI_Comma, "period": kVK_ANSI_Period, "slash": kVK_ANSI_Slash, "minus": kVK_ANSI_Minus,
    "equal": kVK_ANSI_Equal, "return": kVK_Return, "tab": kVK_Tab, "space": kVK_Space, "escape": kVK_Escape,
    "delete": kVK_Delete, "left": kVK_LeftArrow, "right": kVK_RightArrow, "up": kVK_UpArrow, "down": kVK_DownArrow,
]

func number(_ s: String, _ what: String, _ range: ClosedRange<Double>) -> Double {
    guard let v = Double(s), v.isFinite, range.contains(v) else { fail("\(what) must be a number in \(range): \(s)\n\(usage)", 64) }
    return v
}

func mods(_ list: String) -> CGEventFlags {
    var flags: CGEventFlags = []
    for name in list.split(separator: ",", omittingEmptySubsequences: false).map(String.init) {
        guard let f = modifierFlags[name] else { fail("unknown modifier \(name) (ctrl, alt, cmd, shift, fn)", 64) }
        flags.insert(f)
    }
    return flags
}

enum Command {
    case move(CGPoint, Double)
    case click(CGPoint, Double, CGEventFlags)
    case drag(CGPoint, CGPoint, Double, Double, CGEventFlags)
    case key(Int, String, CGEventFlags)
    case type(String, Double, Bool)
    case wait(Double)
    case check
    case state
}

let argv = Array(CommandLine.arguments.dropFirst())
func parse(_ argv: [String]) -> Command {
    guard let sub = argv.first else { fail(usage, 64) }
    var positionals: [String] = [], options: [String: String] = [:]
    var rest = argv.dropFirst()
    let allowed: [String: Set<String>] = [
        "move": ["--dur"], "click": ["--dur", "--mods"], "drag": ["--dur", "--hold", "--mods"], "key": [],
        "type": ["--cps", "--enter"], "wait": [], "check": [], "state": [],
    ]
    let valueless: Set<String> = ["--enter"]
    guard let opts = allowed[sub] else { fail("unknown command \(sub)\n\(usage)", 64) }
    while let a = rest.popFirst() {
        if a.hasPrefix("--") {
            guard opts.contains(a), options[a] == nil else { fail("unexpected option \(a) for \(sub)\n\(usage)", 64) }
            if valueless.contains(a) { options[a] = ""; continue }
            guard let v = rest.popFirst() else { fail("\(a) needs a value", 64) }
            options[a] = v
        } else {
            positionals.append(a)
        }
    }
    let coord = 0.0...100_000.0
    let dur = options["--dur"].map { number($0, "--dur", 0.001...10) } ?? 0.6
    switch sub {
    case "move":
        guard positionals.count == 2 else { fail(usage, 64) }
        return .move(CGPoint(x: number(positionals[0], "X", coord), y: number(positionals[1], "Y", coord)), dur)
    case "click":
        guard positionals.count == 2 else { fail(usage, 64) }
        return .click(CGPoint(x: number(positionals[0], "X", coord), y: number(positionals[1], "Y", coord)), dur, options["--mods"].map(mods) ?? [])
    case "drag":
        guard positionals.count == 4 else { fail(usage, 64) }
        let p = positionals.map { number($0, "coordinate", coord) }
        let hold = options["--hold"].map { number($0, "--hold", 0...10) } ?? 0.8
        return .drag(CGPoint(x: p[0], y: p[1]), CGPoint(x: p[2], y: p[3]), dur, hold, options["--mods"].map(mods) ?? [])
    case "key":
        guard positionals.count == 1 else { fail(usage, 64) }
        let parts = positionals[0].split(separator: "+", omittingEmptySubsequences: false).map(String.init)
        guard let name = parts.last, let code = keyCodes[name] else { fail("unknown key in \(positionals[0])\n\(usage)", 64) }
        let modNames = parts.dropLast()
        guard Set(modNames).count == modNames.count else { fail("repeated modifier in \(positionals[0])", 64) }
        return .key(code, name, modNames.isEmpty ? [] : mods(modNames.joined(separator: ",")))
    case "type":
        guard positionals.count == 1, !positionals[0].isEmpty else { fail(usage, 64) }
        let cps = options["--cps"].map { number($0, "--cps", 1...30) } ?? 10
        return .type(positionals[0], cps, options["--enter"] != nil)
    case "check":
        guard positionals.isEmpty else { fail(usage, 64) }
        return .check
    case "state":
        guard positionals.isEmpty else { fail(usage, 64) }
        return .state
    default:  // wait
        guard positionals.count == 1 else { fail(usage, 64) }
        return .wait(number(positionals[0], "S", 0...60))
    }
}
let command = parse(argv)

// MARK: guest guard: never post on the host, never post into the void

func insideVirtualMachine() -> Bool {
    var present: Int32 = 0
    var size = MemoryLayout<Int32>.size
    return sysctlbyname("kern.hv_vmm_present", &present, &size, nil, 0) == 0 && present == 1
}

let computerName = SCDynamicStoreCopyComputerName(nil, nil) as String?
let home = FileManager.default.homeDirectoryForCurrentUser
guard insideVirtualMachine() else { fail("refusing: not inside a virtual machine", 2) }
guard computerName == "Demo" else { fail("refusing: ComputerName is not Demo", 2) }
guard FileManager.default.fileExists(atPath: home.appendingPathComponent(".brag-plus-guest").path) else {
    fail("refusing: ~/.brag-plus-guest is missing, this is not a brag-plus guest", 2)
}

if case .state = command {
    let flags = CGEventSource.flagsState(.hidSystemState)
    let held = modifierOrder.filter { flags.contains(modifierFlags[$0]!) }
    let out: [String: Any] = ["flags": flags.rawValue, "held": held]
    guard let data = try? JSONSerialization.data(withJSONObject: out, options: [.sortedKeys]) else { fail("cannot encode state", 1) }
    print(String(decoding: data, as: UTF8.self))
    exit(0)
}

guard CGPreflightPostEventAccess() else {
    fail("sshd-keygen-wrapper lacks Accessibility in the guest (AXIsProcessTrusted: \(AXIsProcessTrusted()))", 3)
}
if case .check = command { print("ok"); exit(0) }

// MARK: log

let logDir = home.appendingPathComponent("demo")
let logURL = logDir.appendingPathComponent("input.jsonl")
let logHandle: FileHandle = {
    do {
        try FileManager.default.createDirectory(at: logDir, withIntermediateDirectories: true)
        if !FileManager.default.fileExists(atPath: logURL.path) { FileManager.default.createFile(atPath: logURL.path, contents: nil) }
        let h = try FileHandle(forWritingTo: logURL)
        try h.seekToEnd()
        return h
    } catch {
        fail("cannot open \(logURL.path): \(error)", 1)
    }
}()

func now() -> UInt64 { clock_gettime_nsec_np(CLOCK_UPTIME_RAW) }

func emit(_ ev: String, _ fields: [String: Any] = [:]) {
    var r = fields
    r["ev"] = ev
    r["wall"] = Date().timeIntervalSince1970
    r["mono_ns"] = now()
    guard let data = try? JSONSerialization.data(withJSONObject: r, options: [.sortedKeys]) else { fail("cannot encode \(r)", 1) }
    logHandle.write(data + Data("\n".utf8))
}

// MARK: posting

let source = CGEventSource(stateID: .hidSystemState)
let frameNs: UInt64 = 16_666_667

func sleep(until deadline: UInt64) {
    let t = now()
    if deadline > t { usleep(useconds_t((deadline - t) / 1000)) }
}

func ease(_ t: Double) -> Double { t < 0.5 ? 4 * t * t * t : 1 - pow(-2 * t + 2, 3) / 2 }

// Topmost layer-0 window containing p, front to back; 0 lets the app fall back to the strip under the point.
func windowNumber(at p: CGPoint) -> Int64 {
    let list = CGWindowListCopyWindowInfo([.optionOnScreenOnly], kCGNullWindowID) as? [[String: Any]] ?? []
    for w in list where (w[kCGWindowLayer as String] as? Int) == 0 {
        guard let b = w[kCGWindowBounds as String] as? NSDictionary, let r = CGRect(dictionaryRepresentation: b), r.contains(p)
        else { continue }
        return Int64(w[kCGWindowNumber as String] as? Int ?? 0)
    }
    return 0
}

// Flags are set on every event: an event that leaves them unset inherits whatever the session thinks is held.
func postMouse(_ type: CGEventType, _ p: CGPoint, _ flags: CGEventFlags, window: Int64? = nil) {
    guard let e = CGEvent(mouseEventSource: source, mouseType: type, mouseCursorPosition: p, mouseButton: .left) else {
        fail("cannot create a mouse event", 1)
    }
    e.flags = flags
    if let window {
        e.setIntegerValueField(.mouseEventWindowUnderMousePointer, value: window)
        e.setIntegerValueField(.mouseEventWindowUnderMousePointerThatCanHandleThisEvent, value: window)
    }
    e.post(tap: .cghidEventTap)
    var f: [String: Any] = ["x": Double(p.x), "y": Double(p.y), "flags": flags.rawValue]
    if let window { f["window"] = window }
    let names: [CGEventType: String] = [.mouseMoved: "move", .leftMouseDown: "down", .leftMouseDragged: "drag", .leftMouseUp: "up"]
    emit(names[type] ?? "mouse", f)
}

// One event per 60 Hz deadline from t0, so the pace never drifts; the last step lands exactly on `to`.
func path(_ type: CGEventType, from: CGPoint, to: CGPoint, dur: Double, flags: CGEventFlags, window: Int64? = nil) {
    let steps = max(1, Int((dur * 60).rounded()))
    let t0 = now()
    for i in 1...steps {
        sleep(until: t0 + UInt64(i) * frameNs)
        let k = i == steps ? 1 : ease(Double(i) / Double(steps))
        let p = i == steps ? to : CGPoint(x: from.x + (to.x - from.x) * k, y: from.y + (to.y - from.y) * k)
        postMouse(type, p, flags, window: window)
    }
}

func cursor() -> CGPoint { CGEvent(source: nil)?.location ?? .zero }

emit("cmd", ["argv": argv])
switch command {
case let .move(to, dur):
    path(.mouseMoved, from: cursor(), to: to, dur: dur, flags: [])
case let .click(at, dur, flags):
    // Flags only on the press and release, none on the approach; the window field is set as drag sets it.
    path(.mouseMoved, from: cursor(), to: at, dur: dur, flags: [])
    let window = windowNumber(at: at)
    postMouse(.leftMouseDown, at, flags, window: window)
    usleep(80_000)
    postMouse(.leftMouseUp, at, flags, window: window)
case let .drag(from, to, dur, hold, flags):
    path(.mouseMoved, from: cursor(), to: from, dur: dur, flags: [])
    let window = windowNumber(at: from)
    postMouse(.leftMouseDown, from, flags, window: window)
    usleep(120_000)
    path(.leftMouseDragged, from: from, to: to, dur: dur, flags: flags, window: window)
    // Re-post at the end so a dwell that only refreshes on events still sees one every 100 ms.
    let t0 = now(), ticks = Int((hold * 10).rounded())
    if ticks > 0 {
        for i in 1...ticks {
            sleep(until: t0 + UInt64(i) * 100_000_000)
            postMouse(.leftMouseDragged, to, flags, window: window)
        }
    }
    postMouse(.leftMouseUp, to, flags)
case let .key(code, name, flags):
    for down in [true, false] {
        guard let e = CGEvent(keyboardEventSource: source, virtualKey: CGKeyCode(code), keyDown: down) else {
            fail("cannot create a key event", 1)
        }
        // keyUp carries no flags: a keyUp still carrying ctrl leaves ctrl held in the HID state.
        let posted: CGEventFlags = down ? flags : []
        e.flags = posted
        e.post(tap: .cghidEventTap)
        emit(down ? "key_down" : "key_up", ["key": code, "name": name, "flags": posted.rawValue])
        // Held like a real key press: a hotkey posted with its keyUp back to back is dropped by some apps.
        if down { usleep(60_000) }
    }
case let .type(text, cps, enter):
    // One log line for the whole run; typed characters are never key_down/key_up.
    emit("type", ["text": text, "enter": enter, "cps": cps])
    let gap = UInt64(1e9 / cps), t0 = now()
    func post(_ code: Int, _ ch: Character?) {
        for down in [true, false] {
            guard let e = CGEvent(keyboardEventSource: source, virtualKey: CGKeyCode(code), keyDown: down) else {
                fail("cannot create a key event", 1)
            }
            if let ch {
                var u = Array(String(ch).utf16)
                e.keyboardSetUnicodeString(stringLength: u.count, unicodeString: &u)
            }
            e.flags = []  // no modifier may stick
            e.post(tap: .cghidEventTap)
        }
    }
    for (i, ch) in text.enumerated() {
        sleep(until: t0 + UInt64(i) * gap)
        post(0, ch)
    }
    if enter {
        sleep(until: t0 + UInt64(text.count) * gap)
        post(kVK_Return, nil)
    }
case let .wait(s):
    emit("wait_start", ["s": s])
    usleep(useconds_t(s * 1_000_000))
    emit("wait_end", ["s": s])
case .check, .state:
    break  // handled above, before the log is opened
}
try? logHandle.synchronize()
