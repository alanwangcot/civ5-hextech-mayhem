using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.RegularExpressions;

namespace ChmLauncher
{
    /// <summary>
    /// What players call a build, such as Beta 1.0.16. The names come from the patch notes in this EXE and in
    /// the installed mod, and from the update server for a newer one. So no release needs a list of its own.
    /// </summary>
    internal static class VersionNames
    {
        private static readonly Regex MatchBuild = new Regex(@"\A(\d{1,6}\.\d{1,6}\.\d{1,6})-([0-9a-f]{7})[0-9a-f]*(-bnw)?-mp-probe\z");
        private static readonly Dictionary<string, string> Known = new Dictionary<string, string>();

        static VersionNames() { Learn(Updates.Resource(PatchNotes.FileName)); }

        // A Beta number identifies the patch notes. Invitations and signed packages use the entire ID.
        internal static string ReleaseId(string build)
        {
            var match = MatchBuild.Match(build ?? "");
            return match.Success && !match.Groups[3].Success ? match.Groups[1].Value : build;
        }

        internal static string Of(string build)
        {
            if (build == null) return null;
            var match = MatchBuild.Match(build);
            if (match.Success)
            {
                if (!match.Groups[3].Success && !match.Groups[1].Value.StartsWith("0.", StringComparison.Ordinal))
                    return "Beta " + match.Groups[1].Value;
                return Locale.Text(match.Groups[3].Success ? "原版对战版 {0}" : "对战版 {0}", match.Groups[2].Value);
            }
            string name;
            lock (Known) return Known.TryGetValue(build, out name) ? name : build;
        }

        internal static void Learn(string build, string name)
        {
            // The name isn't signed. It is only shown, so it has to look like one.
            if (build != null && name != null && Regex.IsMatch(name, @"\A[A-Za-z]{2,12} [0-9][0-9.]{0,15}\z"))
                lock (Known) Known[build] = name;
        }

        /// <summary>The installed mod can be newer than this launcher.</summary>
        internal static void LearnFrom(string notes)
        {
            try { if (File.Exists(notes)) Learn(File.ReadAllText(notes)); }
            catch (IOException) {}
            catch (UnauthorizedAccessException) {}
        }

        private static void Learn(string text)
        {
            try
            {
                var notes = Updates.Json.Deserialize<PatchNotes>(text);
                if (notes == null || notes.entries == null) return;
                foreach (var entry in notes.entries.Where(e => e != null)) Learn(entry.id, entry.version);
            }
            catch (ArgumentException) {}
            catch (InvalidOperationException) {}
        }
    }
}
