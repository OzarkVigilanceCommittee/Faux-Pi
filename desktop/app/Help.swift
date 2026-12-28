import SwiftUI

struct HelpPage: View {
    static let faq: [(String, [(String, String)])] = [
        ("Before you start", [
            ("Which dryer is this for?", "Only the Creality Space Pi X4 Lite. The label says Space Pi X4L, model DB-06. The app checks the firmware and refuses to write to anything it doesn't recognize."),
            ("What do I need?", "An ST-Link V2 (the common blue USB stick works), 4 female-to-female jumper wires, a strip of 5 header pins, a Phillips screwdriver, a hair dryer, and a multimeter. The pin strip needs no soldering. You can also solder four separate wires into the J25 holes instead."),
            ("Can this break my dryer?", "A failed flash can't: the chip can always be written again. Wrong wiring can. 5V on the 3.3V pin destroys the chip for good, which is why the app keeps asking about it."),
            ("Does it void the warranty?", "Yes."),
            ("Which limit should I pick?", "90 °C covers every drying preset. 95 and 100 °C are tested mainly on the developer's dryer. Pick them only if you need them, and stay nearby with a thermocouple for the first runs."),
        ]),
        ("If something goes wrong", [
            ("The Mac can't see the ST-Link", "Unplug it and plug it back in. Use a port on the Mac itself, not a hub or dongle. On a Mac laptop, click Allow if macOS asks about the accessory."),
            ("The ST-Link is there, but the dryer's chip doesn't answer", "Nearly always a wire. Push all four back on, check that DIO and CLK aren't swapped, and check that 3.3V goes to the square hole. RST stays empty."),
            ("The voltage is too low, or the chip answers badly", "Some ST-Link copies can't supply enough power for the board. Use short wires and a port on the Mac itself. Then measure between VCC and GND on the board, with the dryer unplugged from the wall. Below 3.0 V, the ST-Link can't power the board: use a different one."),
            ("Is GND the same as neutral?", "No. GND is the low-voltage ground on J25 and J26. N is wall-power neutral, on the green screw blocks. Nothing you connect ever goes to L or N."),
            ("Some ST-Link copies don't work with some software", "True, and hard to tell apart from a loose wire. If yours has old software on it, ST's free ST-LINK upgrade tool can help. Otherwise try another ST-Link."),
            ("The backup says my dryer isn't supported", "Creality has newer factory firmware on some dryers, seen on a US 120 V unit. Faux Pi doesn't support it yet and won't write to it. Your dryer keeps working as it is. You can send the developer the mismatch report from the backup folder."),
            ("Flashing stopped partway", "Leave the dryer unplugged, push the wires back on, and flash again. The dryer may not start until a flash finishes. Your factory backup is safe on this Mac."),
            ("The screen stays dark while it's wired up", "That's normal. The ST-Link only powers the chip."),
        ]),
        ("Using the dryer afterwards", [
            ("What do E1 to E5 mean?", "A fault in one chamber. L E1 is the left one, r E1 the right one. Only that chamber stops. For E1, E2 and E3, unplug the dryer and find the cause before you use that chamber again. E4 and E5 clear when the sensor reads again."),
            ("What do no FAn, no Air and SEnSor mean?", "The dryer stopped a chamber to be safe. A lid left open can cause no Air. Close it, press a key, and start again. If it comes back with the lid closed, stop using that chamber."),
            ("My dryer won't reach 100 °C", "Some heaters switch themselves off for about a minute at high heat. The dryer learns this and stays just under it. The heater test shows how much yours can hold."),
            ("How do I run the heater test?", "With the chamber empty, cool and the lid closed, hold UP and DOWN for 2 seconds, press DOWN until tESt blinks, then press SET twice. It takes about an hour. Stay home. PASS means it holds your limit. HoLd 94 means 94 °C is the most it holds."),
            ("Can it run without a timer?", "Yes, up to 90 °C. In the time setting, press UP past 48 h. The time shows On and blinks. The chamber heats until you stop it."),
            ("Is the clicking normal?", "Yes, near the heater. A burning smell, a warping case or an error code isn't. Unplug the dryer."),
            ("How do I go back to factory?", "Open and wire the dryer the same way, then use Restore on the My dryers page."),
        ]),
        ("Files and privacy", [
            ("Where are my backups?", "In a folder called Faux Pi in your home folder. Keep a copy somewhere safe."),
            ("What can I share?", "The test report, the saved logs and the mismatch report. Never share .bin files or the mismatch .zip publicly. They contain Creality's firmware."),
            ("Does the app send anything?", "No. It works offline. Links open in your browser only when you click them."),
        ]),
    ]
    static let docs = [("Full guide", "GUIDE.pdf"), ("Known issues", "KNOWN ISSUES.pdf"), ("What this kit changes", "WHAT THIS KIT CHANGES.pdf"), ("On-screen calibration", "ON-SCREEN CALIBRATION.pdf"), ("Calibration with a multimeter", "CALIBRATION - DMM and K-type method.pdf"), ("Heater test", "HEATER TEST.pdf"), ("Always On timer", "ALWAYS ON TIMER.pdf"), ("Annealing mode", "ANNEALING MODE.pdf"), ("J26 guide", "J26 GUIDE.pdf")]
    @State private var find = ""
    private func hits(_ q: [(String, String)]) -> [(String, String)] { find.isEmpty ? q : q.filter { ($0.0 + " " + $0.1).localizedCaseInsensitiveContains(find) } }
    var body: some View {
        PageScroll(title: "Help", sub: "") {
            if find.isEmpty { Card {
                Text("Faux Pi is OzarkVigilanceCommittee's work").font(.title3.weight(.semibold))
                Text("This app is a Mac fork of it, made with permission. The firmware changes, flashing tools, safety checks, guides and photos are theirs. The fork adds the Mac window, the 3D wiring guide and the plain-English messages. They haven't checked this fork, so please don't send them its bugs.").fixedSize(horizontal: false, vertical: true)
                Text("Faux Pi was inspired by Alexey Verhogladov's original 90 °C mod. Not affiliated with or endorsed by Creality.").foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                HStack(spacing: 16) { Link("Faux Pi on GitHub", destination: URL(string: "https://github.com/OzarkVigilanceCommittee/Faux-Pi")!); Link("The original 90 °C mod", destination: URL(string: "https://github.com/verhogladov/creality-dryer-flasher")!); Button("Licenses") { NSWorkspace.shared.open(Place.res.appending(path: "licenses")) } }
            } }
            let found = Self.faq.map { ($0.0, hits($0.1)) }.filter { !$0.1.isEmpty }
            if found.isEmpty { ContentUnavailableView.search(text: find) }
            ForEach(found, id: \.0) { g in Card {
                Text(g.0).font(.title3.weight(.semibold))
                ForEach(g.1, id: \.0) { q in QA(q: q.0, a: q.1, open: !find.isEmpty); if q.0 != g.1.last?.0 { Divider() } }
            } }
            Card {
                Text("The developer's documents").font(.title3.weight(.semibold))
                Text("They describe the Windows and Terminal kit, so step numbers differ from this app.").foregroundStyle(.secondary)
                LazyVGrid(columns: [GridItem(.adaptive(minimum: 230), alignment: .leading)], alignment: .leading, spacing: 9) { ForEach(Self.docs, id: \.1) { d in Button { NSWorkspace.shared.open(Place.doc(d.1)) } label: { Label(d.0, systemImage: "doc.text") }.buttonStyle(.link) } }
            }
        }.searchable(text: $find, prompt: "Search help")
    }
}
private struct QA: View {
    let q: String, a: String, open: Bool; @State private var show = false
    var body: some View { DisclosureGroup(isExpanded: Binding(get: { show || open }, set: { show = $0 })) { Text(a).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true).frame(maxWidth: .infinity, alignment: .leading).padding(.vertical, 6).textSelection(.enabled) } label: { Text(q).font(.body.weight(.medium)).frame(maxWidth: .infinity, alignment: .leading).contentShape(.rect).onTapGesture { withAnimation(.snappy(duration: 0.2)) { show.toggle() } } } }
}
