using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;
using System.Windows.Forms;

namespace ChmLauncher
{
    /// <summary>
    /// The video options of Civ V's own menu, read from and written to its settings file.
    /// Civ V keeps one file for DirectX 11 and one for DirectX 9, and saves the one it runs with.
    /// </summary>
    internal static class VideoSettings
    {
        // The options, their section and their highest value. The menu's lists start at 0 in the same order.
        private static readonly Dictionary<string, KeyValuePair<string, int>> Options = new Dictionary<string, KeyValuePair<string, int>> {
            { "FullScreen", In("UserSettings", 1) },
            { "WaitForVSync", In("UserSettings", 1) },
            { "MSAASamples", In("UserSettings", 8) },
            { "LeaderQuality", In("LeaderheadSettings", 3) },
            { "UseGPUDecompress", In("LeaderheadSettings", 1) },
            { "OverlayLevel", In("GraphicsDetailSettings", 2) },
            { "ShadowLevel", In("GraphicsDetailSettings", 3) },
            { "FOWLevel", In("GraphicsDetailSettings", 3) },
            { "TerrainDetailLevel", In("GraphicsDetailSettings", 3) },
            { "TerrainTessLevel", In("GraphicsDetailSettings", 2) },
            { "TerrainShadowQuality", In("GraphicsDetailSettings", 3) },
            { "TerrainWaterQuality", In("GraphicsDetailSettings", 2) },
            { "TextureQuality", In("GraphicsDetailSettings", 1) },
            { "HDStrategicView", In("GraphicsDetailSettings", 1) },
            { "MinimizeGrayTiles", In("GraphicsDetailSettings", 1) },
            { "FadeShadows", In("GraphicsDetailSettings", 1) }
        };
        // The sizes that Civ V offers for its window.
        private static readonly Size[] Windows = {
            new Size(2560, 2048), new Size(2560, 1600), new Size(1920, 1200), new Size(1920, 1080), new Size(1680, 1050),
            new Size(1600, 1200), new Size(1440, 900), new Size(1400, 1050), new Size(1366, 768), new Size(1280, 1024),
            new Size(1280, 960), new Size(1280, 800), new Size(1024, 768)
        };
        private const string Width = "WindowResX", Height = "WindowResY";

        private static KeyValuePair<string, int> In(string section, int most) { return new KeyValuePair<string, int>(section, most); }

        private static string Newest(string profile)
        {
            return new[] { "GraphicsSettingsDX11.ini", "GraphicsSettingsDX9.ini" }.Select(name => Path.Combine(profile, name))
                .Where(File.Exists).OrderByDescending(path => File.GetLastWriteTimeUtc(path)).FirstOrDefault();
        }

        /// <summary>What the page shows. Without a file, Civ V has not run on this PC yet.</summary>
        internal static object Page(string profile, Size screen)
        {
            string file = Newest(profile);
            if (file == null) return new { file = (string)null };
            string text = File.ReadAllText(file, Encoding.GetEncoding(28591));
            var values = new Dictionary<string, int>();
            foreach (string name in Options.Keys)
            {
                int value;
                // An option that this file lacks is not offered.
                if (Find(text, name, out value)) values[name] = value;
            }
            int width, height;
            string window = Find(text, Width, out width) && Find(text, Height, out height) ? width + "x" + height : null;
            var windows = Windows.Where(size => size.Width <= screen.Width && size.Height <= screen.Height)
                .Select(size => size.Width + "x" + size.Height).ToList();
            if (window != null && !windows.Contains(window)) windows.Insert(0, window);
            return new { file = Path.GetFileNameWithoutExtension(file).EndsWith("DX9") ? "DirectX 9" : "DirectX 11", values, window, windows };
        }

        internal static Size Screens { get { return new Size(Screen.AllScreens.Max(s => s.Bounds.Width), Screen.AllScreens.Max(s => s.Bounds.Height)); } }

        /// <summary>Write the options that the player changed. Every other byte of the file stays as it is.</summary>
        internal static void Save(string profile, Dictionary<string, string> changes)
        {
            string file = Newest(profile);
            if (file == null) throw new FileNotFoundException(Locale.Text("请先启动一次文明 5，让它生成画面设置。"));
            GameDiagnostics.Edit(file, text => {
                foreach (var change in changes)
                {
                    var size = Regex.Match(change.Value ?? "", @"\A([1-9][0-9]{2,3})x([1-9][0-9]{2,3})\z");
                    KeyValuePair<string, int> option;
                    int value;
                    if (change.Key == "window" && size.Success)
                    {
                        text = GameDiagnostics.SetOption(text, "UserSettings", Width, size.Groups[1].Value);
                        text = GameDiagnostics.SetOption(text, "UserSettings", Height, size.Groups[2].Value);
                    }
                    else if (Options.TryGetValue(change.Key, out option) && Int32.TryParse(change.Value, out value) &&
                        value >= 0 && value <= option.Value && (change.Key != "MSAASamples" || value == 1 || value == 2 || value == 4 || value == 8))
                        text = GameDiagnostics.SetOption(text, option.Key, change.Key, value.ToString());
                    else throw new InvalidDataException(change.Key + " = " + change.Value);
                }
                return text;
            });
        }

        private static bool Find(string text, string name, out int value)
        {
            var found = Regex.Match(text, @"^[ \t]*" + name + @"[ \t]*=[ \t]*([0-9]+)", RegexOptions.Multiline | RegexOptions.IgnoreCase);
            return Int32.TryParse(found.Groups[1].Value, out value);
        }
    }
}
