// Copyright (c) 2026 Alan Wang
// The launcher's changes to Civ V's video settings file. VideoSettingsTest.exe LAUNCHER.exe EMPTY-FOLDER [INI]
using System;
using System.Collections;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text;

internal static class VideoSettingsTest
{
    private const BindingFlags Any = BindingFlags.Static | BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic;
    private static readonly Encoding Bytes = Encoding.GetEncoding(28591);
    private const string Sample = "[LeaderheadSettings]\r\n\r\n; Leader \xE9\r\nLeaderQuality = 3\r\n\r\nUseGPUDecompress = 1\r\n\r\n" +
        "[GraphicsDetailSettings]\r\n\r\nShadowLevel = 3\r\n\r\nTerrainShadowQuality = 2\r\n\r\n[UserSettings]\r\n\r\nMSAASamples = 8\r\n\r\n" +
        "WaitForVSync = 1\r\n\r\nFullScreen = 0\r\n\r\nFSResID = 107\r\n\r\nWindowResX = 1500\r\n\r\nWindowResY = 900\r\n\r\n";
    private static Type video;

    private static void Check(bool good, string what)
    {
        if (!good) throw new Exception(what);
        Console.WriteLine("ok: " + what);
    }

    private static T Get<T>(object page, string name) { return (T)page.GetType().GetProperty(name).GetValue(page, null); }

    private static object Page(string profile) { return video.GetMethod("Page", Any).Invoke(null, new object[] { profile, new Size(1920, 1080) }); }

    private static void Save(string profile, params string[] changes)
    {
        var values = new Dictionary<string, string>();
        for (int i = 0; i < changes.Length; i += 2) values[changes[i]] = changes[i + 1];
        video.GetMethod("Save", Any).Invoke(null, new object[] { profile, values });
    }

    private static bool Refused(string profile, params string[] changes)
    {
        try { Save(profile, changes); return false; }
        catch (TargetInvocationException) { return true; }
    }

    private static int Main(string[] args)
    {
        try
        {
            video = Assembly.Load(File.ReadAllBytes(args[0])).GetType("ChmLauncher.VideoSettings", true);
            string profile = args[1], file = Path.Combine(profile, "GraphicsSettingsDX11.ini"), other = Path.Combine(profile, "GraphicsSettingsDX9.ini");
            Check(Get<string>(Page(profile), "file") == null && Refused(profile, "ShadowLevel", "1"), "without a settings file there is nothing to change");
            string sample = args.Length > 2 ? File.ReadAllText(args[2], Bytes) : Sample;
            File.WriteAllText(other, sample, Bytes);
            File.WriteAllText(file, sample, Bytes);
            File.SetLastWriteTimeUtc(other, DateTime.UtcNow.AddDays(-1));
            var page = Page(profile);
            var values = Get<Dictionary<string, int>>(page, "values");
            Check(Get<string>(page, "file") == "DirectX 11" && values["LeaderQuality"] == 3 && values["MSAASamples"] == 8 && values["FullScreen"] == 0,
                "the version used last is shown with its values (" + values.Count + ")");
            var windows = Get<List<string>>(page, "windows");
            Check(windows.Contains(Get<string>(page, "window")) && windows.Contains("1920x1080") && !windows.Contains("2560x1600"),
                "window sizes fit the screen, and the player's own size stays: " + String.Join(" ", windows));
            Save(profile, "window", "1920x1080", "ShadowLevel", "0", "FullScreen", "1", "MSAASamples", "4", "UseGPUDecompress", "0");
            string[] before = sample.Split('\n'), after = File.ReadAllText(file, Bytes).Split('\n');
            var changed = before.Zip(after, (a, b) => a == b ? null : b.Trim()).Where(line => line != null).OrderBy(line => line, StringComparer.Ordinal).ToArray();
            Check(before.Length == after.Length && changed.All(new HashSet<string> { "FullScreen = 1", "MSAASamples = 4", "ShadowLevel = 0",
                "UseGPUDecompress = 0", "WindowResX = 1920", "WindowResY = 1080" }.Contains) && changed.Length >= 4, "only those lines changed: " + String.Join(", ", changed));
            Check(File.ReadAllText(other, Bytes) == sample, "the other version's file is untouched");
            string kept = File.ReadAllText(file, Bytes);
            Check(Refused(profile, "ShadowLevel", "4") && Refused(profile, "MSAASamples", "3") && Refused(profile, "FSResID", "1") &&
                Refused(profile, "window", "1x1") && Refused(profile, "ShadowLevel", "1\r\nX = 1") && Refused(profile, "ShadowLevel", "1", "nonsense", "1") &&
                File.ReadAllText(file, Bytes) == kept, "anything else is refused and changes nothing");
            Check(Directory.GetFiles(profile).Length == 2, "no temporary file is left");
            return 0;
        }
        catch (Exception error) { Console.WriteLine("FAILED " + error); return 1; }
    }
}
