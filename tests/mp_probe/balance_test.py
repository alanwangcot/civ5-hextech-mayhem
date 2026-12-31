# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""P25's buildings and the Canal's upkeep in the match server's game.

    python balance_test.py WORK RUN
"""
from pathlib import Path
import sys

from peer import Peer, QUICK_DUEL

ROOT = Path(__file__).resolve().parents[2]
DLL = ROOT / "build/mp-probe/CvGameCore_Expansion2.dll"
SCRIPT = """
do
    local before = DuelRequest
    local ids = {}
    for _, name in ipairs{"AQUEDUCT", "WATERMILL", "FLOATING_GARDENS", "MEDICAL_LAB"} do
        ids[#ids+1] = GameInfoTypes["BUILDING_" .. name]
    end
    local function dry(plot)
        if plot:IsWater() or plot:IsMountain() or plot:IsCity() or plot:IsFreshWater() or plot:GetOwner() ~= -1 then return false end
        for direction = 0, 5 do
            local near = Map.PlotDirection(plot:GetX(), plot:GetY(), direction)
            if not near or near:IsLake() then return false end
        end
        return plot:GetNumUnits() == 0
    end
    local function river(plot)
        return plot:IsRiver() and not plot:IsWater() and not plot:IsMountain() and not plot:IsCity() and plot:GetOwner() == -1 and
            plot:GetNumUnits() == 0
    end
    local function found(player, able)
        for index = 0, Map.GetNumPlots() - 1 do
            local plot = Map.GetPlotByIndex(index)
            if able(plot) then
                local city = player:InitCity(plot:GetX(), plot:GetY())
                if city then return city end
            end
        end
        error("No place for a city")
    end
    function DuelRequest(text, state)
        if text == "duel balance cities" then
            -- Rome: a dry capital and a river city, both with an Aqueduct, and a small river city.
            local player = Players[0]
            for tech in GameInfo.Technologies() do Teams[player:GetTeam()]:SetHasTech(tech.ID, true) end
            player:ChangeGold(5000)
            local first, second, third = found(player, dry), found(player, river), found(player, river)
            first:SetPopulation(9, true) second:SetPopulation(7, true) third:SetPopulation(2, true)
            first:SetNumRealBuilding(ids[1], 1) second:SetNumRealBuilding(ids[1], 1)
            second:SetNumRealBuilding(ids[2], 1) third:SetNumRealBuilding(ids[2], 1)
            return "true"
        elseif text == "duel view balance" then
            local out = {}
            for city in Players[0]:Cities() do
                local built = {}
                for _, id in ipairs(ids) do
                    built[#built+1] = city:GetNumRealBuilding(id)
                    built[#built+1] = city:GetNumFreeBuilding(id)
                end
                out[#out+1] = string.format('{"people":%d,"built":[%s],"mill":%s,"fresh":%s}', city:GetPopulation(),
                    table.concat(built, ","), tostring(city:CanConstruct(ids[2])), tostring(city:Plot():IsFreshWater()))
            end
            return string.format('{"cities":[%s],"upkeep":%d,"canals":%d}', table.concat(out, ","),
                Players[0]:GetBuildingGoldMaintenance(), Players[0]:GetImprovementGoldMaintenance())
        elseif text == "duel balance canals" then
            local laid = 0
            for index = 0, Map.GetNumPlots() - 1 do
                local plot = Map.GetPlotByIndex(index)
                if laid < 2 and plot:GetOwner() == 0 and not plot:IsWater() and not plot:IsMountain() and not plot:IsCity() then
                    plot:SetImprovementType(GameInfoTypes.IMPROVEMENT_CHM_CANAL)
                    laid = laid + 1
                end
            end
            return tostring(laid)
        end
        return before(text, state)
    end
end
"""
GRANT, METROPOLIS = 3, 85


class Game(Peer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write(SCRIPT)
        super()._launch(args, settings)


def main(work, run):
    with Game(work, DLL, run / "seed", scenario="duel", spec=QUICK_DUEL, paired=True) as game:
        while not game.send("duel view setup"):
            game.send("state")
        save = game.send("save")
    with Game(work, DLL, run / "match", save, dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server"), "duel") as game:
        assert game.send("duel balance cities")
        old = game.send("duel view balance")
        print("before", old, flush=True)
        assert game.send(f"duel regent 0 {GRANT} {METROPOLIS * 10 + 1}") is not False
        new = game.send("duel view balance")
        print("after ", new, flush=True)
        # Built and free Aqueduct, Water Mill, Floating Gardens and Medical Lab.
        dry, river, small = new["cities"]
        assert [c["people"] for c in new["cities"]] == [c["people"] + 1 for c in old["cities"]]
        assert not dry["fresh"] and dry["built"] == [1, 0, 0, 0, 0, 1, 0, 0]
        assert river["built"] == [1, 0, 0, 0, 0, 1, 0, 0], "The Water Mill became the gardens"
        assert small["built"] == [0, 0, 1, 0, 0, 0, 0, 0], "Only the two largest cities gain a building"
        assert not dry["mill"] and not river["mill"]
        assert new["upkeep"] < old["upkeep"], "The free gardens cost nothing"
        assert not new["canals"] and game.send("duel balance canals") == 2
        assert game.send("duel view balance")["canals"] == 6
        # A save keeps the free gardens.
        again = game.send("save")
    with Game(work, DLL, run / "again", again, dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server"), "duel") as game:
        assert game.send("duel view balance")["cities"] == new["cities"]
    print("Balance changes passed", flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
