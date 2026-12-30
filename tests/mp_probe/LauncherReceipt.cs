// Copyright (c) 2026 Alan Wang
// Private one-click controller. The process never opens a game or the public launcher UI.
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Net;
using System.Net.Sockets;

namespace ChmLauncher
{
    internal sealed partial class Launcher
    {
        private sealed partial class Probe
        {
            private sealed class SingleView
            {
                public int? turn { get; set; }
                public uint? seed { get; set; }
                public int[] position { get; set; }
                public bool? human1 { get; set; }
                public bool? net { get; set; }

                public void Check(int[] expected)
                {
                    if (turn != 0 || seed != 519282626U || net != false || human1 != false ||
                        position == null || !position.SequenceEqual(expected))
                        throw new InvalidDataException("Expected the prepared turn-zero single-player fixture.");
                }
            }

            private sealed class SingleReceipt
            {
                public int[] order { get; set; }
                public int[] step { get; set; }
                public SingleView view { get; set; }

                public byte[] Packet(int[] held, SingleView start)
                {
                    if (order == null || !order.SequenceEqual(held) || step == null || view == null)
                        throw new InvalidDataException("The single-player receipt does not echo this selection.");
                    int[] words;
                    if (step.Length == 0)
                    {
                        view.Check(start.position);
                        words = new[] { held[0], held[1], -1, 0, 0, 0, 0, 0, 0 };
                    }
                    else
                    {
                        if (step.Length != 8 || !step.Take(5).SequenceEqual(held.Skip(2).Take(5)) ||
                            step[5] != held[5] || step[6] != held[6] || step[7] >= start.position[2])
                            throw new InvalidDataException("The approved step does not match this warrior move.");
                        view.Check(step.Skip(5).ToArray());
                        words = order.Concat(step.Skip(5)).ToArray();
                    }
                    var data = new byte[words.Length * sizeof(int)];
                    Buffer.BlockCopy(words, 0, data, 0, data.Length);
                    return data;
                }
            }

            internal static int RunReceipt(string[] args)
            {
                if ((args.Length != 3 && args.Length != 4) || args[0] != "--sp-controller" ||
                    (args.Length == 4 && args[3] != "--drop-first"))
                    throw new ArgumentException("Usage: CHM-Match-Test.exe --sp-controller HOST UNIT [--drop-first]");
                using (var probe = new Probe(args[1], args[2], 0))
                {
                    probe.Connect();
                    var start = probe.json.Deserialize<SingleView>(
                        probe.Request(new { op = "start", scenario = "sp_roundtrip" }));
                    try { probe.ServeReceipt(start, args.Length == 4); }
                    finally { probe.Request(new { op = "end" }); }
                }
                return 0;
            }

            private int[] ReceiveMove(ref IPEndPoint source, int[] expected, int wait)
            {
                double until = Now() + wait;
                while (gate.Client.Poll(Math.Max(0, (int)((until - Now()) * 1000)), SelectMode.SelectRead))
                {
                    IPEndPoint sender = null;
                    byte[] data = gate.Receive(ref sender);
                    if (Now() > until) break;
                    if (data.Length != 36 || (source != null && !source.Equals(sender))) continue;
                    var order = new int[9];
                    Buffer.BlockCopy(data, 0, order, 0, data.Length);
                    if (!order.SequenceEqual(expected)) continue;
                    source = sender;
                    return order;
                }
                return null;
            }

            private void ServeReceipt(SingleView start, bool drop)
            {
                start.Check(new[] { 7, 7, 120 });
                gate = new UdpClient(new IPEndPoint(IPAddress.Loopback, 0));
                int port = ((IPEndPoint)gate.Client.LocalEndPoint).Port;
                Console.WriteLine(json.Serialize(new { port, start, ping_ms = ping,
                    instruction = "Prepared save only. Enter this port, choose Receipt and move (7,7) to (7,6) within 60 seconds." }));
                IPEndPoint source = null;
                var order = ReceiveMove(ref source, new[] { 1, 0, 0, 16385, 0, 7, 6, 0, 0 }, 60000);
                if (order == null) throw new TimeoutException("No matching selection arrived.");
                double clicked = Now();
                var times = new List<double>();
                byte[] original = null;
                SingleReceipt receipt = null;
                int repliesSent = 0;
                for (int attempt = 0; attempt < 2; ++attempt)
                {
                    if (attempt == 1 && ReceiveMove(ref source, order, 3500) == null) break;
                    double sent = Now();
                    receipt = json.Deserialize<SingleReceipt>(Request(new { op = "sp", order }));
                    times.Add(Now() - sent);
                    byte[] answer = receipt.Packet(order, start);
                    if (original != null && !answer.SequenceEqual(original))
                        throw new InvalidDataException("The authority changed its original decision.");
                    original = answer;
                    if (attempt == 0 && drop) continue;
                    WaitUntil(clicked + 200);
                    gate.Send(answer, answer.Length, source);
                    ++repliesSent;
                }
                if (repliesSent == 0) throw new TimeoutException("The original selection was not requested again.");
                Console.WriteLine(json.Serialize(new { receipt, repliesSent, decision_ms = times }));
            }
        }
    }
}
