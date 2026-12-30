# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Swap two ready warriors through the same movement window as an attack."""
from launcher_live import play
from launcher_live_bound import finish
from launcher_live_opening import OpeningClient, collect, opening
from online import arguments


def swap(games, receipt, report, outage):
    opening(games, receipt, report, outage)
    finish(games, receipt, report, 0, 1, "city")

    def warriors(i):
        view = games[i].send(f"duel view {i}")
        return [u for u in view["player"]["units"] if u["type"] == "UNIT_WARRIOR"]

    seat = next(i for i in (0, 1) if len(warriors(i)) == 2)
    # A right-click sends SWAP_UNITS. A direct MOVE_TO at the other
    # warrior also reaches sendSwapUnits through a different SDK branch.
    for action in ("click", "push"):
        actor, partner = warriors(seat)
        click = games[seat].send(f"duel {action} {actor['id']} {partner['x']} {partner['y']}")
        assert click == dict(sent=0, order=[1, seat, actor["id"], 3, partner["x"], partner["y"], partner["id"], 0]), click
        command = collect(receipt, report)
        a, b = warriors(seat)
        assert (a["id"], a["x"], a["y"]) == (actor["id"], partner["x"], partner["y"]), a
        assert (b["id"], b["x"], b["y"]) == (partner["id"], actor["x"], actor["y"]), b
        assert a["moves"] < actor["moves"] and b["moves"] < partner["moves"], (a, b)
        assert list(map(int, command.split()[3:])) == [seat, a["id"], 3, a["x"], a["y"], a["x"], a["y"],
                                                        a["moves"], b["x"], b["y"], actor["moves"]]
    if outage == "step":
        assert all(len(x) == 1 for x in report["recoveries"])
    print("Both warriors swapped back with", a["moves"], b["moves"], "remaining", flush=True)


if __name__ == "__main__":
    play(arguments(__doc__), swap, OpeningClient, assigned=True)
