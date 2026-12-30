// Copyright (c) 2026 Alan Wang
using System;
using System.IO;
using System.Net.Security;
using System.Net.Sockets;
using System.Security.Authentication;
using System.Security.Cryptography;
using System.Security.Cryptography.X509Certificates;
using System.Text.RegularExpressions;
using System.Web.Script.Serialization;

namespace ChmLauncher
{
    // A private invitation names one server and includes its certificate
    // fingerprint. Only that server knows which player the ticket represents.
    internal sealed class MatchInvitation
    {
        public string host { get; set; }
        public int port { get; set; }
        public string certificate { get; set; }
        public string ticket { get; set; }
        public string build { get; set; }

        internal static MatchInvitation Read(string data)
        {
            MatchInvitation invite = null;
            try
            {
                if (data != null)
                    invite = new JavaScriptSerializer().Deserialize<MatchInvitation>(data);
            }
            // A parser error can quote the ticket in its message.
            catch (ArgumentException) {}
            catch (InvalidOperationException) {}
            catch (FormatException) {}
            catch (OverflowException) {}
            if (invite == null || Uri.CheckHostName(invite.host) == UriHostNameType.Unknown ||
                invite.port < 1 || invite.port > 65535 ||
                !Regex.IsMatch(invite.certificate ?? "", @"\A[a-f0-9]{64}\z") ||
                !Regex.IsMatch(invite.ticket ?? "", @"\A[a-f0-9]{64}\z") ||
                !Regex.IsMatch(invite.build ?? "", @"\A[a-zA-Z0-9._-]+-mp-probe\z"))
                throw new InvalidDataException("Invalid CHM match invitation.");
            return invite;
        }

        private bool CheckServer(object sender, X509Certificate cert, X509Chain chain, SslPolicyErrors errors)
        {
            if (cert == null || chain == null ||
                (errors & ~SslPolicyErrors.RemoteCertificateChainErrors) != 0) return false;
            // Each test match issues its own short-lived, self-signed server
            // certificate. Trust that specific certificate only in this stream.
            if (errors != SslPolicyErrors.None && (chain.ChainElements.Count != 1 ||
                chain.ChainStatus.Length != 1 || chain.ChainStatus[0].Status != X509ChainStatusFlags.UntrustedRoot))
                return false;
            using (var sha = SHA256.Create())
            {
                string actual = BitConverter.ToString(sha.ComputeHash(cert.GetRawCertData())).Replace("-", "");
                return String.Equals(actual, certificate, StringComparison.OrdinalIgnoreCase);
            }
        }

        internal SslStream Connect(TcpClient socket)
        {
            socket.Connect(host, port);
            var stream = new SslStream(socket.GetStream(), false, CheckServer);
            try
            {
                stream.AuthenticateAsClient(host, null, SslProtocols.Tls12, false);
                return stream;
            }
            catch { stream.Dispose(); throw; }
        }
    }
}
