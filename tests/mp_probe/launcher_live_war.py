# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Confirm war through the game. As in Civ V, the move or shot that asked for it follows by itself."""
import json
from pathlib import Path
import sys
import tempfile
import time

from join_ui import war_inputs
from launcher_live import play
from launcher_live_opening import collect
from online import arguments
from peer import Peer
from run import DLL


class Encounter(Peer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
local old = DuelRequest
function DuelRequest(text, state)
    if text == "duel view encounter" then
        Teams[0]:Meet(1, true)
        for i = 0, 1 do
            Teams[i]:Meet(22, true)
            Teams[i]:Meet(23, true)
            Teams[i]:Meet(24, true)
            Teams[i]:Meet(25, true)
            Players[i]:InitUnit(GameInfoTypes.UNIT_ARCHER, 6+i, 6)
        end
        Game.SetOption("GAMEOPTION_ALWAYS_PEACE", true)
    elseif text == "duel view permit" then
        Game.SetOption("GAMEOPTION_ALWAYS_PEACE", false)
    elseif text == "duel view stand" then
        -- Two empty stretches of three tiles. The first has a city-state's Worker in the middle, the second a city.
        local out, width, height = {}, Map.GetGridSize()
        local function free(p)
            return p and p:GetNumUnits() == 0 and not p:IsCity() and p:GetOwner() < 0 and p:GetX() > 0 and p:GetX() < width-1
        end
        for i = 0, Map.GetNumPlots()-1 do
            local c = Map.GetPlotByIndex(i)
            local w, e = Map.PlotDirection(c:GetX(), c:GetY(), 4), Map.PlotDirection(c:GetX(), c:GetY(), 1)
            if #out < 2 and free(c) and free(w) and free(e) and c:GetY() > 4 and c:GetY() < height-5
                and Map.PlotDistance(c:GetX(), c:GetY(), 6, 6) > 6 and
                (#out == 0 or Map.PlotDistance(c:GetX(), c:GetY(), out[1].x, out[1].y) > 6) then
                for _, p in ipairs({w, c, e}) do
                    p:SetFeatureType(-1)
                    p:SetImprovementType(-1)
                    p:SetPlotType(PlotTypes.PLOT_LAND, false, false)
                    p:SetTerrainType(GameInfoTypes.TERRAIN_GRASS, false, false)
                end
                out[#out+1] = {x=c:GetX(), y=c:GetY(), w=w, e=e}
            end
        end
        Map.RecalculateAreas()
        local a, b = out[1], out[2]
        local function put(seat, kind, x, y)
            return Players[seat]:InitUnit(GameInfoTypes["UNIT_" .. kind], x, y):GetID()
        end
        put(23, "WORKER", a.x, a.y)
        assert(Players[22]:InitCity(b.x, b.y))
        Teams[0]:SetPermanentWarPeace(23, true)
        return string.format('{"worker":[%d,%d],"city":[%d,%d],"barred":%d,"catcher":%d,"civilian":%d,"stormer":%d}',
            a.x, a.y, b.x, b.y, put(0, "WARRIOR", a.e:GetX(), a.e:GetY()), put(1, "WARRIOR", a.w:GetX(), a.w:GetY()),
            put(0, "WORKER", b.w:GetX(), b.w:GetY()), put(1, "SPEARMAN", b.e:GetX(), b.e:GetY()))
    else
        return old(text, state)
    end
    return tostring(Teams[0]:CanDeclareWar(1))
end
""")
        super()._launch(args, settings)


def prepare(stage):
    folder = Path(tempfile.mkdtemp(prefix="war-", dir=stage.parent))
    source = stage / "seed/saves/Probe.Civ5Save"
    env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    with Encounter(stage.parent, DLL, folder / "seed", source, env, "duel") as server:
        for i in (0, 1):
            hand = server.send(f"duel view {i}")["player"]["draft"]
            server.duel_order(f"duel draft {i} pick {hand['round']} {2-i} {hand['revision']}", 0, False)
        for team in (1, 0, 63, 64, 2147483647):
            assert server.send(f"duel war 0 {team}") is False
        assert not server.send("duel view encounter")
        assert not server.send("duel war 0 1")
        assert server.send("duel view permit")
        (folder / "stand.json").write_text(json.dumps(server.send("duel view stand")))
        (folder / "baseline.json").write_text(json.dumps(server.send("state")))
        server.send("save")
        server.duel_order("duel war 0 1", 0, False)
        for i in (0, 1):
            assert not server.send(f"duel war {i} {1-i}")
    return folder


class WarClient(Peer):
    def _launch(self, args, settings):
        # Extract the callbacks generated for stock (seat 0) and EUI (seat 1).
        war_inputs(Path(args[args.index("--game-dir") + 1]), self.run.name == "1", self.run)
        popup = (self.run / "DeclareWarPopup.lua").read_text(encoding="utf-8-sig")

        def callback(kind):
            key = f"PopupLayouts[ButtonPopupTypes.BUTTONPOPUP_DECLAREWAR{kind}]"
            start = popup.index("local OnYesClicked = function()", popup.index(key))
            return popup[start:popup.index("local buttonText", start)] + "\n OnYesClicked()"

        stock = 'error("No separate EUI confirmation")'
        if (self.run / "DiploList.lua").exists():
            source = (self.run / "DiploList.lua").read_text(encoding="utf-8-sig")
            body = source[source.index("function OnYes()"):source.index("Controls.Yes:RegisterCallback")]
            stock = ("local g_WarTarget = eRivalTeam\n"
                     "local Controls = {WarConfirm={SetHide=function() end}}\nlocal " + body + "\n OnYes()")
        lua = '''
local old, notices=DuelRequest, {}
GameEvents.ChmProbeOrderNotice.Add(function(reason) notices[#notices+1]='"'..reason..'"' end)
local MissionTypes=GameInfoTypes
function DuelRequest(text,state)
    if text=="duel view notices" then
        local said="["..table.concat(notices,",").."]"
        notices={}
        return said
    end
    -- What the player's own game allows. The server decides.
    local bar=text:match("^duel view bar (%a+)$")
    if bar then
        Teams[0]:SetPermanentWarPeace(23, bar=="true")
        return tostring(Teams[0]:CanDeclareWar(23))
    end
    local gesture, target, unit, x, y=text:match("^duel view war (%a+) (%d+) ?(%d*) ?(%d*) ?(%d*)$")
    if not gesture then return old(text,state) end
    local seat=Game.GetActivePlayer()
    local team=Teams[Players[seat]:GetTeam()]
    local eRivalTeam=tonumber(target)
    local rivalTeam=Teams[eRivalTeam]
    local iX,iY=tonumber(x) or 7,tonumber(y) or 6
    local plot=Map.GetPlot(iX,iY)
    local Network={SendChangeWar=function() error("Bypassed authority") end}
    if gesture=="invalid" then
        assert(not Game.ChmProbeWarOrder(1,0))
        for _, id in ipairs({seat,-1,63,64,2147483647}) do
            assert(Game.ChmProbeSubmitWar(id))
        end
        Game.DoFromUIDiploEvent(FromUIDiploEventTypes.FROM_UI_DIPLO_EVENT_HUMAN_DECLARES_WAR,seat,0,0)
    elseif gesture=="move" then
        plot=nil
        %MOVE%
    elseif gesture=="yes" then
        assert(ProbeSelect(tonumber(unit)))
        %MOVE%
        return "["..table.concat({Game.ChmProbeOrder(seat)},",").."]"
    elseif gesture=="shot" then
        assert(ProbeSelect(Map.GetPlot(6,6):GetUnit(0):GetID()))
        %RANGE%
    elseif gesture=="leader" then
        Game.DoFromUIDiploEvent(FromUIDiploEventTypes.FROM_UI_DIPLO_EVENT_HUMAN_DECLARES_WAR,eRivalTeam,1,0)
    elseif gesture=="list" then
        %LIST%
    elseif gesture~="read" then error(gesture) end
    return string.format('{"war":%s,"pending":[%s],"sent":%d,"damage":%d}',
        tostring(team:IsAtWar(eRivalTeam)),table.concat({Game.ChmProbeOrder(seat)},","),
        ProbeNativeSends(), Map.GetPlot(iX,iY):GetUnit(0):GetDamage())
end
'''
        lua = lua.replace("%MOVE%", callback("MOVE")).replace("%RANGE%", callback("RANGESTRIKE"))
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write(lua.replace("%LIST%", stock))
        super()._launch(args, settings)


def declarations(games, receipt, report, outage):
    def click(i, method, team):
        return games[i].send(f"duel view war {method} {team}")

    for i in (0, 1):
        assert click(i, "invalid", 1-i) == dict(war=False, pending=[], damage=0, sent=0)
    hurt = 0
    for i, method, team in [(0, "shot", 1), (1, "leader", 24), (1, "move", 25), (0, "list", 24)]:
        before = click(i, method, team)
        assert before == dict(war=False, pending=[0, i, -18, team, 0, 0, 0, 0], sent=0, damage=hurt), before
        assert collect(receipt, report) == f"duel war {i} {team}"
        if method == "shot":
            archer = next(u["id"] for u in games[0].send("duel view 0")["player"]["units"] if u["type"] == "UNIT_ARCHER")
            result = collect(receipt, report)
            assert result.split()[3:8] == ["0", str(archer), "19", "7", "6"], result
            hurt, seen = [click(seat, "read", 1-seat)["damage"] for seat in (0, 1)]
            assert hurt == seen > 0, (hurt, seen)
        assert click(i, "read", team) == dict(war=True, pending=[], damage=hurt, sent=0)
        assert not click(i, "leader", team)["pending"]
    assert click(1, "read", 0)["war"]
    clicked(games, receipt, report)


def clicked(games, receipt, report):
    stand = json.loads((games[0].run.parents[1] / "stand.json").read_text())

    def units(i):
        return {u["id"]: u for u in games[i].send(f"duel view {i}")["player"]["units"]}

    def click(i, name, goal):
        games[i].send("duel view notices")
        x, y = stand[goal]
        return games[i].send(f"duel click {stand[name]} {x} {y}")["order"]

    def yes(i, name, goal, team):
        # The click asks first, and nothing is sent yet.
        assert click(i, name, goal) == [] and games[i].send("duel view notices") == []
        x, y = stand[goal]
        assert games[i].send(f"duel view war yes {team} {stand[name]} {x} {y}") == [0, i, -18, team, 0, 0, 0, 0]

    def attack(i, name, goal):
        step = collect(receipt, report).split()
        assert step[:2] == ["duel", "steps"] and list(map(int, step[3:8])) == [i, stand[name], -22, *stand[goal]], step

    # Civ V does not ask when this player may not declare war. The walk itself is impossible.
    assert click(0, "barred", "worker")[2:4] == [stand["barred"], 0]
    assert collect(receipt, report).split()[1] in ("steps", "cancel")
    assert games[0].send("duel view notices"), "No reason given"
    # The server refuses the war. The attack must not follow.
    before = units(0)[stand["barred"]]
    assert games[0].send("duel view bar false")
    yes(0, "barred", "worker", 23)
    assert receipt(0) == dict(refused="choice", turn=0, settled=len(report["decisions"]))
    time.sleep(1)
    assert games[0].send("duel view notices") == ["unavailable"] and not games[0].send("duel view bar true")
    assert units(0)[stand["barred"]] == before and games[0].send("duel view war read 23")["pending"] == []
    print("No war, no attack", flush=True)

    yes(1, "catcher", "worker", 23)
    assert collect(receipt, report) == "duel war 1 23"
    attack(1, "catcher", "worker")
    catcher = units(1)[stand["catcher"]]
    assert [catcher["x"], catcher["y"]] == stand["worker"], catcher
    assert any(u["type"] == "UNIT_WORKER" for u in units(1).values())
    # A Worker can start the war, but it cannot take the city.
    before = units(0)[stand["civilian"]]
    yes(0, "civilian", "city", 22)
    assert collect(receipt, report) == "duel war 0 22"
    assert collect(receipt, report).split()[1] in ("steps", "cancel")
    assert units(0)[stand["civilian"]] == before and games[0].send("duel view notices")
    yes(1, "stormer", "city", 22)
    assert collect(receipt, report) == "duel war 1 22"
    attack(1, "stormer", "city")
    cities = games[1].send("duel view 1")["enemyCities"].values()
    assert any([x, y] == stand["city"] and hp < full for x, y, hp, full in cities), cities
    print("War first, then the move or shot that asked for it", flush=True)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        play(arguments(__doc__), declarations, WarClient, assigned=True)
