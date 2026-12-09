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
            string path = Path.Combine(profile, "config.ini");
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

            string newline = original.Contains("\r\n") || !original.Contains("\n") ? "\r\n" : "\n";
            string updated = SetOption(original, "Debugging", "EnableLuaDebugLibrary", "1", newline);
            updated = SetOption(updated, "Debug", "LoggingEnabled", "1", newline);
            updated = SetOption(updated, "Debug", "MessageLog", "1", newline);
            updated = SetOption(updated, "Debug", "MoveReports", "0", newline);
            if (updated == original)
                return;

            Directory.CreateDirectory(profile);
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

        private static string SetOption(string text, string section, string key, string value, string newline)
        {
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
