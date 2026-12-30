using System;
using System.IO;
using System.Text;
using System.Text.RegularExpressions;

namespace ChmLauncher
{
    internal static class GameDiagnostics
    {
        public static readonly string Profile = Path.Combine(Environment.GetFolderPath(
            Environment.SpecialFolder.MyDocuments), "My Games", "Sid Meier's Civilization 5");

        public static void EnableLogging(string profile)
        {
            Directory.CreateDirectory(profile);
            Edit(Path.Combine(profile, "config.ini"), text => {
                text = SetOption(text, "Debugging", "EnableLuaDebugLibrary", "1");
                text = SetOption(text, "Debug", "LoggingEnabled", "1");
                text = SetOption(text, "Debug", "MessageLog", "1");
                return SetOption(text, "Debug", "MoveReports", "0");
            });
        }

        /// <summary>Change one of Civ V's settings files, if there is anything to change.</summary>
        internal static void Edit(string path, Func<string, string> change)
        {
            string original = String.Empty;
            // Round-trip files without a BOM byte for byte, including localized values.
            Encoding encoding = Encoding.GetEncoding(28591);
            if (File.Exists(path))
            {
                using (var reader = new StreamReader(path, encoding))
                {
                    original = reader.ReadToEnd();
                    encoding = reader.CurrentEncoding;
                }
            }

            string updated = change(original);
            if (updated == original)
                return;

            string temporary = path + ".chm.tmp";
            try
            {
                File.WriteAllText(temporary, updated, encoding);
                if (File.Exists(path))
                    File.Replace(temporary, path, null);
                else
                    File.Move(temporary, path);
            }
            finally
            {
                File.Delete(temporary);
            }
        }

        internal static string SetOption(string text, string section, string key, string value)
        {
            string newline = text.Contains("\r\n") || !text.Contains("\n") ? "\r\n" : "\n";
            string heading = @"^[ \t]*\[" + section + @"\][^\r\n]*\r?$";
            var block = new Regex(heading + @"[\s\S]*?(?=^[ \t]*\[|\z)",
                RegexOptions.Multiline | RegexOptions.IgnoreCase);
            string option = key + " = " + value + newline;
            if (!block.IsMatch(text))
                return text + (text.Length > 0 && !text.EndsWith("\n") ? newline : "") +
                    "[" + section + "]" + newline + option;

            return block.Replace(text, match => {
                string body = match.Value;
                var setting = new Regex(@"^([ \t]*" + key + @"[ \t]*=[ \t]*)[^ \t;#\r\n]*",
                    RegexOptions.Multiline | RegexOptions.IgnoreCase);
                if (setting.IsMatch(body))
                    return setting.Replace(body, "${1}" + value);
                int endOfHeading = body.IndexOf('\n') + 1;
                return endOfHeading == 0 ? body + newline + option : body.Insert(endOfHeading, option);
            });
        }
    }
}
