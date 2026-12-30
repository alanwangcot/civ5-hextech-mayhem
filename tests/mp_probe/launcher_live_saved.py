# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Keep both games open while the operator stops and reopens a saved match."""
from launcher_live import play, shared_opening
from launcher_live_opening import OpeningClient, collect, opening
from online import arguments


def saved(games, receipt, report, outage):
    opening(games, receipt, report, outage)
    assert games[0].send("turngate click")["held"] == [1, 0, 0, 13]
    assert collect(receipt, report) == "duel complete 0"
    before = [game.send(f"duel view {i}") for i, game in enumerate(games)]
    first = report["sessions"][0]["joined"]
    print("Ready for a complete service stop", flush=True)
    reconnects = [receipt(i, reconnect=True) for i in range(2)]
    assert all(row["joined"] == len(report["decisions"]) for row in reconnects), reconnects
    for key in ("coordinator", "worker"):
        assert reconnects[0][key] == reconnects[1][key] != first[key], reconnects
    assert [game.send(f"duel view {i}") for i, game in enumerate(games)] == before
    assert games[1].send("turngate click")["held"] == [1, 0, 1, 13]
    assert collect(receipt, report) == "duel complete 1"
    shared_opening(1, receipt, report)
    print("The first completion survived. Only the second player ended the turn after restart.", flush=True)


if __name__ == "__main__":
    play(arguments(__doc__), saved, OpeningClient, assigned=True)
