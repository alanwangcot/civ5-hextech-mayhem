# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Rome earns a new Warrior while its previous selection remains fortified."""
from launcher_live import play, shared_opening
from launcher_live_feedback import FeedbackClient
from launcher_live_opening import collect
from launcher_live_turns import Player
from online import arguments


class Client(Player, FeedbackClient):
    """Use the actual unit buttons and capture each player's own feedback."""


def exercise(games, receipt, report, outage):
    def click(i, action, expected):
        response = games[i].send("duel view " + action)
        assert response, (i, action)
        actual = collect(receipt, report)
        assert actual == f"duel {expected}", (actual, expected)

    # The same Quick Duel opening as the retail game. Rome's draft awards a
    # Warrior in the capital at T1. Its initial Warrior is still next door.
    for i, (x, y, tech) in enumerate(((8, 8, 1), (27, 14, 7))):
        click(i, f"hand pick {2-i}", f"draft {i} pick 1 {2-i} 3")
        click(i, "action 8192 21", f"found {i} 8192 {x} {y}")
        click(i, "livepopup 8192 construct 28", f"produce {i} 8192 construct 28")
        click(i, f"science tree {tech}", f"research {i} {tech}")
        if i:
            click(i, "posture 16385 MISSION_FORTIFY", "stance 1 16385 7 26 15")
        else:
            click(i, "posture 16385 MISSION_SKIP", "skip 0 16385 7 8")
        click(i, "endnow", f"complete {i}")
    shared_opening(1, receipt, report)
    click(0, "action 16385 4", "skip 0 16385 7 8")
    click(0, "endnow", "complete 0")

    rome = games[1]
    previous = rome.send("duel view posture 1 16385")
    assert previous["waiting"] and previous["fortified"] and not previous["ready"]
    assert rome.send("duel view needs")["ready"] == [24578]
    assert rome.send("duel view action 16385 4") == dict(sent=0, order=[])
    notice, = rome.send("duel view alerts")
    assert "右下角" in notice and not games[0].send("duel view alerts"), notice
    assert rome.send("duel view posture 1 16385") == previous
    assert rome.send("duel view needs")["ready"] == [24578]
    print("Original Warrior", previous, notice, flush=True)

    click(1, "posture 24578 MISSION_SKIP", "skip 1 24578 27 14")
    assert not rome.send("duel view needs")["ready"]
    assert rome.send("duel view action 24578 4") == dict(sent=0, order=[])
    notice, = rome.send("duel view alerts")
    assert "喚醒" in notice and not games[0].send("duel view alerts"), notice
    click(1, "endnow", "complete 1")
    shared_opening(2, receipt, report)
    if outage == "skip":
        assert [[event["joined"] for event in events] for events in report["recoveries"]] == [[14], [14]]


if __name__ == "__main__":
    play(arguments(__doc__), exercise, Client, assigned=True)
