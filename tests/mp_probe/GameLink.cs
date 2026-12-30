// Copyright (c) 2026 Alan Wang
// Private standalone network helper. It never starts or drives a game.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Threading.Tasks;

namespace ChmLauncher
{
    internal sealed partial class GameLink : SeatChannel
    {
        private sealed class Opening
        {
            public string room { get; set; }
            public string build { get; set; }
            public int seats { get; set; }
            public int sequence { get; set; }
            public int turn { get; set; }
            public string save { get; set; }
            public MatchSession.Result result { get; set; }
            public bool eliminated { get; set; }
            public uint seed { get; set; }
            public int completed { get; set; }
            public bool held { get; set; }
        }

        private readonly UdpClient game = new UdpClient(new IPEndPoint(IPAddress.Loopback, 0));
        private readonly UdpClient turns = new UdpClient(new IPEndPoint(IPAddress.Loopback, 0));
        private readonly Queue<MatchSession.Order> decisions = new Queue<MatchSession.Order>();
        private IPEndPoint endpoint;
        private string room, build;
        private int seats, turn, journalTurn, settled, received, rosterNotice;
        private bool assigned;
        private int[] held;
        private int[] heldTerms; // of a deal
        private string typedName;
        private int firstSequence;
        private long selectedAt;
        private double stamp, clicked, lastWindow = -1;
        private const double Travel = 1000; // As TRAVEL in windows.py: an older click was held up by a lost connection
        private int[] delivery;
        private bool keepLocal, late;
        private int receiptPoll;
        private double due;
        private long[] timer;  // Turn, server time or time left, full length, flags
        private const int Alive = -131;
        private const double Silence = 30000;
        private double heard;  // When Civ V last sent anything. A running game does so every second.
        private int hangs;
        private string rescue; // Why this copy of the game can't go on

        // This session has ended while the game itself keeps running. The
        // launcher reads why, then starts another session or stops.
        private sealed class SessionOver : Exception
        {
            internal readonly object Event;
            internal SessionOver(object why) { Event = why; }
        }

        private GameLink(string host, string unit, int seat) : base(host, unit, seat) { game.Client.ReceiveBufferSize = 1 << 20; }
        private GameLink(MatchInvitation invitation) : base(invitation) { game.Client.ReceiveBufferSize = 1 << 20; }

        private bool Start(string expectedBuild, bool localLoad)
        {
            assigned = localLoad;
            var opening = Rejoin(Stopwatch.StartNew(), delegate {
                return json.Deserialize<Opening>(Request(new { op = "enter", local_load = assigned, build = expectedBuild }));
            });
            // A finished game has no opening save or process to launch.
            if (opening.result != null || opening.eliminated) return false;
            if (opening.build != expectedBuild || String.IsNullOrEmpty(opening.room) ||
                String.IsNullOrEmpty(opening.save))
                throw new InvalidDataException("No running game with the requested build.");
            seats = opening.seats;
            if (seats < 2 || seats > 8 || seats % 2 != 0 || (seat >= seats && !watching))
                throw new InvalidDataException("Invalid seat count.");
            room = opening.room;
            build = opening.build;
            turn = journalTurn = opening.turn;
            settled = received = opening.sequence;
            ended = (opening.completed & (1 << seat)) != 0;
            restoringEnd = ended || opening.held;
            byte[] data = Convert.FromBase64String(opening.save);
            using (var output = new FileStream("Match.Civ5Save", FileMode.CreateNew, FileAccess.Write))
                output.Write(data, 0, data.Length);
            int port = ((IPEndPoint)game.Client.LocalEndPoint).Port;
            int turnPort = ((IPEndPoint)turns.Client.LocalEndPoint).Port;
            Console.WriteLine(json.Serialize(new { port, turnPort, seat, seats, room, build, turn, opening.seed,
                                                   next = settled + 1, opening.completed, opening.held, ping }));
            return true;
        }

        private void Join()
        {
            if (assigned) WatchPresence();
            int? selection = check != Check.Pick && IsMove(held) ? (int?)firstSequence : null;
            // This game never asks for the same opening twice. Tell a restarted
            // server that the turn has begun, even if the DLL has yet to confirm.
            int started = opened || openingPacket != null ? turn : -1;
            var match = json.Deserialize<MatchSession.Welcome>(Request(new {
                op = "catchup", room, build, sequence = received, selection, stamp, watch = assigned, opened = started }));
            if (match.reload) throw new SessionOver(new { reload = true, turn });
            if (match.room != room || match.build != build || match.incompatible)
                throw new InvalidDataException("The game changed during connection.");
            foreach (var order in match.orders) Enqueue(order);
            if (received != match.sequence || journalTurn != match.turn)
                throw new InvalidDataException("Incomplete match journal.");
            // Another player may have been recorded first. Compare the original
            // choice independent of its position in the shared journal.
            if (outcome == null && check != Check.Pick && held != null && !IsMove(held) && !decisions.Any(MatchesChoice))
                SendChoice();
            Console.WriteLine(json.Serialize(new { joined = received, match.worker, match.coordinator, ping }));
            if (assigned) ResumeTurn(match);
            if (rescue != null) AskRescue();
        }

        // This copy of the game refuses a confirmed order or differs in a way
        // that nothing corrects. The server notes the cause and has its own
        // state loaded here, or ends this session if that keeps happening.
        private void Rescue(string cause)
        {
            if (rescue != null) return;
            rescue = cause;
            Console.Error.WriteLine("Can't go on after decision " + settled + ": " + cause);
            CancelSample();
            AskRescue();
        }

        private void AskRescue()
        {
            Send(new { op = "rescue", sequence = settled, cause = rescue });
        }

        private static bool IsMove(int[] input)
        {
            return input != null && input[3] >= 0 && (input[4] == 0 || input[4] == 3 || input[4] == 19 || input[4] == -22 || input[4] == -32);
        }

        // A deal names the other player and then any number of items, four
        // integers each. The order's flags count those integers.
        private const int Deal = -110;
        private const int Reopen = -114; // Takes back End Turn, with the button or ahead of another order
        private static readonly string[] DealActions = { "offer", "accept", "decline", "withdraw", "counter" };
        // SDK OrderTypes. Specialists have their own rules.
        private static readonly string[] ProductionKinds = { "train", "construct", "create", null, "maintain" };
        private static readonly string[] QueueModes = { "", "replace", "append", "front", "repeat", "replacerepeat", "appendrepeat", "frontrepeat" };
        // A typed name follows its order. A rename also holds the number of UTF-8 bytes.
        private const int Rename = -95, FoundReligion = -38, MaxName = 127;
        private static readonly string[] NameKinds = { "city", "unit", "congress" };
        private static readonly string[] CaptureChoices = { "annex", "puppet", "raze", "liberate" };
        private static readonly string[] CitizenActions = { "focus", "avoid", "work", "unwork", "reset", "manual", "assign", "remove", "sell", "take", "takefill" };

        private void SendChoice()
        {
            int id = held[3], kind = held[4];
            FixedChoice choice;
            if (id == Reopen) Send(new { op = "duel", turn, action = "reopen" });
            else if (FixedChoice.ByTag.TryGetValue(id, out choice) && (kind >= 0 || (id != -18 && id != -20)))
            {
                var request = choice.Request(turn, held);
                if (id == -13) request.Add("stamp", stamp);
                Send(request);
            }
            else if (id == -2 && (kind == 1171 || kind == 1172))
                Send(new { op = "duel", turn, action = kind == 1171 ? "pick" : "reroll",
                           round = held[5], slot = held[6], revision = held[7], stamp });
            else if (id == -3 && kind >= 0 && kind < ProductionKinds.Length && ProductionKinds[kind] != null &&
                     held[7] >= 0 && held[7] < QueueModes.Length)
                Send(new { op = "duel", turn, action = "produce", kind = ProductionKinds[kind],
                           city = held[5], item = held[6], queue = QueueModes[held[7]] });
            else if (id == -30 || id == -44)
                Send(new { op = "duel", turn, action = "purchase", city = kind, kind = held[5],
                           item = held[6], cost = held[7], faith = id == -44 });
            else if (id == -29)
                Send(new { op = "duel", turn, action = "plot", city = kind, x = held[5], y = held[6],
                           cost = held[7] < 0 ? ~held[7] : held[7], fill = held[7] < 0, stamp });
            else if (id == -28 && held[5] >= 0 && held[5] < CaptureChoices.Length)
                Send(new { op = "duel", turn, action = "capture", city = kind, kind = CaptureChoices[held[5]] });
            else if (id == -19 && held[5] >= 0 && held[5] < CitizenActions.Length)
                Send(new { op = "duel", turn, action = "citizen", city = kind,
                           kind = CitizenActions[held[5]], item = held[6], fill = held[7] == 1 });
            else if (id == Rename && kind >= 0 && kind < NameKinds.Length)
                Send(new { op = "duel", turn, action = "rename", kind = NameKinds[kind], item = held[5], name = typedName });
            else if (id == -17)
                Send(new { op = "duel", turn, action = "queue", city = kind, index = held[5], other = held[6] });
            else if (id == -56)
                Send(new { op = "duel", turn, action = "spy", agent = kind, target = held[5],
                           city = held[6], diplomat = held[7] == 1 });
            else if (id == -51)
                Send(new { op = "duel", turn, action = "proposal", league = kind, repeal = held[5],
                           item = held[6], choice = held[7], stamp });
            else if (id == -52 || id == -53)
                Send(new { op = "duel", turn, action = "ballot", abstain = id == -53,
                           first = kind, a = held[5], second = held[6], b = held[7] });
            else if (id == -46 && kind >= 0 && (held[5] == 0 || held[5] == 1))
                Send(new { op = "duel", turn, action = held[5] == 1 ? "purge" : "spread",
                           unit = kind, origin = held[6], target = held[7], stamp });
            else if ((id == -38 || id == -39) && kind == 0)
                Send(new { op = "duel", turn, action = "prophet", unit = held[5], tile = held[6], enhance = id == -39 });
            else if (id == -39 && kind > 0)
                Send(new { op = "duel", turn, action = "enhance", religion = kind, tile = held[5],
                           first = held[6], last = held[7], stamp });
            else if (id == FoundReligion && kind > 0)
                Send(new { op = "duel", turn, action = "religion", religion = kind, tile = held[5],
                           first = held[6], last = held[7], name = typedName, stamp });
            else if (id == -27 && kind >= 0 && (held[5] == 0 || held[5] == 1))
                Send(new { op = "duel", turn, action = held[5] == 1 ? "reformation" : "pantheon", item = kind, stamp });
            else if (id == -4 && kind >= 0 && held[5] >= 0 && (held[6] == 0 || held[6] == 1))
                Send(new { op = "duel", turn, action = "research", item = kind, free = held[5], append = held[6] == 1 });
            else if (id == -16)
                Send(new { op = "duel", turn, action = "resume",
                           order = new[] { turn, seat, kind, held[5], held[6], held[7], 0 } });
            else if (id == Deal && kind >= 0 && kind < DealActions.Length)
                Send(new { op = "duel", turn, action = "deal", kind = DealActions[kind], other = held[5], terms = heldTerms });
            else if (id == -47)
                Send(new { op = "duel", turn, action = "greatperson", item = kind, remaining = held[5], maya = held[6] == 1 });
            else if (id == -14 && kind == 3)
                Send(new { op = "duel", turn, action = "policy", kind = "switch", item = held[5],
                           previous = held[6], tenets = held[7] });
            else if (id == -14 && kind == 2)
                Send(new { op = "duel", turn, action = "ideology", item = held[5], stamp });
            else if (id == -14 && (kind == 0 || kind == 1))
                Send(new { op = "duel", turn, action = "policy", kind = kind == 0 ? "branch" : "policy",
                           item = held[5] });
            else if (id >= 0 && (kind == 33 || kind == 20))
                Send(new { op = "duel", turn, action = kind == 20 ? "pillage" : "build", unit = id, item = held[7],
                           target = new[] { held[5], held[6] } });
            else if (id >= 0 && (kind == 5 || kind == 6 || kind == 7 || kind == 8 || kind == 9 || kind == 12 || kind == 13))
                Send(new { op = "duel", turn, action = "stance", unit = id, item = kind,
                           target = new[] { held[5], held[6] } });
            else if (id == -60)
                Send(new { op = "duel", turn, action = "spaceship", unit = kind, tile = held[5],
                           project = held[6], previous = held[7], stamp });
            else if (id == -15 && kind >= 0)
                Send(new { op = "duel", turn, action = "wake", unit = kind, target = new[] { held[5], held[6] } });
            else if (id >= 0 && (kind == 4 || kind == 21))
                Send(new { op = "duel", turn, action = kind == 4 ? "skip" : "found", unit = id,
                           target = new[] { held[5], held[6] } });
            else throw new InvalidDataException("Unknown local choice.");
        }

        private bool IsSeat(string text, out int player)
        {
            return Int32.TryParse(text, NumberStyles.None, CultureInfo.InvariantCulture, out player) && player < seats;
        }

        private int[] Choice(MatchSession.Order order)
        {
            string[] p = order.command.Split(' ');
            int n = order.sequence, t = order.turn, who;
            if (p.Length == 9 && p[0] == "duel" && p[1] == "resume" && Int32.Parse(p[2]) == t &&
                IsSeat(p[3], out who) && p[8] == "0")
                return new[] { n, t, who, -16, Int32.Parse(p[4]),
                               Int32.Parse(p[5]), Int32.Parse(p[6]), Int32.Parse(p[7]), 0 };
            if (p.Length == 3 && p[0] == "duel" && p[1] == "reopen" && IsSeat(p[2], out who))
                return new[] { n, t, who, Reopen, 0, 0, 0, 0, 0 };
            if (p[0] != "duel" || p.Length < 4 || !IsSeat(p[2], out who)) return null;
            // The server hands this seat to Civ V or back. It belongs to no player's click.
            if (p.Length == 5 && p[1] == "regent")
                return new[] { n, t, -2, -113, who, Int32.Parse(p[3]), Int32.Parse(p[4]), 0, 0 };
            FixedChoice choice;
            if (FixedChoice.ByName.TryGetValue(p[1], out choice)) return choice.Receipt(n, t, who, p);
            if (p.Length == 7 && p[1] == "draft" && (p[3] == "pick" || p[3] == "reroll"))
                return new[] { n, t, who, -2, p[3] == "pick" ? 1171 : 1172,
                               Int32.Parse(p[4]), Int32.Parse(p[5]), Int32.Parse(p[6]), 0 };
            if ((p.Length == 6 || p.Length == 7) && p[1] == "produce")
            {
                int kind = Array.IndexOf(ProductionKinds, p[4]);
                int mode = p.Length == 6 ? 0 : Array.IndexOf(QueueModes, p[6]);
                if (kind < 0 || mode < 0) return null;
                return new[] { n, t, who, -3, kind, Int32.Parse(p[3]), Int32.Parse(p[5]), mode, 0 };
            }
            if (p[1] == "purchase" && (p.Length == 7 || (p.Length == 8 && p[7] == "faith")))
                return new[] { n, t, who, p.Length == 8 ? -44 : -30, Int32.Parse(p[3]), Int32.Parse(p[4]),
                               Int32.Parse(p[5]), Int32.Parse(p[6]), 0 };
            bool fill = p[p.Length - 1] == "fill"; // EUI, whose cities then choose their tiles again
            if (fill) Array.Resize(ref p, p.Length - 1);
            if (p.Length == 8 && p[1] == "plot")
                return new[] { n, t, who, -29, Int32.Parse(p[3]), Int32.Parse(p[4]), Int32.Parse(p[5]),
                               fill ? ~Int32.Parse(p[6]) : Int32.Parse(p[6]), 0 };
            if (p.Length == 5 && p[1] == "capture")
            {
                int action = Array.IndexOf(CaptureChoices, p[4]);
                if (action < 0) return null;
                return new[] { n, t, who, -28, Int32.Parse(p[3]), action, 0, 0, 0 };
            }
            if (p.Length == 6 && p[1] == "citizen")
            {
                int action = Array.IndexOf(CitizenActions, p[4]);
                if (action < 0) return null;
                return new[] { n, t, who, -19, Int32.Parse(p[3]), action, Int32.Parse(p[5]), fill ? 1 : 0, 0 };
            }
            if (p.Length == 6 && p[1] == "rename")
                return new[] { n, t, who, Rename, Array.IndexOf(NameKinds, p[3]), Int32.Parse(p[4]), NameBytes(p[5]).Length, 0, 0 };
            if ((p.Length == 5 || p.Length == 6) && p[1] == "queue")
                return new[] { n, t, who, -17, Int32.Parse(p[3]), Int32.Parse(p[4]),
                               p.Length == 6 ? Int32.Parse(p[5]) : -1, 0, 0 };
            if (p.Length == 7 && p[1] == "spy")
                return new[] { n, t, who, -56, Int32.Parse(p[3]), Int32.Parse(p[4]), Int32.Parse(p[5]), Int32.Parse(p[6]), 0 };
            if (p.Length == 8 && p[1] == "proposal")
                return new[] { n, t, who, -51, Int32.Parse(p[3]), Int32.Parse(p[4]), Int32.Parse(p[5]), Int32.Parse(p[6]), 0 };
            if (p.Length == 8 && p[1] == "ballot")
                return new[] { n, t, who, p[3] == "1" ? -53 : -52, Int32.Parse(p[4]), Int32.Parse(p[5]),
                               Int32.Parse(p[6]), Int32.Parse(p[7]), 0 };
            if (p.Length == 7 && (p[1] == "spread" || p[1] == "purge"))
                return new[] { n, t, who, -46, Int32.Parse(p[3]), p[1] == "purge" ? 1 : 0,
                               Int32.Parse(p[4]), Int32.Parse(p[5]), 0 };
            if (p[1] == "prophet" && (p.Length == 5 || (p.Length == 6 && p[5] == "enhance")))
                return new[] { n, t, who, p.Length == 6 ? -39 : -38, 0, Int32.Parse(p[3]), Int32.Parse(p[4]), 0, 0 };
            if ((p.Length == 8 && p[1] == "enhance") || ((p.Length == 8 || p.Length == 9) && p[1] == "religion"))
                return new[] { n, t, who, p[1] == "enhance" ? -39 : -38, Int32.Parse(p[3]), Int32.Parse(p[4]),
                               Int32.Parse(p[5]), Int32.Parse(p[6]), 0 };
            if (p.Length == 5 && (p[1] == "pantheon" || p[1] == "reformation"))
                return new[] { n, t, who, -27, Int32.Parse(p[3]), p[1] == "reformation" ? 1 : 0, 0, 0, 0 };
            if ((p.Length == 4 || p.Length == 5) && p[1] == "research")
            {
                bool append = p.Length == 5 && p[4] == "append";
                return new[] { n, t, who, -4, Int32.Parse(p[3]),
                               p.Length == 5 && !append ? Int32.Parse(p[4]) : 0, append ? 1 : 0, 0, 0 };
            }
            if (p.Length > 5 && p[1] == "deal" && Array.IndexOf(DealActions, p[3]) >= 0)
                return new[] { n, t, who, Deal, Array.IndexOf(DealActions, p[3]), Int32.Parse(p[4]), 0, p.Length - 5, 0 };
            if (p[1] == "greatperson" && (p.Length == 5 || (p.Length == 6 && p[5] == "maya")))
                return new[] { n, t, who, -47, Int32.Parse(p[3]), Int32.Parse(p[4]), p.Length == 6 ? 1 : 0, 0, 0 };
            if (p.Length == 5 && p[1] == "ideology")
                return new[] { n, t, who, -14, 2, Int32.Parse(p[3]), 0, 0, 0 };
            if (p.Length == 7 && p[1] == "policy" && p[3] == "switch")
                return new[] { n, t, who, -14, 3, Int32.Parse(p[4]), Int32.Parse(p[5]), Int32.Parse(p[6]), 0 };
            if (p.Length == 5 && p[1] == "policy" && (p[3] == "branch" || p[3] == "policy"))
                return new[] { n, t, who, -14, p[3] == "branch" ? 0 : 1, Int32.Parse(p[4]), 0, 0, 0 };
            if (p.Length == 7 && (p[1] == "build" || p[1] == "pillage"))
                return new[] { n, t, who, Int32.Parse(p[3]), p[1] == "pillage" ? 20 : 33, Int32.Parse(p[5]),
                               Int32.Parse(p[6]), Int32.Parse(p[4]), 0 };
            if (p.Length == 7 && p[1] == "stance")
                return new[] { n, t, who, Int32.Parse(p[3]), Int32.Parse(p[4]),
                               Int32.Parse(p[5]), Int32.Parse(p[6]), 0, 0 };
            if (p.Length == 8 && p[1] == "spaceship")
                return new[] { n, t, who, -60, Int32.Parse(p[3]), Int32.Parse(p[4]), Int32.Parse(p[5]), Int32.Parse(p[6]), 0 };
            if (p.Length == 6 && p[1] == "wake")
                return new[] { n, t, who, -15, Int32.Parse(p[3]), Int32.Parse(p[4]), Int32.Parse(p[5]), 0, 0 };
            if (p.Length == 6 && (p[1] == "found" || p[1] == "skip"))
                return new[] { n, t, who, Int32.Parse(p[3]), p[1] == "skip" ? 4 : 21,
                               Int32.Parse(p[4]), Int32.Parse(p[5]), 0, 0 };
            return null;
        }

        private static int[] DealTerms(MatchSession.Order order)
        {
            return order.command.Split(' ').Skip(5).Select(Int32.Parse).ToArray();
        }

        private bool MatchesChoice(MatchSession.Order order)
        {
            if (order.rejected) return true;
            int[] words = Choice(order);
            return words != null && held.Skip(1).SequenceEqual(words.Skip(1)) &&
                (words[3] != Deal || heldTerms.SequenceEqual(DealTerms(order)));
        }

        private void Enqueue(MatchSession.Order order)
        {
            if (order.room != room || order.command == null)
                throw new InvalidDataException("Unexpected server reply.");
            if (order.sequence <= received) return;
            CancelSample();
            if (order.sequence != received + 1 || order.turn != journalTurn)
                throw new InvalidDataException("Skipped decision.");
            if (order.advance)
            {
                if (!assigned || !IsCompletion(order)) throw new InvalidDataException("Invalid turn advance.");
                ++journalTurn;
            }
            if (order.result != null) outcome = order.result;
            decisions.Enqueue(order);
            received = order.sequence;
            if (decisions.Count == 1) Schedule();
        }

        private void Schedule()
        {
            // The referee sets one deadline for all live orders in a window.
            // Replayed orders already have a result and can settle immediately.
            long? at = decisions.Peek().applyAt;
            due = at.HasValue ? at.Value - offset : Now();
        }

        private static double CommandWindow(double at)
        {
            return Math.Floor(at / 20) * 20 + 10;
        }

        // Other players' moves do not settle a click from a later window, or
        // one that the server names as still waiting for its own decision.
        private bool Undecided(MatchSession.Order order)
        {
            return CommandWindow(stamp) > lastWindow || (order.waiting != null && order.waiting.Contains(seat));
        }

        private void Deliver()
        {
            var order = decisions.Peek();
            string[] parts = (order.command ?? "").Split(' ');
            int[] terms = null;
            if (parts.Length >= 3 && parts[1] == "steps") lastWindow = Int64.Parse(parts[2]);
            int[] words;
            keepLocal = false;
            if (order.rejected)
            {
                if (held == null || order.sequence != settled)
                    throw new InvalidDataException("No matching choice to release.");
                // The refusal is local. Its acknowledgement repeats the same
                // sequence, leaving the other games and journal untouched.
                words = held.Concat(new[] { 0 }).ToArray();
            }
            else if (order.command == "duel advance")
            {
                if (!assigned || !order.advance || (!watching && (!ended || ending == null)))
                    throw new InvalidDataException("No local completion to release.");
                // Advance the journal without duplicating the old End Turn.
                // TurnGate also requires the native loss of the missing player.
                words = new[] { order.sequence, turn, -1, 0, 0, 0, 0, 0, 0 };
            }
            else if (IsCompletion(order))
            {
                // A click made while End Turn was on its way stays held behind it. The game can
                // hold one that has not arrived here yet. Only the End Turn that closes the turn
                // drops a click, or the new turn could never begin.
                int owner = Int32.Parse(parts[2]);
                keepLocal = !order.advance;
                if (order.advance && held != null)
                    Console.WriteLine(json.Serialize(new { refused = "choice", turn, settled }));
                if (!assigned || (owner == seat && ending == null))
                    throw new InvalidDataException("Unexpected local End Turn.");
                words = new[] { order.sequence, turn, owner, -5, owner == seat ? ending[3] : 13, 0, 0, 0, 0 };
                if (keepLocal) Array.Resize(ref words, 10);
            }
            else if (order.command == "duel cancel" || (parts.Length == 3 && parts[1] == "steps"))
            {
                keepLocal = !IsMove(held) || (parts.Length == 3 && Undecided(order));
                words = new[] { order.sequence, turn, -1, 0, 0, 0, 0, 0, 0 };
                if (keepLocal) Array.Resize(ref words, 10);
            }
            else if ((words = Choice(order)) != null)
            {
                // Another order can follow in the same step as a taken back End Turn.
                keepLocal = words[2] != seat || (words[3] == Reopen && (held == null || held[3] != Reopen));
                if (keepLocal) Array.Resize(ref words, 10);
                else if (held == null || !held.SequenceEqual(words) || !MatchesChoice(order))
                    throw new InvalidDataException("The decision does not match the player's choice.");
                if (words[3] == Deal)
                {
                    terms = DealTerms(order);
                    if (!keepLocal) Array.Resize(ref words, 10);
                }
                // A pillage or a coup can roll dice. Send the server's seed with it.
                if (order.before.HasValue)
                    words = words.Take(9).Concat(new[] { keepLocal ? order.sequence + 1 : 0,
                                                         unchecked((int)order.before.Value) }).ToArray();
                if (words[3] == Rename || (parts[1] == "religion" && parts.Length == 9))
                {
                    // The zero-ended name goes between the order and the next
                    // sequence. Even an empty one is longer than a refusal.
                    byte[] name = NameBytes(parts[words[3] == Rename ? 5 : 8]);
                    var text = new int[name.Length / 4 + 1];
                    Buffer.BlockCopy(name, 0, text, 0, name.Length);
                    words = words.Take(9).Concat(text).Concat(new[] { 0 }).ToArray();
                }
            }
            else if ((parts.Length == 14 || parts.Length == 25) && parts[1] == "steps")
            {
                // Each SDK result expands the recorded eleven values to the
                // original order, actual arrival and confirmed starting budget.
                int[] fields = parts.Skip(3).Select(Int32.Parse).ToArray();
                int count = fields.Length / 11;
                bool mine = fields[0] == seat || (count == 2 && fields[11] == seat);
                keepLocal = order.result == null && !mine && (!IsMove(held) || Undecided(order));
                // The server settled another player's move while this click was still on its way, and
                // drops it on arrival. A distant player's click then counts from now on.
                late = assigned && order.result == null && !mine && !keepLocal && clicked + Travel > Now();
                keepLocal |= late;
                if (!order.before.HasValue) throw new InvalidDataException("Missing pre-command random state.");
                int tail = 15 * count;
                if (order.targets != null && (order.targets.Length != count ||
                    order.targets.Any(t => t == null || t.Length != 3)))
                    throw new InvalidDataException("Invalid target health for this decision.");
                words = new int[tail + 2 + (order.targets == null ? 0 : 3 * count)];
                words[tail] = keepLocal ? order.sequence + 1 : 0;
                words[tail+1] = unchecked((int)order.before.Value);
                for (int i = 0, j = 0; i < fields.Length; i += 11, j += 15)
                {
                    words[j] = order.sequence;
                    words[j+1] = turn;
                    Array.Copy(fields, i, words, j+2, 5);
                    Array.Copy(fields, i+5, words, j+9, 6);
                    if (order.targets != null)
                    {
                        // Preserve the chosen defender or swap partner. A
                        // city target has no unit ID.
                        int target = order.targets[i/11][0];
                        if (target >= 0) words[j+7] = target;
                        Array.Copy(order.targets[i/11], 0, words, tail + 2 + 3 * (i/11), 3);
                    }
                    if (fields[i] == seat && (held == null || !held.SequenceEqual(words.Skip(j).Take(9))))
                        throw new InvalidDataException("The decision does not match the local selection.");
                }
            }
            else throw new InvalidDataException("Unsupported live decision.");
            if (keepLocal && !order.before.HasValue) words[words.Length - 1] = order.sequence + 1;
            delivery = terms == null ? words : words.Concat(terms).ToArray();
            Packet(game, endpoint, delivery);
            if (!assigned) due = Now() + 5000;
        }

        // The journal writes a name in hexadecimal, or "-" for an empty one.
        private static byte[] NameBytes(string hex)
        {
            if (hex == "-") return new byte[0];
            return Enumerable.Range(0, hex.Length / 2).Select(i => Convert.ToByte(hex.Substring(2*i, 2), 16)).ToArray();
        }

        private UdpReceiveResult TakeName(UdpReceiveResult message)
        {
            byte[] data = message.Buffer;
            if (data.Length < 48 || !message.RemoteEndPoint.Equals(endpoint)) return message;
            int length = data.Length - 48, marker = BitConverter.ToInt32(data, 12);
            if (length > MaxName || !(marker == Rename ? length == BitConverter.ToInt32(data, 24) :
                marker == FoundReligion && BitConverter.ToInt32(data, 16) > 0)) return message;
            typedName = Encoding.UTF8.GetString(data, 48, length);
            Array.Resize(ref data, 48);
            return new UdpReceiveResult(data, message.RemoteEndPoint);
        }

        private bool FromGame(UdpReceiveResult message, double at)
        {
            message = TakeName(message);
            if (endpoint != null && !endpoint.Equals(message.RemoteEndPoint)) return false;
            int size = message.Buffer.Length, marker = size < 36 ? 0 : BitConverter.ToInt32(message.Buffer, 12);
            bool deal = size > 48 && size <= 48 + 192 * 4 && marker == Deal &&
                        size == 48 + 4L * BitConverter.ToInt32(message.Buffer, 28);
            bool selection = assigned && endpoint != null && (size == 48 && marker != -25 && marker != Deal || deal);
            if (!selection && message.Buffer.Length != 36)
            {
                if (assigned && endpoint != null)
                {
                    byte[] data = message.Buffer;
                    if (data.Length > 36 && marker == -25)
                    {
                        if (data.Length <= 36 + 255 * 4 && BitConverter.ToInt32(data, 8) == seat)
                            Send(new { op = "chat", text = Encoding.UTF8.GetString(data, 36, data.Length - 36),
                                       to = BitConverter.ToInt32(data, 20) });
                    }
                    else Frame(data);
                }
                return false;
            }
            var words = new int[9];
            Buffer.BlockCopy(message.Buffer, 0, words, 0, 36);
            if (words[2] != seat || words[3] == Alive) return false;
            int original = words[0];
            long tick = 0;
            if (selection)
            {
                tick = BitConverter.ToInt64(message.Buffer, 36);
                words[0] = BitConverter.ToInt32(message.Buffer, 44);
                if (tick <= selectedAt || tick > GameClock.Ticks() ||
                    original <= 0 || original > words[0]) return false;
            }
            bool registration = words[3] == -1 && words[4] == -1;
            if (registration && words[5] != 0)
            {
                // A matching poll answers from the live SDK, with no side
                // effects. Only resend an approval the SDK has not applied.
                if (words[5] != receiptPoll) return false;
                receiptPoll = 0;
                if (words[1] == turn && words[0] == settled + 1)
                {
                    if (advancing) { GrantTurn(); return false; }
                    // A refusal keeps the same sequence but clears the held choice.
                    if (delivery != null && (!decisions.Peek().rejected || words[6] != 0))
                    {
                        // Answering without having applied the order means refusing it.
                        // The game also says if it only waits for units, or has failed on it.
                        refusals += words[7] == 2 ? 100 : words[7] == 1 ? 1 : 4;
                        if (refusals > 8)
                        {
                            if (watching) throw new SessionOver(new { reload = true, turn });
                            if (assigned) { Rescue(words[7] == 2 ? "failed" : "refused"); return false; }
                        }
                        Packet(game, endpoint, delivery);
                        return false;
                    }
                }
            }
            if (registration && advancing && words[1] == turn + 1 && words[0] == settled + 1)
            {
                receiptPoll = 0;
                NextTurn();
                return false;
            }
            if (words[1] != turn) return false;
            if (words[3] == -12)
            {
                Opened(words);
                return false;
            }
            // The SDK can stamp the following click only after the previous
            // journal entry has settled. If its registration went missing,
            // accept the new sequence and keep this click's original time.
            if (registration || (assigned && delivery != null && words[0] == settled + 2))
            {
                if (endpoint == null && words[0] == settled + 1)
                {
                    endpoint = message.RemoteEndPoint;
                    Join();
                    return true;
                }
                // Acknowledgement comes from the subsequent game-thread update.
                if (delivery == null || words[0] != decisions.Peek().sequence + 1) return false;
                var decision = decisions.Dequeue();
                settled = decision.sequence;
                delivery = null;
                receiptPoll = refusals = 0;
                if (!keepLocal || decision.result != null) held = null;
                else if (held != null) held[0] = settled + 1;
                if (late && held != null)
                {
                    firstSequence = settled + 1;
                    ForwardInput(Now());
                }
                late = false;
                if (IsCompletion(decision)) ConfirmEnd(decision);
                else if (decision.command == "duel reopen " + seat) TakeBack();
                if (decisions.Count > 0) Schedule();
#if !CHM_PLAYER
                Receipt(decision, at);
#endif
                if (decision.eliminated != null && decision.eliminated.Contains(seat))
                {
                    defeated = true;
                    decisions.Clear();
                    if (!decision.advance) BeginCheck(Check.Defeat);
                }
                else if (decision.result != null && !decision.advance)
                {
                    ending = openingPacket = null;
                    restoringEnd = false;
                    BeginCheck(Check.Final);
                }
                else if (!decision.rejected && !IsCompletion(decision)) SampleGame();
            }
            if (!registration && outcome == null && endpoint != null && held == null &&
                words[0] == settled + 1 && (delivery == null || keepLocal))
            {
                // The SDK and helper share the same performance counter.
                // A recovered click still belongs to its original window.
                double clicked = tick == 0 ? at : GameClock.Milliseconds(tick);
                if (original < words[0] && IsMove(words) && CommandWindow(clicked + offset) <= lastWindow)
                {
                    // An earlier delivery kept this selection because the
                    // helper had never seen it. Release that exact stale click.
                    Packet(game, endpoint, words.Concat(new[] { 0 }).ToArray());
                    return false;
                }
                CancelSample();
                held = words;
                heldTerms = null;
                if (deal)
                {
                    heldTerms = new int[words[7]];
                    Buffer.BlockCopy(message.Buffer, 48, heldTerms, 0, 4 * heldTerms.Length);
                }
                firstSequence = original;
                selectedAt = tick;
                this.clicked = clicked;
                if (check != Check.Pick) ForwardInput(clicked);
            }
            return false;
        }

        private void ForwardInput(double at)
        {
            stamp = at + offset;
            if (!IsMove(held)) { SendChoice(); return; }
            Send(new { op = "submit", sequence = firstSequence, stamp, order = held.Skip(1).ToArray() });
        }

        private void Timer()
        {
            if (timer == null || timer.Length != 4 || endpoint == null) return;
            // A stopped clock carries the time left. A running one has a
            // deadline, converted to this PC's counter.
            long at = (timer[3] & 1) != 0 ? timer[1] : (long)Math.Ceiling(timer[1] - offset);
            Packet(game, endpoint, new[] { ++rosterNotice, (int)timer[0], seat, -90, unchecked((int)at), (int)(at >> 32),
                                           (int)timer[2], (int)timer[3], 0 });
        }

        private void Roster(int connected, int joined)
        {
            Timer();
            bool online = (joined & (1 << seat)) != 0;
            int heldForState = online && unresolved >= 2 ? 1 : 0;
            // The first End Turn packet also supplies the local return address.
            // Ask for it only until the helper has the control for this turn.
            int requestTurn = online && ending == null && (opened || restoringEnd) ? 1 : 0;
            int players = (1 << seats) - 1;
            Packet(game, endpoint, new[] { ++rosterNotice, turn, seat, -24, connected & players, joined & players,
                                           heldForState, requestTurn, 0 });
            // The existing presence pulse also covers quiet turns. Only
            // changes since the last confirmed state need a server round trip.
            if (online)
            {
                waitForPulse = false;
                if (delivery != null || advancing)
                {
                    // A busy game can take many pulses to finish a frame.
                    // The launcher already watches the game process for exit.
                    receiptPoll = rosterNotice;
                    Packet(game, endpoint, new[] { settled + 1, turn, seat, -1, -1, receiptPoll, 0, 0, 0 });
                }
                SampleGame();
            }
            else CancelSample();
        }

        private void Chat(int sender, string text, int reader)
        {
            var header = new[] { 0, 0, seat, -26, sender, reader, 0, 0, 0 };
            byte[] data = new byte[36 + Encoding.UTF8.GetByteCount(text)];
            Buffer.BlockCopy(header, 0, data, 0, 36);
            Encoding.UTF8.GetBytes(text, 0, text.Length, data, 36);
            game.Send(data, data.Length, endpoint);
        }

        // Civ V itself hangs, not only its player. While loading it has not registered here yet.
        private bool Hangs { get { return assigned && !watching && endpoint != null && outcome == null && !defeated &&
                                          Now() - heard >= Silence; } }

        // A game that hangs has lost its seat, as with a lost connection. It returns once it has run
        // without a gap for a while, longer each time, so that one which stutters does not come and go.
        private bool WaitForGame(Task exit, ref Task<UdpReceiveResult> local)
        {
            if (!Hangs) return true;
            CloseChannel();  // StopReader leaves it open when a line from the server has just arrived.
            Console.Error.WriteLine("Civ V has not answered for " + (int)(Silence / 1000) + " s");
            double calm = 10000 * (1 << Math.Min(hangs++, 4)), since = Now();
            while (Now() - since < calm)
            {
                if (Task.WaitAny(new Task[] { exit, local }, 1000) == 0) return false;
                if (Now() - heard > 5000) since = Now();
                if (!local.IsCompleted) continue;
                // The game asks again for anything it still needs.
                local.GetAwaiter().GetResult();
                local = game.ReceiveAsync();
                heard = Now();
            }
            return true;
        }

        private void Relay()
        {
            // The parent keeps a pipe open for the life of the game. There are
            // no command inputs here. Only EOF ends the network helper.
            Task exit = Task.Factory.StartNew(() => Console.In.ReadToEnd(), TaskCreationOptions.LongRunning);
            var local = game.ReceiveAsync();
            var control = WaitForTurn();
            Task<string> server = null;
            try
            {
                while (!exit.IsCompleted)
                {
                    try
                    {
                        int wait = rescue != null ? -1 : CheckFrame();
                        if (rescue == null && decisions.Count > 0 && !advancing && (delivery == null || !assigned))
                        {
                            double left = due - Now();
                            if (left <= 0)
                            {
                                if (delivery != null) throw new TimeoutException("No game-thread acknowledgement.");
                                Deliver();
                                continue;
                            }
                            if (delivery == null && left < 16) { WaitUntil(due); continue; }
                            wait = Math.Max(1, (int)left - 15);
                        }
                        bool listen = check != Check.Pick && rescue == null;
                        Task.WaitAny(new Task[] { exit, local, listen ? control : exit, server ?? exit }, wait);
                        if (exit.IsCompleted) break;
                        if (!local.IsCompleted && Hangs) throw new EndOfStreamException("Civ V does not answer.");
                        if (local.IsCompleted)
                        {
                            double at = heard = Now();
                            // A click made after End Turn must not overtake it on the other socket.
                            if (listen) ReadTurns();
                            var packet = local.GetAwaiter().GetResult();
                            local = game.ReceiveAsync();
                            if (rescue == null && FromGame(packet, at)) server = Task.Run((Func<string>)Read);
                            if (finalVerified)
                            {
                                StopReader(server);
                                server = null;
                                CloseChannel();
                                exit.Wait();
                                return;
                            }
                        }
                        if (control.IsCompleted && check != Check.Pick && rescue == null)
                        {
                            ReadTurns();
                            control = WaitForTurn();
                        }
                        if (server != null && server.IsCompleted)
                        {
                            string line = server.GetAwaiter().GetResult();
                            var order = json.Deserialize<MatchSession.Order>(line);
                            if (assigned && order.roster != null)
                            {
                                Send(new { op = "pulse", sent = Now() });
                                Roster(order.roster[0], order.roster[1]);
                            }
                            else if (assigned && order.clock != null) AdjustClock(order.sent, order.clock.Value, Now());
                            else if (assigned && order.chat != null) Chat(order.sender, order.chat, order.to);
                            else if (assigned && order.timer != null) { timer = order.timer; Timer(); }
                            else if (assigned && order.over != null) throw new SessionOver(new { order.over, settled });
                            else if (assigned && order.reload) throw new SessionOver(new { reload = true, turn, settled, cause = rescue });
                            else if (rescue != null) {}
                            else if (order.command != null) Enqueue(order);
                            else if (order.result == null) Notice(order, line);
                            if (finalVerified)
                            {
                                // Civ V keeps the results screen open. Its DLL can unload
                                // before the window closes, so stop sending presence there.
                                exit.Wait();
                                return;
                            }
                            server = Task.Run((Func<string>)Read);
                        }
                    }
                    catch (InvalidDataException error)
                    {
                        // A decision or a check that doesn't fit this copy of the game.
                        if (!assigned || watching || endpoint == null || rescue != null || server == null) throw;
                        if (server.IsCompleted) server = Task.Run((Func<string>)Read);
                        Rescue(error.Message);
                    }
                    catch (EndOfStreamException)
                    {
                        if (assigned && endpoint != null) Roster(0, 0);
                        StopReader(server);
                        server = null;
                        if (!WaitForGame(exit, ref local)) return;
                        // A running Civ V game owns this seat until it exits.
                        // Initial joins still time out if the server is absent.
                        if (!Rejoin(Stopwatch.StartNew(), delegate { Join(); return true; },
                                    assigned ? exit : null)) return;
                        heard = Now();  // Nothing was read in the meantime.
                        if (delivery != null && !assigned) due = Now() + 5000;
                        server = Task.Run((Func<string>)Read);
                    }
                }
            }
            catch (SessionOver end)
            {
                StopReader(server);
                server = null;
                CloseChannel();
                Console.WriteLine(json.Serialize(end.Event));
                exit.Wait();
            }
            catch (SocketException error)
            {
                // Civ V also closes the bound local UDP port on return to the
                // main menu. Release the seat even if its window stays open.
                if (!assigned || endpoint == null || error.SocketErrorCode != SocketError.ConnectionReset) throw;
            }
            finally { StopReader(server); }
        }

        private void StopReader(Task<string> server)
        {
            if (server == null || server.IsCompleted) return;
            try { StopSending(true); }
            catch (SocketException) {}
            catch (IOException) {}
            try { server.GetAwaiter().GetResult(); }
            catch (EndOfStreamException) {}
        }

        public override void Dispose()
        {
            turns.Close();
            game.Close();
            base.Dispose();
        }

        internal static int Main(string[] args)
        {
            try
            {
                MatchInvitation invite = args.Length == 1 && args[0] == "--invite"
                    ? MatchInvitation.Read(Console.ReadLine()) : null;
#if CHM_PLAYER
                if (invite == null) throw new ArgumentException("A private invitation is required.");
#else
                if (invite == null && args.Length != 4 && (args.Length != 5 || args[4] != "--assigned"))
                    throw new ArgumentException("Usage: CHM-Network-Test.exe HOST UNIT SEAT BUILD [--assigned]");
#endif
                using (var client = invite != null ? new GameLink(invite)
                                                   : new GameLink(args[0], args[1], Int32.Parse(args[2])))
                {
                    if (!client.Start(invite != null ? invite.build : args[3], invite != null || args.Length == 5)) return 3;
                    client.Relay();
                }
                return 0;
            }
            catch (OccupiedSeat error)
            {
                Console.Error.WriteLine(error.Message);
                return 2;
            }
#if CHM_PLAYER
            // Socket and parser errors can quote the endpoint or an invitation.
            // The private launcher presents the exit status in the player's language.
            catch (Exception) { return 1; }
#else
            catch (Exception error)
            {
                Console.Error.WriteLine(error);
                return 1;
            }
#endif
        }
    }
}
