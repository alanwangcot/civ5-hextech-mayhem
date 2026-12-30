using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text;
using System.Web.Script.Serialization;

namespace ChmLauncher
{
    /// <summary>One answer to the launcher's own pages.</summary>
    internal sealed class PageReply
    {
        internal const string JsonType = "application/json; charset=utf-8";
        private static readonly JavaScriptSerializer Json = new JavaScriptSerializer { MaxJsonLength = Int32.MaxValue };
        internal readonly int Status;
        internal readonly string Type;
        internal readonly byte[] Data;

        internal PageReply(string type, byte[] data, int status = 200)
        {
            Type = type;
            Data = data;
            Status = status;
        }

        internal PageReply(object value, int status = 200) : this(JsonType, Encoding.UTF8.GetBytes(Write(value)), status) {}

        internal static string Write(object value) { return Json.Serialize(value); }

        internal static T Read<T>(string text) { return Json.Deserialize<T>(text); }
    }

    /// <summary>
    /// Everything the launcher's pages only read: their files, texts, the encyclopedia and
    /// the patch notes. It all comes from this EXE or the installed mod, never from a network.
    /// </summary>
    internal sealed class LauncherPages
    {
        private static readonly Dictionary<string, string[]> Files = new Dictionary<string, string[]> {
            { "/", new[] { "ui/index.html", "text/html; charset=utf-8" } },
            { "/ui.css", new[] { "ui/ui.css", "text/css; charset=utf-8" } },
            { "/ui.js", new[] { "ui/ui.js", "text/javascript; charset=utf-8" } },
            { "/campaign.jpg", new[] { "campaign.jpg", "image/jpeg" } },
            { "/hextech.ico", new[] { "hextech.ico", "image/x-icon" } }
        };
        private EncyclopediaCatalog catalog;
        private string opened;

        /// <summary>Answer a GET request, or null for an address that is not here.</summary>
        internal PageReply Get(Uri address, Dlc dlc)
        {
            string path = address.AbsolutePath;
            string[] file;
            if (Files.TryGetValue(path, out file))
                return new PageReply(file[1], Bytes(file[0]));
            var query = Query(address);
            switch (path)
            {
                case "/api/words":
                    return new PageReply(Locale.Page());
                case "/api/encyclopedia":
                    return new PageReply(Catalog(dlc).Options(Number(query, "speed", 3)));
                case "/api/cards":
                    return new PageReply(Catalog(dlc).Results(Text(query, "query"), Number(query, "tier", 3),
                        Number(query, "category", 6), Number(query, "round", 99), Number(query, "rules", 4)));
                case "/api/card":
                    var card = Catalog(dlc).Details(Text(query, "code"), Number(query, "round", 99), Number(query, "speed", 3));
                    return card == null ? null : new PageReply(card);
                case "/api/odds":
                    var odds = Catalog(dlc).Odds();
                    return odds == null ? null : new PageReply(odds);
                case "/encyclopedia.png":
                    var icons = Catalog(dlc).Icons;
                    return icons == null ? null : new PageReply("image/png", icons);
                case "/api/notes":
                    string installed = dlc == null ? null : dlc.Current;
                    return new PageReply(PatchNotes.Open(installed, dlc == null ? null : dlc.PatchNotesFile).Page());
                case "/api/video":
                    return new PageReply(VideoSettings.Page(GameDiagnostics.Profile, VideoSettings.Screens));
                case "/api/licenses":
                    return new PageReply(new[] { "LICENSE", "WebView2-LICENSE", "OpenCC-LICENSE" }.Select(name =>
                        new { name, text = Updates.Resource(name) }));
                default:
                    return null;
            }
        }

        // Card names and search words depend on the language, so a changed one reads the catalog again.
        private EncyclopediaCatalog Catalog(Dlc dlc)
        {
            string wanted = Locale.Language + "|" + (dlc == null ? "" : dlc.Root + "|" + dlc.Current);
            if (catalog == null || opened != wanted)
            {
                catalog = EncyclopediaCatalog.Open(dlc);
                opened = wanted;
            }
            return catalog;
        }

        internal static byte[] Bytes(string resource)
        {
            using (var stream = Assembly.GetExecutingAssembly().GetManifestResourceStream(resource))
            using (var copy = new MemoryStream())
            {
                stream.CopyTo(copy);
                return copy.ToArray();
            }
        }

        private static Dictionary<string, string> Query(Uri address)
        {
            var values = new Dictionary<string, string>();
            foreach (string pair in address.Query.TrimStart('?').Split(new[] { '&' }, StringSplitOptions.RemoveEmptyEntries))
            {
                int equals = pair.IndexOf('=');
                if (equals > 0)
                    values[pair.Substring(0, equals)] = Uri.UnescapeDataString(pair.Substring(equals + 1));
            }
            return values;
        }

        private static string Text(Dictionary<string, string> query, string name)
        {
            string value;
            return query.TryGetValue(name, out value) ? value : "";
        }

        private static int Number(Dictionary<string, string> query, string name, int most)
        {
            int value;
            return Int32.TryParse(Text(query, name), out value) ? Math.Max(0, Math.Min(most, value)) : 0;
        }
    }
}
