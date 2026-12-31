# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Load a server-assigned local save in both games without forcing player or network mode."""
from time import sleep

from launcher_live import play, shared_opening
from launcher_live_opening import OpeningClient, collect, opening
from online import arguments


def press(game):
    """End Turn, a moment after the last order. Civ V needs a few frames to open the button."""
    sleep(.3)
    return game.send("turngate click")


def finish(games, receipt, report, turn, first, fault):
    # Only the in-game control is pressed. Neither the referee nor the
    # helpers receive a request for a check from this test.
    def click_end(i):
        click = games[i].send("turngate click")
        assert click["held"] == [turn + 1, turn, i, 13] and not click["sent"], click
        report["clicks"].append(click)

    click_end(first)
    assert collect(receipt, report) == f"duel complete {first}"
    affected = first
    game = games[affected]
    before = game.send(f"duel view {affected}")
    if fault == "city":
        error = game.send("city fault")
        assert error["production100"] == before["city"]["production100"] + 100
    elif fault == "moves":
        warrior = next(u for u in before["player"]["units"] if u["type"] == "UNIT_WARRIOR")
        error = game.send(f"unit drift {affected} {warrior['id']} -1")
        assert error == [warrior["moves"], warrior["moves"] - 1], error
    else:
        raise ValueError(fault)
    report.setdefault("faults", []).append(dict(turn=turn, seat=affected, field=fault, error=error))
    click_end(1-first)
    assert collect(receipt, report) == f"duel complete {1-first}"
    shared_opening(turn + 1, receipt, report)
    for i, game in enumerate(games):
        closing = [r for r in report["checks"][i] if r["closing"] and r["verified"] == turn]
        assert closing and closing[-1]["correction"] == (fault if i == affected else None), closing
        assert not report["checks"][i][-1]["correction"]
        assert game.send("duel state") == dict(turn=turn + 1, active=[True, True])
        assert not game.send("duel view turngate")["sent"]


def turns(games, receipt, report, outage):
    opening(games, receipt, report, outage)
    finish(games, receipt, report, 0, 1, "city")
    for i, game in enumerate(games):
        current = game.send(f"duel view {i}")
        assert current["progress"] > 0 and current["city"]["production100"] > 0
        # A fresh offer can grant another warrior when the capital is founded.
        warriors = [u for u in current["player"]["units"] if u["type"] == "UNIT_WARRIOR"]
        assert warriors
        for unit in warriors:
            skip = game.send(f"duel view action {unit['id']} 4")
            assert skip == dict(sent=0, order=[1, i, unit["id"], 4, unit["x"], unit["y"], 0, 0]), skip
            assert collect(receipt, report) == f"duel skip {i} {unit['id']} {unit['x']} {unit['y']}"
    finish(games, receipt, report, 1, 0, "moves")
    if outage:
        expected = {"barrier": 11, "advance": 12, "opening": 12, "production": 7}[outage]
        for i, entries in enumerate(report["recoveries"]):
            entry, = entries
            assert entry["joined"] == expected and entry["worker"] != report["sessions"][i]["joined"]["worker"]


if __name__ == "__main__":
    play(arguments(__doc__), turns, OpeningClient, assigned=True)
