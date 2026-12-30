# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Exercise both P06 Scientist actions, including their scheduled replacements."""
import json
from pathlib import Path
import sys
import tempfile

from launcher_live import play, shared_opening
from launcher_live_opening import collect
from launcher_retail import companion
from online import arguments
from peer import Peer
from promotion_live import PromotionPlayer
from run import DLL


class Fixture(Peer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
do
local old = DuelRequest
function DuelRequest(text, state)
    if text == "duel view p06 fixture" then
        assert(Game.ChmProbeScientistFixture())
        return tostring(Players[0]:GetCapitalCity():Plot():GetPlotIndex())
    end
    return old(text, state)
end
end
""")
        super()._launch(args, settings)


def scientists(view):
    return [u for u in view["player"]["units"] if u["type"] == "UNIT_SCIENTIST"]


def prepare(stage):
    folder = Path(tempfile.mkdtemp(prefix="scientists-", dir=stage.parent))
    env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server", CHM_TEST_P06_FIXTURE="1")
    with Fixture(stage.parent, DLL, folder / "seed", stage / "seed/saves/Probe.Civ5Save", env, "duel") as server:
        for i in (0, 1):
            hand = server.send(f"duel view {i}")["player"]["draft"]
            server.duel_order(f"duel draft {i} pick {hand['round']} {2-i} {hand['revision']}", 0, False)
        server.duel_order("duel prepare manual", 0, False)
        monument = next(row["item"] for row in server.send("duel view production") if row["name"] == "BUILDING_MONUMENT")
        for i in (0, 1):
            city = server.send(f"duel view {i}")["city"]["id"]
            server.duel_order(f"duel produce {i} {city} construct {monument}", 0, False)
        tile = server.send("duel view p06 fixture")
        view = server.send("duel view 0")
        scientist, = scientists(view)
        uid, tech = scientist["id"], view["tech"]
        for seat, plot, mission, item in ((1, tile, 24, tech), (0, tile+1, 24, tech), (0, tile, 24, tech+1),
                                          (0, tile, 33, 21), (0, tile, 33, 6)):
            assert not server.send(f"duel expend {seat} {uid} {plot} {mission} {item}")
        assert server.send("duel view 0") == view and "scientistDue" not in view
        (folder / "baseline.json").write_text(json.dumps(server.send("state")))
        server.send("save")
    return folder


class Player(PromotionPlayer):
    def _launch(self, args, settings):
        settings.pop("CHM_PROBE_STEP_FAULT", None)
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
do
local old = DuelRequest
function DuelRequest(text, state)
    local uid = text:match("^duel view scientist (%d+)$")
    if not uid then return old(text, state) end
    assert(not Game.ChmProbeScientistFixture)
    local p = Players[Game.GetActivePlayer()]
    local unit = p:GetUnitByID(tonumber(uid))
    local site
    for d = 0, 5 do
        local tile = Map.PlotDirection(unit:GetX(), unit:GetY(), d)
        if tile and tile:GetOwner() == p:GetID() and not tile:IsCity() and not tile:IsWater()
            and not tile:IsUnit() and not tile:IsHills() and tile:GetFeatureType() == -1
            and unit:CanBuild(tile, GameInfoTypes.BUILD_ACADEMY) then
            site = string.format("[%d,%d,%d]", tile:GetX(), tile:GetY(), tile:GetPlotIndex())
            break
        end
    end
    return string.format('{"site":%s,"tile":%d,"science":%d,"gift":%s,"academy":%d,"improvement":%d}',
        site or "null", unit:GetPlot():GetPlotIndex(), unit:GetDiscoverAmount(),
        tostring(unit:IsHasPromotion(GameInfoTypes.PROMOTION_CHM_SCIENTIST)),
        GameInfoTypes.BUILD_ACADEMY, GameInfoTypes.IMPROVEMENT_ACADEMY)
end
end
""")
        super()._launch(args, settings)


def exercise(games, receipt, report, outage):
    discoverer = games[1]
    before = discoverer.send("duel view 1")
    actor, = scientists(before)
    uid, tech = actor["id"], before["tech"]
    details = discoverer.send(f"duel view scientist {uid}")
    assert details["gift"] and details["science"] > 0
    tile = details["tile"]
    click = discoverer.send(f"duel view posture {uid} MISSION_DISCOVER")
    assert click == dict(sent=0, order=[0, 1, -35, uid, tile, 24, tech, 0]), click
    report["clicks"].append(click)
    assert collect(receipt, report) == f"duel expend 1 {uid} {tile} 24 {tech}"
    if outage == "expend":
        assert all(len(events) == 1 and events[0]["joined"] == 1 for events in report["recoveries"])
    after = discoverer.send("duel view 1")
    assert not scientists(after) and after["scientistDue"] == 10
    assert after["progress"] == before["progress"] + details["science"]
    print("Discover applied", details["science"], "science to tech", tech, flush=True)

    builder = games[0]
    before = builder.send("duel view 0")
    assert "scientistDue" not in before
    actor, = scientists(before)
    gifted = [actor["id"], uid]
    uid = actor["id"]
    details = builder.send(f"duel view scientist {uid}")
    assert details["gift"]
    x, y, tile = details["site"]
    move = builder.send(f"duel click {uid} {x} {y}")
    assert move == dict(sent=0, order=[0, 0, uid, 0, x, y, 0, 0]), move
    step = collect(receipt, report).split()
    assert step[:2] == ["duel", "steps"] and list(map(int, step[3:11])) == [0, uid, 0, x, y, x, y, 0], step
    # Moving to the Academy site spends the Scientist's whole first turn.
    for i, game in enumerate(games):
        assert game.send("duel view endnow") == [1, 0, i, 13], game.send("duel view needs")
        assert collect(receipt, report) == f"duel complete {i}"
    shared_opening(1, receipt, report)

    build = details["academy"]
    click = builder.send(f"duel view improve {uid} {build}")
    assert click == dict(sent=0, order=[1, 0, -35, uid, tile, 33, build, 0]), click
    report["clicks"].append(click)
    assert collect(receipt, report) == f"duel expend 0 {uid} {tile} 33 {build}"
    after = builder.send("duel view 0")
    assert not scientists(after) and after["scientistDue"] == 11
    assert after["terrain"][str(tile)][1] == details["improvement"]
    print("Academy established on", tile, flush=True)

    for turn in range(1, 11):
        for i, game in enumerate(games):
            for command in companion(game, i, turn):
                assert collect(receipt, report) == command
        shared_opening(turn+1, receipt, report)
        for i, game in enumerate(games):
            view = game.send(f"duel view {i}")
            due = 11-i
            if turn+1 < due:
                assert not scientists(view) and view["scientistDue"] == due
            else:
                unit, = scientists(view)
                assert "scientistDue" not in view and unit["id"] != gifted[i]
                if turn+1 == due:
                    assert not game.send(f"duel view scientist {unit['id']}")["gift"]
                    print("Turn", due, "replacement for seat", i, "unit", unit["id"], flush=True)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        play(arguments(__doc__), exercise, Player, assigned=True)
