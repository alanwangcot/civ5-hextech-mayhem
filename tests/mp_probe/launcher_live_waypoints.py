# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Queue moves with Shift and build a road with Route To. Set CHM_TEST_OUTAGE=queuemove to lose the first queued leg."""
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

CANCEL = 4  # COMMAND_CANCEL


class Waypoints(Player):
    def _launch(self, args, settings):
        settings.pop("CHM_PROBE_STEP_FAULT", None)
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
do
    local old = DuelRequest
    local road, routeTo = GameInfoTypes.BUILD_ROAD, GameInfoTypes.MISSION_ROUTE_TO
    -- Find connected open tiles, each one step from the last.
    local function chain(from, count, used, accept)
        if count == 0 then return {} end
        for direction = 0, 5 do
            local plot = Map.PlotDirection(from:GetX(), from:GetY(), direction)
            if plot and not used[plot:GetPlotIndex()] and plot:GetNumUnits() == 0 and not plot:IsWater()
                and not plot:IsMountain() and not plot:IsImpassable() and not plot:IsCity() and not plot:IsGoody()
                and plot:GetImprovementType() == -1 and accept(plot) then
                used[plot:GetPlotIndex()] = true
                local rest = chain(plot, count - 1, used, accept)
                if rest then
                    table.insert(rest, 1, plot)
                    return rest
                end
                used[plot:GetPlotIndex()] = nil
            end
        end
    end
    local function place(seat, kind, count, used, accept)
        local home = Players[seat]:GetCapitalCity()
        local unit = Players[seat]:InitUnit(kind, home:GetX(), home:GetY())
        local plots = assert(chain(home:Plot(), count, used, function(plot)
            return unit:CanMoveThrough(plot) and (not accept or accept(unit, plot))
        end), "No open tiles beside the capital")
        unit:SetXY(plots[1]:GetX(), plots[1]:GetY())
        local rows = {}
        for i, plot in ipairs(plots) do
            rows[i] = string.format("[%d,%d,%d]", plot:GetX(), plot:GetY(), plot:GetPlotIndex())
        end
        return unit, plots, "[" .. table.concat(rows, ",") .. "]"
    end
    local function held()
        assert(ProbeNativeSends() == 0)
        return "[" .. table.concat({Game.ChmProbeOrder(Game.GetActivePlayer())}, ",") .. "]"
    end
    function DuelRequest(text, state)
        if text == "duel view waypoints setup" then
            local rows = {}
            for seat = 0, 1 do
                Teams[Players[seat]:GetTeam()]:SetHasTech(GameInfoTypes.TECH_THE_WHEEL, true, seat, false)
                local used = {}
                local worker, sites, roads = place(seat, GameInfoTypes.UNIT_WORKER, 3, used, function(unit, plot)
                    return plot:GetRouteType() == -1 and unit:CanBuild(plot, road)
                end)
                -- Two more turns of work finish this road. The next tile already has one.
                local left = sites[1]:GetBuildTime(road, seat) - worker:WorkRate(true)
                sites[1]:ChangeBuildProgress(road, math.max(1, left - 1), seat)
                sites[2]:SetRouteType(GameInfoTypes.ROUTE_ROAD)
                -- Scouts pay one move per tile. This one has a single move left.
                local scout, _, path = place(seat, GameInfoTypes.UNIT_SCOUT, 4, used)
                scout:SetMoves(GameDefines.MOVE_DENOMINATOR)
                -- An idle guard delays the automatic resume until it has orders.
                place(seat, GameInfoTypes.UNIT_WARRIOR, 1, used)
                rows[#rows+1] = string.format('{"scout":%d,"path":%s,"worker":%d,"roads":%s}',
                    scout:GetID(), path, worker:GetID(), roads)
            end
            return string.format('{"road":%d,"routeTo":%d,"units":[%s]}', road, routeTo, table.concat(rows, ","))
        end
        local owner, id = text:match("^duel view waypoint ([01]) (%d+)$")
        if owner then
            local unit = Players[tonumber(owner)]:GetUnitByID(tonumber(id))
            return string.format('{"tile":%d,"last":%d,"moves":%d,"ready":%s,"build":%d,"road":%s}',
                unit:GetPlot():GetPlotIndex(), unit:LastMissionPlot():GetPlotIndex(), unit:GetMoves(),
                tostring(unit:IsReadyToMove()), unit:GetBuildType(), tostring(unit:GetPlot():GetRouteType() >= 0))
        end
        local uid, x, y = text:match("^duel view shift (%d+) (%d+) (%d+)$")
        if uid then
            assert(ProbeSelect(tonumber(uid)))
            Game.SelectionListMove(Map.GetPlot(tonumber(x), tonumber(y)), false, true, false)
            return held()
        end
        uid, x, y = text:match("^duel view routeto (%d+) (%d+) (%d+)$")
        if not uid then return old(text, state) end
        assert(ProbeSelect(tonumber(uid)))
        Game.SelectionListGameNetMessage(GameMessageTypes.GAMEMESSAGE_PUSH_MISSION, routeTo,
            tonumber(x), tonumber(y), 0, false, false)
        return held()
    end
end
""")
        super()._launch(args, settings)


def prepare(stage):
    folder = Path(tempfile.mkdtemp(prefix="waypoints-", dir=stage.parent))
    with Waypoints(stage.parent, DLL, folder / "seed", stage / "seed/saves/Probe.Civ5Save",
                   dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server"), "duel") as game:
        for i in (0, 1):
            hand = game.send(f"duel view {i}")["player"]["draft"]
            game.duel_order(f"duel draft {i} pick {hand['round']} {2-i} {hand['revision']}", 0, False)
        game.duel_order("duel prepare", 0, False)
        plan = game.send("duel view waypoints setup")
        (folder / "waypoints.json").write_text(json.dumps(plan))
        (folder / "baseline.json").write_text(json.dumps(game.send("state")))
        game.send("save")

        row = plan["units"][0]
        scout, worker = row["scout"], row["worker"]
        start, first = (tile for _, _, tile in row["path"][:2])
        site, goal = (tile for _, _, tile in row["roads"][:2])
        for bad in (f"queuemove 0 {scout} {start} 0 {first}",  # It can still move
                    f"routeto 0 {scout} {start} {first}",      # Scouts cannot build
                    f"routeto 0 {worker} {goal} {goal}"):      # The worker is elsewhere
            assert game.send("duel " + bad) is False, bad
        game.duel_order(f"duel routeto 0 {worker} {site} {goal}", 0, False)
        # Civ V also takes the order from a worker without movement left.
        game.duel_order(f"duel routeto 0 {worker} {site} {goal}", 0, False)
    return folder


def waypoints(games, receipt, report, outage, plan):
    road, route_to = plan["road"], plan["routeTo"]

    def unit(i, uid):
        # A client can report the receipt just before its units finish moving.
        for game in games:
            for _ in range(500):
                if not game.send("duel view units busy"):
                    break
                time.sleep(.01)
            else:
                raise AssertionError(f"Movement stalled for seat {i} unit {uid}")
        a, b = [game.send(f"duel view waypoint {i} {uid}") for game in games]
        assert a == b, (i, uid, a, b)
        return a

    def queue(i, tile, count, target):
        uid, (x, y, index) = plan["units"][i]["scout"], target
        fields = [uid, tile, count, index]
        assert games[i].send(f"duel view shift {uid} {x} {y}") == [0, i, -87, *fields, 0]
        assert collect(receipt, report) == f"duel queuemove {i} " + " ".join(map(str, fields))
        after = unit(i, uid)
        assert (after["tile"], after["last"], after["ready"]) == (tile, index, False), after

    def cancel(turn, i, uid, mission, target):
        click = games[i].send(f"duel view posture {uid} COMMAND_CANCEL")
        assert click == dict(sent=0, order=[turn, i, -72, uid, CANCEL, mission, target, 0]), click
        assert collect(receipt, report) == f"duel cancelunit {i} {uid} {CANCEL} {mission} {target}"
        return unit(i, uid)

    def route(turn, i, start, target):
        uid, (x, y, index) = plan["units"][i]["worker"], target
        assert games[i].send(f"duel view routeto {uid} {x} {y}") == [turn, i, -88, uid, start, index, 0, 0]
        assert collect(receipt, report) == f"duel routeto {i} {uid} {start} {index}"
        after = unit(i, uid)
        assert after["last"] == index and after["build"] == road and not after["ready"], after
        return after

    def idle(i, resumes=()):
        # The other seat's route can resume while this one is still skipping.
        waiting = set(resumes)
        for uid in games[i].send("duel view needs")["ready"]:
            assert games[i].send(f"duel view action {uid} 4")["order"]
            while (command := collect(receipt, report)) in waiting:
                waiting.remove(command)
            assert command.startswith(f"duel skip {i} {uid} "), command
        return waiting

    def close(turn):
        for i, game in enumerate(games):
            science = game.send("duel view research")
            if science:
                assert game.send(f"duel view science popup {min(science)}")
                assert collect(receipt, report) == f"duel research {i} {min(science)}"
            idle(i)
        for i, game in enumerate(games):
            assert game.send("duel view endnow") == [turn+1, turn, i, 13], game.send("duel view needs")
            assert collect(receipt, report) == f"duel complete {i}"
        # This also proves that no further order reached the journal.
        shared_opening(turn + 1, receipt, report)

    for i, row in enumerate(plan["units"]):
        uid, (_, a, b, c) = row["scout"], row["path"]
        # Shift on an idle unit moves it now. Later legs wait behind that stop.
        assert games[i].send(f"duel view shift {uid} {a[0]} {a[1]}") == [0, i, uid, 0, a[0], a[1], 0, 0]
        step = list(map(int, collect(receipt, report).split()[3:11]))
        assert step == [i, uid, 0, a[0], a[1], a[0], a[1], 0], step
        first = len(report["decisions"]) + 1
        queue(i, a[2], 0, b)
        if outage == "queuemove" and i == 0:
            assert all(len(rows) == 1 and rows[0]["joined"] == first for rows in report["recoveries"]), report["recoveries"]
        queue(i, a[2], 1, c)
        queue(i, a[2], 2, b)
        assert cancel(0, i, uid, 0, b[2])["last"] == c[2]

        site, goal, _ = row["roads"]
        after = route(0, i, site[2], goal)
        assert after["tile"] == site[2] and not after["road"], after
    close(0)

    # Seat 1 replaces its route with a plain click. Seat 0 resumes both legs with one order.
    (start, _, b, c), uid = plan["units"][0]["path"], plan["units"][0]["scout"]
    back, turned = plan["units"][1]["path"][0], plan["units"][1]["scout"]
    click = games[1].send(f"duel click {turned} {back[0]} {back[1]}")
    assert click == dict(sent=0, order=[1, 1, turned, 0, back[0], back[1], 0, 0]), click
    step = list(map(int, collect(receipt, report).split()[3:10]))
    assert step == [1, turned, 0, back[0], back[1], back[0], back[1]], step
    after = unit(1, turned)
    assert after["tile"] == after["last"] == back[2] and after["ready"], after

    resume = f"duel resume 1 0 {uid} {b[0]} {b[1]} 0 0"
    waiting = idle(0, [resume])
    waiting = idle(1, waiting)
    if waiting:
        assert collect(receipt, report) == resume
    after = unit(0, uid)
    assert after["tile"] == after["last"] == c[2] and after["moves"] <= 0, after
    close(1)

    # The end-of-turn pass finishes the road, then takes the last step. That
    # step leaves movement to spare and must not reopen either player's turn.
    for i, row in enumerate(plan["units"]):
        after = unit(i, row["worker"])
        assert after["tile"] == row["roads"][0][2] and after["road"] and not after["ready"], after
    close(2)
    for i, row in enumerate(plan["units"]):
        worker, (_, goal, spur) = row["worker"], row["roads"]
        after = unit(i, worker)
        assert after["tile"] == after["last"] == goal[2] and after["ready"], after
        after = route(3, i, goal[2], spur)
        assert after["tile"] == spur[2], after
        after = cancel(3, i, worker, route_to, spur[2])
        assert after["tile"] == after["last"] == spur[2] and after["build"] < 0, after
    close(3)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        args = arguments(__doc__)
        plan = json.loads((args.stage.resolve() / "waypoints.json").read_text())
        play(args, lambda *rest: waypoints(*rest, plan), Waypoints, assigned=True)
