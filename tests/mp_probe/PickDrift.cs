// Copyright (c) 2026 Alan Wang
// Private assigned game only. Inject once through the same narrow SDK gate
// used by the server, then require the ordinary report and repair exchange.
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;

namespace ChmLauncher
{
    internal sealed partial class GameLink
    {
        private sealed class PickUnit
        {
            public int owner { get; set; }
            public int id { get; set; }
            public string type { get; set; }
            public int x { get; set; }
            public int y { get; set; }
            public int moves { get; set; }
            public int maxMoves { get; set; }
        }

        private sealed class PickPlayer
        {
            public PickUnit[] units { get; set; }
        }

        private sealed class PickDrift
        {
            internal readonly Queue<string> receipts = new Queue<string>();
            internal PickUnit before;
            internal int? observed, restored;
        }

        private PickDrift drift;

        private void Receipt(MatchSession.Order decision, double at)
        {
            if (assigned && opened && drift == null && check == Check.None && !decision.rejected &&
                decision.command.StartsWith("duel draft " + seat + " pick ", StringComparison.Ordinal) &&
                Environment.GetEnvironmentVariable("CHM_TEST_PICK_DRIFT") == seat.ToString())
            {
                drift = new PickDrift();
                BeginCheck(Check.Pick);
            }
            string line = decision.rejected ? json.Serialize(new { refused = "choice", turn, settled })
                                            : json.Serialize(new { settled, decision.command, at });
            if (check == Check.Pick) drift.receipts.Enqueue(line);
            else Console.WriteLine(line);
        }

        private bool InjectPickDrift(GameFrame frame, MatchSession.View state)
        {
            var units = json.ConvertToType<PickPlayer>(frame.view["player"]).units;
            if (drift.before == null)
            {
                var u = units.FirstOrDefault(v => v.owner == seat && v.type == "UNIT_WARRIOR" &&
                                                  v.moves == v.maxMoves && v.moves > 1);
                if (state.player.draft == null || state.player.draft.locked == 0 || u == null)
                    throw new InvalidDataException("The pick probe needs a locked card and an unmoved warrior.");
                drift.before = u;
                framePacket = new[] { nonce, turn, seat, -7, u.id, u.x, u.y, u.moves, u.moves - 1 };
                retryAt = 0;
                return true;
            }
            PickUnit b = drift.before;
            var current = units.Single(u => u.owner == seat && u.id == b.id &&
                                            u.type == b.type && u.x == b.x && u.y == b.y);
            if (correction == null)
            {
                if (current.moves != b.moves - 1) throw new InvalidDataException("The movement fault was not observed.");
                drift.observed = current.moves;
            }
            else
            {
                if (current.moves != b.moves) throw new InvalidDataException("The warrior was not corrected.");
                drift.restored = current.moves;
            }
            return false;
        }

        private void VerifyPickReply(MatchSession.Comparison result)
        {
            var b = drift.before;
            if (!result.matched)
            {
                if (result.moves == null || !result.moves.SequenceEqual(
                        new[] { turn, seat, b.id, b.x, b.y, drift.observed.Value, b.moves }))
                    throw new InvalidDataException("Expected a correction for the affected warrior.");
                return;
            }
            if (correction != "moves" || drift.restored != b.moves)
                throw new InvalidDataException("The pick probe did not receive a verified movement repair.");
            Console.WriteLine(json.Serialize(new { verified = turn, settled, closing = false, correction, seat,
                pickDrift = new { unit = b.id, b.x, b.y, before = b.moves, drift.observed, drift.restored } }));
            while (drift.receipts.Count != 0) Console.WriteLine(drift.receipts.Dequeue());
            check = Check.None;
            reporting = false;
            if (held != null) ForwardInput(Now());
        }
    }
}
