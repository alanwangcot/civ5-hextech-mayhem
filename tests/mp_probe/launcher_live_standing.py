# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Replace, extend and stop orders that units already have. Set CHM_TEST_OUTAGE=sametype to lose the first Alt command."""
import json
from pathlib import Path
import sys
import tempfile
import time

from launcher_live import play, shared_opening
from launcher_live_opening import collect
from launcher_live_turns import Player
from online import arguments
from run import DLL

WAKE, CANCEL_ALL, STOP, BUILD = 3, 5, 6, 33


class Standing(Player):
    def _launch(self, args, settings):
        settings.pop("CHM_PROBE_STEP_FAULT", None)
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
do
    local old = DuelRequest
    local T = GameInfoTypes
    local used = {}
    local function open(plot, accept)
        return plot and not used[plot:GetPlotIndex()] and plot:GetNumUnits() == 0 and not plot:IsWater()
            and not plot:IsMountain() and not plot:IsImpassable() and not plot:IsCity() and not plot:IsGoody()
            and plot:GetImprovementType() == -1 and (not accept or accept(plot))
    end
    -- Connected open tiles, each one step from the last.
    local function chain(from, count, accept)
        if count == 0 then return {} end
        for direction = 0, 5 do
            local plot = Map.PlotDirection(from:GetX(), from:GetY(), direction)
            if open(plot, accept) then
                used[plot:GetPlotIndex()] = true
                local rest = chain(plot, count - 1)
                if rest then
                    table.insert(rest, 1, plot)
                    return rest
                end
                used[plot:GetPlotIndex()] = nil
            end
        end
    end
    local function place(seat, kind, count, accept)
        local home = Players[seat]:GetCapitalCity()
        local unit = Players[seat]:InitUnit(T["UNIT_" .. kind], home:GetX(), home:GetY())
        local plots
        for radius = 0, 3 do
            for i = 0, Map.GetNumPlots()-1 do
                local from = Map.GetPlotByIndex(i)
                if not plots and Map.PlotDistance(from:GetX(), from:GetY(), home:GetX(), home:GetY()) == radius then
                    plots = chain(from, count, accept and function(plot) return accept(unit, plot) end)
                end
            end
        end
        assert(plots, "No open tiles for " .. kind)
        unit:SetXY(plots[1]:GetX(), plots[1]:GetY())
        local rows = {}
        for i, plot in ipairs(plots) do
            rows[i] = string.format("[%d,%d,%d]", plot:GetX(), plot:GetY(), plot:GetPlotIndex())
        end
        return unit, string.format('{"id":%d,"path":[%s]}', unit:GetID(), table.concat(rows, ",")), plots
    end
    local function held()
        assert(ProbeNativeSends() == 0)
        return "[" .. table.concat({Game.ChmProbeOrder(Game.GetActivePlayer())}, ",") .. "]"
    end
    local function field(unit, plot)
        return plot:GetOwner() == unit:GetOwner() and plot:GetRouteType() == -1 and
            unit:CanBuild(plot, T.BUILD_FARM) and unit:CanBuild(plot, T.BUILD_ROAD)
    end
    function DuelRequest(text, state)
        if text == "duel view standing setup" then
            local rows = {}
            for seat = 0, 1 do
                local team = Teams[Players[seat]:GetTeam()]
                for _, tech in ipairs({"TECH_AGRICULTURE", "TECH_THE_WHEEL"}) do team:SetHasTech(T[tech], true, seat, false) end
                local home = Players[seat]:GetCapitalCity()
                for i = 0, Map.GetNumPlots()-1 do
                    local plot = Map.GetPlotByIndex(i)
                    if plot:GetOwner() == -1 and Map.PlotDistance(plot:GetX(), plot:GetY(), home:GetX(), home:GetY()) <= 3 then
                        plot:SetOwner(seat, home:GetID())
                    end
                end
                local farmer, a, plots = place(seat, "WORKER", 3, field)
                -- This farm needs two turns. The road in front of it takes longer.
                plots[1]:ChangeBuildProgress(T.BUILD_FARM, math.max(1, plots[1]:GetBuildTime(T.BUILD_FARM, seat)
                    - 2 * farmer:WorkRate(true) + 1), seat)
                local _, b = place(seat, "WORKER", 2, field)
                local _, c = place(seat, "WORKER", 2, field)
                local scout, d = place(seat, "SCOUT", 3)
                scout:SetMoves(0)
                local _, e = place(seat, "SCOUT", 1)
                local _, f = place(seat, "SCOUT", 1)
                local _, g = place(seat, "ARTIST", 1)
                rows[#rows+1] = string.format('{"farmer":%s,"switcher":%s,"sleeper":%s,"scout":%s,"rovers":[%s,%s],"artist":%s}',
                    a, b, c, d, e, f, g)
            end
            return string.format('{"farm":%d,"road":%d,"golden":%d,"units":[%s]}', T.BUILD_FARM, T.BUILD_ROAD,
                T.MISSION_GOLDEN_AGE, table.concat(rows, ","))
        end
        local owner, id = text:match("^duel view standing ([01]) (%d+)$")
        if owner then
            local unit = Players[tonumber(owner)]:GetUnitByID(tonumber(id))
            if not unit then return "null" end
            return string.format('{"tile":%d,"last":%d,"moves":%d,"ready":%s,"build":%d,"asleep":%s,"automated":%s,' ..
                '"farm":%s,"road":%s}', unit:GetPlot():GetPlotIndex(), unit:LastMissionPlot():GetPlotIndex(), unit:GetMoves(),
                tostring(unit:IsReadyToMove()), unit:GetBuildType(), tostring(unit:GetActivityType() == ActivityTypes.ACTIVITY_SLEEP),
                tostring(unit:IsAutomated()), tostring(unit:GetPlot():GetImprovementType() == T.IMPROVEMENT_FARM),
                tostring(unit:GetPlot():GetRouteType() >= 0))
        end
        local uid, command = text:match("^duel view alt (%d+) (%d+)$")
        if uid then
            assert(ProbeSelect(tonumber(uid)))
            Game.SelectionListGameNetMessage(GameMessageTypes.GAMEMESSAGE_DO_COMMAND, tonumber(command),
                tonumber(command) == CommandTypes.COMMAND_AUTOMATE and GameInfo.Automates.AUTOMATE_EXPLORE.ID or -1, -1, 0, true)
            return held()
        end
        local uid, mission, x, y, shift = text:match("^duel view order (%d+) ([%u_]+) (%-?%d+) (%-?%d+) ([01])$")
        if not uid then return old(text, state) end
        assert(ProbeSelect(tonumber(uid)))
        Game.SelectionListGameNetMessage(GameMessageTypes.GAMEMESSAGE_PUSH_MISSION, assert(T["MISSION_" .. mission]),
            tonumber(x), tonumber(y), 0, false, shift == "1")
        return held()
    end
end
""")
        super()._launch(args, settings)


def prepare(stage):
    folder = Path(tempfile.mkdtemp(prefix="standing-", dir=stage.parent))
    with Standing(stage.parent, DLL, folder / "seed", stage / "seed/saves/Probe.Civ5Save",
                  dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server"), "duel") as game:
        for i in (0, 1):
            hand = game.send(f"duel view {i}")["player"]["draft"]
            game.duel_order(f"duel draft {i} pick {hand['round']} {2-i} {hand['revision']}", 0, False)
        game.duel_order("duel prepare", 0, False)
        plan = game.send("duel view standing setup")
        (folder / "standing.json").write_text(json.dumps(plan))
        (folder / "baseline.json").write_text(json.dumps(game.send("state")))
        game.send("save")

        row = plan["units"][0]
        worker, scout, artist = row["farmer"], row["scout"], row["artist"]
        uid, (site, second, _) = worker["id"], [tile for _, _, tile in worker["path"]]
        start, goal = scout["path"][0][2], scout["path"][1][2]
        for bad in (f"queuemove 0 {uid} {site} -1 {second}",            # It can still move
                    f"queuemove 0 {uid} {site} 0 {second}",             # A ready unit starts at once
                    f"queueroute 0 {uid} {site} 0 {second}",
                    f"queueroute 0 {scout['id']} {start} 0 {goal}",     # Scouts cannot build
                    f"queuemove 0 {scout['id']} {goal} -1 {goal}",      # The scout is elsewhere
                    f"queuemove 1 {scout['id']} {start} -1 {goal}",
                    f"sametype 0 {uid} {site} {WAKE}",                  # Nobody is asleep
                    f"sametype 0 {uid} {site} 2",                       # Automation starts one unit at a time
                    f"sametype 0 {uid} {site} 7"):                      # So does Disband
            assert game.send("duel " + bad) is False, bad
        game.duel_order(f"duel stance 0 {artist['id']} 5 {artist['path'][0][0]} {artist['path'][0][1]}", 0, False)
        tile = artist["path"][0][2]
        assert game.send(f"duel sametype 1 {artist['id']} {tile} {WAKE}") is False
        assert game.send(f"duel sametype 0 {artist['id']} {tile+1} {WAKE}") is False
        game.duel_order(f"duel sametype 0 {artist['id']} {tile} {WAKE}", 0, False)
        assert game.send(f"duel sametype 0 {artist['id']} {tile} {WAKE}") is False
    return folder


def standing(games, receipt, report, outage, plan):
    farm, road = plan["farm"], plan["road"]

    def unit(i, uid):
        for game in games:
            for _ in range(500):
                if not game.send("duel view units busy"):
                    break
                time.sleep(.01)
            else:
                raise AssertionError(f"Movement stalled for seat {i} unit {uid}")
        a, b = [game.send(f"duel view standing {i} {uid}") for game in games]
        assert a == b, (i, uid, a, b)
        return a

    def order(turn, i, uid, click, held, command):
        got = games[i].send(f"duel view {click}")
        assert got == [turn, i, *held, *[0] * (6 - len(held))], (click, got)
        got = collect(receipt, report)
        assert got == command, (got, command)
        return unit(i, uid)

    def build(turn, i, worker, item, at=0):
        uid, (x, y, _) = worker["id"], worker["path"][at]
        after = order(turn, i, uid, f"order {uid} BUILD {item} -1 0", [uid, BUILD, x, y, item], f"duel build {i} {uid} {item} {x} {y}")
        assert after["build"] == item and not after["ready"], after
        return after

    def sleep(turn, i, target):
        uid, (x, y, _) = target["id"], target["path"][0]
        after = order(turn, i, uid, f"order {uid} SLEEP -1 -1 0", [uid, 5, x, y], f"duel stance {i} {uid} 5 {x} {y}")
        assert after["asleep"], after

    def later(turn, i, uid, start, target, count=-1, shift=0, mission="MOVE_TO"):
        x, y, index = target
        tag, name = (-92, "queueroute") if mission == "ROUTE_TO" else (-87, "queuemove")
        after = order(turn, i, uid, f"order {uid} {mission} {x} {y} {shift}", [tag, uid, start, count, index],
                      f"duel {name} {i} {uid} {start} {count} {index}")
        assert after["tile"] == start and after["last"] == index, after
        return after

    def alt(turn, i, uid, command):
        tile = unit(i, uid)["tile"]
        return order(turn, i, uid, f"alt {uid} {command}", [-91, uid, tile, command], f"duel sametype {i} {uid} {tile} {command}")

    def close(turn, resumes=(None, None)):
        for i, game in enumerate(games):
            science = game.send("duel view research")
            if science:
                assert game.send(f"duel view science popup {min(science)}")
                assert collect(receipt, report) == f"duel research {i} {min(science)}"
            for uid in game.send("duel view needs")["ready"]:
                assert game.send(f"duel view action {uid} 4")["order"]
                command = collect(receipt, report)
                assert command.startswith(f"duel skip {i} {uid} "), command
        for i, game in enumerate(games):
            # A unit on its way goes on first. End Turn follows it.
            sent = game.send("duel view endnow")
            assert sent == ([] if resumes[i] else [turn+1, turn, i, 13]), game.send("duel view needs")
            if resumes[i]:
                assert collect(receipt, report) == resumes[i]
            assert collect(receipt, report) == f"duel complete {i}"
        shared_opening(turn + 1, receipt, report)

    for i, row in enumerate(plan["units"]):
        # A farm, then two more jobs with Shift held.
        worker = row["farmer"]
        uid, (first, second, third) = worker["id"], worker["path"]
        build(0, i, worker, farm)
        later(0, i, uid, first[2], second, 1, 1)
        after = later(0, i, uid, first[2], third, 2, 1, "ROUTE_TO")
        assert after["build"] == farm, after

        # A plain click on a scout without movement sets and replaces its route.
        scout = row["scout"]
        later(0, i, scout["id"], scout["path"][0][2], scout["path"][1])
        later(0, i, scout["id"], scout["path"][0][2], scout["path"][2])

        # Alt wakes every worker. The farmer has no order to wake from.
        build(0, i, row["switcher"], farm)
        sleep(0, i, row["sleeper"])
        sleep(0, i, row["artist"])
        first = len(report["decisions"]) + 1
        assert alt(0, i, row["sleeper"]["id"], WAKE)["ready"]
        if outage == "sametype" and i == 0:
            assert all(len(rows) == 1 and rows[0]["joined"] == first for rows in report["recoveries"]), report["recoveries"]
        assert unit(i, row["artist"]["id"])["asleep"]
        assert unit(i, uid)["build"] == farm and unit(i, row["switcher"]["id"])["build"] == farm

        # A sleeping unit can work or be spent without waking it first.
        sleep(0, i, row["sleeper"])
        build(0, i, row["sleeper"], road)
        artist = row["artist"]
        x, y, tile = artist["path"][0]
        got = games[i].send(f"duel view order {artist['id']} GOLDEN_AGE -1 -1 0")
        assert got[:6] == [0, i, -35, artist["id"], tile, plan["golden"]], got
        assert collect(receipt, report) == f"duel expend {i} {artist['id']} {tile} {plan['golden']} {got[6]}"
        assert unit(i, artist["id"]) is None

        # Alt starts automation for one scout, as in Civ V, and stops it for all.
        rovers = [r["id"] for r in row["rovers"]]
        for rover in rovers:
            tile = unit(i, rover)["tile"]
            assert games[i].send(f"duel view alt {rover} 2")[:6] == [0, i, -81, rover, tile, 2]
            assert collect(receipt, report).startswith(f"duel automate {i} {rover} {tile} 2 ")
            assert unit(i, rover)["automated"] and not unit(i, scout["id"])["automated"]
        assert not alt(0, i, rovers[0], STOP)["automated"] and not unit(i, rovers[1])["automated"]
        # Alt+Cancel All also clears the other scout's route.
        for rover in rovers[:1]:
            at = unit(i, rover)
            if at["moves"] <= 0:
                spot = scout["path"][0]
                later(0, i, rover, at["tile"], spot)
                after = alt(0, i, rover, CANCEL_ALL)
                assert after["last"] == after["tile"], after
                at = unit(i, scout["id"])
                assert at["last"] == at["tile"], at
                later(0, i, scout["id"], scout["path"][0][2], scout["path"][2])
    close(0)

    for i, row in enumerate(plan["units"]):
        # A new build or a move replaces the running one without a Cancel.
        after = build(1, i, row["switcher"], road)
        assert after["last"] == after["tile"], after
        worker = row["sleeper"]
        uid, (x, y, tile) = worker["id"], worker["path"][1]
        got = games[i].send(f"duel view order {uid} MOVE_TO {x} {y} 0")
        assert got == [1, i, uid, 0, x, y, 0, 0], got
        assert collect(receipt, report).startswith("duel steps ")
        after = unit(i, uid)
        assert after["tile"] == after["last"] == tile and after["build"] < 0, after
        assert unit(i, row["farmer"]["id"])["build"] == farm
    routes = []
    for i, row in enumerate(plan["units"]):
        x, y, _ = row["scout"]["path"][2]
        routes.append(f"duel resume 1 {i} {row['scout']['id']} {x} {y} 0 0")
    close(1, routes)

    # The farm is done. The farmer walks on, then starts the road.
    legs = []
    for i, row in enumerate(plan["units"]):
        first, second, third = row["farmer"]["path"]
        after = unit(i, row["farmer"]["id"])
        assert after["tile"] == first[2] and after["farm"] and after["last"] == third[2], after
        legs.append(f"duel resume 2 {i} {row['farmer']['id']} {second[0]} {second[1]} 0 0")
        assert unit(i, row["scout"]["id"])["tile"] == row["scout"]["path"][2][2]
    close(2, legs)
    for i, row in enumerate(plan["units"]):
        _, second, third = row["farmer"]["path"]
        after = unit(i, row["farmer"]["id"])
        assert after["tile"] == second[2] and after["last"] == third[2] and after["build"] == road, after
    assert not outage or all(len(rows) == 1 for rows in report["recoveries"])
    print("Replaced, extended and stopped standing orders on both seats", flush=True)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        args = arguments(__doc__)
        plan = json.loads((args.stage.resolve() / "standing.json").read_text())
        play(args, lambda *rest: standing(*rest, plan), Standing, assigned=True)
