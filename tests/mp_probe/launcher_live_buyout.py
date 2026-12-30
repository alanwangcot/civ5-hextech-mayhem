# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Rome improves a city-state's tile, then Austria buys the city-state and annexes it."""
from functools import partial
import json
import os
from pathlib import Path
import sys
import tempfile

from launcher_live import play
from launcher_live_capture import Player, city
from launcher_live_opening import collect
from online import arguments
from run import DLL


def controls(game, eui):
    popup = (game / "Assets/DLC/Expansion2/UI/InGame/Popups/CityStateDiploPopup.lua").read_bytes()
    start = popup.index(b"function OnBuyoutButtonClicked(")
    buy = b"local " + popup[start:popup.index(b"\nend", start)+4]
    ui = eui if eui else game / "Assets/DLC/Expansion2/UI"
    script = (ui / "InGame/InGame.lua").read_bytes()
    if eui:
        mode = b"AssignInterfaceMode( InterfaceModeTypes.INTERFACEMODE_GIFT_TILE_IMPROVEMENT,"
        start = script.index(b"function()", script.index(mode))
        gift = b"local GiftTileImprovement = " + script[start:script.index(b"\n\tend,", start)+5]
    else:
        start = script.index(b"function GiftTileImprovement(")
        gift = b"local " + script[start:script.index(b"\nend", start)+4]
    return (buy + b"\n" + gift).decode("ascii")


class Buyer(Player):
    def _launch(self, args, settings):
        game = Path(args[args.index("--game-dir")+1])
        eui = Path(os.environ["CHM_TEST_EUI"]) if self.run.name == "1" and os.getenv("CHM_TEST_EUI") else None
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
do
    local g_iMinorCivID, hoverX, hoverY
    local ContextPtr, INTERFACEMODE_SELECTION = nil, 0
    local UIManager = {DequeuePopup=function() end}
    local function GetMouseOverHex() return hoverX, hoverY end
    local function SetInterfaceMode() end
    local GetPlot = Map.GetPlot
    local InterfaceModeTypes = {INTERFACEMODE_SELECTION=0}
    local UI = {GetMouseOverHex=GetMouseOverHex, SetInterfaceMode=SetInterfaceMode,
                GetInterfaceModeValue=function() return g_iMinorCivID end}
""" + controls(game, eui) + """
    local function clicked()
        return "[" .. table.concat({Game.ChmProbeOrder(Game.GetActivePlayer())}, ",") .. "]"
    end
    local function site(c, owner)
        for d = 0, 5 do
            local p = Map.PlotDirection(c:GetX(), c:GetY(), d)
            if p and p:GetOwner() == owner and not p:IsWater() and not p:IsMountain() and p:GetImprovementType() == -1 then
                return p
            end
        end
    end
    local old = DuelRequest
    function DuelRequest(text, state)
        if text == "duel view marriage" then
            for id = GameDefines.MAX_MAJOR_CIVS, GameDefines.MAX_CIV_PLAYERS-1 do
                local minor = Players[id]
                if minor:IsAlive() and minor:IsMinorCiv() then
                    local start = minor:GetStartingPlot()
                    local c = minor:GetCapitalCity() or assert(minor:InitCity(start:GetX(), start:GetY()))
                    for u in minor:Units() do
                        if u:GetUnitType() == GameInfoTypes.UNIT_SETTLER then u:Kill(false, -1) end
                    end
                    local p = site(c, id)
                    if p then
                        p:SetFeatureType(-1, -1)
                        p:SetResourceType(GameInfoTypes.RESOURCE_GOLD, 1, false)
                        for i = 0, 1 do
                            local team = Teams[Players[i]:GetTeam()]
                            team:Meet(minor:GetTeam(), true)
                            team:SetHasTech(GameInfoTypes.TECH_MINING, true, i, false)
                            Players[i]:ChangeGold(5000 - Players[i]:GetGold())
                        end
                        minor:ChangeMinorCivFriendshipWithMajor(0, 200)
                        assert(minor:GetAlly() == 0 and not minor:CanMajorBuyout(0))
                        Game.SetGameTurn(GameDefines.MINOR_CIV_BUYOUT_TURNS)
                        assert(minor:CanMajorBuyout(0), "Seat 0 must be Austria")
                        assert(minor:CanMajorGiftTileImprovementAtPlot(1, p:GetX(), p:GetY()))
                        return string.format('{"turn":%d,"minor":%d,"price":%d,"city":[%d,%d],"site":[%d,%d],"gift":[%d,%d,%d]}',
                            Game.GetGameTurn(), id, minor:GetBuyoutCost(0), c:GetX(), c:GetY(), p:GetX(), p:GetY(),
                            p:GetPlotIndex(), GameInfoTypes.IMPROVEMENT_MINE, minor:GetGiftTileImprovementCost(1))
                    end
                end
            end
            error("No city-state with a free land tile")
        end
        local x, y = text:match("^duel view holding (%d+) (%d+)$")
        if x then
            local p = Map.GetPlot(tonumber(x), tonumber(y))
            return string.format("[%d,%d]", p:GetOwner(), p:GetImprovementType())
        end
        local id = text:match("^duel view buyout (%d+)$")
        if id then
            g_iMinorCivID = tonumber(id)
            OnBuyoutButtonClicked()
            return clicked()
        end
        local target, tx, ty = text:match("^duel view tilegift (%d+) (%d+) (%d+)$")
        if not target then return old(text, state) end
        g_iMinorCivID, hoverX, hoverY = tonumber(target), tonumber(tx), tonumber(ty)
        GiftTileImprovement()
        return clicked()
    end
end
""")
        super()._launch(args, settings)


def prepare(stage):
    folder = Path(tempfile.mkdtemp(prefix="buyout-", dir=stage.parent))
    env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    with Buyer(stage.parent, DLL, folder / "seed", stage / "seed/saves/Probe.Civ5Save", env, "duel") as game:
        for i in (0, 1):
            hand = game.send(f"duel view {i}")["player"]["draft"]
            game.duel_order(f"duel draft {i} pick {hand['round']} {2-i} {hand['revision']}", 0, False)
        game.duel_order("duel prepare", 0, False)
        plan = game.send("duel view marriage")
        (folder / "buyout.json").write_text(json.dumps(plan))
        (folder / "baseline.json").write_text(json.dumps(game.send("state")))
        save = game.send("save")

    turn, minor, price = plan["turn"], plan["minor"], plan["price"]
    tile, improvement, cost = plan["gift"]
    buy = f"duel buyout 0 {minor} {price}"
    gift = f"duel tilegift 1 {minor} {tile} {improvement} {cost}"
    with Buyer(stage.parent, DLL, folder / "check", save, env, "duel") as game:
        before = game.send("duel view 0")
        for refused in (f"duel buyout 0 {minor} {price+5}", f"duel buyout 1 {minor} {price}",
                        f"duel tilegift 1 {minor} {tile} {improvement} {cost+1}",
                        f"duel tilegift 1 {minor} {tile} {improvement+1} {cost}"):
            assert not game.send(refused), refused
        assert game.send("duel view 0") == before
        game.duel_order(buy, turn, False)
        assert not game.send(buy) and not game.send(gift)
        bought = city(game.send("duel view 0"), *plan["city"])
        assert bought["capture"] and not bought["occupied"], bought
        pending = game.send("save")
    # The choice must survive a checkpoint, and the SDK never offers Raze here.
    with Buyer(stage.parent, DLL, folder / "reload", pending, env, "duel") as game:
        assert city(game.send("duel view 0"), *plan["city"])["capture"]
        assert not game.send(f"duel capture 0 {bought['id']} raze")
        game.duel_order(f"duel capture 0 {bought['id']} puppet", turn, False)
        assert not game.send(f"duel capture 0 {bought['id']} annex")
    return folder


def marriage(plan, games, receipt, report, outage):
    turn, minor, price = plan["turn"], plan["minor"], plan["price"]
    gold = [game.send(f"duel view {i}")["gold100"] for i, game in enumerate(games)]

    def held(x, y):
        rows = [game.send(f"duel view holding {x} {y}") for game in games]
        assert rows[0] == rows[1], rows
        return rows[0]

    x, y = plan["site"]
    tile, improvement, cost = plan["gift"]
    click = games[1].send(f"duel view tilegift {minor} {x} {y}")
    assert click == [turn, 1, -86, minor, tile, improvement, cost, 0], click
    assert collect(receipt, report) == f"duel tilegift 1 {minor} {tile} {improvement} {cost}"
    assert held(x, y) == [minor, improvement]
    assert games[1].send("duel view 1")["gold100"] == gold[1] - cost*100

    x, y = plan["city"]
    click = games[0].send(f"duel view buyout {minor}")
    assert click == [turn, 0, -85, minor, price, 0, 0, 0], click
    assert collect(receipt, report) == f"duel buyout 0 {minor} {price}"
    assert held(x, y)[0] == 0
    view = games[0].send("duel view 0")
    bought = city(view, x, y)
    assert view["gold100"] == gold[0] - price*100 and bought["capture"] and not bought["occupied"], bought

    uid = bought["id"]
    click = games[0].send(f"duel view capture {uid} annex")
    assert click == [turn, 0, -28, uid, 0, 0, 0, 0], click
    assert collect(receipt, report) == f"duel capture 0 {uid} annex"
    annexed = city(games[0].send("duel view 0"), x, y)
    assert not annexed["capture"] and not annexed["puppet"], annexed
    if outage == "buyout":
        assert all(len(rows) == 1 and rows[0]["joined"] == 2 for rows in report["recoveries"]), report["recoveries"]


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        args = arguments(__doc__)
        plan = json.loads((args.stage.resolve() / "buyout.json").read_text())
        play(args, partial(marriage, plan), Buyer, assigned=True, continuing=True)
