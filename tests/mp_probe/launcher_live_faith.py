# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Buy two Missionaries and a Pagoda through the ordinary city purchase buttons."""
import json
import os
from pathlib import Path
import sys
import tempfile

from join_ui import faith_preference
from launcher_live import play, shared_opening
from launcher_live_opening import collect
from launcher_live_purchase import Shopper
from online import arguments
from peer import Peer
from run import DLL


class Fixture(Peer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
do
local old = DuelRequest
function DuelRequest(text, state)
    local seat = text:match("^duel view fund ([01])$")
    if not seat then return old(text, state) end
    local p = Players[tonumber(seat)]
    local city = p:GetCapitalCity()
    local unit, building = GameInfoTypes.UNIT_MISSIONARY, GameInfoTypes.BUILDING_PAGODA
    local cost = city:GetUnitFaithPurchaseCost(unit, true)
    local pagoda = city:GetBuildingFaithPurchaseCost(building)
    p:ChangeFaith((seat == "0" and 2*cost or pagoda) - p:GetFaith())
    return string.format("[%d,%d,%d,%d,%d]", city:GetID(), unit, cost, building, pagoda)
end
end
""")
        super()._launch(args, settings)


def prepare(stage):
    # Start from launcher_live_enhancement's two holy cities. Choose Holy
    # Order for seat 0's Missionary discount and Pagodas for seat 1.
    folder = Path(tempfile.mkdtemp(prefix="faithbuy-", dir=stage.parent))
    env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    with Fixture(stage.parent, DLL, folder / "seed", stage / "seed/saves/Probe.Civ5Save", env, "duel") as server:
        for i, (follower, enhancer) in enumerate(((12, 38), (42, 25))):
            view = server.send(f"duel view {i}")
            uid, = [u["id"] for u in view["player"]["units"] if u["type"] == "UNIT_PROPHET"]
            tile = view["religion"]["holy"]
            server.duel_order(f"duel prophet {i} {uid} {tile} enhance", 0, False)
            server.send("duel state")
            server.duel_order(f"duel enhance {i} {i+1} {tile} {follower} {enhancer} 100", 0, False)
            city, unit, cost, building, pagoda = server.send(f"duel view fund {i}")
            assert cost > 0 and pagoda > 0
            before = server.send(f"duel view {i}")
            assert not server.send(f"duel purchase {i} {city} 0 {unit} {cost}")
            assert not server.send(f"duel purchase {i} {city} 0 {unit} {cost+1} faith")
            assert not server.send(f"duel purchase {i} {city+1} 0 {unit} {cost} faith")
            assert not server.send(f"duel purchase {i} {city} 1 {building} {pagoda-1} faith")
            if i == 0:
                assert not server.send(f"duel purchase {i} {city} 1 {building} {pagoda} faith")
            assert server.send(f"duel view {i}") == before
        (folder / "baseline.json").write_text(json.dumps(server.send("state")))
        server.send("save")
        server.duel_order(f"duel purchase 1 {city} 1 {building} {pagoda} faith", 0, False)
        assert not server.send(f"duel purchase 1 {city} 0 {unit} {cost} faith")
        assert not server.send(f"duel autofaith 1 2 {building} 0 0")
        assert not server.send(f"duel autofaith 0 3 {unit} 1 0")
        server.duel_order(f"duel autofaith 0 3 {unit} 0 0", 0, False)
        assert not server.send(f"duel autofaith 0 3 {unit} 0 0")
        server.duel_order("duel complete 0", 0, False)
        server.duel_order("duel complete 1", 0, True)
        after = server.send("duel view 0")
        assert after["faithPurchase"] == [3, unit]
        assert sum(u["type"] == "UNIT_MISSIONARY" for u in after["player"]["units"]) == 1
    return folder


class FaithShopper(Shopper):
    def _launch(self, args, settings):
        settings.pop("CHM_PROBE_STEP_FAULT", None)
        game = Path(args[args.index("--game-dir") + 1])
        eui = os.getenv("CHM_TEST_EUI") if self.run.name == "1" else None
        source = faith_preference(game, Path(eui) if eui else None).decode("utf-8-sig")
        click = next(line for line in source.splitlines() if "Network.SendFaithPurchase(" in line)
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
do
local old = DuelRequest
function DuelRequest(text, state)
    local kind, item = text:match("^duel view preference (%d+) (%d+)$")
    if kind then
        local v1, v2 = tonumber(kind), tonumber(item)
        """ + click + """
        return "[" .. table.concat({Game.ChmProbeOrder(Game.GetActivePlayer())}, ",") .. "]"
    end
    local i = text:match("^duel view faithshop ([01])$")
    if not i then return old(text, state) end
    local p = Players[tonumber(i)]
    local c = p:GetCapitalCity()
    local unit, building = GameInfoTypes.UNIT_MISSIONARY, GameInfoTypes.BUILDING_PAGODA
    local units, dest = {}, "null"
    for u in p:Units() do
        if u:GetUnitType() == unit then
            units[#units+1] = string.format("[%d,%d,%d,%d,%d]", u:GetID(), u:GetReligion(),
                u:GetSpreadsLeft(), u:GetMoves(), u:GetPlot():GetPlotIndex())
            if u:IsReadyToMove() then
                for d = 0, 5 do
                    local tile = Map.PlotDirection(u:GetX(), u:GetY(), d)
                    if tile and not tile:IsWater() and not tile:IsUnit() and u:CanMoveThrough(tile) then
                        dest = string.format("[%d,%d,%d]", tile:GetX(), tile:GetY(), tile:GetPlotIndex())
                        break
                    end
                end
            end
        end
    end
    return string.format('{"unit":%d,"price":%d,"base":%d,"units":[%s],"dest":%s,"building":%d,"cost":%d,"count":%d}',
        unit, c:GetUnitFaithPurchaseCost(unit, true), c:GetUnitFaithPurchaseCost(unit, false),
        table.concat(units, ","), dest, building, c:GetBuildingFaithPurchaseCost(building), c:GetNumRealBuilding(building))
end
end
""")
        super()._launch(args, settings)


def exercise(games, receipt, report, outage):
    def purchase(i, kind, turn):
        game = games[i]
        before = game.send(f"duel view {i}")
        city = before["city"]["id"]
        shop = game.send(f"duel view faithshop {i}")
        item, price = (shop["building"], shop["cost"]) if kind else (shop["unit"], shop["price"])
        assert price > 0 and before["faith"] >= price, (before["faith"], shop)
        order = f"duel view faithbuy {i} {kind} {item}"
        assert not games[1-i].send(order)
        click = game.send(order)
        assert click == [turn, i, -44, city, kind, item, price, 0], click
        report["clicks"].append(click)
        assert collect(receipt, report) == f"duel purchase {i} {city} {kind} {item} {price} faith"
        after = game.send(f"duel view {i}")
        assert after["faith"] == before["faith"] - price and after["gold100"] == before["gold100"]
        update = game.send(f"duel view faithshop {i}")
        assert update == games[1-i].send(f"duel view faithshop {i}")
        if kind:
            assert update["count"] == 1 and shop["count"] == 0
        else:
            assert shop["base"] > price == update["price"], (shop, update)
            assert len(update["units"]) == len(shop["units"])+1
            new, = [u for u in update["units"] if u not in shop["units"]]
            assert new[1:] == [before["religion"]["id"], 2, 0, before["religion"]["holy"]], new
        # The unit occupies the city. The building is already complete.
        assert not game.send(order)
        print("Seat", i, "paid", price, "faith", before["faith"], "->", after["faith"], update, flush=True)
        return update

    def preference(i, kind, item):
        before = games[i].send(f"duel view {i}")
        previous = before["faithPurchase"]
        click = games[i].send(f"duel view preference {kind} {item}")
        assert click == [0, i, -69, kind, item, *previous, 0], click
        assert collect(receipt, report) == f"duel autofaith {i} {kind} {item} {previous[0]} {previous[1]}"
        assert games[i].send(f"duel view {i}") == dict(before, faithPurchase=[kind, item])

    first = purchase(0, 0, 0)
    if outage == "purchase":
        assert all(len(rows) == 1 and rows[0]["joined"] == 1 for rows in report["recoveries"])
    preference(0, 1, 0)
    preference(0, 0, 0)
    preference(1, 2, games[1].send("duel view faithshop 1")["building"])
    # Completing the only eligible building stops the plan on the next update.
    purchase(1, 1, 0)
    for i, game in enumerate(games):
        assert game.send(f"duel view can end {i}")
        assert game.send("turngate click")["held"] == [1, 0, i, 13]
        assert collect(receipt, report) == f"duel complete {i}"
    shared_opening(1, receipt, report)
    assert games[1].send("duel view faithshop 1")["count"] == 1
    assert games[1].send("duel view 1")["faithPurchase"] == [0, 0]
    current = games[0].send("duel view faithshop 0")
    uid, _, _, moves, _ = current["units"][0]
    assert uid == first["units"][0][0] and moves > 0 and current["dest"], current
    x, y, tile = current["dest"]
    move = games[0].send(f"duel click {uid} {x} {y}")
    assert move == dict(sent=0, order=[1, 0, uid, 0, x, y, 0, 0]), move
    assert collect(receipt, report).startswith("duel steps ")
    later = purchase(0, 0, 1)
    assert next(u for u in later["units"] if u[0] == uid)[4] == tile
    assert later["price"] == first["price"]


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        play(arguments(__doc__), exercise, FaithShopper, assigned=True)
