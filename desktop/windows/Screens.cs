// The seven pages. Same steps, checks and words as the Mac app (app/*.swift). The facts for Filament and Help are in content.json.
using System.Text.Json.Nodes;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Media.Imaging;
using Microsoft.Web.WebView2.Core;

namespace FauxPi;

static class Facts { public static readonly JsonNode All = JsonNode.Parse(typeof(Facts).Assembly.GetManifestResourceStream("content.json")); }

class FlashScreen : Screen {
    readonly Dictionary<string, Expander> steps = [];
    public FlashScreen(Model m, Action<string> go) : base(m, go) {
        var check = Ui.Button(null, "Check", CheckVolts, true, "check volts");
        var wrong = Ui.Note("", InfoBarSeverity.Error);
        Live(wrong, x => {
            var v = Model.Number(m.Volts); x.IsOpen = v != null && m.Results.ContainsKey("measure") && !m.VoltsOK; if (!x.IsOpen) return;
            x.Severity = v > 3.6 ? InfoBarSeverity.Error : InfoBarSeverity.Warning;
            x.Message = v > 3.6 ? "Don't connect this ST-Link. That voltage would destroy the dryer's chip. Check that red isn't on a 5V pin. If it really reads this high, use a different ST-Link."
                : "Too low. A good one reads 3.0 to 3.6 V. Check the probes, the meter's setting, and that the ST-Link is plugged in.";
        });
        var volts = Box("volts", "Measured volts", () => m.Volts, t => { m.Volts = t; m.VoltsOK = false; m.Results.Remove("measure"); }, "3.3");
        volts.KeyDown += (_, e) => { if (e.Key == Windows.System.VirtualKey.Enter && check.IsEnabled) Ui.Do(volts, CheckVolts); };
        Step("measure", () => m.VoltsOK, () => "Measure the ST-Link",
            Live(Ui.Text(""), t => t.Text = "Plug only the ST-Link into the PC. Set a multimeter to DC volts, put black on GND and red on 3.3V, and enter what it reads."),
            Ui.Row(volts, Ui.Text("volts"), On(() => Model.Number(m.Volts) != null && !m.Busy, check)), wrong);
        Step("wire", () => m.Tested, () => "Open the dryer and wire it", Ui.Text("The 3D guide shows every part, from the rubber feet to the last wire. Unplug the dryer from the wall first."), Ui.Button(null, "Open the 3D guide", () => Go("3D guide")));
        Step("test", () => m.Tested, () => "Test the connection", Ui.Text("This only looks. It changes nothing on the dryer."),
            Live(Ui.Note("Windows sees the ST-Link, but it has no working driver for it yet.", InfoBarSeverity.Informational, new Border { Padding = new Thickness(0, 4, 0, 14), Child = Ui.Button(null, "Set up the USB driver", Driver, false, "driver early") }), x => x.IsOpen = m.Stick == "driver" && m.Results.GetValueOrDefault("test")?.Code != "no_probe"),
            Connect(() => "Test connection", "test", () => [], on: () => m.VoltsOK, after: r => { if (r.Ok) { m.Tested = true; OpenStep("backup"); } }), If(() => !m.VoltsOK, Ui.Soft("Enter the measured voltage first.")), Status("test"));
        Step("backup", () => m.BackedUp, () => "Back up your dryer", Ui.Text("Saves your factory firmware on this PC and checks it's a version Faux Pi knows. You can go back to it any time."),
            Box("label", "Name for this dryer", () => m.Label, t => { m.Label = t; m.Keep(); }, "Name for this dryer (optional)", 320).Left(),
            Connect(() => "Back up and check", "backup", () => new() { ["label"] = m.Label }, on: () => m.VoltsOK, after: r => { m.BackedUp = r.Ok; if (r.Ok) OpenStep("flash"); }), If(() => !m.VoltsOK, Ui.Soft("Enter the measured voltage first.")), Status("backup"));
        Step("flash", () => m.Results.GetValueOrDefault("flash")?.Ok == true, () => "Choose the limit and flash", Limit("limit"),
            Live(Ui.Soft(""), t => t.Text = m.Max == 90 ? "The normal choice. It covers every drying preset." : "Tested mainly on the developer's own dryer. Stay nearby for the first runs, with a thermocouple in the chamber. Some heaters can't hold this much."),
            Live(Ui.Note("Many clear plastic spools soften between 90 and 100 \u00B0C. The air right at the heater is hotter than the setting."), x => x.IsOpen = m.Max > 90),
            Connect(() => $"Flash {m.Max} \u00B0C", "flash", () => new() { ["max"] = m.Max }, () => $"Replace the dryer's firmware with the {m.Max} \u00B0C version?", () => m.VoltsOK && m.BackedUp && m.Levels.Count > 0, r => { if (r.Ok) OpenStep("close", false); }),
            If(() => !m.BackedUp, Ui.Soft("Back up this dryer first.")), Status("flash"), Choice(r => { if (r.Ok) OpenStep("close", false); }));
        Step("close", () => false, () => "Close it up and calibrate", Closing("Unplug the ST-Link from the PC, then take off the wires and the pin strip."),
            Ui.Text("Until you calibrate, the display can be a few degrees off."), Ui.Button(null, "Show me how to calibrate", () => Go("Calibrate")));

        Page("Flash your dryer", "Raises the limit on a Creality Space Pi X4 Lite (model DB-06) from 75 \u00B0C to as high as 100 \u00B0C. Your own firmware is backed up first.", Status("info"),
            list, Ui.Soft("Flashing voids the dryer's warranty. This is a beta."));
        foreach (var e in steps.Values) list.Children.Add(e); OpenStep("measure");
    }
    readonly StackPanel list = Ui.Stack(6);
    static StackPanel Closing(string first) => Ui.List([first, "Nothing loose may stay on the board: no pins, wire or solder.", "Close the case, put in the 4 screws, and press the feet back on.", "Plug the dryer into the wall."], true);
    void Step(string id, Func<bool> done, Func<string> title, params UIElement[] c) {
        var n = Ui.Text(""); n.HorizontalAlignment = HorizontalAlignment.Center; n.VerticalAlignment = VerticalAlignment.Center; var tick = new FontIcon { Glyph = "\uE73E", Style = (Style)Application.Current.Resources["OnDone"] };
        var badge = new Border(); var t = Ui.Text("", "BodyStrongTextBlockStyle"); var head = Ui.Row(badge, t); head.Spacing = 14; head.Padding = new Thickness(0, 14, 0, 14);
        var body = Ui.Stack(12, c); body.Margin = new Thickness(40, 0, 0, 4);
        var e = new Expander { Header = head, Content = body, HorizontalAlignment = HorizontalAlignment.Stretch, HorizontalContentAlignment = HorizontalAlignment.Stretch }; steps[id] = Ui.Id(e, "step " + id);
        Live(e, x => {
            var number = list.Children.IndexOf(x) + 1; var ok = done(); badge.Style = (Style)Application.Current.Resources[ok ? "NumberDone" : "Number"]; badge.Child = ok ? tick : n; n.Text = number.ToString(); t.Text = title();
            Microsoft.UI.Xaml.Automation.AutomationProperties.SetName(x, $"Step {number}: {title()}{(ok ? ", done" : "")}");
        });
    }
    void OpenStep(string id, bool only = true) { foreach (var (k, e) in steps) if (k == id) e.IsExpanded = true; else if (only) e.IsExpanded = false; }
    async Task CheckVolts() {
        var v = Model.Number(m.Volts); if (v == null || m.Busy) return;
        m.VoltsOK = v is >= 3 and <= 3.6; var r = await m.Start("measure", new() { ["volts"] = m.Volts.Trim().Replace(',', '.') }); m.VoltsOK &= r.Ok; if (m.VoltsOK) OpenStep("wire"); m.Tell();
    }
    public override void Shown() => Ui.Do(Root, m.Look);
}

/// The 3D model is the one screen shared with the Mac app (web/), so the wiring instructions can't drift apart. It is drawn in an embedded view.
class GuideScreen : Screen {
    const string Host = "fauxpi.example"; readonly WebView2 web = new();
    public GuideScreen(Model m, Action<string> go) : base(m, go) {
        var missing = new Border { Padding = new Thickness(32), Visibility = Visibility.Collapsed }; Root = new Grid { Children = { web, missing } }; Ui.Id(web, "guide", "Open and wire the dryer");
        Ui.Do(Root, async () => {
            try { await web.EnsureCoreWebView2Async(await CoreWebView2Environment.CreateWithOptionsAsync(null, Path.Combine(Place.Support, "Window"), new CoreWebView2EnvironmentOptions())); }
            catch (Exception e) {
                var get = Ui.Link("Get it from Microsoft", "https://developer.microsoft.com/microsoft-edge/webview2/consumer/"); get.Margin = new Thickness(0, 0, 0, 12);
                var n = Ui.Note("The 3D guide needs Microsoft Edge WebView2, a free part of Windows that is missing or damaged on this PC. Everything else in the app still works. (" + e.Message.Trim() + ")", InfoBarSeverity.Error, get); n.Title = "The 3D guide can't start";
                n.VerticalAlignment = VerticalAlignment.Top; missing.Child = n; missing.Visibility = Visibility.Visible; web.Visibility = Visibility.Collapsed; return;
            }
            var c = web.CoreWebView2; var s = c.Settings; s.AreDefaultContextMenusEnabled = s.IsStatusBarEnabled = s.IsGeneralAutofillEnabled = s.IsPasswordAutosaveEnabled = s.AreHostObjectsAllowed = false;
#if !SIMULATOR
            s.AreDevToolsEnabled = false;
#endif
            bool ours(string u) => u.StartsWith("https://" + Host + "/", StringComparison.OrdinalIgnoreCase);
            c.SetVirtualHostNameToFolderMapping(Host, Path.Combine(Place.Res, "web"), CoreWebView2HostResourceAccessKind.Deny);
            c.NavigationStarting += (_, e) => { if (!ours(e.Uri)) e.Cancel = true; }; c.NewWindowRequested += (_, e) => e.Handled = true; c.PermissionRequested += (_, e) => e.State = CoreWebView2PermissionState.Deny;
            c.WebMessageReceived += (_, e) => {
                if (!ours(e.Source) || JsonNode.Parse(e.WebMessageAsJson)?["guide"] is not JsonObject g) return;
                if (g["done"] != null) Go("Flash");
            };
            c.Navigate($"https://{Host}/index.html");
        });
    }
}

class DryersScreen : Screen {
    public DryersScreen(Model m, Action<string> go) : base(m, go) {
        var boards = Ui.Stack(12); List<Board> have = null;
        Live(boards, s => {
            if (have != null && have.SequenceEqual(m.Boards)) return; have = m.Boards; s.Children.Clear();
            if (have.Count == 0) s.Children.Add(Ui.Card(Ui.Head("No dryers yet"), Ui.Soft("Back up a dryer on the Flash page and it shows up here.")));
            foreach (var b in have) {
                var g = new Grid { ColumnDefinitions = { new(), new() { Width = GridLength.Auto } } }; var open = Ui.Button(Root, "Open folder", () => Model.Open(Place.Mine(b.Path))); Grid.SetColumn(open, 1); open.VerticalAlignment = VerticalAlignment.Top;
                g.Children.Add(Ui.Stack(2, Ui.Head(b.Title), Ui.Text(b.Id + (b.Current && have.Count > 1 ? "   Last used" : ""), "Small"))); g.Children.Add(open);
                s.Children.Add(Ui.Card(g, Ui.Note(b.Backup ? "Factory backup saved" : "No usable factory backup", b.Backup ? InfoBarSeverity.Success : InfoBarSeverity.Warning)));
            }
        });
        var restore = Status("restore"); var report = Status("report");
        Page("My dryers", "Every dryer you've backed up on this PC.", boards,
            If(() => m.Boards.Count > 0, Ui.Note("Keep a copy of the backups somewhere safe, but never post the .bin files. They contain Creality's firmware.", InfoBarSeverity.Informational)),
            Ui.Card(Ui.Head("Go back to factory"), Ui.Text("Puts the connected dryer's own factory backup back on it. The app reads the chip's ID first and only uses that dryer's backup. The limit goes back to 75 \u00B0C."),
                Connect(() => "Restore factory firmware", "restore", () => [], () => "Put the factory firmware back?", () => m.VoltsOK && m.Boards.Any(b => b.Backup), main: false), If(() => !m.VoltsOK, Ui.Soft("Open and wire the dryer, and enter the measured voltage on the Flash page first.")), restore),
            Ui.Card(Ui.Head("Test report"), Ui.Text("Makes a text file about your last-used dryer for the developer. It contains no firmware and no personal paths. Fill in what you saw before you post it."),
                Ui.Row(On(() => !m.Busy, Ui.Button(null, "Make a report", async () => { var r = await m.Start("report"); if (r.Ok && r.Path != null) Model.Reveal(r.Path); })), Ui.Link("Post it on GitHub", "https://github.com/OzarkVigilanceCommittee/Faux-Pi/issues/new/choose")), report));
    }
}

class CalibrateScreen : Screen {
    class Reading { public string Side = "L", Display = "", Probe = ""; }
    readonly List<Reading> rows = new[] { "L", "R" }.SelectMany(s => new[] { "40", "55", "70", "85" }.Select(d => new Reading { Side = s, Display = d })).ToList(); readonly StackPanel table = Ui.Stack(6); int made; string dryer;
    /// A calibration belongs to one dryer: the one picked here, else the last one used.
    Board Mine => m.Boards.FirstOrDefault(b => b.Id == dryer) ?? m.Boards.FirstOrDefault(b => b.Current);
    public CalibrateScreen(Model m, Action<string> go) : base(m, go) {
        foreach (var r in rows) Add(r);
        var which = new ComboBox { Header = "Dryer", MinWidth = 240 }.Left(); Ui.Id(which, "dryer", "Dryer"); List<Board> have = null;
        which.SelectionChanged += (_, _) => { if (Refreshing || which.SelectedIndex < 0) return; dryer = m.Boards[which.SelectedIndex].Id; m.Results.Remove("calibrate"); m.Tell(); };
        Live(which, x => { if (have == null || !have.SequenceEqual(m.Boards)) { have = m.Boards; x.ItemsSource = have.Select(b => b.Title).ToList(); } x.SelectedIndex = m.Boards.FindIndex(b => b.Id == Mine?.Id); x.IsEnabled = !m.Busy; x.Visibility = m.Boards.Count > 1 ? Visibility.Visible : Visibility.Collapsed; });
        FrameworkElement photo(string f, string t) => Ui.Stack(6, new Border { CornerRadius = new CornerRadius(6), Height = 220, Child = Ui.Id(new Image { Source = new BitmapImage(new Uri(Path.Combine(Place.Res, "photos", f))), Stretch = Microsoft.UI.Xaml.Media.Stretch.UniformToFill, VerticalAlignment = VerticalAlignment.Center }, f, t) }, Ui.Soft(t));
        var photos = new Grid { ColumnSpacing = 14, ColumnDefinitions = { new(), new() } }; photos.Children.Add(photo("11-probe-feed-hole.jpg", "In through the filament hole")); var second = photo("12-probe-at-spool.jpg", "Tip at the spool, in open air"); Grid.SetColumn(second, 1); photos.Children.Add(second);
        Page("Calibrate", "Makes the display match the real air temperature. You need a thermometer with a thin probe.",
            Ui.Card(Ui.Head("Where the probe goes"), Ui.Text("Feed it through a filament hole. The tip belongs in open air where the filament sits: above the hub, halfway to the spool's outer edge, touching nothing. Keep the lid closed."), photos),
            Ui.Card(Ui.Head("On the dryer (easiest)"), Ui.List(["Set a temperature and wait until the probe is steady, about 12 to 20 minutes.", "Hold UP and DOWN together for 2 seconds, until CAL blinks.", "Press SET twice within 5 seconds. The screen shows CAL L or CAL r.", "Press UP or DOWN until the display matches your probe.", "Press SET to save.", "Repeat at other temperatures, for example 45, 60, 75 and 90 \u00B0C, then do the other chamber."], true), Ui.Soft("Each chamber holds 12 points. They stay through power cuts, and through a new flash with the same starting values.")),
            Ui.Card(Ui.Head("From readings"), Ui.Text("Note the display and your probe at several temperatures, then enter them here. You need at least 3 per chamber, spread over 20 \u00B0C or more. Take them with no saved points on the dryer."), which,
                If(() => m.Boards.Count == 0, Ui.Soft("Back up your dryer on the Flash page first. A calibration belongs to one dryer.")),
                Line(Ui.Soft("Chamber"), Ui.Soft("Display \u00B0C"), Ui.Soft("Probe \u00B0C"), null), table,
                Ui.Row(Ui.Button(null, "Add a reading", () => { var r = new Reading(); rows.Add(r); Add(r); Refresh(); }), On(() => !m.Busy && Mine != null && Points().Count >= 3, Ui.Button(null, "Save calibration", () => m.Start("calibrate", new() { ["points"] = Points(), ["board"] = Mine?.Id }), true)),
                    If(() => Mine?.Own == true, On(() => !m.Busy, Ui.Button(null, "Back to the kit's values", async () => { m.Results.Remove("calibrate"); var r = await m.Start("calibration_reset", new() { ["board"] = Mine?.Id }); if (r.Ok) m.Results.Remove("calibration_reset"); m.Tell(); })))),
                Live(Ui.Note("Your own values are in use for this dryer's next flash.", InfoBarSeverity.Success), x => x.IsOpen = Mine?.Own == true), Status("calibrate", "calibration_reset"),
                Live(Ui.Soft(""), t => { t.Text = m.Results.GetValueOrDefault("calibrate") is { Ok: true } r ? string.Join("\n", Model.Fits(r).Select(f => $"{(f.Side == "left" ? "Left" : "Right")}: {f.Points} readings, largest leftover error {f.Worst:0.0} \u00B0C")) : ""; t.Visibility = t.Text == "" ? Visibility.Collapsed : Visibility.Visible; })));
    }
    static Grid Line(params UIElement[] c) {
        var g = new Grid { ColumnSpacing = 10, ColumnDefinitions = { new() { Width = new GridLength(120) }, new() { Width = new GridLength(100) }, new() { Width = new GridLength(100) }, new() { Width = GridLength.Auto } } };
        for (var i = 0; i < c.Length; i++) if (c[i] != null) { Grid.SetColumn((FrameworkElement)c[i], i); g.Children.Add(c[i]); } return g;
    }
    void Add(Reading r) {
        var side = new ComboBox { ItemsSource = new[] { "Left", "Right" }, SelectedIndex = r.Side == "L" ? 0 : 1, Width = 120 }; Ui.Id(side, "side " + made, "Chamber"); side.SelectionChanged += (_, _) => { r.Side = side.SelectedIndex == 1 ? "R" : "L"; Refresh(); };
        Grid line = null; var remove = new Button { Content = new FontIcon { Glyph = "\uE711", FontSize = 12 } }; Ui.Id(remove, "remove " + made, "Remove reading"); ToolTipService.SetToolTip(remove, "Remove reading"); remove.Click += (_, _) => { rows.Remove(r); table.Children.Remove(line); Refresh(); };
        line = Line(side, Box("display " + made, "Display", () => r.Display, t => r.Display = t, "", 100), Box("probe " + made, "Probe", () => r.Probe, t => r.Probe = t, "", 100), remove); made++; table.Children.Add(line);
    }
    JsonArray Points() => new(rows.Select(r => (r.Side, D: Model.Number(r.Display), P: Model.Number(r.Probe))).Where(r => r.D != null && r.P != null).Select(r => (JsonNode)new JsonObject { ["chamber"] = r.Side, ["display"] = r.D, ["measured"] = r.P }).ToArray());
}

class CableScreen : Screen {
    Cable Log => m.Log; string command = "";
    public CableScreen(Model m, Action<string> go) : base(m, go) {
        bool ready() => m.CablePort != "" && m.Isolated; bool can() => ready() && !Log.On && !m.Busy && m.Boards.Count > 0;
        var port = new ComboBox { Header = "Adapter", MinWidth = 300, PlaceholderText = "Choose\u2026" }; Ui.Id(port, "port", "Adapter"); List<Port> have = null; port.SelectionChanged += (_, _) => { if (!Refreshing) { m.CablePort = port.SelectedIndex < 0 ? "" : m.Ports[port.SelectedIndex].Device; m.Tell(); } };
        Live(port, x => { if (have == null || !have.SequenceEqual(m.Ports)) { have = m.Ports; x.ItemsSource = have.Select(p => string.IsNullOrEmpty(p.Name) ? p.Device : p.Name).ToList(); } x.SelectedIndex = m.Ports.FindIndex(p => p.Device == m.CablePort); x.IsEnabled = !Log.On && !m.Busy; });
        var iso = new CheckBox { Content = "A USB isolator is in place, and the adapter is set to 3.3 V" }; Ui.Id(iso, "isolated"); iso.Click += (_, _) => { m.Isolated = iso.IsChecked == true; m.Tell(); }; Live(iso, x => x.IsChecked = m.Isolated);
        var text = new TextBox { IsReadOnly = true, AcceptsReturn = true, Height = 260, FontFamily = new Microsoft.UI.Xaml.Media.FontFamily("Cascadia Mono, Consolas"), FontSize = 12, TextWrapping = TextWrapping.Wrap }; Ui.Id(text, "live log", "Live log"); ScrollViewer.SetVerticalScrollBarVisibility(text, ScrollBarVisibility.Auto);
        Live(text, x => { var t = Log.Text.Replace("\n", "\r"); x.Visibility = t == "" ? Visibility.Collapsed : Visibility.Visible; if (x.Text != t) { x.Text = t; x.Select(t.Length, 0); } });
        var typed = Box("command", "Command", () => command, t => command = t, "Type a note, or /help for commands", 380).Left(); If(() => Log.On, typed);
        typed.KeyDown += (_, e) => {
            if (e.Key != Windows.System.VirtualKey.Enter) return; var t = command.Trim(); if (t == "") return; command = "";
            Ui.Do(typed, () => { Log.Send(t); return Task.CompletedTask; });
            m.Tell();
        };
        async Task write(string job, string calibration = null) {
            var undo = job == "j26undo";
            if (!await Ui.Ask(Root, undo ? "Put the previous version back?" : $"Update to the {m.Max} \u00B0C version?", ["Leave the dryer plugged in and the cable connected until it finishes. Don't let the PC go to sleep, and keep a laptop's lid open."], null, undo ? "Put it back" : "Update")) return;
            m.Results.Remove("j26update"); m.Results.Remove("j26undo"); await m.Start(job, new() { ["confirm_write"] = true, ["port"] = m.CablePort, ["max"] = m.Max, ["calibration"] = calibration });
        }
        Page("J26 cable", "Optional. A USB serial adapter on J26 shows a live log and updates the dryer without opening it again.",
            Ui.Note("The dryer has wall power while you use this cable, and its board may not be isolated from the wall. Always put a USB isolator between the PC and the adapter. Unplug this cable before you use the ST-Link.", InfoBarSeverity.Error),
            Ui.Card(Ui.Head("Connect"), Ui.List(["Unplug the dryer. Set the adapter to 3.3 V.", "J26 GND to GND, J26 TX to the adapter's RXD, J26 RX to the adapter's TXD. Leave the adapter's VCC empty.", "Close the case, then plug the dryer in."], true), port.Left(), On(() => !m.Busy, Ui.Button(null, "Look again", m.FindPorts)),
                If(() => m.Ports.Count == 0, Ui.Soft("No USB serial adapter found. If it's plugged in, it may need its maker's driver (CH340, CP210x or FTDI).")), iso),
            Ui.Card(Ui.Head("Live log"), Ui.Row(If(() => !Log.On, On(() => ready() && !m.Busy, Ui.Button(null, "Start", () => Log.Start(m.CablePort), true, "start log"))), If(() => Log.On, Ui.Button(null, "Stop", Log.Stop, false, "stop log")), If(() => Log.Panel, Ui.Link("Open the dryer's buttons", "http://127.0.0.1:8768")),
                Ui.Button(null, "Open log folder", () => { var p = Path.Combine(Place.Home, "J26 Logs"); Directory.CreateDirectory(p); Model.Open(p); })), text, typed),
            Ui.Card(Ui.Head("Update over the cable"), Ui.Text("Works if this dryer was flashed with Faux Pi V8.14(b) or later and backed up on this PC. Turn both chambers off first."), Limit("limit j26").Left(), Ui.Row(On(can, Ui.Button(null, "Update", () => write("j26update"), true)), On(can, Ui.Button(null, "Undo the last update", () => write("j26undo")))),
                If(() => Log.On, Ui.Soft("Stop the live log first. Only one of them can use the cable.")), Status("j26update", "j26undo"),
                If(() => m.Results.GetValueOrDefault("j26update") is { Code: "other_values" }, On(can, Ui.Button(null, "Keep the dryer's calibration", () => write("j26update", "dryer"), true, "keep calibration j26")))));
    }
    public override void Shown() => Ui.Do(Root, m.FindPorts);
}

class FilamentScreen : Screen {
    static Grid Line(double[] widths, bool head, params string[] t) {
        var g = new Grid { ColumnSpacing = 8 }; foreach (var w in widths) g.ColumnDefinitions.Add(new() { Width = new GridLength(w, GridUnitType.Star) });
        for (var i = 0; i < t.Length; i++) { var x = head ? Ui.Text(t[i], "Small") : i < 2 ? Ui.Text(t[i], "BodyStrongTextBlockStyle") : Ui.Text(t[i]); Grid.SetColumn(x, i); g.Children.Add(x); } return g;
    }
    public FilamentScreen(Model m, Action<string> go) : base(m, go) {
        double[] five = [1.4, 1, 1, 1.2, 1.2], three = [2.4, 1, 1.4];
        var head = Line(five, true, "Filament", "Dry at", "For", "Keep below", "Factory preset"); head.Margin = new Thickness(17, 0, 65, 0); var list = Ui.Stack(4, head);
        foreach (var f in Facts.All["filaments"].AsArray()) {
            var body = Ui.Stack(6, Ui.Text((string)f["makers"])); if ((string)f["tip"] != "") body.Children.Add(Ui.Text((string)f["tip"], "BodyStrongTextBlockStyle"));
            var e = new Expander { Header = Line(five, false, (string)f["id"], $"{f["kit"]} \u00B0C", $"{f["hours"]} h", $"{f["rh"]} RH", $"{f["factory"]} \u00B0C"), Content = body, HorizontalAlignment = HorizontalAlignment.Stretch, HorizontalContentAlignment = HorizontalAlignment.Stretch }; list.Children.Add(Ui.Id(e, "filament " + f["id"], $"{f["id"]}, dry at {f["kit"]} degrees for {f["hours"]} hours"));
        }
        list.Children.Add(Ui.Soft("Open a filament to see what each maker recommends."));
        var anneal = Ui.Stack(8, Line(three, true, "Material", "Hold at", "For")); foreach (var a in Facts.All["anneal"].AsArray()) anneal.Children.Add(Line(three, false, (string)a["name"], (string)a["hold"], (string)a["time"]));
        Page("Filament temperatures", "The presets Faux Pi puts on your dryer. If your spool's label says something different, follow the label.", list,
            Ui.Card(Ui.Head("Protect the spool"), Ui.List(["Clear plastic spools are often polystyrene, which softens around 90 to 100 \u00B0C.", "Many plastic and cardboard spools soften above about 80 \u00B0C. For hotter runs, use a spool rated for it.", "The air right off the heater is hotter than the setting. About 102 \u00B0C was measured at a 90 \u00B0C setting.", "Check the spool after the first hour of a hot or long run.", "Longer isn't always better. Several makers warn against over-drying."])),
            Ui.Card(Ui.Head("Annealing printed parts"), Ui.Text("A slow heat-up, hold and cool-down for finished prints, never for spools. It has had one 45 \u00B0C run on a real dryer, so try a part you can afford to lose. Hold UP and DOWN for 2 seconds, press UP to AnnEAL, then SET twice."), anneal, Ui.Soft("With a lower limit on your dryer, it holds at that limit instead. Parts shrink, mostly in height.")),
            Ui.Button(null, "Open the full preset sheet, with sources", () => Model.Open(Path.Combine(Place.Res, "docs", "FILAMENT PRESETS.pdf"))));
    }
}

class HelpScreen : Screen {
    public HelpScreen(Model m, Action<string> go) : base(m, go) {
        var find = new AutoSuggestBox { PlaceholderText = "Search help", QueryIcon = new SymbolIcon(Symbol.Find), Width = 320 }.Left(); Ui.Id(find, "find", "Search help");
        var credit = Ui.Card(Ui.Head("Faux Pi is OzarkVigilanceCommittee's work"), Ui.Text("This app is a Windows fork of it, made with permission. The firmware changes, flashing tools, safety checks, guides and photos are theirs. The fork adds the app window, the 3D wiring guide and the plain-English messages. They haven't checked this fork, so please don't send them its bugs."),
            Ui.Soft("Faux Pi was inspired by Alexey Verhogladov's original 90 \u00B0C mod. Not affiliated with or endorsed by Creality."), Ui.Row(Ui.Link("Faux Pi on GitHub", "https://github.com/OzarkVigilanceCommittee/Faux-Pi"), Ui.Link("The original 90 \u00B0C mod", "https://github.com/verhogladov/creality-dryer-flasher"), Ui.Button(null, "Licenses", () => Model.Open(Path.Combine(Place.Res, "licenses")))));
        var answers = Ui.Stack(4); var all = new List<(UIElement Head, List<(Expander E, string T)> Items)>();
        foreach (var g in Facts.All["faq"].AsArray()) {
            var h = Ui.Head((string)g["group"]); h.Margin = new Thickness(0, 12, 0, 4); answers.Children.Add(h); var items = new List<(Expander, string)>(); all.Add((h, items));
            foreach (var q in g["items"].AsArray()) { var e = new Expander { Header = Ui.Text((string)q["q"]), Content = Ui.Text((string)q["a"]), HorizontalAlignment = HorizontalAlignment.Stretch, HorizontalContentAlignment = HorizontalAlignment.Stretch }; Ui.Id(e, "q " + q["q"], (string)q["q"]); answers.Children.Add(e); items.Add((e, $"{q["q"]} {q["a"]}".ToLowerInvariant())); }
        }
        var none = Ui.Soft(""); none.Visibility = Visibility.Collapsed;
        find.TextChanged += (_, _) => {
            var q = find.Text.Trim().ToLowerInvariant(); var any = false; credit.Visibility = q == "" ? Visibility.Visible : Visibility.Collapsed;
            foreach (var (h, items) in all) { var hit = false; foreach (var (e, t) in items) { var on = t.Contains(q); hit |= on; e.Visibility = on ? Visibility.Visible : Visibility.Collapsed; e.IsExpanded = q != "" && on; } h.Visibility = hit ? Visibility.Visible : Visibility.Collapsed; any |= hit; }
            none.Visibility = any ? Visibility.Collapsed : Visibility.Visible; none.Text = $"Nothing found for \u201C{find.Text.Trim()}\u201D.";
        };
        var docs = new Grid { ColumnSpacing = 16, ColumnDefinitions = { new(), new(), new() } }; var n = 0;
        foreach (var d in Facts.All["docs"].AsArray()) { var b = new HyperlinkButton { Content = (string)d["title"], Padding = new Thickness(0, 4, 0, 4) }; var file = (string)d["file"]; b.Click += (_, _) => Ui.Do(b, () => { Model.Open(Path.Combine(Place.Res, "docs", file)); return Task.CompletedTask; }); if (n % 3 == 0) docs.RowDefinitions.Add(new() { Height = GridLength.Auto }); Grid.SetColumn(b, n % 3); Grid.SetRow(b, n / 3); docs.Children.Add(b); n++; }
        Page("Help", null, find, credit, answers, none, Ui.Card(Ui.Head("The developer's documents"), Ui.Soft("They describe the kit's own menu, so step numbers differ from this app."), docs));
    }
}

static class Layout { public static T Left<T>(this T c) where T : FrameworkElement { c.HorizontalAlignment = HorizontalAlignment.Left; return c; } }
