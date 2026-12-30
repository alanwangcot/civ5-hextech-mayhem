# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Sign a friendship, negotiate a luxury sale, then rejoin after settlement."""
import json
from pathlib import Path
import sys
import tempfile

from deal_terms import FRIENDSHIP, GOLD, RESOURCE, both, click, command, deal, offers, relation
from launcher_live import Network, play, shared_opening
from launcher_live_opening import collect
from launcher_live_peace import TradePlayer
from launcher_live_turns import Player
from online import arguments
from run import DLL


class Merchants(TradePlayer, Player):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
do
    local old = DuelRequest
    function DuelRequest(text, state)
        if text == "duel view plantation" then
            Teams[0]:Meet(1, true)
            Players[0]:ChangeNumResourceTotal(GameInfoTypes.RESOURCE_DYE, 1)
            Players[1]:ChangeGold(60)
            assert(Players[0]:GetNumResourceAvailable(GameInfoTypes.RESOURCE_DYE, false) == 1)
            return tostring(GameInfoTypes.RESOURCE_DYE)
        elseif text == "duel view remove plantation" then
            Players[0]:ChangeNumResourceTotal(GameInfoTypes.RESOURCE_DYE, -1)
            return "true"
        elseif text == "duel view dye" then
            return string.format("[%d,%d]", GameInfoTypes.RESOURCE_DYE, Game.GetDealDuration())
        end
        return old(text, state)
    end
end
""")
        super()._launch(args, settings)


def prepare(stage):
    folder = Path(tempfile.mkdtemp(prefix="luxury-", dir=stage.parent))
    with Merchants(stage.parent, DLL, folder / "seed", stage / "seed/saves/Probe.Civ5Save",
                   dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server"), "duel") as game:
        for i in (0, 1):
            hand = game.send(f"duel view {i}")["player"]["draft"]
            game.duel_order(f"duel draft {i} pick {hand['round']} {2-i} {hand['revision']}", 0, False)
        game.duel_order("duel prepare", 0, False)
        friendship = deal(*both(FRIENDSHIP))
        assert not game.send(command(0, "offer", 1, friendship))
        dye = game.send("duel view plantation")

        def sale(gold=30, item=dye, seller=0):
            return deal((RESOURCE, seller, item, 1), (GOLD, 1 - seller, gold))

        offer = command(0, "offer", 1, sale())
        assert not game.send(offer)
        (folder / "baseline.json").write_text(json.dumps(game.send("state")))
        game.send("save")
        game.duel_order(command(0, "offer", 1, friendship), 0, False)
        game.duel_order(command(1, "accept", 0, friendship), 0, False)
        assert not game.send(command(1, "offer", 0, friendship))
        for terms in (sale(seller=1), sale(0), sale(9999), sale(item=9999)):
            assert not game.send(command(0, "offer", 1, terms)), terms
        game.duel_order(offer, 0, False)
        before = game.send("duel view 1")
        assert not game.send(command(1, "accept", 0, sale(31)))
        assert not game.send(command(0, "accept", 1, sale()))
        assert not game.send(command(1, "accept", 0, sale(seller=1)))
        assert game.send("duel view 1") == before
        assert game.send("duel view remove plantation")
        assert not game.send(command(1, "accept", 0, sale()))
        game.duel_order(command(0, "withdraw", 1, sale()), 0, False)
        assert game.send("duel view 1")["gold100"] == before["gold100"]
    return folder


def exercise(games, receipt, report, outage):
    def views():
        return [game.send(f"duel view {i}") for i, game in enumerate(games)]

    dye, turns = games[0].send("duel view dye")
    balances = [view["gold100"] for view in views()]

    friendship = deal(*both(FRIENDSHIP))
    # The same sale, as the seller and as the buyer would write it.
    sell, buy = (deal((RESOURCE, giver, dye, 1), (GOLD, 1 - giver, 30)) for giver in (0, 1))

    def submit(i, action, terms):
        verb = "offer" if action in ("friendship", "buy", "sell") else action
        held = games[i].send("duel view negotiate " + action)
        assert held == click(i, verb, 1-i, terms), (action, held)
        assert collect(receipt, report) == command(i, verb, 1-i, terms)
        assert all(offers(v) == ([[i, 1-i, -1, *terms]] if verb == "offer" else []) for v in views())

    submit(0, "friendship", friendship)
    submit(1, "accept", friendship)
    assert all(relation(v, 1-i)["friends"] for i, v in enumerate(views()))
    submit(1, "buy", buy)
    submit(0, "decline", buy)
    submit(0, "sell", sell)
    assert [v["gold100"] for v in views()] == balances
    submit(1, "accept", sell)
    if outage == "deal":
        # The server restarted after recording the friendship, before anyone heard of it.
        assert all(len(rows) == 1 and rows[0]["joined"] == 2 for rows in report["recoveries"])
    assert [v["gold100"] for v in views()] == [balances[0]+3000, balances[1]-3000]
    for i, game in enumerate(games):
        assert game.send("duel view endnow") == [1, 0, i, 13], game.send("duel view needs")
        assert collect(receipt, report) == f"duel complete {i}"
    shared_opening(1, receipt, report)
    for i, v in enumerate(views()):
        assert [0, 1, turns, *sell] in v["deals"] and v["goods"] == [[dye, 1 - i, i]], (v["deals"], v["goods"])
    print("Both players reached turn 1 with a single 30 gold trade for Dyes until turn", turns)


def test(args, scenario=exercise, client=Merchants):
    stage = args.stage.resolve()
    runs = set(stage.glob("live-games-*"))
    play(args, scenario, client, assigned=True)
    run, = set(stage.glob("live-games-*")) - runs
    report = json.loads((run / "results.json").read_bytes())
    saved, last = report["views"], len(report["decisions"])
    for i in (0, 1):
        with tempfile.TemporaryDirectory(dir=stage) as tmp, Network(args, stage, Path(tmp), i, True) as link:
            assert link.event()["next"] == last + 1
            with client(stage.parent, DLL, Path(tmp) / str(i), Path(tmp) / "Match.Civ5Save",
                        dict(CHM_TEST_LIVE_FRAMES="1"), "duel") as game:
                link.bind(game)
                view = game.send(f"duel view {i}")
                assert link.event()["joined"] == last and view == saved[i]
                print("Rejoined", i, view.get("relations"), view["deals"], view["gold100"])


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        test(arguments(__doc__))
