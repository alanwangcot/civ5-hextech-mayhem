# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Verify actual unit upgrades, ranged combat against barbarians and ships, and ordered replay."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from launcher_live import play
from launcher_live_opening import collect
from launcher_live_upgrade import Archer
from online import arguments
from peer import Peer
from run import DLL


class Scene(Archer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write("""
do
    local duel = DuelRequest
    function DuelRequest(text, state)
        if text == "duel meet" then Teams[0]:Meet(1, true) return "true" end
        if text ~= "duel firing range" then return duel(text, state) end
        Game.SetGameTurn(0)
        local function open(p, water)
            return p and p:IsWater() == water and not p:IsCity() and not p:IsMountain()
                and not p:IsUnit() and p:GetFeatureType() ~= GameInfoTypes.FEATURE_ICE
        end
        local function adjacent(p, water)
            for d = 0, 5 do
                local q = Map.PlotDirection(p:GetX(), p:GetY(), d)
                if open(q, water) then return q end
            end
        end
        for u in Players[1]:Units() do
            if u:GetUnitType() == GameInfoTypes.UNIT_COMPOSITE_BOWMAN then
                local p = assert(adjacent(u:GetPlot(), false))
                Players[0]:InitUnit(GameInfoTypes.UNIT_SPEARMAN, p:GetX(), p:GetY())
                assert(u:CanRangeStrikeAt(p:GetX(), p:GetY()))
            end
        end
        Players[0]:InitUnit(GameInfoTypes.UNIT_ARCHER, 6, 6)
        local barb = Players[GameDefines.BARBARIAN_PLAYER]:InitUnit(GameInfoTypes.UNIT_BARBARIAN_WARRIOR, 7, 6)
        barb:SetDamage(barb:GetMaxHitPoints()-1, -1)
        Players[0]:InitUnit(GameInfoTypes.UNIT_CROSSBOWMAN, 27, 19)
        Players[1]:InitUnit(GameInfoTypes.UNIT_WARRIOR, 28, 19)
        Players[1]:InitUnit(GameInfoTypes.UNIT_WORKER, 28, 19)
        for i = 0, Map.GetNumPlots()-1 do
            local p = Map.GetPlotByIndex(i)
            if open(p, true) then
                local q = adjacent(p, true)
                if q then
                    local ship = Players[1]:InitUnit(GameInfoTypes.UNIT_FRIGATE, p:GetX(), p:GetY())
                    Players[0]:InitUnit(GameInfoTypes.UNIT_TRIREME, q:GetX(), q:GetY())
                    assert(ship:CanRangeStrikeAt(q:GetX(), q:GetY()))
                    return "true"
                end
            end
        end
        error("No nearby water")
    end
end
""")
        super()._launch(args, settings)


def unit(view, kind, coordinates=None):
    return next(u for u in view["player"]["units"] if u["type"] == "UNIT_" + kind and
                (not coordinates or (u["x"], u["y"]) == coordinates))


def arrange(stage, folder):
    seed = Path("seed/saves/Probe.Civ5Save")
    (folder / seed).parent.mkdir(parents=True)
    shutil.copyfile(stage / "baseline.json", folder / "baseline.json")
    env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    with Scene(stage.parent, DLL, folder / "prepare", stage / seed, env, "duel") as scene:
        for i in (0, 1):
            player = scene.send(f"duel view {i}")["player"]
            hand = player["draft"]
            scene.duel_order(f"duel draft {i} pick {hand['round']} {2-i} {hand['revision']}", 0, False)
            u = next(u for u in player["units"] if u["type"] == "UNIT_SETTLER")
            scene.duel_order(f"duel found {i} {u['id']} {u['x']} {u['y']}", 0, False)
        uid, tile, target, cost = scene.send("duel view archer")
        assert scene.send("duel view construction") and scene.send("duel view funds")
        scene.duel_order(f"duel upgrade 1 {uid} {tile} {target} {cost}", 0, False)
        assert unit(scene.send("duel view 1"), "COMPOSITE_BOWMAN")["moves"] == 0
        scene.duel_order("duel prepare", 0, False)
        scene.duel_order("duel complete 0", 0, False)
        scene.duel_order("duel complete 1", 0, True)
        assert scene.send("duel meet")
        scene.duel_order("duel war 0 1", 1, False)
        assert scene.send("duel firing range")
        shutil.copyfile(scene.send("save"), folder / seed)

    with Peer(stage.parent, DLL, folder / "stale", folder / seed, env, "duel") as game:
        a, b = (game.send(f"duel view {i}") for i in (0, 1))
        shooter = unit(a, "CROSSBOWMAN")
        guard = unit(b, "WARRIOR", (28, 19))
        shot = f"0 0 {shooter['id']} 19 28 19 {guard['id']} 0"
        move = f"0 1 {guard['id']} 0 29 19 0 0"
        only, = game.send(f"duel judge 1 {move} {shot}")["accepted"]
        assert only[:7] == [1, guard["id"], 0, 29, 19, 29, 19]
        assert unit(game.send("duel view 0"), "CROSSBOWMAN") == shooter
        # An input from a later window can still name the departed escort.
        assert not game.send(f"duel judge 2 {shot}")["accepted"]
        assert unit(game.send("duel view 1"), "WORKER") == unit(b, "WORKER")
        assert not game.send(f"duel judge 3 0 0 {shooter['id']} 19 6 6 0 0")["accepted"]
        assert not game.send(f"duel judge 4 0 0 {unit(a,'WARRIOR')['id']} 19 28 19 {unit(b,'WORKER')['id']} 0")["accepted"]
    return folder / seed, env


def combat(games, receipt, report, outage):
    def view(i):
        return games[i].send(f"duel view {i}")

    def fire(i, kind, x, y, defender):
        actor = unit(view(i), kind)
        click = games[i].send(f"duel fire {actor['id']} {x} {y}")
        assert click == dict(sent=0, order=[0, i, actor["id"], 19, x, y, defender, 0]), click
        result = collect(receipt, report).split()
        assert len(result) == 14 and result[:2] == ["duel", "steps"]
        after = unit(view(i), kind)
        assert list(map(int, result[3:])) == [i, actor["id"], 19, x, y, actor["x"], actor["y"],
                                             after["moves"], actor["x"], actor["y"], actor["moves"]]
        assert after["moves"] < actor["moves"] and after["xp"] > actor["xp"]

    def wound(i, kind, defender, pos=None):
        before = unit(view(1-i), defender, pos)
        fire(i, kind, before["x"], before["y"], before["id"])
        current = unit(view(1-i), defender, pos)
        assert 0 < current["hp"] < before["hp"]
        seen = view(i)["player"]["hostiles"][f"{1-i}-{before['id']}"]
        assert seen[3] == current["hp"]

    wound(1, "COMPOSITE_BOWMAN", "SPEARMAN")
    worker = unit(view(1), "WORKER")
    wound(0, "CROSSBOWMAN", "WARRIOR", (28, 19))
    assert unit(view(1), "WORKER") == worker
    wound(1, "FRIGATE", "TRIREME")
    barbarian = next(key for key, info in view(0)["player"]["hostiles"].items() if info[1:3] == [7, 6])
    fire(0, "ARCHER", 7, 6, int(barbarian.split("-")[1]))
    assert barbarian not in view(0)["player"]["hostiles"]
    print("Upgraded bow, escort, frigate and lethal barbarian shot settled on the two original games", flush=True)


def test(stage, folder):
    seed, env = arrange(stage, folder)
    subprocess.check_call([sys.executable, "-B", Path(__file__).with_name("local_launcher.py"),
                           "--stage", folder, "--dedicated", Path(__file__).stem])
    run, = folder.glob("live-games-*")
    report = json.loads((run / "results.json").read_bytes())
    with Peer(stage.parent, DLL, folder / "replay", seed, env, "duel") as game:
        for entry in report["decisions"]:
            game.duel_order(entry["receipts"][0]["command"], 0, False)
            game.send("duel state")
        for i in (0, 1):
            assert game.send(f"duel view {i}") == report["views"][i]


if __name__ == "__main__":
    if os.getenv("CHM_TEST_LOCAL_PORT_0"):
        play(arguments(__doc__), combat, assigned=True)
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--stage", type=Path, required=True)
        stage = parser.parse_args().stage.resolve()
        with TemporaryDirectory(prefix="ranged-", dir=stage.parent) as tmp:
            test(stage, Path(tmp))
