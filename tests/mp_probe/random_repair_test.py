# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""When the server puts a player's random numbers right instead of loading the match again. No game needed."""
from contextlib import redirect_stdout
import io
from types import SimpleNamespace
import unittest

from coordinator import Match

VIEW = dict(seed=100, player=dict(gold=5), whole=[1, 2, 3, 4])


class RandomRepair(unittest.TestCase):
    def compare(self, observed, sequence=9):
        def send(text):
            return dict(seed=100, next=200) if text == "rng mark" else dict(VIEW, whole=list(VIEW["whole"]))
        self.gaps = []
        match = SimpleNamespace(scenario="duel", sequence=9, turn=4, room="room", watching=None, game=SimpleNamespace(send=send),
                                note_gaps=lambda *gap: self.gaps.append(gap))
        with redirect_stdout(io.StringIO()) as self.log:
            return Match.compare(match, 3, dict(sequence=sequence, observed=observed))

    def test_equal_views_match(self):
        self.assertEqual(self.compare(dict(VIEW)), dict(matched=True))

    def test_only_the_random_numbers_differ(self):
        self.assertEqual(self.compare(dict(VIEW, seed=777)), dict(room="room", sequence=9, random=[4, 777, 100]))
        self.assertIn("Seat 3's random numbers alone differ on turn 4 after 9: 100, 777. Corrected", self.log.getvalue())

    def test_a_single_discarded_draw(self):
        self.assertEqual(self.compare(dict(VIEW, seed=200))["random"], [4, 200, 100])

    def test_any_hidden_difference_loads_again(self):
        for part in range(4):
            whole = [value + (k == part) for k, value in enumerate(VIEW["whole"])]
            self.assertEqual(self.compare(dict(VIEW, seed=777, whole=whole)), dict(unhandled=True))
            self.assertEqual(len(self.gaps), 1)

    def test_a_report_without_the_whole_game(self):
        self.assertEqual(self.compare(dict(seed=777, player=dict(gold=5))), dict(unhandled=True))

    def test_an_old_report(self):
        self.assertEqual(self.compare(dict(VIEW, seed=777), sequence=8), dict(stale=True))


if __name__ == "__main__":
    unittest.main()
