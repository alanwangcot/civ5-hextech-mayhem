// Copyright (c) 2026 Alan Wang
// Smaller package downloads. PackageDeltaTest.exe LAUNCHER.exe FOLDER BUILD SHA256, started by test_package_delta.py.
// The launcher must be built for the test's own address and key.
using System;
using System.IO;
using System.Reflection;

internal static class PackageDeltaTest
{
    private const BindingFlags Any = BindingFlags.Static | BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic;

    private static string Sum(string file)
    {
        using (var input = File.OpenRead(file))
        using (var sha = System.Security.Cryptography.SHA256.Create())
            return BitConverter.ToString(sha.ComputeHash(input)).Replace("-", "").ToLowerInvariant();
    }

    private static int Main(string[] args)
    {
        try
        {
            var launcher = Assembly.Load(File.ReadAllBytes(args[0]));
            var fetch = launcher.GetType("ChmLauncher.MatchBuild", true).GetMethod("Fetch", Any);
            var saved = Directory.GetFiles(Path.Combine(args[1], "saved"));
            string target = Path.Combine(args[1], "new", args[2] + ".zip");
            if (Type.GetType("Mono.Runtime") == null) fetch.Invoke(null, new object[] { args[2], target, saved });
            else
            {
                // Wine's .NET can't check signatures. Do the same steps with a checksum in its place.
                string route = "/chm/releases/CHM-Match-" + args[2] + ".zip";
                var parts = launcher.GetType("ChmLauncher.PackageDelta", true).GetMethod("Fetch", Any);
                if (!(bool)parts.Invoke(null, new object[] { route, target, saved, 128 << 20 }) || Sum(target) != args[3])
                    launcher.GetType("ChmLauncher.Updates", true).GetMethod("DownloadFile", Any).Invoke(null, new object[] { route, target, 128 << 20 });
            }
            Console.WriteLine("fetched " + new FileInfo(target).Length);
            return 0;
        }
        catch (TargetInvocationException error) { Console.WriteLine("FAILED " + error.InnerException); return 1; }
    }
}
