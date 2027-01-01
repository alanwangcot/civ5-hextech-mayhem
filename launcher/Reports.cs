using System;
using System.Collections.Generic;
using System.Diagnostics.Eventing.Reader;
using System.Globalization;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;
using System.Xml.Linq;

namespace ChmLauncher
{
    internal sealed class BugReport
    {
        public const int Limit = 5 * 1024 * 1024;
        public readonly string Id = Guid.NewGuid().ToString("N");
        private readonly string build;
        private readonly Crash crash;
        private readonly Dictionary<string, string> logs = new Dictionary<string, string>();
        private const int DumpLimit = 4 * 1024 * 1024;
        private byte[] dump;
        private string dumpName;
        private DateTime dumpTime;
        private string dumpStatus;
        public bool HasDump { get { return dump != null; } }
        private static readonly UTF8Encoding Utf8 = new UTF8Encoding(false, true);
        private static readonly Regex PrivateText = new Regex(
            @"(?im)\b(?:token|password|authorization|cookie|api[_ -]?key|secret)\s*[:=][^\r\n]*" +
            @"|\bSTEAM_\d+:\d+:\d+\b|\b7656119\d{10}\b|\b(?:\d{1,3}\.){3}\d{1,3}\b" +
            @"|\b(?:[a-f0-9]{0,4}:){2,}[a-f0-9:]{0,16}\b" +
            @"|\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b" +
            @"|[A-Za-z]:[\\/][^\r\n""<>|]+");

        public BugReport(string build, Crash crash, DateTime? sessionStart, string profile, string gameDirectory = null)
        {
            this.build = build;
            this.crash = crash;
            string directory = Path.Combine(profile, "Logs");
            string[] names = sessionStart.HasValue ? new[] { "Lua.log", "Database.log" } :
                new[] { "Lua.log", "Database.log", "xml.log", "Localization.log", "net_message_debug.log" };
            foreach (string name in names)
            {
                try
                {
                    string path = Path.Combine(directory, name);
                    if (!File.Exists(path) || (sessionStart.HasValue &&
                        File.GetLastWriteTimeUtc(path) < sessionStart.Value))
                        continue;
                    using (var log = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite))
                    {
                        const int tailBytes = 256 * 1024;
                        bool partial = log.Length > tailBytes;
                        if (partial)
                            log.Position = log.Length - tailBytes;
                        var bytes = new byte[Math.Min(log.Length, tailBytes)];
                        int length = 0;
                        int read;
                        while (length < bytes.Length &&
                            (read = log.Read(bytes, length, bytes.Length - length)) > 0)
                            length += read;
                        int start = partial ? Array.IndexOf(bytes, (byte)'\n', 0, length) + 1 : 0;
                        if (!partial || start > 0)
                            logs.Add(name, Redact(Utf8.GetString(bytes, start, length - start)));
                    }
                }
                catch (IOException) { }
                catch (UnauthorizedAccessException) { }
                catch (DecoderFallbackException) { }
            }
            if (!sessionStart.HasValue)
                CollectDump(gameDirectory);
        }

        // Hang reports contain only the new dump and version metadata. Manual reports
        // still let the player preview logs and choose the latest crash from Civ V.
        private BugReport(string build, string hang)
        {
            this.build = build;
            dumpName = "hang.mdmp";
            dumpTime = File.GetLastWriteTimeUtc(hang);
            dump = File.ReadAllBytes(hang);
        }

        internal static bool QueueHang(string build, string hang, string queue)
        {
            if (new FileInfo(hang).Length > DumpLimit) return false;
            var report = new BugReport(build, hang);
            Directory.CreateDirectory(queue);
            string path = Path.Combine(queue, report.Id + ".zip");
            report.Save(path + ".tmp", String.Empty, true);
            File.Move(path + ".tmp", path);
            return true;
        }

        private void CollectDump(string gameDirectory)
        {
            dumpStatus = Locale.Text("未找到文明 5 的崩溃转储。");
            if (!Directory.Exists(gameDirectory))
                return;

            try
            {
                var newest = new DirectoryInfo(gameDirectory).EnumerateFiles("*.mdmp")
                    .Where(file => String.Equals(file.Extension, ".mdmp", StringComparison.OrdinalIgnoreCase))
                    .OrderByDescending(file => file.LastWriteTimeUtc).FirstOrDefault();
                if (newest == null)
                    return;

                using (var stream = newest.Open(FileMode.Open, FileAccess.Read, FileShare.Read))
                {
                    if (stream.Length > DumpLimit)
                    {
                        dumpStatus = Locale.Text("最新崩溃转储超过 4 MiB，无法附加。");
                        return;
                    }
                    if (stream.Length == 0)
                    {
                        dumpStatus = Locale.Text("最新崩溃转储是空文件。");
                        return;
                    }

                    using (var reader = new BinaryReader(stream))
                        dump = reader.ReadBytes((int)stream.Length);
                }
                dumpName = newest.Name;
                dumpTime = newest.LastWriteTimeUtc;
                dumpStatus = Locale.Text("最新转储 {0}", dumpName) + Environment.NewLine +
                    dumpTime.ToLocalTime().ToString("yyyy-MM-dd HH:mm:ss") + " · " +
                    ((dump.Length + 1023) / 1024) + " KiB";
            }
            catch (IOException) { dumpStatus = Locale.Text("无法读取最新崩溃转储。"); }
            catch (UnauthorizedAccessException) { dumpStatus = Locale.Text("无法读取最新崩溃转储。"); }
        }

        public string Summary
        {
            get
            {
                return Locale.Text("Mod 版本：{0}", build ?? Locale.Text("未安装")) + Environment.NewLine +
                    (logs.Count == 0 ? Locale.Text("本次报告没有可用的游戏日志。") :
                    Locale.Text("游戏日志见下方预览。")) + Environment.NewLine + dumpStatus;
            }
        }

        public string Preview
        {
            get
            {
                return String.Join(Environment.NewLine + Environment.NewLine,
                    logs.Select(log => log.Key + Environment.NewLine + log.Value));
            }
        }

        public void Save(string path, string steps, bool includeDump = false)
        {
            using (var file = File.Create(path))
            using (var zip = new ZipArchive(file, ZipArchiveMode.Create))
            {
                var metadata = new {
                    reportId = Id,
                    launcherVersion = Brand.Version,
                    buildId = build == null ? null : Redact(build),
                    timestamp = DateTime.UtcNow.ToString("o", CultureInfo.InvariantCulture),
                    crash = crash,
                    dump = includeDump && HasDump ? new {
                        name = dumpName,
                        timestamp = dumpTime.ToString("o", CultureInfo.InvariantCulture)
                    } : null,
                    steps = Redact(steps)
                };
                Add(zip, "report.json", Updates.Json.Serialize(metadata));
                foreach (var log in logs)
                    Add(zip, log.Key, log.Value);
                if (includeDump && HasDump)
                    using (var entry = zip.CreateEntry("crash.mdmp").Open())
                        entry.Write(dump, 0, dump.Length);
            }
        }

        public static string Send(string path)
        {
            var request = Updates.Request(Brand.Route + "/v1/reports");
            request.Method = "POST";
            request.ContentType = "application/zip";
            using (var input = File.OpenRead(path))
            {
                if (input.Length > Limit)
                    throw new IOException(Locale.Text("报告超过 5 MiB。"));
                request.ContentLength = input.Length;
                using (var stream = request.GetRequestStream())
                    input.CopyTo(stream);
            }
            using (var response = request.GetResponse())
            using (var body = new StreamReader(response.GetResponseStream()))
            {
                var buffer = new char[1025];
                int length = body.ReadBlock(buffer, 0, buffer.Length);
                if (length == buffer.Length)
                    throw new IOException(Locale.Text("报告服务返回了无效回执。"));
                var receipt = Updates.Json.Deserialize<Dictionary<string, string>>(new string(buffer, 0, length));
                string id;
                if (receipt == null || !receipt.TryGetValue("reportId", out id) ||
                    id != Path.GetFileNameWithoutExtension(path))
                    throw new IOException(Locale.Text("报告服务返回了无效回执。"));
                return id;
            }
        }

        private static string Redact(string text)
        {
            return PrivateText.Replace(text, Locale.Text("[已隐藏]"));
        }

        private static void Add(ZipArchive zip, string name, string content)
        {
            using (var writer = new StreamWriter(zip.CreateEntry(name).Open(), Utf8))
                writer.Write(content);
        }
    }

    internal sealed class Crash
    {
        public string module { get; set; }
        public string code { get; set; }

        public static Crash Find(int pid, DateTime startedUtc, string gamePath)
        {
            const string filter = "*[System[Provider[@Name='Application Error'] and EventID=1000]]";
            var query = new EventLogQuery("Application", PathType.LogName, filter) { ReverseDirection = true };
            using (var reader = new EventLogReader(query))
            {
                for (int i = 0; i < 20; i++)
                {
                    using (var entry = reader.ReadEvent())
                    {
                        if (entry == null || !entry.TimeCreated.HasValue ||
                            entry.TimeCreated.Value.ToUniversalTime() < startedUtc)
                            return null;
                        var root = XDocument.Parse(entry.ToXml()).Root;
                        XNamespace ns = root.GetDefaultNamespace();
                        var data = root.Element(ns + "EventData");
                        if (data == null)
                            continue;
                        var fields = data.Elements(ns + "Data").Where(item => item.Attribute("Name") != null)
                            .ToDictionary(item => item.Attribute("Name").Value, item => item.Value);
                        string processId, path, code, module;
                        if (!fields.TryGetValue("ProcessId", out processId) ||
                            !fields.TryGetValue("AppPath", out path) ||
                            !String.Equals(path, gamePath, StringComparison.OrdinalIgnoreCase) ||
                            !fields.TryGetValue("ExceptionCode", out code) ||
                            !fields.TryGetValue("ModuleName", out module))
                            continue;
                        int actualPid;
                        bool hex = processId.StartsWith("0x", StringComparison.OrdinalIgnoreCase);
                        if (!Int32.TryParse(hex ? processId.Substring(2) : processId,
                            hex ? NumberStyles.HexNumber : NumberStyles.Integer, CultureInfo.InvariantCulture,
                            out actualPid) || actualPid != pid)
                            continue;
                        if (Regex.IsMatch(module, @"\A[\w. -]{1,100}\z") &&
                            Regex.IsMatch(code, @"\A(?:0x)?[0-9a-fA-F]{8}\z"))
                            return new Crash { module = module, code = code };
                    }
                }
            }
            return null;
        }
    }
}
