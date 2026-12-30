# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Check that the held-turn referee touches only the selected seat. No game or network."""
from pathlib import Path
from tempfile import TemporaryDirectory

from held_turn import HeldTurn

GOOD = dict(seed=1, gold100=500, player=dict(gold=5, hostiles={}, units=[]),
            researchQueue=[], city=None, otherCities=[])


class Game:
    def send(self, text):
        assert text in ("duel view 0", "duel view 1"), text
        return GOOD


class Referee(HeldTurn):
    def __init__(self, control):
        self.control, self.released, self.game = control, set(), Game()
        self.scenario, self.hosted, self.room, self.turn, self.sequence = "duel", "test", "test", 0, 7


def check(folder):
    match = Referee(folder)

    def report(seat, gold=500, **kind):
        view = dict(GOOD, gold100=gold, player=dict(GOOD["player"], gold=gold // 100))
        return match.compare(seat, dict(sequence=7, observed=view, **kind))

    def treasury(seat, before, after):
        return dict(room="test", sequence=7, treasury=[0, seat, 0, 0, 0, before, after])

    idle, closing = dict(sample=3), dict(sample=0, barrier=True)
    # Without the operator's file this is the ordinary referee.
    for kind in (idle, closing):
        assert report(1, **kind) == dict(matched=True)
        assert report(1, 600, **kind) == treasury(1, 600, 500)

    (folder / "hold-seat1").touch()
    assert report(1, **idle) == treasury(1, 500, 600)
    # Never start a fault at a turn boundary or on the other seat.
    assert report(1, **closing) == report(0, **idle) == dict(matched=True)
    for kind in (idle, closing):
        assert report(1, 600, **kind) == dict(unhandled=True)
        assert report(0, 600, **kind) == treasury(0, 600, 500)
        assert report(1, 537, **kind) == treasury(1, 537, 500)

    (folder / "hold-seat1").unlink()
    assert report(1, 600, **closing) == treasury(1, 600, 500)
    assert report(1, **closing) == dict(matched=True) and 1 not in match.released
    print("Only the selected seat was changed and held, then the ordinary repair returned")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O so the checks execute.")
    with TemporaryDirectory(prefix="chm-held-") as directory:
        check(Path(directory))
