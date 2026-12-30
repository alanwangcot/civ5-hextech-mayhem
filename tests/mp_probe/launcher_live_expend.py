# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Use Great Engineers and Merchants from the unit panel, including after a lost receipt."""
import json
from pathlib import Path
import sys
import tempfile

from launcher_live import play, shared_opening
from launcher_live_opening import collect
from online import arguments
from promotion_live import PromotionPlayer
from run import DLL


class Player(PromotionPlayer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
do
    local prior = DuelRequest
    function DuelRequest(text, state)
        if text == "duel view place people" then
            for seat = 0, 1 do
                local p = Players[seat]
                local city = p:GetCapitalCity()
                local kind = seat == 0 and GameInfoTypes.UNIT_ENGINEER or GameInfoTypes.UNIT_MERCHANT
                p:InitUnit(kind, city:GetX(), city:GetY())
                local site
                for d = 0, 5 do
                    local plot = Map.PlotDirection(city:GetX(), city:GetY(), d)
                    if plot and plot:GetOwner() == seat and not plot:IsWater() and not plot:IsMountain()
                        and not plot:IsUnit() and plot:GetFeatureType() == -1 and not plot:IsHills() then
                        site = plot
                        break
                    end
                end
                assert(site, "Missing improvement site")
                p:InitUnit(kind, site:GetX(), site:GetY())
            end
            return "true"
        end
        local i = text:match("^duel view expend ([01])$")
        if not i then return prior(text, state) end
        local p, details = Players[tonumber(i)], {}
        local build = i=="0" and GameInfoTypes.BUILD_MANUFACTORY or GameInfoTypes.BUILD_CUSTOMS_HOUSE
        for u in p:Units() do
            if u:GetUnitType() == GameInfoTypes.UNIT_ENGINEER or u:GetUnitType() == GameInfoTypes.UNIT_MERCHANT then
                local plot = u:GetPlot()
                if plot:IsCity() then
                    local amount = i=="0" and u:GetHurryProduction(plot) or u:GetTradeGold(plot)
                    details[#details+1] = string.format('"city":[%d,%d,%d]', u:GetID(), plot:GetPlotIndex(), amount)
                else
                    assert(u:CanBuild(plot, build))
                    local result = GameInfoTypes[GameInfo.Builds[build].ImprovementType]
                    details[#details+1] = string.format('"land":[%d,%d,%d,%d]', u:GetID(), plot:GetPlotIndex(), build, result)
                end
            end
        end
        return "{" .. table.concat(details, ",") .. "}"
    end
end
""")
        super()._launch(args, settings)


def prepare(stage):
    folder = Path(tempfile.mkdtemp(prefix="people-", dir=stage.parent))
    with Player(stage.parent, DLL, folder / "seed", stage / "seed/saves/Probe.Civ5Save",
                dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server"), "duel") as game:
        for i in range(2):
            hand = game.send(f"duel view {i}")["player"]["draft"]
            game.duel_order(f"duel draft {i} pick {hand['round']} {2-i} {hand['revision']}", 0, False)
        game.duel_order("duel prepare manual", 0, False)
        monument = next(r["item"] for r in game.send("duel view production") if r["name"] == "BUILDING_MONUMENT")
        for i in range(2):
            city = game.send(f"duel view {i}")["city"]["id"]
            game.duel_order(f"duel produce {i} {city} construct {monument}", 0, False)
        assert game.send("duel view place people")
        for i in range(2):
            people = game.send(f"duel view expend {i}")
            uid, tile, amount = people["city"]
            expected = i if i else monument
            before = game.send(f"duel view {i}")
            assert amount > 0
            for mission, target in ((25+i, expected+1), (26-i, monument if i else i), (33, people["land"][2])):
                assert not game.send(f"duel expend {i} {uid} {tile} {mission} {target}")
            assert game.send(f"duel view {i}") == before
        (folder / "baseline.json").write_text(json.dumps(game.send("state")))
        game.send("save")
    return folder


def exercise(games, receipt, report, outage):
    before_buildings = games[0].send("duel view 0")["city"]["buildings"]
    for i, game in enumerate(games):
        people = game.send(f"duel view expend {i}")
        uid, tile, amount = people["city"]
        before = game.send(f"duel view {i}")
        target = i if i else before["city"]["building"]
        mission = ("MISSION_HURRY", "MISSION_TRADE")[i]
        order = game.send(f"duel view posture {uid} {mission}")
        assert order == dict(sent=0, order=[0, i, -35, uid, tile, 25+i, target, 0]), order
        assert collect(receipt, report) == f"duel expend {i} {uid} {tile} {25+i} {target}"
        after = game.send(f"duel view {i}")
        assert all(u["id"] != uid for u in after["player"]["units"])
        if i:
            assert after["gold100"] == before["gold100"] + 100*amount
        else:
            assert after["city"]["production100"] == before["city"]["production100"] + 100*amount
            assert after["city"]["building"] == target
        print(mission, amount, flush=True)

        uid, tile, build, expected = people["land"]
        click = game.send(f"duel view improve {uid} {build}")
        assert click == dict(sent=0, order=[0, i, -35, uid, tile, 33, build, 0]), click
        assert collect(receipt, report) == f"duel expend {i} {uid} {tile} 33 {build}"
        assert game.send(f"duel view {i}")["terrain"][str(tile)][1] == expected
        assert not game.send(f"duel view expend {i}")
    if outage == "expend":
        assert all(len(rows) == 1 and rows[0]["joined"] == 1 for rows in report["recoveries"])
    for i, game in enumerate(games):
        assert game.send("duel view endnow") == [1, 0, i, 13], game.send("duel view needs")
        assert collect(receipt, report) == f"duel complete {i}"
    shared_opening(1, receipt, report)
    assert games[0].send("duel view 0")["city"]["buildings"] == before_buildings + 1


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        play(arguments(__doc__), exercise, Player, assigned=True)
