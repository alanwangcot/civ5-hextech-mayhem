# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""The game core fails halfway through a move. The match goes back to before it and goes on in the same games.

Run with CHM_TEST_OUTAGE=undo, which spoils the first move after the game core has made it.
"""
from launcher_live import play, shared_opening
from launcher_live_feedback import FeedbackClient
from launcher_live_opening import OpeningClient, collect, opening
from online import arguments


class Player(OpeningClient, FeedbackClient):
    pass


def undo(games, receipt, report, outage):
    assert outage == "undo"
    opening(games, receipt, report, None)
    for i, game in enumerate(games):
        assert game.send("turngate click")["held"] == [1, 0, i, 13]
        assert collect(receipt, report) == f"duel complete {i}"
    shared_opening(1, receipt, report)

    def units():
        return [(u["id"], u["x"], u["y"], u["moves"]) for u in games[0].send("duel view 0")["player"]["units"]]

    before = units()
    options = games[0].send("duel choices")
    first = options[0]
    second = next(c for c in options if (c["toX"], c["toY"]) != (first["toX"], first["toY"]))

    def push(choice):
        order = games[0].send("duel push {unit} {toX} {toY}".format(**choice))["order"]
        assert order[2] == choice["unit"], order

    push(first)
    # The restarted server closes the click without the move, in both games.
    assert collect(receipt, report) == "duel cancel"
    assert units() == before, "The failed move stayed"
    push(first)
    assert collect(receipt, report) == "duel cancel"
    print("The player reads", games[0].send("duel view alerts"), flush=True)
    push(second)
    moved = collect(receipt, report).split()
    assert moved[1] == "steps" and moved[8:10] == [str(second["toX"]), str(second["toY"])], moved
    assert units() != before
    assert [len(rows) for rows in report["recoveries"]] == [1, 1], "Each helper reconnects once"
    print("The failed move was undone and refused, the next one counted", flush=True)


if __name__ == "__main__":
    play(arguments(__doc__), undo, Player, assigned=True)
