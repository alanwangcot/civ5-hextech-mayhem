# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Exercise the native Long Count popup across two cycles and a lost confirmation."""
import json
from pathlib import Path
import sys
import tempfile

from launcher_live import play, shared_opening
from launcher_live_limit import Player, prepare_turn
from launcher_live_opening import collect
from launcher_retail import finish_turn
from online import arguments
from peer import Peer
from run import DLL


class Maya(Peer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
do
local old = DuelRequest
function DuelRequest(text, state)
    if text == "duel view theology" then
        local p = Players[0]
        assert(p:GetCivilizationType() == GameInfoTypes.CIVILIZATION_MAYA)
        Teams[p:GetTeam()]:SetHasTech(GameInfoTypes.TECH_THEOLOGY, true, 0, false)
        return tostring(p:IsUsingMayaCalendar())
    end
    return old(text, state)
end
end
""")
        super()._launch(args, settings)


def prepare(stage):
    folder = Path(tempfile.mkdtemp(prefix="maya-", dir=stage.parent))
    env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    with Maya(stage.parent, DLL, folder / "seed", stage / "seed/saves/Probe.Civ5Save", env, "duel") as server:
        # Grant the prerequisite, never the bonus or the chosen Great Person.
        assert server.send("duel view theology")
        assert not server.send("duel view 0")["maya"]["remaining"]
        assert "maya" not in server.send("duel view 1")
        for i in (0, 1):
            assert not server.send(f"duel greatperson {i} 4 1 maya")
        (folder / "baseline.json").write_text(json.dumps(server.send("state")))
        server.send("save")
    return folder


def cycles(games, receipt, report, outage):
    choices = []
    for turn in range(50):
        if turn:
            shared_opening(turn, receipt, report)
        for i, game in enumerate(games):
            before = game.send(f"duel view {i}").get("maya")
            due = before and before["remaining"]
            if due:
                assert i == 0 and not game.send("duel view can end 0")
                assert not game.send("duel view person 4")
            prepare_turn(game, i, turn, receipt, report)
            if due:
                after = game.send("duel view 0")["maya"]
                assert not after["remaining"] and len(after["chosen"]) == len(choices) + 1
                assert all(choice in after["chosen"] for choice in choices)
                choices = after["chosen"]
                assert all(cycle > 0 for _, cycle in choices)
                print("Long Count", turn, choices, flush=True)
            for expected in finish_turn(game, i, turn):
                assert collect(receipt, report) == expected
        if len(choices) == 2:
            shared_opening(turn+1, receipt, report)
            assert games[0].send("duel view 0")["maya"]["chosen"] == choices
            assert choices[0][0] != choices[1][0] and choices[0][1] != choices[1][1]
            if outage == "greatperson":
                assert all(len(events) == 1 for events in report["recoveries"])
            return
    raise AssertionError("Expected two Long Count choices")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        play(arguments(__doc__), cycles, Player, assigned=True)
