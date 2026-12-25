#if CHM_DEV
using System;
using System.Drawing;
using System.IO;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace ChmLauncher
{
    internal sealed partial class Dlc
    {
        private const string ObserverGuid = "{AC848455-3A3D-44D9-87C8-8124E1C2151B}";
        private const string ObserverSuffix = "-bnw-observer";
        private string ObserverPath { get { return Path.Combine(Root, "Assets", "DLC", "GameObserver"); } }

        private static string ObserverBuildAt(string directory)
        {
            if (!HasPackage(directory, "CHMObserver.Civ5Pkg", ObserverGuid))
                throw new InvalidOperationException(Locale.Text("无法识别观战 DLC 目录，请检查 {0}", directory));
            string id = Path.Combine(directory, "build-id.txt");
            return File.Exists(id) ? File.ReadAllText(id).Trim() : null;
        }

        public string ObserverBuild
        {
            get
            {
                RequireNormalDirectory(ObserverPath);
                return Directory.Exists(ObserverPath) ? ObserverBuildAt(ObserverPath) ?? "GameObserver" : null;
            }
        }

        // Preserve previous installs, including manually installed packages and local additions.
        private string MoveObserverAside()
        {
            Steam.RequireGameClosed(Root);
            if (ObserverBuild == null)
                return null;
            string backup = Path.Combine(work, "observer-" + Guid.NewGuid().ToString("N"));
            Directory.Move(ObserverPath, backup);
            return backup;
        }

        public void RemoveObserver()
        {
            using (Lock())
                MoveObserverAside();
        }

        public void InstallObserver(string archive, Updates.Release release)
        {
            using (Lock())
            {
                string other = Path.Combine(Root, "Assets", "DLC", "CHMObserver", "CHMObserver.Civ5Pkg");
                if (File.Exists(other))
                    throw new InvalidOperationException(Locale.Text("请先把纯界面版 CHMObserver 移出 DLC 目录。"));
                string installed = ObserverBuild;
                if (installed != null && installed.EndsWith(ObserverSuffix, StringComparison.Ordinal) &&
                    Updates.IsOlder(release.buildId, installed.Substring(0, installed.Length - ObserverSuffix.Length) + "-dev"))
                    throw new InvalidOperationException(Locale.Text("已安装较新的观战 DLC。"));
                string incoming = Path.Combine(work, "observer-stage-" + Guid.NewGuid().ToString("N"));
                try
                {
                    Updates.ExtractFolder(archive, release, incoming, "GameObserver/");
                    string expected = release.buildId.Substring(0, release.buildId.Length - "-dev".Length) + ObserverSuffix;
                    if (!Directory.Exists(incoming) || ObserverBuildAt(incoming) != expected ||
                        !File.Exists(Path.Combine(incoming, "CvGameCore_Expansion2.dll")) ||
                        !File.Exists(Path.Combine(incoming, "UI", "GenericWorldAnchor.xml")) ||
                        !File.Exists(Path.Combine(incoming, "UI", "CHMObserver.lua")) ||
                        !File.Exists(Path.Combine(incoming, "UI", "CHMDirector.lua")))
                        throw new InvalidDataException(Locale.Text("此开发包没有匹配的观战 DLC。"));
                    string backup = MoveObserverAside();
                    try
                    {
                        Directory.Move(incoming, ObserverPath);
                    }
                    catch
                    {
                        if (backup != null && !Directory.Exists(ObserverPath))
                            Directory.Move(backup, ObserverPath);
                        throw;
                    }
                }
                finally
                {
                    DeleteOwnedDirectory(incoming);
                }
            }
        }
    }

    internal sealed partial class Launcher
    {
        private readonly Button observer = new LauncherButton();

        private static Form ObserverDialog(string build)
        {
            var dialog = new Form {
                Text = Locale.Text("观战 DLC"), StartPosition = FormStartPosition.CenterParent,
                FormBorderStyle = FormBorderStyle.FixedDialog, MinimizeBox = false, MaximizeBox = false,
                ShowInTaskbar = false, ClientSize = new Size(500, 206), Padding = new Padding(20, 12, 20, 18)
            };
            Brand.StyleWindow(dialog);
            var grid = Grid(1, 4);
            grid.RowStyles.Add(new RowStyle(SizeType.Absolute, 36));
            grid.RowStyles.Add(new RowStyle(SizeType.Absolute, 52));
            grid.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
            grid.RowStyles.Add(new RowStyle(SizeType.Absolute, 38));
            grid.Controls.Add(Brand.Caption("GameObserver   ·   " + (build ?? Locale.Text("未安装")), 12, Brand.Gold, true), 0, 0);
            grid.Controls.Add(Brand.Caption(Locale.Text("原版 BNW 和海克斯均可使用。只改动观战 DLC，海克斯的安装状态保持不变。"), 10, Brand.Text), 0, 1);
            grid.Controls.Add(Brand.Caption(Locale.Text("更新或移除时，原目录会保留在游戏目录的 .chm-launcher 内。"), 9, Brand.Muted), 0, 2);
            var actions = Grid(3, 1);
            actions.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
            var install = new LauncherButton { Text = build == null ? Locale.Text("安装观战") : Locale.Text("更新观战"),
                Dock = DockStyle.Fill, DialogResult = DialogResult.OK, Margin = new Padding(0, 0, 6, 0) };
            var remove = new LauncherButton { Text = Locale.Text("移除观战"), Enabled = build != null,
                Dock = DockStyle.Fill, DialogResult = DialogResult.No, Margin = new Padding(3, 0, 3, 0) };
            var cancel = new LauncherButton { Text = Locale.Text("取消"), Dock = DockStyle.Fill,
                DialogResult = DialogResult.Cancel, Margin = new Padding(6, 0, 0, 0) };
            Brand.StyleButton(install, true);
            Brand.StyleButton(remove, foreground: Brand.Rose);
            Brand.StyleButton(cancel);
            actions.Controls.Add(install, 0, 0);
            actions.Controls.Add(remove, 1, 0);
            actions.Controls.Add(cancel, 2, 0);
            grid.Controls.Add(actions, 0, 3);
            dialog.Controls.Add(grid);
            dialog.CancelButton = cancel;
            return dialog;
        }

        private async Task ManageObserver()
        {
            DialogResult choice;
            using (var dialog = ObserverDialog(dlc.ObserverBuild))
                choice = dialog.ShowDialog(this);
            if (choice == DialogResult.No)
            {
                await PerformChange("--remove-observer");
                SetStatus("观战 DLC 已移出游戏，原目录保存在 .chm-launcher 内。");
                return;
            }
            if (choice != DialogResult.OK)
                return;
            Steam.RequireGameClosed(dlc.Root);
            var release = await CheckLatest();
            if (release == null)
                return;
            string file = Path.Combine(data, Guid.NewGuid().ToString("N") + ".zip");
            try
            {
                SetStatus("正在下载 {0}…", release.buildId);
                await Task.Run(() => Updates.Download(release, file));
                SetStatus("正在安装观战 DLC…");
                await PerformChange("--install-observer", file, release.buildId, release.signature);
                SetStatus("观战 DLC 已安装。进入观察者席位，点击「观战面板」开始转播。");
            }
            finally
            {
                File.Delete(file);
            }
        }
    }
}
#endif
