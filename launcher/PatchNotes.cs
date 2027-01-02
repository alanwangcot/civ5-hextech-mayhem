using System;
using System.IO;
using System.Linq;

namespace ChmLauncher
{
    internal sealed class PatchNotes
    {
        public const string FileName = "CHM_PatchNotes.json";
        public string buildId { get; set; }
        public Entry[] entries { get; set; }

        internal sealed class Entry
        {
            public string id { get; set; }
            public string version { get; set; }
            public string date { get; set; }
            public bool preview { get; set; }
            public string[] title { get; set; }
            public Section[] sections { get; set; }

            public override string ToString()
            {
                return preview ? version + " · " + Locale.Text("开发预览") : version;
            }
        }

        internal sealed class Section
        {
            public string[] heading { get; set; }
            public string[][] items { get; set; }
        }

        /// <summary>The history as its page shows it, in the player's language.</summary>
        internal object Page()
        {
            return new {
                channel = Locale.Text(Brand.Edition.Length == 0 ? "正式版" : "开发版"),
                entries = entries.Select(entry => new {
                    entry.id, label = entry.ToString(), entry.date,
                    title = Locale.CardText(entry.title[0], entry.title[1]),
                    sections = entry.sections.Select(section => new {
                        heading = Locale.CardText(section.heading[0], section.heading[1]),
                        items = section.items.Select(item => Locale.CardText(item[0], item[1]))
                    })
                })
            };
        }

        public static PatchNotes Open(string installed, string path)
        {
            var bundled = Updates.Json.Deserialize<PatchNotes>(Updates.Resource(FileName));
            installed = VersionNames.ReleaseId(installed);
            // Both editions share one game folder. Keep our own history after a channel switch or rollback.
            if (!Updates.IsOlder(VersionNames.ReleaseId(bundled.buildId), installed) || !File.Exists(path))
                return bundled;

            try
            {
                var local = Updates.Json.Deserialize<PatchNotes>(File.ReadAllText(path));
                if (local != null && VersionNames.ReleaseId(local.buildId) == installed && local.entries != null &&
                    local.entries.Length > 0 && local.entries.All(Readable))
                    return local;
            }
            catch (IOException) { }
            catch (UnauthorizedAccessException) { }
            catch (ArgumentException) { }
            catch (InvalidOperationException) { }
            return bundled;
        }

        private static bool Readable(Entry entry)
        {
            return entry != null && !String.IsNullOrEmpty(entry.version) && IsPair(entry.title) &&
                entry.sections != null && entry.sections.Length > 0 &&
                entry.sections.All(s => s != null && IsPair(s.heading) && s.items != null && s.items.All(IsPair));
        }

        private static bool IsPair(string[] text)
        {
            return text != null && text.Length == 2 && text.All(value => !String.IsNullOrEmpty(value));
        }
    }
}
