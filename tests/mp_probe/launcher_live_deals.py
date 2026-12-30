# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Trade iron and gold per turn for a luxury without a friendship, then rejoin."""
import json
import os
from pathlib import Path
import sys
import tempfile

from deal_terms import GOLD, INCOME, RESOURCE, click, command, deal, offers
from launcher_live import shared_opening
from launcher_live_luxury import Merchants, test
from launcher_live_opening import collect
from online import arguments
from run import DLL


class Traders(Merchants):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
do
    local old = DuelRequest
    function DuelRequest(text, state)
        local change = text:match("^duel view iron (%-?%d+)$")
        if change then
            Players[1]:ChangeNumResourceTotal(GameInfoTypes.RESOURCE_IRON, tonumber(change))
            return tostring(Players[1]:GetNumResourceAvailable(GameInfoTypes.RESOURCE_IRON, false))
        elseif text == "duel view market" then
            return string.format("[%d,%d,%d,%d,%d,%d]", GameInfoTypes.RESOURCE_IRON, GameInfoTypes.RESOURCE_DYE,
                Game.GetDealDuration(), Players[1]:CalculateGoldRate(),
                Players[0]:GetGoldPerTurnFromDiplomacy(), Players[1]:GetGoldPerTurnFromDiplomacy())
        end
        return old(text, state)
    end
end
""")
        super()._launch(args, settings)


def swap(dye, iron, count, rate, proposer=0, *more):
    # Seat 0 owns the Dyes. Seat 1 gives the iron and the payments.
    return deal((RESOURCE, proposer, dye, 1), (RESOURCE, 1 - proposer, iron, count), (INCOME, 1 - proposer, rate), *more)


def prepare(stage):
    folder = Path(tempfile.mkdtemp(prefix="deals-", dir=stage.parent))
    with Traders(stage.parent, DLL, folder / "seed", stage / "seed/saves/Probe.Civ5Save",
                 dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server"), "duel") as game:
        for i in (0, 1):
            hand = game.send(f"duel view {i}")["player"]["draft"]
            game.duel_order(f"duel draft {i} pick {hand['round']} {2-i} {hand['revision']}", 0, False)
        game.duel_order("duel prepare", 0, False)
        game.send("duel view plantation")
        assert game.send("duel view iron 2") == 2
        (folder / "baseline.json").write_text(json.dumps(game.send("state")))
        game.send("save")

        iron, dye, _, income, *_ = game.send("duel view market")
        assert income > 0
        terms = swap(dye, iron, 2, 1)
        for wrong in (swap(dye, iron, 3, 1),                        # More than seat 1 owns
                      swap(dye, iron, 2, income + 1),               # More than it earns
                      swap(dye, iron, 2, 1, 0, (GOLD, 1, 10)),      # No friendship yet
                      swap(dye, iron, 1, 1, 0, (RESOURCE, 1, 127, 1)),  # No such resource
                      deal((RESOURCE, 0, dye, 2)),                  # A second copy is worth nothing
                      deal((RESOURCE, 1, dye, 1)),                  # Seat 1 has none
                      terms[4:] + terms[:4], terms + terms[-4:],    # Out of order, repeated
                      terms[:-1], [0] * 4, []):
            assert not game.send(command(0, "offer", 1, wrong)), wrong
        game.duel_order(command(0, "offer", 1, terms), 0, False)
        for owner, action, answer in ((1, "accept", swap(dye, iron, 1, 1)),  # Altered
                                      (0, "accept", terms), (1, "withdraw", terms), (1, "offer", terms)):
            assert not game.send(command(owner, action, 1 - owner, answer)), action

        # One stale term must hold back the luxury and the income as well.
        assert game.send("duel view iron -1") == 1
        before = game.send("duel view 1")
        assert before["deals"] == [[0, 1, -1, *terms]]
        assert not game.send(command(1, "accept", 0, terms))
        assert game.send("duel view 1") == before
        assert game.send("duel view market")[4:] == [0, 0]
        game.duel_order(command(1, "decline", 0, terms), 0, False)
        assert "deals" not in game.send("duel view 1")
    return folder


def exercise(games, receipt, report, outage):
    def rows(name="deals"):
        return [game.send(f"duel view {i}").get(name, []) for i, game in enumerate(games)]

    iron, dye, duration, income, *_ = games[0].send("duel view market")
    # Stock starts at five of each and clips to what is available. EUI adds one.
    count, rate = 2, min(5, income)
    stock = swap(dye, iron, count, rate)
    if os.getenv("CHM_TEST_EUI"):
        count = rate = 1
    counter = swap(dye, iron, count, rate, 1)

    def submit(i, action, terms):
        verb = "offer" if action in ("exchange", "gift") else action
        held = games[i].send("duel view negotiate " + action)
        assert held == click(i, verb, 1-i, terms), (action, held)
        assert collect(receipt, report) == command(i, verb, 1-i, terms)
        if verb != "accept":
            assert rows() == ([[[i, 1-i, -1, *terms]]] * 2 if verb == "offer" else [[], []]), rows()

    # A player can ask for something or give it without a return.
    ask = deal((RESOURCE, 1, iron, 2))
    submit(0, "gift", ask)
    submit(1, "decline", ask)
    submit(0, "exchange", stock)
    submit(1, "decline", stock)
    submit(0, "exchange", stock)
    submit(0, "withdraw", stock)
    submit(1, "exchange", counter)
    submit(0, "accept", counter)
    assert rows() == [[[1, 0, duration, *counter]]] * 2, rows()
    assert rows("goods") == [sorted([[dye, 1 - i, i], [iron, i * count, (1 - i) * count]]) for i in (0, 1)], rows("goods")
    if outage == "deal":
        assert all(len(found) == 1 and found[0]["joined"] == 8 for found in report["recoveries"])
    for game in games:
        assert game.send("duel view market")[4:] == [rate, -rate]
    for i, game in enumerate(games):
        assert game.send("duel view endnow") == [1, 0, i, 13], game.send("duel view needs")
        assert collect(receipt, report) == f"duel complete {i}"
    shared_opening(1, receipt, report)
    print("Both players reached turn 1 trading", count, "iron and", rate, "gold per turn for Dyes")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        test(arguments(__doc__), exercise, Traders)
