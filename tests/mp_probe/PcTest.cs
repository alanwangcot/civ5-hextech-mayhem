// Copyright (c) 2026 Alan Wang
// SPDX-License-Identifier: GPL-3.0-only
// A short check on a real Windows PC, without a server. It answers whether a
// match build can run in the normal Civ V install, whether the main menu can
// show live room data, and whether a running game can load a new map.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.IO.MemoryMappedFiles;
using System.Linq;
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;

namespace ChmLauncher
{
    internal sealed class PcTest : Form
    {
        private sealed class Map
        {
            public string file { get; set; }
            public string room { get; set; }
            public uint seed { get; set; }
            public int turn { get; set; }
            public string civ { get; set; }
            public int[][] units { get; set; }
        }

        private sealed class Maps
        {
            public string build { get; set; }
            public Map[] maps { get; set; }
        }

        private static readonly string Kit = AppDomain.CurrentDomain.BaseDirectory;
        private readonly TextBox log = new TextBox();
        private readonly Button withEui = new LauncherButton(), stock = new LauncherButton();
        private readonly string game, profile;
        private readonly MatchFolders folders;
        private readonly TestDisplay display;
        private readonly bool unattended;
        private string report;
        private bool busy;

        [STAThread]
        private static void Main(string[] args)
        {
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            // Windows closes a program that fails before its window opens without a word.
            try { Application.Run(new PcTest(args)); }
            catch (Exception error) { MessageBox.Show(error.ToString(), "CHM PC test"); }
        }

        private PcTest(string[] args)
        {
            // The three optional arguments let the kit test itself against a stand-in game.
            unattended = args.Length == 3;
            game = args.Length >= 2 ? args[0] : Steam.GameDirectories().FirstOrDefault();
            profile = args.Length >= 2 ? args[1] : Path.Combine(Environment.GetFolderPath(
                Environment.SpecialFolder.MyDocuments), "My Games", "Sid Meier's Civilization 5");
            Brand.StyleWindow(this);
            Text = "CHM PC test";
            StartPosition = FormStartPosition.CenterScreen;
            ClientSize = new Size(760, 520);
            var body = new TableLayoutPanel { Dock = DockStyle.Fill, Padding = new Padding(22), ColumnCount = 2, RowCount = 3 };
            body.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 50));
            body.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 50));
            body.RowStyles.Add(new RowStyle(SizeType.Absolute, 150));
            body.RowStyles.Add(new RowStyle(SizeType.Absolute, 60));
            body.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
            Controls.Add(body);
            var steps = Brand.Caption(
                "Close Civ V and keep Steam open. Each test takes about four minutes.\n\n" +
                "1. Press a test button. Civ V starts by itself.\n" +
                "2. A room appears over the main menu. Press its Ready button.\n" +
                "3. The first map loads. Click through the intro page. A new map then loads by itself, twice.\n" +
                "4. When the game says the test is finished, exit Civ V.\n\n" +
                "Civ V opens in a 1920x1200 window. You can't move units during the test.\n" +
                "Your mod folders and display settings are put back when Civ V closes.",
                10, Brand.Text);
            steps.Dock = DockStyle.Fill;
            body.Controls.Add(steps, 0, 0);
            body.SetColumnSpan(steps, 2);
            Brand.StyleButton(withEui, true);
            Brand.StyleButton(stock, true);
            withEui.Text = "Test 1: with EUI";
            stock.Text = "Test 2: without EUI";
            withEui.Dock = stock.Dock = DockStyle.Fill;
            body.Controls.Add(withEui, 0, 1);
            body.Controls.Add(stock, 1, 1);
            log.Multiline = log.ReadOnly = true;
            log.ScrollBars = ScrollBars.Vertical;
            log.Dock = DockStyle.Fill;
            log.BackColor = Brand.Panel;
            log.ForeColor = Brand.Text;
            body.Controls.Add(log, 0, 2);
            body.SetColumnSpan(log, 2);
            withEui.Click += async delegate { await Start(true); };
            stock.Click += async delegate { await Start(false); };
            FormClosing += delegate(object sender, FormClosingEventArgs e) {
                if (!busy || e.CloseReason != CloseReason.UserClosing) return;
                e.Cancel = true;
                Say("Exit Civ V first, so your mod folders and display settings can be put back.");
            };
            if (game == null || !Directory.Exists(game))
            {
                Say("Civ V was not found.");
                withEui.Enabled = stock.Enabled = false;
                return;
            }
            folders = new MatchFolders(game);
            display = new TestDisplay(profile);
            Say("Civ V: " + game);
            Shown += async delegate {
                try { if (PutBack()) Say("Your mod folders and display settings from the last run were put back."); }
                catch (Exception error) { Say(error.Message); }
                if (!unattended) return;
                await Start(args[2] == "eui");
                Close();
            };
        }

        private void Say(string text)
        {
            if (InvokeRequired) { BeginInvoke((Action<string>)Say, text); return; }
            log.AppendText(text + "\r\n");
        }

        private void Record(string text)
        {
            Say(text);
            File.AppendAllText(report, DateTime.Now.ToString("HH:mm:ss.fff ") + text + "\r\n", Encoding.UTF8);
        }

        // A game that has just closed can stay in the process list for a while.
        private void RequireClosed(int seconds = 0)
        {
            for (var clock = Stopwatch.StartNew(); ; Thread.Sleep(500))
                using (var running = Steam.GameProcess(game))
                {
                    if (running == null) return;
                    if (clock.Elapsed.TotalSeconds >= seconds) throw new InvalidOperationException("Close Civ V first.");
                }
        }

        private bool PutBack(int seconds = 0)
        {
            if (!folders.Pending && !display.Pending) return false;
            RequireClosed(seconds);
            display.Restore();
            folders.Restore();
            return true;
        }

        private async Task Start(bool eui)
        {
            busy = true;
            withEui.Enabled = stock.Enabled = false;
            string results = Directory.CreateDirectory(Path.Combine(Kit, "results")).FullName;
            string name = (eui ? "eui-" : "stock-") + DateTime.Now.ToString("yyyyMMdd-HHmmss");
            report = Path.Combine(results, name + ".txt");
            bool finished = false;
            try
            {
                RequireClosed();
                if (!unattended && Process.GetProcessesByName("steam").Length == 0)
                    throw new InvalidOperationException("Start Steam and sign in first.");
                if (eui && !Directory.Exists(Path.Combine(game, "Assets", "DLC", "UI_bc1")))
                    throw new InvalidOperationException("EUI is not installed. Use Test 2.");
                finished = await Task.Run(() => Play(eui, results, name));
            }
            catch (Exception error) { Record("ERROR " + error.Message); }
            try
            {
                if (await Task.Run(() => PutBack(60))) Record("Your mod folders and display settings were put back.");
            }
            catch (Exception error) { Record("RESTORE FAILED " + error.Message + " Open this program again to retry."); }
            if (finished && !unattended)
            {
                foreach (string question in new[] {
                    "Did the room over the main menu look right, with two civ portraits and a number that kept changing?",
                    "Was all Chinese text in the room and in the game readable?",
                    "Did both new maps load without going back to the main menu?" })
                    Record((MessageBox.Show(this, question, Text, MessageBoxButtons.YesNo) == DialogResult.Yes ? "YES " : "NO ") + question);
                Say(eui ? "Thank you. Test 2 checks the game without EUI." : "Thank you.");
            }
            busy = false;
            withEui.Enabled = stock.Enabled = true;
        }

        private bool Play(bool eui, string results, string name)
        {
            var plan = new JavaScriptSerializer().Deserialize<Maps>(File.ReadAllText(Path.Combine(Kit, "maps", "maps.json")));
            string saves = Directory.CreateDirectory(Path.Combine(profile, "CHM-PC-Test")).FullName;
            foreach (var map in plan.maps)
                File.Copy(Path.Combine(Kit, "maps", map.file), Path.Combine(saves, map.file), true);
            Record("Build " + plan.build + (eui ? " with EUI" : " without EUI"));
            // The observer has its own game file, so it cannot run beside a match.
            string[] inUse = folders.Install(eui ? new[] { "GameObserver" } : new[] { "GameObserver", "UI_bc1" },
                Path.Combine(Kit, "package", "common"), Path.Combine(Kit, "package", eui ? "eui" : "stock"));
            foreach (string mod in inUse) Record(mod + " is in use by another program, so it was turned off in place.");
            Record("Mod folders set aside and the test build installed.");
            if (!display.Apply()) Record("Civ V has no saved display settings, so its window was left alone.");
            bool complete = false;
            try
            {
                using (var data = new RoomData(profile))
                using (var mission = new UdpClient(new IPEndPoint(IPAddress.Loopback, 0)))
                using (var turn = new UdpClient(new IPEndPoint(IPAddress.Loopback, 0)))
                using (var civ = Launch())
                using (var seat = MemoryMappedFile.CreateNew(@"Local\CHM.Seat." + civ.Id, 68))
                {
                    Action<Map> bind = map => {
                        using (var view = seat.CreateViewAccessor())
                        {
                            view.Write(0, 0);
                            view.Write(4, 1);
                            view.Write(8, ((IPEndPoint)mission.Client.LocalEndPoint).Port);
                            view.Write(12, ((IPEndPoint)turn.Client.LocalEndPoint).Port);
                            view.Write(16, map.turn);
                            view.Write(20, map.seed);
                            view.WriteArray(24, Encoding.ASCII.GetBytes(map.room), 0, 32);
                            view.Write(56, 0);
                            view.Write(60, 0);
                            view.Write(64, 2);
                        }
                    };
                    complete = Steps(data, civ, bind, plan, saves);
                    Record("Game messages received " + (mission.Available > 0 ? "yes" : "no"));
                    if (complete) Record("Waiting for you to exit Civ V.");
                    for (int beat = 100000; !civ.HasExited; ++beat)
                    {
                        data.Show(beat, "room", "", "", "", "", complete ? "测试完成，请退出游戏。 Test finished. Please exit Civ V."
                            : "测试未完成，请退出游戏。 The test stopped. Please exit Civ V.", "");
                        civ.WaitForExit(1000);
                    }
                    Record("Civ V closed.");
                }
            }
            finally
            {
                foreach (var map in plan.maps) File.Delete(Path.Combine(saves, map.file));
                Directory.Delete(saves);
                RoomData.Remove(profile);
                string lua = Path.Combine(profile, "Logs", "Lua.log");
                if (File.Exists(lua)) File.Copy(lua, Path.Combine(results, name + "-Lua.log"), true);
            }
            Record(complete ? "PASS" : "INCOMPLETE");
            return complete;
        }

        private Process Launch()
        {
            var start = new ProcessStartInfo(Path.Combine(game, "CivilizationV_DX11.exe")) {
                WorkingDirectory = game, UseShellExecute = false, RedirectStandardOutput = true
            };
            start.EnvironmentVariables["SteamAppId"] = start.EnvironmentVariables["SteamGameId"] = "8930";
            // Otherwise Windows can enlarge the 1920x1200 window on a scaled display.
            start.EnvironmentVariables["__COMPAT_LAYER"] = (start.EnvironmentVariables["__COMPAT_LAYER"] + " HIGHDPIAWARE").Trim();
            var civ = Process.Start(start);
            civ.BeginOutputReadLine();
            // Steam can close this process and start the game again itself.
            if (!civ.WaitForExit(8000)) return civ;
            civ.Dispose();
            for (int i = 0; i < 60; ++i)
            {
                var again = Steam.GameProcess(game);
                if (again != null) { Record("Steam restarted the game."); return again; }
                Thread.Sleep(1000);
            }
            throw new InvalidOperationException("Civ V closed right after starting.");
        }

        private bool Steps(RoomData data, Process civ, Action<Map> bind, Maps plan, string saves)
        {
            int beat = 0;
            string token = "", id = Guid.NewGuid().ToString("N").Substring(0, 8);
            var clock = Stopwatch.StartNew();
            Func<string, bool> answered = t => (data.Get("seen") ?? "").StartsWith(t + "|", StringComparison.Ordinal);

            // The menu answers each update, which measures the delay.
            Record("Waiting for the main menu.");
            var delays = new List<long>();
            while (data.Get("ready") == null)
            {
                if (civ.HasExited) return false;
                token = "m" + ++beat;
                data.Show(beat, "room", token, "", Path.Combine(saves, plan.maps[0].file), "文明海斗房间 · CHM room",
                    "实时测试 Live test " + beat, "准备 Ready",
                    new[] { "玩家一 Player 1", "CIVILIZATION_EGYPT", beat % 4 < 2 ? "已连接 Connected" : "准备中 Getting ready" },
                    new[] { "玩家二 Player 2", "CIVILIZATION_VENICE", "已连接 Connected" });
                var sent = Stopwatch.StartNew();
                while (sent.ElapsedMilliseconds < 1000)
                {
                    if (answered(token))
                    {
                        if (delays.Count == 0) Record("Main menu answered after " + clock.ElapsedMilliseconds / 1000 + " s: " + data.Get("seen"));
                        delays.Add(sent.ElapsedMilliseconds);
                        token = "-";
                    }
                    Thread.Sleep(40);
                }
            }
            Record("Ready pressed. Live updates " + delays.Count + ", slowest " + (delays.Count == 0 ? 0 : delays.Max()) + " ms.");
            for (int left = 5; left > 0; --left)
            {
                data.Show(++beat, "room", "", "", "", "文明海斗房间 · CHM room", left + " 秒后开始 Starting in " + left, "");
                if (civ.WaitForExit(1000)) return false;
            }

            for (int number = 1; number <= 3; ++number)
            {
                var map = plan.maps[(number - 1) % plan.maps.Length];
                string request = id + "-" + number, ask = "g" + number;
                bind(map);
                clock.Restart();
                while (!answered(ask) || data.Get("seen").IndexOf("|game|", StringComparison.Ordinal) < 0)
                {
                    if (data.Get("failed") == request) { Record("LOAD " + number + " REFUSED by the game."); return false; }
                    // Someone has to click through the intro page, and may be away for a while.
                    if (clock.Elapsed.TotalMinutes > 60) { Record("LOAD " + number + " TIMED OUT"); return false; }
                    // Only the new game may answer. The old one stops at its load.
                    bool begun = data.Get("loading") == request;
                    data.Show(++beat, "load", begun ? ask : "", request, Path.Combine(saves, map.file), "", "", "");
                    if (civ.WaitForExit(500)) { Record("LOAD " + number + " CLOSED THE GAME"); return false; }
                }
                string[] seen = data.Get("seen").Split('|');
                bool right = seen[2] == map.turn.ToString() && seen[3] == "0" && seen[4] == map.civ &&
                    map.units.Any(u => u[0] + "," + u[1] == seen[5]);
                Record("LOAD " + number + (right ? " OK" : " WRONG GAME") + " after " + clock.ElapsedMilliseconds / 1000 + " s: " + String.Join("|", seen));
                if (!right) return false;
                for (int left = 12; left > 0 && number < 3; --left)
                {
                    data.Show(++beat, "room", "", "", "", "", "重开测试：" + left + " 秒后载入新地图。\u3000Remake test. New map in " + left + ".", "");
                    if (civ.WaitForExit(1000)) return false;
                }
            }
            return true;
        }
    }
}
