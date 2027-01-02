// Copyright (c) 2026 Alan Wang
// New rooms share the current multiplayer build. A resumed room names its original build.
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

        internal static bool OlderBeta(string candidate, string installed)
        {
            return Updates.IsOlder(VersionNames.ReleaseId(candidate), VersionNames.ReleaseId(installed));
        }

        internal static string Folder(string root, string name) { return Path.Combine(root, "Assets", "DLC", name); }

        /// <summary>The match build in the game folder now, or null.</summary>
        internal static string Installed(string root)
        {
            string package = Folder(root, "HextechMayhem"), id = Path.Combine(package, "build-id.txt");
            if (!File.Exists(id) || !File.Exists(Path.Combine(package, "CvGameCore_Expansion2.dll")) ||
                !(File.Exists(Path.Combine(package, MatchFolders.Marker)) || File.Exists(Path.Combine(package, MatchFolders.Manual)))) return null;
            string build = File.ReadAllText(id).Trim();
            return IsBuild(build) ? build : null;
        }

        /// <summary>Get the signed package, or use the copy from an earlier match.</summary>
        internal static Updates.Release Fetch(string build, string archive, string[] saved = null)
        {
            if (!IsBuild(build)) throw new InvalidDataException(Locale.Text("对局版本号无效。"));
            // Both launcher editions play the same rooms and use the same signed package.
            string route = "/chm/releases/CHM-Match-" + build;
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

        internal static void Verify(string archive, Updates.Release release)
        {
            // Check the identity inside the signed ZIP as well as the signature on it.
            using (Signed(archive, release)) { }
        }

        /// <summary>Set the player's own mods aside and put the match build in their place.</summary>
        internal static void Install(string root, string archive, Updates.Release release, bool keep = false)
        {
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
                // Only a complete installation can be kept. Interrupted installs recover on the next launch.
                if (keep) File.WriteAllText(Path.Combine(package, MatchFolders.Keep), eui ? "eui" : "stock");
            }
            catch
            {
                folders.Restore();
                throw;
            }
        }

        internal static string Latest(string rules)
        {
            var request = WebRequest.CreateHttp(new Uri(Updates.Site, "/api/builds"));
            request.Timeout = request.ReadWriteTimeout = 12000;
            request.AllowAutoRedirect = false;
            request.Headers[HttpRequestHeader.CacheControl] = "no-cache";
            using (var response = request.GetResponse())
            using (var reader = new StreamReader(response.GetResponseStream(), Encoding.UTF8))
            {
                var releases = Updates.Json.Deserialize<Dictionary<string, string>>(reader.ReadToEnd());
                string build;
                if (releases == null || !releases.TryGetValue(rules, out build) || !IsBuild(build) ||
                    (rules == "bnw") != build.EndsWith("-bnw-mp-probe", StringComparison.Ordinal))
                    throw new InvalidDataException(Locale.Text("对局版本号无效。"));
                return build;
            }
        }

        // Read the verified file handle through to the last entry, even when the destination is elsewhere.
        private static ZipArchive Signed(string archive, Updates.Release release)
        {
            var input = File.OpenRead(archive);
            try
            {
                Updates.VerifySignature(input, release.signature);
                input.Position = 0;
                var zip = new ZipArchive(input, ZipArchiveMode.Read);
                var id = zip.GetEntry("common/build-id.txt");
                if (id == null || zip.GetEntry("common/CvGameCore_Expansion2.dll") == null)
                    throw new InvalidDataException(Locale.Text("包内 Build ID 与发布版本不符，或缺少必需文件。"));
                using (var reader = new StreamReader(id.Open()))
                    if (reader.ReadToEnd().Trim() != release.buildId)
                        throw new InvalidDataException(Locale.Text("包内 Build ID 与发布版本不符，或缺少必需文件。"));
                return zip;
            }
            catch { input.Dispose(); throw; }
        }

        private static IEnumerable<ZipArchiveEntry> Files(ZipArchive zip, string ui)
        {
            return zip.Entries.Where(entry => entry.Name != "" && (entry.FullName.StartsWith("common/", StringComparison.Ordinal) ||
                entry.FullName.StartsWith(ui + "/", StringComparison.Ordinal)));
        }

        // A manual installation is owned by the player. It never gets the automatic recovery marker.
        internal static void Export(string archive, Updates.Release release, string destination, bool eui)
        {
            string ui = eui ? "eui" : "stock", draft = destination + "." + Guid.NewGuid().ToString("N") + ".partial";
            try
            {
                using (var zip = Signed(archive, release))
                using (var output = new ZipArchive(File.Open(draft, FileMode.CreateNew, FileAccess.Write), ZipArchiveMode.Create))
                {
                    foreach (var entry in Files(zip, ui))
                    {
                        string name = entry.FullName.Substring(entry.FullName.IndexOf('/') + 1);
                        if (name == MatchFolders.Marker || name == MatchFolders.Keep || name == MatchFolders.Manual ||
                            name.StartsWith("/", StringComparison.Ordinal) || name.IndexOfAny(new[] { '\\', ':' }) >= 0 ||
                            name.Split('/').Contains("..")) throw new InvalidDataException(Locale.Text("更新包含无效路径。"));
                        using (var input = entry.Open())
                        using (var file = output.CreateEntry("HextechMayhem/" + name).Open()) input.CopyTo(file);
                    }
                    using (var marker = new StreamWriter(output.CreateEntry("HextechMayhem/" + MatchFolders.Manual).Open()))
                        marker.Write(ui);
                }
                if (File.Exists(destination)) File.Replace(draft, destination, null);
                else File.Move(draft, destination);
            }
            finally { File.Delete(draft); }
        }

        // Verification never writes into the game folder. Check contents against the signed distribution.
        internal static void VerifyInstalled(string root, string archive, Updates.Release release)
        {
            string folder = Folder(root, "HextechMayhem");
            var folders = new MatchFolders(root);
            if (Installed(root) != release.buildId || !(folders.ManualInstall || folders.Retained))
                throw new InvalidOperationException(Locale.Text("请先安装版本 {0}。", Brand.DisplayBuild(release.buildId)));
            if (folders.ManualInstall && folders.Pending)
                throw new IOException(Locale.Text("请先将手动安装的对局模组移出 Assets/DLC。"));
            string ui = File.ReadAllText(Path.Combine(folder, folders.ManualInstall ? MatchFolders.Manual : MatchFolders.Keep)).Trim();
            if (ui != "stock" && ui != "eui") throw new InvalidDataException(Locale.Text("对局界面版本无效。"));
            string eui = Folder(root, Eui);
            if (ui == "eui" ? !FitsEui(archive, eui) : Directory.Exists(eui))
                throw new InvalidOperationException(Locale.Text("EUI 版需要匹配的 UI_bc1。使用原版界面时，请将 UI_bc1 移出 Assets/DLC。"));
            foreach (string path in Directory.GetDirectories(Path.GetDirectoryName(folder)))
            {
                string name = Path.GetFileName(path);
                if (!Official.IsMatch(name) && !name.Equals("HextechMayhem", StringComparison.OrdinalIgnoreCase) &&
                    !name.Equals(Eui, StringComparison.OrdinalIgnoreCase) &&
                    Directory.EnumerateFiles(path, "*.Civ5Pkg", SearchOption.AllDirectories).Any())
                    throw new InvalidOperationException(Locale.Text("请先将冲突的模组移出 Assets/DLC：{0}", name));
            }
            using (var zip = Signed(archive, release))
            using (var sha = SHA256.Create())
            {
                var contents = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
                foreach (var entry in Files(zip, ui))
                {
                    string name = entry.FullName.Substring(entry.FullName.IndexOf('/') + 1);
                    string path = Path.Combine(folder, name.Replace('/', Path.DirectorySeparatorChar));
                    contents.Add(path);
                    bool matches = false;
                    if (File.Exists(path))
                        using (var installed = File.OpenRead(path))
                        using (var source = entry.Open())
                            matches = installed.Length == entry.Length && sha.ComputeHash(installed).SequenceEqual(sha.ComputeHash(source));
                    if (!matches) throw new InvalidDataException(Locale.Text("对局模组文件缺失或不匹配：{0}", name));
                }
                // Old Lua and XML files can override the selected interface after extracting onto an older mod.
                foreach (var path in Directory.EnumerateFiles(folder, "*", SearchOption.AllDirectories))
                    if (!contents.Contains(path) && Regex.IsMatch(path, @"\.(lua|xml|dll|sql|Civ5Pkg)$", RegexOptions.IgnoreCase))
                        throw new InvalidDataException(Locale.Text("对局模组文件缺失或不匹配：{0}", path.Substring(folder.Length + 1)));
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
        // After moving a managed package out of DLC, an elevated retry may see only the aside folder.
        internal bool CanRestoreMatch
        {
            get
            {
                var folders = new MatchFolders(Root);
                return !folders.ManualInstall && folders.Pending;
            }
        }

        public void RestoreNormal()
        {
            if (CanRestoreMatch) using (Lock()) RecoverSwap();
        }

        internal async Task StartInstalledMatch(string profile, string build, Func<string, Task> launch, Func<Task> recover)
        {
            Exception failure;
            try
            {
                await Task.Run(() => MatchBuild.SetCacheAside(profile, build));
                await launch(build);
                return;
            }
            catch (Exception error) { failure = error; }

            // The launcher targets C# 5, so async recovery runs outside the catch clause.
            if (CanRestoreMatch && ChangePending)
                using (var game = Steam.GameProcess(Root))
                    if (game == null) await recover();
            System.Runtime.ExceptionServices.ExceptionDispatchInfo.Capture(failure).Throw();
        }

        internal void InstallMatch(string archive, Updates.Release release, bool keep = false, bool migrateLegacy = false)
        {
            // Verify before moving an existing Beta or uninstalling a legacy MSI, including on elevated retry.
            MatchBuild.Verify(archive, release);
            using (Lock(migrateLegacy))
            {
                RecoverSwap();
                if (migrateLegacy) MigrateLegacy();
                MatchBuild.Install(Root, archive, release, keep);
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

        private string MatchArchive(string build) { return Path.Combine(data, "matches", build + ".zip"); }

        private async Task<Updates.Release> DownloadMatch(string build)
        {
            string archive = MatchArchive(build);
            SetStatus("正在获取版本 {0}…", Brand.DisplayBuild(build));
            Updates.Release release = null;
            await Task.Run(() => WindowsAccess.During("下载对局版本", () =>
                release = MatchBuild.Fetch(build, archive, Updates.SavedPackages(data).ToArray())));
            WindowsAccess.During("整理对局版本缓存", () => {
                File.SetLastWriteTimeUtc(archive, DateTime.UtcNow);
                foreach (string old in Directory.GetFiles(Path.GetDirectoryName(archive), "*.zip"))
                    if (File.GetLastWriteTimeUtc(old) < DateTime.UtcNow.AddDays(-30)) File.Delete(old);
            });
            return release;
        }

        private async Task<string> ResolveMatch(string selection, bool installing = false)
        {
            if (selection == "bnw" || selection == "chm")
            {
                SetStatus("正在检查模组更新…");
                try
                {
                    string build = await Task.Run(() => MatchBuild.Latest(selection));
                    if (selection == "chm")
                    {
                        state.matchLatest = build;
#if !CHM_DEV
                        latest = build;
                        // Only the default update channel is monotonic. A resumed room or
                        // archived save can explicitly request its older, exact package.
                        if (installing && MatchBuild.OlderBeta(build, dlc.Current))
                            throw new InvalidOperationException(Locale.Text("发布源当前版本较早。可使用当前版本启动。"));
#endif
                    }
                    else state.bnwLatest = build;
                    return build;
                }
                catch (WebException error) { throw new IOException(Locale.Text("无法连接对战网站。"), error); }
            }
            if (!MatchBuild.IsBuild(selection)) throw new InvalidOperationException(Locale.Text("对局版本号无效。"));
            return selection;
        }

        private async Task ExportMatch(string selection, bool eui)
        {
            string build = await ResolveMatch(selection);
            using (var dialog = new SaveFileDialog {
                FileName = "HextechMayhem-" + build + (eui ? "-EUI.zip" : "-Stock.zip"),
                Filter = Locale.Text("ZIP 文件|*.zip"), DefaultExt = "zip", OverwritePrompt = true
            })
            {
                if (dialog.ShowDialog(this) != DialogResult.OK) { SetStatus("已取消下载。"); return; }
                string path = dialog.FileName;
                var release = await DownloadMatch(build);
                SetStatus("正在准备手动安装包…");
                await Task.Run(() => WindowsAccess.During("写入对局模组 ZIP", () =>
                    MatchBuild.Export(MatchArchive(build), release, path, eui)));
                SetStatus("已保存 {0}。将压缩包中的 HextechMayhem 文件夹解压到 Assets/DLC。", path);
            }
        }

        private async Task CheckLatestMatch(string selection)
        {
            string build = await ResolveMatch(selection);
            SetStatus(state.matchInstalled == build ? "已安装 {0}。" : "可下载版本 {0}。", Brand.DisplayBuild(build));
        }

        private async Task CheckMatch(string selection)
        {
            string build = await ResolveMatch(selection);
            var release = await DownloadMatch(build);
            await Task.Run(() => MatchBuild.VerifyInstalled(dlc.Root, MatchArchive(build), release));
            SetStatus("模组已验证：{0}", Brand.DisplayBuild(build));
        }

        // A matching build ID alone cannot tell whether EUI or other loaded mods changed between launches.
        private async Task VerifyForLaunch(string build)
        {
            try { await CheckMatch(build); }
            catch (Exception error)
            {
                if (error is IOException || error is InvalidDataException || error is InvalidOperationException)
                    OfferMatch(build);
                throw;
            }
        }

#if CHM_DEV
        private async Task KeepMatch(bool keep)
        {
            if (!keep && dlc.CanRestoreMatch) await RestoreMatch();
            settings.keepMatch = keep;
            SaveSettings();
            SetStatus(keep ? "联机模组会保留在电脑上。" : "退出文明 5 时会恢复原来的 Mod。");
        }
#else
        private async Task InstallBeta(string selection)
        {
            string build = await ResolveMatch(selection, true);
            if (await PrepareMatch(build, false))
                SetStatus("已安装 {0}。", Brand.DisplayBuild(build));
        }
#endif

        private async Task RestoreMatch()
        {
            Steam.RequireGameClosed(dlc.Root);
            await PerformChange("--restore-match");
            SetStatus("已恢复你原来的 Mod。");
        }

        // Installation errors point to the manual ZIP for this room, including an older resumed game.
        private void OfferMatch(string build)
        {
            ShowAgain();
            state.matchRequested = build;
            state.matchPrompt++;
            RefreshControls();
        }

        private async Task StartMultiplayer(string selection)
        {
            string build = await ResolveMatch(selection, true);
            using (var game = Steam.GameProcess(dlc.Root))
            {
                if (game != null)
                {
                    if (MatchBuild.Installed(dlc.Root) == build)
                    {
                        if (room == null && !playing) await VerifyForLaunch(build);
                        Steam.Show(game);
                        return;
                    }
                    if (!await CloseGame()) return;
                }
            }
            await StartMatch(build);
            if (!playing) await GiveModsBack();
        }

        private async Task StartMatch(string build)
        {
            if (await PrepareMatch(build, true))
                await dlc.StartInstalledMatch(GameDiagnostics.Profile, build, StartGame, GiveModsBack);
        }

        // The settings page and a room invitation install the very same signed game.
        private async Task<bool> PrepareMatch(string build, bool launch)
        {
            Steam.RequireGameClosed(dlc.Root);
            var folders = new MatchFolders(dlc.Root);
            state.matchRequested = build;
            bool manual = folders.ManualInstall;
            if (manual && MatchBuild.Installed(dlc.Root) != build)
            {
                OfferMatch(build);
                throw new InvalidOperationException(Locale.Text("请先安装版本 {0}。", Brand.DisplayBuild(build)));
            }
            if (launch) PrepareGameStart();
            if (manual || launch && state.keepMatch && folders.Retained && MatchBuild.Installed(dlc.Root) == build)
            {
                await VerifyForLaunch(build);
            }
            else
            {
                try
                {
                    await PerformChange("--recover");
                    var release = await DownloadMatch(build);
                    bool migrate = Steam.HasLegacyMsi();
                    if (migrate && !ConfirmLegacyMigration()) return false;
                    if (state.keepMatch) SetStatus("正在安装 {0}。原来的 Mod 会保留，随时可以恢复。", Brand.DisplayBuild(build));
                    else SetStatus("正在安装对局版本。你的 Mod 会先移到一旁，游戏结束后恢复。");
                    string eui = MatchBuild.Folder(dlc.Root, MatchBuild.Eui);
                    bool hadEui = Directory.Exists(eui);
                    var args = new List<string> { MatchArchive(build), release.buildId, release.signature };
                    if (state.keepMatch) args.Add("--keep");
                    if (migrate) args.Add("--migrate-msi");
                    await PerformChange("--install-match", args.ToArray());
                    if (hadEui && !Directory.Exists(eui))
                        MessageBox.Show(this, Locale.Text("当前 EUI 版本不匹配，将使用原版界面。恢复原来的 Mod 时会一并恢复 EUI。"),
                            Locale.Text(Brand.Name), MessageBoxButtons.OK, MessageBoxIcon.Information);
                }
                catch (Exception error)
                {
                    if (error is IOException || error is UnauthorizedAccessException || error is InvalidOperationException)
                        OfferMatch(build);
                    throw;
                }
            }
            return true;
        }

        private async Task GiveModsBack()
        {
            if (!dlc.ChangePending) return;
            // Only a temporary or incomplete installation needs recovery after a game.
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
