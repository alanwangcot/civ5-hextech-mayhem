using System;
using System.ComponentModel;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace ChmLauncher
{
    internal static class Program
    {
        internal const string LauncherMutex = @"Local\HextechMayhemLauncher";

        [STAThread]
        private static int Main(string[] args)
        {
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            bool restarting = args.Length == 1 && args[0] == LauncherUpdate.RestartArgument;
            if (args.Length > 0 && !restarting)
            {
                try
                {
                    if (args[0] == LauncherUpdate.ApplyArgument)
                        LauncherUpdate.Apply(args);
                    else
                        Change(args);
                    return 0;
                }
                catch (Exception error)
                {
                    MessageBox.Show(error.Message, Brand.Name, MessageBoxButtons.OK, MessageBoxIcon.Warning);
                    return 1;
                }
            }
            using (var mutex = new Mutex(false, LauncherMutex))
            {
                if (!EnterLauncherMutex(mutex, restarting ? 15000 : 0))
                {
                    MessageBox.Show("启动器已经打开。", Brand.Name);
                    return 1;
                }
                try
                {
                    Application.Run(new Launcher());
                }
                finally
                {
                    mutex.ReleaseMutex();
                }
            }
            return 0;
        }

        internal static bool EnterLauncherMutex(Mutex mutex, int waitMilliseconds)
        {
            try { return mutex.WaitOne(waitMilliseconds); }
            catch (AbandonedMutexException) { return true; }
        }

        internal static void Change(string[] args)
        {
            if (args.Length < 2 || !Steam.GameDirectories().Contains(args[1], StringComparer.OrdinalIgnoreCase))
                throw new InvalidOperationException("找不到对应的 Steam 文明 5 安装。");
            var dlc = new Dlc(args[1]);
            switch (args[0])
            {
                case "--install":
                    bool migrate = args.Length == 6 && args[5] == "--migrate-msi";
                    if ((args.Length != 5 && !migrate) || !Updates.IsBuild(args[3]))
                        break;
                    dlc.Install(args[2], new Updates.Release { buildId = args[3], signature = args[4] }, migrate);
                    return;
                case "--restore":
                    dlc.Restore();
                    return;
                case "--remove":
                    dlc.Remove();
                    return;
                case "--recover":
                    dlc.Recover();
                    return;
            }
            throw new InvalidOperationException("启动器操作参数无效。");
        }
    }

    internal sealed class Settings
    {
        public string game { get; set; }
        public string pinnedBuild { get; set; }
        public bool automaticReports { get; set; }
    }

    internal sealed partial class Launcher : Form
    {
        private readonly Label game = new Label();
        private readonly Label installedVersion = new Label();
        private readonly Label publishedVersion = new Label();
        private readonly Label status = new Label();
        private readonly ToolTip tips = new ToolTip();
        private readonly Button play = new LauncherButton();
        private readonly Button current = new LauncherButton { Text = "使用已装版本" };
        private readonly Button restore = new LauncherButton { Text = "恢复上一版" };
        private readonly Button remove = new LauncherButton { Text = "移除模组" };
        private readonly Button copy = new LauncherButton { Text = "复制版本号" };
        private readonly CheckBox pin = new CheckBox { Text = "固定当前版本", AutoSize = true };
        private readonly CheckBox automatic = new CheckBox { Text = "自动发送崩溃日志", AutoSize = true };
        private readonly Button locate = new LauncherButton { Text = "更改" };
        private readonly Button report = new LauncherButton { Text = "报告问题" };
        private readonly Button retry = new LauncherButton { Text = "重试发送报告", Visible = false };
        private readonly Button encyclopedia = new LauncherButton { Text = "海克斯百科" };
        private readonly Label launcherVersion = Brand.Caption("启动器 " + Brand.Version, 9, Brand.Muted);
        private readonly Button restartUpdate = new LauncherButton { Visible = false };
        private readonly string data = Path.Combine(Environment.GetFolderPath(
            Environment.SpecialFolder.LocalApplicationData), "HextechMayhem", "Launcher");
        private string Queue { get { return Path.Combine(data, "reports"); } }
        private string ManualReports { get { return Path.Combine(data, "manual-reports"); } }
        private string SettingsFile { get { return Path.Combine(data, "settings.json"); } }
        private Dlc dlc;
        private Settings settings;
        private string latest;
        private bool busy;
        private bool playing;
        private bool refreshing;
        private bool retrying;
        private LauncherUpdate launcherUpdate;

        public Launcher()
        {
            CreateHome();

            play.Click += async delegate { await Run(PlayLatest); };
            current.Click += async delegate { await Run(StartCurrent); };
            locate.Click += delegate { ChooseGame(); };
            copy.Click += delegate {
                Clipboard.SetText(dlc.Current);
                status.Text = "已复制本机版本 " + dlc.Current + "。";
            };
            restore.Click += async delegate { await Run(Restore); };
            remove.Click += async delegate { await Run(Remove); };
            report.Click += async delegate { await Run(ReportProblem); };
            retry.Click += async delegate { await Run(RetryManualReport); };
            restartUpdate.Click += delegate { RestartForUpdate(); };
            encyclopedia.Click += delegate {
                try
                {
                    using (var catalog = EncyclopediaCatalog.Open(dlc))
                    using (var window = new EncyclopediaWindow(catalog))
                        window.ShowDialog(this);
                }
                catch (Exception error)
                {
                    MessageBox.Show(this, error.Message, "海克斯百科", MessageBoxButtons.OK, MessageBoxIcon.Warning);
                }
            };
            pin.CheckedChanged += delegate {
                if (!refreshing)
                {
                    settings.pinnedBuild = pin.Checked ? dlc.Current : null;
                    SaveSettings();
                    RefreshControls();
                }
            };
            automatic.CheckedChanged += delegate { ChangeReportPreference(); };
            Shown += async delegate { await Run(Initialize); };
            FormClosing += delegate(object sender, FormClosingEventArgs args) {
                if (busy)
                    args.Cancel = true;
            };
            Disposed += delegate {
                if (launcherUpdate != null)
                    launcherUpdate.Dispose();
                tips.Dispose();
            };
        }

        private async Task Initialize()
        {
            Directory.CreateDirectory(data);
            settings = new Settings();
            CheckLauncherUpdate();
            if (File.Exists(SettingsFile))
            {
                try
                {
                    settings = Updates.Json.Deserialize<Settings>(File.ReadAllText(SettingsFile)) ?? new Settings();
                }
                catch (ArgumentException)
                {
                    status.Text = "旧设置无法读取，已使用默认设置。";
                }
            }
            var installed = Steam.GameDirectories();
            string selected = installed.FirstOrDefault(path =>
                String.Equals(settings.game, path, StringComparison.OrdinalIgnoreCase)) ?? installed.FirstOrDefault();
            if (selected != null)
                dlc = new Dlc(selected);
            RefreshControls();
            if (dlc != null && dlc.RecoveryPending)
                await PerformChange("--recover");
            if (settings.automaticReports)
                RetryReports();
            try
            {
                latest = (await Task.Run(() => Updates.Latest())).buildId;
                status.Text = dlc == null ? "请先在 Steam 安装文明 5 和《美丽新世界》。" :
                    dlc.Current == latest && dlc.Managed ? "已是最新版，可通过 Steam 启动。" :
                    dlc.Current == null ? "安装完成后将自动通过 Steam 启动。" : "可安装最新发布的版本。";
            }
            catch (System.Net.WebException)
            {
                status.Text = "连接更新服务器失败。已安装的版本仍可启动。";
            }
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
                restartUpdate.Text = "重启更新 " + update.ReleaseVersion;
                RefreshControls();
            }
            catch (Exception error)
            {
                if (!IsDisposed && !Disposing)
                    tips.SetToolTip(launcherVersion, "启动器更新检查失败。" + error.Message);
            }
        }

        private void RestartForUpdate()
        {
            if (launcherUpdate == null || busy || playing)
                return;
            try
            {
                if (dlc != null)
                    using (var gameProcess = Steam.GameProcess(dlc.Root))
                        if (gameProcess != null)
                            throw new InvalidOperationException("请先退出文明 5，再重启更新启动器。");
                launcherUpdate.Restart();
                Close();
            }
            catch (Exception error)
            {
                status.Text = "启动器更新失败。" + error.Message;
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
                status.Text = error.Message;
            }
            finally
            {
                busy = false;
                RefreshControls();
            }
        }

        private void RefreshControls()
        {
            refreshing = true;
            string installed = dlc == null ? null : dlc.Current;
            string previous = dlc == null ? null : dlc.Previous;
            bool pinned = installed != null && settings != null && settings.pinnedBuild == installed;
            game.Text = dlc == null ? "Steam 游戏目录未找到" : dlc.Root;
            installedVersion.Text = installed ?? "未安装";
            publishedVersion.Text = latest ?? "—";
            tips.SetToolTip(game, game.Text);
            tips.SetToolTip(installedVersion, installedVersion.Text);
            tips.SetToolTip(publishedVersion, publishedVersion.Text);
            play.Text = pinned ? "启动固定版本" :
                installed != null && installed == latest && dlc.Managed ? "启动游戏" : "安装最新版并启动";
            bool available = !busy && !playing && dlc != null;
            play.Enabled = available;
            current.Enabled = available && installed != null;
            pin.Enabled = available && installed != null;
            pin.Checked = pinned;
            copy.Enabled = installed != null;
            restore.Enabled = available && previous != null;
            remove.Enabled = available && (dlc.Exists || dlc.RecoveryPending);
            locate.Enabled = !busy && !playing;
            report.Enabled = !busy && settings != null;
            encyclopedia.Enabled = !busy;
            launcherVersion.Visible = launcherUpdate == null;
            restartUpdate.Visible = launcherUpdate != null;
            restartUpdate.Enabled = !busy && !playing;
            retry.Visible = PendingManualReport() != null;
            retry.Enabled = !busy;
            automatic.Enabled = settings != null;
            automatic.Checked = settings != null && settings.automaticReports;
            refreshing = false;
        }

        private void ChooseGame()
        {
            using (var dialog = new FolderBrowserDialog {
                Description = "请选择 Steam「浏览本地文件」打开的文明 5 目录。",
                SelectedPath = dlc == null ? String.Empty : dlc.Root,
                ShowNewFolderButton = false
            })
            {
                if (dialog.ShowDialog(this) != DialogResult.OK)
                    return;
                string root = Steam.Normalize(dialog.SelectedPath);
                if (!Steam.GameDirectories().Contains(root, StringComparer.OrdinalIgnoreCase))
                {
                    status.Text = "该目录未关联到 Steam 中的文明 5 与《美丽新世界》。";
                    return;
                }
                settings.game = root;
                settings.pinnedBuild = null;
                SaveSettings();
                dlc = new Dlc(root);
                status.Text = "已选择游戏目录。";
                RefreshControls();
            }
        }

        private async Task PlayLatest()
        {
            Steam.RequireGameClosed(dlc.Root);
            await PerformChange("--recover");
            if (dlc.Current != null && settings.pinnedBuild == dlc.Current)
            {
                await StartCurrent();
                return;
            }
            status.Text = "正在检查更新…";
            Updates.Release release = await Task.Run(() => Updates.Latest());
            latest = release.buildId;
            if (dlc.Current != release.buildId || !dlc.Managed)
            {
                if (Updates.IsOlder(release.buildId, dlc.Current) || Updates.IsOlder(release.buildId, dlc.Previous))
                    throw new InvalidOperationException("发布源当前版本较早。可使用当前版本启动。");
                string file = Path.Combine(data, Guid.NewGuid().ToString("N") + ".zip");
                try
                {
                    status.Text = "正在下载 " + release.buildId + "…";
                    await Task.Run(() => Updates.Download(release, file));
                    bool legacy = Steam.HasLegacyMsi();
                    if (legacy && !ConfirmLegacyMigration())
                        return;
                    // Agreeing to the MSI migration also covers the files its uninstall leaves behind.
                    if (!legacy && dlc.Exists && !dlc.Managed && MessageBox.Show(this,
                        "现有 HextechMayhem 目录将先移到游戏目录下的 .chm-launcher，再安装发布版。",
                        "接管现有 Mod", MessageBoxButtons.OKCancel) != DialogResult.OK)
                        return;
                    if (legacy)
                    {
                        status.Text = "正在验证更新包并迁移旧版…";
                        await PerformChange("--install", file, release.buildId, release.signature, "--migrate-msi");
                    }
                    else
                    {
                        status.Text = "正在安装 " + release.buildId + "…";
                        await PerformChange("--install", file, release.buildId, release.signature);
                    }
                }
                finally
                {
                    File.Delete(file);
                }
            }
            await StartCurrent();
        }

        private async Task Restore()
        {
            if (!await ReadyForChange())
                return;
            await PerformChange("--restore");
            settings.pinnedBuild = dlc.Current;
            SaveSettings();
            status.Text = "已恢复并固定版本 " + dlc.Current + "。";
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
            status.Text = "已移除 Mod，可以从 Steam 启动原版。";
        }

        private async Task<bool> ReadyForChange()
        {
            Steam.RequireGameClosed(dlc.Root);
            if (!Steam.HasLegacyMsi())
                return true;
            if (!ConfirmLegacyMigration())
                return false;
            status.Text = "正在备份并卸载旧版…";
            await Task.Run(() => dlc.MigrateLegacy());
            return true;
        }

        private bool ConfirmLegacyMigration()
        {
            string legacy = Steam.LegacyGameDirectory() ?? dlc.Root;
            return MessageBox.Show(this,
                "检测到用旧版安装程序（MSI）安装的模组：" + Environment.NewLine + legacy + Environment.NewLine +
                Environment.NewLine + "启动器会先备份旧模组，再自动卸载旧版并继续。Windows 请求授权时请选择「是」。",
                "卸载旧版", MessageBoxButtons.OKCancel) == DialogResult.OK;
        }

        private async Task PerformChange(string verb, params string[] rest)
        {
            if (verb == "--recover" && !dlc.RecoveryPending)
                return;
            string[] args = new[] { verb, dlc.Root }.Concat(rest).ToArray();
            try
            {
                await Task.Run(() => Program.Change(args));
                return;
            }
            catch (UnauthorizedAccessException)
            {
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
                        throw new IOException("未完成 Mod 操作。");
                }
            }
            catch (Win32Exception error)
            {
                if (error.NativeErrorCode != 1223)
                    throw;
                throw new InvalidOperationException("已取消管理员授权。");
            }
        }

        private async Task StartCurrent()
        {
            await PerformChange("--recover");
            Steam.RequireGameClosed(dlc.Root);
            if (dlc.Current == null)
                throw new InvalidOperationException("没有完整的 Mod 可以启动。");
            string build = dlc.Current;
            string loggingWarning = String.Empty;
            try
            {
                GameDiagnostics.EnableLogging(GameDiagnostics.Profile);
            }
            catch (Exception error)
            {
                if (!(error is IOException) && !(error is UnauthorizedAccessException))
                    throw;
                loggingWarning = "（无法写入游戏日志设置）";
            }
            Steam.Start();
            status.Text = "等待 Steam 启动游戏…" + loggingWarning;
            for (int i = 0; i < 60; i++)
            {
                Process process = Steam.GameProcess(dlc.Root);
                if (process != null)
                {
                    playing = true;
                    status.Text = "游戏运行中  " + build + loggingWarning;
                    FollowGame(process, build);
                    return;
                }
                await Task.Delay(1000);
            }
            status.Text = "尚未检测到游戏。请检查 Steam 的启动或 DirectX 选项。";
        }

        private async void FollowGame(Process process, string build)
        {
            using (process)
            {
                try
                {
                    DateTime started = process.StartTime.ToUniversalTime();
                    string path = process.MainModule.FileName;
                    int pid = process.Id;
                    await Task.Run(() => process.WaitForExit());
                    status.Text = "游戏已退出。";
                    if (settings.automaticReports && process.ExitCode != 0)
                    {
                        await Task.Delay(1500);
                        Crash crash = await Task.Run(() => Crash.Find(pid, started, path));
                        if (crash != null && settings.automaticReports)
                        {
                            Directory.CreateDirectory(Queue);
                            var bundle = new BugReport(build, crash, started, GameDiagnostics.Profile);
                            bundle.Save(Path.Combine(Queue, bundle.Id + ".zip"), String.Empty);
                            RetryReports();
                        }
                    }
                }
                catch (Exception error)
                {
                    status.Text = "游戏会话已结束。" + error.Message;
                }
                finally
                {
                    playing = false;
                    RefreshControls();
                }
            }
        }

        private void ChangeReportPreference()
        {
            if (refreshing)
                return;
            if (automatic.Checked && MessageBox.Show(this,
                "文明 5 崩溃后自动向 CHM 维护者发送本次的 Lua 和数据库日志、版本号和异常模块。" +
                Environment.NewLine + "接收的报告保留 30 天。",
                "自动发送崩溃日志", MessageBoxButtons.OKCancel) != DialogResult.OK)
            {
                RefreshControls();
                return;
            }
            settings.automaticReports = automatic.Checked;
            SaveSettings();
            if (settings.automaticReports)
                RetryReports();
        }

        private async void RetryReports()
        {
            if (retrying)
                return;
            retrying = true;
            try
            {
                Directory.CreateDirectory(Queue);
                foreach (string file in Directory.GetFiles(Queue, "*.zip"))
                {
                    if (File.GetLastWriteTimeUtc(file) < DateTime.UtcNow.AddDays(-7))
                    {
                        File.Delete(file);
                        continue;
                    }
                    if (!settings.automaticReports)
                        return;
                    status.Text = "正在发送崩溃日志…";
                    string id = await Task.Run(() => BugReport.Send(file));
                    File.Delete(file);
                    status.Text = "已发送报告 " + id;
                }
            }
            catch (Exception)
            {
                status.Text = "崩溃报告仍在本机，下次打开启动器时重试。";
            }
            finally
            {
                retrying = false;
            }
        }

        private async Task ReportProblem()
        {
            var bundle = await Task.Run(() => new BugReport(dlc == null ? null : dlc.Current, null, null,
                GameDiagnostics.Profile, dlc == null ? null : dlc.Root));
            using (var dialog = new ReportDialog(bundle))
            {
                if (dialog.ShowDialog(this) == DialogResult.OK)
                {
                    Directory.CreateDirectory(ManualReports);
                    string file = Path.Combine(ManualReports, bundle.Id + ".zip");
                    bundle.Save(file, dialog.Steps, dialog.IncludeDump);
                    await SendManualReport(file);
                }
                else if (dialog.SavedPath != null)
                    status.Text = "已导出报告到 " + dialog.SavedPath;
            }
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
            status.Text = "正在发送诊断报告…";
            try
            {
                string id = await Task.Run(() => BugReport.Send(file));
                File.Delete(file);
                status.Text = "已发送报告 " + id;
            }
            catch (Exception)
            {
                status.Text = "上传失败。报告已保存到 " + file;
            }
        }

        private void SaveSettings()
        {
            string temp = SettingsFile + ".tmp";
            File.WriteAllText(temp, Updates.Json.Serialize(settings));
            if (File.Exists(SettingsFile))
                File.Replace(temp, SettingsFile, null);
            else
                File.Move(temp, SettingsFile);
        }
    }

    internal sealed class ReportDialog : Form
    {
        private readonly CheckBox includeDump = new CheckBox {
            Text = "附带崩溃转储（可能含有游戏运行时的内存数据）", AutoSize = true
        };
        public bool IncludeDump { get { return includeDump.Checked; } }
        private readonly TextBox steps = new TextBox {
            Multiline = true, MaxLength = 4000, Dock = DockStyle.Fill, ScrollBars = ScrollBars.Vertical
        };
        public string Steps { get { return steps.Text; } }
        public string SavedPath { get; private set; }

        public ReportDialog(BugReport report)
        {
            Text = "报告问题";
            StartPosition = FormStartPosition.CenterParent;
            Brand.StyleWindow(this);
            MinimumSize = new Size(565, 470);
            ClientSize = new Size(605, 500);
            var layout = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 1, RowCount = 6,
                Padding = new Padding(22, 18, 22, 16) };
            layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));
            layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));
            layout.RowStyles.Add(new RowStyle(SizeType.Percent, 75));
            layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));
            layout.RowStyles.Add(new RowStyle(SizeType.Percent, 25));
            layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));
            layout.Controls.Add(new Label { Text = report.Summary, AutoSize = true, MaximumSize = new Size(505, 0),
                ForeColor = Brand.Muted, Margin = new Padding(3, 2, 3, 12) }, 0, 0);
            includeDump.Checked = report.HasDump;
            includeDump.Visible = report.HasDump;
            includeDump.ForeColor = Brand.Text;
            layout.Controls.Add(includeDump, 0, 1);
            var preview = new TextBox { Text = report.Preview, Dock = DockStyle.Fill, Multiline = true,
                ReadOnly = true, ScrollBars = ScrollBars.Both, WordWrap = false, BorderStyle = BorderStyle.FixedSingle,
                BackColor = Brand.Panel, ForeColor = Brand.Text };
            layout.Controls.Add(preview, 0, 2);
            layout.Controls.Add(new Label { Text = "补充复现步骤（可选）", AutoSize = true,
                ForeColor = Brand.Muted, Margin = new Padding(3, 12, 3, 4) }, 0, 3);
            steps.BackColor = Brand.Panel;
            steps.ForeColor = Brand.Text;
            steps.BorderStyle = BorderStyle.FixedSingle;
            layout.Controls.Add(steps, 0, 4);
            var buttons = new FlowLayoutPanel { AutoSize = true, FlowDirection = FlowDirection.RightToLeft,
                Dock = DockStyle.Fill, WrapContents = false, Margin = new Padding(0, 10, 0, 0) };
            var send = new Button { Text = "发送给维护者", AutoSize = true, DialogResult = DialogResult.OK };
            var cancel = new Button { Text = "取消", AutoSize = true, DialogResult = DialogResult.Cancel };
            var export = new Button { Text = "导出 ZIP", AutoSize = true };
            Brand.StyleButton(send, true);
            Brand.StyleButton(cancel);
            Brand.StyleButton(export);
            send.Size = new Size(144, 40);
            cancel.Size = new Size(76, 40);
            export.Size = new Size(96, 40);
            export.Click += delegate {
                using (var file = new SaveFileDialog { Filter = "ZIP 文件|*.zip",
                    FileName = "CHM-report-" + report.Id + ".zip" })
                {
                    if (file.ShowDialog(this) != DialogResult.OK)
                        return;
                    try
                    {
                        report.Save(file.FileName, Steps, IncludeDump);
                        SavedPath = file.FileName;
                        DialogResult = DialogResult.Cancel;
                    }
                    catch (IOException error)
                    {
                        MessageBox.Show(this, error.Message, "导出报告");
                    }
                    catch (UnauthorizedAccessException error)
                    {
                        MessageBox.Show(this, error.Message, "导出报告");
                    }
                }
            };
            buttons.Controls.AddRange(new Control[] { send, export, cancel });
            layout.Controls.Add(buttons, 0, 5);
            Controls.Add(layout);
            CancelButton = cancel;
        }
    }
}
