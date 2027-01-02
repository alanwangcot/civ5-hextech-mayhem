// Copyright (c) 2026 Alan Wang
// Put a match build into the player's normal Civ V and give their own mod
// folders back afterwards. Nothing here deletes a folder we did not create.
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;

namespace ChmLauncher
{
    internal sealed class MatchFolders
    {
        internal const string Marker = "CHM-MATCH.txt";
        // A ready managed installation survives launcher restarts. A manual ZIP never gets Marker.
        internal const string Keep = "CHM-KEEP.txt";
        internal const string Manual = "CHM-MANUAL.txt";
        private const string Off = ".chm-off";
        private readonly string dlc, aside, package, removed;

        internal MatchFolders(string game)
        {
            dlc = Path.Combine(game, "Assets", "DLC");
            // Civ V loads every folder in DLC, so keep these beside it.
            aside = Path.Combine(game, "CHM-Set-Aside");
            package = Path.Combine(dlc, "HextechMayhem");
            removed = Path.Combine(game, "CHM-Match-Removed");
        }

        internal bool Retained
        {
            get { return File.Exists(Path.Combine(package, Marker)) && File.Exists(Path.Combine(package, Keep)) && !ManualInstall; }
        }

        internal bool ManualInstall { get { return File.Exists(Path.Combine(package, Manual)); } }

        internal bool Pending
        {
            get { return Directory.Exists(aside) || File.Exists(Path.Combine(package, Marker)); }
        }

        /// <returns>Mods in use by another program. These were turned off without moving them.</returns>
        internal string[] Install(string[] setAside, params string[] sources)
        {
            var inUse = new List<string>();
            if (ManualInstall) throw new IOException(Locale.Text("请先将手动安装的对局模组移出 Assets/DLC。"));
            if (Pending) throw new InvalidOperationException("Restore the earlier folders first.");
            Directory.CreateDirectory(aside);
            foreach (string name in new[] { "HextechMayhem" }.Concat(setAside))
            {
                string folder = Path.Combine(dlc, name);
                if (!Directory.Exists(folder)) continue;
                try { Directory.Move(folder, Path.Combine(aside, name)); }
                catch (Exception error)
                {
                    if (!(error is IOException) && !(error is UnauthorizedAccessException)) throw;
                    if (name == "HextechMayhem")
                        throw new IOException("Another program is using " + folder + ". Close it and try again.", error);
                    // Windows refuses to move a folder that a running program started in,
                    // such as the broadcast page. Civ V finds a mod by its package file.
                    foreach (string file in Directory.GetFiles(folder, "*.Civ5Pkg", SearchOption.AllDirectories))
                        File.Move(file, file + Off);
                    inUse.Add(name);
                }
            }
            Directory.CreateDirectory(package);
            File.WriteAllText(Path.Combine(package, Marker), "Installed for a CHM match. The launcher removes this folder.");
            foreach (string source in sources) CopyTree(source, package);
            return inUse.ToArray();
        }

        internal void Restore()
        {
            if (ManualInstall)
                throw new IOException(Locale.Text("请先将手动安装的对局模组移出 Assets/DLC。"));
            // Leave DLC in one step. A file still in use then stops this before anything is lost.
            if (Directory.Exists(removed)) Directory.Delete(removed, true);
            if (Directory.Exists(package))
            {
                if (File.Exists(Path.Combine(package, Marker)))
                {
                    Directory.Move(package, removed);
                    Directory.Delete(removed, true);
                }
                else if (Directory.Exists(Path.Combine(aside, "HextechMayhem")))
                    throw new IOException("Assets\\DLC\\HextechMayhem was changed while your own copy was set aside.");
            }
            if (!Directory.Exists(aside)) return;
            foreach (string file in Directory.GetFiles(dlc, "*.Civ5Pkg" + Off, SearchOption.AllDirectories))
                File.Move(file, file.Substring(0, file.Length - Off.Length));
            foreach (string folder in Directory.GetDirectories(aside))
                Directory.Move(folder, Path.Combine(dlc, Path.GetFileName(folder)));
            Directory.Delete(aside);
        }

        private static void CopyTree(string source, string target)
        {
            foreach (string folder in Directory.GetDirectories(source, "*", SearchOption.AllDirectories))
                Directory.CreateDirectory(target + folder.Substring(source.Length));
            foreach (string file in Directory.GetFiles(source, "*", SearchOption.AllDirectories))
                File.Copy(file, target + file.Substring(source.Length), true);
        }
    }
}
