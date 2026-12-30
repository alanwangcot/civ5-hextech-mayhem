// Serves the pages of a compiled launcher on this computer, for test_launcher_window_browser.py.
// The answers come from the launcher's own code. LauncherPageServer.exe LAUNCHER.exe PORT
using System;
using System.IO;
using System.Net;
using System.Reflection;

internal static class LauncherPageServer
{
    private const BindingFlags Any = BindingFlags.Static | BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic;

    private static void Main(string[] args)
    {
        var launcher = Assembly.Load(File.ReadAllBytes(args[0]));
        Type locale = launcher.GetType("ChmLauncher.Locale", true), type = launcher.GetType("ChmLauncher.LauncherPages", true);
        object pages = Activator.CreateInstance(type, true);
        var get = type.GetMethod("Get", Any);
        var listener = new HttpListener();
        listener.Prefixes.Add("http://127.0.0.1:" + args[1] + "/");
        listener.Start();
        Console.WriteLine("ready");
        while (true)
        {
            var context = listener.GetContext();
            string language = context.Request.Headers["X-Language"];
            if (context.Request.Url.AbsolutePath == "/stop") return;
            object reply = null;
            string problem = "404";
            try
            {
                locale.GetMethod("Select", Any).Invoke(null, new object[] { language });
                reply = get.Invoke(pages, new object[] { context.Request.Url, null });
            }
            catch (TargetInvocationException error) { problem = error.InnerException.ToString(); }
            byte[] data = reply == null ? System.Text.Encoding.UTF8.GetBytes(problem) : (byte[])reply.GetType().GetField("Data", Any).GetValue(reply);
            context.Response.StatusCode = reply == null ? 404 : (int)reply.GetType().GetField("Status", Any).GetValue(reply);
            context.Response.ContentType = reply == null ? "text/plain" : (string)reply.GetType().GetField("Type", Any).GetValue(reply);
            context.Response.OutputStream.Write(data, 0, data.Length);
            context.Response.Close();
        }
    }
}
