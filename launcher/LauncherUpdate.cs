using System;
using System.Diagnostics;
using System.IO;
using System.Net;
using System.Threading;
using System.Windows.Forms;

namespace ChmLauncher
{
    internal sealed class LauncherUpdate : IDisposable
    {
        public const string ApplyArgument = "--apply-launcher-update";
        public const string RestartArgument = "--after-launcher-update";
        private const int WaitMilliseconds = 15000;

        private sealed class Manifest
        {
            public string version { get; set; }
            public string signature { get; set; }
        }

        public readonly Version ReleaseVersion;
        private readonly FileStream candidate;
        private bool handedOff;

        private LauncherUpdate(Version version, FileStream candidate)
        {
            ReleaseVersion = version;
            this.candidate = candidate;
        }

        public static LauncherUpdate Check(string data)
        {
            string folder = Path.Combine(data, "launcher-updates");
            if (Directory.Exists(folder))
                foreach (string leftover in Directory.EnumerateFiles(folder, "update-*.exe"))
                    DeleteStagedFile(leftover);

            Manifest manifest;
            try
            {
                manifest = Updates.ReadManifest<Manifest>(Brand.Route + "/updates/v1/launcher.json");
            }
            catch (WebException error)
            {
                using (var response = error.Response as HttpWebResponse)
                    if (response != null && response.StatusCode == HttpStatusCode.NotFound)
                        return null;
                throw;
            }

            Version version;
            if (manifest == null || !Version.TryParse(manifest.version, out version) || version.Build < 0 ||
                version.Revision != -1 || version.ToString() != manifest.version || String.IsNullOrEmpty(manifest.signature))
                throw new InvalidDataException(Locale.Text("启动器更新清单无效。"));
            if (version <= new Version(Brand.Version))
                return null;

            Directory.CreateDirectory(folder);
            string file = Path.Combine(folder, "update-" + Guid.NewGuid().ToString("N") + ".exe");
            try
            {
                string name = Brand.Name + "-" + version + ".exe";
                Updates.DownloadFile(Brand.Route + "/releases/" + Uri.EscapeDataString(name), file, 32 * 1024 * 1024);
                var download = File.Open(file, FileMode.Open, FileAccess.Read, FileShare.Read);
                try
                {
                    Updates.VerifySignature(download, manifest.signature);
                    if (VersionOf(file) != version)
                        throw new InvalidDataException(Locale.Text("启动器 EXE 的版本与更新清单不符。"));
                    // Keep the verified executable open for reading until Windows starts it.
                    return new LauncherUpdate(version, download);
                }
                catch
                {
                    download.Dispose();
                    throw;
                }
            }
            catch
            {
                DeleteStagedFile(file);
                throw;
            }
        }

        public void Restart()
        {
            using (var current = Process.GetCurrentProcess())
                Start(candidate.Name, ApplyArgument + " " + current.Id + " \"" + Application.ExecutablePath + "\"");
            handedOff = true;
        }

        public void Dispose()
        {
            string file = candidate.Name;
            candidate.Dispose();
            if (!handedOff)
                DeleteStagedFile(file);
        }

        public static void Apply(string[] args)
        {
            int parentId;
            if (args.Length != 3 || !Int32.TryParse(args[1], out parentId) || parentId <= 0 || !Path.IsPathRooted(args[2]))
                throw new InvalidOperationException(Locale.Text("启动器更新参数无效。"));
            string target = Path.GetFullPath(args[2]);

            Process parent;
            try { parent = Process.GetProcessById(parentId); }
            catch (ArgumentException) { parent = null; }
            using (parent)
                if (parent != null && !parent.WaitForExit(WaitMilliseconds))
                    throw new IOException(Locale.Text("原启动器尚未退出。"));

            using (var mutex = new Mutex(false, Program.LauncherMutex))
            {
                if (!Program.EnterLauncherMutex(mutex, WaitMilliseconds))
                    throw new IOException(Locale.Text("请关闭其他启动器窗口后重试。"));
                try
                {
                    if (VersionOf(target) >= new Version(Brand.Version))
                        throw new InvalidDataException(Locale.Text("已安装相同或更新的启动器版本。"));
                    ReplaceAndStart(target);
                }
                finally
                {
                    mutex.ReleaseMutex();
                }
            }
        }

        private static void ReplaceAndStart(string target)
        {
            // Stage beside the destination so the final replacement and backup are on the same volume.
            string staged = Path.Combine(Path.GetDirectoryName(target), ".chm-" + Guid.NewGuid().ToString("N") + ".tmp");
            string backup = staged + ".bak";
            try
            {
                File.Copy(Application.ExecutablePath, staged);
                File.Replace(staged, target, backup);
                try
                {
                    Start(target, RestartArgument);
                }
                catch
                {
                    File.Replace(backup, target, null);
                    throw;
                }
                DeleteStagedFile(backup);
            }
            finally
            {
                DeleteStagedFile(staged);
            }
        }

        private static Version VersionOf(string file)
        {
            var info = FileVersionInfo.GetVersionInfo(file);
            if (info.ProductName != Brand.Name)
                throw new InvalidDataException(Locale.Text("EXE 不是文明海斗启动器。"));
            return new Version(info.FileMajorPart, info.FileMinorPart, info.FileBuildPart);
        }

        private static void Start(string file, string arguments)
        {
            using (Process.Start(new ProcessStartInfo(file, arguments) {
                UseShellExecute = false, WorkingDirectory = Path.GetDirectoryName(file)
            })) { }
        }

        private static void DeleteStagedFile(string file)
        {
            try { File.Delete(file); }
            catch (IOException) { }
            catch (UnauthorizedAccessException) { }
        }
    }
}
