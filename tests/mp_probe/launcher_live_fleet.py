# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Navigate visible coast and ocean, dock at a friendly port and fire after sailing."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from launcher_live import play
from launcher_live_opening import collect
from online import arguments
from peer import Peer
from run import DLL


class Fleet(Peer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write("""
do
    local before = DuelRequest
    function DuelRequest(text, state)
        if text ~= "duel fleet fixture" then return before(text, state) end
        Teams[0]:Meet(1, true)
        Teams[0]:DeclareWar(1, false)
        local port = assert(Players[0]:InitCity(16, 10))
        Players[0]:InitUnit(GameInfoTypes.UNIT_WARRIOR, 16, 10)
        Players[1]:InitUnit(GameInfoTypes.UNIT_WARRIOR, 16, 9)
        assert(port:CanRangeStrikeAt(16, 9))
        Players[0]:InitUnit(GameInfoTypes.UNIT_FRIGATE, 18, 10)
        Players[1]:InitUnit(GameInfoTypes.UNIT_FRIGATE, 22, 16)
        Players[0]:InitUnit(GameInfoTypes.UNIT_TRIREME, 19, 16)
        Players[1]:InitUnit(GameInfoTypes.UNIT_TRIREME, 24, 13)
        return "true"
    end
end
""")
        super()._launch(args, settings)


def boat(view, kind="FRIGATE"):
    return next(u for u in view["player"]["units"] if u["type"] == "UNIT_" + kind)


def arrange(stage, folder):
    seed = Path("seed/saves/Probe.Civ5Save")
    (folder / seed).parent.mkdir(parents=True)
    shutil.copyfile(stage / "baseline.json", folder / "baseline.json")
    env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    with Fleet(stage.parent, DLL, folder / "prepare", stage / seed, env, "duel") as scene:
        assert scene.send("duel fleet fixture")
        shutil.copyfile(scene.send("save"), folder / seed)
    return folder / seed, env


def sail(games, receipt, report, outage):
    def view(i):
        return games[i].send(f"duel view {i}")

    def move(i, kind, x, y, remaining):
        unit = boat(view(i), kind)
        click = games[i].send(f"duel click {unit['id']} {x} {y}")
        assert click == dict(sent=0, order=[0, i, unit["id"], 0, x, y, 0, 0]), click
        decision = list(map(int, collect(receipt, report).split()[3:]))
        assert decision == [i, unit["id"], 0, x, y, x, y, remaining, unit["x"], unit["y"], unit["moves"]]
        assert boat(view(i), kind) == dict(unit, x=x, y=y, moves=remaining)

    move(0, "FRIGATE", 16, 10, 180)
    move(0, "FRIGATE", 17, 10, 120)
    move(1, "TRIREME", 24, 14, 180)
    move(1, "FRIGATE", 20, 16, 180)
    uid = boat(view(1))["id"]
    victim = boat(view(0), "TRIREME")["id"]
    assert games[1].send(f"duel fire {uid} 19 16") == dict(sent=0, order=[0, 1, uid, 19, 19, 16, victim, 0])
    assert list(map(int, collect(receipt, report).split()[3:])) == [1, uid, 19, 19, 16, 20, 16, 0, 20, 16, 180]
    assert 0 < boat(view(0), "TRIREME")["hp"] < 100
    print("Docked with a garrison, sailed back out, moved along the coast and fired after crossing ocean", flush=True)


def test(stage, folder):
    seed, env = arrange(stage, folder)
    with Peer(stage.parent, DLL, folder / "pair", seed, env, "duel") as game:
        a, b = [game.send(f"duel view {i}") for i in (0, 1)]
        uid = boat(b)["id"]
        assert not game.send(f"duel judge 1 0 0 {boat(a)['id']} 0 17 9 0 0")["accepted"]
        assert not game.send(f"duel judge 2 0 1 {uid} 0 26 13 0 0")["accepted"]
        defender = next(u for u in b["player"]["units"] if (u["x"], u["y"]) == (16, 9))
        attack = f"0 0 {a['city']['id']} -32 16 9 {defender['id']} 0"
        shot, move = game.send(f"duel judge 3 {attack} 0 1 {uid} 0 20 16 0 0")["accepted"]
        assert move == [1, uid, 0, 20, 16, 20, 16, 180, 22, 16, 300]
        assert not game.send(f"duel judge 4 0 1 {uid} 0 19 16 0 0")["accepted"]
        assert not game.send(f"duel judge 5 0 1 {uid} 0 16 10 0 0")["accepted"]
        expected = [game.send(f"duel view {i}") for i in (0, 1)]
    # A paired long path re-plans after its predecessor, including a city shot.
    with Peer(stage.parent, DLL, folder / "pair-replay", seed, env, "duel") as game:
        game.duel_order("duel steps 0 " + " ".join(map(str, shot + move)), 0, False)
        game.send("duel state")
        assert [game.send(f"duel view {i}") for i in (0, 1)] == expected

    subprocess.check_call([sys.executable, "-B", Path(__file__).with_name("local_launcher.py"),
                           "--stage", folder, "--dedicated", Path(__file__).stem])


if __name__ == "__main__":
    if os.getenv("CHM_TEST_LOCAL_PORT_0"):
        play(arguments(__doc__), sail, assigned=True)
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--stage", type=Path, required=True)
        stage = parser.parse_args().stage.resolve()
        with TemporaryDirectory(prefix="fleet-", dir=stage.parent) as tmp:
            test(stage, Path(tmp))
