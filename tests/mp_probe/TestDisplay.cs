// Copyright (c) 2026 Alan Wang
// SPDX-License-Identifier: GPL-3.0-only
// Run Civ V in a 1920x1200 window during a PC test, then give the
// player's own display settings back.
using System.IO;
using System.Text;
using System.Text.RegularExpressions;

namespace ChmLauncher
{
    internal sealed class TestDisplay
    {
        private const int Width = 1920, Height = 1200;
        // The file may hold any code page. Keep every other byte as it is.
        private static readonly Encoding Bytes = Encoding.GetEncoding(28591);
        private readonly string settings, own;

        internal TestDisplay(string profile)
        {
            settings = Path.Combine(profile, "GraphicsSettingsDX11.ini");
            own = settings + ".chm-test";
        }

        internal bool Pending { get { return File.Exists(own); } }

        /// <returns>False when Civ V has not saved its display settings yet.</returns>
        internal bool Apply()
        {
            if (!File.Exists(settings)) return false;
            string text = File.ReadAllText(settings, Bytes);
            foreach (var value in new[] { new[] { "FullScreen", "0" }, new[] { "WindowResX", Width.ToString() },
                                          new[] { "WindowResY", Height.ToString() } })
            {
                var line = new Regex("(?m)^(" + value[0] + "[ \\t]*=[ \\t]*)-?[0-9]+");
                if (!line.IsMatch(text)) return false;
                text = line.Replace(text, "${1}" + value[1]);
            }
            File.Copy(settings, own);
            File.WriteAllText(settings, text, Bytes);
            return true;
        }

        internal void Restore()
        {
            if (!Pending) return;
            File.Copy(own, settings, true);
            File.Delete(own);
        }
    }
}
