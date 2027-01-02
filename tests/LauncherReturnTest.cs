// Copyright (c) 2026 Alan Wang
// The launch button while Civ V is open: go back to it, or start it again in another version.
// LauncherReturnTest.exe LAUNCHER.exe FOLDER PORT runs the real window with a stand-in Civ V and website.
// "LauncherReturnTest.exe" renamed to CivilizationV_DX11.exe is that game. FOLDER holds it and the signed
// packages CHM-Match-one-mp-probe and CHM-Match-two-mp-probe (.zip and .json). Build the launcher with
// http://127.0.0.1:PORT/ and the test key. It writes Steam's registry keys, so use a Wine prefix of its own.
using Microsoft.Win32;
using System;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Net;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Runtime.Serialization;
using System.Text;
using System.Threading.Tasks;
using System.Windows.Forms;

internal static class LauncherReturnTest
{
    private const BindingFlags Any = BindingFlags.Instance | BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic;
    private const string Game = "CivilizationV_DX11";
    private static Form window;
    private static string root, package, room = "AAAA", build = "one-mp-probe";
    private static int codes, asked, result = 1;
    private static bool agree;
    private static IntPtr answered;

    [DllImport("user32.dll")]
    private static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    private static extern IntPtr FindWindow(string type, string title);
    [DllImport("user32.dll")]
    private static extern bool PostMessage(IntPtr window, int message, IntPtr first, IntPtr second);

    private static FieldInfo Field(string name) { return window.GetType().GetField(name, Any); }
    private static object Call(string name, params object[] values) { return window.GetType().GetMethod(name, Any).Invoke(window, values); }
    private static Task Open() { return (Task)Call("OpenRoom", (++codes).ToString("D10")); }
    private static bool Return(string code) { return (bool)Call("ReturnToGame", code); }

    private static bool State(string name)
    {
        object state = Field("state").GetValue(window);
        return (bool)state.GetType().GetProperty(name).GetValue(state, null);
    }

    private static int Running()
    {
        var found = Process.GetProcessesByName(Game);
        return found.Length == 0 ? 0 : found.Single().Id;
    }

    private static void Check(bool good, string what)
    {
        if (!good) throw new Exception(what);
        Console.WriteLine("ok: " + what);
    }

    private static async Task Until(Func<bool> check, string what)
    {
        for (int i = 0; i < 150 && !check(); ++i) await Task.Delay(200);
        Check(check(), what);
    }

    private static bool InFront(int game)
    {
        using (var process = Process.GetProcessById(game)) return process.MainWindowHandle == GetForegroundWindow();
    }

    // The message and the button that the room shows in the game.
    private static string Shown()
    {
        Type type = window.GetType().Assembly.GetType("ChmLauncher.RoomData", true);
        string profile = (string)window.GetType().Assembly.GetType("ChmLauncher.GameDiagnostics", true).GetField("Profile", Any).GetValue(null);
        object data = FormatterServices.GetUninitializedObject(type);
        var open = new object[] { type.GetMethod("FileIn", Any).Invoke(null, new object[] { profile }), IntPtr.Zero };
        type.GetMethod("sqlite3_open16", Any).Invoke(null, open);
        type.GetField("db", Any).SetValue(data, open[1]);
        using ((IDisposable)data)
            return String.Join("\n", ((string)type.GetMethod("Get", Any).Invoke(data, new object[] { "state" })).Split('\n').Skip(6).Take(2));
    }

    private static string Installed()
    {
        string id = Path.Combine(package, "build-id.txt");
        return File.Exists(id) ? File.ReadAllText(id) : null;
    }

    private static async Task Play()
    {
        Process.Start(Path.Combine(root, Game + ".exe")).Dispose();
        await Until(() => State("running") && State("restart"), "a game started from Steam is noticed, and it can't join a match");
        int game = Running();
        window.Activate();
        Check(Return(null), "without a room to enter, the button only shows the game");
        await Until(() => InFront(game), "the game is in front");
        Check(!Return(room), "a room needs a code from the website first");

        await Open();
        Check(asked == 1 && Running() == game && Installed() == "own", "the player can keep the open game");
        agree = true;
        await Open();
        Check(asked == 2 && Running() != 0 && Running() != game, "after a yes the game closes and starts again");
        Check(Installed() == build, "now it has the match build");
        await Until(() => State("running") && !State("restart") && Return(room), "the button only shows the game in its own room");
        game = Running();
        int before = codes;

        room = "BBBB";
        Check(!Return(room), "the next room needs its own code");
        await Open();
        Check(Running() == game && asked == 2 && Return(room), "the same game follows to the next room");
        await Until(() => InFront(game), "the game is in front again");

        room = "CCCC";
        build = "two-mp-probe";
        await Open();
        Check(asked == 3 && Running() != 0 && Running() != game && Installed() == build, "another match build starts the game again");
        game = Running();
        await Until(() => Return(room), "the new game is in that room");

        // An update of the server can change the build while the game waits in the room.
        agree = false;
        build = "one-mp-probe";
        await Until(() => State("restart"), "a changed build shows on the button");
        Check(Return(room), "the button starts the game again without the website");
        await Until(() => asked == 4 && !(bool)Field("busy").GetValue(window), "the player can still say no");
        Check(Running() == game && Installed() == "two-mp-probe" && codes == before + 2, "nothing changed");
        await Until(() => Shown().EndsWith("Click Restart and join in the launcher.\n", StringComparison.Ordinal), "the open game says why and has no Ready button");
        agree = true;
        Return(room);
        await Until(() => Running() != 0 && Running() != game && Installed() == build && !(bool)Field("busy").GetValue(window), "then it does");

        using (var last = Process.GetProcessById(Running())) last.Kill();
        await Until(() => Installed() == build && Field("room").GetValue(window) == null && !State("running"), "at the end the multiplayer installation stays");
        await (Task)Call("RestoreMatch");
        Check(Installed() == "own", "restoring the normal mod returns the original files");
        Check(!Return(null), "without a game the button launches one");
        result = 0;
    }

    // Answer the launcher's question as the player.
    private static void Answer()
    {
        IntPtr question = FindWindow("#32770", null);
        if (question == answered) return;
        answered = question;
        if (question == IntPtr.Zero) return;
        ++asked;
        PostMessage(question, 0x111, new IntPtr(agree ? 1 : 2), IntPtr.Zero);  // WM_COMMAND with OK or Cancel
    }

    private static void Serve(string folder, int port)
    {
        var listener = new HttpListener();
        listener.Prefixes.Add("http://127.0.0.1:" + port + "/");
        listener.Start();
        Task.Run(() => {
            while (true)
            {
                var context = listener.GetContext();
                string path = context.Request.Url.AbsolutePath, file = Path.Combine(folder, Path.GetFileName(path));
                byte[] data = null;
                if (path == "/api/launch") data = Encoding.UTF8.GetBytes("{\"token\":\"t\"}");
                else if (path == "/api/follow")
                    data = Encoding.UTF8.GetBytes("{\"room\":\"" + room + "\",\"state\":\"playing\",\"you\":1,\"players\":[{\"id\":1,\"name\":\"A\",\"civ\":\"ROME\"}]," +
                        "\"match\":{\"id\":1,\"map\":1,\"state\":\"open\"},\"starts\":null,\"invitation\":{\"build\":\"" + build + "\"}}");
                else if (File.Exists(file)) data = File.ReadAllBytes(file);
                context.Response.StatusCode = data == null ? 404 : 200;
                if (data != null) context.Response.OutputStream.Write(data, 0, data.Length);
                context.Response.Close();
            }
        });
    }

    private static void Prepare(string folder)
    {
        using (var steamKey = Registry.CurrentUser.OpenSubKey(@"SOFTWARE\Valve\Steam"))
            if (steamKey != null && steamKey.GetValue("SteamPath") != null) throw new Exception("Steam is installed here.");
        string library = Path.Combine(folder, "steam"), apps = Path.Combine(library, "steamapps");
        root = Path.Combine(apps, "common", "Civ");
        package = Path.Combine(root, "Assets", "DLC", "HextechMayhem");
        Directory.CreateDirectory(Path.Combine(root, "Assets", "DLC", "Expansion2"));
        Directory.CreateDirectory(package);
        File.WriteAllText(Path.Combine(root, "Assets", "DLC", "Expansion2", "Expansion2.Civ5Pkg"), "");
        File.WriteAllText(Path.Combine(package, "build-id.txt"), "own");
        File.WriteAllText(Path.Combine(apps, "appmanifest_8930.acf"), "\"AppState\"\n{\n\"appid\" \"8930\"\n\"installdir\" \"Civ\"\n}\n");
        File.Copy(Path.Combine(folder, Game + ".exe"), Path.Combine(root, Game + ".exe"));
        using (var key = Registry.CurrentUser.CreateSubKey(@"SOFTWARE\Valve\Steam")) key.SetValue("SteamPath", library);
        using (var key = Registry.ClassesRoot.CreateSubKey("steam")) key.SetValue("URL Protocol", "");
        using (var key = Registry.ClassesRoot.CreateSubKey(@"steam\shell\open\command"))
            key.SetValue("", "\"" + Path.Combine(root, Game + ".exe") + "\" \"%1\"");
    }

    [STAThread]
    private static int Main(string[] args)
    {
        if (Process.GetCurrentProcess().ProcessName == Game)
        {
            // Like Civ V, it asks in its own window instead of closing.
            var civ = new Form { Text = "Civ V" };
            civ.FormClosing += (sender, closing) => closing.Cancel = true;
            Application.Run(civ);
            return 0;
        }
        string folder = Path.GetFullPath(args[1]);
        Prepare(folder);
        Serve(folder, Int32.Parse(args[2]));
        var launcher = Assembly.Load(File.ReadAllBytes(args[0]));
        window = (Form)Activator.CreateInstance(launcher.GetType("ChmLauncher.Launcher", true), new object[] { null });
        var answers = new Timer { Interval = 100 };
        answers.Tick += delegate { Answer(); };
        window.Shown += async delegate {
            answers.Start();
            try
            {
                await Until(() => !(bool)Field("busy").GetValue(window) && Field("dlc").GetValue(window) != null, "the launcher found the game folder");
                await Play();
            }
            catch (Exception error)
            {
                object state = Field("state").GetValue(window);
                Console.WriteLine("FAILED " + error + Environment.NewLine + "The launcher says: " + state.GetType().GetField("status").GetValue(state));
            }
            foreach (var game in Process.GetProcessesByName(Game)) game.Kill();
            Application.Exit();
        };
        Application.Run(window);
        return result;
    }
}
