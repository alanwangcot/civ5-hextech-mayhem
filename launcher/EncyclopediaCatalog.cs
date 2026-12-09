using System;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Reflection;

namespace ChmLauncher
{
    internal sealed class EncyclopediaCatalog : IDisposable
    {
        public const string FileName = "CHM_Encyclopedia.json";
        public const string IconsName = "CHM_EncyclopediaIcons.png";
        private const string PreviousFileName = "CHM_Encyclopedia.previous.json";
        private const string PreviousIconsName = "CHM_EncyclopediaIcons.previous.png";
        public static readonly string[] Tiers = { "白银", "黄金", "棱彩" };
        private static readonly string[] CategoryNames = {
            "全部效果分类", "经济与生产", "城市与地块", "科研与文化", "军事与机动", "外交与探索", "其他"
        };
        public string buildId { get; set; }
        public int iconSize { get; set; }
        public Card[] cards { get; set; }
        internal Image Icons { get; private set; }
        internal bool HasEnglish { get { return cards.All(card => card.effects.All(effect =>
            !String.IsNullOrEmpty(effect.english))); } }
        internal enum Rules { Any, Unrestricted, Barbarians, CityStates, Nukes }
        internal enum Category { Any, Economy, Cities, Science, Military, Diplomacy, Other }

        internal static string CategoryLabel(Category category)
        {
            return Locale.Text(CategoryNames[(int)category]);
        }

        private static Category CategoryOf(string family)
        {
            switch (Locale.SearchForm(family ?? String.Empty))
            {
                case "国库":
                case "生产":
                    return Category.Economy;
                case "城市":
                case "地块":
                case "成长":
                case "奇观":
                    return Category.Cities;
                case "科研":
                case "文化":
                case "信仰":
                case "伟人":
                    return Category.Science;
                case "战斗":
                case "机动":
                case "征兵":
                case "核子计画":
                case "核子计划":
                    return Category.Military;
                case "外交":
                case "探索":
                    return Category.Diplomacy;
                default:
                    return Category.Other;
            }
        }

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
                        if (local.HasEnglish)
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
                            if (local != null)
                                local.Dispose();
                            return previous;
                        }
                    }
                }
            }
            if (local != null && local.buildId != builtIn.buildId)
                return local; // A previously published text-only catalog still matches its installed game.
            if (local != null)
                local.Dispose();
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
                throw new InvalidDataException(Locale.Text("找不到可读取的海克斯图鉴。"));
            foreach (var card in catalog.cards)
                card.Prepare();
            return catalog;
        }

        public Card[] Find(string query, int tier, Category category, int round, Rules rules)
        {
            string normalized = Locale.SearchForm(query.Trim());
            string[] terms = normalized.Split((char[])null, StringSplitOptions.RemoveEmptyEntries);
            return cards.Where(card => (tier < 0 || card.tier == tier) &&
                (category == Category.Any || card.EffectCategory == category) &&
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
            public string englishFamily { get; set; }
            public int? icon { get; set; }
            public bool barbarians { get; set; }
            public bool cityStates { get; set; }
            public bool nukes { get; set; }
            public Effect[] effects { get; set; }
            internal string SearchName { get; private set; }
            internal string SearchText { get; private set; }
            internal int[] EligibleRounds { get; private set; }
            internal Category EffectCategory { get; private set; }
            internal string NameLabel { get { return Locale.CardText(name, english); } }
            internal string TierLabel { get { return Locale.Text(Tiers[tier]); } }

            public void Prepare()
            {
                if (tier < 0 || tier >= Tiers.Length || String.IsNullOrEmpty(code) || String.IsNullOrEmpty(name) ||
                    english == null || effects == null || effects.Length == 0 ||
                    effects.Any(effect => effect == null || effect.rounds == null || effect.rounds.Length == 0 ||
                        effect.text == null))
                    throw new InvalidDataException(Locale.Text("海克斯卡文条目不完整。"));
                SearchName = Locale.SearchForm(name);
                EffectCategory = CategoryOf(family);
                EligibleRounds = effects.SelectMany(effect => effect.rounds).OrderBy(round => round).ToArray();
                SearchText = Locale.SearchForm(String.Join("\n", new[] { code, name, english, Tiers[tier], family,
                    englishFamily, CategoryNames[(int)EffectCategory], CategoryLabel(EffectCategory) }
                    .Concat(effects.SelectMany(effect => new[] { effect.text, effect.english }))));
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

            public override string ToString() { return code + " " + NameLabel + " " + TierLabel; }
        }

        internal sealed class Effect
        {
            public int[] rounds { get; set; }
            public string text { get; set; }
            public string english { get; set; }
            internal string DisplayText { get { return Locale.CardText(text, english); } }
        }
    }
}
