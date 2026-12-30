// Copyright (c) 2026 Alan Wang
// SPDX-License-Identifier: GPL-3.0-only
// A match build's way into a stand-in game folder and back out again.
using System;
using System.IO;
using System.Linq;
using System.Text;

namespace ChmLauncher
{
    internal static class MatchBuildTest
    {
        private static string dlc;

        private static void Check(bool good, string what)
        {
            if (!good) throw new Exception("FAILED: " + what);
            Console.WriteLine("ok " + what);
        }

        private static void Put(string name, string text)
        {
            string path = Path.Combine(dlc, name.Replace('/', Path.DirectorySeparatorChar));
            Directory.CreateDirectory(Path.GetDirectoryName(path));
            File.WriteAllText(path, text);
        }

        private static string Tree(string root)
        {
            return String.Join("\n", Directory.GetFiles(root, "*", SearchOption.AllDirectories).OrderBy(f => f, StringComparer.Ordinal)
                .Select(f => f.Substring(root.Length) + "=" + File.ReadAllText(f)));
        }

        private static string Fails(Action action)
        {
            try { action(); }
            catch (Exception error) { return error.Message; }
            return null;
        }

        // CACHES has two copies of Civ V's rules cache: chm.db with CHM's tables and plain.db without.
        private static void Cache(string profile, string caches)
        {
            const string Plain = "0.1.0-0123456789ab-bnw-mp-probe", Chm = "0.1.0-0123456789ab-mp-probe";
            string folder = Path.Combine(profile, "cache"), cache = Path.Combine(folder, "Civ5DebugDatabase.db"), aside = cache + ".chm-aside";
            Func<string, string> read = path => Convert.ToBase64String(File.ReadAllBytes(path));
            string chm = Path.Combine(caches, "chm.db"), plain = Path.Combine(caches, "plain.db");

            MatchBuild.SetCacheAside(profile, Plain);
            Check(!Directory.Exists(profile), "no cache yet: nothing happens");
            Directory.CreateDirectory(folder);
            foreach (string name in new[] { "Civ5CoreDatabase.db", "Localization-Merged.db", "../config.ini", "../Saves.Civ5Save" })
                File.WriteAllText(Path.Combine(folder, name), "tableCHM_ in another file");
            string others = Tree(profile);
            File.Copy(plain, cache);
            MatchBuild.SetCacheAside(profile, Plain);
            Check(read(cache) == read(plain) && !File.Exists(aside), "a plain cache stays");
            File.Copy(chm, cache, true);
            MatchBuild.SetCacheAside(profile, Chm);
            Check(read(cache) == read(chm) && !File.Exists(aside), "a CHM match leaves the cache alone");
            using (File.Open(cache, FileMode.Open, FileAccess.ReadWrite, FileShare.None))
                Check((Fails(() => MatchBuild.SetCacheAside(profile, Plain)) ?? "").Contains("the match was not started"), "a locked cache stops the match");
            using (File.Open(cache, FileMode.Open, FileAccess.Read, FileShare.Read))
                Check((Fails(() => MatchBuild.SetCacheAside(profile, Plain)) ?? "").Contains("Civ5DebugDatabase.db"), "so does one that can only be read");
            Check(read(cache) == read(chm) && !File.Exists(aside), "and it is still there");
            MatchBuild.SetCacheAside(profile, Plain);
            Check(!File.Exists(cache) && read(aside) == read(chm), "CHM's cache is moved aside");
            MatchBuild.SetCacheAside(profile, Plain);
            Check(read(aside) == read(chm), "a missing cache leaves the copy alone");
            File.WriteAllText(aside, "from an earlier match");
            File.Copy(chm, cache);
            using (File.Open(cache, FileMode.Open, FileAccess.Read, FileShare.Read))
                Fails(() => MatchBuild.SetCacheAside(profile, Plain));
            Check(read(cache) == read(chm) && File.ReadAllText(aside) == "from an earlier match", "a failed move keeps the earlier copy");
            MatchBuild.SetCacheAside(profile, Plain);
            Check(!File.Exists(cache) && read(aside) == read(chm), "a new copy replaces the earlier one");
            File.Move(aside, Path.Combine(caches, "moved.db"));
            Check(Tree(profile) == others, "no other file was touched");
        }

        // GAME ARCHIVE BUILD MISSING PROFILE CACHES. The server in origin.txt offers BUILD. Its eui.json fits "eui 1".
        private static int Main(string[] args)
        {
            Locale.Select(Locale.English);
            string game = args[0], archive = args[1], build = args[2];
            dlc = Path.Combine(game, "Assets", "DLC");
            Put("Expansion2/Expansion2.Civ5Pkg", "official");
            Put("DLC_01/DLC_01.Civ5Pkg", "official");
            Put("HextechMayhem/build-id.txt", "1.0.15");
            Put("HextechMayhem/UI/Old.lua", "the player's own version");
            Put("UI_bc1/InGame/InGame.lua", "eui 1");
            Put("Some Mod/Some.Civ5Pkg", "another mod");
            string before = Tree(dlc);
            var mod = new Dlc(game);

            Check(Fails(() => MatchBuild.Fetch(args[3], archive)).Contains(args[3]), "a missing build is named");
            var release = MatchBuild.Fetch(build, archive);
            Check(release.buildId == build && File.Exists(archive), "download");
            File.AppendAllText(archive, "damage");
            MatchBuild.Fetch(build, archive);
            Check(!mod.ChangePending, "a damaged copy is fetched again");

            mod.InstallMatch(archive, release);
            Check(MatchBuild.Installed(game) == build && mod.ChangePending, "install");
            Check(File.Exists(Path.Combine(dlc, "HextechMayhem", "UI", "ForEui.lua")) &&
                !File.Exists(Path.Combine(dlc, "HextechMayhem", "UI", "ForStock.lua")), "the EUI files, for the EUI they fit");
            Check(!File.Exists(Path.Combine(dlc, "HextechMayhem", "UI", "Old.lua")) &&
                !Directory.Exists(Path.Combine(dlc, "Some Mod")) && Directory.Exists(Path.Combine(dlc, "UI_bc1")) &&
                Directory.Exists(Path.Combine(dlc, "DLC_01")), "other mods are set aside, EUI and official content stay");
            using (File.Open(Path.Combine(dlc, "HextechMayhem", "CvGameCore_Expansion2.dll"), FileMode.Open, FileAccess.Read, FileShare.None))
                Check(true, "nothing holds the game core");
            mod.Recover();
            Check(Tree(dlc) == before && !mod.ChangePending, "everything is back");
            Check(!Directory.GetDirectories(game, "CHM-*").Any(), "no folder of ours is left in the game");

            Put("UI_bc1/InGame/InGame.lua", "eui 2");
            before = Tree(dlc);
            mod.InstallMatch(archive, release);
            Check(!Directory.Exists(Path.Combine(dlc, "UI_bc1")) &&
                File.Exists(Path.Combine(dlc, "HextechMayhem", "UI", "ForStock.lua")), "another EUI version: standard interface");
            // The launcher or the PC stopped here. The next match starts from the player's own mods.
            new Dlc(game).InstallMatch(archive, release);
            Check(MatchBuild.Installed(game) == build, "install after an interrupted match");
            new Dlc(game).Recover();
            Check(Tree(dlc) == before, "everything is back again");

            string wrong = Convert.ToBase64String(Encoding.ASCII.GetBytes(new string('x', 384)));
            Check(Fails(() => mod.InstallMatch(archive, new Updates.Release { buildId = build, signature = wrong })) != null &&
                Tree(dlc) == before, "a wrong signature changes nothing");
            Check(Fails(() => mod.InstallMatch(archive, new Updates.Release { buildId = args[3], signature = release.signature })) != null &&
                Tree(dlc) == before && !mod.ChangePending, "another build's name is refused and undone");
            Cache(args[4], args[5]);
            return 0;
        }
    }
}
