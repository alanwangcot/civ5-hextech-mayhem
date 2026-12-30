using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Net;
using System.Text;

namespace ChmLauncher
{
    /// <summary>
    /// Fetch a package without the files that an earlier one on this PC already holds. Most of a package is
    /// pictures that stay the same between versions. The result is the same ZIP byte for byte, so the caller's
    /// signature check covers it like any other download. Whatever goes wrong here, a whole download still works.
    /// </summary>
    internal static class PackageDelta
    {
        private const int Tail = 256 * 1024, Gap = 16 * 1024, LocalHeader = 30, MaxRequests = 200;

        private struct Key : IEquatable<Key>
        {
            internal uint Crc, Packed, Size;
            internal ushort Method;
            public bool Equals(Key other) { return Crc == other.Crc && Packed == other.Packed && Size == other.Size && Method == other.Method; }
            public override bool Equals(object other) { return other is Key && Equals((Key)other); }
            public override int GetHashCode() { return (int)(Crc ^ Size * 31); }
        }

        private sealed class Entry
        {
            internal Key Key;
            internal long Offset;
            internal byte[] Head;  // As it stands in front of the data
        }

        private sealed class Place
        {
            internal string File;
            internal long Start;
        }

        private sealed class Directory
        {
            internal readonly List<Entry> Entries = new List<Entry>();
            internal long Start;
        }

        /// <returns>False when the package has to be downloaded whole.</returns>
        internal static bool Fetch(string route, string file, IEnumerable<string> saved, int limit)
        {
            try
            {
                long total;
                var have = Index(saved);
                if (have.Count == 0) return false;
                // The first byte also tells the size, and whether the server sends parts at all.
                if (Range(route, 0, 1, out total) == null || total > limit) return false;
                byte[] end = null;
                Directory wanted = null;
                // The list of files stands at the end. Ask again if it is longer than usual.
                for (int tail = Tail; wanted == null && tail <= 4 * 1024 * 1024; tail *= 16)
                {
                    long size = Math.Min(total, tail);
                    if ((end = Range(route, total - size, size, out total)) == null) return false;
                    wanted = Read(end, total);
                }
                if (wanted == null) return false;
                var parts = Plan(wanted, have);
                long fetched = parts.Where(p => p.Entry == null).Sum(p => p.Length);
                // Many small requests can cost more time than they save.
                if (fetched > total / 2 || parts.Count(p => p.Entry == null) > MaxRequests) return false;
                Build(route, file, end, total, parts, have);
                return true;
            }
            catch (Exception error)
            {
                if (!(error is WebException) && !(error is IOException) && !(error is InvalidDataException) &&
                    !(error is UnauthorizedAccessException) && !(error is ArgumentException) && !(error is OverflowException)) throw;
                return false;
            }
        }

        private sealed class Part
        {
            internal Entry Entry;  // Taken from a saved package, or null to fetch the bytes
            internal long Start, Length;
        }

        private static List<Part> Plan(Directory wanted, Dictionary<Key, Place> have)
        {
            var parts = new List<Part>();
            var entries = wanted.Entries.OrderBy(e => e.Offset).ToArray();
            long at = 0;
            for (int i = 0; i <= entries.Length; ++i)
            {
                long next = i < entries.Length ? entries[i].Offset : wanted.Start;
                if (next < at) throw new InvalidDataException();
                if (next > at) Add(parts, null, at, next - at);
                at = next;
                if (i == entries.Length) break;
                var entry = entries[i];
                long length = entry.Head.Length + (long)entry.Key.Packed;
                long limit = i + 1 < entries.Length ? entries[i + 1].Offset : wanted.Start;
                // Only an entry that is laid out as expected can be put together again. Flag 8 moves its sizes behind the data.
                if (at + length != limit || (entry.Head[6] & 8) != 0 || !have.ContainsKey(entry.Key)) continue;
                Add(parts, entry, at, length);
                at += length;
            }
            return parts;
        }

        private static void Add(List<Part> parts, Entry entry, long start, long length)
        {
            var last = parts.Count == 0 ? null : parts[parts.Count - 1];
            var before = parts.Count < 2 ? null : parts[parts.Count - 2];
            if (entry == null && last != null && last.Entry == null) last.Length += length;
            else if (entry == null && last != null && last.Length < Gap && before != null && before.Entry == null)
            {
                // One request over a short saved file is cheaper than two around it.
                parts.RemoveAt(parts.Count - 1);
                before.Length += last.Length + length;
            }
            else parts.Add(new Part { Entry = entry, Start = start, Length = length });
        }

        private static void Build(string route, string file, byte[] end, long total, List<Part> parts, Dictionary<Key, Place> have)
        {
            var open = new Dictionary<string, FileStream>();
            try
            {
                using (var output = File.Create(file))
                {
                    var buffer = new byte[65536];
                    foreach (var part in parts)
                    {
                        if (output.Position != part.Start) throw new InvalidDataException();
                        if (part.Entry == null)
                        {
                            long size;
                            byte[] data = Range(route, part.Start, part.Length, out size);
                            if (data == null || data.Length != part.Length || size != total) throw new InvalidDataException();
                            output.Write(data, 0, data.Length);
                            continue;
                        }
                        output.Write(part.Entry.Head, 0, part.Entry.Head.Length);
                        var place = have[part.Entry.Key];
                        FileStream source;
                        if (!open.TryGetValue(place.File, out source)) open.Add(place.File, source = File.OpenRead(place.File));
                        source.Position = place.Start;
                        for (long left = part.Entry.Key.Packed; left > 0;)
                        {
                            int read = source.Read(buffer, 0, (int)Math.Min(left, buffer.Length));
                            if (read == 0) throw new InvalidDataException();
                            output.Write(buffer, 0, read);
                            left -= read;
                        }
                    }
                    // The list of files at the end was fetched first.
                    long rest = total - output.Position;
                    if (rest <= 0 || rest > end.Length) throw new InvalidDataException();
                    output.Write(end, end.Length - (int)rest, (int)rest);
                }
            }
            finally { foreach (var source in open.Values) source.Dispose(); }
        }

        private static Dictionary<Key, Place> Index(IEnumerable<string> saved)
        {
            var have = new Dictionary<Key, Place>();
            foreach (string path in saved.Where(File.Exists))
                try
                {
                    using (var file = File.OpenRead(path))
                    {
                        var end = new byte[Math.Min(file.Length, 4 * 1024 * 1024)];
                        file.Position = file.Length - end.Length;
                        Fill(file, end);
                        var directory = Read(end, file.Length);
                        if (directory == null) continue;
                        var head = new byte[LocalHeader];
                        foreach (var entry in directory.Entries)
                        {
                            if (have.ContainsKey(entry.Key)) continue;
                            file.Position = entry.Offset;
                            Fill(file, head);
                            if (BitConverter.ToUInt32(head, 0) != 0x04034b50) continue;
                            have.Add(entry.Key, new Place { File = path,
                                Start = entry.Offset + LocalHeader + BitConverter.ToUInt16(head, 26) + BitConverter.ToUInt16(head, 28) });
                        }
                    }
                }
                catch (IOException) {}  // A damaged or busy package only means a longer download.
                catch (UnauthorizedAccessException) {}
            return have;
        }

        private static void Fill(Stream source, byte[] buffer)
        {
            for (int at = 0; at < buffer.Length;)
            {
                int read = source.Read(buffer, at, buffer.Length - at);
                if (read == 0) throw new EndOfStreamException();
                at += read;
            }
        }

        /// <summary>Read a ZIP's list of files from its last bytes. Null when it isn't all there.</summary>
        private static Directory Read(byte[] end, long total)
        {
            int mark = end.Length - 22;
            while (mark >= 0 && BitConverter.ToUInt32(end, mark) != 0x06054b50) --mark;
            if (mark < 0) return null;
            int count = BitConverter.ToUInt16(end, mark + 10);
            var directory = new Directory { Start = BitConverter.ToUInt32(end, mark + 16) };
            long first = total - end.Length;
            if (directory.Start < first) return null;
            for (int at = (int)(directory.Start - first), i = 0; i < count; ++i)
            {
                if (at + 46 > mark || BitConverter.ToUInt32(end, at) != 0x02014b50) throw new InvalidDataException();
                int name = BitConverter.ToUInt16(end, at + 28), extra = BitConverter.ToUInt16(end, at + 30), note = BitConverter.ToUInt16(end, at + 32);
                if (at + 46 + name + extra + note > mark) throw new InvalidDataException();
                var head = new byte[LocalHeader + name + extra];
                Buffer.BlockCopy(BitConverter.GetBytes(0x04034b50), 0, head, 0, 4);
                // Version, flags, method, time, checksum, sizes and lengths stand in the same order in both headers.
                Buffer.BlockCopy(end, at + 6, head, 4, 26);
                Buffer.BlockCopy(end, at + 46, head, LocalHeader, name + extra);
                directory.Entries.Add(new Entry {
                    Key = new Key { Method = BitConverter.ToUInt16(end, at + 10), Crc = BitConverter.ToUInt32(end, at + 16),
                                    Packed = BitConverter.ToUInt32(end, at + 20), Size = BitConverter.ToUInt32(end, at + 24) },
                    Offset = BitConverter.ToUInt32(end, at + 42), Head = head });
                at += 46 + name + extra + note;
            }
            return directory;
        }

        /// <returns>Null when the server sends no parts.</returns>
        private static byte[] Range(string route, long start, long length, out long total)
        {
            total = 0;
            var request = Updates.Request(route);
            request.AddRange(start, start + length - 1);
            using (var response = (HttpWebResponse)request.GetResponse())
            {
                string range = response.Headers["Content-Range"];
                if (response.StatusCode != HttpStatusCode.PartialContent || range == null ||
                    !Int64.TryParse(range.Substring(range.IndexOf('/') + 1), out total) || response.ContentLength < 0) return null;
                var data = new byte[checked((int)response.ContentLength)];
                using (var source = response.GetResponseStream()) Fill(source, data);
                return data;
            }
        }
    }
}
