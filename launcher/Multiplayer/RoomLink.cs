// Copyright (c) 2026 Alan Wang
// The website opens this launcher with chm://join/CODE. The code works once,
// for one player in one room. Nothing else in the link is used.
using Microsoft.Win32;
using System;
using System.IO;
using System.IO.Pipes;
using System.Net;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Web.Script.Serialization;

namespace ChmLauncher
{
    internal static class RoomLink
    {
        private const string Pipe = "CHM.RoomLink";

        internal static string Code(string link)
        {
            var match = Regex.Match(link ?? "", @"\Achm://join/([0-9A-Za-z]{10})/?\z");
            return match.Success ? match.Groups[1].Value : null;
        }

        // A match history link selects a signed build. It never specifies a URL or a local path.
        internal static string Package(string link)
        {
            var match = Regex.Match(link ?? "", @"\Achm://package/([0-9A-Za-z._-]{1,80}-mp-probe)/?\z");
            return match.Success ? match.Groups[1].Value : null;
        }

        // Windows sends the links to whichever launcher ran last.
        internal static void Register(string launcher)
        {
            string command = "\"" + launcher + "\" \"%1\"";
            using (var key = Registry.CurrentUser.CreateSubKey(@"Software\Classes\chm"))
            using (var open = key.CreateSubKey(@"shell\open\command"))
            {
                if ((string)open.GetValue("") == command) return;
                key.SetValue("", "URL:Hextech Mayhem");
                key.SetValue("URL Protocol", "");
                open.SetValue("", command);
            }
        }

        /// <summary>Sent instead of a code when the player starts the launcher a second time.</summary>
        internal const string Reveal = "window";

        [DllImport("user32.dll")]
        private static extern bool AllowSetForegroundWindow(int process);

        // A launcher that is already open takes the code over, and with it the right to bring a window to the front.
        internal static bool Send(string code)
        {
            AllowSetForegroundWindow(-1);
            try
            {
                using (var pipe = new NamedPipeClientStream(".", Pipe, PipeDirection.Out))
                {
                    pipe.Connect(3000);
                    byte[] data = Encoding.ASCII.GetBytes(code);
                    pipe.Write(data, 0, data.Length);
                    return true;
                }
            }
            catch (TimeoutException) { return false; }
            catch (IOException) { return false; }
        }

        /// <param name="opened">Gets a room code, or null to show the window.</param>
        internal static void Listen(Action<string> opened)
        {
            var thread = new Thread(() => {
                while (true)
                {
                    try
                    {
                        using (var pipe = new NamedPipeServerStream(Pipe, PipeDirection.In, 1))
                        {
                            pipe.WaitForConnection();
                            var data = new byte[128];
                            string text = Encoding.ASCII.GetString(data, 0, pipe.Read(data, 0, data.Length)), code = Code("chm://join/" + text) ?? Package("chm://package/" + text);
                            if (code != null || text == Reveal) opened(code);
                        }
                    }
                    catch (IOException) { Thread.Sleep(1000); }
                }
            });
            thread.IsBackground = true;
            thread.Start();
        }

        internal sealed class Refused : IOException
        {
            internal Refused(string code) : base(code) {}
        }

        // The website answered, but not now or not to this.
        internal sealed class Declined : WebException
        {
            internal readonly int Answer;
            internal Declined(int status) : base("HTTP " + status) { Answer = status; }
        }

        internal static T Post<T>(Uri site, string path, object body)
        {
            var json = new JavaScriptSerializer();
            var request = WebRequest.CreateHttp(new Uri(site, "/api/" + path));
            request.Method = "POST";
            request.ContentType = "application/json";
            request.Headers["Origin"] = site.GetLeftPart(UriPartial.Authority);
            request.Timeout = request.ReadWriteTimeout = 8000;
            request.AllowAutoRedirect = false;
            request.AutomaticDecompression = DecompressionMethods.GZip;
            byte[] data = Encoding.UTF8.GetBytes(json.Serialize(body));
            request.ContentLength = data.Length;
            using (var stream = request.GetRequestStream()) stream.Write(data, 0, data.Length);
            try
            {
                using (var response = request.GetResponse())
                using (var reader = new StreamReader(response.GetResponseStream(), Encoding.UTF8))
                    return json.Deserialize<T>(reader.ReadToEnd());
            }
            catch (WebException error)
            {
                using (var response = error.Response as HttpWebResponse)
                {
                    int status = response == null ? 0 : (int)response.StatusCode;
                    if (status == 401 || status == 403) throw new Refused(response.StatusCode.ToString());
                    if (status >= 400 && status < 500) throw new Declined(status);
                }
                throw;
            }
        }
    }
}
