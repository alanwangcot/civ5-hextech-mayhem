// Copyright (c) 2026 Alan Wang
// What the launch button does with each answer from the website. LauncherButtonTest.exe LAUNCHER.exe
// No browser runs here. Build that launcher with CHM_WEB.
using System;
using System.IO;
using System.Reflection;
using System.Runtime.Serialization;

internal static class LauncherButtonTest
{
    private const BindingFlags Any = BindingFlags.Instance | BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic;
    private static int failed;

    private static void Check(Type type, string link, bool told, string room, string stage, bool open, string wanted)
    {
        object shell = FormatterServices.GetUninitializedObject(type);
        string done = null;
        Action<string, object> set = (name, value) => type.GetField(name, Any).SetValue(shell, value);
        set("link", link);
        set("told", told);
        set("room", room);
        set("stage", stage);
        set("Return", (Func<string, bool>)(code => {
            if (!open) return false;
            done = "show " + (code ?? "game");
            return true;
        }));
        set("Command", (Action<string, string, bool>)((name, value, on) => done = name));
        try { type.GetMethod("Launch", Any).Invoke(shell, null); }
        // The website's own view is missing, so asking the website ends here.
        catch (TargetInvocationException) { done = "website"; }
        if (done == null && (bool)type.GetField("launching", Any).GetValue(shell)) done = "wait";
        bool good = done == wanted;
        if (!good) ++failed;
        Console.WriteLine((good ? "ok: " : "FAILED: ") + link + ", " + (told ? room + " " + stage : "nothing said yet") + (open ? ", game open" : "") + " -> " + done);
    }

    private static int Main(string[] args)
    {
        var launcher = Assembly.Load(File.ReadAllBytes(args[0]));
        launcher.GetType("ChmLauncher.WebParts", true).GetMethod("Register", Any).Invoke(null, null);
        Type type = launcher.GetType("ChmLauncher.WebShell", true);
        bool dev = (string)launcher.GetType("ChmLauncher.Brand", true).GetField("Edition", Any).GetRawConstantValue() != "";
        string launch = dev ? "multi" : "play";
        Check(type, "open", true, null, null, false, launch);
        Check(type, "open", true, "7KQ2", "over", false, launch);
        Check(type, "open", true, "7KQ2", "aside", false, launch);
        Check(type, "open", true, "7KQ2", "closed", false, launch);
        Check(type, "open", true, "7KQ2", "draft", false, "website");
        Check(type, "open", true, "7KQ2", null, false, "website");
        Check(type, "open", true, "7KQ2", "playing", false, "website");
        Check(type, "open", false, null, null, false, "website");
        Check(type, "loading", false, null, null, false, "wait");
        Check(type, "offline", false, null, null, false, dev ? "use" : "play");
        Check(type, "offline", true, "7KQ2", "playing", true, "show game");
        Check(type, "open", true, "7KQ2", "playing", true, "show 7KQ2");
        Check(type, "open", true, "7KQ2", "draft", true, "show game");
        Check(type, "open", true, null, null, true, "show game");
        object shell = FormatterServices.GetUninitializedObject(type);
        const string site = "https://match.invalid/";
        type.GetField("home", Any).SetValue(shell, new Uri(site));
        Func<string, string, string> download = (url, file) => (string)type.GetMethod("SaveName", Any)
            .Invoke(shell, new object[] { url, "attachment; filename=\"" + file + "\"" });
        string path = site + "api/save?id=m5&turn=final";
        const string final = "CHM-m5-T98-final.Civ5Save", first = "CHM-m5-T0.Civ5Save";
        if (download(path, final) != final || download(site + "api/save?id=m5&turn=0", first) != first ||
            download(path, final + ".exe") != null || download(site + "api/profile", first) != null ||
            download("https://outside.invalid/api/save", first) != null) throw new Exception("Unexpected download allowance");
        Console.WriteLine("ok: native multiplayer start and final save downloads");
        return failed;
    }
}
