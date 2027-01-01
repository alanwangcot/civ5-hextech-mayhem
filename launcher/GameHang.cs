// Copyright (c) 2027 Alan Wang
using System;
using System.ComponentModel;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using Microsoft.Win32.SafeHandles;

namespace ChmLauncher
{
    internal sealed class GameHang
    {
        // A new Steam launch has one watcher, even if the player joins several rooms.
        private readonly Stopwatch unresponsive = new Stopwatch();
        private bool captured;

        internal bool Due(bool responding)
        {
            if (responding)
            {
                unresponsive.Reset();
                captured = false;
                return false;
            }
            unresponsive.Start();
            if (captured || unresponsive.Elapsed < TimeSpan.FromSeconds(30)) return false;
            captured = true;
            return true;
        }

        // Called on a worker thread. Process caches its window and response until Refresh.
        internal bool Wait(Process game)
        {
            while (!game.WaitForExit(2000))
            {
                game.Refresh();
                if (Due(game.MainWindowHandle == IntPtr.Zero || game.Responding) && !game.HasExited)
                    return true;
            }
            return false;
        }

        [DllImport("dbghelp.dll", SetLastError = true)]
        private static extern bool MiniDumpWriteDump(IntPtr process, int pid, SafeFileHandle file,
            uint type, IntPtr exception, IntPtr streams, IntPtr callback);

        // Keep the last successful dump even if the game exits during the next capture.
        internal static string Capture(Process game, string directory)
        {
            const uint FilterMemory = 8, FilterModulePaths = 0x80, WithoutOptionalData = 0x400;
            string path = Path.Combine(directory, "last-hang.mdmp");
            string temp = path + ".tmp";
            try
            {
                using (var file = new FileStream(temp, FileMode.Create, FileAccess.ReadWrite, FileShare.None))
                {
                    if (!MiniDumpWriteDump(game.Handle, game.Id, file.SafeFileHandle,
                        FilterMemory | FilterModulePaths | WithoutOptionalData, IntPtr.Zero, IntPtr.Zero, IntPtr.Zero))
                        throw new Win32Exception(Marshal.GetLastWin32Error());
                    if (file.Length == 0) throw new InvalidDataException(Locale.Text("最新崩溃转储是空文件。"));
                }
                if (File.Exists(path)) File.Replace(temp, path, null);
                else File.Move(temp, path);
                return path;
            }
            finally { if (File.Exists(temp)) File.Delete(temp); }
        }
    }
}
