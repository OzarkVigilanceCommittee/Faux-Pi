import SwiftUI
import WebKit

enum Page: String, CaseIterable, Identifiable {
    case flash = "Flash", guide = "3D guide", dryers = "My dryers", calibrate = "Calibrate", cable = "J26 cable", filament = "Filament", help = "Help"
    var id: String { rawValue }
    var icon: String { switch self { case .flash: "bolt.fill"; case .guide: "cube.transparent"; case .dryers: "archivebox"; case .calibrate: "thermometer.medium"; case .cable: "cable.connector"; case .filament: "circle.dashed.inset.filled"; case .help: "questionmark.circle" } }
}

final class Delegate: NSObject, NSApplicationDelegate {
    func applicationShouldTerminateAfterLastWindowClosed(_ s: NSApplication) -> Bool { true }
    func applicationDidBecomeActive(_ n: Notification) { Task { @MainActor in Model.shared.seen() } }
    @MainActor func applicationShouldTerminate(_ s: NSApplication) -> NSApplication.TerminateReply {
        if Model.shared.writing {
            let a = NSAlert(); a.messageText = "Your dryer is being written right now"; a.informativeText = "Quitting would leave it half-written. Wait for this step to finish, then quit."
            a.addButton(withTitle: "Keep going"); a.runModal(); return .terminateCancel
        }
        CableLog.shared.stop(); return .terminateNow
    }
}

@main struct FauxPiApp: App {
    @NSApplicationDelegateAdaptor(Delegate.self) var delegate
    @StateObject private var m = Model.shared
    var body: some Scene {
        Window("Faux Pi", id: "main") { Root().environmentObject(m).tint(Brand.red).frame(minWidth: 900, minHeight: 620) }
            .defaultSize(width: 1180, height: 780)
            .commands {
                CommandGroup(replacing: .newItem) {}
                CommandGroup(replacing: .help) { Button("Faux Pi Help") { m.page = .help } }
                CommandMenu("Go") { ForEach(Array(Page.allCases.enumerated()), id: \.element) { i, p in Button(p.rawValue) { m.page = p }.keyboardShortcut(KeyEquivalent(Character("\(i + 1)"))) } }
            }
    }
}

enum Brand {
    static let red = Color(nsColor: NSColor(name: nil) { $0.bestMatch(from: [.aqua, .darkAqua]) == .darkAqua ? NSColor(red: 1, green: 0.45, blue: 0.3, alpha: 1) : NSColor(red: 0.83, green: 0.2, blue: 0.06, alpha: 1) })
    static let amber = Color(red: 0.95, green: 0.65, blue: 0.25)
    static func tone(_ t: String) -> (Color, String) {
        switch t { case "good": (.green, "checkmark.circle.fill"); case "info": (.blue, "info.circle.fill"); case "stop": (.red, "hand.raised.fill"); default: (.orange, "exclamationmark.triangle.fill") }
    }
}

struct Root: View {
    @EnvironmentObject var m: Model
    var body: some View {
        NavigationSplitView {
            List(Page.allCases, selection: Binding(get: { m.page }, set: { if let p = $0 { m.page = p } })) { p in Label(p.rawValue, systemImage: p.icon).tag(p).padding(.vertical, 3).listItemTint(Brand.red) }
                .navigationSplitViewColumnWidth(min: 200, ideal: 205, max: 240)
                .safeAreaInset(edge: .bottom) { VStack(alignment: .leading, spacing: 3) { Text("A Mac fork of Faux Pi"); Link("by OzarkVigilanceCommittee", destination: URL(string: "https://github.com/OzarkVigilanceCommittee/Faux-Pi")!); if !m.version.isEmpty { Text("Kit \(m.version.components(separatedBy: " (").first ?? "") beta") } }.font(.caption).foregroundStyle(.secondary).frame(maxWidth: .infinity, alignment: .leading).padding(14) }
        } detail: {
            switch m.page {
            case .flash: FlashPage()
            case .guide: GuidePage()
            case .dryers: DryersPage()
            case .calibrate: CalibratePage()
            case .cable: CablePage()
            case .filament: FilamentPage()
            case .help: HelpPage()
            }
        }
        .task { await m.refresh() }
    }
}

// MARK: - shared pieces

struct PageScroll<C: View>: View {
    let title: String, sub: String; @ViewBuilder var content: C
    var body: some View {
        ScrollView { VStack(alignment: .leading, spacing: 18) {
            VStack(alignment: .leading, spacing: 5) { Text(title).font(.system(size: 28, weight: .bold)); if !sub.isEmpty { Text(sub).font(.title3).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true) } }
            content
        }.frame(maxWidth: 820, alignment: .leading).padding(30).frame(maxWidth: .infinity) }
        .navigationTitle(title)
    }
}
struct Card<C: View>: View {
    @ViewBuilder var content: C
    var body: some View { VStack(alignment: .leading, spacing: 12) { content }.frame(maxWidth: .infinity, alignment: .leading).padding(18).background(.background.secondary, in: .rect(cornerRadius: 14)).overlay(RoundedRectangle(cornerRadius: 14).stroke(.separator.opacity(0.6))) }
}
struct Bullets: View {
    let items: [String]; var numbered = false
    var body: some View { VStack(alignment: .leading, spacing: 6) { ForEach(Array(items.enumerated()), id: \.offset) { i, t in
        HStack(alignment: .firstTextBaseline, spacing: 9) { Text(numbered ? "\(i + 1)." : "•").foregroundStyle(.secondary).monospacedDigit(); Text(t).fixedSize(horizontal: false, vertical: true) } } } }
}
struct Warn: View {
    let text: String; var color = Color.orange; var icon = "exclamationmark.triangle.fill"
    var body: some View { HStack(alignment: .firstTextBaseline, spacing: 10) { Image(systemName: icon).foregroundStyle(color); Text(text).fixedSize(horizontal: false, vertical: true) }.padding(12).frame(maxWidth: .infinity, alignment: .leading).background(color.opacity(0.12), in: .rect(cornerRadius: 10)) }
}

/// What's happening now, or how the last run of these steps ended.
struct StepStatus: View {
    @EnvironmentObject var m: Model
    let jobs: [String]; @State private var showLog = false
    var body: some View {
        if let j = m.job, jobs.contains(j) {
            VStack(alignment: .leading, spacing: 10) {
                HStack(spacing: 10) { if m.progress == nil { ProgressView().controlSize(.small) }; Text(m.stage).font(.headline) }
                if let p = m.progress { ProgressView(value: p) }
                if m.writing { Label("Don't touch the wires, close the lid, or unplug anything.", systemImage: "hand.raised.fill").foregroundStyle(.orange) }
                if let n = m.notes.last { Text(n).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true) }
            }.padding(14).frame(maxWidth: .infinity, alignment: .leading).background(.quaternary.opacity(0.5), in: .rect(cornerRadius: 10))
        } else if let j = jobs.first(where: { m.results[$0] != nil }), let r = m.results[j], let s = r.say {
            let (color, icon) = Brand.tone(s.tone)
            VStack(alignment: .leading, spacing: 11) {
                Label { Text(s.title).font(.title3.bold()) } icon: { Image(systemName: icon).foregroundStyle(color) }
                if !s.what.isEmpty { Text(s.what).fixedSize(horizontal: false, vertical: true) }
                if !s.dryer.isEmpty { HStack(alignment: .firstTextBaseline) { Text("Your dryer").bold(); Text(s.dryer).fixedSize(horizontal: false, vertical: true) } }
                if !s.steps.isEmpty { Text(r.ok ? "Next" : "What to do").bold(); Bullets(items: s.steps, numbered: s.steps.count > 1) }
                HStack {
                    Button(showLog ? "Hide technical log" : "Show technical log") { showLog.toggle() }
                    if let l = r.log { Button("Save log…") { saveCopy(URL(filePath: l)) } }
                    if ["different", "backup_ok", "backup_damaged"].contains(r.code), let p = r.path { Button("Open backup folder") { NSWorkspace.shared.open(URL(filePath: p)) } }
                }.controlSize(.small)
                if showLog { LogText(text: logText(r)) }
            }.padding(16).frame(maxWidth: .infinity, alignment: .leading).background(color.opacity(0.1), in: .rect(cornerRadius: 12)).textSelection(.enabled)
        }
    }
    private func logText(_ r: Outcome) -> String { r.log.flatMap { try? String(contentsOfFile: $0, encoding: .utf8) } ?? m.lines.joined(separator: "\n") }
}
struct LogText: View {
    let text: String
    var body: some View { ScrollView { Text(text).font(.system(size: 11, design: .monospaced)).textSelection(.enabled).frame(maxWidth: .infinity, alignment: .leading).padding(10) }.defaultScrollAnchor(.bottom).frame(height: 220).background(.background, in: .rect(cornerRadius: 8)).overlay(RoundedRectangle(cornerRadius: 8).stroke(.separator)) }
}
@MainActor func saveCopy(_ u: URL) {
    let s = NSSavePanel(); s.nameFieldStringValue = "Faux Pi log " + u.lastPathComponent
    guard s.runModal() == .OK, let to = s.url else { return }
    do { if FileManager.default.fileExists(atPath: to.path) { try FileManager.default.removeItem(at: to) }; try FileManager.default.copyItem(at: u, to: to) } catch { NSAlert(error: error).runModal() }
}

// MARK: - the 3D guide

/// Serves the bundled web folder (and nothing else) to the guide. It never goes online.
final class LocalFiles: NSObject, WKURLSchemeHandler {
    func webView(_ w: WKWebView, start t: WKURLSchemeTask) {
        let root = Place.res.appending(path: "web").standardizedFileURL, u = t.request.url!
        let f = root.appending(path: u.path.isEmpty || u.path == "/" ? "index.html" : String(u.path.dropFirst())).standardizedFileURL
        guard f.path.hasPrefix(root.path + "/"), let d = try? Data(contentsOf: f) else { t.didFailWithError(URLError(.fileDoesNotExist)); return }
        let type = ["js": "text/javascript", "html": "text/html", "css": "text/css"][f.pathExtension] ?? "application/octet-stream"
        t.didReceive(HTTPURLResponse(url: u, statusCode: 200, httpVersion: "HTTP/1.1", headerFields: ["Content-Type": type + "; charset=utf-8"])!); t.didReceive(d); t.didFinish()
    }
    func webView(_ w: WKWebView, stop t: WKURLSchemeTask) {}
}
struct GuideView: NSViewRepresentable {
    var start = ""; var done: () -> Void
    final class Co: NSObject, WKScriptMessageHandler, WKNavigationDelegate {
        var done: () -> Void = {}
        func userContentController(_ c: WKUserContentController, didReceive m: WKScriptMessage) { let b = m.body as? [String: Any]; if b?["done"] != nil { done() } }
        func webView(_ w: WKWebView, decidePolicyFor a: WKNavigationAction) async -> WKNavigationActionPolicy { a.request.url?.scheme == "fauxpi" ? .allow : .cancel }
    }
    func makeCoordinator() -> Co { Co() }
    func makeNSView(context c: Context) -> WKWebView {
        let cfg = WKWebViewConfiguration(); cfg.setURLSchemeHandler(LocalFiles(), forURLScheme: "fauxpi"); cfg.userContentController.add(c.coordinator, name: "guide"); cfg.websiteDataStore = .nonPersistent()
        let w = WKWebView(frame: .zero, configuration: cfg); w.navigationDelegate = c.coordinator; w.underPageBackgroundColor = .windowBackgroundColor
        w.load(URLRequest(url: URL(string: "fauxpi://guide/index.html" + (start.isEmpty ? "" : "#" + start))!)); return w
    }
    func updateNSView(_ w: WKWebView, context c: Context) { c.coordinator.done = done }
    static func dismantleNSView(_ w: WKWebView, coordinator: Co) { w.configuration.userContentController.removeAllScriptMessageHandlers() }
}
struct GuidePage: View {
    @EnvironmentObject var m: Model
    var body: some View { GuideView { m.page = .flash }.navigationTitle("Open and wire the dryer") }
}
