# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Run directly with --stage to exercise land combat in two server-assigned games."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

from launcher_live import play
from launcher_live_opening import collect
from online import arguments
from peer import Peer
from run import DLL


class Scene(Peer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write("""
do
    local before = DuelRequest
    function DuelRequest(text, state)
        if text ~= "duel melee fixture" then return before(text, state) end
        local team, other = Teams[Players[0]:GetTeam()], Players[1]:GetTeam()
        team:Meet(other, true)
        team:DeclareWar(other, false)
        assert(team:IsAtWar(other))
        local function spawn(seat, x, y, hp, kind)
            local plot = Map.GetPlot(x, y)
            assert(not plot:IsUnit() and not plot:IsWater() and not plot:IsMountain(), x .. "," .. y)
            local u = assert(Players[seat]:InitUnit(kind or GameInfoTypes.UNIT_WARRIOR, x, y))
            if hp then u:SetDamage(u:GetMaxHitPoints() - hp, -1) end
        end
        spawn(0, 6, 6)
        spawn(1, 7, 6)
        Players[1]:InitUnit(GameInfoTypes.UNIT_WORKER, 7, 6)
        spawn(0, 6, 10)
        spawn(1, 7, 10, 1)
        spawn(0, 12, 10, 1)
        spawn(1, 13, 10)
        spawn(1, 27, 11)
        Map.GetPlot(28, 11):SetImprovementType(GameInfoTypes.IMPROVEMENT_BARBARIAN_CAMP)
        spawn(GameDefines.BARBARIAN_PLAYER, 28, 11, 1, GameInfoTypes.UNIT_BARBARIAN_WARRIOR)
        spawn(1, 28, 16)
        Map.GetPlot(29, 16):SetImprovementType(GameInfoTypes.IMPROVEMENT_BARBARIAN_CAMP)
        spawn(1, 30, 14)
        spawn(0, 31, 14, nil, GameInfoTypes.UNIT_WORKER)
        spawn(0, 27, 19)
        spawn(1, 28, 19)
        Players[1]:InitUnit(GameInfoTypes.UNIT_WORKER, 28, 19)
        spawn(0, 3, 17)
        spawn(1, 4, 17)
        return "true"
    end
end
""")
        super()._launch(args, settings)


def prepare(stage, folder):
    seed = Path("seed/saves/Probe.Civ5Save")
    (folder / seed).parent.mkdir(parents=True)
    shutil.copyfile(stage / "baseline.json", folder / "baseline.json")
    with Scene(stage.parent, DLL, folder / "prepare", stage / seed, dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server"), "duel") as g:
        assert g.send("duel melee fixture")
        shutil.copyfile(g.send("save"), folder / seed)

        # Same window. The escort wins priority and moves off the worker.
        def warrior(i, x, y):
            units = g.send(f"duel view {i}")["player"]["units"]
            return next(u for u in units if (u["x"], u["y"], u["type"]) == (x, y, "UNIT_WARRIOR"))

        a, b = warrior(0, 27, 19), warrior(1, 28, 19)
        assert not g.send(f"duel judge 1 0 0 {a['id']} -22 29 19 0 0")["accepted"]
        strike = f"0 0 {a['id']} -22 28 19 {b['id']} 0"
        result = g.send(f"duel judge 2 0 1 {b['id']} 0 29 19 0 0 {strike}")
        move, = result["accepted"]
        assert move[:7] == [1, b["id"], 0, 29, 19, 29, 19] and warrior(0, 27, 19) == a
        assert not g.send(f"duel judge 3 {strike}")["accepted"]


def melee(games, receipt, report, outage):
    def view(i):
        return games[i].send(f"duel view {i}")["player"]

    def at(i, x, y, kind="UNIT_WARRIOR"):
        return next((u for u in view(i)["units"] if (u["x"], u["y"], u["type"]) == (x, y, kind)), None)

    def attack(i, actor, x, y, mission=-22, defender=0):
        click = games[i].send(f"duel click {actor['id']} {x} {y}")
        assert click == dict(sent=0, order=[0, i, actor["id"], mission, x, y, defender, 0]), click

    def steps():
        command = collect(receipt, report).split()
        assert command[:2] == ["duel", "steps"] and len(command) in (3, 14, 25), command
        return [list(map(int, command[j:j+11])) for j in range(3, len(command), 11)]

    def resolve(i, x, y, end):
        actor = at(i, x, y)
        targets = view(i)["hostiles"]
        victim = at(1-i, x+1, y)
        defender = victim["id"] if victim else next(int(k.split("-")[1]) for k, u in targets.items()
                                                     if u[1:3] == [x+1, y])
        attack(i, actor, x+1, y, defender=defender)
        step, = steps()
        assert step[:7] == [i, actor["id"], -22, x+1, y, *end], step
        assert step[8:] == [x, y, actor["moves"]], step
        return actor

    protected = at(1, 7, 6, "UNIT_WORKER")
    resolve(0, 6, 6, (6, 6))
    assert protected and at(1, 7, 6, "UNIT_WORKER") == protected
    defender = at(1, 7, 6)
    for unit in (at(0, 6, 6), defender):
        assert 0 < unit["hp"] < 100 and unit["xp"] > 0, unit
    assert view(0)["hostiles"][f"1-{defender['id']}"][3] == defender["hp"]

    def correct_enemy(i, key, hp):
        before = games[i].send(f"duel view {i}")
        assert before["player"]["hostiles"][key][3] != hp
        owner, uid = key.split("-")
        assert games[i].send(f"unit health {owner} {uid} {hp}") == hp
        notice = receipt(i, during=True)
        assert notice["correction"] == "opponent" and notice["settled"] == len(report["decisions"]), notice
        assert games[i].send(f"duel view {i}") == before

    correct_enemy(0, f"1-{defender['id']}", 100)

    # Let the ordinary idle check find each error after real combat. The
    # original hit, XP and movement costs must survive without a second attack.
    for i, unit, hp in ((0, at(0, 6, 6), 100), (1, defender, 1)):
        before = games[i].send(f"duel view {i}")
        assert abs(unit["hp"] - hp) > 1 and games[i].send(f"unit health {unit['id']} {hp}") == hp
        notice = receipt(i, during=True)
        assert notice["correction"] == "hp" and notice["settled"] == len(report["decisions"]), notice
        assert games[i].send(f"duel view {i}") == before

    winner = resolve(0, 6, 10, (7, 10))
    assert not at(1, 7, 10) and at(0, 7, 10)["id"] == winner["id"]
    lost = resolve(0, 12, 10, (-1, -1))
    assert not any(u["id"] == lost["id"] for u in view(0)["units"]) and at(1, 13, 10)
    before = view(1)["hostiles"]
    barb, = [key for key, unit in before.items() if key.startswith("63-") and unit[1:3] == [28, 11]]
    assert before[barb][4] == 1
    correct_enemy(1, barb, 75)
    gold = view(1)["gold"]
    resolve(1, 27, 11, (28, 11))
    assert barb not in view(1)["hostiles"] and at(1, 28, 11)["xp"] > 0 and view(1)["gold"] > gold
    gold = view(1)["gold"]
    mover = at(1, 28, 16)
    attack(1, mover, 29, 16, 0)
    clear, = steps()
    assert clear[:7] == [1, mover["id"], 0, 29, 16, 29, 16] and view(1)["gold"] > gold
    assert at(0, 31, 14, "UNIT_WORKER")
    resolve(1, 30, 14, (31, 14))
    assert not at(0, 31, 14, "UNIT_WORKER") and at(1, 31, 14, "UNIT_WORKER")

    # Fire before the defender's previous move has reached the attacker.
    source, target = at(0, 27, 19), at(1, 28, 19)
    worker = at(1, 28, 19, "UNIT_WORKER")
    attack(1, target, 29, 19, 0)
    time.sleep(.046)
    attack(0, source, 28, 19, defender=target["id"])
    move, = steps()
    assert move[:7] == [1, target["id"], 0, 29, 19, 29, 19], move
    assert steps() == [] and at(0, 27, 19) == source, view(0)
    assert worker and at(1, 28, 19, "UNIT_WORKER") == worker

    units = [at(0, 3, 17), at(1, 4, 17)]
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(lambda i: attack(i, units[i], 4-i, 17, defender=units[1-i]["id"]), (0, 1)))
    accepted = steps()
    if len(accepted) == 1:
        accepted += steps()
    assert sorted(s[:3] for s in accepted) == [[i, u["id"], -22] for i, u in enumerate(units)], accepted
    assert all(0 < at(i, 3+i, 17)["hp"] < 100 and at(i, 3+i, 17)["xp"] >= 9 for i in (0, 1))


def run(stage):
    with TemporaryDirectory(prefix="melee-", dir=stage.parent) as tmp:
        folder = Path(tmp)
        prepare(stage, folder)
        subprocess.check_call([sys.executable, "-B", Path(__file__).with_name("local_launcher.py"),
                               "--stage", folder, "--dedicated", Path(__file__).stem])
        path, = folder.glob("live-games-*/results.json")
        report = json.loads(path.read_bytes())
        with Peer(stage.parent, DLL, folder / "replay", folder / "seed/saves/Probe.Civ5Save",
                  dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server"), "duel") as game:
            for entry in report["decisions"]:
                game.send(entry["receipts"][0]["command"])
                game.send("duel state")
            for i, expected in enumerate(report["views"]):
                assert game.send(f"duel view {i}") == expected, i
        print("Melee decisions reproduced in a fresh game", flush=True)


if __name__ == "__main__":
    if os.getenv("CHM_TEST_LOCAL_PORT_0"):
        play(arguments(__doc__), melee, assigned=True)
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--stage", type=Path, required=True)
        run(parser.parse_args().stage.resolve())
