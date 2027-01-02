// Copyright (c) 2026 Alan Wang
// Follow one website room while Civ V is open. The same running game waits in
// the room, enters the match, moves to a remake's new map and comes back after
// a lost connection. The website and server decide everything shown here.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Net;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;

namespace ChmLauncher
{
    internal sealed class RoomPlay
    {
        private sealed class Opened { public string token { get; set; } }

        private sealed class Player
        {
            public int id { get; set; }
            public string name { get; set; }
            public string civ { get; set; }
            public bool ready { get; set; }
            public bool here { get; set; }
        }

        private sealed class Line
        {
            public int player { get; set; }
            public string name { get; set; }
            public string text { get; set; }
        }

        private sealed class Match
        {
            public int id { get; set; }
            public int map { get; set; }
            public string state { get; set; }
        }

        private sealed class Room
        {
            public string room { get; set; }
            public string state { get; set; }
            public int you { get; set; }
            public string[][] settings { get; set; }
            public Line[] chat { get; set; }
            public Player[] players { get; set; }
            public Match match { get; set; }
            public double? starts { get; set; }
            public Dictionary<string, object> invitation { get; set; }
            public string mark { get; set; }  // Names this answer
            public bool same { get; set; }  // Nothing has changed since the answer with our mark
        }

        // A chat line on its way to the website. The mark tells a repeated one apart.
        private sealed class Typed
        {
            internal string Mark, Text;
            internal DateTime At;
            internal bool Sent;
        }

        // One player's link to one website room.
        private sealed class Place
        {
            internal string Token;
            internal volatile bool Ready, Gone;
            internal bool Closed;  // The player closed the screen of a finished room
            internal volatile Room Room;
            internal string Mark;  // Only the thread that asks uses it
            internal readonly Queue<Typed> Typed = new Queue<Typed>();
            internal DateTime QuietUntil;
        }

        private readonly Uri site;
        private readonly string profile, folder, helper;
        private readonly Func<Process, RoomData, int> seat;
        private volatile bool inMatch;
        private readonly string mark = Guid.NewGuid().ToString("N").Substring(0, 8);
        private readonly AutoResetEvent wake = new AutoResetEvent(false);
        private volatile Place place;
        private volatile bool stop;
        private volatile string build;
        private Place current;

        private Task<AssignedGame> opening;
        private AssignedGame session;
        private Task<string> events;
        private volatile bool joined;
        private int beat, loads, playing, over, typed;
        private string load, pressed, note, atMenu, settings, chat;
        private volatile bool left;
        private volatile bool fallen, remade, removed, replaced, stuck;
        private DateTime menuAt = DateTime.MaxValue, retryAt;
        // The map of a finished match stays open this many seconds, so that everyone can read the result.
        private const int Reading = 10;
        private bool inside;  // The game still shows a map from this launcher
        private string before;  // What it had answered when its session ended
        private DateTime? leaveAt;
        private readonly List<DateTime> lost = new List<DateTime>();

        // A test can name another process for the seat. Players use Civ V itself.
        internal RoomPlay(Uri site, string profile, string helper, Func<Process, RoomData, int> seat = null)
        {
            this.site = site;
            this.profile = profile;
            this.helper = helper;
            this.seat = seat ?? ((game, data) => game.Id);
            folder = Path.Combine(profile, "CHM Match");
        }

        // The website's button also works while the game is already open.
        internal void Follow(string code)
        {
            string token = RoomLink.Post<Opened>(site, "launch", new { code }).token;
            place = new Place { Token = token };
        }

        // Needs() has resolved the replacement's room and build. Publish both together
        // so a late response from our previous poll cannot overwrite the new invitation.
        internal void SwitchTo(RoomPlay next)
        {
            place = new Place { Token = next.place.Token, Room = next.place.Room };
            wake.Set();
        }

        /// <summary>The same room for a new start of Civ V.</summary>
        internal RoomPlay Again()
        {
            return new RoomPlay(site, profile, helper, seat) { place = new Place { Token = place.Token } };
        }

        /// <summary>The open game is in this room, or on its way there, and needs nothing more.</summary>
        internal bool Follows(string code)
        {
            var here = place;
            var room = here.Room;
            return !here.Gone && !left && !removed && room != null && room.room == code;
        }

        /// <summary>The room's server runs another build than the open game.</summary>
        internal bool WrongBuild
        {
            get
            {
                var room = place.Room;
                return build != null && room != null && room.invitation != null && (string)room.invitation["build"] != build;
            }
        }

        /// <summary>The build this room's server runs, or null until its map is ready.</summary>
        internal string Needs()
        {
            var room = RoomLink.Post<Room>(site, "follow", new { token = place.Token, ready = false });
            if (room.state != "ready" && room.state != "playing") throw new InvalidOperationException(
                Say("這個房間目前沒有進行中的對局。", "This room has no match to join now."));
            place.Room = room;
            return room.invitation == null ? null : (string)room.invitation["build"];
        }

        internal void Play(Process game, string installed)
        {
            build = installed;
            settings = chat = null;
            WindowsAccess.During("创建对局目录", () => Directory.CreateDirectory(folder));
            stop = false;
            var poll = Task.Factory.StartNew(Poll, TaskCreationOptions.LongRunning);
            try
            {
                using (var data = new RoomData(profile))
                    while (!game.WaitForExit(400)) Step(game, data);
            }
            finally
            {
                stop = true;
                if (opening != null)
                    try { opening.Result.Dispose(); } catch (AggregateException) {}
                End();
                poll.Wait();
                RoomData.Remove(profile);
                if (Directory.Exists(folder)) Directory.Delete(folder, true);
            }
        }

        private void Poll()
        {
            while (!stop)
            {
                var here = place;
                if (!here.Gone)
                    try
                    {
                        Speak(here);
                        var room = RoomLink.Post<Room>(site, "follow", new { token = here.Token, ready = here.Ready, seen = here.Mark ?? "" });
                        lock (here.Typed)
                        {
                            // This room already shows the lines sent before it.
                            if (!room.same)
                            {
                                here.Room = room;
                                here.Mark = room.mark;
                            }
                            while (here.Typed.Count > 0 && here.Typed.Peek().Sent) here.Typed.Dequeue();
                        }
                    }
                    // This room was opened again elsewhere, or the player was removed.
                    catch (RoomLink.Refused) { here.Gone = true; }
                    // The match itself does not need the website.
                    catch (WebException) {}
                    catch (IOException) {}
                // The match itself reports its end and a remake, and that wakes this up.
                wake.WaitOne(inMatch ? 5000 : 1000);
            }
        }

        // Send what the player typed, in order. After a lost answer the same line goes
        // again under the same mark, and the website keeps only one.
        private void Speak(Place here)
        {
            while (DateTime.UtcNow >= here.QuietUntil)
            {
                Typed next;
                lock (here.Typed) next = here.Typed.FirstOrDefault(t => !t.Sent);
                if (next == null) return;
                try { RoomLink.Post<object>(site, "say", new { token = here.Token, text = next.Text, mark = next.Mark }); }
                catch (RoomLink.Declined refusal)
                {
                    if (refusal.Answer == 429)
                    {
                        // Too many at once. This one waits for its turn.
                        here.QuietUntil = DateTime.UtcNow.AddSeconds(3);
                        return;
                    }
                    // Nothing in it can be shown.
                }
                next.Sent = true;
            }
        }

        private void Listen(RoomData data)
        {
            string line;
            while ((line = data.Typed()) != null)
            {
                string text = line.Trim();
                if (text.Length == 0) continue;
                if (text.Length > 200) text = text.Substring(0, Char.IsHighSurrogate(text[199]) ? 199 : 200);
                lock (current.Typed) current.Typed.Enqueue(new Typed { Mark = mark + "-" + ++typed, Text = text, At = DateTime.UtcNow });
                wake.Set();
            }
        }

        private static string Say(string chinese, string english) { return Locale.CardText(chinese, english); }

        private void Step(Process game, RoomData data)
        {
            if (current != place)
            {
                // The player opened another room, or this one again.
                current = place;
                left = false;
                note = null;
                // The administrator may have given a removed player their seat back.
                if (removed) over = 0;
            }
            Listen(data);
            bool playingNow = session != null && joined && !session.Finished;
            if (inMatch && !playingNow) wake.Set();
            inMatch = playingNow;
            var room = current.Room;
            string press = data.Get("ready");
            bool clicked = press != null && press != pressed;
            pressed = press;
            if (menuAt == DateTime.MaxValue && (data.Get("seen") ?? "").StartsWith(mark + "|", StringComparison.Ordinal))
                menuAt = DateTime.UtcNow;

            if (events != null && events.IsCompleted) Settle();
            else if (session != null && !joined && load != null && data.Get("failed") == load)
            {
                End();
                left = true;
                note = Say("遊戲無法載入這場對局。", "The game could not load this match.");
            }
            // A victory's and an eliminated player's game stay open until the match is over. A remake still moves them.
            else if (session != null && (joined && (AtMenu(data.Get("seen")) || session.Finished && Moved(room)) || Ended(room)))
            {
                if (session.Finished || Ended(room)) over = playing;
                else left = true;
                End();
            }
            FindEnd(data.Get("seen") ?? "", room);

            bool started = room != null && room.invitation != null && room.starts == 0 && room.match.id != over;
            if (started && session == null)
            {
                if (left && clicked) { left = false; note = null; clicked = false; }
                if (!WrongBuild && !left) Enter(game, data, room);
            }
            else if (clicked && Ended(room)) current.Closed = true;
            else if (clicked && !WrongBuild && room != null && room.match != null && room.match.state == "open" && room.match.map == 1)
                current.Ready = !current.Ready;
            if (WrongBuild) current.Ready = false;

            ++beat;
            if (session != null && joined) data.Show(beat, "close", mark + "-" + beat / 5, "", "", "", "", "");
            else if (session != null && load != null)
                data.Show(beat, "load", "", load, Path.Combine(folder, "Match.Civ5Save"), "", "", "");
            else if (current.Closed && leaveAt == null) data.Show(beat, "close", mark + "." + beat / 5, "", "", "", "", "");
            else Describe(data, room, started);
        }

        private static bool Ended(Room room) { return room != null && (room.state == "over" || room.state == "closed"); }

        // Once a match is over for this player, its map closes after a moment. A remake loads the next one instead.
        private void FindEnd(string seen, Room room)
        {
            if (session != null)
            {
                inside = true;
                before = null;
            }
            else if (inside)
            {
                if (before == null) before = seen;
                // Only a new answer shows where the game is now.
                if (seen != before && seen.StartsWith(mark + ".", StringComparison.Ordinal) && seen.Contains("|menu")) inside = false;
            }
            if (!inside || session != null || !(over == playing && !remade || Ended(room))) leaveAt = null;
            else if (leaveAt == null) leaveAt = DateTime.UtcNow.AddSeconds(Reading);
        }

        // The room screen answers from the main menu or from a running game. Two
        // separate answers from the menu mean that the player left the match.
        private bool AtMenu(string seen)
        {
            if (seen == null || !seen.StartsWith(mark + "-", StringComparison.Ordinal)) return false;
            var parts = seen.Split('|');
            if (parts[1] != "menu") { atMenu = null; return false; }
            if (atMenu == null) atMenu = parts[0];
            return atMenu != parts[0];
        }

        private bool Moved(Room room)
        {
            return room != null && room.match != null && room.match.id != playing;
        }

        private void Enter(Process game, RoomData data, Room room)
        {
            // Civ V's menu needs a moment after its first answer.
            if (DateTime.UtcNow < retryAt || DateTime.UtcNow < menuAt.AddSeconds(menuAt == DateTime.MaxValue ? 0 : 2)) return;
            if (opening == null)
            {
                var invitation = MatchInvitation.Read(new JavaScriptSerializer().Serialize(room.invitation));
                playing = room.match.id;
                fallen = remade = removed = replaced = stuck = false;
                WindowsAccess.During("清理上次的对局存档", () => File.Delete(Path.Combine(folder, "Match.Civ5Save")));
                opening = Task.Run(() => new AssignedGame(folder, null, invitation, helper));
                return;
            }
            if (!opening.IsCompleted) return;
            if (opening.IsFaulted)
            {
                var failure = opening.Exception.InnerException;
                opening = null;
                if (failure is GameFinished)
                {
                    over = playing;
                    fallen = true;
                    return;
                }
                retryAt = DateTime.UtcNow.AddSeconds(5);
                note = WindowsAccess.Denied(failure) ? WindowsAccess.Describe("启动对局网络助手", failure) :
                    Say("暫時無法連接對局，正在重試…", "Can't reach the match yet. Trying again…");
                return;
            }
            int process = seat(game, data);
            if (process == 0) return;
            session = opening.Result;
            opening = null;
            note = null;
            joined = false;
            // The game reads the seat when it loads the save, so bind it first.
            session.Bind(process);
            data.Name(room.players.Select(p => new[] { "CIVILIZATION_" + p.civ, p.name }).ToArray());
            load = mark + "-" + ++loads;
            var link = session;
            events = Task.Factory.StartNew(() => Watch(link), TaskCreationOptions.LongRunning);
        }

        private string Watch(AssignedGame link)
        {
            string line;
            while ((line = link.ReadEvent()) != null)
            {
                var fields = new JavaScriptSerializer().Deserialize<Dictionary<string, object>>(line);
                if (fields.ContainsKey("joined")) joined = true;
                if (fields.ContainsKey("eliminated")) fallen = true;
                // The helper waits for us after either of these.
                if (fields.ContainsKey("reload")) return "reload";
                object result;
                if (fields.TryGetValue("over", out result))
                {
                    var reason = (string)((Dictionary<string, object>)result)["reason"];
                    remade = reason == "remake";
                    replaced = reason == "replaced";
                    stuck = reason == "stuck";
                    removed = replaced || reason == "kicked";
                    return "over";
                }
            }
            return link.Finished ? "over" : link.ExitCode == 0 ? "left" : "lost";
        }

        private void Settle()
        {
            string end = events.IsFaulted ? "lost" : events.Result;
            End();
            if (end == "lost") lost.Add(DateTime.UtcNow);
            lost.RemoveAll(at => at < DateTime.UtcNow.AddMinutes(-10));
            if (end == "over" && stuck || lost.Count > 4)
            {
                // Four new tries within ten minutes, as the server counts them (RESCUES in coordinator.py).
                lost.Clear();
                left = true;
                note = Say("你的遊戲多次無法繼續對局，已停止自動載入。請返回主選單後點擊「回到對局」，或聯絡主辦方。",
                           "Your game could not go on several times, so the match is no longer loaded by itself. Go to the main menu and click Return to the match, or contact the organizer.");
            }
            else if (end == "over") over = playing;
            else if (end == "left") left = true;
            else if (end == "lost") retryAt = DateTime.UtcNow.AddSeconds(3);
        }

        private void End()
        {
            if (session != null) session.Dispose();
            session = null;
            events = null;
            load = atMenu = null;
            joined = false;
        }

        // The rows below show every player's state. The message has room for two names.
        private static string Waiting(Room room)
        {
            var names = room.players.Where(p => p.id != room.you && !(p.ready && p.here)).Select(p => p.name).ToArray();
            if (names.Length == 0) return Say("等待其他玩家準備", "Waiting for the other players");
            return names.Length > 2 ? String.Format(Say("還有 {0} 名玩家未準備", "Waiting for {0} players"), names.Length)
                : Say("等待準備：", "Waiting for ") + String.Join(Say("、", " and "), names);
        }

        // The settings and the chat change less often than the room, so they have their
        // own values. The chat's first line tells the game that this room has one.
        private void Write(RoomData data, Room room)
        {
            var lines = new List<string[]> { new[] { "chat" } };
            if (room.chat != null)
                lock (current.Typed)
                {
                    string own = room.players.First(p => p.id == room.you).name;
                    lines.AddRange(current.Room.chat.Select(l => new[] { l.name, l.text, l.player == room.you ? "y" : "" }));
                    lines.AddRange(current.Typed.Select(l => new[] {
                        own, l.Text + (DateTime.UtcNow < l.At.AddSeconds(2) ? "" : Say("（傳送中）", " (sending)")), "y" }));
                }
            string text = room.chat == null ? "" : RoomData.Rows(lines.ToArray());
            if (text != chat) data.Set("chat", chat = text);
            text = RoomData.Rows((room.settings ?? new string[0][]).Select(
                s => new[] { Locale.Language == Locale.English ? s[1] : Locale.Text(s[0]) }).ToArray());
            if (text != settings) data.Set("settings", settings = text);
        }

        private void Describe(RoomData data, Room room, bool started)
        {
            string message, button = "", seen = data.Get("seen") ?? "";
            var players = new string[0][];
            string title = Say("對戰房間", "Match room");
            if ((current.Gone || room == null) && chat != "") data.Set("chat", chat = "");
            if (current.Gone) message = Say("請在網站上重新點擊「打開遊戲」。", "Open the game from the website again.");
            else if (room == null) message = Say("正在連接網站…", "Connecting to the website…");
            else
            {
                title += " " + room.room;
                Write(data, room);
                var match = room.match;
                bool waiting = match != null && match.state == "open" && room.state == "playing" && !started;
                if (Ended(room)) button = Say("主選單", "Main menu");
                if (room.state == "over") message = Say("對局結束，結果已儲存到網站。", "Match over. The result is on the website.");
                else if (room.state == "aside") message = Say("對局已儲存。請在網站上選擇繼續。", "Match saved. Continue it from the website.");
                else if (room.state == "ready") message = Say("正在等待伺服器…", "Waiting for the server…");
                else if (room.state != "playing") message = Say("這個房間已關閉。", "This room has closed.");
                // Nobody waits for a game that can't join.
                else if (WrongBuild) message = Say("這場對局需要另一個版本。請在啟動器點擊「重啟並進入」。",
                                                   "This match needs another version. Click Restart and join in the launcher.");
                else if (started)
                {
                    message = note ?? (left ? Say("你已離開對局。", "You left the match.") : Say("正在進入對局…", "Entering the match…"));
                    if (left) button = Say("回到對局", "Return to the match");
                }
                else if (match.id == over && !remade)
                    message = replaced ? Say("主辦方已讓電腦接管你的文明。恢復席位後，請從網站重新開啟遊戲。",
                                             "The organizer handed your civilization to an AI. Once your seat is restored, open the game from the website again.")
                        : removed ? Say("你已被投票移出這場對局。結束後，結果會顯示在網站上。",
                                            "You were voted out of this match. The result will be on the website once it ends.")
                        : fallen ? Say("你的對局已結束。所有玩家結束後，結果會顯示在網站上。",
                                           "Your game is over. The result will be on the website once the others finish.")
                        : Say("對局結束，正在儲存結果…", "Match over. Saving the result…");
                else if (match.id == over || !waiting)
                    message = match.map > 1 || remade ? Say("重開：正在產生新地圖…", "Remake: creating the new map…")
                        : Say("正在產生地圖…", "Creating the map…");
                else
                {
                    if (room.starts != null)
                        message = String.Format(Say("{0} 秒後開始", "Starting in {0}"), Math.Ceiling(room.starts.Value));
                    else message = current.Ready ? Waiting(room)
                        : Say("所有人準備好後開始", "Starts when everyone is ready");
                    if (match.map == 1) button = current.Ready ? Say("取消準備", "Not ready") : Say("準備", "Ready");
                    // An earlier match can still be open. Only the main menu shows this button.
                    if (button != "" && !current.Ready && seen.StartsWith(mark + ".", StringComparison.Ordinal) && seen.Contains("|game"))
                        message = Say("新的房間已開啟。請先返回主選單，再點擊「準備」。", "Your new room is open. Go to the main menu, then click Ready.");
                }
                players = room.players.Select(p => {
                    bool ready = p.ready && p.here && !started, you = p.id == room.you;
                    return new[] { p.name + (you ? Say("（你）", " (you)") : ""), "CIVILIZATION_" + p.civ,
                        ready ? Say("已準備", "Ready") : p.here ? Say("已開啟遊戲", "Game open") : Say("未開啟遊戲", "Not open"),
                        (you ? "y" : "") + (ready ? "r" : "") };
                }).ToArray();
            }
            double rest = leaveAt == null ? 0 : (leaveAt.Value - DateTime.UtcNow).TotalSeconds;
            if (rest > 0) message += String.Format(Say("{0} 秒後返回主選單。", " Back to the main menu in {0}."), Math.Ceiling(rest));
            data.Show(beat, leaveAt != null && rest <= 0 ? "menu" : "room", menuAt == DateTime.MaxValue ? mark : mark + "." + beat / 5, "", "", title, message, button, players);
        }
    }
}
