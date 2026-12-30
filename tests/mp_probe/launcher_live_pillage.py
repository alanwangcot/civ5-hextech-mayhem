# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Pillage an enemy farm and repair it from the normal unit panels."""
import json
from pathlib import Path
import sys
import tempfile

from launcher_live import play, shared_opening
from launcher_live_opening import collect
from launcher_live_turns import Player
from online import arguments
from run import DLL


class Army(Player):
    def _launch(self, args, settings):
        settings.pop("CHM_PROBE_STEP_FAULT", None)
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
do
    local old = DuelRequest
    function DuelRequest(text, state)
        local farm = Map.GetPlot(28, 14)
        if text == "duel view raid" then
            Teams[0]:Meet(1, true)
            local city = Players[1]:GetCapitalCity()
            local worker = Players[1]:InitUnit(GameInfoTypes.UNIT_WORKER, city:GetX(), city:GetY())
            assert(farm:GetOwner() == 1 and worker:CanBuild(farm, GameInfoTypes.BUILD_FARM))
            farm:SetImprovementType(GameInfoTypes.IMPROVEMENT_FARM, 1)
            farm:SetRouteType(GameInfoTypes.ROUTE_ROAD)
            local warrior = Players[0]:InitUnit(GameInfoTypes.UNIT_WARRIOR, 28, 14)
            warrior:SetDamage(44, -1)
            return tostring(warrior:GetID())
        elseif text == "duel view remove" then
            farm:SetImprovementType(-1, -1)
            return "true"
        elseif text == "duel view road" then
            local count = 0
            for row in GameInfo.Improvements() do count = math.max(count, row.ID + 1) end
            return tostring(count + GameInfoTypes.ROUTE_ROAD)
        elseif text == "duel view food" then
            return tostring(farm:GetYield(YieldTypes.YIELD_FOOD))
        end
        local uid = tonumber(text:match("^duel view place (%d+)$"))
        if uid then
            -- War ejects units that were inside the rival's borders at declaration.
            local unit = Players[0]:GetUnitByID(uid)
            unit:SetXY(28, 14)
            return tostring(unit:IsReadyToMove())
        end
        return old(text, state)
    end
end
""")
        super()._launch(args, settings)


def prepare(stage):
    folder = Path(tempfile.mkdtemp(prefix="pillage-", dir=stage.parent))
    with Army(stage.parent, DLL, folder / "seed", stage / "seed/saves/Probe.Civ5Save",
              dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server"), "duel") as game:
        for i in (0, 1):
            hand = game.send(f"duel view {i}")["player"]["draft"]
            game.duel_order(f"duel draft {i} pick {hand['round']} {2-i} {hand['revision']}", 0, False)
        game.duel_order("duel prepare", 0, False)
        uid = game.send("duel view raid")
        command = f"duel pillage 0 {uid} 3 28 14"
        assert not game.send(command)
        game.duel_order("duel war 0 1", 0, False)
        assert game.send(f"duel view place {uid}")
        assert not game.send(f"duel pillage 0 {uid} 4 28 14")  # different improvement
        assert not game.send(f"duel pillage 0 {uid} 3 29 14")  # stale tile
        (folder / "baseline.json").write_text(json.dumps(game.send("state")))
        game.send("save")

        game.duel_order(command, 0, False)
        game.send("duel state")
        settled = game.send("duel view 0")
        assert not game.send(command)
        assert game.send("duel view 0") == settled
        assert game.send("duel view remove")
        assert not game.send(command)  # Only the road remains.
        assert game.send("duel view 1")["terrain"]["588"][3:5] == [0, 0]
        road = f"duel pillage 0 {uid} {game.send('duel view road')} 28 14"
        game.duel_order(road, 0, False)
        assert game.send("duel view 1")["terrain"]["588"][3:5] == [0, 1]
        assert not game.send(road)
    return folder


def raid(games, receipt, report, outage):
    attacker, owner = games
    before = attacker.send("duel view 0")
    warrior, = [u for u in before["player"]["units"] if (u["x"], u["y"]) == (28, 14)]
    worker, = [u for u in owner.send("duel view 1")["player"]["units"] if u["type"] == "UNIT_WORKER"]
    uid = warrior["id"]
    food = owner.send("duel view food")
    # A draw that only one game made must not change the loot.
    for game in games:
        game.send("rng fault")
    action = attacker.send(f"duel view posture {uid} MISSION_PILLAGE")
    assert action == dict(sent=0, order=[0, 0, uid, 20, 28, 14, 3, 0]), action
    assert collect(receipt, report) == f"duel pillage 0 {uid} 3 28 14"
    if outage == "pillage":
        assert all(len(rows) == 1 and rows[0]["joined"] == 1 for rows in report["recoveries"])
    after = attacker.send("duel view 0")
    pillager = next(u for u in after["player"]["units"] if u["id"] == uid)
    assert pillager["hp"] == warrior["hp"] + 25 and pillager["moves"] == warrior["moves"] - 60
    assert after["gold100"] == before["gold100"] + 2300
    assert owner.send("duel view 1")["terrain"]["588"][1:5] == [3, 1, 0, 0]
    assert owner.send("duel view food") == food - 1

    for i, unit, x in ((0, uid, 29), (1, worker["id"], 28)):
        click = games[i].send(f"duel click {unit} {x} 14")
        assert click == dict(sent=0, order=[0, i, unit, 0, x, 14, 0, 0]), click
        command = collect(receipt, report).split()
        assert command[:2] == ["duel", "steps"] and list(map(int, command[3:10])) == [i, unit, 0, x, 14, x, 14]
    def repair(turn):
        click = owner.send(f"duel view improve {worker['id']} 18")
        assert click == dict(sent=0, order=[turn, 1, worker["id"], 33, 28, 14, 18, 0]), click
        assert collect(receipt, report) == f"duel build 1 {worker['id']} 18 28 14"

    repair(0)
    assert owner.send("duel view 1")["terrain"]["588"][7:] == [18, 200]
    for turn in (0, 1):
        for i, game in enumerate(games):
            if turn:
                for unit in game.send("duel view needs")["ready"]:
                    assert game.send(f"duel view action {unit} 4")["order"]
                    assert collect(receipt, report).startswith(f"duel skip {i} {unit} ")
        for i, game in enumerate(games):
            assert game.send(f"duel view can end {i}"), game.send("duel view needs")
            assert game.send("duel view endnow") == [turn+1, turn, i, 13], game.send("duel view needs")
            assert collect(receipt, report) == f"duel complete {i}"
        shared_opening(turn + 1, receipt, report)
    # The adjacent enemy makes the unescorted worker stop. Resume with
    # the normal Repair button, preserving the work already done.
    assert worker["id"] in owner.send("duel view needs")["ready"]
    assert owner.send("duel view 1")["terrain"]["588"][7:] == [18, 200]
    repair(2)
    tile = owner.send("duel view 1")["terrain"]["588"]
    assert tile[1:5] == [3, 0, 0, 0] and owner.send("duel view food") == food, tile
    print("Pillage healed 25 HP and granted 23 gold. The repaired farm yields", food, "food.", flush=True)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        play(arguments(__doc__), raid, Army, assigned=True)
