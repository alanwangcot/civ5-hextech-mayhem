# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Fight, buy and lose units around a checkpoint while the match is interrupted.

tests/ledger_from_website.py starts the website and the match service. It crashes the
game or sets the match aside when this script leaves a request in CHM_TEST_REQUESTS.
"""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import tempfile
from time import monotonic, sleep

from launcher_live import Network
from launcher_live_purchase import callback
from launcher_live_rules import RulesPlayer
from online import arguments
from run import DLL
import website_match
from website_match import SiteTable, post

SHOP = ("UNIT_SCOUT", "UNIT_WORKER", "BUILDING_MONUMENT", "BUILDING_SHRINE", "BUILDING_GRANARY")


class LedgerPlayer(RulesPlayer):
    def _launch(self, args, settings):
        game = Path(args[args.index("--game-dir") + 1])
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write("""
do
local selected
local Events = {SpecificCityInfoDirty=function() end, AudioPlay2DSound=function() end}
local CityUpdateTypes, UI = {}, {IsCityScreenViewingMode=function() return false end}
local function OnClose() end
""" + callback(game, None) + """
-- The production menu defines both names again later.
local select, current = ProductionSelected, GetCurrentCity
local previous = DuelRequest
function DuelRequest(text, state)
    local name = text:match("^duel view ledger buy ([%u_]+)$")
    if not name then return previous(text, state) end
    local item, unit = GameInfoTypes[name], name:sub(1, 5) == "UNIT_"
    selected = Players[Game.GetActivePlayer()]:GetCapitalCity()
    if not selected:IsCanPurchase(true, true, unit and item or -1, unit and -1 or item, -1, YieldTypes.YIELD_GOLD) then
        return "false"
    end
    local menu, city = ProductionSelected, GetCurrentCity
    ProductionSelected, GetCurrentCity = select, current
    buy(unit and 0 or 1, item)
    ProductionSelected, GetCurrentCity = menu, city
    return "[" .. table.concat({Game.ChmProbeOrder(Game.GetActivePlayer())}, ",") .. "]"
end
end
""")
        super()._launch(args, settings)


def distance(a, b):
    (q, r), (s, t) = ((x - (y - y % 2) // 2, y) for x, y in (a, b))
    return max(abs(q - s), abs(r - t), abs(q + r - s - t))


class Ledger(SiteTable):
    def interrupt(self, kind):
        """Both players quit, the match stops and continues, and both load it again."""
        self.stack.close()
        self.request(kind)
        folder = Path(tempfile.mkdtemp(prefix=f"after-{kind}-", dir=self.run))
        # The room opens a moment after the match has started again.
        until = monotonic() + 30
        while not all(rows := [post("follow", token=token, ready=True)["invitation"] for token in self.tokens]):
            assert monotonic() < until, rows
            sleep(.2)
        for i, invitation in enumerate(rows):
            (folder / f"seat{i}.chmjoin").write_text(json.dumps(invitation))
        settings = dict(os.environ, RUNTIME_DIRECTORY=str(folder), CHM_INVITE_PORT="1")
        self.report = dict(decisions=[], openings=[], checks=[[], []], recoveries=[[], []])
        for i in (0, 1):
            link = self.stack.enter_context(Network(self.args, self.args.stage, folder / f"net{i}", i, True, env=settings))
            info = link.event()
            game = self.stack.enter_context(LedgerPlayer(self.args.stage.parent, DLL, folder / f"game{i}",
                                                         link.folder / "Match.Civ5Save", dict(CHM_TEST_LIVE_FRAMES="1"), "duel"))
            link.bind(game)
            self.games[info["seat"]], self.links[info["seat"]] = game, link
            self.report["initialSequence"] = info["next"] - 1
            game.send("state")  # The SDK starts its own frames after a first command.
        # The turn they left opens again once both games have loaded it.
        for seat in (0, 1):
            event = self.receipt(seat)
            assert event.get("opened") == info["turn"], event
        print("Both players are back on turn", info["turn"], flush=True)

    def fight(self, turn, most):
        """Up to this many attacks by each player on a neighbour."""
        for seat, game in enumerate(self.games):
            tired = set()
            for _ in range(most):
                player = game.send(f"duel view {seat}")["player"]
                pair = next(((u, key, foe) for u in player["units"] if u["type"] == "UNIT_WARRIOR" and u["moves"] > 0
                             and u["id"] not in tired and u["hp"] > 45
                             for key, foe in player["hostiles"].items()
                             if key.startswith(f"{1-seat}-") and distance((u["x"], u["y"]), foe[1:3]) == 1), None)
                if not pair:
                    break
                unit, key, foe = pair
                tired.add(unit["id"])
                click = game.send(f"duel click {unit['id']} {foe[1]} {foe[2]}")
                assert click["order"][:4] == [turn, seat, unit["id"], -22], click
                assert self.collect().startswith("duel steps ")
                print("Turn", turn, "seat", seat, "attacked", key, flush=True)

    def shop(self, turn):
        for name in SHOP:
            if order := self.games[0].send("duel view ledger buy " + name):
                assert self.collect().startswith("duel purchase 0 "), order
                print("Turn", turn, "bought", name, flush=True)
                return

    def request(self, kind):
        folder = Path(os.environ["CHM_TEST_REQUESTS"])
        (folder / "new").write_text(kind)
        (folder / "new").replace(folder / kind)
        until = monotonic() + 70
        while not (folder / (kind + ".done")).exists():
            assert monotonic() < until, kind
            sleep(.2)
        print("Continuing after", kind, flush=True)


def main():
    args = arguments(__doc__)
    args.stage = args.stage.resolve()
    website_match.RulesPlayer = LedgerPlayer
    with ExitStack() as stack:
        table = Ledger(args, stack, Path(tempfile.mkdtemp(prefix="ledger-", dir=args.stage)))
        table.gather(1)
        for turn in range(13):
            table.opening(turn)
            table.play(turn, end=False)
            if turn in (1, 6, 10, 11):
                table.shop(turn)
            table.fight(turn, {2: 1, 9: 1, 10: 2, 11: 2, 12: 1}.get(turn, 0))
            if turn == 10:
                table.interrupt("crash")
                table.fight(turn, 1)
            if turn == 11:
                table.interrupt("aside")
                table.fight(turn, 1)
            if turn < 12:
                table.play(turn)
        table.say(0, "/ff")
        until = monotonic() + 30
        while "over" not in (event := table.receipt(0)):
            assert monotonic() < until, event
        print("Over", event, flush=True)


if __name__ == "__main__":
    main()
