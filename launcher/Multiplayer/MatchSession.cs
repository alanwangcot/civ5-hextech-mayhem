// Copyright (c) 2026 Alan Wang
// Compiled only by the private multiplayer test build.
using System;
using System.Collections.Generic;
using System.IO;
using System.Text.RegularExpressions;
using System.Web.Script.Serialization;

namespace ChmLauncher
{
    // The transport can reconnect while this instance and its game process stay alive.
    internal sealed class MatchSession
    {
        internal static bool CorrectionOwner(int seat, int owner, bool opponent)
        {
            // BNW reserves the last player slot for barbarians.
            return opponent ? owner >= 0 && owner <= 63 && owner != seat : owner == seat;
        }

        internal sealed class Result
        {
            public int team { get; set; }
            public int victory { get; set; }
        }

        internal sealed class Order
        {
            public Result result { get; set; }
            public int[] eliminated { get; set; }
            public int[] waiting { get; set; }  // Seats whose click from this window is still to be judged
            public string room { get; set; }
            public int sequence { get; set; }
            public int turn { get; set; }
            public string command { get; set; }
            public long? applyAt { get; set; }
            public uint? before { get; set; }
            public int[][] targets { get; set; }
            public bool advance { get; set; }
            public bool held { get; set; }
            public bool stale { get; set; }
            public bool rejected { get; set; }
            public bool ending { get; set; } // This refusal answers End Turn
            public int rejected_city { get; set; }
            public int[] roster { get; set; }
            public double? clock { get; set; }
            public double sent { get; set; }
            public int sample { get; set; }
            public string chat { get; set; }
            public int sender { get; set; }
            public int to { get; set; } // A player, -1 for all, -2 for a side
            public long[] timer { get; set; }
            public Dictionary<string, object> over { get; set; }
            public bool reload { get; set; }
        }

        internal sealed class Snapshot
        {
            public int turn { get; set; }
            public bool net { get; set; }
            public string build { get; set; }
            public Draft draft { get; set; }
        }

        internal sealed class Draft
        {
            public int round { get; set; }
            public int revision { get; set; }
            public int locked { get; set; }
        }

        internal sealed class View
        {
            public int seat { get; set; }
            public uint seed { get; set; }
            public Snapshot player { get; set; }
        }

        private sealed class PickRequest
        {
            public string op { get { return "duel"; } }
            public string action { get; set; }
            public int turn { get; set; }
            public int round { get; set; }
            public int slot { get; set; }
            public int revision { get; set; }
        }

        internal sealed class Welcome
        {
            public string room { get; set; }
            public string build { get; set; }
            public int sequence { get; set; }
            public int turn { get; set; }
            public int worker { get; set; }
            public int coordinator { get; set; }
            public Order[] orders { get; set; }
            public bool held { get; set; }
            public bool barrier { get; set; }
            public bool incompatible { get; set; }
            public bool reload { get; set; }
        }

        private sealed class Phase
        {
            public int turn { get; set; }
            public bool[] active { get; set; }  // One entry for each seat
            internal bool AllActive { get { return Array.TrueForAll(active, a => a); } }
        }

        internal sealed class Comparison
        {
            public string room { get; set; }
            public int sequence { get; set; }
            public bool matched { get; set; }
            public bool unhandled { get; set; }
            public int remaining { get; set; }
            public int[] city { get; set; }
            public int[] food { get; set; }
            public int[] cityHp { get; set; }
            public int[] research { get; set; }
            public int[] culture { get; set; }
            public int[] faith { get; set; }
            public int[] experience { get; set; }
            public int[] moves { get; set; }
            public int[] hp { get; set; }
            public int[] opponent { get; set; }
            public int[] treasury { get; set; }
            public uint[] random { get; set; }
        }

        private readonly JavaScriptSerializer json = new JavaScriptSerializer();
        private readonly Func<string, string> game;
        private readonly Func<object, string> request;
        private readonly Func<string> read;
        private readonly string room;
        private readonly string build;
        private readonly int seat;
        private PickRequest pending;
        private bool atBarrier;
        internal bool NeedsTurnCheck { get; private set; }

        internal int Sequence { get; private set; }
        internal int Turn { get; private set; }

        internal MatchSession(int seat, string room, int sequence, Func<string, string> game,
                              Func<object, string> request, Func<string> read)
        {
            this.seat = seat;
            this.game = game;
            this.request = request;
            this.read = read;
            this.room = room;
            Sequence = sequence;
            Snapshot state = json.Deserialize<Snapshot>(game("state"));
            if (!state.net || String.IsNullOrEmpty(state.build))
                throw new InvalidDataException("Expected a multiplayer core with a build ID.");
            build = state.build;
            Turn = state.turn;
        }

        internal Welcome Join(int? selection = null, double? stamp = null)
        {
            string reply = request(new { op = "catchup", room, build, sequence = Sequence, selection, stamp });
            Welcome match = json.Deserialize<Welcome>(reply);
            if (match.incompatible || match.room != room || match.build != build)
                throw new InvalidDataException("The room or gameplay build does not match.");
            foreach (Order order in match.orders)
                Apply(order);
            if (Sequence != match.sequence || Turn != match.turn)
                throw new InvalidDataException("Incomplete match history.");
            atBarrier = NeedsTurnCheck = match.barrier;
            return match;
        }

        internal object Pick(int slot, bool reroll = false)
        {
            View view = json.Deserialize<View>(ReadView());
            Draft hand = view.player.draft;
            if (view.seat != seat || view.player.turn != Turn || hand == null || hand.locked != 0)
                throw new InvalidOperationException("No open draft for this player.");
            pending = new PickRequest { action = reroll ? "reroll" : "pick",
                turn = Turn, round = hand.round, slot = slot, revision = hand.revision };
            return pending;
        }

        // A replayed pick or reroll changes the hand's lock or revision.
        internal object PendingPick()
        {
            if (pending == null) return null;
            View view = json.Deserialize<View>(ReadView());
            Draft hand = view.player.draft;
            if (view.seat != seat || view.player.turn != pending.turn || hand == null || hand.locked != 0 ||
                hand.round != pending.round || hand.revision != pending.revision)
                pending = null;
            return pending;
        }

        // A replayed order for one city cannot consume another city's unsent choice.
        internal readonly Dictionary<int, object> PendingProduction = new Dictionary<int, object>();

        internal object Produce(int city, string kind, int item)
        {
            var request = new { op = "duel", action = "produce", turn = Turn, city, kind, item };
            PendingProduction[city] = request;
            return request;
        }

        internal string ReadView()
        {
            return game("duel view " + seat);
        }

        // Only server decisions reach the local simulation. Never run arbitrary text in the host.
        internal bool Apply(Order order)
        {
            // The authority acknowledges a held or repeated completion without running it.
            if (order.held || order.stale || order.rejected)
            {
                if (order.turn != Turn || order.sequence != Sequence || order.advance || order.command != null ||
                    ((order.stale || order.rejected) && (order.held || order.room != room)))
                    throw new InvalidDataException("Unexpected order acknowledgment.");
                if (order.rejected) PendingProduction.Remove(order.rejected_city);
                if (order.held && !atBarrier) atBarrier = NeedsTurnCheck = true;
                return false;
            }
            if (order.room != room)
                throw new InvalidDataException("Order for a different room.");
            if (order.sequence <= Sequence)
                return false;
            if (order.sequence != Sequence + 1 || order.turn != Turn)
                throw new InvalidDataException("Match history has a gap.");
            // MOVE_TO (0), RANGE_ATTACK (19) and melee (-22) share a window.
            // A lost melee attacker has no endpoint and reports -1 -1 0.
            // The arrival balance may be negative on rough terrain.
            // Each confirmed action ends with its origin and positive starting moves.
            if (!Regex.IsMatch(order.command, @"\Aduel (prepare( manual)?|cancel|(complete|reopen) [0-7]|draft [0-7] (pick|reroll) [0-9]+ [123] [0-9]+"
                                              + @"|produce [0-7] [0-9]+ (train|construct|create|maintain) [0-9]+( (replace|append|front))?"
                                              + @"|queue [0-7]( [0-9]+){2,3}"
                                              + @"|capture [0-7] [0-9]+ (annex|puppet|raze)"
                                              + @"|citizen [0-7] [0-9]+ (focus|avoid|work|unwork|reset|manual|assign|remove|sell) -?[0-9]+"
                                              + @"|found [0-7]( [0-9]+){3}"
                                              + @"|use [0-7] [1-9][0-9]*( -?[0-9]+){2} [0-9]+"
                                              + @"|policy [0-7] ((branch|policy) [0-9]+|switch [0-9]+ [0-9]+ [0-9]+)|war [0-7] [0-9]+"
                                              + @"|build [0-7]( [0-9]+){4}"
                                              + @"|stance [0-7] [0-9]+ (5|6|7|13)( [0-9]+){2}|wake [0-7]( [0-9]+){3}|promote [0-7]( [0-9]+){2}"
                                              + @"|research [0-7] [0-9]+"
                                              + @"|encounter (ruin|ranged|exchange)|race (ruin|ranged) (0|[1-9][0-9]*)( [0-7]( (0|[1-9][0-9]*)){4})?"
                                              + @"|steps (0|[1-9][0-9]*)( [0-7] (0|[1-9][0-9]*) "
                                              + @"((-22|0|19)( (0|[1-9][0-9]*)){4} (0|-?[1-9][0-9]*)|-22( (0|[1-9][0-9]*)){2} -1 -1 0)"
                                              + @"( (0|[1-9][0-9]*)){2} [1-9][0-9]*){0,2}"
                                              + @"|resume (0|[1-9][0-9]*) [0-7]( (0|[1-9][0-9]*)){4} 0"
                                              + @"|skip [0-7] (0|[1-9][0-9]*)( [0-9]+ [0-9]+)?)\z")
                || (order.advance && !order.command.StartsWith("duel complete ", StringComparison.Ordinal)))
                throw new InvalidDataException("Unexpected match command.");
            Phase phase = json.Deserialize<Phase>(game(order.command));
            if (phase.turn != Turn || !phase.AllActive)
                throw new InvalidDataException("Players are in different turn phases.");
            if (order.advance)
            {
                for (int i = 0; i < 2000; ++i)
                {
                    phase = json.Deserialize<Phase>(game("duel state"));
                    if (phase.turn > Turn && phase.AllActive) break;
                }
                if (phase.turn != Turn + 1 || !phase.AllActive)
                    throw new InvalidDataException("Next human turn did not start.");
                Turn = phase.turn;
            }
            Sequence = order.sequence;
            atBarrier = NeedsTurnCheck = false;
            if (order.advance) PendingProduction.Clear();
            else if (order.command.StartsWith("duel produce " + seat + " ", StringComparison.Ordinal))
                PendingProduction.Remove(Int32.Parse(order.command.Split(' ')[3]));
            if (pending != null && (pending.turn != Turn ||
                order.command.StartsWith("duel draft " + seat + " ", StringComparison.Ordinal)))
                pending = null;
            return true;
        }

        private Comparison Report(out string observed)
        {
            while (true)
            {
                int sequence = Sequence;
                observed = ReadView();
                bool barrier = atBarrier;
                string reply = request(new { op = "report", sequence, barrier, observed = json.DeserializeObject(observed) });
                // An opponent may have acted before the server processed this report.
                // Consume their broadcasts and the old response before reading a fresh view.
                Order order;
                // Stale order receipts carry the room. A bare stale reply answers this report.
                while ((order = json.Deserialize<Order>(reply)).command != null || order.held || order.rejected ||
                       (order.stale && order.room != null))
                {
                    Apply(order);
                    reply = read();
                }
                // A final click can cross an ordinary comparison without
                // advancing the sequence. Sample again after seeing the hold.
                if (sequence == Sequence && barrier == atBarrier) return json.Deserialize<Comparison>(reply);
            }
        }

        internal bool Reconcile(Action reconnect)
        {
            bool repaired = false;
            while (true)
            {
                Comparison result;
                string observed;
                try { result = Report(out observed); }
                catch (EndOfStreamException) { reconnect(); continue; }
                if (result.matched)
                {
                    NeedsTurnCheck = false;
                    return repaired;
                }
                if (repaired) throw new InvalidDataException("Game state still differs after the repair.");
                if (result.room != room || result.sequence != Sequence)
                    throw new InvalidDataException("No applicable repair for this state.");
                int[] city = result.city;
                int[] unit = result.moves ?? result.hp ?? result.opponent;
                uint[] random = result.random;
                if (unit != null)
                {
                    // The game thread rechecks sight and the observed HP.
                    bool opponent = result.opponent != null;
                    string command = opponent ? "duel opponent repair " :
                        result.moves != null ? "unit repair " : "duel archer repair ";
                    if (city != null || random != null || (result.moves != null && result.hp != null) ||
                        (opponent && (result.moves != null || result.hp != null)) ||
                        unit.Length != 7 || unit[0] != Turn || !CorrectionOwner(seat, unit[1], opponent) ||
                        !json.Deserialize<bool>(game(command + String.Join(" ", unit))))
                        throw new InvalidDataException("Unit correction no longer applies.");
                }
                else if (random != null)
                {
                    // The server recognized one extra draw. The core restores its saved generator
                    // only if the turn, current seed and predicted next seed all still agree.
                    View view = json.Deserialize<View>(observed);
                    if (city != null || random.Length != 3 || random[0] != Turn || view.seat != seat ||
                        view.player.turn != Turn || view.seed != random[1] || observed != ReadView() ||
                        !json.Deserialize<bool>(game("rng repair " + String.Join(" ", random))))
                        throw new InvalidDataException("Random state correction no longer applies.");
                }
                else
                {
                    if (city == null || city.Length != 7 || city[0] != Turn || city[1] != seat)
                        throw new InvalidDataException("No applicable repair for this state.");
                    // The core checks city ID, current order and the observed value again on its game thread.
                    game("city repair " + String.Join(" ", city));
                }
                repaired = true;
            }
        }
    }
}
