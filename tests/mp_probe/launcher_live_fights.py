# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Attack from a distance and from the water, and settle two orders of the same moment one after the other.

Prepare it from a stage, then run it with local_launcher.py --seats 2.
"""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
import tempfile

from launcher_live import play, shared_opening
from launcher_live_opening import collect
from launcher_live_turns import Player
from online import arguments
from run import DLL


class Field(Player):
    def _launch(self, args, settings):
        settings.pop("CHM_PROBE_STEP_FAULT", None)
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write("""
do
    local U, used = GameInfoTypes, {}
    local E, SE, SW, W, NW, NE = 1, 2, 3, 4, 5, 0
    local function near(plot, r, test)
        for i = 0, Map.GetNumPlots()-1 do
            local p = Map.GetPlotByIndex(i)
            if Map.PlotDistance(p:GetX(), p:GetY(), plot:GetX(), plot:GetY()) <= r and not test(p, i) then return false end
        end
        return true
    end
    -- An empty and unowned disc of flat grass, apart from every other scene.
    local width, height = Map.GetGridSize()
    local function field(r)
        for _, natural in ipairs {true, false} do for i = 0, Map.GetNumPlots()-1 do
            local c = Map.GetPlotByIndex(i)
            if c:GetY() > r and c:GetY() < height - r - 1 and c:GetX() > r and c:GetX() < width - r - 1
                and near(c, r + 1, function(_, j) return not used[j] end) and near(c, r, function(p)
                    return p:GetNumUnits() == 0 and not p:IsCity() and p:GetOwner() < 0 and
                        not (natural and (p:IsWater() or p:IsMountain()))
                end) then
                near(c, r, function(p, j)
                    used[j] = true
                    p:SetFeatureType(-1)
                    p:SetImprovementType(-1)
                    p:SetResourceType(-1)
                    p:SetPlotType(PlotTypes.PLOT_LAND, false, false)
                    p:SetTerrainType(U.TERRAIN_GRASS, false, false)
                    return true
                end)
                Map.RecalculateAreas()
                return c
            end
        end end
        error("No field of radius " .. r)
    end
    local function step(plot, ...)
        for _, d in ipairs {...} do plot = Map.PlotDirection(plot:GetX(), plot:GetY(), d) end
        return plot
    end
    local old = DuelRequest
    function DuelRequest(text, state)
        local x1, y1, x2, y2 = text:match("^duel view apart (%d+) (%d+) (%d+) (%d+)$")
        if x1 then return tostring(Map.PlotDistance(tonumber(x1), tonumber(y1), tonumber(x2), tonumber(y2))) end
        if text ~= "duel view fights" then return old(text, state) end
        Teams[0]:Meet(1, true)
        Teams[0]:DeclareWar(1, false)
        for i = 0, 1 do Teams[i]:SetHasTech(U.TECH_OPTICS, true, i, false) end
        local out = {}
        local function put(name, seat, plot, kind, hp)
            local u = assert(Players[seat]:InitUnit(U["UNIT_" .. kind], plot:GetX(), plot:GetY()), name)
            if hp then u:SetDamage(u:GetMaxHitPoints() - hp, -1) end
            out[#out+1] = string.format('"%s":{"owner":%d,"id":%d,"x":%d,"y":%d}', name, seat, u:GetID(), plot:GetX(), plot:GetY())
            return u
        end
        local function mark(name, plot)
            out[#out+1] = string.format('"%s":{"x":%d,"y":%d}', name, plot:GetX(), plot:GetY())
        end
        -- A landing on a defended beach.
        for i = 0, Map.GetNumPlots()-1 do
            local sea = Map.GetPlotByIndex(i)
            if not out.sea and sea:IsWater() and not sea:IsLake() and sea:GetTerrainType() == U.TERRAIN_COAST
                and sea:GetFeatureType() < 0 and sea:GetNumUnits() == 0 and not used[i] then
                for d = 0, 5 do
                    local land = step(sea, d)
                    if not out.sea and land and not land:IsWater() and not land:IsMountain() and not land:IsCity() and land:GetOwner() < 0
                        and land:GetNumUnits() == 0 and near(land, 1, function(p, j) return not used[j] and p:GetNumUnits() == 0 end) then
                        out.sea = true
                        near(land, 1, function(_, j) used[j] = true return true end)
                        land:SetFeatureType(-1)
                        land:SetImprovementType(-1)
                        local u = put("marine", 0, sea, "WARRIOR")
                        if not u:IsEmbarked() then u:Embark(sea) end
                        assert(u:IsEmbarked())
                        put("beach", 1, land, "WARRIOR")
                    end
                end
            end
        end
        assert(out.sea, "No beach")
        -- A Submarine that nobody sees from two tiles away guards a Work Boat.
        local function open(i)
            local p = Map.GetPlotByIndex(i)
            return p:IsWater() and not p:IsLake() and p:GetTerrainType() == U.TERRAIN_COAST and p:GetFeatureType() < 0
                and p:GetNumUnits() == 0 and p:GetOwner() < 0 and not used[i]
        end
        for i = 0, Map.GetNumPlots()-1 do
            local bay = open(i) and Map.GetPlotByIndex(i)
            local way = bay and step(bay, E)
            local next = way and step(way, E)
            if next and not out.bay and open(way:GetPlotIndex()) and open(next:GetPlotIndex()) then
                out.bay, used[i], used[way:GetPlotIndex()], used[next:GetPlotIndex()] = true, true, true, true
                put("raider", 0, bay, "TRIREME")
                put("boat", 1, next, "WORKBOAT")
                assert(put("sub", 1, next, "SUBMARINE"):IsInvisible(0, false))
            end
        end
        assert(out.bay, "No bay")
        -- The defender can leave its tile while its own order is on the way.
        local c = field(2)
        put("chaser", 0, c, "WARRIOR")
        put("slinger", 1, step(c, E), "INCAN_SLINGER")
        mark("refuge", step(c, NE, NE))
        -- The dying warrior holds up the archer that walks past.
        c = field(2)
        put("dying", 0, c, "WARRIOR", 1)
        put("guard", 1, step(c, E), "WARRIOR")
        put("archer", 1, step(c, W), "ARCHER")
        mark("past", step(c, NW))
        -- An archer does not fight on foot, but it catches a civilian. It cannot storm the tile of a warrior.
        c = field(2)
        put("catcher", 0, c, "ARCHER")
        put("worker", 1, step(c, E, E), "WORKER")
        put("wall", 1, step(c, W), "WARRIOR")
        -- A rider can reach and hit a unit three tiles away. A tired warrior only comes closer.
        c = field(2)
        put("rider", 0, step(c, W), "HORSEMAN")
        put("prey", 1, step(c, E, E), "WARRIOR")
        put("spotter", 0, step(c, NE, NE), "SCOUT")
        c = field(2)
        put("walker", 0, step(c, W), "WARRIOR"):SetMoves(GameDefines.MOVE_DENOMINATOR)
        put("post", 1, step(c, E), "WARRIOR")
        -- An enemy waits where a wounded rider cannot see it.
        c = field(3)
        put("lost", 0, step(c, W, W), "HORSEMAN", 1)
        put("ambush", 1, step(c, E, E), "SPEARMAN")
        -- Both players hit the same barbarian.
        c = field(1)
        put("left", 0, step(c, W), "WARRIOR")
        put("right", 1, step(c, E), "WARRIOR")
        put("brute", GameDefines.BARBARIAN_PLAYER, c, "BARBARIAN_SWORDSMAN")
        return "{" .. table.concat(out, ",") .. "}"
    end
end
""")
        super()._launch(args, settings)


def field(folder, save, name):
    return Field(folder.parent, DLL, folder / name, save, dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server"), "duel")


def prepare(stage):
    folder = Path(tempfile.mkdtemp(prefix="fights-", dir=stage.parent))
    with field(folder, stage / "seed/saves/Probe.Civ5Save", "seed") as game:
        for i in (0, 1):
            hand = game.send(f"duel view {i}")["player"]["draft"]
            game.duel_order(f"duel draft {i} pick {hand['round']} {2-i} {hand['revision']}", 0, False)
        game.duel_order("duel prepare", 0, False)
        plan = game.send("duel view fights")
        (folder / "plan.json").write_text(json.dumps(plan))
        (folder / "baseline.json").write_text(json.dumps(game.send("state")))
        game.send("save")
    return folder


def fights(games, receipt, report, outage):
    plan = json.loads((games[0].run.parents[1] / "plan.json").read_text())

    def units(i):
        return {u["id"]: u for u in games[i].send(f"duel view {i}")["player"]["units"]}

    def unit(name):
        return units(plan[name]["owner"]).get(plan[name]["id"])

    def click(name, target, mission=-22):
        actor, goal = plan[name], plan[target]
        made = games[actor["owner"]].send(f"duel click {actor['id']} {goal['x']} {goal['y']}")["order"]
        assert made[1:6] == [actor["owner"], actor["id"], mission, goal["x"], goal["y"]], (name, made)

    def step():
        words = collect(receipt, report).split()
        assert words[:2] == ["duel", "steps"] and len(words) in (3, 14), words
        return list(map(int, words[3:]))

    def both(*clicks):
        # Two threads can meet in one window of 20 ms. Either order may come first.
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(lambda c: click(*c), clicks))
        return {name: next((s for s in rows if s and s[1] == plan[name]["id"] and s[0] == plan[name]["owner"]), None)
                for rows in [[step(), step()]] for name, *_ in clicks}

    def distance(name, at):
        return games[0].send(f"duel view apart {plan[name]['x']} {plan[name]['y']} {at['x']} {at['y']}")

    click("rider", "prey")
    step()
    rider, prey = unit("rider"), unit("prey")
    assert rider["xp"] and prey["hp"] < 100 and distance("prey", rider) == 1, (rider, prey)
    click("walker", "post")
    step()
    walker = unit("walker")
    assert not walker["xp"] and walker["moves"] <= 0 and unit("post")["hp"] == 100, walker
    assert distance("post", walker) < distance("post", plan["walker"]), walker
    click("marine", "beach")
    step()
    assert unit("beach")["hp"] < 100, unit("beach")
    click("raider", "boat")
    step()
    assert not unit("raider") or unit("sub")["hp"] < 100, (unit("raider"), unit("boat"), unit("sub"))
    click("catcher", "worker")
    step()
    assert not unit("worker") and any(u["type"] == "UNIT_WORKER" for u in units(0).values()), unit("catcher")
    click("lost", "ambush", 0)
    assert step()[5:8] == [-1, -1, 0] and not unit("lost") and unit("ambush")["xp"]
    print("Attacks from afar, from the water, at civilians and in the fog are settled", flush=True)

    hits = both(("left", "brute"), ("right", "brute"))
    assert all(hits.values()) and unit("left")["xp"] and unit("right")["xp"], hits
    print("Both players hit the same barbarian", flush=True)
    walks = both(("dying", "guard"), ("archer", "past", 0))
    assert all(walks.values()) and not unit("dying"), walks
    chase = both(("chaser", "slinger"), ("slinger", "refuge", 0))
    print("Order against a unit that may leave:", chase, flush=True)

    # Next turn the walker comes closer on its own. As in Civ V, it does not strike without a new order.
    post = plan["post"]
    resume = f"duel resume 1 0 {plan['walker']['id']} {post['x']} {post['y']} 0 0"
    seen = []

    def skip(turn):
        for i, game in enumerate(games):
            for uid in game.send("duel view needs")["ready"]:
                if turn and uid == plan["walker"]["id"] and i == 0:
                    continue
                assert game.send(f"duel view action {uid} 4")["order"]
                while not (command := collect(receipt, report)).startswith(f"duel skip {i} {uid} "):
                    assert command == resume, command
                    seen.append(command)

    skip(0)
    for i, game in enumerate(games):
        assert game.send("duel view endnow") == [1, 0, i, 13], game.send("duel view needs")
        assert collect(receipt, report) == f"duel complete {i}"
    shared_opening(1, receipt, report)
    skip(1)
    if not seen:
        assert collect(receipt, report) == resume
    walker = unit("walker")
    assert distance("post", walker) == 1 and not walker["xp"] and unit("post")["hp"] == 100, walker
    print("The walker stands beside its target", flush=True)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        play(arguments(__doc__), fights, client=Field, assigned=True)
