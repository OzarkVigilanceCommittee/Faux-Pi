// Small helpers for building screens from standard Windows controls.
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Automation;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Controls.Primitives;
using Microsoft.UI.Xaml.Media;

namespace FauxPi;

static class Ui {
    static Style Look(string k) => (Style)Application.Current.Resources[k];
    public static T Id<T>(T c, string id, string name = null) where T : DependencyObject { AutomationProperties.SetAutomationId(c, id); if (name != null) AutomationProperties.SetName(c, name); return c; }
    public static TextBlock Text(string t, string style = "BodyTextBlockStyle") => new() { Text = t ?? "", Style = Look(style), TextWrapping = TextWrapping.Wrap };
    public static TextBlock Soft(string t) => Text(t, "Soft");
    public static TextBlock Head(string t) { var x = Text(t, "SubtitleTextBlockStyle"); AutomationProperties.SetHeadingLevel(x, Microsoft.UI.Xaml.Automation.Peers.AutomationHeadingLevel.Level2); return x; }
    public static StackPanel Stack(double gap, params UIElement[] c) { var s = new StackPanel { Spacing = gap }; foreach (var x in c) if (x != null) s.Children.Add(x); return s; }
    public static StackPanel Row(params UIElement[] c) { var s = Stack(8, c); s.Orientation = Orientation.Horizontal; foreach (var x in c.OfType<FrameworkElement>()) x.VerticalAlignment = VerticalAlignment.Center; return s; }
    public static Border Card(params UIElement[] c) => new() { Style = Look("Card"), Child = Stack(10, c) };
    public static HyperlinkButton Link(string t, string url) => new() { Content = t, NavigateUri = new Uri(url), Padding = new Thickness(0, 2, 0, 2) };
    public static StackPanel List(IEnumerable<string> items, bool numbered = false) {
        var s = Stack(4); var n = 0;
        foreach (var t in items) { var g = new Grid { ColumnDefinitions = { new() { Width = new GridLength(24) }, new() } }; g.Children.Add(Text(numbered ? ++n + "." : "\u2022")); var x = Text(t); Grid.SetColumn(x, 1); g.Children.Add(x); s.Children.Add(g); }
        return s;
    }
    public static InfoBar Note(string t, InfoBarSeverity s = InfoBarSeverity.Warning, UIElement more = null) => new() { IsOpen = true, IsClosable = false, Severity = s, Message = t, Content = more };
    public static Button Button(FrameworkElement at, string t, Func<Task> f, bool main = false, string id = null) {
        var b = new Button { Content = t }; if (main) b.Style = Look("AccentButtonStyle"); Id(b, id ?? t); b.Click += (_, _) => Do(at ?? b, f); return b;
    }
    public static Button Button(FrameworkElement at, string t, Action f, bool main = false, string id = null) => Button(at, t, () => { f(); return Task.CompletedTask; }, main, id);
    /// Runs what a control asked for. If it fails, the person is told why.
    public static async void Do(FrameworkElement at, Func<Task> f) {
        try { await f(); } catch (Exception e) { await Ask(at, "That didn't work", [e.Message], null, "OK", null); }
    }
    static bool asking;
    static readonly string[] Typed33 = ["3.3", "3,3", "3v3", "3.3v", "3.3 v"];
    /// box: the kit makes people type 3.3 before every connection, and so does the app. Yes stays off until then. Enter means no.
    public static async Task<bool> Ask(FrameworkElement at, string title, IEnumerable<string> body, IEnumerable<string> items, string yes, string no = "Cancel", bool numbered = false, TextBox box = null) {
        if (asking || at.XamlRoot == null) return false;
        asking = true;
        try {
            var c = Stack(10, body.Select(t => (UIElement)Text(t)).ToArray()); if (items != null) c.Children.Add(List(items, numbered));
            if (box != null) {
                c.Children.Add(Note($"New or different ST-Link? Choose {no} and measure that one first. Each one can put out a different voltage."));
                c.Children.Add(Text("Type 3.3 when red is on 3.3V and nothing is on 5V:")); box.Width = 90; box.HorizontalAlignment = HorizontalAlignment.Left; Id(box, "typed33", "Type 3.3"); c.Children.Add(box);
            }
            var d = new ContentDialog { XamlRoot = at.XamlRoot, Title = title, Content = new ScrollViewer { Content = c }, DefaultButton = no == null ? ContentDialogButton.Primary : ContentDialogButton.Close };
            d.PrimaryButtonText = yes; if (no != null) d.CloseButtonText = no;
            if (box != null) { d.IsPrimaryButtonEnabled = false; box.TextChanged += (_, _) => d.IsPrimaryButtonEnabled = Typed33.Contains(box.Text.Trim().ToLowerInvariant()); }
            return await d.ShowAsync() == ContentDialogResult.Primary;
        } finally { asking = false; }
    }
}

/// A page. Its controls are made once; Refresh() brings what they show up to date.
abstract class Screen(Model model, Action<string> go) {
    protected readonly Model m = model; protected readonly Action<string> Go = go; readonly List<Action> live = []; bool refreshing;
    public FrameworkElement Root { get; protected set; }
    public virtual void Shown() { }
    protected T Live<T>(T c, Action<T> f) { live.Add(() => f(c)); return c; }
    protected T If<T>(Func<bool> show, T c) where T : UIElement => Live(c, x => x.Visibility = show() ? Visibility.Visible : Visibility.Collapsed);
    protected T On<T>(Func<bool> on, T c) where T : Control => Live(c, x => x.IsEnabled = on());
    protected bool Refreshing => refreshing;
    public void Refresh() { if (refreshing) return; refreshing = true; try { foreach (var f in live.ToArray()) f(); } finally { refreshing = false; } }
    protected void Page(string title, string sub, params UIElement[] c) {
        var h = Ui.Text(title, "TitleTextBlockStyle"); AutomationProperties.SetHeadingLevel(h, Microsoft.UI.Xaml.Automation.Peers.AutomationHeadingLevel.Level1);
        var s = Ui.Stack(12, [Ui.Stack(4, h, sub == null ? null : Ui.Soft(sub)), .. c]); s.MaxWidth = 860; s.Padding = new Thickness(32, 24, 32, 40);
        Root = new ScrollViewer { Content = s, HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled };
    }
    protected TextBox Box(string id, string name, Func<string> get, Action<string> set, string hint = "", double width = 90) {
        var t = new TextBox { PlaceholderText = hint, Width = width, MaxLength = 60, IsSpellCheckEnabled = false }; Ui.Id(t, id, name);
        t.TextChanged += (_, _) => { if (t.Text == get()) return; set(t.Text); m.Tell(); }; return Live(t, x => { if (x.Text != get()) x.Text = get(); });
    }

    // ---- shared pieces
    /// The kit asks for the 5V check before every step that connects to the dryer. So does the app.
    protected StackPanel Connect(Func<string> text, string job, Func<System.Text.Json.Nodes.JsonObject> pars, Func<string> write = null, Func<bool> on = null, Action<Result> after = null, bool main = true, string id = null) {
        var b = Ui.Button(Root, "", async () => {
            var writes = write != null; var typed = new TextBox { MaxLength = 6, IsSpellCheckEnabled = false };
            if (!await Ui.Ask(Root, writes ? write() : "Before the ST-Link connects", ["Check with your own eyes:"], ["The red wire is on 3.3V and goes to the square VCC hole.", "Nothing is on 5V. 5V destroys the dryer's chip for good.", "The dryer is unplugged from the wall."], writes ? "Write it" : "Connect", "Not yet", box: typed)) return;
            var p = pars(); p["confirm33"] = typed.Text; p["volts"] = m.Volts.Trim(); if (writes) p["confirm_write"] = true;
            var r = await m.Start(job, p); after?.Invoke(r); m.Tell();
        }, main, id ?? "do " + job);
        b.HorizontalAlignment = HorizontalAlignment.Left; Live(b, x => x.Content = text());
        On(() => !m.Busy && !m.Log.On && (on == null || on()), b);
        return Ui.Stack(6, b, If(() => m.Log.On, Ui.Soft("The J26 log is running, so the dryer has wall power. Stop the log, then unplug the dryer and the J26 cable.")));
    }
    /// This dryer's calibration differs from the one about to go on. The person decides, and the same step runs again.
    protected StackPanel Choice(Action<Result> after) {
        bool on(bool other) => !m.Busy && m.Results.GetValueOrDefault("flash") is { Code: "other_values" } && (!other || m.VoltsOK);
        System.Text.Json.Nodes.JsonObject pars(string c) => new() { ["max"] = m.Max, ["calibration"] = c };
        return If(() => on(false), Ui.Row(Connect(() => "Keep the dryer's calibration", "flash", () => pars("dryer"), () => "Flash, and keep the dryer's calibration?", () => m.VoltsOK, after, true, "keep calibration"),
            Connect(() => m.Results.GetValueOrDefault("flash")?.Raw["kits"]?.GetValue<bool>() == true ? "Use the kit's starting values" : "Use this PC's calibration", "flash", () => pars("computer"), () => "Flash, and replace the dryer's calibration?", () => m.VoltsOK, after, false, "replace calibration")));
    }
    /// What a step is doing now, or how it ended.
    protected StackPanel Status(params string[] jobs) {
        var stage = Ui.Text("", "BodyStrongTextBlockStyle"); var bar = new ProgressBar(); var note = Ui.Soft(""); AutomationProperties.SetLiveSetting(stage, Microsoft.UI.Xaml.Automation.Peers.AutomationLiveSetting.Polite);
        var stay = Ui.Note("Don't touch the wires, close the lid, or unplug anything."); var busy = Ui.Stack(10, stage, bar, stay, note); var end = new ContentControl { HorizontalContentAlignment = HorizontalAlignment.Stretch, IsTabStop = false };
        Result shown = null;
        return Live(Ui.Stack(0, busy, end), s => {
            var on = jobs.Contains(m.Job); var r = on ? null : jobs.Select(j => m.Results.GetValueOrDefault(j)).FirstOrDefault(x => x != null);
            busy.Visibility = on ? Visibility.Visible : Visibility.Collapsed; s.Visibility = on || r?.Say != null ? Visibility.Visible : Visibility.Collapsed;
            if (on) { stage.Text = m.Stage; bar.IsIndeterminate = m.Progress == null; bar.Value = m.Progress ?? 0; stay.IsOpen = m.IsWriting; note.Text = m.Note; note.Visibility = m.Note == "" ? Visibility.Collapsed : Visibility.Visible; }
            if (r != shown) { shown = r; end.Content = r?.Say == null ? null : Outcome(r); if (r != null && jobs[0] != "info") end.DispatcherQueue.TryEnqueue(() => end.StartBringIntoView()); }
        });
    }
    UIElement Outcome(Result r) {
        var s = r.Say; var usb = r.Code == "no_probe"; var c = Ui.Stack(8); c.Margin = new Thickness(0, 6, 12, 16);
        if (!string.IsNullOrEmpty(s.Dryer)) { var t = Ui.Text(""); t.Inlines.Add(new Microsoft.UI.Xaml.Documents.Run { Text = "Your dryer: ", FontWeight = Microsoft.UI.Text.FontWeights.SemiBold }); t.Inlines.Add(new Microsoft.UI.Xaml.Documents.Run { Text = s.Dryer }); c.Children.Add(t); }
        if (usb && m.Stick == "driver") c.Children.Add(Ui.Text("Windows sees the ST-Link, but it has no working driver for it yet. Set it up once and try again."));
        if (s.Steps.Length > 0) { c.Children.Add(Ui.Text(r.Ok ? "Next" : "What to do", "BodyStrongTextBlockStyle")); c.Children.Add(Ui.List(s.Steps, s.Steps.Length > 1)); }
        var log = new TextBox { IsReadOnly = true, AcceptsReturn = true, Height = 240, FontFamily = new FontFamily("Cascadia Mono, Consolas"), FontSize = 12, TextWrapping = TextWrapping.Wrap, Visibility = Visibility.Collapsed }; Ui.Id(log, "log", "Technical log"); ScrollViewer.SetVerticalScrollBarVisibility(log, ScrollBarVisibility.Auto);
        var row = Ui.Row(); Button show = null;
        if (usb) row.Children.Add(Ui.Button(Root, "Set up the USB driver", Driver, m.Stick == "driver"));
        show = Ui.Button(Root, "Show technical log", async () => {
            var open = log.Visibility == Visibility.Collapsed;
            if (open && log.Text == "") log.Text = r.Log != null && File.Exists(r.Log) ? await File.ReadAllTextAsync(Place.Mine(r.Log)) : r.Text;
            log.Visibility = open ? Visibility.Visible : Visibility.Collapsed; show.Content = open ? "Hide technical log" : "Show technical log";
        }, false, "show log"); row.Children.Add(show);
        if (r.Log != null) row.Children.Add(Ui.Button(Root, "Save log\u2026", () => Save(r.Log)));
        if (r.Code is "different" or "backup_ok" or "backup_damaged" && r.Path != null) row.Children.Add(Ui.Button(Root, "Open backup folder", () => Model.Open(Place.Mine(r.Path))));
        c.Children.Add(row); c.Children.Add(log);
        var b = Ui.Note(s.What ?? "", s.Tone switch { "good" => InfoBarSeverity.Success, "info" => InfoBarSeverity.Informational, "stop" => InfoBarSeverity.Error, _ => InfoBarSeverity.Warning }, c); b.Title = s.Title;
        return Ui.Id(b, "result", s.Title);
    }
    async Task Save(string from) {
        var p = new Microsoft.Windows.Storage.Pickers.FileSavePicker(Root.XamlRoot.ContentIslandEnvironment.AppWindowId) { SuggestedFileName = "Faux Pi log " + Path.GetFileNameWithoutExtension(from), DefaultFileExtension = ".txt" };
        p.FileTypeChoices.Add("Text file", [".txt"]);
        if (await p.PickSaveFileAsync() is { } f) File.Copy(Place.Mine(from), f.Path, true);
    }
    protected async Task Driver() {
        if (await Ui.Ask(Root, "Set up the USB driver", ["Windows needs a driver before it can use the ST-Link. A free tool called Zadig installs it. It comes with the Faux Pi kit, and you only do this once."],
            ["Leave the ST-Link plugged into the PC.", "Windows asks for permission to run Zadig. Click Yes.", "In Zadig, open Options and click List All Devices.", "In the big list, pick STM32 STLink. Never pick your mouse, keyboard or anything else.", "Check that the box right of the arrow says WinUSB, then click Install Driver or Replace Driver. It can take a few minutes.", "Close Zadig, unplug the ST-Link, plug it back in, and test again."], "Open Zadig", "Not now", true)) Model.Driver();
    }
    protected ComboBox Limit(string id) {
        var c = new ComboBox { Header = "Temperature limit", MinWidth = 240 }; Ui.Id(c, id, "Temperature limit"); List<Level> have = null;
        c.SelectionChanged += (_, _) => { if (!Refreshing && c.SelectedIndex >= 0) { m.Max = m.Levels[c.SelectedIndex].C; m.Tell(); } };
        return Live(c, x => { if (have == null || !have.SequenceEqual(m.Levels)) { have = m.Levels; x.ItemsSource = have.Select(l => $"{l.C} \u00B0C  {l.Name}").ToList(); } x.SelectedIndex = m.Levels.FindIndex(l => l.C == m.Max); x.IsEnabled = !m.Busy && m.Levels.Count > 0; });
    }
}
