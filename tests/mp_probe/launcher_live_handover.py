# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Hand a tile to another city, change a specialist slot and move a unit with more than its maximum movement."""
import json
import os
from pathlib import Path
import sys
import tempfile

from launcher_live import play
from launcher_live_citizens import callbacks
from launcher_live_opening import collect
from launcher_live_turns import Player
from online import arguments
from run import DLL


class Handover(Player):
    def _launch(self, args, settings):
        settings.pop("CHM_PROBE_STEP_FAULT", None)
        if self.run.name == "1" and os.environ.get("CHM_TEST_EUI"):
            self.eui = Path(os.environ["CHM_TEST_EUI"])
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write("""
do
    local selected, refresh
    local UI = {GetHeadSelectedCity=function() return selected end, SetInterfaceMode=function() end}
    local LuaEvents = {TryQueueTutorial=function() end}
    local Network = {SendUpdateCityCitizens=function() refresh = refresh + 1 end,
                     SendDoTask=function() error("Asked the engine instead of the server") end}
""" + callbacks(Path(args[args.index("--game-dir") + 1]), self.eui) + """
    local old = DuelRequest
    function DuelRequest(text, state)
        if text == "duel view second cities" then
            for seat = 0, 1 do
                local player, home = Players[seat], Players[seat]:GetCapitalCity()
                local site
                for i = 0, Map.GetNumPlots()-1 do
                    local plot = Map.GetPlotByIndex(i)
                    if not site and Map.PlotDistance(plot:GetX(), plot:GetY(), home:GetX(), home:GetY()) == 4
                        and not plot:IsWater() and not plot:IsMountain() and plot:GetNumUnits() == 0 then site = plot end
                end
                local town = player:InitCity(site:GetX(), site:GetY())
                for i = 1, home:GetNumCityPlots()-1 do
                    local plot = home:GetCityIndexPlot(i)
                    if plot and Map.PlotDistance(plot:GetX(), plot:GetY(), site:GetX(), site:GetY()) <= 3
                        and not plot:IsWater() and not plot:IsMountain() and not plot:IsCity() then plot:SetOwner(seat, home:GetID()) end
                end
                home:SetPopulation(4, true)
                -- A city with a specialist slot that Civ V still fills by itself.
                home:SetNumRealBuilding(GameInfoTypes.BUILDING_AMPHITHEATER, 1)
                home:SetNumRealBuilding(GameInfoTypes.BUILDING_WRITERS_GUILD, 1)
                town:SetPopulation(2, true)
                -- The last turn of a golden age can end with such a unit.
                for unit in player:Units() do unit:SetMoves(unit:MaxMoves() + GameDefines.MOVE_DENOMINATOR) end
            end
            return "true"
        end
        local clicker = text:match("^duel view specialist ([01])$")
        if clicker then
            local city, slot = Players[tonumber(clicker)]:GetCapitalCity(), GameInfoTypes.BUILDING_WRITERS_GUILD
            local before = {city:IsNoAutoAssignSpecialists(), city:GetNumSpecialistsInBuilding(slot)}
            Game.ChmProbeSubmitCitizen(city, before[2] > 0 and 7 or 6, slot, """ + ("true" if self.eui else "false") + """)
            return string.format('[%s,%d,%d,%d]', tostring(before[1]), before[2], city:GetID(), slot)
        end
        clicker = text:match("^duel view slots ([01])$")
        if clicker then
            local city = Players[tonumber(clicker)]:GetCapitalCity()
            return string.format('[%s,%d]', tostring(city:IsNoAutoAssignSpecialists()),
                city:GetNumSpecialistsInBuilding(GameInfoTypes.BUILDING_WRITERS_GUILD))
        end
        local seat = text:match("^duel view shared ([01])$")
        if seat then
            local out = {}
            for city in Players[tonumber(seat)]:Cities() do for i = 1, city:GetNumCityPlots()-1 do
                local plot = city:GetCityIndexPlot(i)
                local works = plot and plot:GetOwner() == tonumber(seat) and plot:GetWorkingCity()
                if works and not plot:IsCity() then out[#out+1] = string.format("[%d,%d,%d,%d,%s,%s]", city:GetID(), i,
                    plot:GetPlotIndex(), works:GetID(), tostring(works:IsWorkingPlot(plot)), tostring(works:CanWork(plot))) end
            end end
            return "[" .. table.concat(out, ",") .. "]"
        end
        local stray = text:match("^duel view stray (%d+)$")
        if stray then
            local unit = Players[Game.GetActivePlayer()]:GetUnitByID(tonumber(stray))
            unit:SetMoves(unit:GetMoves() - 1)
            return tostring(unit:GetMoves())
        end
        local who, uid = text:match("^duel view step ([01]) (%d+)$")
        if who then
            local unit = Players[tonumber(who)]:GetUnitByID(tonumber(uid))
            for i = 0, Map.GetNumPlots()-1 do
                local plot = Map.GetPlotByIndex(i)
                if Map.PlotDistance(plot:GetX(), plot:GetY(), unit:GetX(), unit:GetY()) == 1 and not plot:IsWater()
                    and not plot:IsCity() and plot:GetNumUnits() == 0 and not plot:IsGoody(-1) and unit:CanMoveThrough(plot) then
                    return string.format("[%d,%d]", plot:GetX(), plot:GetY())
                end
            end
        end
        local owner, id, plot = text:match("^duel view tile ([01]) (%d+) (%d+)$")
        if not owner then return old(text, state) end
        selected, refresh = Players[tonumber(owner)]:GetCityByID(tonumber(id)), 0
        PlotButtonClicked(tonumber(plot))
        assert(refresh == 0)
        return "[" .. table.concat({Game.ChmProbeOrder(Game.GetActivePlayer())}, ",") .. "]"
    end
end
""")
        super()._launch(args, settings)


def prepare(stage):
    folder = Path(tempfile.mkdtemp(prefix="handover-", dir=stage.parent))
    env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    with Handover(stage.parent, DLL, folder / "seed", stage / "seed/saves/Probe.Civ5Save", env, "duel") as game:
        for i in (0, 1):
            hand = game.send(f"duel view {i}")["player"]["draft"]
            game.duel_order(f"duel draft {i} pick {hand['round']} {2-i} {hand['revision']}", 0, False)
        game.duel_order("duel prepare", 0, False)
        assert game.send("duel view second cities")
        (folder / "baseline.json").write_text(json.dumps(game.send("state")))
        game.send("save")
    return folder


def handover(games, receipt, report, outage):
    for i, game in enumerate(games):
        unit = next(u for u in game.send(f"duel view {i}")["player"]["units"] if u["type"] != "UNIT_SETTLER")
        assert unit["moves"] > unit["maxMoves"], unit
        # A difference in one player's game is repaired here as well.
        before = game.send(f"duel view {i}")
        assert game.send(f"duel view stray {unit['id']}") == unit["moves"] - 1
        event = receipt(i, during=True)
        assert event["correction"] == "moves" and game.send(f"duel view {i}") == before, event
        x, y = game.send(f"duel view step {i} {unit['id']}")
        assert game.send(f"duel push {unit['id']} {x} {y}")["order"]
        command = collect(receipt, report)
        moved = next(u for u in game.send(f"duel view {i}")["player"]["units"] if u["id"] == unit["id"])
        assert command.startswith("duel steps") and (moved["x"], moved["y"]) == (x, y), (command, moved)
        print("Seat", i, "moved with", unit["moves"], "of", unit["maxMoves"], "and has", moved["moves"], flush=True)

    for i, game in enumerate(games):
        def tiles():
            views = [g.send(f"duel view shared {i}") for g in games]
            assert views[0] == views[1], views
            return views[0]

        eui = bool(i and os.environ.get("CHM_TEST_EUI"))
        # A tile that the capital works and the second city can reach. Then back again.
        first = game.send(f"duel view {i}")["city"]["id"]
        city, index, plot = next((c, n, p) for c, n, p, w, busy, _ in tiles() if c != first and w == first and busy)
        for city, index in ((city, index), next((c, n) for c, n, p, w, _, _ in tiles() if c == first and p == plot)):
            held = game.send(f"duel view tile {i} {city} {index}")
            assert held == [0, i, -19, city, 10 if eui else 9, index, 0, 0], held
            assert collect(receipt, report) == f"duel citizen {i} {city} {'takefill' if eui else 'take'} {index}"
            now = next(t for t in tiles() if t[0] == city and t[2] == plot)
            assert now[3] == city, now
            if not now[4]:
                assert game.send(f"duel view tile {i} {city} {index}")[4] == 2
                assert collect(receipt, report) == f"duel citizen {i} {city} work {index}"
                assert next(t for t in tiles() if t[0] == city and t[2] == plot)[4]
        print("Seat", i, "handed tile", plot, "over and back", "with EUI" if eui else "", flush=True)

    # One click on a slot takes the city off automatic specialists and changes the slot.
    for i, game in enumerate(games):
        manual, before, city, slot = game.send(f"duel view specialist {i}")
        assert not manual, "The first click has to switch to manual control as well"
        assert collect(receipt, report) == (f"duel citizen {i} {city} {'remove' if before else 'assign'} {slot}" +
                                            (" fill" if game.eui else ""))
        after = [g.send(f"duel view slots {i}") for g in games]
        # Manual control first clears the slots that Civ V had filled, as in the base game.
        assert after[0] == after[1] == [True, 0 if before else 1], after
        print("Seat", i, "changed a specialist from", before, "to", after[0][1], flush=True)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--prepare"]:
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        play(arguments(__doc__), handover, Handover, assigned=True)
