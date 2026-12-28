// Everything behind the screens: folders, running engine/engine.py, the ST-Link's driver, the J26 log.
using System.Diagnostics;
using System.Globalization;
using System.Management;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;
using System.Text.RegularExpressions;

namespace FauxPi;

static class Place {
    public static readonly string Res = Path.Combine(AppContext.BaseDirectory, "Resources");
    static string Test(string k) {
#if SIMULATOR
        return Environment.GetEnvironmentVariable(k);
#else
        return null;
#endif
    }
    public static readonly string Support = Test("FAUXPI_SUPPORT") ?? Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Faux Pi");
    public static readonly string Home = Test("FAUXPI_HOME") ?? Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), "Faux Pi");
    /// A path the engine named, checked to be inside the person's Faux Pi folder.
    public static string Mine(string p) => Path.GetFullPath(p ?? "").StartsWith(Path.GetFullPath(Home).TrimEnd('\\') + "\\", StringComparison.OrdinalIgnoreCase) ? p : throw new Exception("That file is outside the Faux Pi folder.");

    public static ProcessStartInfo Python(params string[] args) {
        var p = new ProcessStartInfo(Path.Combine(Res, "runtime", "python.exe")) { UseShellExecute = false, CreateNoWindow = true, RedirectStandardInput = true, RedirectStandardOutput = true, RedirectStandardError = true,
            StandardOutputEncoding = Encoding.UTF8, StandardErrorEncoding = Encoding.UTF8, StandardInputEncoding = new UTF8Encoding(false), WorkingDirectory = Res };
        foreach (var a in new[] { "-I", "-B", "-u", "-X", "utf8" }.Concat(args)) p.ArgumentList.Add(a);
        foreach (var k in p.Environment.Keys.ToList()) {
            var drop = k.StartsWith("PYTHON", StringComparison.OrdinalIgnoreCase);
#if !SIMULATOR
            drop |= k.StartsWith("FAUXPI", StringComparison.OrdinalIgnoreCase);   // the simulator can't be switched on in the released app
#endif
            if (drop) p.Environment.Remove(k);
        }
        p.Environment["FAUXPI_RESOURCES"] = Res; p.Environment["FAUXPI_SUPPORT"] = Support; p.Environment["FAUXPI_HOME"] = Home;
        return p;
    }
}

/// What the app starts ends with the app, also after a crash. Not the steps that write to the dryer: a write that has begun must finish.
static class Jobs {
    [StructLayout(LayoutKind.Sequential)] struct Basic { public long a, b; public uint Flags; public UIntPtr c, d; public uint e; public UIntPtr f; public uint g, h; }
    [StructLayout(LayoutKind.Sequential)] struct Io { public ulong a, b, c, d, e, f; }
    [StructLayout(LayoutKind.Sequential)] struct Extended { public Basic B; public Io I; public UIntPtr a, b, c, d; }
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode)] static extern IntPtr CreateJobObject(IntPtr a, string n);
    [DllImport("kernel32.dll")] static extern bool SetInformationJobObject(IntPtr j, int cls, ref Extended i, int len);
    [DllImport("kernel32.dll", SetLastError = true)] static extern bool AssignProcessToJobObject(IntPtr j, IntPtr p);
    static readonly IntPtr job = Make();
    static IntPtr Make() { var j = CreateJobObject(IntPtr.Zero, null); var e = new Extended(); e.B.Flags = 0x2000; SetInformationJobObject(j, 9, ref e, Marshal.SizeOf<Extended>()); return j; }
    public static void Add(Process p) { if (!AssignProcessToJobObject(job, p.Handle) && !p.HasExited) Trace.WriteLine("job object: " + Marshal.GetLastWin32Error()); }
}

record Say(string Title, string What, string Dryer, string[] Steps, string Tone);
record Fit(string Side, int Points, double Worst);
record Level(int C, string Name);
record Board(string Id, string Label, string Path, bool Backup, bool Current, bool Own) { public string Title => string.IsNullOrEmpty(Label) ? "Dryer " + Id : Label; }
record Port(string Device, string Name, bool Ttl);
class Result { public bool Ok; public string Code = "", Log, Path, Text = ""; public Say Say; public JsonObject Raw = []; }

/// One set of state for all screens. Everything here runs on the window's thread.
class Model {
    public static readonly string[] Writing = ["flash", "restore", "j26update", "j26undo"];
    public event Action Changed; public event Action<Result> Finished;
    public string Job, Stage = "", Note = "", Version = "", Volts = "", Stick = ""; public double? Progress;
    public readonly Dictionary<string, Result> Results = []; public List<Level> Levels = []; public List<Board> Boards = []; public List<Port> Ports = [];
    public readonly Cable Log; public bool VoltsOK, Tested, BackedUp, Isolated; public int Max = 90; public string Label = "", CablePort = "";
    readonly StringBuilder lines = new();
    static readonly string settings = Path.Combine(Place.Support, "window.json");

    public Model() {
        Log = new Cable(Tell);
        try { if (File.Exists(settings)) { var j = JsonNode.Parse(File.ReadAllText(settings)); Label = (string)j["label"] ?? ""; } }
        catch (Exception e) { Trace.WriteLine("settings: " + e.Message); }      // an unreadable file only means starting with the defaults
    }
    public void Keep() { try { File.WriteAllText(settings, new JsonObject { ["label"] = Label }.ToJsonString()); } catch (IOException e) { Trace.WriteLine("settings: " + e.Message); } }
    public void Tell() => Changed?.Invoke();
    public bool Busy => Job != null;
    public bool IsWriting => Job != null && Writing.Contains(Job);
    public static double? Number(string s) => Regex.IsMatch(s ?? "", @"^\s*\d+([.,]\d+)?\s*$") ? double.Parse(s.Trim().Replace(',', '.'), CultureInfo.InvariantCulture) : null;

    static Result Broken(string why) => new() { Code = "engine", Say = new("The app couldn't run this step", why, "Nothing was sent to your dryer.", ["Close the app, open it again, and try once more.", "Still failing? Download a fresh copy."], "warn") };
    static string S(JsonNode n, string k) => n?[k] is JsonValue v && v.TryGetValue(out string s) ? s : null;
    static bool B(JsonNode n, string k) => n?[k] is JsonValue v && v.TryGetValue(out bool b) && b;
    static int I(JsonNode n, string k) => n?[k] is JsonValue v && v.TryGetValue(out double d) ? (int)d : 0;
    static List<T> Of<T>(JsonNode n, Func<JsonNode, T> f) => n is JsonArray a ? a.Select(f).ToList() : [];

    async Task<Result> Call(string job, JsonObject pars, bool live) {
        Result last = null; var err = new StringBuilder(); var began = false;
        try {
            Directory.CreateDirectory(Place.Support);
            using var p = Process.Start(Place.Python(Path.Combine(Place.Res, "engine", "engine.py"), job)); began = true; if (!Writing.Contains(job)) Jobs.Add(p);
            p.ErrorDataReceived += (_, e) => { if (e.Data != null) lock (err) err.AppendLine(e.Data); }; p.BeginErrorReadLine();
            await p.StandardInput.WriteAsync(pars.ToJsonString()); p.StandardInput.Close();
            while (await p.StandardOutput.ReadLineAsync() is { } line) {
                JsonNode e = null; try { e = JsonNode.Parse(line); } catch (JsonException) { if (live) lines.AppendLine(line); continue; }
                if (S(e, "ev") == "result") last = Read((JsonObject)e); else if (live) Take(e);
            }
            await p.WaitForExitAsync();
        } catch (Exception e) when (e is IOException or System.ComponentModel.Win32Exception or InvalidOperationException) { lock (err) err.AppendLine(e.Message); }
        string tail; lock (err) tail = err.ToString().Trim(); if (tail != "" && last == null) lines.AppendLine(tail);
        if (last != null) return last;
        var b = Broken("The step ended without an answer." + (tail != "" ? " Details are in the log." : ""));
        if (began && Writing.Contains(job)) b.Say = b.Say with { Dryer = "It may not have finished writing. Leave everything connected and run this step again.", Tone = "stop" };
        return b;
    }
    static Result Read(JsonObject e) {
        var s = e["say"] as JsonObject;
        return new Result { Ok = B(e, "ok"), Code = S(e, "code") ?? "", Log = S(e, "log"), Path = S(e, "path"), Raw = e, Say = s == null ? null : new(S(s, "title") ?? "", S(s, "what"), S(s, "dryer"), Of(s["steps"], x => (string)x).ToArray(), S(s, "tone") ?? "warn") };
    }
    void Take(JsonNode e) {
        switch (S(e, "ev")) {
            case "stage": Stage = S(e, "text"); Progress = null; break;
            case "progress": Progress = e["value"] is JsonValue v && v.TryGetValue(out double d) ? d : null; break;
            case "note": Note = S(e, "text"); break;
            case "log": lines.AppendLine(S(e, "text")); return;
        }
        Tell();
    }
    public async Task<Result> Start(string job, JsonObject pars = null) {
        if (Busy) return Broken("Another step is still running.");
        Job = job; Stage = "Starting"; Note = ""; Progress = null; lines.Clear(); Results.Remove(job); Native.Awake(true); Tell();
        pars ??= []; 
        Result r;
        try { r = await Call(job, pars, true); if (r.Code == "no_probe") await Look(); r.Text = lines.ToString(); Results[job] = r; }
        finally { Job = null; Native.Awake(false); }
        await Refresh(); Finished?.Invoke(r); return r;
    }
    public async Task Refresh() {
        var r = await Call("info", [], false);
        Version = S(r.Raw, "version") ?? Version;
        if (r.Raw["levels"] != null) Levels = Of(r.Raw["levels"], x => new Level(I(x, "c"), S(x, "name")));
        if (r.Raw["boards"] != null) Boards = Of(r.Raw["boards"], x => new Board(S(x, "id"), S(x, "label"), S(x, "path"), B(x, "backup"), B(x, "current"), B(x, "own")));
        if (Levels.Count > 0 && !Levels.Any(l => l.C == Max)) Max = Levels[0].C;
        if (r.Ok) Results.Remove("info"); else Results["info"] = r;
        Tell();
    }
    public async Task FindPorts() {
        var r = await Call("ports", [], false); Ports = Of(r.Raw["ports"], x => new Port(S(x, "device"), S(x, "name"), B(x, "ttl")));
        if (!Ports.Any(p => p.Device == CablePort)) { var t = Ports.Where(p => p.Ttl).ToList(); CablePort = t.Count == 1 ? t[0].Device : ""; }
        Tell();
    }
    public static List<Fit> Fits(Result r) => Of(r.Raw["fits"], x => new Fit(S(x, "side"), I(x, "points"), (double)x["worst"]));

    /// Does Windows see an ST-Link, and does it have a driver for it? none | driver | ready | unknown
    public async Task Look() { Stick = await Task.Run(() => { try { return FindStick(); } catch (ManagementException e) { Trace.WriteLine(e); return "unknown"; } }); Tell(); }
    static string FindStick() {
        var found = "none";
        using var q = new ManagementObjectSearcher("SELECT PNPDeviceID, ConfigManagerErrorCode, Service FROM Win32_PnPEntity WHERE PNPDeviceID LIKE 'USB\\\\VID_0483&PID_37%'");
        foreach (var d in q.Get()) {
            var name = (d["PNPDeviceID"] as string ?? "").ToUpperInvariant();
            if (!Regex.IsMatch(name, "PID_37(44|48|4B|4D|4E|4F|52|53|54|55|57)")) continue;
            var service = (d["Service"] as string ?? "").ToUpperInvariant();
            if (Convert.ToInt32(d["ConfigManagerErrorCode"] ?? 0) == 0 && service is "WINUSB" or "USBCCGP") return "ready";
            found = "driver";
        }
        return found;
    }
    /// The kit's own copy of Zadig, unmodified. Windows asks for permission; the person does the rest in Zadig.
    /// It gets administrator rights, so it's checked right before it starts, and held open so nothing can swap it in between.
    const string Zadig = "4ecaa95df3da3621486a043aef8b3050b8bafe7c901402871e816229ef82039b";
    public static void Driver() {
        using var held = new FileStream(Path.Combine(Place.Res, "zadig", "zadig-2.9.exe"), FileMode.Open, FileAccess.Read, FileShare.Read);
        if (!Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(held)).Equals(Zadig, StringComparison.OrdinalIgnoreCase)) throw new Exception("The driver tool in this app was changed, so it wasn't started. Install the app again from a fresh download.");
        try { Process.Start(new ProcessStartInfo(Path.Combine(Place.Res, "zadig", "zadig-2.9.exe")) { UseShellExecute = true }); }
        catch (System.ComponentModel.Win32Exception e) when (e.NativeErrorCode == 1223) { throw new Exception("You chose No when Windows asked, so nothing was changed."); }
    }
    public static void Open(string path) { if (!Path.Exists(path)) throw new Exception("That isn't there any more."); Process.Start(new ProcessStartInfo(path) { UseShellExecute = true }); }
    public static void Reveal(string path) => Process.Start("explorer.exe", "/select,\"" + Place.Mine(path) + "\"");
}

/// The J26 live log: the kit's own logger, with its lines shown in the window.
class Cable(Action changed) {
    Process p; readonly StringBuilder text = new(); readonly SynchronizationContext ui = SynchronizationContext.Current;
    public bool On => p != null; public bool Panel { get; private set; }
    public string Text => text.ToString();
    public void Add(string s) { text.Append(s); if (text.Length > 60000) text.Remove(0, text.Length - 50000); if (s.Contains("127.0.0.1:8768")) Panel = true; changed(); }
    public void Start(string port) {
        if (On) return;
        if (!Regex.IsMatch(port, @"^COM\d{1,3}$")) throw new Exception("Choose the adapter first.");
        var logs = Path.Combine(Place.Home, "J26 Logs"); Directory.CreateDirectory(logs); text.Clear();
        // No phone page: it would listen on the whole network. The panel listens on this PC only.
        var s = Place.Python(Path.Combine(Place.Res, "engine", "cable_log.py"), Path.Combine(Place.Support, "kit", "J26 USB logger", "laptop", "fauxpi_bridge.py"), "usb-log", "--out", logs, "--port", port, "--no-phone");
        s.Environment["FAUXPI_BRIDGE_SETTINGS"] = Path.Combine(Place.Support, "j26_settings.json"); s.Environment["FAUXPI_NO_BROWSER"] = "1"; s.WorkingDirectory = Place.Support;
        var n = new Process { StartInfo = s, EnableRaisingEvents = true };
        DataReceivedEventHandler line = (_, e) => { if (e.Data != null) ui.Post(_ => Add(Regex.Replace(e.Data, "\x1B\\[[0-9;?]*[A-Za-z]", "") + "\n"), null); };
        n.OutputDataReceived += line; n.ErrorDataReceived += line; n.Exited += (_, _) => ui.Post(_ => { p = null; Panel = false; changed(); }, null);
        n.Start(); Jobs.Add(n); n.BeginOutputReadLine(); n.BeginErrorReadLine(); p = n; changed();
    }
    /// One line only. cable_log.py lets notes and allowed commands through, and says why it stopped the rest.
    public void Send(string t) { if (p == null) return; p.StandardInput.Write(t.Split('\r', '\n')[0] + "\n"); p.StandardInput.Flush(); }
    public void Stop() { try { Send("\x03"); } catch (IOException) { /* it already ended; Exited reports that */ } }
    /// It closes its files and makes its graphs before it ends.
    public void Close() { var q = p; if (q == null) return; Stop(); q.WaitForExit(8000); }
}

/// The few things that need Windows itself.
static class Native {
    [DllImport("kernel32.dll")] static extern uint SetThreadExecutionState(uint f);
    [DllImport("user32.dll")] static extern bool FlashWindow(IntPtr h, bool invert);
    [DllImport("user32.dll")] static extern bool DestroyIcon(IntPtr h);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern bool ShutdownBlockReasonCreate(IntPtr h, string why);
    [DllImport("user32.dll")] static extern bool ShutdownBlockReasonDestroy(IntPtr h);
    delegate IntPtr Proc(IntPtr h, uint m, IntPtr w, IntPtr l, UIntPtr id, IntPtr d);
    [DllImport("comctl32.dll")] static extern bool SetWindowSubclass(IntPtr h, Proc p, UIntPtr id, IntPtr d);
    [DllImport("comctl32.dll")] static extern IntPtr DefSubclassProc(IntPtr h, uint m, IntPtr w, IntPtr l);
    static Proc keep; static ITaskbarList3 bar;

    public static void Awake(bool on) => SetThreadExecutionState(on ? 0x80000001 : 0x80000000);
    /// Windows asks before it shuts down. While the dryer is being written, the answer is no, with the reason on screen.
    public static void GuardShutdown(IntPtr h, Func<bool> writing) {
        keep = (w, m, a, b, id, d) => { if (m == 0x11) { if (writing()) { ShutdownBlockReasonCreate(w, "Your dryer is being written. Wait for it to finish."); return IntPtr.Zero; } ShutdownBlockReasonDestroy(w); } return DefSubclassProc(w, m, a, b); };
        SetWindowSubclass(h, keep, 1, IntPtr.Zero);
    }
    /// The number of finished steps not looked at yet, on the taskbar button.
    public static void Badge(IntPtr h, int n) {
        try {
            if (bar == null) { bar = (ITaskbarList3)new TaskbarList(); bar.HrInit(); }
            if (n == 0) { bar.SetOverlayIcon(h, IntPtr.Zero, ""); return; }
            using var b = new System.Drawing.Bitmap(32, 32); using var g = System.Drawing.Graphics.FromImage(b); using var f = new System.Drawing.Font("Segoe UI", 18, System.Drawing.FontStyle.Bold, System.Drawing.GraphicsUnit.Pixel);
            g.SmoothingMode = System.Drawing.Drawing2D.SmoothingMode.AntiAlias; g.FillEllipse(System.Drawing.Brushes.Firebrick, 1, 1, 30, 30);
            g.DrawString(n > 9 ? "9+" : n.ToString(), f, System.Drawing.Brushes.White, new System.Drawing.RectangleF(0, 0, 32, 32), new System.Drawing.StringFormat { Alignment = System.Drawing.StringAlignment.Center, LineAlignment = System.Drawing.StringAlignment.Center });
            var i = b.GetHicon(); bar.SetOverlayIcon(h, i, n + " finished"); DestroyIcon(i); FlashWindow(h, true);
        } catch (COMException e) { Trace.WriteLine("taskbar: " + e.Message); }
    }
    [ComImport, Guid("ea1afb91-9e28-4b86-90e9-9e9f8a5eefaf"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface ITaskbarList3 {
        void HrInit(); void AddTab(IntPtr h); void DeleteTab(IntPtr h); void ActivateTab(IntPtr h); void SetActiveAlt(IntPtr h);
        void MarkFullscreenWindow(IntPtr h, bool f); void SetProgressValue(IntPtr h, ulong a, ulong b); void SetProgressState(IntPtr h, int s);
        void RegisterTab(IntPtr a, IntPtr b); void UnregisterTab(IntPtr a); void SetTabOrder(IntPtr a, IntPtr b); void SetTabActive(IntPtr a, IntPtr b, uint c);
        void ThumbBarAddButtons(IntPtr h, uint c, IntPtr b); void ThumbBarUpdateButtons(IntPtr h, uint c, IntPtr b); void ThumbBarSetImageList(IntPtr h, IntPtr l);
        void SetOverlayIcon(IntPtr h, IntPtr icon, [MarshalAs(UnmanagedType.LPWStr)] string text);
    }
    [ComImport, Guid("56fdf344-fd6d-11d0-958a-006097c9a090")] class TaskbarList { }
}
