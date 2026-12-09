using System;
using System.Collections.Generic;
using System.Drawing;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text;

namespace ChmLauncher
{
    internal sealed class EncyclopediaCatalog : IDisposable
    {
        public const string FileName = "CHM_Encyclopedia.json";
        public const string IconsName = "CHM_EncyclopediaIcons.png";
        private const string PreviousFileName = "CHM_Encyclopedia.previous.json";
        private const string PreviousIconsName = "CHM_EncyclopediaIcons.previous.png";
        public static readonly string[] Tiers = { "白银", "黄金", "棱彩" };
        public string buildId { get; set; }
        public int iconSize { get; set; }
        public Card[] cards { get; set; }
        internal Image Icons { get; private set; }
        internal enum Rules { Any, Unrestricted, Barbarians, CityStates, Nukes }

        public static EncyclopediaCatalog Open(Dlc dlc)
        {
            string installed = dlc == null ? null : dlc.Current;
            EncyclopediaCatalog local = null;
            if (installed != null && File.Exists(dlc.EncyclopediaFile))
            {
                try
                {
                    using (var reader = File.OpenText(dlc.EncyclopediaFile))
                        local = Read(reader);
                    if (local.buildId != installed)
                        local = null;
                    else if (File.Exists(dlc.EncyclopediaIcons))
                    {
                        using (var stream = File.OpenRead(dlc.EncyclopediaIcons))
                            local.LoadIcons(stream);
                        return local;
                    }
                }
                catch (IOException) { }
                catch (ArgumentException) { }
                catch (InvalidOperationException) { }
            }

            var assembly = Assembly.GetExecutingAssembly();
            EncyclopediaCatalog builtIn;
            using (var reader = new StreamReader(assembly.GetManifestResourceStream(FileName)))
                builtIn = Read(reader);
            if (installed != null && installed != builtIn.buildId)
            {
                using (var stream = assembly.GetManifestResourceStream(PreviousFileName))
                {
                    if (stream != null)
                    {
                        EncyclopediaCatalog previous;
                        using (var reader = new StreamReader(stream))
                            previous = Read(reader);
                        if (previous.buildId == installed)
                        {
                            using (var icons = assembly.GetManifestResourceStream(PreviousIconsName) ??
                                assembly.GetManifestResourceStream(IconsName))
                                previous.LoadIcons(icons);
                            return previous;
                        }
                    }
                }
            }
            if (local != null && local.buildId != builtIn.buildId)
                return local; // A previously published text-only catalog still matches its installed game.
            using (var stream = assembly.GetManifestResourceStream(IconsName))
                builtIn.LoadIcons(stream);
            return builtIn;
        }

        private void LoadIcons(Stream stream)
        {
            using (var source = Image.FromStream(stream))
                Icons = new Bitmap(source);
        }

        public bool DrawIcon(Graphics graphics, Card card, Rectangle destination)
        {
            if (card == null || !card.icon.HasValue || Icons == null || iconSize <= 0)
                return false;
            int columns = Icons.Width / iconSize;
            int index = card.icon.Value;
            if (columns == 0 || index < 0 || index >= columns * (Icons.Height / iconSize))
                return false;
            var source = new Rectangle(index % columns * iconSize, index / columns * iconSize, iconSize, iconSize);
            graphics.DrawImage(Icons, destination, source, GraphicsUnit.Pixel);
            return true;
        }

        public void Dispose()
        {
            if (Icons != null)
                Icons.Dispose();
        }

        private static EncyclopediaCatalog Read(TextReader reader)
        {
            var catalog = Updates.Json.Deserialize<EncyclopediaCatalog>(reader.ReadToEnd());
            if (catalog == null || String.IsNullOrWhiteSpace(catalog.buildId) || catalog.cards == null ||
                catalog.cards.Length == 0)
                throw new InvalidDataException("找不到可读取的海克斯图鉴。");
            foreach (var card in catalog.cards)
                card.Prepare();
            return catalog;
        }

        public Card[] Find(string query, int tier, string family, int round, Rules rules)
        {
            string normalized = ChineseText.SearchForm(query.Trim());
            string[] terms = normalized.Split((char[])null, StringSplitOptions.RemoveEmptyEntries);
            return cards.Where(card => (tier < 0 || card.tier == tier) &&
                (family == null || card.family == family) &&
                (round == 0 || card.EligibleRounds.Contains(round)) && card.Matches(rules) &&
                terms.All(term => card.SearchText.IndexOf(term, StringComparison.Ordinal) >= 0))
                .OrderByDescending(card => card.code == normalized || card.SearchName == normalized ||
                    card.english.Equals(normalized, StringComparison.OrdinalIgnoreCase))
                .ToArray();
        }

        internal sealed class Card
        {
            public string code { get; set; }
            public int tier { get; set; }
            public string name { get; set; }
            public string english { get; set; }
            public string family { get; set; }
            public int? icon { get; set; }
            public bool barbarians { get; set; }
            public bool cityStates { get; set; }
            public bool nukes { get; set; }
            public Effect[] effects { get; set; }
            internal string SearchName { get; private set; }
            internal string SearchText { get; private set; }
            internal int[] EligibleRounds { get; private set; }

            public void Prepare()
            {
                if (tier < 0 || tier >= Tiers.Length || String.IsNullOrEmpty(code) || String.IsNullOrEmpty(name) ||
                    english == null || effects == null || effects.Length == 0 ||
                    effects.Any(effect => effect == null || effect.rounds == null || effect.rounds.Length == 0 ||
                        effect.text == null))
                    throw new InvalidDataException("海克斯卡文条目不完整。");
                SearchName = ChineseText.SearchForm(name);
                EligibleRounds = effects.SelectMany(effect => effect.rounds).OrderBy(round => round).ToArray();
                SearchText = ChineseText.SearchForm(String.Join("\n", new[] { code, name, english, Tiers[tier], family }
                    .Concat(effects.Select(effect => effect.text))));
            }

            public bool Matches(Rules filter)
            {
                switch (filter)
                {
                    case Rules.Unrestricted: return !barbarians && !cityStates && !nukes;
                    case Rules.Barbarians: return barbarians;
                    case Rules.CityStates: return cityStates;
                    case Rules.Nukes: return nukes;
                    default: return true;
                }
            }

            public override string ToString() { return code + " " + name + " " + Tiers[tier]; }
        }

        internal sealed class Effect
        {
            public int[] rounds { get; set; }
            public string text { get; set; }
        }
    }

    internal static class ChineseText
    {
        private static readonly Dictionary<string, string> Variants = ReadVariants();

        public static string SearchForm(string text)
        {
            var normalized = new StringBuilder(text.Length);
            var characters = StringInfo.GetTextElementEnumerator(text.Normalize(NormalizationForm.FormKC));
            while (characters.MoveNext())
            {
                string letter = characters.GetTextElement();
                string simplified;
                normalized.Append(Variants.TryGetValue(letter, out simplified) ? simplified : letter);
            }
            return normalized.ToString().ToUpperInvariant();
        }

        private static Dictionary<string, string> ReadVariants()
        {
            var variants = new Dictionary<string, string>(StringComparer.Ordinal);
            using (var reader = new StreamReader(Assembly.GetExecutingAssembly().GetManifestResourceStream("TSCharacters.txt")))
            {
                string line;
                while ((line = reader.ReadLine()) != null)
                {
                    if (line.Length == 0 || line[0] == '#')
                        continue;
                    string[] entry = line.Split(new[] { '\t', ' ' }, StringSplitOptions.RemoveEmptyEntries);
                    variants[entry[0]] = entry[1];
                }
            }
            return variants;
        }
    }
}
