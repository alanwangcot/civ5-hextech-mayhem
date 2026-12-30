// Copyright (c) 2026 Alan Wang
// Private first-turn test. Only the local game can originate the completion.
using System;
using System.Diagnostics;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Threading;

namespace ChmLauncher
{
    internal sealed partial class Launcher
    {
        private sealed partial class Probe
        {
            private UdpClient turnRelay;
            private IPEndPoint turnSender;
            private byte[] turnPacket;

            private void OpenTurnRelay(ProcessStartInfo core)
            {
                turnRelay = new UdpClient(new IPEndPoint(IPAddress.Loopback, 0));
                turnRelay.Client.ReceiveTimeout = 5000;
                core.EnvironmentVariables["CHM_PROBE_TURN_PORT"] =
                    ((IPEndPoint)turnRelay.Client.LocalEndPoint).Port.ToString();
                core.EnvironmentVariables["CHM_TEST_LIVE_FRAMES"] = "1";
                core.EnvironmentVariables["CHM_TEST_AUTO_END_TURN"] = seat == 0 ? "ready" : "moved";
            }

            private bool AwaitAutoTurn(MatchSession.Order message)
            {
                // Continue the existing receive loop through both completions.
                if (message.command != "duel prepare")
                    return !message.advance && message.command.StartsWith("duel complete ", StringComparison.Ordinal);
                turnPacket = turnRelay.Receive(ref turnSender);
                pendingTurn = json.Deserialize<TurnStatus>(Step("duel view turngate"));
                int[] held = pendingTurn.held;
                if (turnPacket.Length != 16 || held.Length != 4 || held[0] != session.Turn + 1 ||
                    held[1] != session.Turn || held[2] != seat || held[3] != 13 || pendingTurn.sent != 0)
                    throw new InvalidDataException("Expected a held native MP auto End Turn.");
                for (int i = 0; i < held.Length; ++i)
                    if (BitConverter.ToInt32(turnPacket, 4 * i) != held[i])
                        throw new InvalidDataException("Wrong native turn packet.");
                Submit(Completion());
                return true;
            }

            private void SampleHeldTurn(ProbeCommand input)
            {
                // Only the test injects drift. VerifyTurn handles it unprompted.
                File.WriteAllText("authority.json", Request(new { op = "audit", sequence = session.Sequence }));
                if (seat == 1) File.WriteAllText("drift.json", Step("city fault"));
                input.audit = true;
            }

            private string ApproveTurn()
            {
                turnRelay.Send(turnPacket, turnPacket.Length, turnSender);
                var timer = Stopwatch.StartNew();
                while (timer.ElapsedMilliseconds < 5000)
                {
                    Thread.Sleep(10);
                    // Pure read. Only a game update can consume the decision.
                    string reply = Step("duel view turngate");
                    TurnStatus status = json.Deserialize<TurnStatus>(reply);
                    if (status.sent != pendingTurn.sent) return reply;
                }
                throw new TimeoutException("Native End Turn was not delivered.");
            }
        }
    }
}
