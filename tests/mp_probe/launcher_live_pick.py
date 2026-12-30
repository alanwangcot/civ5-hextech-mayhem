# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""After a genuine CHM pick, require one privately injected movement loss and a silent repair."""
import os

from draft_live import DraftClient
from launcher_live import play
from launcher_live_opening import collect
from online import arguments


def pick(games, receipt, report, outage):
    affected = int(os.environ["CHM_TEST_PICK_DRIFT"])
    assert affected in (0, 1)
    for seat in (affected, 1 - affected):
        game = games[seat]
        before = game.send(f"duel view {seat}")["player"]
        hand = before["draft"]
        slot = 2 - seat
        click = game.send(f"duel view hand pick {slot}")
        assert click["pending"]
        report["clicks"].append(click)
        assert collect(receipt, report) == f"duel draft {seat} pick {hand['round']} {slot} {hand['revision']}"
        after = game.send(f"duel view {seat}")["player"]
        assert after["draft"]["locked"] == hand["slots"][slot-1][0]
        assert not game.send("duel view hand")["pending"]
        if seat == affected:
            # The helper held its pick receipt until the server had compared
            # a new read from this same running game after the correction.
            check, = [v for v in report["checks"][seat] if v["correction"]]
            assert check["settled"] == 1 and check["seat"] == seat and check["correction"] == "moves"
            u = next(u for u in after["units"] if u["type"] == "UNIT_WARRIOR")
            assert check["pickDrift"] == dict(unit=u["id"], x=u["x"], y=u["y"],
                                                before=u["moves"], observed=u["moves"]-1, restored=u["moves"])
    assert not any(v["correction"] for v in report["checks"][1 - affected])
    assert games[0].send("duel view 0")["picks"] == games[1].send("duel view 1")["picks"]


if __name__ == "__main__":
    os.environ.setdefault("CHM_TEST_PICK_DRIFT", "0")
    play(arguments(__doc__), pick, DraftClient, assigned=True)
