# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Check who receives each chat line, in matches with two to eight seats. No game or network."""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "server/multiplayer"))
from coordinator import ADMINISTRATOR, EVERYONE, Match, OWN_SIDE
from match_rules import command


class Stream:
    def __init__(self):
        self.lines = []

    def write(self, data):
        self.lines.append(json.loads(data))


class Rules:
    """Only what chat needs. test_match_rules.py covers the commands."""
    def __init__(self, match, sides):
        self.match, self.sides, self.commands = match, sides, []

    def say(self, seat, text):
        if command(text)[0] is None:
            return False
        self.commands.append((seat, text))
        return True

    def notice(self, *values, seats):
        for seat in seats:
            self.match.clients[seat].lines.append(values)


class Watching:
    def __init__(self, here):
        self.here, self.heard = here, []

    def tell(self, message):
        self.heard.append(message)


class Chat(unittest.TestCase):
    def room(self, seats, sides=None, away=()):
        match = object.__new__(Match)
        match.seats = seats
        match.clients = {i: Stream() for i in range(seats) if i not in away}
        match.watchers = set(match.clients)
        match.rules = Rules(match, sides)
        match.watching = None
        return match

    def say(self, match, seat, to, text="hello"):
        """Send one line and return what each seat received."""
        for stream in match.clients.values():
            stream.lines = []
        match.chat(seat, match.clients[seat], text, to)
        return {i: s.lines for i, s in match.clients.items() if s.lines}

    def line(self, sender, to, *readers, text="hello"):
        return {i: [dict(sender=sender, chat=text, to=to)] for i in readers}

    def test_everyone(self):
        for seats in (2, 4, 8):
            self.assertEqual(self.say(self.room(seats), 1, EVERYONE), self.line(1, EVERYONE, *range(seats)))

    def test_private_line_reaches_one_player(self):
        for seats in (2, 4, 8):
            match = self.room(seats, [[0, 1], [2, 3]] if seats == 4 else None)
            for seat in range(seats):
                for to in set(range(seats)) - {seat}:
                    self.assertEqual(self.say(match, seat, to), self.line(seat, to, seat, to))

    def test_own_side(self):
        match = self.room(6, [[0, 3, 5], [1, 2, 4]], away=(5,))
        self.assertEqual(self.say(match, 0, OWN_SIDE), self.line(0, OWN_SIDE, 0, 3))
        self.assertEqual(self.say(match, 4, OWN_SIDE), self.line(4, OWN_SIDE, 1, 2, 4))
        # Before the capitals are down nobody knows the sides. Never guess.
        self.assertEqual(self.say(self.room(4), 2, OWN_SIDE), {2: [("noside",)]})

    def test_wide_space(self):
        self.assertEqual(self.say(self.room(2), 1, EVERYONE, "你好\u3000世界"), self.line(1, EVERYONE, 0, 1, text="你好 世界"))

    def test_someone_is_disconnected(self):
        match = self.room(4, away=(0, 3))
        self.assertEqual(self.say(match, 1, EVERYONE), self.line(1, EVERYONE, 1, 2))
        self.assertEqual(self.say(match, 1, 2), self.line(1, 2, 1, 2))
        self.assertEqual(self.say(match, 1, 3), {1: [("gone", 3)]})
        self.assertEqual(self.say(self.room(2, away=(1,)), 0, EVERYONE), self.line(0, EVERYONE, 0))

    def test_the_administrator_reads_public_lines_and_their_own(self):
        match = self.room(8, [[0, 1, 2, 3], [4, 5, 6, 7]])
        self.assertEqual(self.say(match, 1, ADMINISTRATOR), {1: [("unwatched",)]})
        match.watching = Watching(False)
        self.assertEqual(self.say(match, 1, ADMINISTRATOR), {1: [("unwatched",)]})
        self.assertEqual(match.watching.heard, [])
        match.watching.here = True
        self.assertEqual(self.say(match, 1, ADMINISTRATOR), self.line(1, ADMINISTRATOR, 1))
        self.say(match, 2, OWN_SIDE)
        self.say(match, 2, 5)
        self.say(match, 2, EVERYONE, "/pause")
        self.say(match, 7, EVERYONE)
        self.assertEqual(match.watching.heard, [dict(sender=1, chat="hello", to=8), dict(sender=7, chat="hello", to=-1)])

    def test_commands_are_never_repeated(self):
        match = self.room(4, [[0, 1], [2, 3]])
        for to in (EVERYONE, OWN_SIDE, 2):
            self.assertEqual(self.say(match, 0, to, " /pause "), {})
        self.assertEqual(self.say(match, 0, 2, "/what"), {}, "A mistyped command stays private")
        self.assertEqual(match.rules.commands, [(0, "/pause")] * 3 + [(0, "/what")])

    def test_refused_lines(self):
        match = self.room(4)
        refused = {1: [dict(sender=-1, chat="")]}
        for text in ("", " \u3000 ", "x" * 256, None, 5):
            self.assertEqual(self.say(match, 1, EVERYONE, text), refused, text)
        for to in (1, 4, 9, -3, True, "2", None, 2.0):
            self.assertEqual(self.say(match, 1, to), refused, to)
        # A connection that has not joined can neither talk nor use commands.
        match.watchers.discard(1)
        self.assertEqual(self.say(match, 1, EVERYONE), refused)
        self.assertEqual(self.say(match, 1, EVERYONE, "/pause"), refused)
        self.assertEqual(match.rules.commands, [])
        self.assertEqual(self.say(match, 0, 1), {0: [("gone", 1)]})


if __name__ == "__main__":
    unittest.main()
