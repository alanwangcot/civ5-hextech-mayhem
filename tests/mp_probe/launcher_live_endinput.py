# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Drop initial SDK End Turn requests on both seats over two human turns."""
from collections import Counter
import struct

from launcher_live import play
from launcher_live_bound import turns
from launcher_live_local import Local
from launcher_live_opening import OpeningClient
from online import arguments


attempts = Counter()


class EndLoss(Local):
    def forward(self, raw, seat, outbound, turns):
        if not turns or outbound:
            return True
        seq, turn, owner, control = struct.unpack("<4i", raw)
        assert owner == seat and seq == turn + 1 and control == 13
        attempts[turn, seat] += 1
        if attempts[turn, seat] <= 1 + (turn == seat):
            print("Dropped End Turn", turn, "seat", seat, flush=True)
            return False
        return True


def exercise(games, receipt, report, outage):
    turns(games, receipt, report, outage)
    completions = [d["receipts"][0]["command"] for d in report["decisions"]
                   if d["receipts"][0]["command"].startswith("duel complete ")]
    assert completions == [f"duel complete {i}" for i in (1, 0, 0, 1)], completions
    assert all(attempts[t, i] >= 2 + (t == i) for t in (0, 1) for i in (0, 1))
    assert not any(report["recoveries"])
    print("Each End Turn accepted once, original games active on turn 2", dict(attempts), flush=True)


if __name__ == "__main__":
    play(arguments(__doc__), exercise, OpeningClient, assigned=True, network=EndLoss)
