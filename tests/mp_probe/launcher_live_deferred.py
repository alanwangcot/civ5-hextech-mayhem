# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Draft a round that opened behind an unanswered hand, as after a long absence."""
import json
from pathlib import Path
import sys
import tempfile

from draft_live import DraftClient
from launcher_live import play
from launcher_live_opening import collect
from online import arguments
from run import DLL


class Deferred(DraftClient):
    def _launch(self, args, settings):
        settings.pop("CHM_PROBE_STEP_FAULT", None)
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write("""
do
    local old = DuelRequest
    function DuelRequest(text, state)
        if text ~= "duel view restart" then return old(text, state) end
        Game.SetGameTurn(0)
        return "true"
    end
end
""")
        super()._launch(args, settings)


def prepare(stage):
    folder = Path(tempfile.mkdtemp(prefix="deferred-", dir=stage.parent))
    env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    with Deferred(stage.parent, DLL, folder / "seed", stage / "seed/saves/Probe.Civ5Save", env, "duel") as game:
        game.duel_order("duel prepare", 0, False)
        for turn in range(10):  # Round 2 opens on Quick turn 10.
            for i in (0, 1):
                game.duel_order(f"duel complete {i}", turn, bool(i))
        for i in (0, 1):
            hand = game.send(f"duel view {i}")["player"]["draft"]
            assert hand["round"] == 1 and hand["revision"] == 3 and not hand["locked"], hand
        assert game.send("duel view restart")
        (folder / "baseline.json").write_text(json.dumps(game.send("state")))
        game.send("save")
    return folder


def deferred(games, receipt, report, outage):
    for i, game in enumerate(games):
        # Seat 1 also redraws a card of its second hand.
        for number, action in ((1, "pick"), *(((2, "reroll"),) if i else ()), (2, "pick")):
            hand = game.send(f"duel view {i}")["player"]["draft"]
            assert hand["round"] == number and not hand["locked"], hand
            assert game.send(f"duel view hand {action} 2")["pending"]
            assert collect(receipt, report) == f"duel draft {i} {action} {number} 2 {hand['revision']}"
            assert not game.send("duel view hand")["pending"]
        assert game.send(f"duel view {i}")["player"]["draft"]["locked"]
        print("Seat", i, "picked from both hands", flush=True)
    assert games[0].send("duel view 0")["picks"] == games[1].send("duel view 1")["picks"]


if __name__ == "__main__":
    if sys.argv[1:2] == ["--prepare"]:
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        play(arguments(__doc__), deferred, Deferred, assigned=True)
