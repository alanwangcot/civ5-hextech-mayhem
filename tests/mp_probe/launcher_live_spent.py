# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Use fresh_stage.py --map Pangaea. Recover a real negative terrain balance."""
import sqlite3

from coordinator import local_differences
from launcher_live import play, shared_opening
from launcher_live_opening import collect
from launcher_live_turns import Player
from online import arguments


def guards(view, step):
    def changed(**fields):
        player = view["player"]
        units = [dict(u, **fields) if u["id"] == 16385 else u for u in player["units"]]
        return dict(view, player=dict(player, units=units))

    drift = changed(moves=-59)
    with sqlite3.connect(":memory:") as log:
        log.execute("CREATE TABLE orders(sequence INTEGER PRIMARY KEY, turn INTEGER, command TEXT)")
        assert local_differences(0, 0, drift, view, True, log) is None
        log.execute("INSERT INTO orders VALUES (1, 0, ?)", (step,))
        assert local_differences(0, 0, drift, view, False, log) is None
        assert local_differences(0, 1, drift, view, True, log) is None
        assert local_differences(0, 0, drift, changed(moves=1), True, log) is None
        assert local_differences(0, 0, drift, changed(moves=-61), True, log) is None
        for extra in (dict(moves=1), dict(moves=-59, x=21), dict(moves=-59, id=8192),
                      dict(moves=-59, busy=True), dict(moves=-59, owner=1)):
            assert local_differences(0, 0, changed(**extra), view, True, log) is None
        assert local_differences(0, 0, changed(moves=0), view, True, log) == [
            ("moves", [0, 0, 16385, 22, 12, 0, -60])]
        # A stale matching step cannot override a later record for this unit.
        log.execute("INSERT INTO orders VALUES (2, 0, ?)", (step.replace(" -60 ", " 0 "),))
        assert local_differences(0, 0, drift, view, True, log) is None


def spent(games, receipt, report, outage):
    def click(i, action, expected):
        assert games[i].send("duel view " + action)
        assert collect(receipt, report) == "duel " + expected

    def move(turn, x, y, left, start_x, start_y, budget):
        order = games[0].send(f"duel click 16385 {x} {y}")
        assert order == dict(sent=0, order=[turn, 0, 16385, 0, x, y, 0, 0])
        command = collect(receipt, report)
        assert list(map(int, command.split()[3:])) == [0, 16385, 0, x, y, x, y, left, start_x, start_y, budget]
        return command

    def state():
        return [(game.send(f"duel view {i}"), game.send("duel view timing")["dispatch"],
                 game.send("duel view hand")["events"]) for i, game in enumerate(games)]

    for i in (0, 1):
        click(i, f"hand pick {2-i}", f"draft {i} pick 1 {2-i} 3")
    click(1, "action 8192 21", "found 1 8192 28 16")
    click(1, "livepopup 8192 construct 28", "produce 1 8192 construct 28")
    click(1, "science popup 1", "research 1 1")
    move(0, 21, 11, 60, 21, 10, 120)
    step = move(0, 22, 12, -60, 21, 11, 60)
    before = state()
    guards(before[0][0], step)
    assert all(dispatch[0][:6] == [0, 0, 16385, 0, 22, 12] and events for _, dispatch, events in before)

    # A separate error after the movement was already settled on both seats.
    observed = games[0].send("unit fault 16385")
    assert next(u for u in observed["units"] if u["id"] == 16385)["moves"] == -59
    check = receipt(0, during=True)
    assert check["settled"] == len(report["decisions"]) and check["correction"] == "moves"
    assert state() == before
    assert 16385 not in games[0].send("duel view needs")["ready"]
    print("Restored -59 to -60 with unchanged dispatches, rewards and both views", flush=True)

    click(0, "action 8192 4", "skip 0 8192 20 9")
    click(0, "endnow", "complete 0")
    click(1, "action 16385 4", "skip 1 16385 29 16")
    click(1, "endnow", "complete 1")
    shared_opening(1, receipt, report)
    move(1, 22, 13, 0, 22, 12, 120)
    assert not any(report["recoveries"])


if __name__ == "__main__":
    play(arguments(__doc__), spent, Player, assigned=True)
