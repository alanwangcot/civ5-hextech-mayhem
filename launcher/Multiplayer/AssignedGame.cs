// Copyright (c) 2026 Alan Wang
// Private multiplayer bootstrap. The game process can be started separately by Steam.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.IO.MemoryMappedFiles;
using System.Text;
using System.Text.RegularExpressions;
using System.Web.Script.Serialization;

namespace ChmLauncher
{
    // Only these localized messages are safe to show in the player window.
    internal class JoinFailure : IOException
    {
        internal JoinFailure(string message) : base(message) {}
    }

    // The match has a result, or this player was eliminated from it.
    internal sealed class GameFinished : JoinFailure
    {
        internal GameFinished() : base(AssignedGame.FinishedMessage) {}
    }

    internal sealed class AssignedGame : IDisposable
    {
        private sealed class Assignment
        {
            public string build { get; set; }
            public int seat { get; set; }
            public int seats { get; set; }
            public int next { get; set; }
            public int port { get; set; }
            public int turnPort { get; set; }
            public int turn { get; set; }
            public uint seed { get; set; }
            public string room { get; set; }
            public int completed { get; set; }
            public bool held { get; set; }
        }

        private MemoryMappedFile binding;
        private readonly Process network;
        private readonly string save;
        private readonly string menu;
        private Assignment assignment;
        private string reportPath;
        internal string Opening { get; private set; }
        internal bool Finished { get; private set; }
        internal static string FinishedMessage
        {
            get { return Locale.CardText("你的遊戲已結束。請向主辦人索取下一場的邀請檔案。",
                "Your game is over. Ask the organizer for a new invitation."); }
        }

        internal AssignedGame(string directory, string[] endpoint, MatchInvitation invitation = null,
                              string helperName = "CHM-Network-Test.exe")
        {
            if (invitation == null && (endpoint.Length != 4 ||
                !Array.TrueForAll(endpoint, s => Regex.IsMatch(s, @"\A[a-zA-Z0-9._-]+\z"))))
                throw new ArgumentException("Invalid private match endpoint.");
            string build = invitation == null ? endpoint[3] : invitation.build;
            directory = Path.GetFullPath(directory);
            save = Path.Combine(directory, "Match.Civ5Save");
            string package = Path.Combine(directory, "Assets", "DLC", "HextechMayhem");
            string slot = Path.Combine(package, "FrontEnd", "CHMJoinFile.lua");
            string menuAssignment = "CHMJoinFile = \"" + save.Replace("\\", "\\\\") + "\"\n";
            if (File.Exists(slot))
            {
                menu = slot;
#if CHM_PLAYER
                // ServerPlay holds the private launcher mutex and has checked Civ V
                // is closed. A launcher crash before registration can leave this
                // exact binding. Never remove a save that we cannot identify.
                // Clear it before the build check, or setup could not refresh.
                if (File.ReadAllText(menu) == menuAssignment) ClearFiles();
#endif
                string version = File.ReadAllText(Path.Combine(package, "build-id.txt")).Trim();
                if (version != build || !version.EndsWith("-mp-probe", StringComparison.Ordinal))
                    throw new JoinFailure(Locale.CardText("此邀請檔案需要不同的測試版本。",
                        "This invitation needs a different private game build."));
            }
            if (File.Exists(save)) throw new JoinFailure(Locale.CardText(
                "測試版資料夾中已有 Match.Civ5Save。請先將它移至別處。",
                "Move the existing Match.Civ5Save out of the private game folder first."));
            string helper = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, helperName);
            string args = invitation == null ? String.Join(" ", endpoint) + " --assigned" : "--invite";
            network = Process.Start(new ProcessStartInfo(helper, args) {
                WorkingDirectory = directory, UseShellExecute = false, CreateNoWindow = true,
                RedirectStandardInput = true, RedirectStandardOutput = true
            });
            try
            {
                // Keep the ticket off process command lines, game state and Lua.
                if (invitation != null)
                    network.StandardInput.WriteLine(new JavaScriptSerializer().Serialize(invitation));
                Opening = network.StandardOutput.ReadLine();
                if (Opening == null)
                {
                    int code = ExitCode;
                    if (code == 3) throw new GameFinished();
                    if (code == 2) throw new JoinFailure(Locale.CardText(
                        "席位仍在連線中。請關閉其他遊戲，或等待最多三分鐘後再試。",
                        "This seat is still connected. Close its other game, or wait up to three minutes and try again."));
                    throw new JoinFailure(Locale.CardText("無法加入對局。請確認伺服器仍在運作且邀請檔案有效。",
                        "Could not join. Check the invitation and that the server is running."));
                }
                assignment = new JavaScriptSerializer().Deserialize<Assignment>(Opening);
                if (!Regex.IsMatch(assignment.room, @"\A[0-9a-f]{32}\z") || !File.Exists(save))
                    throw new InvalidDataException("Invalid dedicated game opening.");
                // The menu sees only the absolute filename in this game's
                // private copy. The seat and network endpoints stay outside Lua.
                if (menu != null)
                    File.WriteAllText(menu, menuAssignment, new UTF8Encoding(false));
            }
            catch
            {
                Dispose();
                // A failed helper can leave a partial save, for example on a
                // full disk. No earlier save existed when this launch began.
                ClearFiles();
                throw;
            }
        }

        // Bind the PID observed by the launcher before the user selects Join.
        // This contains only local routing data. A pointer to a game save alone
        // cannot turn an ordinary local session into a multiplayer session.
        internal void Bind(Process game)
        {
            if (game.HasExited) throw new InvalidOperationException("No new Civ V process to bind.");
            Bind(game.Id);
        }

        internal void Bind(int game)
        {
            if (binding != null || assignment == null)
                throw new InvalidOperationException("This seat is already bound.");
            binding = MemoryMappedFile.CreateNew(@"Local\CHM.Seat." + game, 68);
            using (var view = binding.CreateViewAccessor())
            {
                view.Write(0, assignment.seat);
                view.Write(4, assignment.next);
                view.Write(8, assignment.port);
                view.Write(12, assignment.turnPort);
                view.Write(16, assignment.turn);
                view.Write(20, assignment.seed);
                view.WriteArray(24, Encoding.ASCII.GetBytes(assignment.room), 0, 32);
                view.Write(56, assignment.completed);
                view.Write(60, assignment.held ? 1 : 0);
                view.Write(64, assignment.seats);
            }
        }

        // A private DX11 installation runs beside the ordinary Steam install.
        // The user's existing installation and save directory are never staged here.
        internal Process StartGame(string profile)
        {
            string root = Path.GetDirectoryName(save);
            string exe = Path.Combine(root, "CivilizationV_DX11.exe");
            profile = Path.GetFullPath(profile).TrimEnd(Path.DirectorySeparatorChar);
            string documents = Path.Combine(profile, "Documents", "My Games", "Sid Meier's Civilization 5");
            if (menu == null || !File.Exists(exe) || !File.Exists(Path.Combine(documents, "UserSettings.ini")) ||
                String.Equals(documents, GameDiagnostics.Profile, StringComparison.OrdinalIgnoreCase))
                throw new InvalidOperationException("Use a prepared private Civ V directory and a separate profile.");
            Steam.RequireGameClosed(root);
            GameDiagnostics.EnableLogging(documents);
            var start = new ProcessStartInfo(exe) {
                WorkingDirectory = root, UseShellExecute = false, RedirectStandardOutput = true
            };
            var env = start.EnvironmentVariables;
            env["USERPROFILE"] = profile;
            env["APPDATA"] = Directory.CreateDirectory(Path.Combine(profile, "AppData", "Roaming")).FullName;
            env["LOCALAPPDATA"] = Directory.CreateDirectory(Path.Combine(profile, "AppData", "Local")).FullName;
            env["TEMP"] = env["TMP"] = Directory.CreateDirectory(Path.Combine(profile, "Temp")).FullName;
            env["SteamAppId"] = env["SteamGameId"] = "8930";
            env["__COMPAT_LAYER"] = (env["__COMPAT_LAYER"] + " HIGHDPIAWARE").Trim();
            var game = Process.Start(start);
            // The game writes diagnostic text at exit. Keep the launcher's
            // event stream separate and drain the pipe for the process lifetime.
            game.BeginOutputReadLine();
            reportPath = Path.Combine(profile, "MatchReports", DateTime.UtcNow.ToString("yyyyMMdd-HHmmss-fff") + ".jsonl");
            // The server keeps this room ID across restarts. It names the saved
            // match for comparison. Claiming a seat still requires its ticket.
            Record(new Dictionary<string, object> {
                { "match", assignment.room }, { "build", assignment.build }, { "seat", assignment.seat },
                { "turn", assignment.turn }, { "next", assignment.next }
            });
            return game;
        }

        // One local record per DX11 launch. Allow only the fields needed to
        // compare two PCs. Never copy an invitation, game state or chat.
        private void Record(Dictionary<string, object> fields)
        {
            if (reportPath == null) return;
            var row = new Dictionary<string, object>();
            foreach (string key in new[] { "match", "build", "seat", "turn", "next", "joined", "opened", "rechecking",
                                           "verified", "settled", "closing", "during", "correction", "refused", "eliminated", "exit" })
                if (fields.ContainsKey(key)) row[key] = fields[key];
            object outcome;
            if (fields.TryGetValue("finished", out outcome))
            {
                var result = (Dictionary<string, object>)outcome;
                row["finished"] = new { team = result["team"], victory = result["victory"] };
            }
            if (row.Count == 0) return;
            row["utc"] = DateTime.UtcNow.ToString("o");
            try
            {
                if (fields.ContainsKey("build")) Directory.CreateDirectory(Path.GetDirectoryName(reportPath));
                File.AppendAllText(reportPath, new JavaScriptSerializer().Serialize(row) + Environment.NewLine);
            }
            // Losing a diagnostic file must not disconnect either player.
            catch (IOException) { reportPath = null; }
            catch (UnauthorizedAccessException) { reportPath = null; }
        }

        internal string ReadEvent()
        {
            string line = network.StandardOutput.ReadLine();
            if (line != null)
            {
                var fields = new JavaScriptSerializer().Deserialize<Dictionary<string, object>>(line);
                if (binding != null && fields.ContainsKey("joined"))
                {
                    // A briefly locked save must not stop this event stream
                    // during play. Dispose retries after the game has closed.
                    try { Release(); }
                    catch (IOException) {}
                    catch (UnauthorizedAccessException) {}
                }
                if (fields.ContainsKey("finished") || fields.ContainsKey("eliminated")) Finished = true;
                Record(fields);
            }
            return line;
        }

        private void Release()
        {
            if (binding != null) binding.Dispose();
            binding = null;
            if (assignment != null) ClearFiles();
            assignment = null;
        }

        private void ClearFiles()
        {
            File.Delete(save);
            if (menu != null) File.WriteAllText(menu, "CHMJoinFile = nil\n", new UTF8Encoding(false));
        }

        internal void Stop()
        {
            if (network.HasExited) return;
            network.StandardInput.Close();
            if (!network.WaitForExit(12000))
            {
                network.Kill();
                network.WaitForExit();
            }
        }

        internal int ExitCode { get { network.WaitForExit(); return network.ExitCode; } }

        public void Dispose()
        {
            try
            {
                Stop();
                if (reportPath != null) Record(new Dictionary<string, object> { { "exit", network.ExitCode } });
            }
            finally { network.Dispose(); Release(); }
        }
    }
}
