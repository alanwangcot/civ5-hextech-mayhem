// Copyright (c) 2026 Alan Wang
// SPDX-License-Identifier: GPL-3.0-only
// The launcher's room follower with a scripted game in place of Civ V.
using System;
using System.Diagnostics;

namespace ChmLauncher
{
    internal static class RoomPlayTest
    {
        // SITE CODE PROFILE BUILD PROCESS. The process stands for Civ V and ends the test.
        private static int Main(string[] args)
        {
            Locale.Select(Locale.English);
            string bound = null;
            var play = new RoomPlay(new Uri(args[0]), args[2], "CHM-Network-Test.exe", (game, data) => {
                // Every map is a new process here. The script names it.
                string next = data.Get("process");
                if (next == null || next == bound) return 0;
                bound = next;
                return Int32.Parse(next);
            });
            play.Follow(args[1]);
            Console.WriteLine("following");
            string line = null;
            var input = System.Threading.Tasks.Task.Run(() => {
                while ((line = Console.ReadLine()) != null) play.Follow(line);
            });
            using (var game = Process.GetProcessById(Int32.Parse(args[4]))) play.Play(game, args[3]);
            Console.WriteLine("closed");
            return 0;
        }
    }
}
