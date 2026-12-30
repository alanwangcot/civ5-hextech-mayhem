# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Walk between enemies, through fog and into an empty camp, with a late screen and across an End Turn."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
import tempfile
import time

from launcher_live import play
from launcher_live_opening import collect
from launcher_live_turns import Player
from online import arguments
from run import DLL


class Paths(Player):
    def _launch(self, args, settings):
        settings.pop("CHM_PROBE_STEP_FAULT", None)
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write("""
do
    -- A row of flat grass for each seat. Column and row count from its western end.
    local function tile(origin, column, row)
        local hex = origin[1] - math.floor(origin[2] / 2) + column
        local y = origin[2] + row
        return Map.GetPlot(hex + math.floor(y / 2), y)
    end
    local function rows()
        local found = {}
        for i = 0, Map.GetNumPlots()-1 do
            local plot = Map.GetPlotByIndex(i)
            local origin, free = {plot:GetX(), plot:GetY()}, true
            for column = -1, 10 do for row = -1, 1 do
                local p = tile(origin, column, row)
                free = free and p and p:GetNumUnits() == 0 and p:GetOwner() < 0
            end end
            for _, other in ipairs(found) do
                free = free and Map.PlotDistance(plot:GetX(), plot:GetY(), unpack(other)) > 12
            end
            for seat = 0, 1 do for unit in Players[seat]:Units() do
                free = free and Map.PlotDistance(plot:GetX(), plot:GetY(), unit:GetX(), unit:GetY()) > 4
            end end
            if free then found[#found+1] = origin end
            if #found == 2 then return found end
        end
    end
    local old = DuelRequest
    function DuelRequest(text, state)
        local seat, x, y = text:match("^duel view sees ([01]) (%d+) (%d+)$")
        if seat then return tostring(Map.GetPlot(tonumber(x), tonumber(y)):IsVisible(tonumber(seat), false)) end
        if text == "duel view takeback" then return tostring(Game.ChmProbeReopenTurn()) end
        if text == "duel view hitch" then
            local start = Game.GetTickCount and Game.GetTickCount() or os.clock() * 1000
            repeat until (Game.GetTickCount and Game.GetTickCount() or os.clock() * 1000) - start > 1500
            return "true"
        end
        if text ~= "duel view stage paths" then return old(text, state) end
        local out = {}
        Teams[0]:DeclareWar(1)
        for i, origin in ipairs(assert(rows(), "No room for the test")) do
            local seat = i - 1
            for column = -1, 10 do for row = -1, 1 do
                local p = tile(origin, column, row)
                p:SetWOfRiver(false, FlowDirectionTypes.NO_FLOWDIRECTION)
                p:SetNWOfRiver(false, FlowDirectionTypes.NO_FLOWDIRECTION)
                p:SetNEOfRiver(false, FlowDirectionTypes.NO_FLOWDIRECTION)
                p:SetPlotType(PlotTypes.PLOT_LAND, false, false)
                p:SetTerrainType(GameInfoTypes.TERRAIN_GRASS, false, false)
                p:SetFeatureType(-1)
                p:SetResourceType(-1, 0)
                p:SetImprovementType(-1)
            end end
            local function add(owner, kind, column, row)
                local p = tile(origin, column, row)
                return Players[owner]:InitUnit(GameInfoTypes[kind], p:GetX(), p:GetY())
            end
            local function at(column, row)
                local p = tile(origin, column, row)
                return string.format("[%d,%d]", p:GetX(), p:GetY())
            end
            -- A Hakkapeliitta lends its movement to the general, who has less once they part.
            local rider = add(seat, "UNIT_SWEDISH_HAKKAPELIITTA", 0, 0)
            local walker = add(seat, "UNIT_GREAT_GENERAL", 0, 0)
            walker:SetMoves(walker:MaxMoves())
            assert(walker:MaxMoves() == 4 * GameDefines.MOVE_DENOMINATOR)
            add(1 - seat, "UNIT_WARRIOR", 3, -1)
            add(1 - seat, "UNIT_WARRIOR", 2, 1)
            local guard = add(seat, "UNIT_WARRIOR", 2, 0)
            guard:SetMoves(guard:MaxMoves() + GameDefines.MOVE_DENOMINATOR)
            -- In the second row an enemy can step onto the goal of that warrior.
            local foe = seat == 1 and add(0, "UNIT_WARRIOR", 5, -1):GetID() or -1
            -- The rest of the row crosses land that nobody sees.
            local scout = add(seat, "UNIT_SCOUT", 4, 0)
            add(seat, "UNIT_WARRIOR", 10, 0)
            local archer = add(seat, "UNIT_ARCHER", 9, 1)
            tile(origin, 10, 1):SetImprovementType(GameInfoTypes.IMPROVEMENT_BARBARIAN_CAMP)
            out[i] = string.format('{"scout":%d,"walker":%d,"archer":%d,"guard":%d,"rider":%d,"foe":%d,"far":%s,"near":%s,"camp":%s,"past":%s,"home":%s,"front":%s}',
                scout:GetID(), walker:GetID(), archer:GetID(), guard:GetID(), rider:GetID(), foe,
                at(9, 0), at(3, 0), at(10, 1), at(4, 0), at(0, 0), at(2, 0))
        end
        Map.RecalculateAreas()
        return "[" .. table.concat(out, ",") .. "]"
    end
end
""")
        super()._launch(args, settings)


def prepare(stage):
    folder = Path(tempfile.mkdtemp(prefix="paths-", dir=stage.parent))
    env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    with Paths(stage.parent, DLL, folder / "seed", stage / "seed/saves/Probe.Civ5Save", env, "duel") as game:
        for i in (0, 1):
            hand = game.send(f"duel view {i}")["player"]["draft"]
            game.duel_order(f"duel draft {i} pick {hand['round']} {2-i} {hand['revision']}", 0, False)
        game.duel_order("duel prepare", 0, False)
        (folder / "paths.json").write_text(json.dumps(game.send("duel view stage paths")))
        (folder / "baseline.json").write_text(json.dumps(game.send("state")))
        game.send("save")
    return folder


def paths(games, receipt, report, outage):
    scene = json.loads((games[0].run.parents[1] / "paths.json").read_text())

    def own(i, uid):
        return next(u for u in games[i].send(f"duel view {i}")["player"]["units"] if u["id"] == uid)

    def same(a, b):
        # Each game also reports its own time of arrival.
        assert (a["settled"], a["command"]) == (b["settled"], b["command"]), (a, b)

    def go(i, uid, goal):
        before = own(i, uid)
        click = games[i].send(f"duel push {uid} {goal[0]} {goal[1]}")
        assert click["order"], (click, before, goal)
        rows = {i: receipt(i)}
        assert "command" in rows[i], (before, goal, rows[i])
        rows[1-i] = receipt(1-i)
        same(rows[0], rows[1])
        assert rows[i]["command"].startswith("duel steps"), rows
        report["decisions"].append(dict(receipts=[rows[0], rows[1]]))
        after = own(i, uid)
        print("Seat", i, before["type"], (before["x"], before["y"], before["moves"]), "to", goal, "is at",
              (after["x"], after["y"], after["moves"]), flush=True)
        return after

    def general(i, row):
        # The last step passes between two enemies and costs the movement of a general alone.
        walker = go(i, row["walker"], row["near"])
        assert [walker["x"], walker["y"]] == row["near"], walker

    def fog(i, row):
        # Another unit sees the goal. Nobody sees the land in between.
        x, y = row["far"]
        seen = [games[i].send(f"duel view sees {i} {x-n} {y}") for n in range(5)]
        assert seen[0] and not all(seen), seen
        scout = go(i, row["scout"], row["far"])
        assert scout["moves"] <= 0 and [scout["x"], scout["y"]] != row["far"], scout

    def camp(i, row):
        gold = games[i].send(f"duel view {i}")["player"]["gold"]
        archer = go(i, row["archer"], row["camp"])
        assert [archer["x"], archer["y"]] == row["camp"], archer
        assert games[i].send(f"duel view {i}")["player"]["gold"] > gold, "No reward for the empty camp"

    def route(i, row):
        # The first step costs a full turn of movement, and this unit has more than that.
        guard = go(i, row["guard"], row["past"])
        assert [guard["x"], guard["y"]] == row["near"] and guard["moves"] == 60, guard

    def hitch(i, row):
        # The other game stands still while this unit walks there and back. Neither
        # walk may wait there for the helper's next pulse, three seconds later.
        with ThreadPoolExecutor(1) as pool:
            still = pool.submit(games[1-i].send, "duel view hitch")
            mine = []
            for goal in (row["front"], row["home"]):
                assert games[i].send(f"duel push {row['rider']} {goal[0]} {goal[1]}")["order"]
                mine.append(receipt(i))
            assert still.result()
        start = time.monotonic()
        theirs = [receipt(1-i), receipt(1-i)]
        took = time.monotonic() - start
        for a, b in zip(mine, theirs):
            same(a, b)
        report["decisions"] += [dict(receipts=[r, r]) for r in mine]
        print("The other game caught up in", round(took, 2), "s", [r["command"] for r in mine], flush=True)
        assert took < 1.5, took

    def ending(i, row):
        # Civ V goes on with the same order when the player ends the turn.
        taken = row["foe"] >= 0
        if taken:
            foe = go(1-i, row["foe"], row["past"])
            assert [foe["x"], foe["y"]] == row["past"], foe
        before = own(i, row["guard"])
        print("End Turn", games[i].send("turngate force"), flush=True)
        assert collect(receipt, report).startswith(f"duel resume 0 {i} {before['id']} ")
        # The press follows by itself. Take it back, so that the turn stays open.
        assert collect(receipt, report) == f"duel complete {i}"
        assert games[i].send("duel view takeback")
        assert collect(receipt, report) == f"duel reopen {i}"
        guard = own(i, row["guard"])
        if taken:
            # An enemy stands on the goal. The unit asks for a new order and does not attack.
            assert guard == before and own(1-i, row["foe"]) == foe, (before, guard)
        else:
            assert [guard["x"], guard["y"]] == row["past"], guard

    failed = []
    for case in (general, fog, camp, route, hitch, ending):
        for i, row in enumerate(scene):
            try:
                case(i, row)
            except Exception as error:
                print("FAILED", case.__name__, i, repr(error)[:600], flush=True)
                failed.append(case.__name__)
    assert not failed, failed


if __name__ == "__main__":
    if sys.argv[1:2] == ["--prepare"]:
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        play(arguments(__doc__), paths, Paths, assigned=True)
