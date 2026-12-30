# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Test lost local inputs with contest_stage.py --kind ruin."""
from collections import defaultdict
import struct
from time import sleep

from contest_live import ContestPeer
from contest_stage import gesture
from launcher_live import play
from launcher_live_local import Local
from launcher_live_opening import collect
from link import ms
from online import arguments
from windows import midpoint


packets = defaultdict(list)


class Loss(Local):
    def forward(self, raw, seat, outbound, turns):
        if turns or seat != 0:
            return True
        if outbound:
            if raw == struct.pack("<10i", 3, 0, 0, 16385, 0, 7, 7, 0, 0, 0):
                packets["release"].append(raw)
                return len(packets["release"]) > 1
            return True
        if raw == struct.pack("<9i", 1, 0, 0, -1, -1, 0, 0, 0, 0):
            packets["join"].append(raw)
            return len(packets["join"]) > 1
        if len(raw) != 48:
            return True
        seq, _, _, _, mission = struct.unpack_from("<5i", raw)
        current, = struct.unpack_from("<i", raw, 44)
        packets[seq].append((raw[:44], current, ms()))
        if seq == 2 and mission == 0:
            return current > seq
        return len(packets[seq]) > 1


def exercise(games, receipt, report, outage):
    assert len(packets["join"]) >= 2
    offset = report["openings"][0][0]["server"] - report["openings"][0][0]["deadline"]
    at = midpoint(ms() + offset) + 102 - offset
    assert games[0].send(f"at {at:.4f} duel click 8192 7 8")["order"]
    selected = games[0].send("duel view timing")["selection"][6]
    step = collect(receipt, report).split()
    assert list(map(int, step[3:8])) == [0, 8192, 0, 7, 8]
    assert all(raw == packets[1][0][0] and current == 1 for raw, current, _ in packets[1])
    original = midpoint(selected + offset)
    assert int(step[2]) == original and midpoint(packets[1][1][2] + offset) > original
    print("Recovered join and move in original window", int(original), flush=True)

    before = [game.send(f"duel view {i}") for i, game in enumerate(games)]
    for i, game in enumerate(games):
        assert game.send(gesture("ruin", before, i))["order"]
    winner = collect(receipt, report).split()
    assert list(map(int, winner[3:8])) == [1, 16385, 0, 7, 7]
    # Keep every local copy of the first warrior click from the helper
    # until the rival's winning decision has settled on both clients.
    deadline = ms() + 4000
    while games[0].send("duel view timing")["selection"] and ms() < deadline:
        sleep(.02)
    assert len(packets["release"]) == 2 and packets[2][-1][1] == 3
    assert all(raw == packets[2][0][0] for raw, _, _ in packets[2])
    assert all(game.send("duel view ruin") == [False, 1, False, True] for game in games)
    result = games[0].send("duel view action 16385 4")
    assert result["order"][:4] == [0, 0, 16385, 4]
    assert collect(receipt, report) == "duel skip 0 16385 7 6"
    assert len(packets[3]) >= 2 and not any(report["recoveries"])
    print("One ruin reward for Rome. Carthage skipped after its late click was released.", flush=True)


if __name__ == "__main__":
    play(arguments(__doc__), exercise, ContestPeer, assigned=True, network=Loss)
