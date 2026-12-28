using System.Diagnostics;
using System.Runtime.InteropServices;
using Microsoft.UI;
using Microsoft.UI.Windowing;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Media;

namespace FauxPi;

public partial class App : Application {
    [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr h);
    static Mutex one; MainWindow window;
    public App() {
        InitializeComponent();
        // The app still stops on an unexpected error. This only leaves a note about it for the person to send.
        UnhandledException += (_, e) => { try { Directory.CreateDirectory(Place.Support); File.AppendAllText(Path.Combine(Place.Support, "app-errors.txt"), $"{DateTime.Now:s} {e.Exception}\n\n".Replace(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), "~", StringComparison.OrdinalIgnoreCase)); } catch (IOException x) { Trace.WriteLine(x); } };
    }
    protected override void OnLaunched(LaunchActivatedEventArgs args) {
        one = new Mutex(true, @"Local\FauxPiApp", out var first);
        if (!first) {       // two copies must never use the ST-Link at once
            var me = Process.GetCurrentProcess(); var other = Process.GetProcessesByName(me.ProcessName).FirstOrDefault(p => p.Id != me.Id);
            if (other != null) SetForegroundWindow(other.MainWindowHandle); Exit(); return;
        }
        window = new MainWindow(); window.Activate();
    }
}

class MainWindow : Window {
    readonly Model m = new(); readonly NavigationView nav = new(); readonly Grid host = new(); readonly Dictionary<string, Screen> screens = []; int unseen; bool active = true;
    public MainWindow() {
        Title = "Faux Pi"; SystemBackdrop = new MicaBackdrop(); ExtendsContentIntoTitleBar = true;
        var hwnd = WinRT.Interop.WindowNative.GetWindowHandle(this); var icon = Path.Combine(AppContext.BaseDirectory, "app.ico"); AppWindow.SetIcon(icon);
        var title = new TitleBar { Title = "Faux Pi", IconSource = new ImageIconSource { ImageSource = new Microsoft.UI.Xaml.Media.Imaging.BitmapImage(new Uri(icon)) } }; SetTitleBar(title);

        nav.IsSettingsVisible = false; nav.IsBackButtonVisible = NavigationViewBackButtonVisible.Collapsed; nav.IsPaneToggleButtonVisible = false; nav.PaneDisplayMode = NavigationViewPaneDisplayMode.Left; nav.OpenPaneLength = 236;
        foreach (var (name, glyph) in new[] { ("Flash", "\uE945"), ("3D guide", "\uF158"), ("My dryers", "\uE7B8"), ("Calibrate", "\uE9E9"), ("J26 cable", "\uE88E"), ("Filament", "\uE958"), ("Help", "\uE897") }) {
            var item = new NavigationViewItem { Content = name, Tag = name, Icon = new FontIcon { Glyph = glyph } }; Ui.Id(item, "nav " + name); nav.MenuItems.Add(item);
        }
        var kit = Ui.Text("", "Small");
        nav.PaneFooter = Ui.Stack(0, Ui.Text("A Windows fork of Faux Pi", "Small"), Ui.Link("by OzarkVigilanceCommittee", "https://github.com/OzarkVigilanceCommittee/Faux-Pi"), kit); ((StackPanel)nav.PaneFooter).Margin = new Thickness(16, 8, 16, 14);
        nav.Content = host; Grid.SetRow(nav, 1);
        var root = new Grid { RowDefinitions = { new RowDefinition { Height = GridLength.Auto }, new RowDefinition() }, Children = { title, nav } }; Content = root;

        Screen Make(string n) => n switch { "3D guide" => new GuideScreen(m, Go), "My dryers" => new DryersScreen(m, Go), "Calibrate" => new CalibrateScreen(m, Go), "J26 cable" => new CableScreen(m, Go), "Filament" => new FilamentScreen(m, Go), "Help" => new HelpScreen(m, Go), _ => new FlashScreen(m, Go) };
        nav.SelectionChanged += (_, e) => {
            var n = (string)((NavigationViewItem)e.SelectedItem).Tag;
            if (!screens.TryGetValue(n, out var s)) { screens[n] = s = Make(n); host.Children.Add(s.Root); }
            foreach (var (k, v) in screens) v.Root.Visibility = k == n ? Visibility.Visible : Visibility.Collapsed;      // kept, so the guide and half-typed answers stay as they were
            s.Refresh(); s.Shown();
        };
        m.Changed += () => { kit.Text = m.Version == "" ? "" : $"Kit {m.Version.Split(" (")[0]} beta"; foreach (var s in screens.Values) if (s.Root.Visibility == Visibility.Visible) s.Refresh(); };
        m.Finished += _ => { if (!active) Native.Badge(hwnd, ++unseen); };
        Activated += (_, e) => { active = e.WindowActivationState != WindowActivationState.Deactivated; if (active && unseen > 0) Native.Badge(hwnd, unseen = 0); };
        AppWindow.Closing += async (_, e) => {
            if (m.IsWriting) { e.Cancel = true; await Ui.Ask(root, "Your dryer is being written right now", ["Closing now would leave your dryer half-written. Wait for this step to finish, then close the app."], null, "OK", null); return; }
            m.Log.Close();
        };
        Native.GuardShutdown(hwnd, () => m.IsWriting);

        var scale = GetDpiForWindow(hwnd) / 96.0; var area = DisplayArea.GetFromWindowId(AppWindow.Id, DisplayAreaFallback.Primary).WorkArea;
        int w = Math.Min((int)(1180 * scale), area.Width), h = Math.Min((int)(800 * scale), area.Height);
        AppWindow.MoveAndResize(new(area.X + (area.Width - w) / 2, area.Y + (area.Height - h) / 2, w, h));
        if (AppWindow.Presenter is OverlappedPresenter p) { p.PreferredMinimumWidth = Math.Min((int)(900 * scale), area.Width); p.PreferredMinimumHeight = Math.Min((int)(640 * scale), area.Height); }
        nav.SelectedItem = nav.MenuItems[0];
        root.Loaded += (_, _) => Ui.Do(root, m.Refresh);
    }
    [DllImport("user32.dll")] static extern uint GetDpiForWindow(IntPtr h);
    void Go(string page) => nav.SelectedItem = nav.MenuItems.Cast<NavigationViewItem>().First(i => (string)i.Tag == page);
}
