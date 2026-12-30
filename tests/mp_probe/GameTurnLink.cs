// Copyright (c) 2026 Alan Wang
// Private network helper. State reads and corrections execute on the Civ V game thread.
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Threading.Tasks;

namespace ChmLauncher
{
    internal sealed partial class GameLink
    {
        private enum Check { None, Opening, Closing, Playing, Pick, Final, Defeat, Watch }
        private MatchSession.Result outcome;
        private bool defeated;
        private Check check;
        private bool advancing, ended, opened, reporting, restoringEnd, finalVerified;
        private int unresolved;
        private bool waitForPulse;
        private int[] ending, openingPacket, framePacket;
        private int reopened;  // How often this player took back End Turn this turn
        private IPEndPoint endPoint;
        private int nonce, repairsLeft;
        private double retryAt;
        private string correction, sampleText, acceptedText;
        private int acceptedSequence = -1;
        private int viewed, refusals; // A watching copy's next player to read and unapplied deliveries
        private const int ViewPart = -130;
        private byte[] viewParts;
        private int viewHere;

        private sealed class GameFrame
        {
            public int nonce { get; set; }
            public Dictionary<string, object> view { get; set; }
        }

        private sealed class Window
        {
            public double opens { get; set; }
            public int turn { get; set; }
            public int sequence { get; set; }
        }

        private static void Packet(UdpClient socket, IPEndPoint peer, int[] words)
        {
            var bytes = new byte[words.Length * sizeof(int)];
            Buffer.BlockCopy(words, 0, bytes, 0, bytes.Length);
            socket.Send(bytes, bytes.Length, peer);
        }

        private bool IsCompletion(MatchSession.Order decision)
        {
            const string complete = "duel complete ";
            int player;
            // A refusal has no command.
            return decision.command == "duel advance" || decision.command != null &&
                   (decision.command.StartsWith(complete, StringComparison.Ordinal) &&
                    IsSeat(decision.command.Substring(complete.Length), out player));
        }

        private void ResumeTurn(MatchSession.Welcome match)
        {
            // A held completion is durable but the two state comparisons
            // must be repeated after an authority restart.
            if (outcome != null)
            {
                if (check == Check.Final) BeginCheck(Check.Final);
                return;
            }
            if (journalTurn != turn || advancing) return;
            if (watching) BeginCheck(Check.Watch);
            else if (check == Check.Pick)
            {
                framePacket = null;
                reporting = false;
            }
            else if (match.barrier) BeginCheck(Check.Closing);
            else if (!opened && !ended && openingPacket == null) BeginCheck(Check.Opening);
            if (ending != null && !ended && !match.held &&
                !decisions.Any(d => d.command == "duel complete " + seat))
            {
                // A later click already took back an End Turn that never arrived.
                if (held != null) RefuseEnd();
                else SendEnd();
            }
        }

        // Leaves the packet in the socket, so ReadTurns can take it ahead of a later click.
        private Task WaitForTurn()
        {
            return Task.Factory.StartNew(delegate { turns.Client.Poll(-1, SelectMode.SelectRead); },
                                         TaskCreationOptions.LongRunning);
        }

        private void ReadTurns()
        {
            while (turns.Client.Poll(0, SelectMode.SelectRead))
            {
                IPEndPoint from = null;
                byte[] data = turns.Receive(ref from);
                EndTurn(new UdpReceiveResult(data, from));
            }
        }

        private void EndTurn(UdpReceiveResult message)
        {
            if (outcome != null || !assigned || (!opened && !restoringEnd) || advancing || ending != null || message.Buffer.Length != 16 ||
                (endPoint != null && !endPoint.Equals(message.RemoteEndPoint))) return;
            int[] request = new int[4];
            Buffer.BlockCopy(message.Buffer, 0, request, 0, 16);
            if (request[0] != turn + 1 + (reopened << 16) || request[1] != turn || request[2] != seat ||
                (request[3] != 13 && request[3] != 15)) return;
            CancelSample();
            ending = request;
            endPoint = message.RemoteEndPoint;
            // A fresh process reports its restored control once to supply the
            // return address. The server already has this player's request.
            if (restoringEnd)
            {
                restoringEnd = false;
                return;
            }
            SendEnd();
        }

        // Shift+Enter (15) ends the turn with units still waiting for an order.
        private void SendEnd()
        {
            Send(new { op = "duel", turn, action = "complete", force = ending[3] == 15 });
        }

        private void ConfirmEnd(MatchSession.Order order)
        {
            if (order.command == "duel complete " + seat)
            {
                ended = true;
                Packet(turns, endPoint, ending);
            }
            if (!order.advance) return;
            if (!ended && !watching) throw new InvalidDataException("The game has no confirmed local End Turn.");
            // The grant is valid only after every player's decision has been
            // applied locally. Wait for a new-turn game frame before opening.
            advancing = true;
            GrantTurn();
        }

        // The game can send a new End Turn with the next number. Replies to
        // the old one no longer match.
        private void TakeBack()
        {
            ++reopened;
            ending = null;
            ended = restoringEnd = false;
        }

        private void RefuseEnd()
        {
            Packet(turns, endPoint, ending.Concat(new[] { 0 }).ToArray());
            ending = null;
            Console.WriteLine(json.Serialize(new { refused = "complete", turn, settled }));
        }

        private void GrantTurn()
        {
            if (watching) Packet(game, endpoint, new[] { settled + 1, turn, seat, -115, 0, 0, 0, 0, 0 });
            else Packet(turns, endPoint, ending.Concat(new[] { 1 }).ToArray());
        }

        private void NextTurn()
        {
            ++turn;
            ending = null;
            reopened = 0;
            ended = opened = advancing = false;
            BeginCheck(defeated ? Check.Defeat : outcome != null ? Check.Final : watching ? Check.Watch : Check.Opening);
        }

        // Sample without holding the next click. New orders invalidate the
        // sample, and a reply from an earlier check has its original nonce.
        private void SampleGame()
        {
            if (assigned && opened && !ended && !advancing && ending == null && held == null &&
                check == Check.None && decisions.Count == 0)
                BeginCheck(Check.Playing);
        }

        private void CancelSample()
        {
            if (check == Check.Playing || check == Check.Watch) BeginCheck(Check.None);
        }

        private void BeginCheck(Check reason)
        {
            check = reason;
            unresolved = 0;
            waitForPulse = false;
            framePacket = null;
            reporting = false;
            correction = null;
            viewed = 0;
        }

        // Only one read or correction can be outstanding. An idle player's
        // frame pump responds without a new click or a scripted game query.
        private int CheckFrame()
        {
            if (restoringEnd || advancing || decisions.Count != 0 || reporting || waitForPulse || check == Check.None) return -1;
            if (openingPacket == null && framePacket == null)
            {
                framePacket = new[] { ++nonce, turn, seat, -6, viewed, 0, 0, 0, 0 };
                retryAt = 0;
            }
            if (Now() >= retryAt)
            {
                // Another seat can act between the opening and a lost acknowledgement.
                // Keep the agreed deadline while addressing the game's current sequence.
                if (openingPacket != null) openingPacket[0] = settled + 1;
                Packet(game, endpoint, openingPacket ?? framePacket);
                retryAt = Now() + 500;
            }
            return Math.Max(1, (int)Math.Ceiling(retryAt - Now()));
        }

        // The game splits a view that is too long for one packet.
        private byte[] WholeView(byte[] bytes)
        {
            if (bytes.Length <= 36 || BitConverter.ToInt32(bytes, 12) != ViewPart) return bytes;
            int at = BitConverter.ToInt32(bytes, 16), all = BitConverter.ToInt32(bytes, 20), size = bytes.Length - 36;
            if (at == 0 && all > 0 && all <= 1 << 24)
            {
                viewParts = new byte[all];
                viewHere = 0;
            }
            // Parts arrive in order. After a loss the view is asked for again.
            if (viewParts == null || BitConverter.ToInt32(bytes, 0) != nonce || all != viewParts.Length ||
                at != viewHere || size > all - at) return new byte[0];
            Buffer.BlockCopy(bytes, 36, viewParts, at, size);
            viewHere += size;
            return viewHere == all ? viewParts : new byte[0];
        }

        private void Frame(byte[] bytes)
        {
            bytes = WholeView(bytes);
            if (framePacket == null || bytes.Length == 0 || bytes[0] != '{') return;
            GameFrame frame = json.Deserialize<GameFrame>(Encoding.UTF8.GetString(bytes));
            if (frame.nonce != nonce || frame.view == null) return;
            var state = json.ConvertToType<MatchSession.View>(frame.view);
            if (state.seat != (watching ? viewed : seat) || state.player.turn != turn || !state.player.net || state.player.build != build)
                throw new InvalidDataException("Unexpected local game frame.");
            if (watching)
            {
                // The server compares each player's view and answers only if this
                // copy has gone wrong. Nothing here is corrected.
                framePacket = null;
                Send(new { op = "report", sequence = settled, observed = frame.view });
                if (++viewed < seats) return;
                Console.WriteLine(json.Serialize(new { watched = turn, settled }));
                if (check == Check.Final)
                {
                    finalVerified = true;
                    Console.WriteLine(json.Serialize(new { finished = outcome, settled }));
                }
                BeginCheck(Check.None);
                return;
            }
            if (check == Check.Defeat)
            {
                // The authority and this SDK must agree on the loss. Leave
                // the native defeat screen open without holding the others.
                framePacket = null;
                if (frame.view.ContainsKey("eliminated"))
                {
                    finalVerified = true;
                    Console.WriteLine(json.Serialize(new { eliminated = seat, settled }));
                }
                return;
            }
            if (framePacket[3] != -6)
            {
                // A correction and its initial read share a nonce. Only a
                // subsequent read can prove the game applied the correction.
                framePacket = null;
                return;
            }
#if !CHM_PLAYER
            if (check == Check.Pick && InjectPickDrift(frame, state)) return;
#endif
            framePacket = null;
            if (check == Check.Playing)
            {
                sampleText = json.Serialize(frame.view);
                if (correction == null && settled == acceptedSequence && sampleText == acceptedText)
                {
                    CancelSample();
                    return;
                }
            }
            reporting = true;
            Send(new { op = "report", sequence = settled, observed = frame.view, barrier = check == Check.Closing,
                       sample = check == Check.Playing ? nonce : 0 });
        }

        private void Repair(MatchSession.Comparison result)
        {
            if (result.room != room || result.sequence != settled || result.remaining < 0 ||
                (correction != null && result.remaining != repairsLeft - 1))
                throw new InvalidDataException("No current correction for this game frame.");
            repairsLeft = result.remaining;
            string previous = correction;
            int[] target;
            int kind;
            if ((target = result.moves) != null) { kind = -7; correction = "moves"; }
            else if ((target = result.city) != null) { kind = -8; correction = "city"; }
            else if ((target = result.hp) != null) { kind = -9; correction = "hp"; }
            else if ((target = result.opponent) != null) { kind = -10; correction = "opponent"; }
            else if ((target = result.treasury) != null) { kind = -23; correction = "treasury"; }
            else if ((target = result.food) != null) { kind = -36; correction = "food"; }
            else if ((target = result.cityHp) != null) { kind = -37; correction = "cityHp"; }
            else if ((target = result.research) != null) { kind = -40; correction = "research"; }
            else if ((target = result.culture) != null) { kind = -48; correction = "culture"; }
            else if ((target = result.faith) != null) { kind = -49; correction = "faith"; }
            else if ((target = result.experience) != null) { kind = -54; correction = "experience"; }
            else { kind = -11; correction = "random"; }
            if (target == null)
            {
                uint[] rng = result.random;
                if (rng == null || rng.Length != 3 || rng[0] != turn)
                    throw new InvalidDataException("Invalid random state correction.");
                framePacket = new[] { nonce, turn, seat, kind, 0, 0, 0, unchecked((int)rng[1]), unchecked((int)rng[2]) };
            }
            else
            {
                if (target.Length != 7 || target[0] != turn)
                    throw new InvalidDataException("Invalid game frame correction.");
                bool allowed = kind == -37 ? target[1] >= 0 && target[1] < 63 :
                               MatchSession.CorrectionOwner(seat, target[1], kind == -10);
                if (!allowed) throw new InvalidDataException("Wrong owner for the correction.");
                framePacket = new[] { nonce, turn, target[1], kind, target[2], target[3], target[4], target[5], target[6] };
            }
            if (previous != null) correction = previous + "," + correction;
            reporting = false;
            retryAt = 0;
        }

        private void Notice(MatchSession.Order order, string line)
        {
            if (watching) return;
            if (order.sample != 0)
            {
                if (check != Check.Playing || !reporting || order.sample != nonce) return;
                var sample = json.Deserialize<MatchSession.Comparison>(line);
                if (sample.matched)
                {
                    acceptedText = sampleText;
                    acceptedSequence = settled;
                    if (correction != null)
                        Console.WriteLine(json.Serialize(new { verified = turn, settled, closing = false,
                                                               during = true, correction }));
                }
                else if (!order.stale && !sample.unhandled &&
                         (correction == null || sample.remaining == repairsLeft - 1))
                {
                    Repair(sample);
                    return;
                }
                else if (!order.stale)
                {
                    // Do not guess at an unexplained difference. A fresh
                    // sample and the mandatory turn-end comparison remain due.
                    Console.Error.WriteLine("Unresolved game state at decision " + settled);
                }
                CancelSample();
                return;
            }
            if (order.held && assigned && order.turn == turn && order.sequence == received)
            {
                BeginCheck(Check.Closing);
                return;
            }
            if (order.ending)
            {
                if (ending != null && !ended) RefuseEnd();
                return;
            }
            // Only the refusal of an order names the room. A state check can still be open.
            if (order.rejected || order.stale && order.room != null)
            {
                // The end of the turn overtook this answer and has already dropped the click.
                if (held == null || journalTurn != turn || !order.rejected && IsMove(held)) return;
                if (order.room != room || order.turn != turn || order.sequence != received)
                    throw new InvalidDataException("Wrong match or decision for this refusal.");
                order.rejected = true;
                decisions.Enqueue(order);
                if (decisions.Count == 1) Schedule();
                return;
            }
            Window clock = json.Deserialize<Window>(line);
            if (clock.opens > 0 && ended && !opened)
            {
                // This player finished the turn in an earlier copy of the game.
                // It is still open, in case they go on with it.
                OpenTurn(clock);
                if (check == Check.None) check = Check.Opening;
                return;
            }
            if (!reporting || check == Check.None)
                throw new InvalidDataException("Unexpected reply from the dedicated match.");
            if (order.stale && order.room == null && check == Check.Pick)
            {
                // Re-read after an intervening decision, without injecting again.
                reporting = false;
                return;
            }
            if (order.stale && order.room == null && check == Check.Opening)
            {
                // Another seat made a move while the replacement game was
                // loading. Compare again after its journal entries settle.
                BeginCheck(Check.Opening);
                return;
            }
            if (clock.opens > 0)
            {
                // An order sent just before this reply can still be waiting for
                // the game thread. CheckFrame holds the opening until it settles.
                if (check != Check.Opening) throw new InvalidDataException("The opening is stale.");
                OpenTurn(clock);
                reporting = false;
                return;
            }
            var result = json.Deserialize<MatchSession.Comparison>(line);
#if !CHM_PLAYER
            if (check == Check.Pick)
            {
                VerifyPickReply(result);
                if (result.matched) return;
            }
#endif
            if (!result.matched)
            {
                if (assigned && check != Check.Pick && (result.unhandled ||
                    (correction != null && result.room == room && result.sequence == settled &&
                     result.remaining != repairsLeft - 1)))
                {
                    // A turn boundary can catch a game object between SDK
                    // updates. Re-read on the next frame, then on each presence
                    // pulse. Keep the barrier closed and discard the old grant.
                    reporting = false;
                    correction = null;
                    waitForPulse = ++unresolved >= 2;
                    if (unresolved == 6 && check != Check.Final) Rescue(check == Check.Closing ? "closing" : "opening");
#if CHM_PLAYER
                    if (unresolved == 2)
                        Console.WriteLine(json.Serialize(new { rechecking = turn, settled, closing = check == Check.Closing }));
#endif
                    return;
                }
                Repair(result);
                return;
            }
            unresolved = 0;
            if (check == Check.Final)
            {
                // Every seat independently compares the final in-game view.
                // A defeated player never has to acknowledge End Turn.
                CloseChannel();
                finalVerified = true;
                Console.WriteLine(json.Serialize(new { finished = outcome, settled }));
                BeginCheck(Check.None);
                return;
            }
            Console.WriteLine(json.Serialize(new { verified = turn, settled, closing = check == Check.Closing, correction }));
            if (check == Check.Opening)
                Send(new { op = "ready", sequence = settled, turn });
            else
            {
                check = Check.None;
                reporting = false;
            }
        }

        private void OpenTurn(Window clock)
        {
            if (clock.turn != turn || clock.sequence != received)
                throw new InvalidDataException("The opening is stale.");
            long local = (long)Math.Ceiling(clock.opens - offset);
            openingPacket = new[] { settled + 1, turn, seat, -12, unchecked((int)local), (int)(local >> 32), 0, 0, 0 };
            retryAt = 0;
        }

        private void Opened(int[] words)
        {
            if (openingPacket == null || !openingPacket.SequenceEqual(words)) return;
            long deadline = ((long)words[5] << 32) | (uint)words[4];
            openingPacket = null;
            if (check == Check.Opening) check = Check.None;
            opened = true;
            Console.WriteLine(json.Serialize(new { opened = turn, settled, deadline, server = deadline + offset }));
        }
    }
}
