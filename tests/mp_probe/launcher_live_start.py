# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Lose one game's turn-opening acknowledgement while both players already act."""
from collections import Counter
import struct
from threading import Event
from time import sleep

from launcher_live import play
from launcher_live_local import Local
from launcher_live_opening import OpeningClient, collect, opening
from link import wait_until
from online import arguments


lost = Counter()
release = Event()


class OpeningLoss(Local):
    def forward(self, raw, seat, outbound, turns):
        if turns or outbound or seat != 1 or len(raw) != 36:
            return True
        sequence, turn, owner, tag = struct.unpack_from("<4i", raw)
        if (turn, owner, tag) == (1, 1, -12) and not release.is_set():
            lost[sequence] += 1
            return False
        return True


def start(games, receipt, report, outage):
    opening(games, receipt, report, outage)
    for i, game in enumerate(games):
        assert game.send("turngate click")["held"] == [1, 0, i, 13]
        assert collect(receipt, report) == f"duel complete {i}"
    first = receipt(0)
    settled = len(report["decisions"])
    assert first["opened"] == 1 and first["settled"] == settled, first
    wait_until(first["deadline"])

    def warrior(i):
        return next(u for u in games[i].send(f"duel view {i}")["player"]["units"] if u["type"] == "UNIT_WARRIOR")

    # The first seat acts on the open turn. Then the seat whose helper still
    # waits for its acknowledgement clicks too. Both orders must settle once.
    for i in (0, 1):
        unit = warrior(i)
        click = games[i].send(f"duel view action {unit['id']} 4")
        assert click == dict(sent=0, order=[1, i, unit["id"], 4, unit["x"], unit["y"], 0, 0]), click
        assert collect(receipt, report) == f"duel skip {i} {unit['id']} {unit['x']} {unit['y']}"
        # The announcement must follow the game's new number, twice a second.
        for _ in range(60):
            if lost[settled+i+2]:
                break
            sleep(.1)
    assert sorted(lost) == [settled+1, settled+2, settled+3], lost
    release.set()
    late = receipt(1)
    assert late["opened"] == 1 and late["settled"] == settled + 2, late
    assert abs(late["server"] - first["server"]) <= 1.01, (first, late)
    report["openings"].append([first, late])

    assert not any(report["recoveries"])
    print("Opened once at the agreed time after losing", dict(lost), "acknowledgements", flush=True)


if __name__ == "__main__":
    play(arguments(__doc__), start, OpeningClient, assigned=True, network=OpeningLoss)
