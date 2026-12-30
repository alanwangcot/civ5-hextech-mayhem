// Copyright (c) 2026 Alan Wang
// Private console experiment. Each launcher owns one local game and one remote seat.
using System;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Net;
using System.Net.Sockets;
using System.Threading;

namespace ChmLauncher
{
    internal sealed partial class Launcher
    {
        private sealed partial class Probe
        {
            private sealed class Decision
            {
                public int sequence { get; set; }
                public double center { get; set; }
                public int winner { get; set; }
                public int[] order { get; set; }
                public int[][] accepted { get; set; }
                public MarchState final { get; set; }
            }

            private sealed class MarchState
            {
                public int turn { get; set; }
                public MarchUnit[] units { get; set; }
            }

            private sealed class MarchUnit
            {
                public int owner { get; set; }
                public int id { get; set; }
                public int x { get; set; }
                public int y { get; set; }
                public int? moves { get; set; }
                public int fromX, fromY, budget;
            }

            private sealed class HeldStep
            {
                // The DLL identifies the local click. An earlier opponent's
                // move may occupy the next position in the server journal.
                public int sequence, expected;
                public int[] order;
                public double center, clock, clicked, down;
                public IPEndPoint sender;
            }

            private sealed class MoveStatus
            {
                public int resolved { get; set; }
            }

            private sealed class MissionTiming
            {
                public double[] selection { get; set; }
                public double[][] dispatch { get; set; }
            }

            private MissionTiming NativeTiming(double center, double released, bool selected)
            {
                // Read only after settlement. A watching player may still have
                // a sample from a different unit's order earlier this turn.
                var samples = json.Deserialize<MissionTiming>(Step("duel view timing"));
                if (selected && samples.selection.Length != 0) samples.selection[6] -= center;
                else samples.selection = new double[0];
                samples.dispatch = samples.dispatch.Where(d => d.Length != 0 && d[6] >= released).ToArray();
                foreach (var dispatch in samples.dispatch) dispatch[6] -= center;
                return samples;
            }

            private HeldStep heldStep;
            private object lastMovement;
            private string scenario;
            private string encounter;
            private UdpClient gate;

            private void OpenGate(string name, ProcessStartInfo core)
            {
                if (name != "ruin" && name != "ranged" && name != "march" && name != "duel")
                    throw new ArgumentException("Expected a selection fixture.");
                scenario = name;
                gate = new UdpClient(new IPEndPoint(IPAddress.Loopback, 0));
                gate.Client.ReceiveTimeout = 3000;
                core.EnvironmentVariables["CHM_PROBE_GATE_PORT"] =
                    ((IPEndPoint)gate.Client.LocalEndPoint).Port.ToString();
            }

            // A selection contains nine little-endian int32s. Only the first
            // word (sequence) is outside the coordinator's eight-word order.
            private int[] Selection(string command, int sequence, out IPEndPoint sender, out double clicked)
            {
                gameCore.StandardInput.WriteLine(command);
                sender = null;
                byte[] packet = gate.Receive(ref sender);
                clicked = Now();
                if (packet.Length != 36 || BitConverter.ToInt32(packet, 0) != sequence ||
                    BitConverter.ToInt32(packet, 8) != seat)
                    throw new InvalidDataException("Wrong local mission or seat.");
                var order = new int[8];
                Buffer.BlockCopy(packet, 4, order, 0, 32);
                return order;
            }

            private static byte[] Reply(Decision decision, int sequence, int[] local, bool march, bool withhold,
                                        bool waypoint = false)
            {
                if (decision.sequence != sequence)
                    throw new InvalidDataException("Wrong authority window.");
                int[][] orders = decision.accepted;
                if (!march)
                {
                    if (decision.winner == -1 && decision.order == null)
                        orders = new int[0][];
                    else if (decision.order != null && decision.order.Length == 8 && decision.order[1] == decision.winner)
                        orders = new[] { decision.order };
                    else
                        throw new InvalidDataException("Winning order does not match this contest.");
                }
                if (orders == null || orders.Length > 2 || (withhold && orders.Length != 1))
                    throw new InvalidDataException("Invalid movement decision.");

                // Preserve the authority's order. Both approved steps travel in one datagram.
                int stride = march && !withhold && orders.Length > 0 ? (waypoint ? 15 : 10) : 9;
                var words = new int[Math.Max(orders.Length, 1) * stride];
                if (orders.Length == 0)
                {
                    words[0] = sequence;
                    words[1] = local[0];
                    words[2] = -1;
                }
                for (int i = 0; i < orders.Length; i++)
                {
                    int[] order = orders[i];
                    if (order == null || order.Length != 8 || order[0] != local[0] ||
                        order[1] < 0 || order[1] > 1 || (i > 0 && orders[0][1] == order[1]) ||
                        (order[1] == local[1] && !order.SequenceEqual(local)))
                        throw new InvalidDataException("Unexpected accepted order.");
                    int start = i * stride;
                    words[start] = sequence;
                    order.CopyTo(words, start + 1);
                    if (stride == 9) continue;
                    MarchState state = decision.final;
                    if (state == null || state.turn != order[0] || state.units == null || state.units.Length != 2)
                        throw new InvalidDataException("Missing movement result.");
                    MarchUnit unit = state.units[order[1]];
                    if (unit == null || unit.owner != order[1] || unit.id != order[2] ||
                        (!waypoint && (unit.x != order[4] || unit.y != order[5])) || !unit.moves.HasValue)
                        throw new InvalidDataException("Movement result does not match the accepted order.");
                    if (waypoint)
                    {
                        words[start + 9] = unit.x;
                        words[start + 10] = unit.y;
                        words[start + 11] = unit.moves.Value;
                        words[start + 12] = unit.fromX;
                        words[start + 13] = unit.fromY;
                        words[start + 14] = unit.budget;
                    }
                    else words[start + 9] = unit.moves.Value;
                }
                var result = new byte[words.Length * sizeof(int)];
                Buffer.BlockCopy(words, 0, result, 0, result.Length);
                return result;
            }

            private object Arm()
            {
                var request = new { op = "arm", sequence = session.Sequence + 1 };
                try { return json.DeserializeObject(Request(request)); }
                catch (EndOfStreamException)
                {
                    object reconnect = Recover();
                    // If the authority already closed this window, the caller
                    // must not submit a click against a later sequence.
                    if (session.Sequence >= request.sequence)
                        return new { sequence = session.Sequence, closed = true, last.command, reconnect };
                    return json.DeserializeObject(Request(request));
                }
            }

            private sealed class Opening
            {
                public int sequence { get; set; }
                public int turn { get; set; }
                public double arrived { get; set; }
                public double opens { get; set; }
            }

            private object OpenTurn(ProbeCommand input)
            {
                double started = Now();
                // Only the test drives artificial loading and link delays.
                WaitUntil(started + input.pause_ms + input.up);
                object recovery = null;
                Opening opening;
                while (true)
                {
                    try
                    {
                        opening = json.Deserialize<Opening>(Request(new {
                            op = "ready", turn = session.Turn, sequence = session.Sequence }));
                        break;
                    }
                    catch (EndOfStreamException)
                    {
                        // A restarted server requires new reports, even when
                        // both local games already reached this turn.
                        recovery = Recover();
                        session.Reconcile(delegate { recovery = Recover(); });
                    }
                }
                if (opening.opens <= 0 || opening.turn != session.Turn || opening.sequence != session.Sequence)
                    throw new InvalidDataException("The submitted view is no longer current.");
                WaitUntil(Now() + input.down);
                double received = Now() + offset;
                WaitUntil(opening.opens - offset);
                double enabled = Now() + offset;
                return new { opening.turn, opening.sequence, opening.opens, opening.arrived,
                             started = started + offset, received, enabled, recovery };
            }

            private object SelectStep(ProbeCommand input)
            {
                if (heldStep != null || input.sequence != session.Sequence + 1 ||
                    (input.center.HasValue && encounter != null))
                    throw new InvalidDataException("Unexpected movement window.");
                // Reconnecting recalibrates the clock. Keep the original offset
                // for the deadline, even when only the replay supplies a center.
                var held = new HeldStep { sequence = input.sequence, expected = input.sequence, clock = offset,
                    center = input.center.GetValueOrDefault(), down = input.down };
                string command = encounter == null
                    ? (input.kind == "shot" ? "duel shoot " : "duel select ") + input.sequence + " " +
                      input.unit + " " + String.Join(" ", input.target)
                    : "selection " + encounter + " " + input.sequence;
                // For scripted simultaneous moves, leave time for the game to
                // process the request. Still timestamp the real selection.
                // click_at aligns direct clicks without pre-arming the server.
                double? triggerAt = input.center ?? input.click_at;
                if (triggerAt.HasValue) WaitUntil(triggerAt.Value - held.clock - 6);
                else if (input.pause_ms > 0) WaitUntil(Now() + input.pause_ms);
                double triggered = Now();
                held.order = Selection(command, held.sequence, out held.sender, out held.clicked);
                heldStep = held;
                double stamp = held.clicked + held.clock;
                double dispatch = Submit(new { op = "submit", held.sequence, stamp, held.order }, held.clicked + input.up);
                double submitted = Now();
                string telemetry = ReadStep();
                return new { client = gameCore.Id, held.order, stamp, ipc_ms = held.clicked - triggered,
                    dispatch_ms = dispatch - held.clicked, submitted_ms = submitted - held.clicked,
                    held = json.DeserializeObject(telemetry), view = json.DeserializeObject(session.ReadView()) };
            }

            private Decision WindowDecision(HeldStep held, string command)
            {
                // MatchSession checked the grammar. Restore the fixed wire fields
                // omitted from the journal and preserve the server's dispatch order.
                string[] words = command.Split(' ');
                if (words[1] == "race")
                {
                    if (words[2] != encounter) throw new InvalidDataException("Unexpected encounter.");
                    held.center = Int64.Parse(words[3]);
                    if (words.Length == 4) return new Decision { sequence = held.sequence, winner = -1 };
                    int[] order = new int[8];
                    order[0] = session.Turn;
                    for (int i = 1; i <= 5; i++) order[i] = Int32.Parse(words[i+3]);
                    return new Decision { sequence = held.sequence, winner = order[1], order = order };
                }
                if (encounter != null) throw new InvalidDataException("Expected a contest decision.");
                long center = Int64.Parse(words[2]);
                if (held.center != 0 && center != held.center) throw new InvalidDataException("Unexpected movement deadline.");
                held.center = center;
                int[] fields = words.Skip(3).Select(Int32.Parse).ToArray();
                var final = new MarchState { turn = session.Turn, units = new MarchUnit[2] };
                var accepted = new int[fields.Length / 11][];
                for (int i = 0; i < fields.Length; i += 11)
                {
                    int owner = fields[i];
                    final.units[owner] = new MarchUnit { owner = owner, id = fields[i+1],
                        x = fields[i+5], y = fields[i+6], moves = fields[i+7],
                        fromX = fields[i+8], fromY = fields[i+9], budget = fields[i+10] };
                    accepted[i/11] = new[] { session.Turn, owner, fields[i+1], fields[i+2], fields[i+3], fields[i+4], 0, 0 };
                }
                return new Decision { sequence = held.sequence, accepted = accepted, final = final };
            }

            private string Observe(string command)
            {
                lastMovement = null;
                if (command == "duel cancel") return Step("duel state");
                string[] words = command.Split(' ');
                bool race = words[1] == "race";
                if ((race ? words[2] : null) != encounter) throw new InvalidDataException("Unexpected encounter.");
                int first = race ? 4 : 3;
                if (words.Length == first)
                {
                    encounter = null;
                    return Step("duel state");
                }
                // Only a single action of another player can use this replay path.
                // Our own click may still be held for the following window.
                int count = race ? 5 : 11;
                if (words.Length - first != count || Int32.Parse(words[first]) == seat)
                    throw new InvalidDataException("Missing local selection for an accepted order.");
                double center = Int64.Parse(words[first - 1]) - offset;
                double received = Now();
                WaitUntil(center + 200);
                double released = Now();
                Step(command);
                double applied = Now();
                string reply = Step("duel movement");
                lastMovement = new { command, sequence = session.Sequence + 1, passive = true,
                    received_ms = received - center, released_ms = released - center, applied_ms = applied - center,
                    settled_ms = Now() - center, native = NativeTiming(center, released, false),
                    phase = json.DeserializeObject(reply) };
                encounter = null;
                return reply;
            }

            private string ReleaseSteps(string command)
            {
                HeldStep held = heldStep;
                bool cancel = command == "duel cancel";
                if (held == null) return Observe(command);
                if (held.expected != session.Sequence + 1)
                    throw new InvalidDataException("No selection for this movement window.");
                if (!cancel && encounter == null && held.center == 0 &&
                    command.StartsWith("duel steps ", StringComparison.Ordinal) &&
                    Int64.Parse(command.Split(' ')[2]) < Math.Floor((held.clicked + held.clock) / 20) * 20 + 10)
                {
                    // Play the earlier result without returning a verdict to
                    // the local gate. This click keeps its original timestamp.
                    string previous = Observe(command);
                    ++held.expected;
                    return previous;
                }
                double received = Now();
                if (!cancel) WaitUntil(received + held.down);
                Decision decision = cancel ? new Decision { sequence = held.sequence, winner = -1 }
                                           : WindowDecision(held, command);
                byte[] packet = Reply(decision, held.sequence, held.order, decision.accepted != null, false, true);
                double center = cancel ? held.clicked : held.center - held.clock;
                double ready = Now();
                if (!cancel) WaitUntil(center + 200);
                double released = Now();
                gate.Send(packet, packet.Length, held.sender);
                string reply;
                do
                {
                    reply = Step("duel movement");
                    if (Now() - released > 2000) throw new TimeoutException("Movement window did not resolve.");
                } while (json.Deserialize<MoveStatus>(reply).resolved != held.sequence);
                lastMovement = new { command, sequence = held.expected, gate_sequence = held.sequence,
                    click_error_ms = held.clicked - center,
                    received_ms = received - center, ready_ms = ready - center,
                    released_ms = released - center, applied_ms = Now() - center,
                    native = NativeTiming(center, released, true),
                    phase = json.DeserializeObject(reply) };
                heldStep = null;
                if (!cancel) encounter = null;
                return reply;
            }

            private object Mission(ProbeCommand input)
            {
                switch (input.op)
                {
                    case "setup":
                        object baseline = json.DeserializeObject(Step("state"));
                        object initial = json.DeserializeObject(Step("contest setup"));
                        Step("clear");
                        Connect();
                        object authority = seat == 0
                            ? json.DeserializeObject(Request(new { op = "start", scenario })) : null;
                        return new { client = gameCore.Id, seat, baseline, initial, authority, ping, offset };
                    case "arm":
                        return json.DeserializeObject(Request(new { op = "arm", input.seed, input.drop }));
                    case "recover_move":
                        return json.DeserializeObject(RecoverMove(input));
                    case "audit_move":
                        return json.DeserializeObject(Request(new { op = "audit_move", input.sequence, input.owner }));
                    case "play":
                        return Play(input);
                    default:
                        throw new ArgumentException("Unknown mission operation.");
                }
            }

            private string RecoverMove(ProbeCommand input)
            {
                return Request(new { op = "recover_move", input.room, input.sequence });
            }

            private object Play(ProbeCommand input)
            {
                if (scenario == "march") Step("clear");
                bool watching = scenario == "march" && input.target == null;
                string selection = "selection " + scenario + " " + input.sequence;
                if (watching) selection = "selection watch " + input.sequence;
                else if (scenario == "march")
                    selection = "selection step " + input.sequence + " " + input.target[0] + " " + input.target[1];
                double clock = offset;
                if (input.center.HasValue) WaitUntil(input.center.Value - clock);
                else if (input.pause_ms > 0) WaitUntil(Now() + input.pause_ms);
                double triggered = Now(), clicked;
                IPEndPoint sender;
                int[] order = Selection(selection, input.sequence, out sender, out clicked);
                // An idle game's packet only registers its reply address with the launcher.
                if (watching != (order[2] == -1 && order[3] == -1))
                    throw new InvalidDataException("Unexpected watch or mission packet.");
                if (!watching)
                {
                    string line = json.Serialize(new { op = "submit", input.sequence, stamp = clicked + clock, order });
                    WaitUntil(clicked + input.up);
                    SendLine(line);
                }
                string held = ReadStep(); // Evidence only. The command came from the DLL socket.
                string response;
                double? recovery = null;
                try { response = Read(); }
                catch (EndOfStreamException)
                {
                    if (scenario != "march" || String.IsNullOrEmpty(input.room)) throw;
                    // The local selection is still held. Fetch the authority's
                    // exact draw for this window without submitting another command.
                    double lost = Now();
                    Connect();
                    response = RecoverMove(input);
                    recovery = Now() - lost;
                }
                WaitUntil(Now() + input.down);
                double received = Now();
                Decision decision = json.Deserialize<Decision>(response);
                double center = decision.center - clock;
                byte[] result = Reply(decision, input.sequence, order, scenario == "march", input.withhold);
                string pending = Step("selection state");
                if (scenario != "march") Step("sync");
                double ready = Now();
                double deadline = center + 200;
                WaitUntil(deadline);
                gate.Send(result, result.Length, sender);
                double sent = Now();
                do
                {
                    Step("selection state");
                    if (Now() - sent > 2000) throw new TimeoutException("Game did not resolve the mission.");
                } while (Step("selection resolved") != input.sequence.ToString());
                double applied = Now();
                object correction = null;
                if (scenario == "march")
                {
                    // Sample the first post-move archive before any telemetry or server audit.
                    Step("sync");
                    correction = json.DeserializeObject(Step("selection correction"));
                }
                return new {
                    client = gameCore.Id,
                    correction,
                    held = json.DeserializeObject(held), pending = json.DeserializeObject(pending),
                    final = json.DeserializeObject(Step("selection state")),
                    response = json.DeserializeObject(response),
                    timing = new { selection = order, stamp = clicked + clock,
                        ipc_ms = clicked - triggered, click_error_ms = clicked - center,
                        added_ms = new[] { input.up, input.down }, recovery_ms = recovery, received_ms = received - clicked,
                        ready_ms = ready - clicked, deadline_slack_ms = deadline - ready,
                        released_ms = sent - clicked, applied_ms = applied - clicked }
                };
            }
        }
    }
}
