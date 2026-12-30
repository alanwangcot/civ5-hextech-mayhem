// Copyright (c) 2026 Alan Wang
// Test entry point for the launcher. Neither SSH nor the scripted game driver ships.
using System;
using System.Diagnostics;
using System.IO;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using System.Web.Script.Serialization;

namespace ChmLauncher
{
    internal sealed partial class Launcher
    {
        private static int Main(string[] args)
        {
            try
            {
                if (args.Length == 5 && args[0] == "--join-server")
                    return RunAssigned(new[] { args[1], args[2], args[3], args[4] });
                if (args.Length == 6 && args[0] == "--play-server")
                    return RunAssigned(new[] { args[1], args[2], args[3], args[4] }, args[5]);
                if ((args.Length == 2 && args[0] == "--join-invite") ||
                    (args.Length == 3 && args[0] == "--play-invite"))
                    return RunAssigned(null, args.Length == 3 ? args[2] : null,
                                       MatchInvitation.Read(File.ReadAllText(args[1])));
                if (args.Length != 0) return Probe.RunReceipt(args);
                var json = new JavaScriptSerializer();
                var config = json.Deserialize<ProbeConfig>(Console.ReadLine());
                using (var probe = new Probe(config))
                {
                    string line;
                    while ((line = Console.ReadLine()) != null && line != "close")
                    {
                        object result = probe.Handle(json.Deserialize<ProbeCommand>(line));
                        Console.WriteLine(json.Serialize(result));
                    }
                }
                return 0;
            }
            catch (Exception error)
            {
                Console.Error.WriteLine(error);
                return 1;
            }
        }

        private static int RunAssigned(string[] endpoint, string profile = null, MatchInvitation invitation = null)
        {
            using (var link = new AssignedGame(Environment.CurrentDirectory, endpoint, invitation))
            {
                Console.WriteLine(link.Opening);
                // The SDK driver supplies a PID. In a playable session the
                // launcher already owns the exact process it just started.
                using (Process game = profile == null ? Process.GetProcessById(Int32.Parse(Console.ReadLine())) :
                                                           link.StartGame(profile))
                {
                    link.Bind(game);
                    Console.WriteLine(new JavaScriptSerializer().Serialize(new { bound = game.Id }));
                    var events = Task.Factory.StartNew(delegate {
                        string line;
                        while ((line = link.ReadEvent()) != null) Console.WriteLine(line);
                    }, TaskCreationOptions.LongRunning);
                    bool driver = profile == null || Environment.GetEnvironmentVariable("CHM_TEST_RETAIL_DRIVER") == "1";
                    var closed = driver ? Task.Factory.StartNew(() => Console.In.ReadToEnd(),
                        TaskCreationOptions.LongRunning) : null;
                    while (!events.IsCompleted && (closed == null || !closed.IsCompleted) && !game.WaitForExit(100)) {}
                    link.Stop();
                    events.GetAwaiter().GetResult();
                    return link.ExitCode;
                }
            }
        }

        private sealed class ProbeConfig
        {
            public string host { get; set; }
            public string unit { get; set; }
            public int seat { get; set; }
            public string exe { get; set; }
            public string arguments { get; set; }
            public string scenario { get; set; }
            public bool step_fault { get; set; }
            public bool restore { get; set; }
            public bool relay { get; set; }
        }

        private sealed class ProbeCommand
        {
            public string op { get; set; }
            public string kind { get; set; }
            public string packet { get; set; }
            public string room { get; set; }
            public string build { get; set; }
            public int sequence { get; set; }
            public bool fault { get; set; }
            public int? seed { get; set; }
            public double? center { get; set; }
            public double? click_at { get; set; }
            public double pause_ms { get; set; }
            public double up { get; set; }
            public double down { get; set; }
            public int unit { get; set; }
            public int city { get; set; }
            public int item { get; set; }
            public int[] target { get; set; }
            public int[] order { get; set; }
            public bool withhold { get; set; }
            public bool audit { get; set; }
            public int owner { get; set; }
            public int delta { get; set; }
            public int? drop { get; set; }
        }

        private sealed partial class Probe : SeatChannel
        {
            private Probe(string host, string unit, int seat) : base(host, unit, seat) {}

            private Process gameCore;
            private ProcessStartInfo restoreCore;
            private MatchSession session;
            private MatchSession.Order last;
            private bool disconnected;

            private sealed class TurnStatus
            {
                public int turn { get; set; }
                public int seat { get; set; }
                public int sent { get; set; }
                public int[] held { get; set; }
                public bool[] ready { get; set; }
                public int blocker { get; set; }
                public bool canEnd { get; set; }
                public bool all { get; set; }
                public bool applied { get; set; }
            }

            private TurnStatus beganTurn, pendingTurn, sentTurn, barrier;
            private object lastTurnCheck;

            private TurnStatus BeginTurn()
            {
                int turn = session.Turn;
                if (beganTurn == null || beganTurn.turn != turn)
                {
                    beganTurn = json.Deserialize<TurnStatus>(Step("turngate begin " + (turn + 1)));
                    // The scripted duel enables policy saving. Dismiss that
                    // notification like the player right-clicking End Turn.
                    if (beganTurn.blocker == 0) Step("turngate policy");
                }
                return beganTurn;
            }

            private void HoldTurn()
            {
                BeginTurn();
                int turn = session.Turn;
                string reply = Step(seat == 0 ? "turngate click" : "turngate force");
                TurnStatus status = json.Deserialize<TurnStatus>(reply);
                int[] held = status.held;
                if (held.Length != 4 || held[0] != turn + 1 || held[1] != turn || held[2] != seat ||
                    status.ready[seat] || status.all || status.sent != (sentTurn == null ? 0 : sentTurn.sent))
                    throw new InvalidDataException("Local End Turn control was not held: " + reply);
                pendingTurn = status;
            }

            private string DuelStep(string command)
            {
                if (command != "duel encounter exchange" && command.StartsWith("duel encounter ", StringComparison.Ordinal))
                    encounter = command.Substring("duel encounter ".Length);
                if (restoreCore != null)
                {
                    // Historical decisions have no pending click in this new game.
                    // The host delivers them exactly as on a restarted referee.
                    if (command == "duel cancel") return Step("duel state");
                    string historical = Step(command);
                    if (command.StartsWith("duel steps ", StringComparison.Ordinal) ||
                        command.StartsWith("duel race ", StringComparison.Ordinal))
                    {
                        encounter = null;
                        return Step("duel state");
                    }
                    return historical;
                }
                if (command == "duel cancel" || command.StartsWith("duel steps ", StringComparison.Ordinal) ||
                    command.StartsWith("duel race ", StringComparison.Ordinal)) return ReleaseSteps(command);
                // Another player's receipt can land ahead of this local click.
                if (heldStep != null && heldStep.center == 0 && encounter == null &&
                    Regex.IsMatch(command, @"\Aduel (draft|produce|found|research|skip|complete|resume [0-9]+) (?!" + seat + ")[0-7]( |$)"))
                    ++heldStep.expected;
                if (!command.StartsWith("duel complete ", StringComparison.Ordinal)) return Step(command);
                int owner = command[command.Length - 1] - '0';
                int turn = session.Turn;
                if (owner == seat && (pendingTurn == null || pendingTurn.turn != turn))
                    throw new InvalidDataException("No local End Turn control for this confirmation.");
                bool relay = owner == seat && turnRelay != null;
                string reply = relay ? ApproveTurn() : Step(owner == seat ? "turngate confirm " + String.Join(" ", pendingTurn.held)
                                                  : "turngate remote " + turn + " " + owner);
                TurnStatus status = json.Deserialize<TurnStatus>(reply);
                int previous = sentTurn == null ? 0 : sentTurn.sent;
                if ((!relay && !status.applied) || !status.ready[owner] || status.all || status.sent != previous + (owner == seat ? 1 : 0))
                    throw new InvalidDataException("Wrong native End Turn delivery: " + reply);
                if (owner == seat) sentTurn = status;
                if (status.ready[0] && status.ready[1])
                {
                    // TurnAllComplete is a separate message. MatchSession pumps
                    // the next frame only after checking this turn's phase.
                    reply = Step("turngate barrier " + turn);
                    barrier = json.Deserialize<TurnStatus>(reply);
                    if (!barrier.applied || !barrier.all || barrier.sent != status.sent)
                        throw new InvalidDataException("Turn barrier was not delivered: " + reply);
                }
                return reply;
            }

            internal Probe(ProbeConfig config) : this(config.host, config.unit, config.seat)
            {
                if (Path.GetFileName(config.exe) != "civ5headless.exe")
                    throw new ArgumentException("Expected the private test game.");
                var core = Pipes(config.exe, config.arguments);
                foreach (string key in new[] { "TEMP", "TMP", "USERPROFILE", "APPDATA", "LOCALAPPDATA" })
                    core.EnvironmentVariables[key] = Environment.CurrentDirectory;
                foreach (string key in new[] { "CHM_PROBE_ROLE", "CHM_PROBE_PORT", "CHM_PROBE_DELAY_MS", "CHM_PROBE_LOG",
                                               "CHM_LIVE_SEQUENCE", "CHM_TEST_LIVE_FRAMES", "CHM_TEST_AUTO_END_TURN", "CHM_PROBE_TURN_PORT" })
                    core.EnvironmentVariables.Remove(key);
                core.EnvironmentVariables["CHM_TEST_PEER"] = "1";
                core.EnvironmentVariables["CHM_TEST_MP"] = "1";
                core.EnvironmentVariables["CHM_TEST_SEAT"] = seat.ToString();
                core.EnvironmentVariables.Remove("CHM_PROBE_GATE_PORT");
                core.EnvironmentVariables.Remove("CHM_PROBE_STEP_FAULT");
                if ((config.scenario == "march" || config.scenario == "duel") && config.step_fault)
                    core.EnvironmentVariables["CHM_PROBE_STEP_FAULT"] = "1";
                if (config.scenario != null) OpenGate(config.scenario, core);
                if (config.relay) OpenTurnRelay(core);
                if (config.restore) restoreCore = core;
                else gameCore = Process.Start(core);
            }

            private string Step(string command)
            {
                gameCore.StandardInput.WriteLine(command);
                return ReadStep();
            }

            private string ReadStep()
            {
                string line;
                while ((line = gameCore.StandardOutput.ReadLine()) != null)
                {
                    if (line.StartsWith("PEER ", StringComparison.Ordinal)) return line.Substring(5);
                    if (line.StartsWith("ERROR ", StringComparison.Ordinal)) throw new InvalidDataException(line);
                }
                throw new InvalidOperationException("Local game exited.");
            }

            private object Welcome(MatchSession.Welcome match)
            {
                return new { match.room, match.sequence, match.turn, match.build, match.worker, match.coordinator,
                    match.held, replayed = match.orders.Length, client = gameCore.Id, ping };
            }

            private object Completion()
            {
                return new { op = "duel", turn = pendingTurn.turn, action = "complete" };
            }

            private sealed class Checkpoint
            {
                public string room { get; set; }
                public string build { get; set; }
                public int sequence { get; set; }
                public int turn { get; set; }
                public string save { get; set; }
            }

            private object Restore(ProbeCommand input)
            {
                if (restoreCore == null || gameCore != null || scenario != "duel")
                    throw new InvalidOperationException("Expected a new game for this seat.");
                var timer = Stopwatch.StartNew();
                Checkpoint checkpoint = null;
                int bytes = 0;
                var restored = Rejoin(timer, delegate
                {
                    // If the channel closed during the local load, resume from
                    // that checkpoint without launching a second game.
                    if (session == null)
                    {
                        checkpoint = json.Deserialize<Checkpoint>(input.op == "enter" ? Request(new { op = "enter" })
                            : Request(new { op = "seat_save", input.room, input.build }));
                        if (String.IsNullOrEmpty(checkpoint.save) || String.IsNullOrEmpty(checkpoint.room) ||
                            (input.op != "enter" && (checkpoint.room != input.room || checkpoint.build != input.build)))
                            throw new InvalidDataException("No checkpoint for this room and build.");
                        byte[] data = Convert.FromBase64String(checkpoint.save);
                        bytes = data.Length;
                        using (var save = new FileStream("Rejoin.Civ5Save", FileMode.CreateNew, FileAccess.Write))
                            save.Write(data, 0, bytes);
                        gameCore = Process.Start(restoreCore);
                        session = new MatchSession(seat, checkpoint.room, checkpoint.sequence, DuelStep, Request, Read);
                        if (session.Turn != checkpoint.turn) throw new InvalidDataException("Wrong checkpoint turn.");
                    }
                    return session.Join();
                });
                restoreCore = null;
                if (restored.orders.Length != 0) last = restored.orders[restored.orders.Length - 1];
                Step("duel route enable");
                if (restored.held) HoldTurn();
                return new { restored = Welcome(restored), checkpoint = checkpoint.sequence,
                    from_turn = checkpoint.turn, bytes, retried = false, elapsed_ms = timer.Elapsed.TotalMilliseconds };
            }

            private double Submit(object order, double sendAt = 0)
            {
                // Prepare the message before the simulated uplink expires.
                string line = json.Serialize(order);
                if (sendAt > 0) WaitUntil(sendAt);
                double dispatch = Now();
                try { SendLine(line); }
                catch (EndOfStreamException) { disconnected = true; }
                return dispatch;
            }

            private object Recover()
            {
                var timer = Stopwatch.StartNew();
                return Rejoin(timer, delegate
                {
                    int? selection = heldStep != null ? (int?)heldStep.expected : null;
                    double? stamp = heldStep != null && heldStep.center == 0 && encounter == null
                        ? (double?)(heldStep.clicked + heldStep.clock) : null;
                    var restored = session.Join(selection, stamp);
                    if (restored.orders.Length != 0) last = restored.orders[restored.orders.Length - 1];
                    object pick = session.PendingPick();
                    if (pick != null) Send(pick);
                    foreach (object order in session.PendingProduction.Values) Send(order);
                    // Join replays accepted clicks through DuelStep. A held click is
                    // durable too, but has no order to replay until both reports match.
                    bool retryTurn = pendingTurn != null && pendingTurn.turn == session.Turn &&
                        (sentTurn == null || sentTurn.turn != session.Turn) && !restored.held;
                    if (retryTurn) Send(Completion());
                    disconnected = false;
                    return new { restored = Welcome(restored), retried = pick != null || session.PendingProduction.Count != 0 || retryTurn,
                                 elapsed_ms = timer.Elapsed.TotalMilliseconds };
                });
            }

            private void VerifyTurn(ProbeCommand input)
            {
                if (!session.NeedsTurnCheck || input.withhold) return;
                int turn = session.Turn, sequence = session.Sequence;
                bool repaired = session.Reconcile(delegate { Recover(); });
                lastTurnCheck = new { turn, sequence, repaired };
                // Tests may sample the first SDK checks or deliberately drift
                // again here, before the game consumes the final decision.
                if (input.audit) { Step("sync city"); Step("sync"); }
                if (input.fault) Step("city fault");
            }

            private object RecoverTurn(ProbeCommand input)
            {
                object receipt = Recover();
                VerifyTurn(input);
                return receipt;
            }

            internal object Handle(ProbeCommand input)
            {
                if (gate != null && scenario != "duel" && input.op != "end") return Mission(input);
                switch (input.op)
                {
                    case "enter":
                    case "restore":
                        return Restore(input);
                    case "try_start":
                        return json.DeserializeObject(Request(new { op = "start", scenario = "duel" }));
                    case "create":
                    case "join":
                        Connect();
                        if (input.op == "create")
                        {
                            var opened = json.Deserialize<MatchSession.Welcome>(Request(new { op = "start", scenario = "duel" }));
                            input.room = opened.room;
                            input.sequence = opened.sequence;
                        }
                        else
                        {
                            var rejected = json.Deserialize<MatchSession.Welcome>(Request(new {
                                op = "catchup", input.room, input.sequence, build = "wrong-build" }));
                            if (!rejected.incompatible)
                                throw new InvalidDataException("Mismatched build joined the game.");
                        }
                        session = new MatchSession(seat, input.room, input.sequence, DuelStep, Request, Read);
                        return Welcome(session.Join());
                    case "rng":
                    {
                        object mark = json.DeserializeObject(Step("rng mark"));
                        uint observed = json.Deserialize<uint>(Step("rng fault"));
                        bool? early = input.fault ? json.Deserialize<bool>(Step("rng check")) : (bool?)null;
                        object recovery = null;
                        bool corrected = session.Reconcile(delegate { recovery = Recover(); });
                        bool matched = json.Deserialize<bool>(Step("rng check"));
                        return new { mark, observed, early, repaired = corrected, matched, client = gameCore.Id,
                            sequence = session.Sequence, reconnect = recovery, view = json.DeserializeObject(session.ReadView()) };
                    }
                    case "fault":
                        return json.DeserializeObject(Step(input.city == 0 ? "city fault" : "city fault " + input.city));
                    case "city_state":
                        return json.DeserializeObject(Step("city state"));
                    case "unit_fault":
                        return json.DeserializeObject(Step("unit fault " + input.unit));
                    case "unit_drift":
                        return json.DeserializeObject(Step("unit drift " + input.owner + " " + input.unit + " " + input.delta));
                    case "archer_fault":
                        return json.DeserializeObject(Step("duel archer fault"));
                    case "opponent_fault":
                        return json.Deserialize<bool>(Step("duel opponent fault"));
                    case "verify_city":
                        return json.DeserializeObject(Request(new { input.op, input.city, input.packet,
                            sequence = session.Sequence }));
                    case "receive_city":
                        return json.DeserializeObject(Step("duel view archive city " + input.owner + " " + input.city));
                    case "verify_unit":
                        return json.DeserializeObject(Request(new { input.op, input.unit, input.packet,
                            sequence = session.Sequence }));
                    case "receive_unit":
                        return json.DeserializeObject(Step("duel view archive unit " + input.owner + " " + input.unit));
                    case "clear":
                    case "clear city":
                    case "sync":
                    case "sync city":
                        Step(input.op);
                        break;
                    case "audit":
                    case "race_timing":
                    case "step_timing":
                    case "reset_deltas":
                        return json.DeserializeObject(Request(new { input.op, sequence = session.Sequence }));
                    case "check":
                        if (input.fault) Step("city fault");
                        object reconnect = null;
                        bool repaired = session.Reconcile(delegate { reconnect = Recover(); });
                        return new { repaired, client = gameCore.Id, sequence = session.Sequence, reconnect,
                                     view = json.DeserializeObject(session.ReadView()) };
                    case "disconnect":
                        // Drop just this test transport. Keep the local game and launcher alive.
                        Disconnect();
                        break;
                    case "pick":
                    case "reroll":
                        Submit(session.Pick(2 - seat, input.op == "reroll"));
                        break;
                    case "found":
                        Submit(new { op = "duel", action = "found", turn = session.Turn, input.unit, input.target });
                        break;
                    case "early_complete":
                        // Negative control for a stale click while another city needs production.
                        Send(new { op = "duel", action = "complete", turn = session.Turn });
                        break;
                    case "popup_counts":
                        return json.DeserializeObject(Step("duel view popup counts"));
                    case "popup":
                        var click = json.Deserialize<ProbeCommand>(
                            Step("duel view popup " + input.city + " " + input.kind + " " + input.item));
                        if (click.owner != seat) throw new InvalidDataException("Another player's production click.");
                        Submit(session.Produce(click.city, click.kind, click.item));
                        break;
                    case "research_options":
                        return json.DeserializeObject(Step("duel view research"));
                    case "research":
                        Submit(new { op = "duel", action = "research", turn = session.Turn, input.item });
                        break;
                    case "production":
                        return json.DeserializeObject(Step("duel view production"));
                    case "produce":
                        Submit(session.Produce(input.city, input.kind, input.item));
                        break;
                    case "choices":
                        return json.DeserializeObject(Step("duel choices"));
                    case "arm":
                        return Arm();
                    case "ready":
                        return OpenTurn(input);
                    case "route_enable":
                        return json.Deserialize<bool>(Step("duel route enable"));
                    case "select":
                        return SelectStep(input);
                    case "corrections":
                        return json.DeserializeObject(Step("duel view corrections"));
                    case "movement":
                        return lastMovement;
                    case "selection_state":
                        return json.DeserializeObject(Step("selection state"));
                    case "turn_begin":
                        return BeginTurn();
                    case "auto":
                        return json.Deserialize<int[]>(Step("duel auto"));
                    case "resume":
                        Send(new { op = "duel", turn = session.Turn, action = input.op, input.order });
                        break;
                    case "skip":
                        Send(new { op = "duel", turn = session.Turn, action = input.op, input.unit, input.target });
                        break;
                    case "turn_status":
                        return json.DeserializeObject(Step("turngate state"));
                    case "turn_check":
                        return lastTurnCheck;
                    case "turn_controls":
                        return new { began = beganTurn, pending = pendingTurn, sent = sentTurn, barrier };
                    case "prepare":
                    case "encounter":
                        Send(new { op = "duel", turn = session.Turn, action = input.op, input.kind });
                        break;
                    case "complete":
                        HoldTurn();
                        Submit(Completion());
                        break;
                    case "next":
                        if (disconnected) return RecoverTurn(input);
                        while (true)
                        {
                            int sequence = session.Sequence;
                            VerifyTurn(input);
                            if (sequence != session.Sequence) break;
                            string line;
                            try { line = Read(); }
                            catch (EndOfStreamException) { return RecoverTurn(input); }
                            var message = json.Deserialize<MatchSession.Order>(line);
                            if (session.Apply(message))
                            {
                                last = message;
                                if (turnRelay != null && AwaitAutoTurn(message)) continue;
                                break;
                            }
                            if (message.held && turnRelay != null) SampleHeldTurn(input);
                            if (message.held && input.withhold) return new { message.held, message.sequence, message.turn };
                            if (message.rejected) return new { message.rejected, message.sequence, message.turn };
                            if (message.stale) return new { message.stale, message.sequence, message.turn };
                        }
                        break;
                    case "repeat":
                        if (session.Apply(last)) throw new InvalidDataException("Duplicate applied.");
                        break;
                    case "end":
                        return json.DeserializeObject(Request(new { op = "end" }));
                    default:
                        throw new ArgumentException("Unknown test operation.");
                }
                return new { turn = session.Turn, sequence = session.Sequence };
            }

            public override void Dispose()
            {
                if (gate != null) gate.Close();
                if (turnRelay != null) turnRelay.Close();
                try { base.Dispose(); }
                finally { Close(gameCore); }
            }
        }
    }
}
