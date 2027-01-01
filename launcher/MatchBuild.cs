// Copyright (c) 2026 Alan Wang
// A room runs one exact build. Fetch it through the signed release path, play
// it in the normal Civ V, then give the player's own mods back. The build in
// latest.json, which everyone else plays, is never replaced by this.
#if CHM_ROOMS
using System;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Net;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace ChmLauncher
{
    internal static class MatchBuild
    {
        internal const string Eui = "UI_bc1";
        // Every other folder in DLC is a mod. It could bring its own game core.
        private static readonly Regex Official = new Regex(@"\A(DLC_.+|Expansion2?|Shared|Tablet)\z", RegexOptions.IgnoreCase);

        internal static bool IsBuild(string build)
        {
            return Regex.IsMatch(build ?? "", @"\A[A-Za-z0-9._-]{1,80}-mp-probe\z");
        }

        internal static string Folder(string root, string name) { return Path.Combine(root, "Assets", "DLC", name); }

        /// <summary>The match build in the game folder now, or null.</summary>
        internal static string Installed(string root)
        {
            string package = Folder(root, "HextechMayhem"), id = Path.Combine(package, "build-id.txt");
            return File.Exists(Path.Combine(package, MatchFolders.Marker)) && File.Exists(id) ? File.ReadAllText(id).Trim() : null;
        }

        /// <summary>Get the signed package, or use the copy from an earlier match.</summary>
        internal static Updates.Release Fetch(string build, string archive, string[] saved = null)
        {
            string route = Brand.Route + "/releases/CHM-Match-" + build;
            Updates.Release release;
            try { release = Updates.ReadManifest<Updates.Release>(route + ".json"); }
            catch (WebException error)
            {
                var response = error.Response as HttpWebResponse;
                if (response == null || response.StatusCode != HttpStatusCode.NotFound) throw;
                throw new InvalidOperationException(Locale.Text("下载服务器上还没有这场对局的版本 {0}。请告诉管理员。", build));
            }
            if (release == null || release.buildId != build || String.IsNullOrEmpty(release.signature))
                throw new InvalidDataException(Locale.Text("发布服务器返回的更新清单无效。"));
            if (File.Exists(archive))
            {
                try { Verify(archive, release); return release; }
                catch (InvalidDataException) { File.Delete(archive); }
            }
            Directory.CreateDirectory(Path.GetDirectoryName(archive));
            string draft = archive + ".partial";
            try
            {
                Updates.DownloadPackage(route + ".zip", draft, saved, release.signature);
                Verify(draft, release);
                File.Move(draft, archive);
            }
            finally { File.Delete(draft); }
            return release;
        }

        private static void Verify(string archive, Updates.Release release)
        {
            using (var input = File.OpenRead(archive)) Updates.VerifySignature(input, release.signature);
        }

        /// <summary>Set the player's own mods aside and put the match build in their place.</summary>
        internal static void Install(string root, string archive, Updates.Release release)
        {
            Verify(archive, release);
            string dlc = Path.Combine(root, "Assets", "DLC"), package = Folder(root, "HextechMayhem");
            bool eui = FitsEui(archive, Folder(root, Eui));
            var folders = new MatchFolders(root);
            var aside = Directory.GetDirectories(dlc).Select(Path.GetFileName).Where(name => !Official.IsMatch(name) &&
                !name.Equals("HextechMayhem", StringComparison.OrdinalIgnoreCase) &&
                !(eui && name.Equals(Eui, StringComparison.OrdinalIgnoreCase))).ToArray();
            try
            {
                folders.Install(aside);
                Updates.ExtractFolder(archive, release, package, "common/");
                Updates.ExtractFolder(archive, release, package, eui ? "eui/" : "stock/");
                if (Installed(root) != release.buildId)
                    throw new InvalidDataException(Locale.Text("包内 Build ID 与发布版本不符，或缺少必需文件。"));
            }
            catch
            {
                folders.Restore();
                throw;
            }
        }

        // The package replaces some EUI files, so it fits only the EUI version it
        // was made from. With any other version the match uses the standard interface.
        private static bool FitsEui(string archive, string eui)
        {
            if (!Directory.Exists(eui)) return false;
            using (var zip = ZipFile(archive))
            using (var reader = new StreamReader(zip.GetEntry("eui.json").Open(), Encoding.UTF8))
            using (var sha = SHA256.Create())
                foreach (var file in Updates.Json.Deserialize<Dictionary<string, string>>(reader.ReadToEnd()))
                {
                    string path = Path.Combine(eui, file.Key.Replace('/', Path.DirectorySeparatorChar));
                    if (!File.Exists(path)) return false;
                    using (var input = File.OpenRead(path))
                        if (BitConverter.ToString(sha.ComputeHash(input)).Replace("-", "").ToLowerInvariant() != file.Value) return false;
                }
            return true;
        }

        private static ZipArchive ZipFile(string archive) { return new ZipArchive(File.OpenRead(archive), ZipArchiveMode.Read); }

        /// <summary>
        /// Civ V keeps its merged rules between starts, and CHM adds its tables to them. The core for
        /// plain Brave New World refuses to start with those. CHM's own core adds them again when missing.
        /// </summary>
        internal static void SetCacheAside(string profile, string build)
        {
            if (!build.EndsWith("-bnw-mp-probe", StringComparison.Ordinal)) return;
            string cache = Path.Combine(profile, "cache", "Civ5DebugDatabase.db"), aside = cache + ".chm-aside";
            if (!File.Exists(cache)) return;
            try
            {
                // SQLite lists every table as the word "table" followed by its name.
                string bytes = Encoding.GetEncoding(28591).GetString(File.ReadAllBytes(cache));
                if (bytes.IndexOf("tableCHM_", StringComparison.Ordinal) < 0) return;
                if (File.Exists(aside)) File.Replace(cache, aside, null);
                else File.Move(cache, aside);
            }
            catch (Exception error)
            {
                if (!(error is IOException) && !(error is UnauthorizedAccessException)) throw;
                throw new IOException(Locale.Text("无法移开文明 5 的缓存文件 {0}，所以没有开始对局。请关闭正在使用它的程序，再从网站重新点击“打开游戏”。",
                    "cache\\Civ5DebugDatabase.db"), error);
            }
        }

        /// <summary>Civ V and virus scanners can hold the game core for a moment after the game closes.</summary>
        internal static void WaitUntilFree(string root)
        {
            string core = Path.Combine(Folder(root, "HextechMayhem"), "CvGameCore_Expansion2.dll");
            for (int i = 0; i < 40 && File.Exists(core); ++i)
            {
                try { using (File.Open(core, FileMode.Open, FileAccess.Read, FileShare.None)) return; }
                catch (IOException) { Thread.Sleep(500); }
                catch (UnauthorizedAccessException) { Thread.Sleep(500); }
            }
        }
    }

    internal sealed partial class Dlc
    {
        private bool MatchPending { get { return new MatchFolders(Root).Pending; } }

        internal void InstallMatch(string archive, Updates.Release release)
        {
            using (Lock())
            {
                RecoverSwap();
                MatchBuild.Install(Root, archive, release);
            }
        }
    }

    internal sealed partial class Launcher
    {
        // Closing the window must stay possible while the server is still making the map.
        private bool waiting, restoring;
        // A room opened while the launcher was busy, for example twice in a row. Only the last code still works.
        private string queued;

        private async Task<string> WaitForMatch(RoomPlay next)
        {
            waiting = true;
            RefreshControls();
            try
            {
                for (int i = 0; i < 600; ++i)
                {
                    string build = null;
                    try { build = await Task.Run(() => next.Needs()); }
                    catch (WebException) {}  // The website can be away for a moment.
                    // The button was used again somewhere else, or the player has left the room.
                    catch (RoomLink.Refused) { throw new InvalidOperationException(Locale.Text("请在网站上重新点击“打开游戏”。")); }
                    if (MatchBuild.IsBuild(build)) return build;
                    if (i == 2) SetStatus("正在等待服务器准备对局…");
                    await Task.Delay(1000);
                }
            }
            finally
            {
                waiting = false;
                RefreshControls();
            }
            throw new InvalidOperationException(Locale.Text("服务器还没有准备好这场对局。轮到你们时，请在网站上重新点击“打开游戏”。"));
        }

        private async Task StartMatch(string build)
        {
            Steam.RequireGameClosed(dlc.Root);
            await PerformChange("--recover");
            string folder = Path.Combine(data, "matches"), archive = Path.Combine(folder, build + ".zip");
            SetStatus("正在下载对局版本 {0}…", build);
            Updates.Release release = null;
            await Task.Run(() => WindowsAccess.During("下载对局版本", () =>
                release = MatchBuild.Fetch(build, archive, Updates.SavedPackages(data).ToArray())));
            WindowsAccess.During("整理对局版本缓存", () => {
                File.SetLastWriteTimeUtc(archive, DateTime.UtcNow);
                foreach (string old in Directory.GetFiles(folder, "*.zip"))
                    if (File.GetLastWriteTimeUtc(old) < DateTime.UtcNow.AddDays(-30)) File.Delete(old);
            });
            // The download took a while. Nothing is installed yet, so the player's game stays as it is if this fails.
            Steam.RequireGameClosed(dlc.Root);
            await Task.Run(() => MatchBuild.SetCacheAside(GameDiagnostics.Profile, build));
            SetStatus("正在安装对局版本。你的 Mod 会先移到一旁，游戏结束后恢复。");
            string eui = MatchBuild.Folder(dlc.Root, MatchBuild.Eui);
            bool hadEui = Directory.Exists(eui);
            await PerformChange("--install-match", archive, release.buildId, release.signature);
            if (hadEui && !Directory.Exists(eui))
                MessageBox.Show(this, Locale.Text("这场对局不支持你安装的 EUI 版本，将使用原版界面。游戏结束后会恢复 EUI。"),
                    Locale.Text(Brand.Name), MessageBoxButtons.OK, MessageBoxIcon.Information);
            await StartGame(build);
        }

        private async Task GiveModsBack()
        {
            // Closing the window now would leave the player's mods set aside until the next start.
            restoring = true;
            RefreshControls();
            try
            {
                await Task.Run(() => MatchBuild.WaitUntilFree(dlc.Root));
                await PerformChange("--recover");
            }
            finally { restoring = false; }
            RefreshControls();
        }
    }
}
#endif
