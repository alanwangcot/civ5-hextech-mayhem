# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""The seats take a new order each turn, and it decides ties between players.

    python turn_order_test.py WORK RUN

Two and four players finish the same wonder on every turn, while an automated scout of each
stands beside the same ruin.
"""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from itertools import permutations
from pathlib import Path
import sys

from peer import Peer, QUICK_DUEL

ROOT = Path(__file__).resolve().parents[2]
DLL = ROOT / "build/mp-probe/CvGameCore_Expansion2.dll"
CIVS = "CARTHAGE", "ROME", "EGYPT", "GREECE"
SCRIPT = """
do
    local before, scouts, ruin, wonder, finder, moved = DuelRequest, {}, nil, nil, -1, {}
    local tried = {}
    local function seats() return Game.ChmProbeSeats() - 1 end
    local function free(plot)
        return plot and not plot:IsWater() and not plot:IsMountain() and not plot:IsCity() and plot:GetNumUnits() == 0 and
            plot:GetOwner() == -1 and not plot:IsImpassable()
    end
    local function place()
        for index = 0, Map.GetNumPlots() - 1 do
            local plot = Map.GetPlotByIndex(index)
            if free(plot) and plot:GetResourceType(-1) == -1 then
                local around = {}
                for direction = 0, 5 do
                    local near = Map.PlotDirection(plot:GetX(), plot:GetY(), direction)
                    if free(near) and not near:IsRiver() then around[#around+1] = near end
                end
                if #around > seats() then return plot, around end
            end
        end
    end
    -- A ruin can replace the scout with a better unit.
    local function scout(seat) return scouts[seat] and Players[seat]:GetUnitByID(scouts[seat]) end
    -- The finder can walk on, and another scout can follow.
    GameEvents.UnitSetXY.Add(function(player, id, x, y)
        -- A unit that dies is moved off the map.
        if id == scouts[player] and x >= 0 and moved[#moved] ~= player then moved[#moved+1] = player end
        if ruin and finder == -1 and x == ruin:GetX() and y == ruin:GetY() then finder = player end
    end)
    function DuelRequest(text, state)
        if text == "duel order cities" then
            Game.SetOption(GameOptionTypes.GAMEOPTION_NO_BARBARIANS, true)
            for seat = 0, seats() do
                local player = Players[seat]
                for unit in player:Units() do
                    if unit:IsFound() then player:Found(unit:GetX(), unit:GetY()) break end
                end
                local team = Teams[player:GetTeam()]
                for tech in GameInfo.Technologies() do
                    -- Scouts stop once the whole map is known.
                    if not tech.MapVisible then team:SetHasTech(tech.ID, true) end
                end
            end
            return "true"
        elseif text == "duel order tie" then
            -- One wonder that every capital can build, with all of its production there.
            wonder = nil
            for building in GameInfo.Buildings() do
                local class = GameInfo.BuildingClasses[building.BuildingClass]
                local able = class.MaxGlobalInstances == 1 and not tried[building.ID]
                for seat = 0, seats() do
                    able = able and Players[seat]:GetCapitalCity():CanConstruct(building.ID)
                end
                if able then wonder = building.ID break end
            end
            if wonder then
                tried[wonder] = true
                for seat = 0, seats() do
                    local city = Players[seat]:GetCapitalCity()
                    city:ClearOrderQueue()
                    city:PushOrder(OrderTypes.ORDER_CONSTRUCT, wonder, -1, 0, false, false)
                    city:SetProduction(city:GetProductionNeeded())
                end
            end
            for seat = 0, seats() do
                local unit = scout(seat)
                if unit then unit:Kill(false, -1) end
            end
            for index = 0, Map.GetNumPlots() - 1 do
                -- Another ruin or a camp could be a scout's goal.
                local plot = Map.GetPlotByIndex(index)
                local kind = plot:GetImprovementType()
                if kind == GameInfoTypes.IMPROVEMENT_GOODY_HUT or kind == GameInfoTypes.IMPROVEMENT_BARBARIAN_CAMP then
                    plot:SetImprovementType(-1)
                    for seat = 0, seats() do
                        plot:SetRevealed(Players[seat]:GetTeam(), false)
                        plot:SetRevealed(Players[seat]:GetTeam(), true)
                    end
                end
            end
            local around
            ruin, around = place()
            assert(ruin, "No place for a ruin")
            ruin:SetImprovementType(GameInfoTypes.IMPROVEMENT_GOODY_HUT)
            for seat = 0, seats() do
                local plot = around[seat+1]
                -- Scouts only learn of a ruin when they first see its tile.
                ruin:SetRevealed(Players[seat]:GetTeam(), false)
                ruin:SetRevealed(Players[seat]:GetTeam(), true)
                local unit = Players[seat]:InitUnit(GameInfoTypes.UNIT_SCOUT, plot:GetX(), plot:GetY(), UNITAI_EXPLORE)
                unit:DoCommand(CommandTypes.COMMAND_AUTOMATE, GameInfo.Automates.AUTOMATE_EXPLORE.ID, -1)
                unit:SetMoves(0)
                scouts[seat] = unit:GetID()
            end
            finder, moved = -1, {}
            return tostring(wonder ~= nil)
        elseif text == "duel view tie" then
            local owner = -1
            for seat = 0, seats() do
                if wonder and Players[seat]:GetCapitalCity():IsHasBuilding(wonder) then owner = seat end
            end
            return string.format('{"wonder":%d,"ruin":%d,"moved":[%s]}', owner, finder, table.concat(moved, ","))
        end
        local turn = text:match("^duel view order (%d+)$")
        if turn then return "[" .. table.concat(Game.ChmProbeSeatOrder(tonumber(turn)), ",") .. "]" end
        if text == "duel view orders" then
            local count = {}
            for turn = 0, 23999 do
                local key = table.concat(Game.ChmProbeSeatOrder(turn), "")
                count[key] = (count[key] or 0) + 1
            end
            local rows = {}
            for key, times in pairs(count) do rows[#rows+1] = string.format('"%s":%d', key, times) end
            return "{" .. table.concat(rows, ",") .. "}"
        end
        return before(text, state)
    end
end
"""


class Game(Peer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write(SCRIPT)
        super()._launch(args, settings)


def play(work, run, count):
    spec = dict(QUICK_DUEL, slots=[dict(slot=i, civ="CIVILIZATION_" + civ) for i, civ in enumerate(CIVS[:count])],
                majors=count, minorCivs=[], cityStates=0)
    with Game(work, DLL, run / f"seed{count}", scenario="duel", spec=spec, paired=True) as game:
        while not game.send("duel view setup"):
            game.send("state")
        assert game.send("duel order cities")
        save = game.send("save")
    with Game(work, DLL, run / f"match{count}", save, dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server"), "duel") as game:
        turn = game.send("state")["turn"]
        seen = game.send("duel view orders")
        assert set(seen) == {"".join(map(str, p)) for p in permutations(range(count))}, seen
        fair = 24000 / len(seen)
        assert all(abs(n - fair) < 5 * fair ** .5 for n in seen.values()), seen
        wonders, ruins, whole = Counter(), Counter(), 0
        # With every technology known, four players reach a victory soon after.
        for _ in range(24 if count == 2 else 12):
            wonder = game.send("duel order tie")
            for seat in range(count):
                assert game.duel_order(f"duel complete {seat}", turn, seat == count - 1) is None
            turn += 1
            order, got = game.send(f"duel view order {turn}"), game.send("duel view tie")
            assert got["moved"] == [seat for seat in order if seat in got["moved"]], (turn, order, got)
            whole += got["moved"] == order
            if wonder:
                assert got["wonder"] == order[0], (turn, order, got)
                wonders[order[0]] += 1
            ruins[got["ruin"] == order[0]] += 1
        # A scout may prefer another goal to the ruin, so only most of them go to the first player.
        assert len(wonders) == count and whole > 8 and ruins[True] > 2 * ruins[False], (wonders, whole, ruins)
    return (f"{count} players: wonders {dict(wonders)}, every scout moved in order on {whole} turns, "
            f"{ruins[True]} of {ruins.total()} ruins to the first, orders {min(seen.values())} to {max(seen.values())}")


if __name__ == "__main__":
    work, run = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    with ThreadPoolExecutor(2) as pool:
        for result in pool.map(lambda count: play(work, run, count), (2, 4)):
            print(result, flush=True)
