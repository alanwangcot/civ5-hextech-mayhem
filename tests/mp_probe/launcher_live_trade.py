# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Dispatch a caravan through the BNW chooser and return to the assigned seat."""
import json
import os
from pathlib import Path
import sys
import tempfile

from launcher_live import Network, play, shared_opening
from launcher_live_opening import collect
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
    local p = Players[0]
    local team, cap = Teams[p:GetTeam()], p:GetCapitalCity()
    if text == "duel view caravan" then
        local caravan = p:InitUnit(GameInfoTypes.UNIT_CARAVAN, cap:GetX(), cap:GetY())
        return string.format("[%d,%d,%d,%d,%d]", caravan:GetID(), cap:Plot():GetPlotIndex(),
            Players[22]:GetCapitalCity():Plot():GetPlotIndex(), Players[24]:GetCapitalCity():Plot():GetPlotIndex(),
            p:GetNumInternationalTradeRoutesAvailable())
    end
    if text == "duel view husbandry" then
        team:SetHasTech(GameInfoTypes.TECH_ANIMAL_HUSBANDRY, true, 0, false)
        return tostring(p:GetNumInternationalTradeRoutesAvailable())
    end
    if text == "duel view contact" then
        for _, i in ipairs{22, 24} do
            team:Meet(Players[i]:GetTeam(), true)
            Players[i]:GetCapitalCity():Plot():SetRevealed(p:GetTeam(), true)
        end
        return "true"
    end
    return old(text, state)
end
end
""")
        super()._launch(args, settings)


def prepare(stage):
    folder = Path(tempfile.mkdtemp(prefix="caravan-", dir=stage.parent))
    env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    with Fixture(stage.parent, DLL, folder / "seed", stage / "seed/saves/Probe.Civ5Save", env, "duel") as server:
        for i in (0, 1):
            player = server.send(f"duel view {i}")["player"]
            hand = player["draft"]
            server.duel_order(f"duel draft {i} pick {hand['round']} {2-i} {hand['revision']}", 0, False)
        server.duel_order("duel prepare", 0, False)
        uid, home, dest, other, slots = server.send("duel view caravan")
        command = f"duel traderoute 0 {uid} {home} {dest} 0"
        assert slots == 0 and server.send("duel view husbandry") == 1
        assert not server.send(command)  # City-state still unknown.
        assert server.send("duel view contact")
        before = server.send("duel view 0")
        for seat, origin, target, kind in ((1, home, dest, 0), (0, home+1, dest, 0), (0, home, home, 0),
                                          (0, home, dest, 1), (0, home, dest, 3)):
            assert not server.send(f"duel traderoute {seat} {uid} {origin} {target} {kind}")
        assert server.send("duel view 0") == before
        (folder / "baseline.json").write_text(json.dumps(server.send("state")))
        server.send("save")

        # The staged game has one unit. Only the disposable verifier adds a
        # second one to try spending the same slot on another valid city.
        spare = server.send("duel view caravan")[0]
        server.duel_order(command, 0, False)
        server.send("duel state")  # Settle the delayed removal as the live authority does.
        current = server.send("duel view 0")
        assert not server.send(command)
        assert not server.send(f"duel traderoute 0 {spare} {home} {other} 0")
        assert server.send("duel view 0") == current and len(current["routes"]) == 1, current
    return folder


class Player(Peer):
    def _launch(self, args, settings):
        # EUI uses the BNW destination chooser as well.
        source = Path(args[args.index("--game-dir")+1]) / "Assets/DLC/Expansion2/UI/InGame"
        panel = source / "WorldView/UnitPanel.lua"
        if os.getenv("CHM_TEST_EUI"):
            panel = Path(os.environ["CHM_TEST_EUI"]) / "UnitPanel/UnitPanel.lua"
        buttons = panel.read_text(encoding="utf-8-sig")
        first = buttons.index("function OnUnitActionClicked(")
        button = buttons[first:buttons.index("\nend", first)+4]
        popup = (source / "Popups/ChooseInternationalTradeRoutePopup.lua").read_text(encoding="utf-8-sig")
        callbacks = popup[popup.index("function SelectTradeDestinationChoice("):popup.index("Controls.ConfirmYes:RegisterCallback")]
        home = (source / "Popups/ChooseTradeUnitNewHome.lua").read_text(encoding="utf-8-sig")
        change = home[home.index("function SelectNewHome("):home.index("Controls.ConfirmYes:RegisterCallback")]
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
do
local old = DuelRequest
function DuelRequest(text, state)
    if text == "duel view cargo net" then return tostring(Players[0]:CalculateGoldRateTimes100()) end
    local tile = text:match("^duel view cargo income (%d+)$")
    if text == "duel view caravan income" or tile then
        local c = tile and Map.GetPlotByIndex(tonumber(tile)):GetPlotCity() or Players[0]:GetCapitalCity()
        local gold = YieldTypes.YIELD_GOLD
        return tostring(c:GetYieldRateTimes100(gold, false) - c:GetYieldRateTimes100(gold, true))
    end
    local kind, uid = text:match("^duel view send (%a+) (%d+)$")
    if kind ~= "caravan" and kind ~= "cargo" and kind ~= "home" then return old(text, state) end
    assert(ProbeSelect(tonumber(uid)))
    local p = Players[Game.GetActivePlayer()]
    local actor = p:GetUnitByID(tonumber(uid))
    local bOkayToProcess, g_activePlayer, action = true, p
    local """ + button + """
    local mission = kind == "home" and MissionTypes.MISSION_CHANGE_TRADE_UNIT_HOME_CITY
        or MissionTypes.MISSION_ESTABLISH_TRADE_ROUTE
    for i, a in pairs(GameInfoActions) do
        if a.MissionType == mission then action = i end
    end
    OnUnitActionClicked(assert(action))
    local g_selectedPlotX, g_selectedPlotY, g_selectedTradeType, OnConfirmYes
    local Controls = {ChooseConfirm = {SetHide = function() end}}
    local Events = {AudioPlay2DSound = function() end}
    local function OnClose() end
    if kind == "home" then
        local """ + change + """
        local homes = p:GetPotentialTradeUnitNewHomeCity(actor)
        assert(#homes == 1)
        SelectNewHome(homes[1].X, homes[1].Y)
        OnConfirmYes()
        return string.format('{"sent":%d,"order":[%s]}', ProbeNativeSends(), table.concat({Game.ChmProbeOrder(0)}, ","))
    end
    local choices = p:GetPotentialInternationalTradeRouteDestinations(actor)
    assert(#choices == (kind == "cargo" and 1 or 2))
    local route = choices[1]
    local """ + callbacks + """
    SelectTradeDestinationChoice(route.X, route.Y, route.TradeConnectionType)
    OnConfirmYes()
    local target = Map.GetPlot(route.X, route.Y)
    return string.format('{"sent":%d,"order":[%s],"origin":%d,"destination":%d,"owner":%d,"domain":%d,"gold":%d,"science":%d}',
        ProbeNativeSends(), table.concat({Game.ChmProbeOrder(0)}, ","), actor:GetPlot():GetPlotIndex(),
        target:GetPlotIndex(), target:GetOwner(), actor:GetDomainType(), route.Yields[YieldTypes.YIELD_GOLD+1].Mine,
        route.Yields[YieldTypes.YIELD_SCIENCE+1].Mine)
end
end
""")
        super()._launch(args, settings)


def dispatch(games, receipt, report, outage):
    before = games[0].send("duel view 0")
    assert not before["routes"] and not games[0].send("duel view caravan income")
    crew = before["player"]["units"]
    actor, = [u for u in crew if u["type"] == "UNIT_CARAVAN"]
    uid = actor["id"]
    click = games[0].send(f"duel view send caravan {uid}")
    home, dest = click["origin"], click["destination"]
    assert not click["sent"] and click["order"] == [0, 0, -34, uid, home, dest, 0, 0], click
    report["clicks"].append(click)
    assert collect(receipt, report) == f"duel traderoute 0 {uid} {home} {dest} 0"
    if outage == "traderoute":
        assert all(len(events) == 1 and events[0]["joined"] == 1 for events in report["recoveries"])
    after = games[0].send("duel view 0")
    route, = after["routes"]
    assert route[:4] == [home, dest, click["owner"], click["domain"]] and route[4] > 0
    assert route[5:] == [click["gold"], click["science"], 0, 0] and click["gold"] > 0, (route, click)
    assert games[0].send("duel view caravan income") == click["gold"]
    assert not games[1].send("duel view 1")["routes"]
    current = after["player"]["units"]
    visual, = [u for u in current if u["type"] == actor["type"]]
    assert visual["id"] != uid and visual["owner"] == 0
    assert [u for u in current if u != visual] == [u for u in crew if u != actor]
    print("Caravan", uid, "dispatched as", visual["id"], "route", route, flush=True)
    for i, game in enumerate(games):
        assert game.send("turngate click")["held"] == [1, 0, i, 13]
        assert collect(receipt, report) == f"duel complete {i}"
    shared_opening(1, receipt, report)
    returned = games[0].send("duel view 0")
    later, = returned["routes"]
    assert later[:4] == route[:4] and later[4] == route[4]-1
    assert later[5] == games[0].send("duel view caravan income") > 0
    return returned


def test(args):
    def scenario(games, receipt, report, outage):
        state["view"] = dispatch(games, receipt, report, outage)
        state["room"] = report["sessions"][0]["info"]["room"]

    state = {}
    play(args, scenario, Player, assigned=True)
    stage = args.stage.resolve()
    with tempfile.TemporaryDirectory(dir=stage, prefix="return-") as tmp, Network(args, stage, Path(tmp), 0, True) as link:
        info = link.event()
        assert info["next"] == 4 and info["turn"] == 1 and info["room"] == state["room"]
        with Player(stage.parent, DLL, Path(tmp) / "game", Path(tmp) / "Match.Civ5Save",
                  dict(CHM_TEST_LIVE_FRAMES="1"), "duel") as game:
            link.bind(game)
            view = game.send("duel view 0")
            assert view == state["view"] and link.event()["joined"] == 3, view
            assert game.send("duel view caravan income") == view["routes"][0][5]
            print("Returning player recovered the same route, yields and units", flush=True)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        test(arguments(__doc__))
