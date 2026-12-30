# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""A player returns as the turn timer reaches zero, through two running games. Every turn has to end.

Civ V itself can hang here for good. CHM_TEST_ZERO selects line (the same running game loses its
connection) or copy (the game was closed and a new one loads the match).
"""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import json
import os
from pathlib import Path
import tempfile
from time import perf_counter, sleep

from launcher_live_reopen import Turns
from link import wait_until
from online import arguments

# When the connection or the finished load arrives, in seconds from zero, how long the player was
# away before that, and what the two players did. "again" ends the turn and then goes on. The
# second player is the one who drops, and does so with the connection already gone.
LINE = [(0, 1, "plays", "plays"), (-.1, 1, "ended", "plays"), (.1, 1, "again", "plays"),
        (0, .3, "ended", "plays"), (.3, 1, "plays", "ended"), (0, 1, "again", "again"),
        (-.3, 1, "atzero", "plays"), (0, 1.5, "plays", "again"), (1, 2, "again", "ended"),
        (3, 4, "ended", "plays"), (6.5, 7, "ended", "plays"), (0, 6, "plays", "plays")]
# For a new copy: when its load ends or begins.
COPY = [("ends", 0, "plays", "plays"), ("ends", -.5, "ended", "plays"), ("ends", .5, "again", "plays"),
        ("begins", 0, "ended", "plays"), ("begins", -.5, "again", "ended"), ("begins", 1, "plays", "plays"),
        ("ends", 0, "again", "ended")]


def at(moment):
    sleep(max(0, moment - perf_counter()))


class Clock(Turns):
    def __init__(self, *args):
        super().__init__(*args)
        self.opened, self.orders, self.load = [0, 0], [{}, {}], 0
        self.starts = {}  # When each turn opened for the player who stays

    def join(self, seat):
        began = perf_counter()
        info = super().join(seat)
        self.load = perf_counter() - began
        return info

    def read(self, seat, timeout=60):
        event = self.receipt(seat, timeout)
        if "reload" in event:
            # The server closed a turn for this player, so the launcher loads a new copy.
            self.scopes[seat].close()
            info = self.join(seat)
            print("  Seat", seat, "had to load a new copy, now on turn", info["turn"], flush=True)
        elif "opened" in event:
            self.opened[seat] = event["opened"]
            if not seat:
                self.starts[event["opened"]] = event["deadline"] / 1000
            wait_until(event["deadline"])
        elif "command" in event:
            self.orders[seat][event["settled"]] = event["command"]
        else:
            assert "refused" in event, event
            return event
        # collect() counts the orders it reads itself.
        if "settled" in event:
            self.report["initialSequence"] = event["settled"] - len(self.report["decisions"])
        return event

    def reach(self, turn):
        """Read what both games applied until each has opened this turn, then compare."""
        for seat in self.seats:
            while self.opened[seat] < turn:
                self.read(seat)
        first, second = self.orders
        assert all(first[n] == second[n] for n in first.keys() & second.keys()), self.orders

    def fresh(self, seconds):
        """The turn both games are on, with this much time left."""
        while True:
            self.reach(max(self.opened))
            turn = self.opened[0]
            if self.timer(0)[1] >= seconds * 1000 and self.opened[0] == self.opened[1]:
                return turn
            self.reach(turn + 1)

    def act(self, seat, turn, what, gone, zero):
        """What one player does around the moment the connection drops."""
        game = self.games[seat]
        if what in ("ended", "again"):
            at(gone - (.6 if seat else 1.6))
            assert game.send("duel view endnow"), "End Turn was not possible"
        if what == "again":
            at(gone + (.3 if seat else -1.1))
            assert game.send("duel view focus")
        if what == "atzero":
            at(zero)
            game.send("duel view endnow")


def play(table, name, seconds, cases, drop):
    for case in cases:
        turn = table.fresh(seconds)
        table.ready(turn)
        before = max(table.orders[0], default=0)
        zero = perf_counter() + table.timer(0)[1] / 1000
        steps = drop(table, zero, *case[:2])
        gone = next(steps)
        with ThreadPoolExecutor(2) as pool:
            jobs = [pool.submit(table.act, seat, turn, case[2 + seat], gone, zero) for seat in table.seats]
            back = next(steps)
            for job in jobs:
                job.result()
        table.reach(turn + 1)
        spent = table.starts[turn + 1] - zero
        rows = [table.orders[0][n] for n in sorted(table.orders[0]) if n > before]
        print(f"Turn {turn} {name} {case}: next turn {spent:.1f} s after zero, {rows}", flush=True)
        # A turn that closed early would test nothing. One that waits for a load ends soon after it.
        assert 0 < spent < max(0, back - zero) + 10, (case, spent, back - zero)


def line(table, zero, offset, away):
    yield zero + offset - away
    at(zero + offset - away)
    table.cables[1].unplug()
    at(zero + offset)
    table.cables[1].plugged = True
    yield zero + offset


def copy(table, zero, moment, offset):
    # The first load tells how long this computer needs for one.
    start = zero + offset - (table.load if moment == "ends" else 0)
    yield start - 1
    at(start - 1)
    table.scopes[1].close()
    at(start)
    table.join(1)
    print(f"  Loaded {perf_counter() - zero:+.1f} s from zero", flush=True)
    yield perf_counter()


def main():
    args = arguments(__doc__)
    args.stage = args.stage.resolve()
    name = os.environ["CHM_TEST_ZERO"]
    run = Path(tempfile.mkdtemp(prefix=f"zero-{name}-", dir=args.stage))
    print(run, flush=True)
    with ExitStack() as stack:
        table = Clock(args, stack, run)
        for seat in table.seats:
            table.join(seat)
        print(f"A game loads in {table.load:.1f} s", flush=True)
        table.opening(0)
        table.play(0)
        for seat in table.seats:
            table.opened[seat] = -1
        table.reach(1)
        if name == "line":
            play(table, name, 4.5, LINE, line)
        else:
            play(table, name, table.load + 5, COPY, copy)
        # A new copy of the finished match agrees with both players.
        table.scopes[1].close()
        table.join(1)
        table.reach(max(table.opened) + 1)
        (run / "results.json").write_text(json.dumps(dict(table.report, orders=table.orders), indent=2))
    print("Passed", name, flush=True)


if __name__ == "__main__":
    main()
