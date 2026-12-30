using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Reflection;
using System.Text;

namespace ChmLauncher
{
    internal static class Locale
    {
        public const string English = "en";
        public const string Simplified = "zh-Hans";
        public const string Traditional = "zh-Hant";
        public static readonly string[] Languages = { Simplified, Traditional, English };
        public static readonly string[] LanguageNames = { "简体中文", "繁體中文", "English" };
        private static readonly Lazy<Dictionary<string, string>> EnglishText =
            new Lazy<Dictionary<string, string>>(() => ReadPairs("LauncherEnglish.tsv", false));
        private static readonly Lazy<Dictionary<string, string>> ToTraditional =
            new Lazy<Dictionary<string, string>>(() => ReadPairs("STCharacters.txt", true));
        private static readonly Lazy<Dictionary<string, string>> ToSimplified =
            new Lazy<Dictionary<string, string>>(() => ReadPairs("TSCharacters.txt", true));

        private static string language = DefaultLanguage(CultureInfo.CurrentUICulture);
        public static string Language { get { return language; } }

        public static string DefaultLanguage(CultureInfo culture)
        {
            for (; !String.IsNullOrEmpty(culture.Name); culture = culture.Parent)
                if (culture.Name == Simplified || culture.Name == "zh-CHS" ||
                    culture.Name == "zh-CN" || culture.Name == "zh-SG")
                    return Simplified;
            return English;
        }

        public static void Select(string saved)
        {
            language = Array.IndexOf(Languages, saved) >= 0 ? saved : DefaultLanguage(CultureInfo.CurrentUICulture);
        }

        public static string Text(string message, params object[] values)
        {
            string translated;
            if (Language == English && EnglishText.Value.TryGetValue(message, out translated))
                message = translated;
            else if (Language == Traditional)
                message = ConvertCharacters(message, ToTraditional.Value);
            return values.Length == 0 ? message : String.Format(message, values);
        }

        // The launcher's pages word their own labels the same way as Text.
        internal static object Page()
        {
            return new {
                language, languages = Languages, names = LanguageNames,
                words = language == English ? EnglishText.Value : null,
                letters = language == Traditional ? ToTraditional.Value : null
            };
        }

        public static string CardText(string chinese, string english)
        {
            if (Language == English && !String.IsNullOrEmpty(english))
                return english;
            return Language == Simplified ? ConvertCharacters(chinese, ToSimplified.Value) : chinese;
        }

        public static string SearchForm(string text)
        {
            return ConvertCharacters(text.Normalize(NormalizationForm.FormKC), ToSimplified.Value).ToUpperInvariant();
        }

        private static string ConvertCharacters(string text, Dictionary<string, string> mappings)
        {
            if (String.IsNullOrEmpty(text))
                return text;
            var converted = new StringBuilder(text.Length);
            var characters = StringInfo.GetTextElementEnumerator(text);
            while (characters.MoveNext())
            {
                string character = characters.GetTextElement();
                string replacement;
                converted.Append(mappings.TryGetValue(character, out replacement) ? replacement : character);
            }
            return converted.ToString();
        }

        private static Dictionary<string, string> ReadPairs(string resource, bool firstChoice)
        {
            var pairs = new Dictionary<string, string>(StringComparer.Ordinal);
            using (var reader = new StreamReader(Assembly.GetExecutingAssembly().GetManifestResourceStream(resource)))
            {
                string line;
                while ((line = reader.ReadLine()) != null)
                {
                    if (line.Length == 0 || line[0] == '#')
                        continue;
                    int tab = line.IndexOf('\t');
                    string output = line.Substring(tab + 1);
                    if (firstChoice)
                        output = output.Split(' ')[0];
                    pairs.Add(line.Substring(0, tab), output);
                }
            }
            return pairs;
        }
    }
}
