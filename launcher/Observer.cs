#if CHM_DEV
using System;
using System.IO;
using System.Threading.Tasks;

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
        private async Task RemoveObserver()
        {
            await PerformChange("--remove-observer");
            SetStatus("观战 DLC 已移出游戏，原目录保存在 .chm-launcher 内。");
        }

        private async Task InstallObserver()
        {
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
