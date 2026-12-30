// Copyright (c) 2026 Alan Wang
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;

namespace ChmLauncher
{
    // These choices carry up to four SDK integers in the same order on the
    // DLL, the seat connection and the journal. Timed choices use GameLink.
    internal sealed class FixedChoice
    {
        internal static readonly Dictionary<int, FixedChoice> ByTag = new Dictionary<int, FixedChoice>();
        internal static readonly Dictionary<string, FixedChoice> ByName = new Dictionary<string, FixedChoice>();
        private readonly int tag;
        private readonly string action;
        private readonly string[] fields;

        static FixedChoice()
        {
            using (var reader = new StreamReader(typeof(FixedChoice).Assembly.GetManifestResourceStream("choice_fields.txt")))
            {
                string line;
                while ((line = reader.ReadLine()) != null)
                {
                    var choice = new FixedChoice(line.Split(' '));
                    ByTag.Add(choice.tag, choice);
                    ByName.Add(choice.action, choice);
                }
            }
        }

        private FixedChoice(string[] row)
        {
            tag = Int32.Parse(row[0]);
            action = row[1];
            fields = row.Skip(3).ToArray();
        }

        internal Dictionary<string, object> Request(int turn, int[] held)
        {
            var request = new Dictionary<string, object> { { "op", "duel" }, { "turn", turn }, { "action", action } };
            for (int i = 0; i < fields.Length; i++) request.Add(fields[i], held[4 + i]);
            return request;
        }

        internal int[] Receipt(int sequence, int turn, int seat, string[] words)
        {
            if (words.Length != 3 + fields.Length) return null;
            var data = new[] { sequence, turn, seat, tag, 0, 0, 0, 0, 0 };
            for (int i = 0; i < fields.Length; i++) data[4 + i] = Int32.Parse(words[3 + i]);
            return data;
        }
    }
}
