// Copyright (c) 2026 Alan Wang
// Players see "Beta 1.0.16", never a build tag. VersionNamesTest.exe LAUNCHER.exe EMPTY-FOLDER
using System;
using System.IO;
using System.Reflection;

internal static class VersionNamesTest
{
    private const BindingFlags Any = BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic;
    private static Type names;

    private static void Same(string build, string wanted)
    {
        string shown = (string)names.GetMethod("Of", Any).Invoke(null, new object[] { build });
        if (shown != wanted) throw new Exception(build + " is shown as " + shown + ", not " + wanted);
        Console.WriteLine("ok: " + (build ?? "nothing") + " -> " + (shown ?? "nothing"));
    }

    private static void Learn(string build, string name)
    {
        names.GetMethod("Learn", Any, null, new[] { typeof(string), typeof(string) }, null).Invoke(null, new object[] { build, name });
    }

    private static int Main(string[] args)
    {
        try
        {
            var launcher = Assembly.Load(File.ReadAllBytes(args[0]));
            names = launcher.GetType("ChmLauncher.VersionNames", true);
            launcher.GetType("ChmLauncher.Locale", true).GetMethod("Select", Any).Invoke(null, new object[] { "zh-Hans" });
            Same("0.1.0-alpha59", "Beta 1.0");
            Same("0.1.0-alpha74", "Beta 1.0.15");
            Same("0.1.0-alpha75", "Beta 1.0.16");
            Same("1.0.18", "Beta 1.0.18");
            Same("0.1.0-23828d5f08ef-mp-probe", "对战版 23828d5");
            Same("0.1.0-23828d5f08ef-bnw-mp-probe", "原版对战版 23828d5");
            Same("1.0.25-23828d5f08ef-mp-probe", "Beta 1.0.25");
            Same("1.0.26-6735432f0000-mp-probe", "Beta 1.0.26");
            Same("1.0.25-23828d5f08ef-bnw-mp-probe", "原版对战版 23828d5");
            Same(null, null);
            Same("0.1.0-alpha99", "0.1.0-alpha99");
            Learn("0.1.0-alpha99", "Beta 1.0.40");  // From the update server
            Same("0.1.0-alpha99", "Beta 1.0.40");
            Learn("0.1.0-alpha98", "<b>x</b>");
            Same("0.1.0-alpha98", "0.1.0-alpha98");
            string notes = Path.Combine(args[1], "CHM_PatchNotes.json");
            const string installed = "1.0.999-23828d5f08ef-mp-probe";
            string id = (string)names.GetMethod("ReleaseId", Any).Invoke(null, new object[] { installed });
            if (id != "1.0.999") throw new Exception("Wrong Beta release identifier");
            File.WriteAllText(notes, "{\"buildId\":\"1.0.999\",\"entries\":[{\"version\":\"Beta 1.0.999\"," +
                "\"title\":[\"new\",\"new\"],\"sections\":[{\"heading\":[\"title\",\"title\"],\"items\":[]}]}]}");
            var history = launcher.GetType("ChmLauncher.PatchNotes", true);
            var current = history.GetMethod("Open", Any).Invoke(null, new object[] { installed, notes });
            if ((string)history.GetProperty("buildId").GetValue(current, null) != id)
                throw new Exception("Newer local patch notes for the installed match package should be used");
            Console.WriteLine("ok: numeric Beta notes for a signed room package");
            var match = launcher.GetType("ChmLauncher.MatchBuild");
            if (match != null)
            {
                var older = match.GetMethod("OlderBeta", Any);
                if (!(bool)older.Invoke(null, new object[] { "1.0.25-23828d5f08ef-mp-probe", installed }) ||
                    !(bool)older.Invoke(null, new object[] { "0.1.0-23828d5f08ef-mp-probe", installed }) ||
                    (bool)older.Invoke(null, new object[] { installed, "1.0.24" }) ||
                    (bool)older.Invoke(null, new object[] { installed, id }))
                    throw new Exception("Beta updates must respect version order across both ID formats");
                Console.WriteLine("ok: no downgrading a newer Beta from the update service");
            }
            File.WriteAllText(notes, "{\"buildId\":\"x\",\"entries\":[{\"id\":\"0.1.0-alpha97\",\"version\":\"Beta 1.0.38\"}]}");
            names.GetMethod("LearnFrom", Any).Invoke(null, new object[] { notes });
            Same("0.1.0-alpha97", "Beta 1.0.38");
            File.WriteAllText(notes, "not json");
            names.GetMethod("LearnFrom", Any).Invoke(null, new object[] { notes });
            names.GetMethod("LearnFrom", Any).Invoke(null, new object[] { null });
            return 0;
        }
        catch (Exception error) { Console.WriteLine("FAILED " + error); return 1; }
    }
}
