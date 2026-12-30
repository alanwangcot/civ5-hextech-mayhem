# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Claim a ruin two tiles away with one click, and walk across another on the way to an ordinary tile."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from launcher_live import play
from launcher_live_opening import collect
from online import arguments
from peer import Peer
from run import DLL

FIXTURE = """
do
    local before = DuelRequest
    local function clear(plot, team)
        return plot and plot:IsVisible(team, false) and not plot:IsWater() and not plot:IsMountain()
            and plot:GetNumUnits() == 0 and not plot:IsRiver()
    end
    local function between(a, b)
        local found = {}
        for direction = 0, 5 do
            local n = Map.PlotDirection(a:GetX(), a:GetY(), direction)
            if n and Map.PlotDistance(n:GetX(), n:GetY(), b:GetX(), b:GetY()) == 1 then found[#found+1] = n end
        end
        return found
    end
    function DuelRequest(text, state)
        if text == "duel fixture ruins" then
            local out = {}
            for seat = 0, 1 do
                local player, chosen = Players[seat]
                local unit
                for u in player:Units() do if u:IsCombatUnit() then unit = u end end
                for i = 0, Map.GetNumPlots()-1 do
                    local goal, team = Map.GetPlotByIndex(i), player:GetTeam()
                    if not chosen and clear(goal, team) and Map.PlotDistance(unit:GetX(), unit:GetY(), goal:GetX(), goal:GetY()) == 2 then
                        chosen = goal
                        for _, middle in ipairs(between(unit:GetPlot(), goal)) do
                            if not clear(middle, team) then chosen = nil end
                        end
                    end
                end
                assert(chosen, "No ground for seat " .. seat)
                local ways = between(unit:GetPlot(), chosen)
                for _, plot in ipairs({chosen, unpack(ways)}) do
                    plot:SetPlotType(PlotTypes.PLOT_LAND, false, false)
                    plot:SetFeatureType(FeatureTypes.NO_FEATURE)
                end
                -- Seat 0 clicks the ruin itself. Every way to seat 1's goal crosses one.
                for _, plot in ipairs(seat == 0 and {chosen} or ways) do
                    plot:SetImprovementType(GameInfoTypes.IMPROVEMENT_GOODY_HUT)
                end
                out[#out+1] = string.format("[%d,%d,%d]", unit:GetID(), chosen:GetX(), chosen:GetY())
            end
            return "[" .. table.concat(out, ",") .. "]"
        end
        local x, y = text:match("^duel view ruin (%d+) (%d+)$")
        if x then return tostring(Map.GetPlot(tonumber(x), tonumber(y)):IsGoody(-1)) end
        if text == "duel view ruins" then
            local n = 0
            for i = 0, Map.GetNumPlots()-1 do if Map.GetPlotByIndex(i):IsGoody(-1) then n = n + 1 end end
            return tostring(n)
        end
        return before(text, state)
    end
end
"""


class Ruins(Peer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write(FIXTURE)
        super()._launch(args, settings)


def claim(games, receipt, report, outage):
    goals = json.loads(os.environ["CHM_TEST_RUINS"])
    for seat, (unit, x, y) in enumerate(goals):
        left = games[seat].send("duel view ruins")
        assert games[seat].send(f"duel view ruin {x} {y}") == (seat == 0)
        assert games[seat].send(f"duel click {unit} {x} {y}")["order"][2:6] == [unit, 0, x, y]
        step = collect(receipt, report).split()[3:]
        assert step[:5] == list(map(str, (seat, unit, 0, x, y))), step
        # A ruin can show new ground or replace the unit, so only the reward itself is certain.
        assert [g.send("duel view ruins") for g in games] == [left - 1] * 2
        print("Seat", seat, "went", " ".join(step), flush=True)


def test(stage, folder):
    seed = Path("seed/saves/Probe.Civ5Save")
    env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    with Ruins(stage.parent, DLL, folder / "seed", stage / seed, env, "duel") as game:
        goals = game.send("duel fixture ruins")
        (folder / "baseline.json").write_text(json.dumps(game.send("state")))
        game.send("save")
    subprocess.check_call([sys.executable, "-B", Path(__file__).with_name("local_launcher.py"),
                           "--stage", folder, "--dedicated", Path(__file__).stem],
                          env=dict(os.environ, CHM_TEST_RUINS=json.dumps(goals)))


if __name__ == "__main__":
    if os.getenv("CHM_TEST_LOCAL_PORT_0"):
        play(arguments(__doc__), claim, Ruins, assigned=True)
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--stage", type=Path, required=True)
        stage = parser.parse_args().stage.resolve()
        with TemporaryDirectory(prefix="ruins-", dir=stage.parent) as tmp:
            test(stage, Path(tmp))
