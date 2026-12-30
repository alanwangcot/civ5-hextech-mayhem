# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Race two real city-built final boosters through Civ V's unit panel and science victory."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
import tempfile

from launcher_live import play, shared_opening
from launcher_live_opening import collect
from launcher_live_turns import Player
from link import ms
from online import arguments
from peer import Peer
from run import DLL
from scale import orders_for_turn
from windows import WINDOW, midpoint


class Fixture(Peer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write("""
local prior = DuelRequest
function DuelRequest(text, state)
    if text == "duel view reset turn" then
        Game.SetGameTurn(0)
        return tostring(Game.GetElapsedGameTurns())
    end
    local seat, kind = text:match("^duel view part ([01]) ([%u_]+)$")
    if not seat then return prior(text, state) end
    seat = tonumber(seat)
    local p = Players[seat]
    local city, team = p:GetCapitalCity(), Teams[p:GetTeam()]
    local item = GameInfoTypes["UNIT_SS_" .. kind]
    local project = GameInfoTypes[GameInfo.Units[item].SpaceshipProject]
    local count = team:GetProjectCount(project)
    local unit = p:InitUnit(item, city:GetX(), city:GetY())
    local id, tile = unit:GetID(), city:Plot():GetPlotIndex()
    local function add(who, plot, part, previous)
        return Game.ChmProbeSpaceshipOrder(who, id, plot, part, previous)
    end
    if kind == "COCKPIT" then
        assert(not add(seat, tile, project, count))
        city:CreateApolloProgram()
        local outside
        for d = 0, 5 do
            local plot = Map.PlotDirection(city:GetX(), city:GetY(), d)
            if plot and not plot:IsCity() and not plot:IsWater() and not plot:IsMountain() then
                outside = plot
                break
            end
        end
        unit:SetXY(outside:GetX(), outside:GetY())
        assert(not add(seat, outside:GetPlotIndex(), project, count))
        unit:SetXY(city:GetX(), city:GetY())
    end
    assert(not add(1-seat, tile, project, count))
    assert(not add(seat, tile + 1, project, count))
    assert(not add(seat, tile, project + 1, count))
    assert(not add(seat, tile, project, count + 1))
    assert(add(seat, tile, project, count))
    assert(not add(seat, tile, project, count + 1))
    assert(team:GetProjectCount(project) == count + 1 and Game.GetVictory() < 0)
    if kind == "BOOSTER" and count == 1 then
        team:SetHasTech(GameInfoTypes.TECH_ADVANCED_BALLISTICS, true, seat, false)
        p:ChangeNumResourceTotal(GameInfoTypes.RESOURCE_ALUMINUM, 2)
        city:SetOverflowProduction(city:GetUnitProductionNeeded(item) - 1)
    end
    return "true"
end
""")
        super()._launch(args, settings)


def prepare(stage):
    folder = Path(tempfile.mkdtemp(prefix="spaceship-", dir=stage.parent))
    with Fixture(stage.parent, DLL, folder / "seed", stage / "seed/saves/Probe.Civ5Save",
                 dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server"), "duel") as server:
        # Play past the SDK's early-turn victory restriction. Only the
        # launcher's journal starts at zero, just like the Time victory case.
        minimum = server.send("duel view limit")["minimum"]
        for turn in range(minimum):
            views = [server.send(f"duel view {i}") for i in (0, 1)]
            commands = orders_for_turn(views, turn)
            for command in commands:
                server.duel_order(command, turn, command == commands[-1])
        server.duel_order("duel prepare manual", minimum, False)
        for i in (0, 1):
            city = server.send(f"duel view {i}")["city"]
            if city["queue"]:
                server.duel_order(f"duel queue {i} {city['id']} 0", minimum, False)
        assert server.send("duel view reset turn") == minimum
        # Stage Apollo and five parts. Even the setup uses SDK assembly, with
        # an update between units so each delayed removal finishes.
        for i in (0, 1):
            for part in ("COCKPIT", "STASIS_CHAMBER", "ENGINE", "BOOSTER", "BOOSTER"):
                assert server.send(f"duel view part {i} {part}")
                assert "result" not in server.send("duel state")
        (folder / "baseline.json").write_text(json.dumps(server.send("state")))
        server.send("save")
    return folder


def race(games, receipt, report, outage):
    for i, game in enumerate(games):
        job = next(r for r in game.send("duel view production") if r["name"] == "UNIT_SS_BOOSTER")
        city, item = job["city"], job["item"]
        assert game.send(f"duel view livepopup {city} train {item}")
        assert collect(receipt, report) == f"duel produce {i} {city} train {item}"
        end = game.send("duel view endnow")
        assert end == [1, 0, i, 13], (end, game.send("duel view needs"))
        assert collect(receipt, report) == f"duel complete {i}"
    shared_opening(1, receipt, report)
    parts = []
    for i, game in enumerate(games):
        view = game.send(f"duel view {i}")
        assert "result" not in view and view["projects"] == {"1": 1, "2": 1, "3": 1, "4": 1, "5": 2}
        part, = (u for u in view["player"]["units"] if u["type"] == "UNIT_SS_BOOSTER")
        assert (part["x"], part["y"]) == (view["city"]["x"], view["city"]["y"])
        assert all(r["name"] != "UNIT_SS_BOOSTER" for r in game.send("duel view production"))
        parts.append(part["id"])
    deadline = sum(row["deadline"] for row in report["openings"][-1]) / 2
    deadline += max(10, int((ms() - deadline) / WINDOW) + 8) * WINDOW

    def click(i):
        pending = games[i].send(f"at {deadline:.4f} duel view posture {parts[i]} MISSION_SPACESHIP")
        order = pending["order"]
        assert not pending["sent"] and order == [1, i, -60, parts[i], order[4], 5, 2, 0], pending
        return order

    with ThreadPoolExecutor(2) as pool:
        orders = list(pool.map(click, (0, 1)))
    clicks = [game.send("duel view timing")["selection"][6] for game in games]
    command = collect(receipt, report).split()
    winner = int(command[2])
    assert command[:2] == ["duel", "spaceship"] and list(map(int, command[3:7])) == orders[winner][3:7]
    for clicked, opened in zip(clicks, report["openings"][-1]):
        assert midpoint(clicked + opened["server"] - opened["deadline"]) == int(command[7]), clicks
    result = dict(team=winner, victory=1)
    for i, game in enumerate(games):
        view = game.send(f"duel view {i}")
        assert view.get("result") == result
        assert receipt(i) == dict(settled=5, finished=result)
        assert view["projects"]["5"] == 2 + (i == winner)
        assert (parts[i] in [u["id"] for u in view["player"]["units"]]) == (i != winner)
        if outage == "spaceship":
            recovered, = report["recoveries"][i]
            assert recovered["joined"] == 5
    print("Both games verified one SDK science victory", result, flush=True)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        play(arguments(__doc__), race, Player, assigned=True)
