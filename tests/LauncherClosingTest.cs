// Copyright (c) 2026 Alan Wang
// Closing the launcher during a match must only hide it. LauncherClosingTest.exe LAUNCHER.exe
// Opens the real window with a stand-in match. Build that launcher with addresses on this computer.
using System;
using System.IO;
using System.Reflection;
using System.Runtime.Serialization;
using System.Windows.Forms;

internal static class LauncherClosingTest
{
    private const BindingFlags Any = BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic;
    private static Form window;
    private static int result = 1;

    private static FieldInfo Field(string name) { return window.GetType().GetField(name, Any); }
    private static bool On(string name) { return (bool)Field(name).GetValue(window); }

    private static void Check(bool good, string what)
    {
        if (!good) throw new Exception(what);
        Console.WriteLine("ok: " + what);
    }

    private static void Play()
    {
        var room = Field("room");
        room.SetValue(window, FormatterServices.GetUninitializedObject(room.FieldType));
        window.Close();
        Check(!window.IsDisposed && !window.Visible, "closing during a match only hides the window");
        var tray = (NotifyIcon)Field("tray").GetValue(window);
        Check(tray.Visible && tray.Icon != null && On("leaving"), "its icon stays, and it will close after the match");
        window.GetType().GetMethod("ShowAgain", Any).Invoke(window, null);
        Check(window.Visible && !tray.Visible && !On("leaving"), "the icon brings the window back");
        window.Close();
        Check(!window.IsDisposed && !window.Visible && tray.Visible, "it can be hidden again");
        room.SetValue(window, null);
        window.Close();
        Check(window.IsDisposed, "without a match it closes");
        result = 0;
    }

    [STAThread]
    private static int Main(string[] args)
    {
        var launcher = Assembly.Load(File.ReadAllBytes(args[0]));
        window = (Form)Activator.CreateInstance(launcher.GetType("ChmLauncher.Launcher", true), new object[] { null });
        var started = DateTime.UtcNow;
        var timer = new Timer { Interval = 500 };
        timer.Tick += delegate {
            // The launcher first looks for Steam and for updates.
            if (On("busy") && DateTime.UtcNow < started.AddSeconds(40)) return;
            timer.Stop();
            try { Play(); }
            catch (Exception error) { Console.WriteLine("FAILED " + error); }
            Application.Exit();
        };
        window.Shown += delegate { timer.Start(); };
        Application.Run(window);
        return result;
    }
}
