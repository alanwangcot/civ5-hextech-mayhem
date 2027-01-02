using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Net;
using System.Security.Principal;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace ChmLauncher
{
    internal static class WindowsAccess
    {
        internal static bool Denied(Exception error)
        {
            var win = error as Win32Exception;
            return error is UnauthorizedAccessException || error is System.Security.SecurityException ||
                (win != null && win.NativeErrorCode == 5) || error.HResult == unchecked((int)0x80070005);
        }

        internal static string Describe(string step, Exception error)
        {
            return Denied(error) ? Locale.Text("Windows 拒绝了以下操作：{0}。{1}", Locale.Text(step), error.Message)
                                 : error.Message;
        }

        internal static void During(string step, Action action)
        {
            try { action(); }
            catch (Exception error)
            {
                if (!Denied(error)) throw;
                throw new InvalidOperationException(Describe(step, error), error);
            }
        }

        internal static string ModStep(string verb)
        {
            switch (verb)
            {
                case "--restore-match": return "恢复原来的模组目录";
                case "--install-match": return "安装对局版本";
                case "--install": return "安装模组";
                case "--restore": return "恢复上一版模组";
                case "--recover": return "恢复原来的模组目录";
                case "--remove": return "移除模组";
                case "--install-observer": return "安装观战工具";
                case "--remove-observer": return "移除观战工具";
                default: return "更新启动器";
            }
        }
    }

    internal static class Program
    {
        internal const string LauncherMutex = @"Local\HextechMayhemLauncher";

        [STAThread]
        private static int Main(string[] args)
        {
#if CHM_WEB
            WebParts.Register();
#endif
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            bool restarting = args.Length == 1 && args[0] == LauncherUpdate.RestartArgument;
            string room = null;
#if CHM_ROOMS
            // The launcher is also its own network helper, so it stays a single file.
            if (args.Length == 1 && args[0] == "--invite") return GameLink.Main(args);
            if (args.Length == 1) room = RoomLink.Code(args[0]) ?? RoomLink.Package(args[0]);
#endif
            if (args.Length > 0 && !restarting && room == null)
            {
                try
                {
                    Settings.LoadHelperLanguage();
                    if (args[0] == LauncherUpdate.ApplyArgument)
                        LauncherUpdate.Apply(args);
                    else
                        Change(args);
                    return 0;
                }
                catch (Exception error)
                {
                    MessageBox.Show(WindowsAccess.Describe(WindowsAccess.ModStep(args[0]), error), Locale.Text(Brand.Name), MessageBoxButtons.OK, MessageBoxIcon.Warning);
                    return 1;
                }
            }
            using (var mutex = new Mutex(false, LauncherMutex))
            {
                if (!EnterLauncherMutex(mutex, restarting ? 15000 : 0))
                {
#if CHM_ROOMS
                    if (RoomLink.Send(room ?? RoomLink.Reveal)) return 0;
#endif
                    Settings.LoadHelperLanguage();
                    MessageBox.Show(Locale.Text("启动器已经打开。"), Locale.Text(Brand.Name));
                    return 1;
                }
                try
                {
#if CHM_ROOMS
                    Application.Run(new Launcher(room));
#else
                    Application.Run(new Launcher());
#endif
                }
                finally
                {
                    mutex.ReleaseMutex();
                }
            }
            return 0;
        }

        /// <summary>Some players always start the launcher as administrator.</summary>
        internal static bool Elevated
        {
            get
            {
                using (var user = WindowsIdentity.GetCurrent())
                    return new WindowsPrincipal(user).IsInRole(WindowsBuiltInRole.Administrator);
            }
        }

        internal static bool EnterLauncherMutex(Mutex mutex, int waitMilliseconds)
        {
            try { return mutex.WaitOne(waitMilliseconds); }
            catch (AbandonedMutexException) { return true; }
        }

        internal static void Change(string[] args)
        {
            if (args.Length < 2 || !Steam.GameDirectories().Contains(args[1], StringComparer.OrdinalIgnoreCase))
                throw new InvalidOperationException(Locale.Text("找不到对应的 Steam 文明 5 安装。"));
            var dlc = new Dlc(args[1]);
            switch (args[0])
            {
#if CHM_DEV || !CHM_ROOMS
                case "--install":
                    bool migrate = args.Length == 6 && args[5] == "--migrate-msi";
                    if ((args.Length != 5 && !migrate) || !Updates.IsBuild(args[3]))
                        break;
                    dlc.Install(args[2], new Updates.Release { buildId = args[3], signature = args[4] }, migrate);
                    return;
#endif
#if CHM_DEV
                case "--install-observer":
                    if (args.Length != 5 || !Updates.IsBuild(args[3]))
                        break;
                    dlc.InstallObserver(args[2], new Updates.Release { buildId = args[3], signature = args[4] });
                    return;
                case "--remove-observer":
                    if (args.Length != 2)
                        break;
                    dlc.RemoveObserver();
                    return;
#endif
#if CHM_ROOMS
                case "--install-match":
                    bool migrateMatch = args.Length >= 6 && args[args.Length - 1] == "--migrate-msi";
                    int count = args.Length - (migrateMatch ? 1 : 0);
                    bool keep = count == 6 && args[5] == "--keep";
                    if ((!keep && count != 5) || !MatchBuild.IsBuild(args[3])) break;
                    dlc.InstallMatch(args[2], new Updates.Release { buildId = args[3], signature = args[4] }, keep, migrateMatch);
                    return;
                case "--restore-match":
                    if (args.Length != 2) break;
                    dlc.RestoreNormal();
                    return;
#endif
#if CHM_DEV || !CHM_ROOMS
                case "--restore":
                    dlc.Restore();
                    return;
                case "--remove":
                    dlc.Remove();
                    return;
#endif
                case "--recover":
                    dlc.Recover();
                    return;
            }
            throw new InvalidOperationException(Locale.Text("启动器操作参数无效。"));
        }
    }

    internal sealed class Settings
    {
        // Each edition keeps its own pin, downloads and preferences. They share the game folder,
        // so the launcher mutex still allows only one of them to run.
        public static readonly string DataDirectory = Path.Combine(Environment.GetFolderPath(
            Environment.SpecialFolder.LocalApplicationData), "HextechMayhem", Brand.Edition.Length == 0 ? "Launcher" : "LauncherDev");
        public string game { get; set; }
        public string pinnedBuild { get; set; }
        public bool automaticReports { get; set; }
        public bool? keepMatch { get; set; }
        public bool? hangReports { get; set; }
        public string language { get; set; }

        public static Settings Read(string file)
        {
            // Reading a local language preference also works in a launcher without an update feed.
            if (!File.Exists(file)) return new Settings();
            return new System.Web.Script.Serialization.JavaScriptSerializer()
                .Deserialize<Settings>(File.ReadAllText(file)) ?? new Settings();
        }

        public static void LoadHelperLanguage()
        {
            try { Locale.Select(Read(Path.Combine(DataDirectory, "settings.json")).language); }
            catch (ArgumentException) { }
            catch (IOException) { }
            catch (UnauthorizedAccessException) { }
        }
    }

    /// <summary>What the window shows. Only RefreshControls fills it in.</summary>
    internal sealed class LauncherState
    {
        // The commands the player can use now. The window offers these and Command accepts no others.
        public List<string> can = new List<string>();
        public string language, status, launcher, update, updateProblem, edition;
        public string game, installed, installedId, latest, latestId, play, report;
        public string observer { get; set; }  // Only the dev edition manages it.
        // Only with website rooms: waiting for a map, Civ V is open, and it must start again to join.
        public bool waiting { get; set; }
        public bool running { get; set; }
        public bool restart { get; set; }
        public bool busy, playing, problem, pinned, automatic, hangs, retry, elevated;
#if CHM_ROOMS
        public string matchInstalled, matchRequested, matchLatest, bnwLatest;
        public bool matchManual, keepMatch;
        public int matchPrompt;
#endif
    }

    /// <summary>
    /// The launcher's own work. The window is either the web pages in LauncherWeb.cs or,
    /// without Microsoft's WebView2, the small one in LauncherPlain.cs.
    /// </summary>
    internal sealed partial class Launcher : Form
    {
        private readonly string data = Settings.DataDirectory;
        private string Queue { get { return Path.Combine(data, "reports"); } }
        private string HangQueue { get { return Path.Combine(data, "hang-reports"); } }
        private string ManualReports { get { return Path.Combine(data, "manual-reports"); } }
        private string SettingsFile { get { return Path.Combine(data, "settings.json"); } }
        private readonly LauncherState state = new LauncherState();
        private Action show = delegate {};
        private Dlc dlc;
        private Settings settings;
        private string latest;
        private bool busy;
        private bool playing;
        private bool retrying, retryingHangs;
        private LauncherUpdate launcherUpdate;
        private BugReport report;
        private string statusKey = "正在读取 Steam 游戏与发布版本…";
        private object[] statusValues = new object[0];

#if CHM_ROOMS
        public Launcher(string room)
#else
        public Launcher()
#endif
        {
            Settings.LoadHelperLanguage();
            Text = Locale.Text(Brand.Name);
            StartPosition = FormStartPosition.CenterScreen;
            Brand.StyleWindow(this);
            state.elevated = Program.Elevated;
            state.edition = Brand.Edition;
            state.launcher = Brand.Version;
#if CHM_WEB
            if (WebParts.Ready(data))
                CreateWeb();
            else
                CreatePlain(WebParts.Problem);
#else
            CreatePlain();
#endif
            RefreshControls();
            Shown += async delegate {
                await Run(Initialize);
#if CHM_ROOMS
                ReceiveRooms(room);
                LookForGame();
#endif
            };
            FormClosing += delegate(object sender, FormClosingEventArgs args) {
#if CHM_ROOMS
                if ((this.room != null || playing && dlc != null && dlc.ChangePending) &&
                    args.CloseReason == CloseReason.UserClosing)
                {
                    args.Cancel = true;
                    StayForMatch();
                }
                if (busy && !waiting || restoring)
#else
                if (busy)
#endif
                    args.Cancel = true;
            };
            Disposed += delegate {
                if (launcherUpdate != null)
                    launcherUpdate.Dispose();
                englishWordmark.Dispose();
                if (chineseWordmark != null)
                    chineseWordmark.Dispose();
                tips.Dispose();
            };
        }

        /// <summary>Everything a button in the window can ask for.</summary>
        private async void Command(string name, string value = null, bool on = false)
        {
            if (!state.can.Contains(name))
                return;
            try
            {
                switch (name)
                {
#if CHM_ROOMS
                    case "multi": await Run(() => StartMultiplayer(String.IsNullOrEmpty(value) ? "chm" : value)); break;
                    case "mod-check": await Run(() => CheckLatestMatch(value)); break;
#if CHM_DEV
                    case "mod-keep": await Run(() => KeepMatch(on)); break;
#else
                    case "mod-install": await Run(() => InstallBeta(value)); break;
#endif
                    case "mod-stock": case "mod-eui": await Run(() => ExportMatch(state.matchRequested ?? "chm", name == "mod-eui")); break;
                    case "mod-zip": await Run(() => ExportMatch(value, on)); break;
                    case "mod-verify": await Run(() => CheckMatch(value)); break;
                    case "mod-restore":
                        if (MessageBox.Show(this,
                            Locale.Text("恢复原来的 Mod 后，部分较新的存档可能需要重新安装对应版本才能载入。要继续吗？"),
                            Locale.Text("恢复原来的 Mod"), MessageBoxButtons.OKCancel, MessageBoxIcon.Warning,
                            MessageBoxDefaultButton.Button2) == DialogResult.OK)
                            await Run(RestoreMatch);
                        break;
                    case "mod-folder":
                        using (Process.Start(new ProcessStartInfo(Path.Combine(dlc.Root, "Assets", "DLC")) { UseShellExecute = true })) {}
                        break;
#endif
#if CHM_ROOMS && !CHM_DEV
                    case "play": await Run(StartCurrent); break;
                    case "update": await Run(() => InstallBeta("chm")); break;
#else
                    case "play": await Run(() => UpdateLatest(true)); break;
                    case "update": await Run(() => UpdateLatest(false)); break;
                    case "use": await Run(StartCurrent); break;
#endif
                    case "check": await Run(CheckGameUpdate); break;
                    case "folder": ChooseGame(); break;
                    case "copy":
                        Clipboard.SetText(dlc.Current);
                        SetStatus("已复制本机版本 {0}。", dlc.Current);
                        break;
#if CHM_DEV || !CHM_ROOMS
                    case "pin":
                        settings.pinnedBuild = on ? dlc.Current : null;
                        SaveSettings();
                        RefreshControls();
                        break;
                    case "restore": await Run(Restore); break;
                    case "remove": await Run(Remove); break;
#endif
#if CHM_DEV
                    case "observer": await Run(InstallObserver); break;
                    case "observer-remove": await Run(RemoveObserver); break;
#endif
                    case "report": await Run(PrepareReport); break;
                    case "report-send": await Run(() => SendReport(value, on)); break;
                    case "report-save": SaveReport(value, on); break;
                    case "report-close": CloseReport(); break;
                    case "retry": await Run(RetryManualReport); break;
                    case "automatic": ChangeReportPreference(on); break;
                    case "hangs": ChangeHangPreference(on); break;
                    case "restart": RestartForUpdate(); break;
                    case "language": ChangeLanguage(value); break;
                    case "video": SaveVideo(value); break;
                    case "website": Browse(Updates.Site.AbsoluteUri, "无法打开对战网站。{0}"); break;
                    case "github": Browse(Brand.Repository, "无法打开 GitHub。{0}"); break;
                }
            }
            catch (Exception error) { Fail(error); }
        }

        // Civ V reads its settings when it starts and can write its own over them later.
        private void SaveVideo(string changes)
        {
            using (var running = dlc == null ? null : Steam.GameProcess(dlc.Root))
                if (running != null) throw new InvalidOperationException(Locale.Text("文明 5 正在运行。请退出后再改，或者在游戏的选项里修改。"));
            WindowsAccess.During("保存画面设置", () => VideoSettings.Save(GameDiagnostics.Profile, PageReply.Read<Dictionary<string, string>>(changes)));
            SetStatus("画面设置已保存，下次启动文明 5 时生效。");
        }

        // A browser started from an administrator's launcher would be an administrator too.
        // Explorer passes the address on to the player's normal browser.
        private void Browse(string address, string failure)
        {
            try
            {
                if (state.elevated)
                    Process.Start("explorer.exe", "\"" + new Uri(address).AbsoluteUri + "\"").Dispose();
                else
                    using (Process.Start(new ProcessStartInfo(address) { UseShellExecute = true })) {}
            }
            catch (Win32Exception error)
            {
                SetStatus(failure, error.Message);
            }
        }

        private async Task Initialize()
        {
            WindowsAccess.During("创建启动器数据目录", () => Directory.CreateDirectory(data));
            try
            {
                WindowsAccess.During("读取启动器设置", () => settings = Settings.Read(SettingsFile));
            }
            catch (ArgumentException)
            {
                settings = new Settings();
                SetStatus("旧设置无法读取，已使用默认设置。");
            }
            Locale.Select(settings.language);
            CheckLauncherUpdate();
            var installed = Steam.GameDirectories();
            string selected = installed.FirstOrDefault(path =>
                String.Equals(settings.game, path, StringComparison.OrdinalIgnoreCase)) ?? installed.FirstOrDefault();
            if (selected != null)
                dlc = new Dlc(selected);
            RefreshControls();
            if (dlc != null && dlc.ChangePending)
                using (var running = Steam.GameProcess(dlc.Root))
                    if (running == null)
                        await PerformChange("--recover");
            if (settings.automaticReports)
                RetryReports();
            if (settings.hangReports == true)
                RetryReports(true);
#if CHM_ROOMS && !CHM_DEV
            // Local play must not wait for an unreachable website.
            CheckBetaAtStartup();
#else
            await CheckGameUpdate();
#endif
        }

#if CHM_ROOMS && !CHM_DEV
        private async void CheckBetaAtStartup()
        {
            try { await CheckGameUpdate(true); }
            catch (Exception error) { if (!IsDisposed && !Disposing && !busy && !playing) Fail(error); }
        }

        private Task CheckGameUpdate() { return CheckGameUpdate(false); }

        private async Task CheckGameUpdate(bool background)
        {
            string prior = statusKey, build = null;
            if (!background) SetStatus("正在检查模组更新…");
            try { build = await Task.Run(() => MatchBuild.Latest("chm")); }
            catch (WebException) { } // Local play still works offline.
            // A newer explicit check or room invitation takes priority.
            if (background && (IsDisposed || Disposing || latest != null)) return;
            state.matchLatest = latest = build;
            if (background)
            {
                if (busy) return;
                RefreshControls();
                if (playing || statusKey != prior) return;
            }
            if (latest == null) SetStatus("连接更新服务器失败。已安装的版本仍可启动。");
            else if (dlc == null) SetStatus("请先在 Steam 安装文明 5 和《美丽新世界》。");
            else if (latest == MatchBuild.Installed(dlc.Root)) SetStatus("已是最新版，可通过 Steam 启动。");
            else if (MatchBuild.OlderBeta(latest, dlc.Current)) SetStatus("发布源当前版本较早。可使用当前版本启动。");
            else SetStatus("可安装版本 {0}。", Brand.DisplayBuild(latest));
        }
#else
        private async Task<Updates.Release> CheckLatest()
        {
            SetStatus("正在检查更新…");
            try
            {
                var release = await Task.Run(() => Updates.Latest());
                latest = release.buildId;
                VersionNames.Learn(latest, release.label);
                return release;
            }
            catch (System.Net.WebException)
            {
                SetStatus("连接更新服务器失败。已安装的版本仍可启动。");
                return null;
            }
        }

        private async Task CheckGameUpdate()
        {
            if (await CheckLatest() == null)
                return;
            if (dlc == null)
            {
                SetStatus("请先在 Steam 安装文明 5 和《美丽新世界》。");
                return;
            }
            string installed = dlc.Current;
            if (installed == latest && dlc.Managed)
                SetStatus("已是最新版，可通过 Steam 启动。");
            else if (Updates.IsOlder(latest, installed))
                SetStatus("发布源当前版本较早。可使用当前版本启动。");
            else
                SetStatus("可安装版本 {0}。", Brand.DisplayBuild(latest));
        }
#endif

        private void ChangeLanguage(string wanted)
        {
            if (Array.IndexOf(Locale.Languages, wanted) < 0)
                return;
            string previous = settings.language;
            try
            {
                settings.language = wanted;
                SaveSettings();
            }
            catch (Exception error)
            {
                settings.language = previous;
                SetStatus("无法保存语言设置。{0}", error.Message);
                return;
            }
            Locale.Select(settings.language);
            RefreshControls();
        }

        private void SetStatus(string key, params object[] values)
        {
            statusKey = key;
            statusValues = values;
            state.status = Locale.Text(key, values);
            state.problem = false;
            show();
        }

        private void Fail(Exception error)
        {
            SetStatus("{0}", error.Message);
            state.problem = true;
            show();
        }

        private async void CheckLauncherUpdate()
        {
            try
            {
                var update = await Task.Run(() => LauncherUpdate.Check(data));
                if (update == null)
                    return;
                if (IsDisposed || Disposing)
                {
                    update.Dispose();
                    return;
                }
                launcherUpdate = update;
                RefreshControls();
            }
            catch (Exception error)
            {
                if (IsDisposed || Disposing)
                    return;
                state.updateProblem = Locale.Text("启动器更新检查失败。{0}", error.Message);
                show();
            }
        }

        private void RestartForUpdate()
        {
            try
            {
                if (dlc != null)
                    using (var gameProcess = Steam.GameProcess(dlc.Root))
                        if (gameProcess != null)
                            throw new InvalidOperationException(Locale.Text("请先退出文明 5，再重启更新启动器。"));
                launcherUpdate.Restart();
                Close();
            }
            catch (Exception error)
            {
                SetStatus("启动器更新失败。{0}", error.Message);
            }
        }

        private async Task Run(Func<Task> action)
        {
            if (busy)
                return;
            busy = true;
            try
            {
                RefreshControls();
                await action();
            }
            catch (Exception error)
            {
                Fail(error);
            }
            finally
            {
                busy = false;
                RefreshControls();
            }
#if CHM_ROOMS
            if (queued != null) await OpenRoom(queued);
#endif
        }

        private string named;  // The installed build whose patch notes gave their names

        private void RefreshControls()
        {
            string installed = dlc == null ? null : dlc.Current;
            if (installed != named)
            {
                VersionNames.LearnFrom(dlc == null ? null : dlc.PatchNotesFile);
                named = installed;
            }
            bool pinned = installed != null && settings != null && settings.pinnedBuild == installed;
            bool free = !busy && !playing;
#if CHM_ROOMS
            free = free && !restoring;
            state.waiting = waiting;
            state.running = running && dlc != null;
            state.restart = state.running && WrongGame;
            state.matchInstalled = dlc == null ? null : MatchBuild.Installed(dlc.Root);
            state.matchManual = dlc != null && new MatchFolders(dlc.Root).ManualInstall;
#if CHM_DEV
            state.keepMatch = settings == null || settings.keepMatch != false;
#else
            pinned = false;
            state.keepMatch = true;
#endif
#endif
            bool available = free && dlc != null;
            state.language = Locale.Language;
            state.busy = busy;
            state.playing = playing;
            state.pinned = pinned;
            state.game = dlc == null ? null : dlc.Root;
            state.installedId = installed;
            state.installed = Brand.DisplayBuild(installed);
            state.latestId = latest;
            state.latest = Brand.DisplayBuild(latest);
#if CHM_ROOMS && !CHM_DEV
            state.play = installed == null ? Locale.Text("安装最新版并启动") : Locale.Text("启动游戏");
#else
            state.play = pinned ? Locale.Text("启动固定版本") :
                installed != null && installed == latest && dlc.Managed ? Locale.Text("启动游戏") : Locale.Text("安装最新版并启动");
#endif
            state.update = launcherUpdate == null ? null : launcherUpdate.ReleaseVersion.ToString();
            state.automatic = settings != null && settings.automaticReports;
            state.hangs = settings != null && settings.hangReports == true;
            state.retry = PendingManualReport() != null;
            state.report = report == null ? null : report.Id;
            state.status = Locale.Text(statusKey, statusValues);

            var can = new List<string> { "website", "github" };
#if CHM_ROOMS
            if (!busy && settings != null)
            {
                can.AddRange(new[] { "mod-check", "mod-zip", "mod-stock", "mod-eui" });
                if (dlc != null)
                {
                    can.Add("mod-folder");
                    if (!restoring) can.Add("multi");
                    if (!state.running && !playing) can.Add("mod-verify");
                }
            }
            if (available && !state.running && dlc.CanRestoreMatch) can.Add("mod-restore");
#if CHM_DEV
            if (state.matchManual || state.running) available = false;
            if (available && settings != null) can.Add("mod-keep");
#endif
#endif
#if CHM_ROOMS && !CHM_DEV
            if (available && !state.running)
            {
                if (!state.matchManual || installed != null) can.Add("play");
                if (!state.matchManual) can.AddRange(new[] { "update", "mod-install" });
            }
#else
            if (available) can.AddRange(new[] { "play", "update" });
            if (available && installed != null) can.AddRange(new[] { "use", "pin" });
            if (available && dlc.Previous != null) can.Add("restore");
            if (available && (dlc.Exists || dlc.RecoveryPending)) can.Add("remove");
#endif
            if (installed != null) can.Add("copy");
            if (free && settings != null) can.Add("folder");
            if (free && launcherUpdate != null) can.Add("restart");
            if (free) can.Add("video");
            if (!busy) can.Add("check");
            if (settings != null) can.AddRange(new[] { "automatic", "hangs" });
            if (!busy && settings != null)
            {
                can.AddRange(new[] { "language", "launch" });
                can.AddRange(report == null ? new[] { "report" } : new[] { "report-send", "report-save", "report-close" });
                if (state.retry) can.Add("retry");
            }
#if CHM_DEV
            if (available) can.Add("observer");
            try
            {
                state.observer = dlc == null ? null : dlc.ObserverBuild;
                if (available && state.observer != null) can.Add("observer-remove");
            }
            catch (InvalidOperationException error) { state.observer = error.Message; }
#endif
            state.can = can;
            show();
        }

        private void ChooseGame()
        {
            using (var dialog = new FolderBrowserDialog {
                Description = Locale.Text("请选择 Steam「浏览本地文件」打开的文明 5 目录。"),
                SelectedPath = dlc == null ? String.Empty : dlc.Root,
                ShowNewFolderButton = false
            })
            {
                if (dialog.ShowDialog(this) != DialogResult.OK)
                    return;
                string root = Steam.Normalize(dialog.SelectedPath);
                if (!Steam.GameDirectories().Contains(root, StringComparer.OrdinalIgnoreCase))
                {
                    SetStatus("该目录未关联到 Steam 中的文明 5 与《美丽新世界》。");
                    return;
                }
                settings.game = root;
                settings.pinnedBuild = null;
                SaveSettings();
                dlc = new Dlc(root);
                SetStatus("已选择游戏目录。");
                RefreshControls();
            }
        }

#if CHM_DEV || !CHM_ROOMS
        private async Task UpdateLatest(bool launch)
        {
            Steam.RequireGameClosed(dlc.Root);
#if CHM_ROOMS
            if (new MatchFolders(dlc.Root).Retained) await RestoreMatch();
#endif
            await PerformChange("--recover");
            string installed = dlc.Current;
            bool pinned = installed != null && settings.pinnedBuild == installed;
            if (launch && pinned)
            {
                await StartCurrent();
                return;
            }
            Updates.Release release = await CheckLatest();
            if (release == null)
                return;
            bool needsInstall = installed != release.buildId || !dlc.Managed;
            if (needsInstall)
            {
                if (Updates.IsOlder(release.buildId, installed) || Updates.IsOlder(release.buildId, dlc.Previous))
                    throw new InvalidOperationException(Locale.Text("发布源当前版本较早。可使用当前版本启动。"));
                string file = Path.Combine(data, Guid.NewGuid().ToString("N") + ".zip");
                try
                {
                    SetStatus("正在下载 {0}…", Brand.DisplayBuild(release.buildId));
                    await Task.Run(() => WindowsAccess.During("下载模组更新包", () => Updates.Download(release, file, Updates.SavedPackages(data).ToArray())));
                    bool legacy = Steam.HasLegacyMsi();
                    if (legacy && !ConfirmLegacyMigration())
                        return;
                    // Agreeing to the MSI migration also covers the files its uninstall leaves behind.
                    if (!legacy && dlc.Exists && !dlc.Managed && MessageBox.Show(this,
                        Locale.Text("现有 HextechMayhem 目录将先移到游戏目录下的 .chm-launcher，再安装发布版。"),
                        Locale.Text("接管现有 Mod"), MessageBoxButtons.OKCancel) != DialogResult.OK)
                        return;
                    if (legacy)
                    {
                        SetStatus("正在验证更新包并迁移旧版…");
                        await PerformChange("--install", file, release.buildId, release.signature, "--migrate-msi");
                    }
                    else
                    {
                        SetStatus("正在安装 {0}…", Brand.DisplayBuild(release.buildId));
                        await PerformChange("--install", file, release.buildId, release.signature);
                    }
                    WindowsAccess.During("保存模组更新包", () => Updates.SavePackage(data, file, release.buildId));
                }
                finally
                {
                    File.Delete(file);
                }
                if (pinned)
                {
                    settings.pinnedBuild = release.buildId;
                    SaveSettings();
                }
            }
            if (launch)
                await StartCurrent();
            else if (needsInstall)
                SetStatus("模组已更新至 {0}。", Brand.DisplayBuild(release.buildId));
            else
                SetStatus("已是最新版，可通过 Steam 启动。");
        }

        private async Task Restore()
        {
            if (!await ReadyForChange())
                return;
            await PerformChange("--restore");
            settings.pinnedBuild = dlc.Current;
            SaveSettings();
            SetStatus("已恢复并固定版本 {0}。", Brand.DisplayBuild(dlc.Current));
        }

        private async Task Remove()
        {
            bool legacy = Steam.HasLegacyMsi();
            if (!await ReadyForChange())
                return;
            // Uninstalling the MSI removed its package; only a complete package at the current path still needs moving.
            if (!legacy || dlc.Current != null)
                await PerformChange("--remove");
            settings.pinnedBuild = null;
            SaveSettings();
            SetStatus("已移除 Mod，可以从 Steam 启动原版。");
        }

        private async Task<bool> ReadyForChange()
        {
            Steam.RequireGameClosed(dlc.Root);
            if (!Steam.HasLegacyMsi())
                return true;
            if (!ConfirmLegacyMigration())
                return false;
            SetStatus("正在备份并卸载旧版…");
            await Task.Run(() => dlc.MigrateLegacy());
            return true;
        }
#endif

        private bool ConfirmLegacyMigration()
        {
            string legacy = Steam.LegacyGameDirectory() ?? dlc.Root;
            return MessageBox.Show(this,
                Locale.Text("检测到用旧版安装程序（MSI）安装的模组：") + Environment.NewLine + legacy + Environment.NewLine +
                Environment.NewLine + Locale.Text("启动器会先备份旧模组，再自动卸载旧版并继续。Windows 请求授权时请选择「是」。"),
                Locale.Text("卸载旧版"), MessageBoxButtons.OKCancel) == DialogResult.OK;
        }

        private async Task PerformChange(string verb, params string[] rest)
        {
            if (verb == "--recover" && !dlc.ChangePending)
                return;
            string[] args = new[] { verb, dlc.Root }.Concat(rest).ToArray();
            try
            {
                await Task.Run(() => Program.Change(args));
                return;
            }
            catch (Exception error)
            {
                if (!WindowsAccess.Denied(error)) throw;
                // Retry the file operation in a separate process with administrator permissions.
            }
            var elevated = new ProcessStartInfo(Application.ExecutablePath) {
                UseShellExecute = true,
                Verb = "runas",
                Arguments = String.Join(" ", args.Select(value => "\"" + value + "\""))
            };
            try
            {
                using (var process = Process.Start(elevated))
                {
                    await Task.Run(() => process.WaitForExit());
                    if (process.ExitCode != 0)
                        throw new IOException(Locale.Text("未完成 Mod 操作。") + Locale.Text(WindowsAccess.ModStep(verb)));
                }
            }
            catch (Win32Exception error)
            {
                if (error.NativeErrorCode == 1223)
                    throw new InvalidOperationException(Locale.Text("已取消管理员授权。"));
                if (!WindowsAccess.Denied(error)) throw;
                throw new InvalidOperationException(WindowsAccess.Describe("启动管理员助手", error), error);
            }
        }

        // Ask before setting aside the player's mods. Steam may start while the dialog is open.
        private void PrepareGameStart()
        {
            if (!settings.hangReports.HasValue) ChangeHangPreference(true);
            Steam.RequireGameClosed(dlc.Root);
        }

        private async Task StartCurrent()
        {
#if CHM_ROOMS && !CHM_DEV
            await PerformChange("--recover");
            string build = dlc.Current;
            if (build == null)
            {
                await StartMultiplayer("chm");
                return;
            }
            PrepareGameStart();
            await dlc.StartInstalledMatch(GameDiagnostics.Profile, build, StartGame, GiveModsBack);
#else
#if CHM_ROOMS
            if (new MatchFolders(dlc.Root).Retained) await RestoreMatch();
#endif
            await PerformChange("--recover");
            PrepareGameStart();
            if (dlc.Current == null)
                throw new InvalidOperationException(Locale.Text("没有完整的 Mod 可以启动。"));
            await StartGame(dlc.Current);
#endif
        }

        private async Task StartGame(string build)
        {
            bool loggingFailed = false;
            try
            {
                GameDiagnostics.EnableLogging(GameDiagnostics.Profile);
            }
            catch (Exception error)
            {
                if (!(error is IOException) && !(error is UnauthorizedAccessException))
                    throw;
                loggingFailed = true;
            }
            DateTime requested = DateTime.UtcNow;
            WindowsAccess.During("通过 Steam 启动文明 5", Steam.Start);
            SetStatus(loggingFailed ? "等待 Steam 启动游戏…（无法写入日志设置）" : "等待 Steam 启动游戏…");
            for (int i = 0; i < 60; i++)
            {
                Process process = Steam.GameProcess(dlc.Root);
                if (process != null)
                {
                    playing = true;
                    SetStatus(loggingFailed ? "游戏运行中 {0}（无法写入日志设置）" : "游戏运行中 {0}", Brand.DisplayBuild(build));
                    FollowGame(process, build, requested);
                    return;
                }
                await Task.Delay(1000);
            }
            SetStatus("尚未检测到游戏。请检查 Steam 的启动或 DirectX 选项。");
        }

        private async void FollowGame(Process process, string build, DateTime requested)
        {
            using (process)
            {
                try
                {
                    DateTime started = process.StartTime.ToUniversalTime();
                    string path = process.MainModule.FileName;
                    int pid = process.Id;
                    if (Steam.IsNewGame(dlc.Root, path, started, requested))
                        await WatchHangs(process, build);
                    await Task.Run(() => process.WaitForExit());
                    SetStatus("游戏已退出。");
                    if (settings.automaticReports && process.ExitCode != 0)
                    {
                        await Task.Delay(1500);
                        Crash crash = await Task.Run(() => Crash.Find(pid, started, path));
                        if (crash != null && settings.automaticReports)
                        {
                            WindowsAccess.During("保存诊断报告", () => {
                                Directory.CreateDirectory(Queue);
                                var bundle = new BugReport(build, crash, started, GameDiagnostics.Profile);
                                bundle.Save(Path.Combine(Queue, bundle.Id + ".zip"), String.Empty);
                            });
                            RetryReports();
                        }
                    }
                }
                catch (Exception error)
                {
                    SetStatus("游戏会话已结束。{0}", WindowsAccess.Describe("读取文明 5 进程信息", error));
                }
#if CHM_ROOMS
                // A temporary multiplayer installation may have been launched before a room was chosen.
                // PlayRoom handles its own cleanup for a connected game.
                if (room == null && !restoring && MatchBuild.IsBuild(build) && dlc.ChangePending)
                {
                    try { await GiveModsBack(); }
                    catch (Exception error)
                    {
                        SetStatus("暂时无法恢复你原来的 Mod。重新打开启动器会再试一次。{0}", error.Message);
                        if (leaving) ShowAgain();
                    }
                }
#endif
                playing = false;
                RefreshControls();
#if CHM_ROOMS
                if (leaving && room == null && !restoring) Close();
#endif
            }
        }

        private void ChangeHangPreference(bool on)
        {
            bool allow = on && MessageBox.Show(this,
                Locale.Text("由本启动器启动的文明 5 持续无响应 30 秒时，会在本机保留最近一次小型转储。是否自动将转储和版本号发送给 CHM 维护者？") +
                Environment.NewLine + Locale.Text("转储可能包含游戏内存中的个人信息。") +
                (Updates.Origin.Scheme == "http" ? " " + Locale.Text("当前服务器使用未加密的 HTTP 传输。") : "") +
                Environment.NewLine + Locale.Text("接收的报告保留 30 天。") + " " + Locale.Text("选择“否”只保存在本机。可随时更改此设置。"),
                Locale.Text("自动发送卡死转储"), MessageBoxButtons.YesNo, MessageBoxIcon.Question,
                MessageBoxDefaultButton.Button2) == DialogResult.Yes;
            settings.hangReports = allow;
            try { SaveSettings(); }
            catch { settings.hangReports = false; throw; }
            finally { RefreshControls(); }
            if (allow) RetryReports(true);
        }

        private async Task WatchHangs(Process process, string build)
        {
            var monitor = new GameHang();
            try
            {
                while (await Task.Run(() => monitor.Wait(process)))
                {
                    string file = await Task.Run(() => GameHang.Capture(process, data));
                    SetStatus("卡死转储已保存到 {0}", file);
                    if (settings.hangReports != true) continue;
                    if (await Task.Run(() => BugReport.QueueHang(build, file, HangQueue)))
                        RetryReports(true);
                    else SetStatus("卡死转储超过 4 MiB，仅保存在 {0}", file);
                }
            }
            catch (Exception error)
            {
                // A diagnostics failure must never end game tracking or restore mods early.
                if (!process.HasExited)
                    SetStatus("无法生成卡死报告。{0}", WindowsAccess.Describe("保存卡死报告", error));
            }
        }

        private void ChangeReportPreference(bool on)
        {
            if (on && MessageBox.Show(this,
                Locale.Text("文明 5 崩溃后自动向 CHM 维护者发送本次的 Lua 和数据库日志、版本号和异常模块。") +
                Environment.NewLine + Locale.Text("接收的报告保留 30 天。"),
                Locale.Text("自动发送崩溃日志"), MessageBoxButtons.OKCancel) != DialogResult.OK)
            {
                RefreshControls();
                return;
            }
            settings.automaticReports = on;
            SaveSettings();
            RefreshControls();
            if (on)
                RetryReports();
        }

        private async void RetryReports(bool hangs = false)
        {
            if (hangs ? retryingHangs : retrying) return;
            if (hangs) retryingHangs = true;
            else retrying = true;
            try
            {
                string queue = hangs ? HangQueue : Queue;
                if (!Directory.Exists(queue)) return;
                foreach (string file in Directory.GetFiles(queue, "*.zip"))
                {
                    if (File.GetLastWriteTimeUtc(file) < DateTime.UtcNow.AddDays(-7))
                    {
                        File.Delete(file);
                        continue;
                    }
                    if (hangs ? settings.hangReports != true : !settings.automaticReports)
                        return;
                    SetStatus(hangs ? "正在发送卡死报告…" : "正在发送崩溃日志…");
                    string id = await Task.Run(() => BugReport.Send(file));
                    File.Delete(file);
                    SetStatus("已发送报告 {0}", id);
                }
            }
            catch (Exception)
            {
                SetStatus(hangs ? "卡死报告仍在本机，下次打开启动器时重试。" : "崩溃报告仍在本机，下次打开启动器时重试。");
            }
            finally
            {
                if (hangs) retryingHangs = false;
                else retrying = false;
            }
        }

        // The window shows what a report contains before the player sends or exports it.
        private async Task PrepareReport()
        {
            report = await Task.Run(() => new BugReport(dlc == null ? null : dlc.Current, null, null,
                GameDiagnostics.Profile, dlc == null ? null : dlc.Root));
        }

        private void CloseReport()
        {
            report = null;
            RefreshControls();
        }

        private async Task SendReport(string steps, bool dump)
        {
            string file = Path.Combine(ManualReports, report.Id + ".zip");
            WindowsAccess.During("保存诊断报告", () => {
                Directory.CreateDirectory(ManualReports);
                report.Save(file, Steps(steps), dump);
            });
            report = null;
            await SendManualReport(file);
        }

        private void SaveReport(string steps, bool dump)
        {
            using (var file = new SaveFileDialog { Filter = Locale.Text("ZIP 文件|*.zip"),
                FileName = "CHM-report-" + report.Id + ".zip" })
            {
                if (file.ShowDialog(this) != DialogResult.OK)
                    return;
                try
                {
                    report.Save(file.FileName, Steps(steps), dump);
                }
                catch (Exception error)
                {
                    if (!(error is IOException) && !(error is UnauthorizedAccessException))
                        throw;
                    MessageBox.Show(this, WindowsAccess.Describe("导出报告", error), Locale.Text("导出报告"));
                    return;
                }
                SetStatus("已导出报告到 {0}", file.FileName);
                CloseReport();
            }
        }

        private static string Steps(string text)
        {
            text = text ?? "";
            return text.Length > 4000 ? text.Substring(0, 4000) : text;
        }

        private string PendingManualReport()
        {
            return Directory.Exists(ManualReports)
                ? Directory.GetFiles(ManualReports, "*.zip").OrderBy(File.GetLastWriteTimeUtc).FirstOrDefault()
                : null;
        }

        private async Task RetryManualReport()
        {
            string file = PendingManualReport();
            if (file != null)
                await SendManualReport(file);
        }

        private async Task SendManualReport(string file)
        {
            SetStatus("正在发送诊断报告…");
            try
            {
                string id = await Task.Run(() => BugReport.Send(file));
                File.Delete(file);
                SetStatus("已发送报告 {0}", id);
            }
            catch (Exception)
            {
                SetStatus("上传失败。报告已保存到 {0}", file);
            }
        }

        private void SaveSettings()
        {
            WindowsAccess.During("保存启动器设置", WriteSettings);
        }

        private void WriteSettings()
        {
            string temp = SettingsFile + ".tmp";
            File.WriteAllText(temp, Updates.Json.Serialize(settings));
            if (File.Exists(SettingsFile))
                File.Replace(temp, SettingsFile, null);
            else
                File.Move(temp, SettingsFile);
        }
    }
}
