using Microsoft.Win32;
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.RegularExpressions;

namespace ChmLauncher
{
    internal static class Steam
    {
        private static readonly string[] Executables = {
            "CivilizationV", "CivilizationV_DX11", "CivilizationV_Tablet"
        };

        private const string SteamKey = @"SOFTWARE\Valve\Steam";
        private const string CivKey = @"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Steam App 8930";
        private const string ChmKey = @"Software\Hextech Mayhem\BNW";

        public static string[] GameDirectories()
        {
            var candidates = new List<string>();
            var registryLocations = new List<string>();
            var steamDirectories = new List<string> {
                RegistryValue(RegistryHive.CurrentUser, RegistryView.Default, SteamKey, "SteamPath")
            };
            foreach (var view in new[] { RegistryView.Registry32, RegistryView.Registry64 })
            {
                registryLocations.Add(RegistryValue(RegistryHive.LocalMachine, view, CivKey, "InstallLocation"));
                steamDirectories.Add(RegistryValue(RegistryHive.LocalMachine, view, SteamKey, "InstallPath"));
            }

            foreach (var steam in steamDirectories.Where(path => !String.IsNullOrEmpty(path)).Distinct())
            {
                var libraries = new List<string> { steam };
                var folders = ReadVdf(Path.Combine(steam, "steamapps", "libraryfolders.vdf"));
                foreach (var folder in ObjectAt(folders, "libraryfolders"))
                {
                    int number;
                    if (!Int32.TryParse(folder.Key, out number))
                        continue;
                    var modern = folder.Value as Dictionary<string, object>;
                    libraries.Add(modern == null ? folder.Value as string : TextAt(modern, "path"));
                }
                foreach (var library in libraries.Where(path => !String.IsNullOrEmpty(path) && Path.IsPathRooted(path)))
                {
                    var apps = Path.Combine(library, "steamapps");
                    var manifest = ObjectAt(ReadVdf(Path.Combine(apps, "appmanifest_8930.acf")), "AppState");
                    var name = TextAt(manifest, "installdir");
                    if (TextAt(manifest, "appid") == "8930" && name != null && name == Path.GetFileName(name))
                        candidates.Add(Path.Combine(apps, "common", name));
                }
            }

            var registeredLibraries = candidates.Where(IsBnw).Select(Normalize)
                .Distinct(StringComparer.OrdinalIgnoreCase).ToArray();
            return registeredLibraries.Length != 0 ? registeredLibraries : registryLocations.Where(IsBnw)
                .Select(Normalize).Distinct(StringComparer.OrdinalIgnoreCase).ToArray();
        }

        public static string Normalize(string path)
        {
            return Path.GetFullPath(path).TrimEnd(Path.DirectorySeparatorChar);
        }

        private static bool IsBnw(string path)
        {
            return !String.IsNullOrWhiteSpace(path) && Path.IsPathRooted(path) &&
                Executables.Any(name => File.Exists(Path.Combine(path, name + ".exe"))) &&
                File.Exists(Path.Combine(path, @"Assets\DLC\Expansion2\Expansion2.Civ5Pkg"));
        }

        public static void Start()
        {
            Process.Start(new ProcessStartInfo("steam://rungameid/8930") { UseShellExecute = true });
        }

        public static Process GameProcess(string root)
        {
            Process found = null;
            foreach (var name in Executables)
            {
                foreach (var process in Process.GetProcessesByName(name))
                {
                    try
                    {
                        if (found == null && String.Equals(process.MainModule.FileName,
                            Path.Combine(root, name + ".exe"), StringComparison.OrdinalIgnoreCase))
                        {
                            found = process;
                            continue;
                        }
                    }
                    catch (InvalidOperationException)
                    {
                        // The game may have exited between enumeration and reading the path.
                    }
                    catch (System.ComponentModel.Win32Exception)
                    {
                        // If Windows hides the executable path, treat it as in use.
                        if (found == null)
                        {
                            found = process;
                            continue;
                        }
                    }
                    process.Dispose();
                }
            }
            return found;
        }

        // GameProcess can also return an older game or one whose path Windows hid.
        internal static bool IsNewGame(string root, string path, DateTime started, DateTime requested)
        {
            return started >= requested && Executables.Any(name =>
                String.Equals(path, Path.Combine(root, name + ".exe"), StringComparison.OrdinalIgnoreCase));
        }

        public static void RequireGameClosed(string root)
        {
            using (var game = GameProcess(root))
                if (game != null)
                    throw new InvalidOperationException(Locale.Text("请先退出文明 5，再修改 Mod。"));
        }

        [DllImport("user32.dll")]
        private static extern bool IsIconic(IntPtr window);
        [DllImport("user32.dll")]
        private static extern bool ShowWindowAsync(IntPtr window, int command);
        [DllImport("user32.dll")]
        private static extern bool SetForegroundWindow(IntPtr window);

        /// <summary>Bring Civ V to the front. Windows only allows it right after the player used the launcher.</summary>
        public static void Show(Process game)
        {
            try
            {
                IntPtr window = game.MainWindowHandle;
                if (window == IntPtr.Zero) return;  // It is still starting and comes up by itself.
                if (IsIconic(window)) ShowWindowAsync(window, 9);  // SW_RESTORE
                SetForegroundWindow(window);
            }
            catch (InvalidOperationException) {}  // It has just closed.
        }

        /// <summary>End Civ V after the player agreed to lose unsaved progress. False when it is still open.</summary>
        public static bool Close(string root)
        {
            using (var game = GameProcess(root))
                try
                {
                    if (game == null) return true;
                    // Civ V answers this with its own question, which the player has already answered here.
                    game.CloseMainWindow();
                    if (!game.WaitForExit(3000)) game.Kill();
                    return game.WaitForExit(15000);
                }
                catch (InvalidOperationException) { return true; }  // It has just closed.
                catch (System.ComponentModel.Win32Exception) { return false; }  // It runs as administrator.
        }

        [DllImport("msi.dll", CharSet = CharSet.Unicode)]
        private static extern uint MsiEnumRelatedProducts(string upgradeCode, uint reserved, uint index,
            StringBuilder productCode);

        private static List<string> LegacyProducts()
        {
            var products = new List<string>();
            while (true)
            {
                var product = new StringBuilder(39);
                uint result = MsiEnumRelatedProducts("{C9FE86C6-B285-44EA-8768-4817A85C3A2C}",
                    0, (uint)products.Count, product);
                if (result == 259)
                    return products;
                if (result != 0)
                    throw new InvalidOperationException(Locale.Text("无法查询旧版 MSI 的登记，Windows 错误 {0}。", result));
                products.Add(product.ToString());
            }
        }

        public static bool HasLegacyMsi()
        {
            return LegacyProducts().Count != 0;
        }

        public static void UninstallLegacyMsi()
        {
            int code = 0;
            foreach (string product in LegacyProducts())
            {
                // Basic UI lets Windows Installer show its progress bar and the UAC prompt for the per-machine package.
                using (var msiexec = Process.Start(new ProcessStartInfo(
                    Path.Combine(Environment.SystemDirectory, "msiexec.exe"),
                    "/x " + product + " /passive /norestart") { UseShellExecute = false }))
                {
                    msiexec.WaitForExit();
                    if (msiexec.ExitCode != 0)
                        code = msiexec.ExitCode;
                }
            }
            if (HasLegacyMsi())
                throw new InvalidOperationException(Locale.Text(
                    "旧版尚未卸载（Windows Installer 代码 {0}）。如果取消了 Windows 授权，可再点一次重试。", code));
        }

        public static string LegacyGameDirectory()
        {
            return RegistryValue(RegistryHive.LocalMachine, RegistryView.Registry32, ChmKey, "GameDirectory")
                ?? RegistryValue(RegistryHive.CurrentUser, RegistryView.Registry32, ChmKey, "GameDirectory");
        }

        private static string RegistryValue(RegistryHive hive, RegistryView view, string key, string name)
        {
            using (var baseKey = RegistryKey.OpenBaseKey(hive, view))
            using (var subKey = baseKey.OpenSubKey(key))
                return subKey == null ? null : subKey.GetValue(name) as string;
        }

        private static readonly Regex Tokens = new Regex(
            @"""(?:\\.|[^""\\])*""|//[^\r\n]*|[{}]|[^\s{}""]+");

        private static Dictionary<string, object> ReadVdf(string file)
        {
            if (!File.Exists(file))
                return new Dictionary<string, object>(StringComparer.OrdinalIgnoreCase);
            string[] tokens = Tokens.Matches(File.ReadAllText(file)).Cast<Match>()
                .Select(match => match.Value)
                .Where(token => !token.StartsWith("//", StringComparison.Ordinal)).ToArray();
            int index = 0;
            return ReadObject(tokens, ref index);
        }

        private static Dictionary<string, object> ReadObject(string[] tokens, ref int index)
        {
            var result = new Dictionary<string, object>(StringComparer.OrdinalIgnoreCase);
            while (index < tokens.Length)
            {
                string key = tokens[index++];
                if (key == "}" || index == tokens.Length)
                    break;
                string value = tokens[index++];
                result[Unquote(key)] = value == "{" ? (object)ReadObject(tokens, ref index) : Unquote(value);
            }
            return result;
        }

        private static string Unquote(string token)
        {
            return token.StartsWith("\"", StringComparison.Ordinal)
                ? token.Substring(1, token.Length - 2).Replace(@"\\", @"\").Replace("\\\"", "\"")
                : token;
        }

        private static Dictionary<string, object> ObjectAt(Dictionary<string, object> entries, string name)
        {
            object value;
            if (entries.TryGetValue(name, out value) && value is Dictionary<string, object>)
                return (Dictionary<string, object>)value;
            return new Dictionary<string, object>(StringComparer.OrdinalIgnoreCase);
        }

        private static string TextAt(Dictionary<string, object> entries, string name)
        {
            object value;
            return entries.TryGetValue(name, out value) ? value as string : null;
        }
    }
}
