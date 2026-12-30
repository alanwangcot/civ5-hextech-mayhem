# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Political Treatise, Golden Age and Great Works on the stock and EUI unit panels."""
import json
from pathlib import Path
import sys
import tempfile

from launcher_live import Network, play, shared_opening
from launcher_live_opening import collect
from launcher_live_turns import Player
from online import arguments
from run import DLL


class Artists(Player):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
do
    local prior = DuelRequest
    function DuelRequest(text, state)
        if text == "duel view artists" then
            for i = 0, 1 do
                local p = Players[i]
                local c = p:GetCapitalCity()
                local kind = i == 0 and GameInfoTypes.UNIT_WRITER or GameInfoTypes.UNIT_ARTIST
                if i == 0 then c:SetNumRealBuilding(GameInfoTypes.BUILDING_AMPHITHEATER, 1) end
                p:InitUnit(kind, c:GetX(), c:GetY())
                for d = 0, 5 do
                    local plot = Map.PlotDirection(c:GetX(), c:GetY(), d)
                    if plot and plot:GetOwner() == i and not plot:IsWater() and not plot:IsUnit() and not plot:IsMountain() then
                        p:InitUnit(kind, plot:GetX(), plot:GetY())
                        break
                    end
                end
            end
            return "true"
        end
        local i = tonumber(text:match("^duel view culture (%d)$"))
        if not i then return prior(text, state) end
        local p, details = Players[i], {}
        for u in p:Units() do
            if u:GetUnitType() == GameInfoTypes.UNIT_WRITER or u:GetUnitType() == GameInfoTypes.UNIT_ARTIST then
                local amount = i == 0 and u:GetGivePoliciesCulture() or u:GetGoldenAgeTurns()
                local work = -1
                for row in GameInfo.Unit_UniqueNames{UnitType = GameInfo.Units[u:GetUnitType()].Type} do
                    if row.UniqueName == u:GetNameNoDesc() then work = GameInfoTypes[row.GreatWorkType] end
                end
                local plot = u:GetPlot()
                local class = i == 0 and GameInfoTypes.BUILDINGCLASS_AMPHITHEATER or GameInfoTypes.BUILDINGCLASS_PALACE
                details[#details+1] = string.format('"%s":[%d,%d,%d,%d,%d]',
                    plot:IsCity() and "city" or "near", u:GetID(), plot:GetPlotIndex(), amount, work, class)
            end
        end
        return "{" .. table.concat(details, ",") .. "}"
    end
end
""")
        super()._launch(args, settings)


def prepare(stage):
    folder = Path(tempfile.mkdtemp(prefix="arts-", dir=stage.parent))
    with Artists(stage.parent, DLL, folder / "seed", stage / "seed/saves/Probe.Civ5Save",
                 dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server"), "duel") as game:
        for i in (0, 1):
            hand = game.send(f"duel view {i}")["player"]["draft"]
            game.duel_order(f"duel draft {i} pick {hand['round']} {2-i} {hand['revision']}", 0, False)
        game.duel_order("duel prepare", 0, False)
        assert game.send("duel view artists")
        (folder / "baseline.json").write_text(json.dumps(game.send("state")))
        game.send("save")

        # Use a separate copy of the opening to fill each side's only matching slot.
        for i, mission in enumerate((56, 32)):
            people = game.send(f"duel view culture {i}")
            uid, tile, amount, work, building = people["city"]
            before = game.send(f"duel view {i}")
            assert amount > 0 and work >= 0
            for action, target in ((mission, amount+1), (32 if i == 0 else 56, 0), (53, work+1)):
                assert not game.send(f"duel expend {i} {uid} {tile} {action} {target}")
            assert not game.send(f"duel expend {i} {uid} {tile+1} {mission} {amount}")
            assert game.send(f"duel view {i}") == before
            game.duel_order(f"duel expend {i} {uid} {tile} 53 {work}", 0, False)
            game.send("duel state")
            first = game.send(f"duel view {i}")
            assert first["city"]["works"] == [[building, 0, i, work]]
            other, loc, _, second, _ = people["near"]
            assert not game.send(f"duel expend {i} {other} {loc} 53 {second}")
            assert game.send(f"duel view {i}") == first
    return folder


def exercise(games, receipt, report, outage):
    for i, game in enumerate(games):
        people = game.send(f"duel view culture {i}")
        before = game.send(f"duel view {i}")
        uid, tile, amount = people["city"][:3]
        action, mission = (("MISSION_GIVE_POLICIES", 56), ("MISSION_GOLDEN_AGE", 32))[i]
        click = game.send(f"duel view posture {uid} {action}")
        assert click == dict(sent=0, order=[0, i, -35, uid, tile, mission, amount, 0]), click
        assert collect(receipt, report) == f"duel expend {i} {uid} {tile} {mission} {amount}"
        current = game.send(f"duel view {i}")
        assert all(u["id"] != uid for u in current["player"]["units"])
        if i:
            assert current["goldenAge"] == dict(turns=amount, fromUnits=1)
        else:
            assert current["culture"] == before["culture"] + amount

        uid, tile, _, work, building = people["near"]
        click = game.send(f"duel view posture {uid} MISSION_CREATE_GREAT_WORK")
        assert click == dict(sent=0, order=[0, i, -35, uid, tile, 53, work, 0]), click
        assert collect(receipt, report) == f"duel expend {i} {uid} {tile} 53 {work}"
        after = game.send(f"duel view {i}")
        assert after["city"]["works"] == [[building, 0, i, work]]
        assert not game.send(f"duel view culture {i}")
        print(action, amount, "work", work, "in building class", building, flush=True)
    if outage == "expend":
        assert all(len(rows) == 1 and rows[0]["joined"] == 1 for rows in report["recoveries"])
    for i, game in enumerate(games):
        assert game.send("duel view endnow") == [1, 0, i, 13], game.send("duel view needs")
        assert collect(receipt, report) == f"duel complete {i}"
    shared_opening(1, receipt, report)


def test(args):
    play(args, exercise, Artists, assigned=True)
    stage = args.stage.resolve()
    run, = stage.glob("live-games-*")
    saved = json.loads((run / "results.json").read_bytes())["views"]
    for i in (0, 1):
        with tempfile.TemporaryDirectory(dir=stage) as tmp, Network(args, stage, Path(tmp), i, True) as link:
            info = link.event()
            assert info["next"] == 7 and info["turn"] == 1
            with Artists(stage.parent, DLL, Path(tmp) / str(i), Path(tmp) / "Match.Civ5Save",
                         dict(CHM_TEST_LIVE_FRAMES="1"), "duel") as game:
                link.bind(game)
                view = game.send(f"duel view {i}")
                assert view == saved[i] and link.event()["joined"] == 6
                assert len(view["city"]["works"]) == 1 and not game.send(f"duel view culture {i}")
                print("Rejoined", i, "with", view["city"]["works"], view.get("goldenAge"), flush=True)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        test(arguments(__doc__))
