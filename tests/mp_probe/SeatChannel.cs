// Copyright (c) 2026 Alan Wang
// Private test transport. Each connection represents exactly one player.
using System;
using System.Diagnostics;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Runtime.InteropServices;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;

namespace ChmLauncher
{
    // The game stamps each click with this counter. Mono's Stopwatch starts
    // from zero in every process, so the helper reads the counter directly.
    internal static class GameClock
    {
        [DllImport("kernel32.dll")]
        private static extern bool QueryPerformanceCounter(out long ticks);
        [DllImport("kernel32.dll")]
        private static extern bool QueryPerformanceFrequency(out long perSecond);

        private static readonly long frequency = Frequency();

        private static long Frequency()
        {
            long value;
            QueryPerformanceFrequency(out value);
            return value;
        }

        internal static long Ticks()
        {
            long value;
            QueryPerformanceCounter(out value);
            return value;
        }

        internal static double Milliseconds(long ticks)
        {
            return ticks * 1000.0 / frequency;
        }
    }

    internal class SeatChannel : IDisposable
    {
        // Seats are the engine's player numbers, counted from zero.
        private const int MaxSeats = 8;
        // The administrator's copy follows the match without a seat.
        private const int Watcher = MaxSeats;
        protected bool watching { get { return seat == Watcher; } }
        // The save of a late game on a large map is longer than the usual limit of two million characters.
        protected readonly JavaScriptSerializer json = new JavaScriptSerializer { MaxJsonLength = Int32.MaxValue };
        protected int seat { get; private set; }
        private readonly MatchInvitation invitation;
        private readonly ProcessStartInfo channel;
        private readonly int localPort;
        private TcpClient socket;
        private TextReader replies;
        private TextWriter requests;
        private Process remote;
        protected double ping, offset;
        private double quickest, measured;
        private int samples;

        private sealed class ClockSample
        {
            public int seat { get; set; }
            public double time { get; set; }
        }

        protected sealed class OccupiedSeat : IOException
        {
            internal OccupiedSeat() : base("This player is already connected.") {}
        }

        private sealed class Admission
        {
            public int? seat { get; set; }
            public bool busy { get; set; }
        }

        protected static ProcessStartInfo Pipes(string path, string args)
        {
            return new ProcessStartInfo(path, args) {
                UseShellExecute = false, CreateNoWindow = true,
                RedirectStandardInput = true, RedirectStandardOutput = true
            };
        }

        protected SeatChannel(MatchInvitation invitation)
        {
            this.invitation = invitation;
            seat = -1;
        }

        protected SeatChannel(string host, string unit, int seat)
        {
            this.seat = seat;
            bool local = host == "127.0.0.1" && unit == "local";
            if (seat < 0 || seat > Watcher || !Regex.IsMatch(host, @"\A[A-Za-z0-9][A-Za-z0-9_.-]*\z") ||
                (!local && !Regex.IsMatch(unit, @"\Achm-mp-[a-z0-9-]+\z")))
                throw new ArgumentException("Invalid private test channel.");
            if (local)
                localPort = Int32.Parse(Environment.GetEnvironmentVariable("CHM_TEST_LOCAL_PORT_" + seat));
            // SSH checks the connection. A quiet turn is normal.
            else
                channel = Pipes(Path.Combine(Environment.SystemDirectory, @"OpenSSH\ssh.exe"),
                    "-T -o BatchMode=yes -o StrictHostKeyChecking=yes -o ConnectTimeout=10 -o ServerAliveInterval=15 -- "
                    + host + " exec socat STDIO UNIX-CONNECT:/run/" + unit + "/seat" + seat
                    + ".sock,retry=32,interval=0.25");
        }

        protected void Send(object input)
        {
            SendLine(json.Serialize(input));
        }

        protected void SendLine(string line)
        {
            try { requests.WriteLine(line); }
            catch (IOException e) { throw new EndOfStreamException("Match channel closed.", e); }
            catch (ObjectDisposedException e) { throw new EndOfStreamException("Match channel closed.", e); }
#if !CHM_PLAYER
            // As in Read, for Mono's TLS stream.
            catch (AggregateException e) { throw new EndOfStreamException("Match channel closed.", e); }
#endif
        }

        protected string Read()
        {
            string line;
            try { line = replies.ReadLine(); }
            catch (IOException e) { throw new EndOfStreamException("Match channel closed.", e); }
            catch (ObjectDisposedException e) { throw new EndOfStreamException("Match channel closed.", e); }
#if !CHM_PLAYER
            // The Wine tests run on Mono, whose TLS stream wraps the same failure.
            catch (AggregateException e) { throw new EndOfStreamException("Match channel closed.", e); }
#endif
            if (line == null) throw new EndOfStreamException("Match channel closed.");
            if (line.StartsWith("{\"error\":", StringComparison.Ordinal)) throw new InvalidDataException(line);
            return line;
        }

        protected string Request(object input)
        {
            Send(input);
            return Read();
        }

        protected void Connect()
        {
            CloseChannel();
            if (channel == null)
            {
                bool ipv6 = invitation != null && Uri.CheckHostName(invitation.host) == UriHostNameType.IPv6;
                socket = new TcpClient(ipv6 ? AddressFamily.InterNetworkV6 : AddressFamily.InterNetwork) { NoDelay = true };
            }
            else
            {
                remote = Process.Start(channel);
                requests = remote.StandardInput;
                replies = remote.StandardOutput;
            }
            // Bound only connection setup. Thinking time and AI turns are independent.
            var ready = Task.Run((Action)Handshake);
            bool expired = Task.WhenAny(ready, Task.Delay(12000)).GetAwaiter().GetResult() != ready;
            if (expired)
            {
                if (socket != null) socket.Close();
                else if (!remote.HasExited) remote.Kill();
            }
            // The old reader must finish before a retry replaces this channel.
            try { ready.GetAwaiter().GetResult(); }
            catch (Exception) { if (!expired) throw; }
            if (expired) throw new EndOfStreamException("Match handshake timed out.");
        }

        private void Handshake()
        {
            if (socket != null)
            {
                try
                {
                    Stream stream;
                    if (invitation == null)
                    {
                        socket.Connect(IPAddress.Loopback, localPort);
                        stream = socket.GetStream();
                    }
                    else stream = invitation.Connect(socket);
                    requests = new StreamWriter(stream) { AutoFlush = true };
                    replies = new StreamReader(stream);
                }
                catch (SocketException e) { throw new EndOfStreamException("Match server unavailable.", e); }
                catch (IOException e) { throw new EndOfStreamException("Match channel closed.", e); }
                if (invitation != null)
                {
                    var result = json.Deserialize<Admission>(Request(new { invitation.ticket }));
                    if (result.busy)
                    {
                        if (seat >= 0) throw new EndOfStreamException("Waiting for previous connection to close.");
                        throw new OccupiedSeat();
                    }
                    if (!(result.seat >= 0 && result.seat <= Watcher) || (seat >= 0 && result.seat != seat))
                        throw new InvalidDataException("This invitation did not grant access to the match.");
                    seat = result.seat.Value;
                }
            }
            Calibrate();
        }

        private void Calibrate()
        {
            object probe = new { op = "time" };
            var hello = json.Deserialize<ClockSample>(Request(probe));
            if (hello.seat != seat) throw new InvalidDataException("Wrong seat.");
            ping = Double.MaxValue;
            for (int i = 0; i < 7; ++i)
            {
                double start = Now();
                string reply = Request(probe);
                double end = Now();
                if (end - start >= ping) continue;
                ping = end - start;
                offset = json.Deserialize<ClockSample>(reply).time - (start + end) / 2;
            }
            samples = 0;
        }

        // Two PCs' clocks drift apart by tens of milliseconds an hour. Follow
        // the server from the quickest of five presence replies, in small steps
        // so that a congested link cannot move this player's clicks.
        protected void AdjustClock(double sent, double server, double received)
        {
            if (samples++ == 0 || received - sent < quickest)
            {
                quickest = received - sent;
                measured = server - (sent + received) / 2;
            }
            if (samples < 5) return;
            samples = 0;
            offset += Math.Max(-5, Math.Min(5, measured - offset));
        }

        protected static double Now()
        {
            return GameClock.Milliseconds(GameClock.Ticks());
        }

        // Wait only on the helper thread. The DLL keeps updating.
        protected static void WaitUntil(double deadline)
        {
            double left = deadline - Now();
            if (left > 16) Thread.Sleep((int)(left - 16));
            while (Now() < deadline) Thread.SpinWait(64);
        }

        protected void WatchPresence()
        {
            // Assigned games get a server message at least every three seconds.
            // Keep menu loading and ordinary pre-join connections untimed.
            if (socket != null) socket.ReceiveTimeout = socket.SendTimeout = 15000;
        }

        protected T Rejoin<T>(Stopwatch timer, Func<T> resume, Task closed = null)
        {
            while (true)
            {
                try
                {
                    Connect();
                    return resume();
                }
                catch (EndOfStreamException)
                {
                    if (closed == null)
                    {
                        if (timer.Elapsed.TotalSeconds >= 45) throw;
                        Thread.Sleep(500);
                    }
                    else if (closed.Wait(timer.Elapsed.TotalSeconds < 10 ? 500 : 2000))
                        return default(T);
                }
            }
        }

        protected static void Close(Process process)
        {
            if (process == null) return;
            using (process)
            {
                if (!process.HasExited)
                {
                    process.StandardInput.Close();
                    process.StandardOutput.ReadToEnd();
                    process.WaitForExit();
                }
            }
        }

        protected void CloseChannel()
        {
            if (socket != null) socket.Close();
            Close(remote);
            remote = null;
        }

        protected void StopSending(bool stopReader = false)
        {
            if (socket != null) socket.Client.Shutdown(stopReader ? SocketShutdown.Both : SocketShutdown.Send);
            else requests.Close();
        }

        protected void Disconnect()
        {
            StopSending();
            replies.ReadToEnd();
            if (remote != null) remote.WaitForExit();
        }

        public virtual void Dispose()
        {
            CloseChannel();
        }
    }
}
