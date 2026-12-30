// Copyright (c) 2026 Alan Wang
// Test the launcher with deterministic core and transport callbacks, no game or server needed.
using System;
using System.Collections.Generic;
using System.IO;
using System.Web.Script.Serialization;

namespace ChmLauncher
{
    internal static class MatchSessionTests
    {
        private static readonly JavaScriptSerializer Json = new JavaScriptSerializer();

        private static void Check(bool ok)
        {
            if (!ok) throw new Exception("Unexpected match state");
        }

        private sealed class Fixture
        {
            public readonly Queue<string> Channel = new Queue<string>();
            public readonly List<int> Reports = new List<int>();
            public readonly MatchSession Session;
            public int Orders, Repairs, Production = 600;
            public int Through, ThroughTurn = 3;
            public int DropReport, Locked, Revision = 3;
            public string Build = "probe";
            public uint Seed = 4000000000;
            public object RepairReply;
            public int Moves;
            public int HitPoints;
            public bool ChangeAfterReport, RefuseDraw, Barrier;
            public MatchSession.Order[] History = new MatchSession.Order[0];
            public MatchSession.Order Release;

            public Fixture()
            {
                Session = new MatchSession(0, "room", 0, Game, Request, Channel.Dequeue);
            }

            public static MatchSession.Order Complete()
            {
                return new MatchSession.Order { room = "room", sequence = 1, turn = 3, command = "duel complete 1" };
            }

            private string Game(string command)
            {
                if (command == "state") return Json.Serialize(new { net = true, build = "probe", turn = 3 });
                if (command == "duel view 0")
                    return Json.Serialize(new { seat = 0, seed = Seed, production = Production, moves = Moves,
                        player = new { turn = Session.Turn, draft = new { round = 1, locked = Locked, revision = Revision } } });
                if (command == "duel state")
                    return Json.Serialize(new { turn = 4, active = new[] { true, true } });
                if (command == "duel archer repair 3 0 24578 6 6 2 1" ||
                    command == "duel opponent repair 3 1 24578 6 6 2 1")
                {
                    if (HitPoints != 2) return "false";
                    HitPoints = 1;
                    Repairs++;
                    return "true";
                }
                if (command == "unit repair 3 0 16385 7 7 1 0")
                {
                    if (Moves != 1) return "false";
                    Moves = 0;
                    Repairs++;
                    return "true";
                }
                if (command == "rng repair 3 4000000000 3100000000")
                {
                    Check(Seed == 4000000000);
                    Repairs++;
                    if (RefuseDraw) return "false";
                    Seed = 3100000000;
                    return "true";
                }
                if (command == "duel prepare manual" || command.StartsWith("duel produce ", StringComparison.Ordinal) ||
                    command.StartsWith("duel found ", StringComparison.Ordinal) ||
                    command.StartsWith("duel research ", StringComparison.Ordinal) ||
                    command == "duel cancel" || command.StartsWith("duel steps", StringComparison.Ordinal) ||
                    command.StartsWith("duel resume ", StringComparison.Ordinal) ||
                    command.StartsWith("duel skip ", StringComparison.Ordinal) ||
                    command.StartsWith("duel encounter ", StringComparison.Ordinal) ||
                    command.StartsWith("duel race ", StringComparison.Ordinal) ||
                    command == "duel complete 1" || command == "duel complete 0" || command == "duel draft 0 pick 1 2 3" ||
                    command == "duel draft 0 reroll 1 2 3" || command == "duel draft 1 pick 1 1 3")
                {
                    if (command == "duel complete 0") Check(Production == 500);
                    if (command == "duel draft 0 pick 1 2 3") Locked = 104;
                    if (command == "duel draft 0 reroll 1 2 3") Revision++;
                    Orders++;
                    return Json.Serialize(new { turn = 3, active = new[] { true, true } });
                }
                if (command != "city repair 3 0 8192 83 -1 600 500") throw new Exception("Unexpected command " + command);
                Check(Production == 600);
                Repairs++;
                Production = 500;
                return "{}";
            }

            private string Request(object value)
            {
                var request = Json.Deserialize<Dictionary<string, object>>(Json.Serialize(value));
                var sequence = (int)request["sequence"];
                if ((string)request["op"] == "catchup")
                {
                    Check((string)request["build"] == "probe" && (string)request["room"] == "room");
                    return Json.Serialize(new { room = "room", build = Build, sequence = Through, turn = ThroughTurn, orders = History, barrier = Barrier });
                }
                Check((string)request["op"] == "report");
                Check((int)((Dictionary<string, object>)request["observed"])["moves"] == Moves);
                Reports.Add(sequence);
                if (Reports.Count == DropReport) throw new EndOfStreamException();
                if (sequence != Through) Channel.Enqueue(Json.Serialize(new { stale = true }));
                else if (RepairReply != null && Repairs == 0)
                {
                    Channel.Enqueue(Json.Serialize(RepairReply));
                    if (ChangeAfterReport) Production++;
                }
                else if (Production == 500)
                {
                    Channel.Enqueue(Json.Serialize(new { matched = true }));
                    if (Release != null && (bool)request["barrier"]) Channel.Enqueue(Json.Serialize(Release));
                }
                else Channel.Enqueue(Json.Serialize(new { room = "room", sequence, city = new[] { 3, 0, 8192, 83, -1, 600, 500 } }));
                return Channel.Dequeue();
            }
        }

        private static int Main()
        {
            try { Run(); return 0; }
            catch (Exception e) { Console.Error.WriteLine(e); return 1; }
        }

        private static void CheckChoices()
        {
            using (var reader = new StreamReader(typeof(FixedChoice).Assembly.GetManifestResourceStream("choice_fields.txt")))
            {
                string line;
                while ((line = reader.ReadLine()) != null)
                {
                    string[] row = line.Split(' ');
                    var choice = FixedChoice.ByTag[Int32.Parse(row[0])];
                    int[] click = { 21, 7, 1, Int32.Parse(row[0]), 13, 17, 23, 31, 0 };
                    if (row[1] == "use") click[5] = -1;
                    if (row[1] == "steal") click[5] = 0;
                    var sent = Json.Deserialize<Dictionary<string, object>>(Json.Serialize(choice.Request(7, click)));
                    Check(sent.Count == row.Length && (string)sent["op"] == "duel" &&
                          (string)sent["action"] == row[1] && (int)sent["turn"] == 7);
                    var command = new List<string> { "duel", row[1], "1" };
                    for (int i = 3; i < row.Length; i++) command.Add(sent[row[i]].ToString());
                    int[] replay = FixedChoice.ByName[row[1]].Receipt(21, 7, 1, command.ToArray());
                    for (int i = 0; i < 9; i++) Check(replay[i] == (i <= row.Length ? click[i] : 0));
                    command.Add("0");
                    Check(choice.Receipt(21, 7, 1, command.ToArray()) == null);
                }
            }
            Console.WriteLine("PASS named requests and replay for {0} SDK choices", FixedChoice.ByName.Count);
        }

        // A four-hour session on a PC whose clock runs 50 ppm fast or slow.
        private sealed class DriftingSeat : SeatChannel
        {
            private DriftingSeat() : base((MatchInvitation)null) {}

            internal static void Run()
            {
                foreach (double rate in new[] { 1.00005, 0.99995 })
                using (var seat = new DriftingSeat())
                {
                    var jitter = new Random(1);
                    for (int i = 0; i < 4800; i++)
                    {
                        double start = i * 3000.0;
                        // One 30-second stall delays only the uplink.
                        double up = 25 + jitter.Next(11) + (i >= 2000 && i < 2010 ? 300 : 0);
                        double down = 25 + jitter.Next(11);
                        seat.AdjustClock(start * rate, start + up, (start + up + down) * rate);
                        // Beyond the 25 ms uplink a click would arrive before its own stamp.
                        Check(Math.Abs(seat.offset - start * (1 - rate)) < 20);
                    }
                }
                Console.WriteLine("PASS click times follow the server through four hours of clock drift");
            }
        }

        private static void Run()
        {
            CheckChoices();
            DriftingSeat.Run();
            const string origin = " 7 6 120";
            const string single = "duel steps 4294967290 1 16385 0 7 8 7 8 0 7 7 60";
            const string pair = single + " 0 16385 0 7 7 7 7 60" + origin;
            foreach (var command in new[] { "duel steps 150", single, pair, single + " 0 65542 0 40 42 40 41 -60 40 40 60",
                                            "duel encounter exchange", "duel steps 150 0 24578 19 7 6 6 6 0 6 6 120 1 24578 19 6 6 7 6 0" + origin,
                                            "duel resume 3 1 16385 55 24 2 0", "duel skip 1 16385", "duel skip 0 8192 8 8",
                                            "duel found 1 24576 57 20", "duel research 0 3",
                                            "duel prepare manual", "duel produce 0 8192 train 82", "duel produce 1 8192 construct 28",
                                            "duel cancel", "duel encounter ruin", "duel encounter ranged", "duel race ranged 150",
                                            "duel race ruin 4294967290 1 16385 0 7 7" })
            {
                var batch = new MatchSession.Order { room = "room", sequence = 1, turn = 3, command = command };
                var client = new Fixture { Through = 1, History = new[] { batch } };
                client.Session.Join();
                Check(!client.Session.Apply(batch) && client.Orders == 1);
                Check(client.Session.Turn == 3 && client.Session.Sequence == 1);
            }
            foreach (var command in new[] { "duel steps", "duel steps -1", "duel steps 00",
                                            "duel resume 3 2 1 7 7 2 0", "duel resume 3 0 1 7 7 2 1",
                                            "duel resume 3 0 1 7 7 0", "duel skip 1 -1", "duel skip 2 1", "duel skip 1 8192 8",
                                            "duel steps 150 1 16385 0 7 7 7 7 0", "duel steps 150 2 1 0 7 7 7 7 60" + origin,
                                            "duel steps 150 0 1 0 7 7 7 7 -0" + origin, "duel steps 150 0 1 0 7 7 7 7 00" + origin,
                                            "duel steps 150 0 1 0 -7 7 7 7 60" + origin, "duel steps 150 0 -1 0 7 7 7 7 60" + origin,
                                            "duel steps 150 0 1 0 7 7 -7 7 60" + origin, "duel steps 150 0 1 1 7 7 7 7 60" + origin,
                                            "duel steps 150 0 1 18 7 6 6 6 0" + origin, "duel steps 150 0 1 019 7 6 6 6 0" + origin,
                                            "duel steps 150 0 1 0 7 7 7 7 0 -7 6 60", "duel steps 150 0 1 0 7 7 7 7 0 7 6 0",
                                            "duel found 2 24576 57 20", "duel found 1 24576 57", "duel found 0 24576 40 -1",
                                            "duel produce 2 8192 train 82", "duel produce 0 8192 purchase 82",
                                            "duel produce 0 8192 construct -1", "duel prepare auto",
                                            "duel research 1 -1", "duel research 2 3", "duel research 0 1 2",
                                            "duel cancel 1", "duel encounter city", "duel race ruin -1", "duel race ruin 150 2 16385 0 7 7",
                                            "duel race ranged 150 0 24576 18 7", "duel race ruin 150 1 16385 0 7 7 0",
                                            pair + " 1 2 0 3 4 3 4 5" + origin, pair + "\n", pair })
            {
                var client = new Fixture();
                var batch = new MatchSession.Order { room = "room", sequence = 1, turn = 3,
                    command = command, advance = command == pair };
                try { client.Session.Apply(batch); throw new Exception("Malformed movement batch accepted"); }
                catch (InvalidDataException) { Check(client.Orders == 0 && client.Session.Sequence == 0); }
            }
            Console.WriteLine("PASS encounter, step and route replay, empty decisions and malformed order refusal");

            var cities = new Fixture().Session;
            cities.Produce(8192, "construct", 122);
            object second = cities.Produce(16385, "construct", 122);
            Check(cities.Apply(new MatchSession.Order { room = "room", sequence = 1, turn = 3,
                command = "duel produce 1 16385 construct 122" }));
            Check(cities.PendingProduction.Count == 2);
            Check(!cities.Apply(new MatchSession.Order { room = "room", sequence = 1, turn = 3,
                rejected = true, rejected_city = 8192 }));
            Check(cities.PendingProduction.Count == 1 && cities.PendingProduction[16385] == second);
            Check(cities.Apply(new MatchSession.Order { room = "room", sequence = 2, turn = 3,
                command = "duel produce 0 16385 construct 122" }));
            Check(cities.PendingProduction.Count == 0);
            Console.WriteLine("PASS production receipts and rejections affect only the selected owner's city");

            var draw = new uint[] { 3, 4000000000, 3100000000 };
            var correction = new { room = "room", sequence = 0, random = draw };
            var rng = new Fixture { Production = 500, RepairReply = correction };
            Check(rng.Session.Reconcile(delegate { throw new Exception("Unexpected reconnect"); }));
            Check(rng.Seed == 3100000000 && rng.Repairs == 1 && rng.Orders == 0);
            Check(String.Join(",", rng.Reports) == "0,0" && rng.Channel.Count == 0);
            foreach (var blocked in new[] {
                new Fixture { RepairReply = new { room = "other", sequence = 0, random = draw } },
                new Fixture { RepairReply = new { room = "room", sequence = 1, random = draw } },
                new Fixture { RepairReply = new { room = "room", sequence = 0, random = new uint[] { 4, 4000000000, 3100000000 } } },
                new Fixture { RepairReply = correction, Seed = 4000000001 },
                new Fixture { RepairReply = correction, ChangeAfterReport = true },
                new Fixture { RepairReply = correction, RefuseDraw = true } })
            {
                uint seed = blocked.Seed;
                try
                {
                    blocked.Session.Reconcile(delegate { throw new Exception("Unexpected reconnect"); });
                    throw new Exception("Unrelated random correction accepted");
                }
                catch (InvalidDataException)
                {
                    Check(blocked.Seed == seed && blocked.Repairs == (blocked.RefuseDraw ? 1 : 0));
                }
            }
            Console.WriteLine("PASS single discarded draw, unsigned seeds and stale correction refusal");

            var moves = new[] { 3, 0, 16385, 7, 7, 1, 0 };
            var hp = new[] { 3, 0, 24578, 6, 6, 2, 1 };
            var archer = new Fixture { Production = 500, HitPoints = 2,
                RepairReply = new { room = "room", sequence = 0, hp } };
            Check(archer.Session.Reconcile(delegate { throw new Exception("Unexpected reconnect"); }));
            Check(archer.HitPoints == 1 && archer.Repairs == 1 && archer.Reports.Count == 2);
            var opponent = new[] { 3, 1, 24578, 6, 6, 2, 1 };
            var observer = new Fixture { Production = 500, HitPoints = 2,
                RepairReply = new { room = "room", sequence = 0, opponent } };
            Check(observer.Session.Reconcile(delegate { throw new Exception("Unexpected reconnect"); }));
            Check(observer.HitPoints == 1 && observer.Repairs == 1 && observer.Reports.Count == 2);
            var unit = new { room = "room", sequence = 0, moves };
            var motion = new Fixture { Production = 500, RepairReply = unit, Moves = 1 };
            Check(motion.Session.Reconcile(delegate { throw new Exception("Unexpected reconnect"); }));
            Check(motion.Moves == 0 && motion.Repairs == 1 && String.Join(",", motion.Reports) == "0,0");
            foreach (var blocked in new[] {
                new Fixture { RepairReply = unit, Moves = 2 },
                new Fixture { HitPoints = 1, RepairReply = new { room = "room", sequence = 0, hp } },
                new Fixture { HitPoints = 2, Moves = 1, RepairReply = new { room = "room", sequence = 0, hp, moves } },
                new Fixture { HitPoints = 2, RepairReply = new { room = "room", sequence = 0, opponent = hp } },
                new Fixture { HitPoints = 2, RepairReply = new { room = "room", sequence = 0, hp = opponent } },
                new Fixture { HitPoints = 2, RepairReply = new { room = "room", sequence = 0, hp, opponent } },
                new Fixture { HitPoints = 2, Moves = 1, RepairReply = new { room = "room", sequence = 0, moves, opponent } },
                new Fixture { Moves = 1, RepairReply = new { room = "room", sequence = 0, moves, random = draw } },
                new Fixture { Moves = 1, RepairReply = new { room = "room", sequence = 0, moves, city = new[] { 3, 0, 8192, 83, -1, 600, 500 } } },
                new Fixture { RepairReply = new { room = "room", sequence = 0, moves = new[] { 3, 1, 16385, 7, 7, 1, 0 } } },
                new Fixture { RepairReply = new { room = "room", sequence = 0, moves = new[] { 2, 0, 16385, 7, 7, 1, 0 } } } })
            {
                int before = blocked.Moves;
                try
                {
                    blocked.Session.Reconcile(delegate { throw new Exception("Unexpected reconnect"); });
                    throw new Exception("Unrelated movement correction accepted");
                }
                catch (InvalidDataException) { Check(blocked.Moves == before && blocked.Repairs == 0); }
            }
            Console.WriteLine("PASS movement and archer HP repairs and refusal of stale, foreign or mixed corrections");

            var f = new Fixture { Through = 1 };
            f.Channel.Enqueue(Json.Serialize(Fixture.Complete()));
            f.Channel.Enqueue(Json.Serialize(Fixture.Complete()));
            Check(f.Session.Reconcile(delegate { throw new Exception("Unexpected reconnect"); }));
            Check(f.Orders == 1 && f.Repairs == 1 && f.Production == 500 && f.Session.Sequence == 1);
            Check(String.Join(",", f.Reports) == "0,1,1" && f.Channel.Count == 0);
            Console.WriteLine("PASS order and duplicate ahead of state comparison");

            var gate = new Fixture { Through = 1, Release = new MatchSession.Order {
                room = "room", sequence = 2, turn = 3, command = "duel complete 0", advance = true } };
            Check(gate.Session.Apply(Fixture.Complete()));
            string held = Json.Serialize(new { held = true, sequence = 1, turn = 3 });
            gate.Channel.Enqueue(held);
            gate.Channel.Enqueue(held);
            Check(gate.Session.Reconcile(delegate { throw new Exception("Unexpected reconnect"); }));
            Check(gate.Orders == 1 && gate.Repairs == 1 && gate.Session.Turn == 3 && gate.Session.Sequence == 1);
            var advance = Json.Deserialize<MatchSession.Order>(gate.Channel.Dequeue());
            Check(gate.Session.Apply(advance) && !gate.Session.Apply(advance));
            Check(gate.Orders == 2 && gate.Session.Turn == 4 && gate.Session.Sequence == 2 && gate.Channel.Count == 0);
            Console.WriteLine("PASS repeated holds, repair and one turn advance");

            // A report sent before receiving a hold cannot release the turn.
            var late = new Fixture { Through = 1, Production = 500, Release = advance };
            Check(late.Session.Apply(Fixture.Complete()));
            late.Channel.Enqueue(held);
            Check(!late.Session.Reconcile(delegate { throw new Exception("Unexpected reconnect"); }));
            Check(late.Reports.Count == 2 && !late.Session.NeedsTurnCheck);
            Check(late.Session.Apply(Json.Deserialize<MatchSession.Order>(late.Channel.Dequeue())));
            Check(late.Channel.Count == 0 && late.Session.Turn == 4);
            var waiting = new Fixture { Through = 1, Barrier = true, History = new[] { Fixture.Complete() } };
            waiting.Session.Join();
            Check(waiting.Session.NeedsTurnCheck);
            Check(waiting.Session.Reconcile(delegate { throw new Exception("Unexpected reconnect"); }));
            Check(!waiting.Session.NeedsTurnCheck && waiting.Repairs == 1);
            Console.WriteLine("PASS fresh barrier reports after a crossed receipt or reconnect");

            // Both completions were committed. The reconnecting seat missed the second one
            // and retried it after replaying the turn boundary.
            var resumed = new Fixture { Production = 500, Through = 2, ThroughTurn = 4,
                History = new[] { advance } };
            Check(resumed.Session.Apply(Fixture.Complete()));
            resumed.Session.Join();
            var stale = new MatchSession.Order { room = "room", stale = true, sequence = 2, turn = 4 };
            Check(!resumed.Session.Apply(stale));
            resumed.Channel.Enqueue(Json.Serialize(stale));
            Check(!resumed.Session.Reconcile(delegate { throw new Exception("Unexpected reconnect"); }));
            Check(resumed.Orders == 2 && resumed.Session.Turn == 4 && resumed.Session.Sequence == 2);
            Check(resumed.Repairs == 0 && resumed.Channel.Count == 0);

            // A report can also race the turn advance itself. Its own stale reply must
            // still be consumed after the broadcast and the duplicate order receipt.
            var crossed = new Fixture { Production = 500, Through = 2 };
            Check(crossed.Session.Apply(Fixture.Complete()));
            crossed.Channel.Enqueue(Json.Serialize(advance));
            crossed.Channel.Enqueue(Json.Serialize(stale));
            Check(!crossed.Session.Reconcile(delegate { throw new Exception("Unexpected reconnect"); }));
            Check(String.Join(",", crossed.Reports) == "1,2" && crossed.Channel.Count == 0);
            Check(crossed.Orders == 2 && crossed.Repairs == 0 && crossed.Session.Turn == 4);
            stale.room = "other";
            try { crossed.Session.Apply(stale); throw new Exception("Foreign receipt accepted"); }
            catch (InvalidDataException) { Check(crossed.Orders == 2); }
            Console.WriteLine("PASS duplicate completion after replay and during a state report");

            foreach (int drop in new[] { 1, 2 })
            {
                var d = new Fixture { DropReport = drop };
                int reconnects = 0;
                Check(d.Session.Reconcile(delegate {
                    reconnects++;
                    d.Through = 1;
                    d.History = new[] { Fixture.Complete() };
                    d.Session.Join();
                }));
                Check(reconnects == 1 && d.Orders == 1 && d.Repairs == 1 && d.Production == 500);
                Check(d.Session.Sequence == 1 && d.Channel.Count == 0);
            }
            Console.WriteLine("PASS channel lost before or after the correction");

            foreach (bool reroll in new[] { false, true })
            foreach (bool accepted in new[] { false, true })
            {
                var p = new Fixture { Through = 1 };
                string action = reroll ? "reroll" : "pick";
                string pick = Json.Serialize(p.Session.Pick(2, reroll));
                var submitted = Json.Deserialize<Dictionary<string, object>>(pick);
                Check((string)submitted["op"] == "duel" && (string)submitted["action"] == action &&
                      (int)submitted["slot"] == 2 && (int)submitted["revision"] == 3);
                var decision = new MatchSession.Order { room = "room", sequence = 1, turn = 3,
                    command = accepted ? "duel draft 0 " + action + " 1 2 3" : "duel draft 1 pick 1 1 3" };
                p.History = new[] { decision };
                p.Session.Join();
                Check(p.Orders == 1 && !p.Session.Apply(decision));
                if (accepted)
                    Check(p.Session.PendingPick() == null && p.Locked == (reroll ? 0 : 104) &&
                          p.Revision == (reroll ? 4 : 3));
                else
                {
                    Check(Json.Serialize(p.Session.PendingPick()) == pick && p.Locked == 0);
                    p.Revision++;
                    Check(p.Session.PendingPick() == null);
                }
            }
            Console.WriteLine("PASS replayed and pending picks and rerolls");

            var mismatch = new Fixture { Build = "different", Through = 1, History = new[] { Fixture.Complete() } };
            try { mismatch.Session.Join(); throw new Exception("Build mismatch accepted"); }
            catch (InvalidDataException) { Check(mismatch.Orders == 0); }
            var gap = Fixture.Complete();
            gap.sequence = 2;
            try { mismatch.Session.Apply(gap); throw new Exception("Sequence gap accepted"); }
            catch (InvalidDataException) { Check(mismatch.Orders == 0); }
            Console.WriteLine("PASS incompatible history and out-of-order delivery");
        }
    }
}
