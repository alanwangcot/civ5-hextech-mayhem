// Copyright (c) 2026 Alan Wang
// SPDX-License-Identifier: GPL-3.0-only
// A match build's way into a stand-in game folder and back out again.
using System;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Text;
using System.Threading;
using System.Threading.Tasks;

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

        private static void Manual(string game, string archive, Updates.Release release, bool eui)
        {
            string target = game + (eui ? "-EUI" : "-stock"), download = target + ".zip";
            MatchBuild.Export(archive, release, download, eui);
            string folder = Path.Combine(target, "Assets", "DLC"), mod = Path.Combine(folder, "HextechMayhem");
            using (var zip = new ZipArchive(File.OpenRead(download), ZipArchiveMode.Read))
                foreach (var entry in zip.Entries)
                {
                    Check(entry.FullName.StartsWith("HextechMayhem/", StringComparison.Ordinal), "one top-level folder");
                    string file = Path.Combine(folder, entry.FullName.Replace('/', Path.DirectorySeparatorChar));
                    Directory.CreateDirectory(Path.GetDirectoryName(file));
                    using (var source = entry.Open())
                    using (var output = File.Create(file)) source.CopyTo(output);
                }
            Check(!File.Exists(Path.Combine(mod, MatchFolders.Marker)) && new MatchFolders(target).ManualInstall &&
                MatchBuild.Installed(target) == release.buildId, "manual folder recognized without automatic cleanup");
            Check(File.Exists(Path.Combine(mod, "UI", "ForEui.lua")) == eui &&
                File.Exists(Path.Combine(mod, "UI", "ForStock.lua")) != eui, "only selected interface");
            if (eui)
            {
                Check(Fails(() => MatchBuild.VerifyInstalled(target, archive, release)) != null, "EUI requires UI_bc1");
                Directory.CreateDirectory(Path.Combine(folder, "UI_bc1", "InGame"));
                File.WriteAllText(Path.Combine(folder, "UI_bc1", "InGame", "InGame.lua"), "eui 1");
            }
            string before = Tree(target);
            var dlc = new Dlc(target);
#if !CHM_DEV
            Check(dlc.Current == release.buildId, "manual installation is also the local Play version");
#endif
            dlc.Recover();
            dlc.RestoreNormal();
            // The core may be read, but the launcher cannot obtain an exclusive write lock.
            using (File.Open(Path.Combine(mod, "CvGameCore_Expansion2.dll"), FileMode.Open, FileAccess.Read, FileShare.Read))
                MatchBuild.VerifyInstalled(target, archive, release);
            Check(!dlc.CanRestoreMatch && !dlc.ChangePending && Tree(target) == before && Fails(() => dlc.InstallMatch(archive, release, true)) != null &&
                Tree(target) == before, "no recovery, reinstallation or write to manual folders");
            string extra = Path.Combine(mod, "UI", "Old.lua");
            File.WriteAllText(extra, "another version");
            Check(Fails(() => MatchBuild.VerifyInstalled(target, archive, release)) != null, "old overlay is detected");
            File.Move(extra, target + "-leftover.lua");
            File.AppendAllText(Path.Combine(mod, "CvGameCore_Expansion2.dll"), "changed");
            Check(Fails(() => MatchBuild.VerifyInstalled(target, archive, release)) != null, "incomplete manual install is rejected");
            string wrong = Convert.ToBase64String(Encoding.ASCII.GetBytes(new string('x', 384)));
            long size = new FileInfo(download).Length;
            Check(Fails(() => MatchBuild.Export(archive, new Updates.Release { buildId = release.buildId, signature = wrong },
                download, eui)) != null && new FileInfo(download).Length == size, "bad signature leaves the original ZIP in place");
        }

        // A failed operation can restart in a fresh elevated process. Exercise each filesystem state
        // with a new Dlc, without requiring administrator privileges or starting Steam.
        private static void Recovery(string game, string archive, Updates.Release release)
        {
            dlc = Path.Combine(game, "Assets", "DLC");
            Put("HextechMayhem/CHM.Civ5Pkg", "<Package><GUID>{D44C5353-E6D0-402A-A6B7-4E4DC88A4C51}</GUID></Package>");
            Put("HextechMayhem/build-id.txt", "1.0.24");
            Put("HextechMayhem/CvGameCore_Expansion2.dll", "standalone");
            Put("HextechMayhem/CHM_Gameplay.sql", "old rules");
            Put("HextechMayhem/.chm-launcher-installed", "1.0.24");
            Put("HextechMayhem/UI/Mine.lua", "my original mod");
            Put("UI_bc1/InGame/InGame.lua", "eui 1");
            Put("Some Mod/Some.Civ5Pkg", "a personal mod");
            string before = Tree(dlc);
            var mod = new Dlc(game);
            string profile = Path.Combine(game, "test-profile");
            Check(mod.Current == "1.0.24", "the existing Beta remains launchable before upgrading");
            mod.InstallMatch(archive, release, true);
            mod = new Dlc(game);
            mod.Recover();
#if CHM_DEV
            Check(mod.Current == "1.0.24", "the developer channel still tracks its own mod");
#else
            Check(mod.Current == release.buildId && mod.PatchNotesFile == Path.Combine(dlc, "HextechMayhem", PatchNotes.FileName),
                "a restart picks up the installed game and its own patch notes");
            string started = null;
            mod.StartInstalledMatch(profile, mod.Current, build => { started = build; return Task.FromResult(0); },
                () => { throw new Exception("unexpected restore"); }).GetAwaiter().GetResult();
            Check(started == release.buildId && mod.Current == started && mod.CanRestoreMatch && !mod.ChangePending,
                "local Play uses the retained room build and keeps the original mods set aside");
#endif
            string retained = Tree(dlc);
            var wrong = new Updates.Release { buildId = "other-mp-probe", signature = release.signature };
            Check(Fails(() => mod.InstallMatch(archive, wrong, true)) != null && Tree(dlc) == retained,
                "a mismatched update leaves the installed game intact");
            Put("UI_bc1/InGame/InGame.lua", "different EUI");
            string changed = Tree(dlc);
            Check(Fails(() => MatchBuild.VerifyInstalled(game, archive, release)) != null && changed == Tree(dlc),
                  "incompatible EUI is detected without touching the running game");
            Put("UI_bc1/InGame/InGame.lua", "eui 1");
            Put("New Mod/Extra.Civ5Pkg", "another package");
            Check(Fails(() => MatchBuild.VerifyInstalled(game, archive, release)) != null, "new conflicting DLC is detected");
            Directory.Move(Path.Combine(dlc, "New Mod"), Path.Combine(game, "New Mod"));
            MatchBuild.VerifyInstalled(game, archive, release);
            string package = Path.Combine(dlc, "HextechMayhem");
            File.Move(Path.Combine(package, "build-id.txt"), Path.Combine(game, "missing-id.txt"));
            Check(MatchBuild.Installed(game) == null && mod.CanRestoreMatch, "a missing build ID still allows restoration");
            Directory.Move(package, Path.Combine(game, "CHM-Match-Removed"));
            Check(!new MatchFolders(game).Retained && new Dlc(game).CanRestoreMatch, "an interrupted restore is retryable");
            new Dlc(game).RestoreNormal();
            Check(mod.Current == "1.0.24" && !new Dlc(game).CanRestoreMatch && Tree(dlc) == before, "a retry restores all personal folders");

            Func<Task> recover = () => Task.Run(() => new Dlc(game).Recover());
            Func<string, Task> fail = build => { throw new IOException("Steam failed"); };
            Action start = () => mod.StartInstalledMatch(profile, release.buildId, fail, recover).GetAwaiter().GetResult();
            mod.InstallMatch(archive, release, false);
            if (release.buildId.EndsWith("-bnw-mp-probe", StringComparison.Ordinal))
            {
                string folder = Path.Combine(profile, "cache");
                Directory.CreateDirectory(folder);
                using (File.Create(Path.Combine(folder, "Civ5DebugDatabase.db")))
                    Check((Fails(start) ?? "").Contains("Civ5DebugDatabase.db") && Tree(dlc) == before,
                        "locked cache restores temporary mods before Steam is called");
                mod.InstallMatch(archive, release, false);
            }
            Check(Fails(start) == "Steam failed" && Tree(dlc) == before, "Steam failure restores a temporary install");
            mod.InstallMatch(archive, release, true);
            Check(Fails(start) == "Steam failed" && new MatchFolders(game).Retained, "persistent install survives a launch failure");
            mod.RestoreNormal();
        }

        // The local website fixture supplies rooms A and B on the same build and C on a different one.
        // A waiting copy of this executable stands in for the open Civ V menu.
        private static void Rooms(string profile, string build, string nextBuild)
        {
            Func<string, RoomPlay> room = code => {
                var enter = new RoomPlay(Updates.Site, profile, "unused");
                enter.Follow(code);
                Check(enter.Needs() == (code == "C" ? nextBuild : build), "invitation for room " + code);
                return enter;
            };
            var active = room("A");
            using (var game = Process.Start(new ProcessStartInfo(typeof(MatchBuildTest).Assembly.Location, "--menu") {
                UseShellExecute = false, CreateNoWindow = true, RedirectStandardInput = true
            }))
            {
                var loop = Task.Run(() => active.Play(game, build));
                try
                {
                    Check(SpinWait.SpinUntil(() => File.Exists(RoomData.FileIn(profile)), 5000), "game menu is following the launcher");
                    active.SwitchTo(room("B"));
                    Check(active.Follows("B") && !active.WrongBuild && !loop.IsCompleted, "same process follows B");
                    active.SwitchTo(room("C"));
                    Check(active.Follows("C") && active.WrongBuild && !loop.IsCompleted, "different core requires a restart");
                    active.SwitchTo(room("A"));
                    Check(active.Follows("A") && !active.WrongBuild && !loop.IsCompleted, "the first build still works in this process");
                }
                finally
                {
                    game.StandardInput.Close();
                    Check(loop.Wait(10000), "room follower exits with the game");
                }
            }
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
            if (args.Length == 1 && args[0] == "--menu") { Console.ReadLine(); return 0; }
            Locale.Select(Locale.English);
            // --recovery EMPTY_GAME SIGNED_ARCHIVE MANIFEST exercises restoration and verification offline.
            if (args.Length == 4 && args[0] == "--recovery")
            {
                var fixture = Updates.Json.Deserialize<Updates.Release>(File.ReadAllText(args[3]));
                Recovery(args[1], args[2], fixture);
                Manual(args[1], args[2], fixture, false);
                Manual(args[1], args[2], fixture, true);
                return 0;
            }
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
            Check(RoomLink.Package("chm://package/" + build) == build &&
                RoomLink.Package("chm://package/other/" + build) == null &&
                RoomLink.Package("chm://package/" + build + "?x") == null && RoomLink.Code("chm://package/" + build) == null,
                "a history link accepts just the multiplayer build");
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

            mod.InstallMatch(archive, release, true);
            var reopened = new Dlc(game);
            reopened.Recover();
            Check(!reopened.ChangePending && MatchBuild.Installed(game) == build && new MatchFolders(game).Retained,
                "normal launcher restart keeps a persistent match build");
            MatchBuild.VerifyInstalled(game, archive, release);
            if (args.Length > 6)
            {
                Check(MatchBuild.Latest("chm") == build && MatchBuild.Latest("bnw") == args[6], "current multiplayer builds");
                Rooms(game + "-menu", build, args[6]);
                var newer = MatchBuild.Fetch(args[6], archive + ".bnw.zip");
                reopened.InstallMatch(archive + ".bnw.zip", newer, true);
                Check(MatchBuild.Installed(game) == args[6] && !reopened.ChangePending, "different managed build replaces a retained build");
                MatchBuild.VerifyInstalled(game, archive + ".bnw.zip", newer);
            }
            reopened.RestoreNormal();
            Check(!reopened.ChangePending && Tree(dlc) == before, "the original mods are restored on explicit request");
            Manual(game, archive, release, false);
            Manual(game, archive, release, true);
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
