# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Civ V plays an absent player's seat beside city-states. Every copy repeats what its AI pledges to them."""
import json
from pathlib import Path
import sys
import tempfile

from deal_terms import INCOME, command, deal, offers
from launcher_live import play, shared_opening
from launcher_live_opening import collect
from launcher_live_tribute import Tribute
from launcher_retail import companion
from online import arguments
from promotion_live import PromotionPlayer
from run import DLL


class Standin(Tribute, PromotionPlayer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
do
    local old = DuelRequest
    function DuelRequest(text, state)
        local id = tonumber(text:match("^duel view stand (%d+)$"))
        if id then
            local city = Players[id]:GetCapitalCity()
            for i = 0, 1 do Players[i]:SetFaith(0) end
            Teams[0]:Meet(1, true)
            for _ = 1, 8 do
                Players[1]:InitUnit(GameInfoTypes.UNIT_MODERN_ARMOR, city:GetX(), city:GetY()):JumpToNearestValidPlot()
            end
            return "true"
        elseif text == "duel view ties" then
            local rows = {}
            for id = GameDefines.MAX_MAJOR_CIVS, GameDefines.MAX_CIV_PLAYERS-1 do
                local minor = Players[id]
                if minor:IsAlive() and minor:IsMinorCiv() and Teams[1]:IsHasMet(minor:GetTeam()) then
                    rows[#rows+1] = string.format("[%d,%d,%s]", id, minor:GetMinorCivFriendshipWithMajor(1),
                        tostring(minor:IsProtectedByMajor(1)))
                end
            end
            return "[" .. table.concat(rows, ",") .. "]"
        end
        return old(text, state)
    end
end
""")
        super()._launch(args, settings)


def prepare(stage):
    folder = Path(tempfile.mkdtemp(prefix="standin-", dir=stage.parent))
    with Standin(stage.parent, DLL, folder / "seed", stage / "seed/saves/Probe.Civ5Save",
                 dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server"), "duel") as game:
        for i in (0, 1):
            hand = game.send(f"duel view {i}")["player"]["draft"]
            game.duel_order(f"duel draft {i} pick {hand['round']} {2-i} {hand['revision']}", 0, False)
        game.duel_order("duel prepare", 0, False)
        minor, *_ = game.send("duel view settle")
        assert game.send(f"duel view minor {minor} meet") and game.send(f"duel view minor {minor} grow")
        assert game.send(f"duel view stand {minor}")
        game.duel_order(command(0, "offer", 1, deal((INCOME, 0, 1))), 0, False)
        game.duel_order("duel regent 1 1 0", 0, False)
        (folder / "baseline.json").write_text(json.dumps(game.send("state")))
        game.send("save")
    return folder


def exercise(games, receipt, report, outage):
    for i in (0, 1):  # Civ V takes over on the next turn.
        for order in companion(games[i], i, 0):
            assert collect(receipt, report) == order
    assert offers(games[0].send("duel view 0"))
    for turn in range(1, 5):
        shared_opening(turn, receipt, report)
        ties, copy = [game.send("duel view ties") for game in games]
        assert ties == copy, (turn, ties, copy)
        assert not offers(games[0].send("duel view 0")), "The AI leaves the offer open"
        print(turn, ties, flush=True)
        # Nobody plays seat 1. Its receipt comes whenever its game is ready.
        waiting = {"duel complete 1"}
        for order in companion(games[0], 0, turn):
            waiting.add(order)
            while order in waiting:
                waiting.remove(collect(receipt, report))
        while waiting:
            waiting.remove(collect(receipt, report))
    # Read the games only when the AI has played its turn. Before that it owns the seat.
    shared_opening(5, receipt, report)
    assert collect(receipt, report) == "duel complete 1"
    assert any(protected for *_, protected in ties), "No pledge"


if __name__ == "__main__":
    if sys.argv[1:2] == ["--prepare"]:
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        play(arguments(__doc__), exercise, Standin, assigned=True)
