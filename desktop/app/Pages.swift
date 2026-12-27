import SwiftUI

/// The kit asks for the 5V check before every step that connects to the dryer. So does the app.
struct ConnectButton: View {
    @EnvironmentObject var m: Model
    let title: String, job: String; var params: [String: Any] = [:]; var write = false; var question = ""; var disabled = false; var prominent = true
    var after: (Outcome) -> Void = { _ in }
    @State private var ask = false
    var body: some View {
        Group { if prominent { Button(title) { ask = true }.buttonStyle(.borderedProminent) } else { Button(title) { ask = true } } }
            .controlSize(.large).disabled(m.busy || disabled).opacity(m.busy || disabled ? 0.45 : 1)
            .alert(write ? question : "Before the ST-Link connects", isPresented: $ask) {
                Button(write ? "It's all correct. Write it" : "It's all correct. Connect") { Task {
                    var p = params; p["confirm33"] = true; if write { p["confirm_write"] = true }
                    after(await m.start(job, p))
                } }
                Button("Not yet", role: .cancel) {}
            } message: { Text("Check with your own eyes:\n\n• The red wire is on 3.3V and goes to the square VCC hole.\n• Nothing is on 5V. 5V destroys the dryer's chip for good.\n• The dryer is unplugged from the wall.") }
    }
}

struct FlashPage: View {
    @EnvironmentObject var m: Model
    @State private var open: Int? = 1
    @AppStorage("label") private var label = ""
    private var volts: Double? { Double(m.volts.replacingOccurrences(of: ",", with: ".")) }
    private var level: Level? { m.levels.first { $0.c == m.maxTemp } }
    var body: some View {
        PageScroll(title: "Flash your dryer", sub: "Raises the limit on a Creality Space Pi X4 Lite (model DB-06) from 75 °C to as high as 100 °C. Your own firmware is backed up first.") {
            if let r = m.results["info"], !r.ok { StepStatus(jobs: ["info"]) }
            measureStep(1); wireStep(2)
            step(3, "Test the connection", done: m.tested) {
                Text("This only looks. It changes nothing on the dryer.")
                ConnectButton(title: "Test connection", job: "test", params: ["volts": m.volts], disabled: !m.voltsOK) { if $0.ok { m.tested = true; open = 4 } }
                if !m.voltsOK { Text("Enter the measured voltage first.").foregroundStyle(.secondary) }
                StepStatus(jobs: ["test"])
            }
            step(4, "Back up your dryer", done: m.backedUp) {
                Text("Saves your factory firmware on this Mac and checks it's a version Faux Pi knows. You can go back to it any time.")
                TextField("Name for this dryer (optional)", text: $label).textFieldStyle(.roundedBorder).frame(maxWidth: 340)
                ConnectButton(title: "Back up and check", job: "backup", params: ["label": label], disabled: !m.voltsOK) { if $0.ok { m.backedUp = true; open = 5 } }
                StepStatus(jobs: ["backup"])
            }
            step(5, "Choose the limit and flash", done: m.results["flash"]?.ok == true) {
                Picker("Temperature limit", selection: $m.maxTemp) { ForEach(m.levels) { Text("\($0.c) °C  \($0.name)").tag($0.c) } }.fixedSize().disabled(m.busy)
                Text(m.maxTemp == 90 ? "The normal choice. It covers every drying preset." : "Tested mainly on the developer's own dryer. Stay nearby for the first runs, with a thermocouple in the chamber. Some heaters can't hold this much.").foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                if m.maxTemp > 90 { Warn(text: "Many clear plastic spools soften between 90 and 100 °C. The air right at the heater is hotter than the setting.") }
                ConnectButton(title: "Flash \(m.maxTemp) °C", job: "flash", params: ["max": m.maxTemp], write: true, question: "Replace the dryer's firmware with the \(m.maxTemp) °C version?", disabled: !m.voltsOK || !m.backedUp || m.levels.isEmpty) { if $0.ok { open = 6 } }
                if !m.backedUp { Text("Back up this dryer first.").foregroundStyle(.secondary) }
                StepStatus(jobs: ["flash"])
            }
            step(6, "Close it up and calibrate", done: false) {
                Bullets(items: ["Unplug the ST-Link from the Mac, then take off the wires and the pin strip.", "Nothing loose may stay on the board: no pins, wire or solder.", "Close the case, put in the 4 screws, and press the feet back on.", "Plug the dryer into the wall."], numbered: true)
                Text("Until you calibrate, the display can be a few degrees off.")
                Button("Show me how to calibrate") { m.page = .calibrate }.controlSize(.large)
            }
            Text("Flashing voids the dryer's warranty. This is a beta.").font(.callout).foregroundStyle(.secondary)
        }
    }
    private func measureStep(_ n: Int) -> some View {
        step(n, "Measure the ST-Link", done: m.voltsOK) {
            Text("Plug only the ST-Link into the Mac. Set a multimeter to DC volts, put black on GND and red on 3.3V, and enter what it reads.")
            HStack { TextField("3.3", text: $m.volts).textFieldStyle(.roundedBorder).frame(width: 90).onSubmit(checkVolts).accessibilityLabel("Measured volts"); Text("volts"); Button("Check", action: checkVolts).disabled(volts == nil || m.busy) }
            if let v = volts, m.results["measure"] != nil, !m.voltsOK {
                if v > 3.6 { Warn(text: "Don't connect this ST-Link. That voltage would destroy the dryer's chip. Check that red isn't on a 5V pin. If it really reads this high, use a different ST-Link.", color: .red, icon: "hand.raised.fill") }
                else { Warn(text: "Too low. A good one reads 3.0 to 3.6 V. Check the probes, the meter's setting, and that the ST-Link is plugged in.") }
            }
        }
    }
    private func wireStep(_ n: Int) -> some View {
        step(n, "Open the dryer and wire it", done: m.tested) {
            Text("The 3D guide shows every part, from the rubber feet to the last wire. Unplug the dryer from the wall first.")
            Button { m.page = .guide } label: { Label("Open the 3D guide", systemImage: "cube.transparent") }.controlSize(.large)
        }
    }
    private func checkVolts() {
        guard let v = volts, !m.busy else { return }
        m.voltsOK = (3.0...3.6).contains(v)
        Task { _ = await m.start("measure", ["volts": "\(v)", "confirm33": true]); if m.voltsOK { withAnimation { open = 2 } } }
    }
    @ViewBuilder private func step<C: View>(_ n: Int, _ title: String, done: Bool, @ViewBuilder _ c: () -> C) -> some View {
        Card {
            Button { withAnimation(.snappy(duration: 0.2)) { open = open == n ? nil : n } } label: {
                HStack(spacing: 12) {
                    ZStack { Circle().fill(done ? Color.green : open == n ? Brand.red : Color.secondary.opacity(0.25)); if done { Image(systemName: "checkmark").font(.caption.bold()).foregroundStyle(.white) } else { Text("\(n)").font(.callout.bold()).foregroundStyle(open == n ? .white : .primary) } }.frame(width: 26, height: 26)
                    Text(title).font(.title3.weight(.semibold)); Spacer(); Image(systemName: "chevron.right").rotationEffect(.degrees(open == n ? 90 : 0)).foregroundStyle(.secondary)
                }.contentShape(.rect)
            }.buttonStyle(.plain).accessibilityLabel("Step \(n), \(title)\(done ? ", done" : "")")
            if open == n { VStack(alignment: .leading, spacing: 12, content: c).padding(.leading, 38) }
        }
    }
}
struct DryersPage: View {
    @EnvironmentObject var m: Model
    var body: some View {
        PageScroll(title: "My dryers", sub: "Every dryer you've backed up on this Mac.") {
            if m.boards.isEmpty { ContentUnavailableView("No dryers yet", systemImage: "archivebox", description: Text("Back up a dryer on the Flash page and it shows up here.")) }
            ForEach(m.boards) { b in Card {
                HStack { Text(b.title).font(.title3.weight(.semibold)); if b.current && m.boards.count > 1 { Text("Last used").font(.caption).padding(.horizontal, 8).padding(.vertical, 3).background(.quaternary, in: .capsule) }; Spacer(); Button("Show in Finder") { NSWorkspace.shared.open(URL(filePath: b.path)) } }
                Label(b.backup ? "Factory backup saved" : "No usable factory backup", systemImage: b.backup ? "checkmark.shield.fill" : "exclamationmark.triangle.fill").foregroundStyle(b.backup ? .green : .orange)
                Text(b.id).font(.caption.monospaced()).foregroundStyle(.secondary).textSelection(.enabled)
            } }
            if !m.boards.isEmpty { Warn(text: "Keep a copy of the backups somewhere safe, but never post the .bin files. They contain Creality's firmware.", color: .blue, icon: "info.circle.fill") }
            Card {
                Text("Go back to factory").font(.title3.weight(.semibold))
                Text("Puts the connected dryer's own factory backup back on it. The app reads the chip's ID first and only uses that dryer's backup. The limit goes back to 75 °C.")
                ConnectButton(title: "Restore factory firmware", job: "restore", write: true, question: "Put the factory firmware back?", disabled: !m.voltsOK || !m.boards.contains { $0.backup }, prominent: false)
                if !m.voltsOK { Text("Open and wire the dryer, and enter the measured voltage on the Flash page first.").foregroundStyle(.secondary) }
                StepStatus(jobs: ["restore"])
            }
            Card {
                Text("Test report").font(.title3.weight(.semibold))
                Text("Makes a text file about your last-used dryer for the developer. It contains no firmware and no personal paths. Fill in what you saw before you post it.")
                HStack {
                    Button("Make a report") { Task { let r = await m.start("report"); if r.ok, let p = r.path { NSWorkspace.shared.activateFileViewerSelecting([URL(filePath: p)]) } } }.disabled(m.busy)
                    Link("Post it on GitHub", destination: URL(string: "https://github.com/OzarkVigilanceCommittee/Faux-Pi/issues/new/choose")!)
                }
                StepStatus(jobs: ["report"])
            }
        }
    }
}

struct CalibratePage: View {
    @EnvironmentObject var m: Model
    struct Row: Identifiable { let id = UUID(); var chamber = "L", display = "", measured = "" }
    @State private var rows = ["L", "R"].flatMap { c in ["40", "55", "70", "85"].map { Row(chamber: c, display: $0) } }
    private func num(_ s: String) -> Double? { Double(s.replacingOccurrences(of: ",", with: ".")) }
    private var points: [[String: Any]] { rows.compactMap { r in num(r.display).flatMap { d in num(r.measured).map { ["chamber": r.chamber, "display": d, "measured": $0] } } } }
    var body: some View {
        PageScroll(title: "Calibrate", sub: "Makes the display match the real air temperature. You need a thermometer with a thin probe.") {
            Card {
                Text("Where the probe goes").font(.title3.weight(.semibold))
                Text("Feed it through a filament hole. The tip belongs in open air where the filament sits: above the hub, halfway to the spool's outer edge, touching nothing. Keep the lid closed.")
                HStack(spacing: 14) { Photo("11-probe-feed-hole.jpg", "In through the filament hole"); Photo("12-probe-at-spool.jpg", "Tip at the spool, in open air") }
            }
            Card {
                Text("On the dryer (easiest)").font(.title3.weight(.semibold))
                Bullets(items: ["Set a temperature and wait until the probe is steady, about 12 to 20 minutes.", "Hold UP and DOWN together for 2 seconds, until CAL blinks.", "Press SET twice within 5 seconds. The screen shows CAL L or CAL r.", "Press UP or DOWN until the display matches your probe.", "Press SET to save.", "Repeat at other temperatures, for example 45, 60, 75 and 90 °C, then do the other chamber."], numbered: true)
                Text("Each chamber holds 12 points. They stay through power cuts, and through a new flash with the same starting values.").foregroundStyle(.secondary)
            }
            Card {
                Text("From readings").font(.title3.weight(.semibold))
                Text("Note the display and your probe at several temperatures, then enter them here. You need at least 3 per chamber, spread over 20 °C or more. Take them with no saved points on the dryer.")
                Grid(alignment: .leading, horizontalSpacing: 14, verticalSpacing: 7) {
                    GridRow { Text("Chamber"); Text("Display °C"); Text("Probe °C"); Text("") }.font(.callout.bold()).foregroundStyle(.secondary)
                    ForEach($rows) { $r in GridRow {
                        Picker("Chamber", selection: $r.chamber) { Text("Left").tag("L"); Text("Right").tag("R") }.labelsHidden().frame(width: 100)
                        TextField("", text: $r.display).textFieldStyle(.roundedBorder).frame(width: 90).accessibilityLabel("Display"); TextField("", text: $r.measured).textFieldStyle(.roundedBorder).frame(width: 90).accessibilityLabel("Probe")
                        Button("Remove reading", systemImage: "minus.circle") { rows.removeAll { $0.id == r.id } }.labelStyle(.iconOnly).buttonStyle(.borderless)
                    } }
                }
                HStack {
                    Button("Add a reading") { rows.append(Row()) }
                    Button("Save calibration") { Task { await m.start("calibrate", ["points": points]) } }.buttonStyle(.borderedProminent).disabled(points.count < 3 || m.busy).opacity(points.count < 3 || m.busy ? 0.45 : 1)
                    if m.ownCalibration { Button("Back to the kit's values") { Task { m.results["calibrate"] = nil; await m.start("calibration_reset") } }.disabled(m.busy) }
                }
                if m.ownCalibration { Label("Your own values are in use for the next flash.", systemImage: "checkmark.circle.fill").foregroundStyle(.green) }
                StepStatus(jobs: ["calibrate"])
                if let f = m.results["calibrate"]?.fits { ForEach(f, id: \.self) { Text("\($0.side.capitalized): \($0.points) readings, largest leftover error \($0.worst, specifier: "%.1f") °C").foregroundStyle(.secondary) } }
            }
        }
    }
}
struct Photo: View {
    let file: String, text: String
    init(_ f: String, _ t: String) { file = f; text = t }
    var body: some View { VStack(alignment: .leading, spacing: 5) {
        if let i = NSImage(contentsOf: Place.res.appending(path: "photos/\(file)")) { Image(nsImage: i).resizable().scaledToFill().frame(height: 170).frame(maxWidth: .infinity).clipShape(.rect(cornerRadius: 10)).accessibilityLabel(text) }
        Text(text).font(.callout).foregroundStyle(.secondary) } }
}

struct CablePage: View {
    @EnvironmentObject var m: Model
    @StateObject private var c = CableLog.shared
    @State private var port = ""
    @State private var cmd = ""
    @State private var isolated = false
    @State private var ask: String?
    private var ready: Bool { !port.isEmpty && isolated }
    var body: some View {
        PageScroll(title: "J26 cable", sub: "Optional. A USB serial adapter on J26 shows a live log and updates the dryer without opening it again.") {
            Warn(text: "The dryer has wall power while you use this cable, and its board may not be isolated from the wall. Always put a USB isolator between the Mac and the adapter. Unplug this cable before you use the ST-Link.", color: .red, icon: "bolt.trianglebadge.exclamationmark.fill")
            Card {
                Text("Connect").font(.title3.weight(.semibold))
                Bullets(items: ["Unplug the dryer. Set the adapter to 3.3 V.", "J26 GND to GND, J26 TX to the adapter's RXD, J26 RX to the adapter's TXD. Leave the adapter's VCC empty.", "Close the case, then plug the dryer in."], numbered: true)
                HStack {
                    Picker("Adapter", selection: $port) { Text("Choose…").tag(""); ForEach(m.ports) { Text($0.name.isEmpty ? $0.device : "\($0.name) (\($0.device.replacingOccurrences(of: "/dev/", with: "")))").tag($0.device) } }.fixedSize().disabled(c.on || m.busy)
                    Button("Look again") { Task { await look() } }.disabled(m.busy)
                }
                if m.ports.isEmpty { Text("No USB serial adapter found.").foregroundStyle(.secondary) }
                Toggle("A USB isolator is in place, and the adapter is set to 3.3 V", isOn: $isolated)
            }
            Card {
                Text("Live log").font(.title3.weight(.semibold))
                HStack {
                    if c.on { Button("Stop") { c.stop() } } else { Button("Start") { c.start(port) }.buttonStyle(.borderedProminent).disabled(!ready || m.busy).opacity(!ready || m.busy ? 0.45 : 1) }
                    if c.panel { Link("Open the dryer's buttons", destination: URL(string: "http://127.0.0.1:8768")!) }
                    Button("Open log folder") { try? FileManager.default.createDirectory(at: c.logs, withIntermediateDirectories: true); NSWorkspace.shared.open(c.logs) }
                }
                if !c.text.isEmpty { LogText(text: c.text) }
                if c.on { TextField("Type a note, or /help for commands", text: $cmd).textFieldStyle(.roundedBorder).onSubmit { let t = cmd.trimmingCharacters(in: .whitespaces); guard !t.isEmpty else { return }
                    if t.hasPrefix("/elemlimit") { c.text += "\nThe heater limit can't be changed from this app.\n" } else if t.hasPrefix("/update") || t.hasPrefix("/undoupdate") { c.text += "\nUse the Update card below. Stop the log first.\n" } else { c.send(t) }; cmd = "" } }
            }
            Card {
                Text("Update over the cable").font(.title3.weight(.semibold))
                Text("Works if this dryer was flashed with Faux Pi V8.14(b) or later and backed up on this Mac. Turn both chambers off first.")
                Picker("Temperature limit", selection: $m.maxTemp) { ForEach(m.levels) { Text("\($0.c) °C  \($0.name)").tag($0.c) } }.fixedSize().disabled(m.busy)
                HStack { Button("Update") { ask = "j26update" }.buttonStyle(.borderedProminent); Button("Undo the last update") { ask = "j26undo" } }.disabled(!ready || c.on || m.busy || m.boards.isEmpty).opacity(!ready || c.on || m.busy || m.boards.isEmpty ? 0.45 : 1)
                if c.on { Text("Stop the live log first. Only one of them can use the cable.").foregroundStyle(.secondary) }
                StepStatus(jobs: ["j26update", "j26undo"].filter { $0 == m.job || m.results[$0] != nil })
            }
        }
        .task { await look() }
        .alert(ask == "j26undo" ? "Put the previous version back?" : "Update to the \(m.maxTemp) °C version?", isPresented: Binding(get: { ask != nil }, set: { if !$0 { ask = nil } }), presenting: ask) { j in
            Button(j == "j26undo" ? "Put it back" : "Update") { m.results["j26update"] = nil; m.results["j26undo"] = nil; Task { await m.start(j, ["confirm_write": true, "port": port, "max": m.maxTemp]) } }
            Button("Cancel", role: .cancel) {}
        } message: { _ in Text("Leave the dryer plugged in and the cable connected until it finishes. Keep the Mac's lid open.") }
    }
    private func look() async { await m.findPorts(); if port.isEmpty || !m.ports.contains(where: { $0.device == port }) { let t = m.ports.filter(\.ttl); port = t.count == 1 ? t[0].device : "" } }
}

struct FilamentPage: View {
    struct F: Identifiable, Hashable { let id: String, factory: Int, kit: Int, hours: Int, rh: String, makers: String, tip: String }
    static let all = [
        F(id: "PLA", factory: 50, kit: 50, hours: 6, rh: "30 %", makers: "Polymaker 55 °C, 6 h. Bambu 50 to 60 °C, 8 h. Prusa 45 °C, 6 h. Overture 50 °C, 7 h.", tip: ""),
        F(id: "PETG", factory: 65, kit: 60, hours: 6, rh: "20 %", makers: "Polymaker 65 °C, 6 h. Bambu 60 to 70 °C, 8 h. Prusa 55 °C, 6 h. Overture 65 °C, 7 h.", tip: ""),
        F(id: "TPU", factory: 60, kit: 65, hours: 8, rh: "20 %", makers: "Polymaker 70 °C, 8 h. Bambu 65 to 75 °C, 8 h. Prusa 60 °C, 4 to 6 h. Overture 70 °C, 7 h.", tip: "Bambu calls for desiccant while printing."),
        F(id: "ABS", factory: 75, kit: 70, hours: 7, rh: "20 %", makers: "Polymaker 70 °C, 6 h. Bambu 75 to 85 °C, 8 h. Overture 75 °C, 7 h.", tip: ""),
        F(id: "ASA", factory: 75, kit: 75, hours: 7, rh: "20 %", makers: "Polymaker 70 °C, 7 h. Bambu 75 to 85 °C, 8 h. Prusa 80 °C, 4 h. Overture 75 °C, 7 h.", tip: ""),
        F(id: "PET", factory: 75, kit: 75, hours: 8, rh: "20 %", makers: "Bambu PET-CF 75 to 85 °C, 8 to 12 h. Siraya Tech PET-CF and PET-GF 100 to 120 °C, 4 to 6 h, only if it shows moisture.", tip: "PET-CF and PET-GF dry on this preset too."),
        F(id: "PC", factory: 75, kit: 75, hours: 6, rh: "20 %", makers: "Polymaker 75 °C, 6 h. Bambu 75 to 85 °C, 8 h. Prusa PC Blend 85 °C, 5 h. Overture 75 °C, 7 h.", tip: "Repeated drying can make PC brittle. Use desiccant while printing."),
        F(id: "PA (nylon)", factory: 75, kit: 75, hours: 10, rh: "20 %", makers: "Polymaker CoPA 80 °C, 6 h. Bambu 75 to 85 °C, 8 to 12 h. Overture 95 °C, 7 h.", tip: "Use desiccant while printing."),
        F(id: "PA-CF", factory: 75, kit: 85, hours: 10, rh: "20 %", makers: "Polymaker 100 °C, 8 h. Bambu 75 to 85 °C, 8 to 12 h. Prusa PA11-CF 90 °C, 6 h.", tip: "Check that your spool can take 85 °C. Use desiccant while printing."),
    ]
    static let anneal = [("PLA, PLA+", "55 °C", "6 h"), ("PLA made for annealing", "90 °C", "1 h"), ("ABS", "85 °C", "4 h"), ("ASA", "90 °C", "4 h"), ("PC", "90 °C", "2 h"), ("Nylon (PA6, PA12)", "90 °C", "8 h"), ("PA-CF, PA-GF", "100 °C", "8 h"), ("PAHT-CF, PPA-CF", "100 °C", "10 h"), ("PET-CF, PET-GF", "80, then 100 °C", "1 h, then 14 h")]
    @State private var pick: String? = "PLA"
    var body: some View {
        PageScroll(title: "Filament temperatures", sub: "The presets Faux Pi puts on your dryer. If your spool's label says something different, follow the label.") {
            Card {
                Grid(alignment: .leading, horizontalSpacing: 26, verticalSpacing: 0) {
                    GridRow { Text("Filament"); Text("Dry at"); Text("For"); Text("Keep below"); Text("Factory preset") }.font(.callout.bold()).foregroundStyle(.secondary).padding(.bottom, 8)
                    ForEach(Self.all) { f in Divider(); GridRow {
                        Button(f.id) { pick = pick == f.id ? nil : f.id }.buttonStyle(.link).font(.body.weight(.semibold)).accessibilityHint("Shows what each maker recommends")
                        Text("\(f.kit) °C").bold(); Text("\(f.hours) h"); Text("\(f.rh) RH"); Text("\(f.factory) °C").foregroundStyle(f.factory == f.kit ? .secondary : .primary)
                    }.monospacedDigit().padding(.vertical, 8)
                    if pick == f.id { GridRow { VStack(alignment: .leading, spacing: 4) { Text(f.makers); if !f.tip.isEmpty { Text(f.tip).bold() } }.foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true).padding(.bottom, 10).gridCellColumns(5) } } }
                }
                Text("Click a filament to see what each maker recommends.").font(.callout).foregroundStyle(.secondary)
            }
            Card {
                Text("Protect the spool").font(.title3.weight(.semibold))
                Bullets(items: ["Clear plastic spools are often polystyrene, which softens around 90 to 100 °C.", "Many plastic and cardboard spools soften above about 80 °C. For hotter runs, use a spool rated for it.", "The air right off the heater is hotter than the setting. About 102 °C was measured at a 90 °C setting.", "Check the spool after the first hour of a hot or long run.", "Longer isn't always better. Several makers warn against over-drying."])
            }
            Card {
                Text("Annealing printed parts").font(.title3.weight(.semibold))
                Text("A slow heat-up, hold and cool-down for finished prints, never for spools. It has had one 45 °C run on a real dryer, so try a part you can afford to lose. Hold UP and DOWN for 2 seconds, press UP to AnnEAL, then SET twice.")
                Grid(alignment: .leading, horizontalSpacing: 30, verticalSpacing: 7) { GridRow { Text("Material"); Text("Hold at"); Text("For") }.font(.callout.bold()).foregroundStyle(.secondary); ForEach(Self.anneal, id: \.0) { a in GridRow { Text(a.0); Text(a.1).bold(); Text(a.2) } } }
                Text("With a lower limit on your dryer, it holds at that limit instead. Parts shrink, mostly in height.").foregroundStyle(.secondary)
            }
            Button("Open the full preset sheet, with sources") { NSWorkspace.shared.open(Place.doc("FILAMENT PRESETS.pdf")) }
        }
    }
}
