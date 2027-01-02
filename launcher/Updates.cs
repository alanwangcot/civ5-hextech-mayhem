using System;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Net;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Web.Script.Serialization;
using System.Xml.Linq;

namespace ChmLauncher
{
    internal static class Updates
    {
        internal static readonly Uri Origin = new Uri(Resource("origin.txt").Trim());
        // The match website has its own address. Launchers built without one look beside the updates.
        internal static readonly Uri Site = Array.IndexOf(Assembly.GetExecutingAssembly().GetManifestResourceNames(), "site.txt") < 0
            ? Origin : new Uri(Resource("site.txt").Trim());
        public static readonly JavaScriptSerializer Json = new JavaScriptSerializer();
#if CHM_DEV
        // Dev packages are numbered by dev workflow run. Builds of the other channel never match,
        // so either edition installs over the other's package.
        private static readonly Regex BuildPattern = new Regex(
            @"\A(\d{1,6}\.\d{1,6}\.\d{1,6})-build(\d{1,6})-dev\z");
#else
        private static readonly Regex BuildPattern = new Regex(
            @"\A(\d{1,6}\.\d{1,6}\.\d{1,6})(?:-alpha(\d{1,6}))?\z");
#endif

        internal sealed class Release
        {
            public string buildId { get; set; }
            public string signature { get; set; }
            public string label { get; set; }  // What players call it
        }

        public static bool IsBuild(string buildId)
        {
            return buildId != null && BuildPattern.IsMatch(buildId);
        }

        public static bool IsOlder(string candidate, string installed)
        {
            if (!IsBuild(candidate) || !IsBuild(installed))
                return false;
            Match first = BuildPattern.Match(candidate);
            Match second = BuildPattern.Match(installed);
            int versionOrder = new Version(first.Groups[1].Value).CompareTo(new Version(second.Groups[1].Value));
            if (versionOrder != 0)
                return versionOrder < 0;
            return AlphaNumber(first) < AlphaNumber(second);
        }

        private static int AlphaNumber(Match build)
        {
            return build.Groups[2].Success ? Int32.Parse(build.Groups[2].Value) : Int32.MaxValue;
        }

        public static Release Latest()
        {
            var release = ReadManifest<Release>(Brand.Route + "/updates/v1/latest.json");
            if (release == null || !IsBuild(release.buildId) || String.IsNullOrEmpty(release.signature))
                throw new InvalidDataException(Locale.Text("发布服务器返回的更新清单无效。"));
            return release;
        }

        internal static T ReadManifest<T>(string route)
        {
            var request = Request(route);
            request.Headers[HttpRequestHeader.CacheControl] = "no-cache";
            using (var response = request.GetResponse())
            using (var reader = new StreamReader(response.GetResponseStream(), Encoding.UTF8))
            {
                var buffer = new char[4097];
                int length = reader.ReadBlock(buffer, 0, buffer.Length);
                if (length == buffer.Length)
                    throw new InvalidDataException(Locale.Text("更新清单过大。"));
                return Json.Deserialize<T>(new string(buffer, 0, length));
            }
        }

        public static void Download(Release release, string file, IEnumerable<string> saved = null)
        {
            DownloadPackage(Brand.Route + "/releases/HextechMayhem-" + release.buildId + ".zip", file, saved, release.signature);
        }

        /// <summary>Download a signed package, without the files that a saved one already holds.</summary>
        internal static void DownloadPackage(string route, string file, IEnumerable<string> saved, string signature)
        {
            if (saved != null && PackageDelta.Fetch(route, file, saved, PackageLimit))
                try
                {
                    using (var input = File.OpenRead(file)) VerifySignature(input, signature);
                    return;
                }
                catch (InvalidDataException) {}  // Never use it. Download the whole package.
            DownloadFile(route, file, PackageLimit);
        }

        /// <summary>The packages that stay on this PC to make the next download small.</summary>
        internal static IEnumerable<string> SavedPackages(string data)
        {
            return new[] { "packages", "matches" }.Select(name => Path.Combine(data, name)).Where(Directory.Exists)
                .SelectMany(folder => Directory.GetFiles(folder, "*.zip")).OrderByDescending(File.GetLastWriteTimeUtc);
        }

        /// <summary>Keep the newest package of the normal mod. An older one is no use any more.</summary>
        internal static void SavePackage(string data, string file, string name)
        {
            try
            {
                string folder = Path.Combine(data, "packages");
                Directory.CreateDirectory(folder);
                foreach (string old in Directory.GetFiles(folder, "*.zip")) File.Delete(old);
                File.Move(file, Path.Combine(folder, name + ".zip"));
            }
            catch (IOException) {}  // It is installed. The next download is just longer.
            catch (UnauthorizedAccessException) {}
        }

        private const int PackageLimit = 128 * 1024 * 1024;

        internal static void DownloadFile(string route, string file, int limit)
        {
            using (var response = Request(route).GetResponse())
            using (var source = response.GetResponseStream())
            using (var output = File.Create(file))
            {
                var buffer = new byte[65536];
                int total = 0;
                int read;
                while ((read = source.Read(buffer, 0, buffer.Length)) > 0)
                {
                    total += read;
                    if (total > limit)
                        throw new InvalidDataException(Locale.Text("更新包超过下载上限。"));
                    output.Write(buffer, 0, read);
                }
            }
        }

        public static HttpWebRequest Request(string route)
        {
            var request = WebRequest.CreateHttp(new Uri(Origin, route));
            request.AllowAutoRedirect = false;
            request.Timeout = 12000;
            request.ReadWriteTimeout = 15000;
            return request;
        }

        public static void Extract(string archive, Release release, string destination)
        {
            ExtractFolder(archive, release, destination, "HextechMayhem/");
            if (Dlc.BuildAt(destination) != release.buildId)
                throw new InvalidDataException(Locale.Text("包内 Build ID 与发布版本不符，或缺少必需文件。"));
        }

        internal static void ExtractFolder(string archive, Release release, string destination, string prefix)
        {
            using (var input = File.OpenRead(archive))
            {
                VerifySignature(input, release.signature);
                input.Position = 0;
                using (var zip = new ZipArchive(input, ZipArchiveMode.Read))
                {
                    string target = Path.GetFullPath(destination) + Path.DirectorySeparatorChar;
                    foreach (var entry in zip.Entries)
                    {
                        if (!entry.FullName.StartsWith(prefix, StringComparison.Ordinal))
                            continue;
                        string relative = entry.FullName.Substring(prefix.Length);
                        if (relative.Length == 0)
                            continue;
                        if (relative.IndexOfAny(new[] { '\\', ':' }) >= 0)
                            throw new InvalidDataException(Locale.Text("更新包含无效路径。"));
                        string file = Path.GetFullPath(Path.Combine(destination, relative));
                        if (!file.StartsWith(target, StringComparison.OrdinalIgnoreCase))
                            throw new InvalidDataException(Locale.Text("更新文件位于 Mod 目录之外。"));
                        if (relative.EndsWith("/", StringComparison.Ordinal))
                        {
                            Directory.CreateDirectory(file);
                            continue;
                        }
                        Directory.CreateDirectory(Path.GetDirectoryName(file));
                        using (var chunk = entry.Open())
                        using (var output = new FileStream(file, FileMode.CreateNew, FileAccess.Write))
                            chunk.CopyTo(output);
                    }
                }
            }
        }

        internal static void VerifySignature(Stream input, string signature)
        {
            using (var key = new RSACng())
            {
                key.FromXmlString(Resource("release-key.xml"));
                if (!key.VerifyData(input, Convert.FromBase64String(signature),
                    HashAlgorithmName.SHA256, RSASignaturePadding.Pkcs1))
                    throw new InvalidDataException(Locale.Text("更新文件签名无效。"));
            }
        }

        internal static string Resource(string name)
        {
            using (var reader = new StreamReader(Assembly.GetExecutingAssembly().GetManifestResourceStream(name)))
                return reader.ReadToEnd();
        }
    }

    internal sealed partial class Dlc
    {
        public readonly string Root;
        private readonly string work;
        private readonly string active;
        private readonly string previous;
        private readonly string displaced;
        private readonly string stage;
        private const string Marker = ".chm-launcher-installed";
        private const string PackageGuid = "{D44C5353-E6D0-402A-A6B7-4E4DC88A4C51}";

        public Dlc(string root)
        {
            Root = root;
            work = Path.Combine(root, ".chm-launcher");
            active = Path.Combine(root, "Assets", "DLC", "HextechMayhem");
            previous = Path.Combine(work, "previous");
            displaced = Path.Combine(work, "displaced");
            stage = Path.Combine(work, "stage");
        }

        // The developer panel is its own package. The Beta launcher always shows the active game.
        private string Normal
        {
            get
            {
#if CHM_ROOMS && CHM_DEV
                var folders = new MatchFolders(Root);
                if (folders.Retained || folders.ManualInstall) return Path.Combine(Root, "CHM-Set-Aside", "HextechMayhem");
#endif
                return active;
            }
        }
        public string Current
        {
            get
            {
#if CHM_ROOMS && !CHM_DEV
                // BNW and earlier room packages need not carry the ordinary CHM manifest.
                return MatchBuild.Installed(Root) ?? BuildAt(active);
#else
                return BuildAt(Normal);
#endif
            }
        }
        public string Previous { get { return BuildAt(previous); } }
        public bool Managed { get { return File.Exists(Path.Combine(Normal, Marker)); } }
        public bool Exists { get { return Directory.Exists(active); } }
        public bool RecoveryPending { get { return Directory.Exists(displaced); } }
#if CHM_ROOMS
        // A fully installed multiplayer mod stays in place until a requested change.
        public bool ChangePending { get { return RecoveryPending || (CanRestoreMatch && !new MatchFolders(Root).Retained); } }
#else
        public bool ChangePending { get { return RecoveryPending; } }
#endif
        public string PatchNotesFile { get { return Path.Combine(Normal, PatchNotes.FileName); } }
        public string EncyclopediaFile { get { return Path.Combine(Normal, EncyclopediaCatalog.FileName); } }
        public string EncyclopediaIcons { get { return Path.Combine(Normal, EncyclopediaCatalog.IconsName); } }

        private static bool IsChm(string path)
        {
            return HasPackage(path, "CHM.Civ5Pkg", PackageGuid);
        }

        private static bool HasPackage(string path, string name, string expected)
        {
            string manifest = Path.Combine(path, name);
            if (!File.Exists(manifest))
                return false;
            try
            {
                var guid = XDocument.Load(manifest).Root.Element("GUID");
                return guid != null && String.Equals(guid.Value.Trim(), expected, StringComparison.OrdinalIgnoreCase);
            }
            catch (System.Xml.XmlException)
            {
                return false;
            }
        }

        public static string BuildAt(string path)
        {
            if (!File.Exists(Path.Combine(path, "CvGameCore_Expansion2.dll")) ||
                !File.Exists(Path.Combine(path, "CHM_Gameplay.sql")) ||
                !File.Exists(Path.Combine(path, "build-id.txt")) || !IsChm(path))
                return null;
            string build = File.ReadAllText(Path.Combine(path, "build-id.txt")).Trim();
            return build.Length == 0 ? null : build;
        }

        public void Install(string archive, Updates.Release release, bool migrateLegacy = false)
        {
            using (Lock(migrateLegacy))
            {
                RecoverSwap();
                if (Updates.IsOlder(release.buildId, Current) || Updates.IsOlder(release.buildId, Previous))
                    throw new InvalidOperationException(Locale.Text("远端版本比本机已取得的版本更早。可使用当前包启动。"));
                DeleteOwnedDirectory(stage);
                Directory.CreateDirectory(stage);
                try
                {
                    Updates.Extract(archive, release, stage);
                    File.WriteAllText(Path.Combine(stage, Marker), release.buildId);
                    if (migrateLegacy)
                        MigrateLegacy();
                    SwitchTo(stage);
                }
                finally
                {
                    DeleteOwnedDirectory(stage);
                }
            }
        }

        public void Restore()
        {
            using (Lock())
            {
                RecoverSwap();
                RequireChmTarget();
                if (Previous == null)
                    throw new InvalidOperationException(Locale.Text("没有可恢复的上一版。"));
                SwitchTo(previous);
            }
        }

        public void Recover()
        {
            if (!ChangePending)
                return;
            using (Lock())
                RecoverSwap();
        }

        public void Remove()
        {
            if (!Exists && !RecoveryPending)
                return;
            using (Lock())
            {
                RecoverSwap();
                RequireChmTarget();
                if (!Exists)
                    return;
                // Moving first keeps saves and the original game untouched, even if cleanup fails.
                string removed = Path.Combine(work, "removed-" + Guid.NewGuid().ToString("N"));
                bool managed = Managed;
                Directory.Move(active, removed);
                if (managed)
                    DeleteOwnedDirectory(removed);
            }
        }

        public void MigrateLegacy()
        {
            Steam.RequireGameClosed(Root);
            if (!Steam.HasLegacyMsi())
                return;
            BackupLegacy(Steam.LegacyGameDirectory() ?? Root);
            Steam.RequireGameClosed(Root);
            Steam.UninstallLegacyMsi();
        }

        private static void BackupLegacy(string root)
        {
            Steam.RequireGameClosed(root);
            string source = Path.Combine(root, "Assets", "DLC", "HextechMayhem");
            string build = BuildAt(source);
            if (build == null)
                return;
            string backups = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                "HextechMayhem", "Launcher", "msi-backup");
            string backup = Path.Combine(backups, Guid.NewGuid().ToString("N"), "HextechMayhem");
            CopyDirectory(source, backup);
        }

        private FileStream Lock(bool migrateLegacy = false)
        {
            Steam.RequireGameClosed(Root);
#if CHM_ROOMS
            // Every change starts from the player's own mods.
            var folders = new MatchFolders(Root);
            if (folders.ManualInstall) throw new IOException(Locale.Text("请先将手动安装的对局模组移出 Assets/DLC。"));
            if (folders.Pending) folders.Restore();
#endif
            if (!migrateLegacy && Steam.HasLegacyMsi())
                throw new InvalidOperationException(Locale.Text("检测到旧版 Hextech Mayhem MSI，请从启动器确认迁移后重试。"));
            foreach (string directory in new[] { Root, Path.Combine(Root, "Assets"),
                Path.GetDirectoryName(active), active, work, previous, displaced, stage })
                RequireNormalDirectory(directory);
            Directory.CreateDirectory(work);
            var file = Path.Combine(work, "operation.lock");
            if (File.Exists(file) && (File.GetAttributes(file) & FileAttributes.ReparsePoint) != 0)
                throw new IOException(Locale.Text("启动器的操作记录路径无效。"));
            return new FileStream(file, FileMode.OpenOrCreate, FileAccess.ReadWrite, FileShare.None);
        }

        private void RequireChmTarget()
        {
            if (Exists && !IsChm(active))
                throw new InvalidOperationException(Locale.Text("目标目录无法识别为 Hextech Mayhem。请检查 {0}", active));
        }

        private void SwitchTo(string incoming)
        {
            Steam.RequireGameClosed(Root);
            if (Exists)
                Directory.Move(active, displaced);
            try
            {
                Directory.Move(incoming, active);
            }
            catch
            {
                if (RecoveryPending && !Exists)
                    Directory.Move(displaced, active);
                throw;
            }
            RecoverSwap();
        }

        private void RecoverSwap()
        {
            if (!RecoveryPending)
                return;
            if (!Exists)
            {
                Directory.Move(displaced, active);
                return;
            }
            if (Current == null)
                throw new IOException(Locale.Text("请检查当前 Mod 与待恢复目录 {0}", displaced));
            if (!File.Exists(Path.Combine(displaced, Marker)))
            {
                Directory.Move(displaced, Path.Combine(work, "original-" + Guid.NewGuid().ToString("N")));
                return;
            }
            DeleteOwnedDirectory(previous);
            Directory.Move(displaced, previous);
        }

        private static void CopyDirectory(string source, string target)
        {
            RequireNormalDirectory(source);
            Directory.CreateDirectory(target);
            foreach (string file in Directory.GetFiles(source))
            {
                if ((File.GetAttributes(file) & FileAttributes.ReparsePoint) != 0)
                    throw new IOException(Locale.Text("旧版 Mod 包含链接，请先手工备份。"));
                File.Copy(file, Path.Combine(target, Path.GetFileName(file)));
            }
            foreach (string child in Directory.GetDirectories(source))
                CopyDirectory(child, Path.Combine(target, Path.GetFileName(child)));
        }

        private static void DeleteOwnedDirectory(string directory)
        {
            if (!Directory.Exists(directory))
                return;
            RequireNormalDirectory(directory);
            foreach (string child in Directory.GetDirectories(directory))
                DeleteOwnedDirectory(child);
            foreach (string file in Directory.GetFiles(directory))
                File.Delete(file);
            Directory.Delete(directory);
        }

        private static void RequireNormalDirectory(string directory)
        {
            if (Directory.Exists(directory) && (File.GetAttributes(directory) & FileAttributes.ReparsePoint) != 0)
                throw new IOException(Locale.Text("启动器无法修改链接目录 {0}", directory));
        }
    }
}
