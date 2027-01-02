#if CHM_WEB
using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Runtime.CompilerServices;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

namespace ChmLauncher
{
    /// <summary>
    /// The launcher stays one file, so Microsoft's WebView2 libraries are inside it.
    /// The browser itself is part of Windows 11 and of most Windows 10 installations.
    /// </summary>
    internal static class WebParts
    {
        /// <summary>Why WebView2 cannot be used, or null when it is only not installed.</summary>
        internal static string Problem;

        // Nothing may touch a WebView2 class before this.
        internal static void Register()
        {
            var loaded = new Dictionary<string, Assembly>();
            AppDomain.CurrentDomain.AssemblyResolve += (sender, wanted) => {
                string name = new AssemblyName(wanted.Name).Name;
                Assembly found;
                // Loading the same file twice would make two different sets of classes.
                if (!loaded.TryGetValue(name, out found) && name.StartsWith("Microsoft.Web.WebView2.", StringComparison.Ordinal) &&
                    Assembly.GetExecutingAssembly().GetManifestResourceNames().Contains(name + ".dll"))
                    loaded.Add(name, found = Assembly.Load(LauncherPages.Bytes(name + ".dll")));
                return found;
            };
        }

        internal static bool Ready(string data)
        {
            try
            {
                Open(Path.Combine(data, "webview2", Environment.Is64BitProcess ? "x64" : "x86"));
                return true;
            }
            catch (Exception error)
            {
                if (error.GetType().Name != "WebView2RuntimeNotFoundException")
                    Problem = error.Message;
                return false;
            }
        }

        [MethodImpl(MethodImplOptions.NoInlining)]
        private static void Open(string folder)
        {
            string file = Path.Combine(folder, "WebView2Loader.dll");
            byte[] loader = LauncherPages.Bytes("WebView2Loader." + Path.GetFileName(folder) + ".dll");
            if (!File.Exists(file) || !File.ReadAllBytes(file).SequenceEqual(loader))
            {
                Directory.CreateDirectory(folder);
                File.WriteAllBytes(file, loader);
            }
            CoreWebView2Environment.SetLoaderDllFolderPath(folder);
            CoreWebView2Environment.GetAvailableBrowserVersionString();
        }
    }

    /// <summary>
    /// Two browser views in one window. The shell shows the launcher's own pages from this EXE and
    /// may use the launcher's commands. The site view lies over the middle of it and shows the match
    /// website. It can only name the player's room and hand over a code to open the game.
    /// </summary>
    internal sealed class WebShell : IDisposable
    {
        private const string Address = "https://launcher.invalid/";
        private const string Headers = "Content-Security-Policy: default-src 'none'; script-src 'self'; style-src 'self'; " +
            "img-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'\n" +
            "X-Content-Type-Options: nosniff\nCache-Control: no-store\nContent-Type: ";
        // The right-click menu keeps only these.
        private static readonly string[] Edits = { "undo", "redo", "cut", "copy", "paste", "selectAll" };

        private sealed class Order
        {
            public string name { get; set; }
            public string value { get; set; }
            public bool on { get; set; }
            public int top { get; set; }
            public int bottom { get; set; }
        }

        private sealed class SiteMessage
        {
            public string name { get; set; }
            public string room { get; set; }
            public string state { get; set; }
            public string join { get; set; }
        }

        private readonly Form window;
        private readonly Uri home;
        private readonly WebView2 shell = View(), site = View();
        private CoreWebView2Environment environment;
        private LauncherState state;
        private bool greeted, launching, wanted, told;
        private int top, bottom, crashes;
        private string link = "loading", language, player, room, stage;
        private ulong navigation;

        /// <summary>Answer a request from the launcher's own pages.</summary>
        internal Func<Uri, PageReply> Page;
        /// <summary>A command from the launcher's own pages, with its text and its switch.</summary>
        internal Action<string, string, bool> Command;
        /// <summary>Go back to an open Civ V. Gets the player's room if it can be entered. False when that needs a code.</summary>
        internal Func<string, bool> Return;
        /// <summary>A room code from the website.</summary>
        internal Action<string> Join;
        /// <summary>Open an address in the player's browser.</summary>
        internal Action<string> Browse;
        /// <summary>The browser has stopped for good.</summary>
        internal Action<string> Broken;

        internal WebShell(Form window, Uri home)
        {
            this.window = window;
            this.home = home;
            shell.Dock = DockStyle.Fill;
            window.Controls.Add(site);
            window.Controls.Add(shell);
            Place();
            window.ClientSizeChanged += Resized;
        }

        private static WebView2 View()
        {
            return new WebView2 { DefaultBackgroundColor = Brand.Background, AllowExternalDrop = false };
        }

        internal async Task Start(string folder)
        {
            // An older browser than this SDK's is fine. Newer features are optional below.
            environment = await CoreWebView2Environment.CreateAsync(null, folder,
                new CoreWebView2EnvironmentOptions { TargetCompatibleBrowserVersion = "109.0.1518.46" });
            await shell.EnsureCoreWebView2Async(environment);
            var pages = shell.CoreWebView2;
            Restrict(pages);
            pages.Settings.IsZoomControlEnabled = false;
            // The launcher answers every request of its own pages, so none reaches a network.
            pages.AddWebResourceRequestedFilter("*", CoreWebView2WebResourceContext.All);
            pages.WebResourceRequested += Serve;
            pages.NavigationStarting += (sender, args) => args.Cancel = args.Uri != Address;
            pages.FrameNavigationStarting += (sender, args) => args.Cancel = true;
            pages.NewWindowRequested += (sender, args) => args.Handled = true;
            pages.WebMessageReceived += FromShell;
            pages.Navigate(Address);

            await site.EnsureCoreWebView2Async(environment);
            var web = site.CoreWebView2;
            Restrict(web);
            web.NavigationStarting += Leaving;
            web.FrameNavigationStarting += (sender, args) => args.Cancel = !AtHome(args.Uri);
            web.NewWindowRequested += (sender, args) => {
                args.Handled = true;
                if (args.IsUserInitiated) Outside(args.Uri);
            };
            web.NavigationCompleted += Arrived;
            web.WebMessageReceived += FromSite;
            GoHome();
        }

        private void Restrict(CoreWebView2 view)
        {
            var settings = view.Settings;
            settings.AreHostObjectsAllowed = false;
            settings.AreDevToolsEnabled = false;
            settings.AreDefaultScriptDialogsEnabled = false;
            settings.AreBrowserAcceleratorKeysEnabled = false;
            settings.IsBuiltInErrorPageEnabled = false;
            settings.IsStatusBarEnabled = false;
            settings.IsPasswordAutosaveEnabled = false;
            settings.IsGeneralAutofillEnabled = false;
            // Both views only ever open one known address.
            Optional(() => settings.IsReputationCheckingRequired = false);
            view.PermissionRequested += (sender, args) => args.State = CoreWebView2PermissionState.Deny;
            view.DownloadStarting += (sender, args) => {
                string name = SaveName(args.DownloadOperation.Uri, args.DownloadOperation.ContentDisposition);
                // Only a same-site match export may open a file dialog. Keep the embedded login session.
                if (view != site.CoreWebView2 || name == null || window.IsDisposed || !window.IsHandleCreated)
                {
                    args.Cancel = true;
                    args.Handled = true;
                    return;
                }
                var deferred = args.GetDeferral();
                Later(() => {
                    try
                    {
                        using (var dialog = new SaveFileDialog {
                            FileName = name, Filter = "Civilization V|*.Civ5Save", DefaultExt = "Civ5Save",
                            InitialDirectory = Path.Combine(GameDiagnostics.Profile, "Saves", "multi")
                        })
                        {
                            if (dialog.ShowDialog(window) == DialogResult.OK &&
                                dialog.FileName.EndsWith(".Civ5Save", StringComparison.OrdinalIgnoreCase))
                                args.ResultFilePath = dialog.FileName;
                            else args.Cancel = true;
                        }
                    }
                    finally { deferred.Complete(); }
                });
            };
            view.ContextMenuRequested += (sender, args) => {
                for (int i = args.MenuItems.Count - 1; i >= 0; i--)
                    if (!Edits.Contains(args.MenuItems[i].Name)) args.MenuItems.RemoveAt(i);
                args.Handled = args.MenuItems.Count == 0;
            };
            view.ProcessFailed += Failed;
            Optional(() => view.BasicAuthenticationRequested += (sender, args) => args.Cancel = true);
            Optional(() => view.LaunchingExternalUriScheme += (sender, args) => args.Cancel = true);
            Optional(() => view.SaveAsUIShowing += (sender, args) => args.Cancel = true);
            Optional(() => view.ScreenCaptureStarting += (sender, args) => args.Cancel = true);
        }

        private static void Optional(Action set)
        {
            try { set(); }
            catch (NotImplementedException) {}  // The installed browser is older than this feature.
            catch (InvalidCastException) {}
        }

        // Windows and dialogs may not open inside an event of the browser.
        private void Later(Action action)
        {
            if (!window.IsDisposed && window.IsHandleCreated) window.BeginInvoke(action);
        }

        private void Serve(object sender, CoreWebView2WebResourceRequestedEventArgs args)
        {
            PageReply reply = null;
            try
            {
                if (args.Request.Method == "GET" && args.Request.Uri.StartsWith(Address, StringComparison.Ordinal))
                    reply = Page(new Uri(args.Request.Uri));
            }
            catch (Exception error) { reply = new PageReply(new { error = error.Message }, 500); }
            reply = reply ?? new PageReply(new { error = "404" }, 404);
            args.Response = environment.CreateWebResourceResponse(new MemoryStream(reply.Data), reply.Status,
                reply.Status == 200 ? "OK" : "Error", Headers + reply.Type);
        }

        private void FromShell(object sender, CoreWebView2WebMessageReceivedEventArgs args)
        {
            if (args.Source != Address) return;
            var order = PageReply.Read<Order>(args.TryGetWebMessageAsString());
            switch (order.name)
            {
                case "hello":
                    greeted = true;
                    Push();
                    break;
                case "place":
                    top = Math.Max(0, order.top);
                    bottom = Math.Max(0, order.bottom);
                    wanted = order.on;
                    Place();
                    break;
                case "home": GoHome(); break;
                case "launch": Later(Launch); break;
                default: Later(() => Command(order.name, order.value, order.on)); break;
            }
        }

        // The website is outside the launcher. Take only the agreed messages from it.
        private void FromSite(object sender, CoreWebView2WebMessageReceivedEventArgs args)
        {
            SiteMessage message;
            try
            {
                string text = args.TryGetWebMessageAsString();
                if (!AtHome(args.Source) || text.Length > 500) return;
                message = PageReply.Read<SiteMessage>(text);
            }
            catch (ArgumentException) { return; }
            catch (InvalidOperationException) { return; }
            if (message == null) return;
            if (message.join != null)
            {
                string code = RoomLink.Code("chm://join/" + message.join);
                if (code != null) Later(() => Join(code));
                return;
            }
            player = message.name;
            room = message.room;
            stage = message.state;
            told = true;
            Push();
            if (!launching) return;
            launching = false;
            if (room == null) Later(() => Command(OutsideRoom, null, false));
            else Tell(new { launch = true });
        }

        private bool AtHome(string address)
        {
            Uri uri;
            return Uri.TryCreate(address, UriKind.Absolute, out uri) && uri.Scheme == home.Scheme &&
                uri.Host == home.Host && uri.Port == home.Port;
        }

        private string SaveName(string address, string disposition)
        {
            if (!IsSave(address)) return null;
            var match = System.Text.RegularExpressions.Regex.Match(disposition ?? "",
                @"\Aattachment; filename=""(CHM-m[0-9]+-T[0-9]+(?:-final)?\.Civ5Save)""\z");
            return match.Success ? match.Groups[1].Value : null;
        }

        private bool IsSave(string address)
        {
            return AtHome(address) && new Uri(address).AbsolutePath == "/api/save";
        }

        private void Leaving(object sender, CoreWebView2NavigationStartingEventArgs args)
        {
            if (AtHome(args.Uri))
            {
                // A download cancels browser navigation while leaving the match page in place.
                if (!IsSave(args.Uri)) navigation = args.NavigationId;
                return;
            }
            args.Cancel = true;
            string code = RoomLink.Code(args.Uri) ?? RoomLink.Package(args.Uri);
            if (code != null) Later(() => Join(code));
            else if (args.IsUserInitiated) Outside(args.Uri);
        }

        private void Outside(string address)
        {
            string package = RoomLink.Package(address);
            if (package != null) { Later(() => Join(package)); return; }
            if (IsSave(address)) { Later(() => site.CoreWebView2.Navigate(address)); return; }
            Uri uri;
            if (Uri.TryCreate(address, UriKind.Absolute, out uri) &&
                (uri.Scheme == Uri.UriSchemeHttp || uri.Scheme == Uri.UriSchemeHttps))
                Later(() => Browse(uri.AbsoluteUri));
        }

        private void Arrived(object sender, CoreWebView2NavigationCompletedEventArgs args)
        {
            // A page left before it was complete also ends here.
            if (args.NavigationId != navigation) return;
            bool there = args.IsSuccess || args.HttpStatusCode >= 400 && args.HttpStatusCode < 500;
            link = there ? "open" : "offline";
            language = null;
            if (!there) launching = false;
            Place();
            Push();
        }

        private void GoHome()
        {
            if (site.CoreWebView2 == null) return;
            if (link != "open") link = "loading";
            Push();
            site.CoreWebView2.Navigate(home.AbsoluteUri);
        }

        // The Beta installation can start locally whether or not the website is reachable.
        private string OutsideRoom
        {
            get
            {
#if CHM_DEV
                return link == "offline" ? "use" : "multi";
#else
                return "play";
#endif
            }
        }

        private string Alone
        {
            get
            {
                if (link == "offline") return OutsideRoom;
                return link == "open" && told && (room == null || stage == "over" || stage == "aside" || stage == "closed") ? OutsideRoom : null;
            }
        }

        // The website knows whether the player can start. It answers with a room code or says what is missing.
        private void Launch()
        {
            if (Return(link == "open" && (stage == "ready" || stage == "playing") ? room : null)) return;
            if (Alone != null)
            {
                Command(Alone, null, false);
                return;
            }
            if (link == "open" && new Uri(site.CoreWebView2.Source).AbsolutePath == "/")
            {
                Tell(new { launch = true });
                return;
            }
            // Another page, such as the live view, cannot answer. The first message says the main page is ready.
            launching = true;
            if (link != "loading") GoHome();
        }

        private void Tell(object message)
        {
            site.CoreWebView2.PostWebMessageAsJson(PageReply.Write(message));
        }

        private void Resized(object sender, EventArgs args) { Place(); }

        // Out of sight, the site view keeps its size and stays awake, so the room on the launch button stays right.
        private void Place()
        {
            int width = window.ClientSize.Width, height = window.ClientSize.Height - top - bottom;
            if (width <= 0 || height <= 0) return;
            bool shown = wanted && link == "open";
            if (!shown && site.Left == 0 && site.ContainsFocus) shell.Focus();
            site.SetBounds(shown ? 0 : -width - 1, top, width, height);
            site.TabStop = shown;
        }

        internal void Show(LauncherState now)
        {
            state = now;
            Push();
        }

        private void Push()
        {
            string speech = Locale.Language == Locale.English ? "en" : "zh";
            if (link == "open" && language != speech)
            {
                language = speech;
                Tell(new { language });
            }
            if (greeted && state != null)
                shell.CoreWebView2.PostWebMessageAsJson(PageReply.Write(new {
                    launcher = state, site = new { link, player, room, state = stage, alone = Alone }
                }));
        }

        private void Failed(object sender, CoreWebView2ProcessFailedEventArgs args)
        {
            if (args.ProcessFailedKind == CoreWebView2ProcessFailedKind.BrowserProcessExited || ++crashes > 5)
                Later(() => Broken(args.ProcessFailedKind.ToString()));
            else if (args.ProcessFailedKind == CoreWebView2ProcessFailedKind.RenderProcessExited)
                Later(() => {
                    if (sender == site.CoreWebView2) GoHome();
                    else shell.CoreWebView2.Navigate(Address);
                });
        }

        public void Dispose()
        {
            window.ClientSizeChanged -= Resized;
            site.Dispose();
            shell.Dispose();
        }
    }

    internal sealed partial class Launcher
    {
        private WebShell web;
        private LauncherPages pages;

        private void CreateWeb()
        {
            MinimumSize = new Size(1000, 650);
            ClientSize = new Size(1280, 800);
            Load += delegate {
                // Small screens and large scaling leave less room than that.
                var area = Screen.FromControl(this).WorkingArea;
                MinimumSize = new Size(Math.Min(MinimumSize.Width, area.Width), Math.Min(MinimumSize.Height, area.Height));
                Size = new Size(Math.Min(Width, area.Width), Math.Min(Height, area.Height));
                Location = new Point(area.X + (area.Width - Width) / 2, area.Y + (area.Height - Height) / 2);
            };
            pages = new LauncherPages();
            web = new WebShell(this, Updates.Site) {
                Page = address => address.AbsolutePath == "/api/report" ? ReportPage() : pages.Get(address, dlc),
                Command = Command,
                Return = ReturnToGame,
                Join = async code => await OpenRoom(code),
                Browse = address => Browse(address, "无法打开网页。{0}"),
                Broken = UsePlain
            };
            show = () => {
                Text = Locale.Text(Brand.Name);
                web.Show(state);
            };
            Shown += async delegate {
                try
                {
                    // An administrator's browser gets its own folder. It must not share one with the normal browser.
                    await web.Start(Path.Combine(data, state.elevated ? "web-admin" : "web"));
                }
                catch (Exception error)
                {
                    if (!IsDisposed) UsePlain(error.Message);
                }
            };
        }

        private PageReply ReportPage()
        {
            return report == null ? null : new PageReply(new {
                summary = report.Summary, preview = report.Preview, dump = report.HasDump
            });
        }

        private void UsePlain(string problem)
        {
            if (web == null) return;
            web.Dispose();
            web = null;
            MinimumSize = Size.Empty;
            CreatePlain(problem);
            RefreshControls();
        }
    }
}
#endif
