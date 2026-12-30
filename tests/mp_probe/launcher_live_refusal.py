# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""A click from an old CHM hand must unlock only that popup and allow a fresh pick."""
from draft_live import DraftClient
from launcher_live import play
from launcher_live_opening import collect
from online import arguments


def retry(games, receipt, report, outage):
    actor = games[0]
    hand = actor.send("duel view 0")["player"]["draft"]
    assert actor.send("duel view hand reroll 2")["pending"]
    assert collect(receipt, report) == f"duel draft 0 reroll {hand['round']} 2 {hand['revision']}"
    before = [g.send(f"duel view {i}") for i, g in enumerate(games)]
    live = before[0]["player"]["draft"]
    assert live["revision"] > hand["revision"]
    # The same Lua callback still has the old displayed offer. The authority
    # must decline it without consuming a pick, a journal entry or a draw.
    assert actor.send("duel view hand previous 2")["pending"]
    reply = receipt(0)
    assert reply == dict(refused="choice", turn=0, settled=1), reply
    ui = actor.send("duel view hand")
    assert not ui["pending"] and ui["notice"] == "REJECTED", ui
    assert ui["events"][-1] == [0, 1171, hand["round"], 2, hand["revision"], 0, False], ui
    assert not games[1].send("duel view hand")["events"]
    assert [g.send(f"duel view {i}") for i, g in enumerate(games)] == before
    report.update(refusal=reply, ui=ui)
    assert actor.send("duel view hand pick 2")["pending"]
    assert collect(receipt, report) == f"duel draft 0 pick {live['round']} 2 {live['revision']}"
    assert actor.send("duel view 0")["player"]["draft"]["locked"] == live["slots"][1][0]
    assert actor.send("duel view hand")["events"][-1][-1] is True


if __name__ == "__main__":
    play(arguments(__doc__), retry, DraftClient, assigned=True)
