# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Land one paratrooper per seat and start a road outside the borders."""
import json
from pathlib import Path
import sys
import tempfile

from launcher_live import play
from launcher_live_opening import collect
from launcher_live_turns import Player
from online import arguments
from run import DLL


class Expedition(Player):
    def _launch(self, args, settings):
        settings.pop("CHM_PROBE_STEP_FAULT", None)
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
do
    local old = DuelRequest
    local drop, move = GameInfoTypes.MISSION_PARADROP, GameInfoTypes.MISSION_MOVE_TO
    local road = GameInfoTypes.BUILD_ROAD
    local function nearby(unit, radius, accept)
        for dx = -radius, radius do
            for dy = -radius, radius do
                local plot = Map.PlotXYWithRangeCheck(unit:GetX(), unit:GetY(), dx, dy, radius)
                if plot and plot:GetNumUnits() == 0 and not plot:IsCity() and not plot:IsWater() and not plot:IsGoody()
                    and plot:GetImprovementType() == -1 and accept(plot) then return plot end
            end
        end
    end
    function DuelRequest(text, state)
        if text == "duel view expedition" then
            local rows = {}
            for i = 0, 1 do
                local home = Players[i]:GetCapitalCity()
                Teams[Players[i]:GetTeam()]:SetHasTech(GameInfoTypes.TECH_THE_WHEEL, true, i, false)
                local trooper = Players[i]:InitUnit(GameInfoTypes.UNIT_PARATROOPER, home:GetX(), home:GetY())
                local goal = assert(nearby(trooper, 4, function(plot)
                    return Map.PlotDistance(home:GetX(), home:GetY(), plot:GetX(), plot:GetY()) > 1 and
                        trooper:CanStartMission(drop, plot:GetX(), plot:GetY())
                end), "No landing site")
                local worker = Players[i]:InitUnit(GameInfoTypes.UNIT_WORKER, home:GetX(), home:GetY())
                local site = assert(nearby(worker, 5, function(plot)
                    return plot ~= goal and plot:GetOwner() == -1 and plot:GetRouteType() == -1 and
                        worker:CanBuild(plot, road)
                end), "No neutral road site")
                worker:SetXY(site:GetX(), site:GetY())
                rows[#rows+1] = string.format('{"mission":%d,"move":%d,"unit":%d,"origin":%d,"x":%d,"y":%d,"tile":%d,"worker":%d,"road":%d,"site":[%d,%d]}',
                    drop, move, trooper:GetID(), home:Plot():GetPlotIndex(), goal:GetX(), goal:GetY(), goal:GetPlotIndex(),
                    worker:GetID(), road, site:GetX(), site:GetY())
            end
            return "[" .. table.concat(rows, ",") .. "]"
        end
        local owner, id = text:match("^duel view roadwork ([01]) (%d+)$")
        if owner then
            local unit = Players[tonumber(owner)]:GetUnitByID(tonumber(id))
            return tostring(unit:GetBuildType() == road or unit:GetPlot():GetRouteType() >= 0)
        end
        local uid, x, y = text:match("^duel view drop (%d+) (%d+) (%d+)$")
        if not uid then return old(text, state) end
        assert(ProbeSelect(tonumber(uid)))
        Game.SelectionListGameNetMessage(GameMessageTypes.GAMEMESSAGE_PUSH_MISSION, drop, tonumber(x), tonumber(y), 0, false, false)
        assert(ProbeNativeSends() == 0)
        return "[" .. table.concat({Game.ChmProbeOrder(Game.GetActivePlayer())}, ",") .. "]"
    end
end
""")
        super()._launch(args, settings)


def prepare(stage):
    folder = Path(tempfile.mkdtemp(prefix="missions-", dir=stage.parent))
    with Expedition(stage.parent, DLL, folder / "seed", stage / "seed/saves/Probe.Civ5Save",
                    dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server"), "duel") as game:
        for i in (0, 1):
            hand = game.send(f"duel view {i}")["player"]["draft"]
            game.duel_order(f"duel draft {i} pick {hand['round']} {2-i} {hand['revision']}", 0, False)
        game.duel_order("duel prepare", 0, False)
        plan = game.send("duel view expedition")
        (folder / "expedition.json").write_text(json.dumps(plan))
        (folder / "baseline.json").write_text(json.dumps(game.send("state")))
        game.send("save")

        a = plan[0]
        order = "duel unitmission 0 {unit} {mission} {origin} {tile}".format(**a)
        for unit, mission, origin, tile in ((a["unit"], a["mission"], a["origin"] + 1, a["tile"]),
                                            (a["unit"], a["mission"], a["origin"], -1),
                                            (a["unit"], a["move"], a["origin"], a["tile"]),
                                            (a["worker"], a["mission"], a["origin"], a["tile"])):
            assert not game.send(f"duel unitmission 0 {unit} {mission} {origin} {tile}")
        game.duel_order(order, 0, False)
        assert not game.send(order)  # The first landing used this drop.
    return folder


def expedition(games, receipt, report, outage, plan):
    def unit(i, uid):
        return next(u for u in games[i].send(f"duel view {i}")["player"]["units"] if u["id"] == uid)

    for i, (game, row) in enumerate(zip(games, plan)):
        uid, x, y = row["unit"], row["x"], row["y"]
        fields = [uid, row["mission"], row["origin"], row["tile"]]
        assert game.send(f"duel view drop {uid} {x} {y}") == [0, i, -78, *fields, 0]
        assert collect(receipt, report) == f"duel unitmission {i} " + " ".join(map(str, fields))
        assert (unit(i, uid)["x"], unit(i, uid)["y"]) == (x, y)

        worker, build, (x, y) = row["worker"], row["road"], row["site"]
        click = game.send(f"duel view improve {worker} {build}")
        assert click == dict(sent=0, order=[0, i, worker, 33, x, y, build, 0]), click
        assert collect(receipt, report) == f"duel build {i} {worker} {build} {x} {y}"
        assert all(g.send(f"duel view roadwork {i} {worker}") for g in games)
    if outage == "unitmission":
        assert all(len(rows) == 1 and rows[0]["joined"] == 1 for rows in report["recoveries"])


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        args = arguments(__doc__)
        plan = json.loads((args.stage.resolve() / "expedition.json").read_text())
        play(args, lambda *rest: expedition(*rest, plan), Expedition, assigned=True)
