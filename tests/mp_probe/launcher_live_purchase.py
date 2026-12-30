# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Use launcher_live_plot's prepared save. Set CHM_TEST_OUTAGE=purchase to lose the first receipt."""
import os
from pathlib import Path

from launcher_live import play
from launcher_live_opening import collect
from online import arguments
from peer import Peer


def callback(game, eui):
    if eui:
        source = (eui / "CityView/CityView.lua").read_bytes()
        body = source[source.index(b"local function SelectionPurchase("):source.index(b"local function AddSelectionItem(")]
        return """
local g_activePlayerID = Game.GetActivePlayer()
local g_activePlayer, IsCiv5BNW = Players[g_activePlayerID], true
local ORDER_TRAIN, ORDER_CONSTRUCT = OrderTypes.ORDER_TRAIN, OrderTypes.ORDER_CONSTRUCT
local function GetHeadSelectedCity() return selected end
local function cityIsCanPurchase(c, ...) return c:IsCanPurchase(...) end
local Network = {SendUpdateCityCitizens=function() end}
""" + body.decode("ascii") + """
local function buy(kind, item, faith)
    SelectionPurchase(kind, item, faith and YieldTypes.YIELD_FAITH or YieldTypes.YIELD_GOLD)
end
"""
    source = (game / "Assets/DLC/Expansion2/UI/InGame/Popups/ProductionPopup.lua").read_text(encoding="utf-8-sig")
    fields = source[source.index("local g_currentCityOwnerID"):source.index("local screenSizeX")]
    body = source[source.index("function GetCurrentCity()"):source.index("function OnCityButton(")]
    return fields + body + """
local function buy(kind, item, faith)
    g_currentCityOwnerID, g_currentCityID = selected:GetOwner(), selected:GetID()
    g_IsProductionMode = false
    local unit = faith and g_PURCHASE_UNIT_FAITH or g_PURCHASE_UNIT_GOLD
    local building = faith and g_PURCHASE_BUILDING_FAITH or g_PURCHASE_BUILDING_GOLD
    ProductionSelected(kind == 0 and unit or building, item)
end
"""


class Shopper(Peer):
    def _launch(self, args, settings):
        game = Path(args[args.index("--game-dir")+1])
        eui = Path(os.environ["CHM_TEST_EUI"]) if self.run.name == "1" and os.getenv("CHM_TEST_EUI") else None
        with (self.run / "peer.lua").open("a", encoding="utf-8") as f:
            f.write("""
do
local selected
local Events = {SpecificCityInfoDirty=function() end, AudioPlay2DSound=function() end}
local CityUpdateTypes, UI = {}, {IsCityScreenViewingMode=function() return false end}
local function OnClose() end
""" + callback(game, eui) + """
local duel = DuelRequest
function DuelRequest(text, state)
    local owner, kind, item = text:match("^duel view faithbuy ([01]) ([01]) (%d+)$")
    if owner then
        selected = Players[tonumber(owner)]:GetCapitalCity()
        buy(tonumber(kind), tonumber(item), true)
        return "[" .. table.concat({Game.ChmProbeOrder(Game.GetActivePlayer())}, ",") .. "]"
    end
    local action, i = text:match("^duel view shop (%a+) ([01])$")
    if not action then return duel(text, state) end
    local owner = tonumber(i)
    selected = Players[owner]:GetCapitalCity()
    local unit, building = GameInfoTypes.UNIT_SCOUT, GameInfoTypes.BUILDING_MONUMENT
    if action == "buy" then
        buy(owner, owner == 0 and unit or building)
        return "[" .. table.concat({Game.ChmProbeOrder(Game.GetActivePlayer())}, ",") .. "]"
    end
    if owner == 1 then
        return string.format("[%d,%d,%d]", building, selected:GetBuildingPurchaseCost(building),
            selected:GetNumRealBuilding(building))
    end
    local count = 0
    for u in Players[owner]:Units() do
        if u:GetUnitType() == unit and u:GetPlot():GetPlotIndex() == selected:Plot():GetPlotIndex() then
            count = count + 1
        end
    end
    return string.format("[%d,%d,%d]", unit, selected:GetUnitPurchaseCost(unit), count)
end
end
""")
        super()._launch(args, settings)


def purchase(games, receipt, report, outage):
    for i, game in enumerate(games):
        before = game.send(f"duel view {i}")
        item, cost, count = game.send(f"duel view shop check {i}")
        city = before["city"]["id"]
        assert cost > 0 and count == 0
        assert not games[1-i].send(f"duel view shop buy {i}")
        assert game.send(f"duel view shop buy {i}") == [0, i, -30, city, i, item, cost, 0]
        assert collect(receipt, report) == f"duel purchase {i} {city} {i} {item} {cost}"
        assert not game.send(f"duel view shop buy {i}")
        after = game.send(f"duel view {i}")
        assert after["gold100"] == before["gold100"] - cost * 100
        assert all(g.send(f"duel view shop check {i}")[2] == 1 for g in games)
        print("Seat", i, "paid", cost, "once for", "monument" if i else "scout")
    if outage == "purchase":
        assert all(len(rows) == 1 and rows[0]["joined"] == 1 for rows in report["recoveries"])


if __name__ == "__main__":
    play(arguments(__doc__), purchase, Shopper, assigned=True)
