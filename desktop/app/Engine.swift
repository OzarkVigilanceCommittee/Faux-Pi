import AppKit
import SwiftUI

/// Where things live. The kit's own files stay inside the signed app; engine.py works on a copy.
enum Place {
    static let res = Bundle.main.resourceURL!
    #if DEBUG
    private static func test(_ k: String) -> URL? { ProcessInfo.processInfo.environment[k].map { URL(filePath: $0) } }
    #else
    private static func test(_ k: String) -> URL? { nil }
    #endif
    static let support = test("FAUXPI_SUPPORT") ?? FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0].appending(path: "Faux Pi")
    static let home = test("FAUXPI_HOME") ?? URL(filePath: NSHomeDirectory() + "/Faux Pi")
    #if arch(arm64)
    static let arch = "arm64"
    #else
    static let arch = "x86_64"
    #endif
    static var python: URL { res.appending(path: "runtime/\(arch)/bin/python3.12") }
    static func doc(_ name: String) -> URL { res.appending(path: "docs/\(name)") }

    static var env: [String: String] {
        var e = ProcessInfo.processInfo.environment.filter { !$0.key.hasPrefix("PYTHON") && !$0.key.hasPrefix("DYLD") }
        #if !DEBUG
        e = e.filter { !$0.key.hasPrefix("FAUXPI") }        // the simulator can't be switched on in the released app
        #endif
        e["FAUXPI_RESOURCES"] = res.path; e["FAUXPI_SUPPORT"] = support.path; e["FAUXPI_HOME"] = home.path
        return e
    }
}

/// The plain-English version of an outcome, written by explain.py.
struct Say: Decodable, Equatable {
    var title = "", what = "", dryer = "", steps: [String] = [], tone = "warn", known = true
}
struct Level: Decodable, Hashable, Identifiable { var c: Int; var name: String; var tested: Bool; var id: Int { c } }
struct Board: Decodable, Hashable, Identifiable {
    var id: String; var label: String; var status: String; var backup: Bool; var last: String; var current: Bool; var path: String; var own: Bool
    var title: String { label.isEmpty ? "Dryer \(id)" : label }
}
struct Port: Decodable, Hashable, Identifiable { var device: String; var name: String; var ttl: Bool; var id: String { device } }
struct Fit: Decodable, Hashable { var side: String; var scale: Double; var offset: Double; var points: Int; var worst: Double }

struct Outcome: Decodable {
    var ok = false; var code = ""
    var say: Say?; var log: String?; var detail: String?; var path: String?
    var levels: [Level]?; var boards: [Board]?; var ports: [Port]?; var fits: [Fit]?
    var version: String?; var newer: Bool?; var kits: Bool?; var only_dryer: Bool?
    static func broken(_ why: String) -> Outcome {
        Outcome(ok: false, code: "engine", say: Say(title: "The app couldn't run this step", what: why, dryer: "Nothing was sent to your dryer.",
                                                    steps: ["Quit the app, open it again, and try once more.", "Still failing? Download a fresh copy."], tone: "warn", known: false))
    }
}
private struct Event: Decodable { var ev: String; var text: String?; var value: Int? }

@MainActor final class Model: ObservableObject {
    static let shared = Model()
    @Published var job: String?                 // what is running now
    @Published var stage = ""
    @Published var progress: Double?
    @Published var notes: [String] = []
    @Published var lines: [String] = []
    @Published var results: [String: Outcome] = [:]
    @Published var levels: [Level] = []
    @Published var boards: [Board] = []
    @Published var ports: [Port] = []
    @Published var version = ""
    @Published var volts = "" { didSet { if volts != oldValue { voltsOK = false; results["measure"] = nil } } }     // a new number needs a new check
    @Published var voltsOK = false
    @Published var tested = false
    @Published var backedUp = false
    @Published var maxTemp = 90
    @Published var page: Page = .flash
    private var unseen = 0 { didSet { NSApp.dockTile.badgeLabel = unseen > 0 ? "\(unseen)" : nil } }
    private var awake: NSObjectProtocol?

    /// Steps that change the dryer must never be cut short.
    var writing: Bool { ["flash", "restore", "j26update", "j26undo"].contains(job ?? "") }
    var busy: Bool { job != nil }

    func refresh() async {
        let r = await call("info", [:])
        if let v = r.version { version = v }
        levels = r.levels ?? levels; boards = r.boards ?? boards
        if !levels.isEmpty, !levels.contains(where: { $0.c == maxTemp }) { maxTemp = levels[0].c }
        if !r.ok { results["info"] = r }
    }
    func findPorts() async { let r = await call("ports", [:]); ports = r.ports ?? [] }

    /// Run a step the person started, showing it live. Only one at a time.
    @discardableResult func start(_ name: String, _ params: [String: Any] = [:]) async -> Outcome {
        guard job == nil else { return .broken("Another step is still running.") }
        job = name; stage = "Starting"; progress = nil; notes = []; lines = []; results[name] = nil
        
        awake = ProcessInfo.processInfo.beginActivity(options: [.userInitiated, .idleSystemSleepDisabled, .suddenTerminationDisabled, .automaticTerminationDisabled], reason: "Working with the dryer")
        let r = await call(name, params, live: true)
        if let a = awake { ProcessInfo.processInfo.endActivity(a); awake = nil }
        results[name] = r; job = nil; progress = nil
        if !NSApp.isActive { unseen += 1; NSApp.requestUserAttention(r.ok ? .informationalRequest : .criticalRequest) }
        NSAccessibility.post(element: NSApp as Any, notification: .announcementRequested, userInfo: [.announcement: r.say?.title ?? (r.ok ? "Done" : "Stopped"), .priority: NSAccessibilityPriorityLevel.high.rawValue])
        await refresh()
        return r
    }
    func seen() { unseen = 0 }

    private func take(_ e: Event) {
        switch e.ev {
        case "stage": stage = e.text ?? ""; progress = nil
        case "progress": progress = Double(e.value ?? 0) / 100
        case "note": if let t = e.text, notes.last != t { notes.append(t) }
        case "log": if let t = e.text { lines.append(t); if lines.count > 4000 { lines.removeFirst(1000) } }
        default: break
        }
    }

    private func call(_ name: String, _ params: [String: Any], live: Bool = false) async -> Outcome {
        let p = Process(), inp = Pipe(), out = Pipe(), err = Pipe()
        p.executableURL = Place.python
        p.arguments = ["-I", "-B", "-u", Place.res.appending(path: "engine/engine.py").path, name]
        p.environment = Place.env; p.standardInput = inp; p.standardOutput = out; p.standardError = err
        do { try p.run() } catch { return .broken("macOS wouldn't start the app's built-in tools (\(error.localizedDescription)).") }
        inp.fileHandleForWriting.write((try? JSONSerialization.data(withJSONObject: params)) ?? Data("{}".utf8))
        try? inp.fileHandleForWriting.close()
        let errText = Task.detached { String(decoding: err.fileHandleForReading.readDataToEndOfFile(), as: UTF8.self) }
        var last: Outcome?
        do {
            for try await line in out.fileHandleForReading.bytes.lines {
                let d = Data(line.utf8)
                guard let e = try? JSONDecoder().decode(Event.self, from: d) else { if live { lines.append(line) }; continue }
                if e.ev == "result" {
                    do { last = try JSONDecoder().decode(Outcome.self, from: d) } catch { lines.append("unreadable result: \(error)") }
                } else if live { take(e) }
            }
        } catch { lines.append("reading stopped: \(error)") }
        let tail = await errText.value.suffix(400)
        if last == nil, !tail.isEmpty { lines.append(String(tail)) }
        return last ?? .broken("The step ended without an answer." + (tail.isEmpty ? "" : " Details are in the log."))
    }
}

/// The J26 live log: the kit's own log tool, kept running, with a line to type commands.
@MainActor final class CableLog: ObservableObject {
    static let shared = CableLog()
    @Published var on = false
    @Published var text = ""
    @Published var panel = false
    private var p: Process?, inp: Pipe?
    let logs = Place.home.appending(path: "J26 Logs")

    func start(_ port: String) {
        guard p == nil else { return }
        let q = Process(), i = Pipe(), o = Pipe(); text = ""
        q.executableURL = Place.python
        // No phone page: it would listen on the whole network. The panel listens on this Mac only.
        q.arguments = ["-I", "-B", "-u", Place.res.appending(path: "engine/cable_log.py").path, Place.support.appending(path: "kit/J26 USB logger/laptop/fauxpi_bridge.py").path, "usb-log", "--out", logs.path, "--port", port, "--no-phone"]
        var e = Place.env; e["FAUXPI_BRIDGE_SETTINGS"] = Place.support.appending(path: "j26_settings.json").path; e["FAUXPI_NO_BROWSER"] = "1"
        q.environment = e; q.standardInput = i; q.standardOutput = o; q.standardError = o; q.currentDirectoryURL = Place.support
        o.fileHandleForReading.readabilityHandler = { h in
            let d = h.availableData; if d.isEmpty { h.readabilityHandler = nil; return }
            let s = String(decoding: d, as: UTF8.self).replacingOccurrences(of: "\u{1B}\\[[0-9;?]*[A-Za-z]", with: "", options: .regularExpression).replacingOccurrences(of: "\r", with: "")
            Task { @MainActor in self.text = String((self.text + s).suffix(60_000)); if s.contains("127.0.0.1:8768") { self.panel = true } }
        }
        q.terminationHandler = { _ in Task { @MainActor in self.p = nil; self.inp = nil; self.on = false; self.panel = false } }
        do { try q.run(); p = q; inp = i; on = true } catch { text = "The log couldn't start: \(error.localizedDescription)" }
    }
    /// One line only. cable_log.py lets notes and allowed commands through and says why it stopped the rest.
    func send(_ s: String) { let line = s.split(whereSeparator: \.isNewline).first.map(String.init) ?? ""; try? inp?.fileHandleForWriting.write(contentsOf: Data((line + "\n").utf8)) }
    func stop() { p?.interrupt() }                       // like Ctrl+C: the tool closes its files itself
}
