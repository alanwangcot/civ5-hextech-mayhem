# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Set up siege units from UnitPanel, then fire using the remaining movement."""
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
from policy_live import PolicyClient
from run import DLL


class Scene(Peer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write("""
do
    local before = DuelRequest
    function DuelRequest(text, state)
        if text ~= "duel siege fixture" then return before(text, state) end
        Teams[0]:Meet(1, true)
        Teams[0]:DeclareWar(1, false)
        Players[0]:InitUnit(GameInfoTypes.UNIT_CATAPULT, 6, 6)
        Players[1]:InitUnit(GameInfoTypes.UNIT_WARRIOR, 7, 6)
        Players[1]:InitUnit(GameInfoTypes.UNIT_TREBUCHET, 27, 19)
        Players[0]:InitUnit(GameInfoTypes.UNIT_WARRIOR, 28, 19)
        return "true"
    end
end
""")
        super()._launch(args, settings)


class Player(PolicyClient):
    def _launch(self, args, settings):
        if self.run.name == "1" and os.getenv("CHM_TEST_EUI"):
            self.eui = Path(os.environ["CHM_TEST_EUI"])
        super()._launch(args, settings)


def at(game, owner, x, y):
    return next(u for u in game.send(f"duel view {owner}")["player"]["units"]
                if (u["x"], u["y"]) == (x, y))


def siege(games, receipt, report, outage):
    for i, (x, y) in enumerate(((6, 6), (27, 19))):
        game, rival = games[i], games[1-i]
        actor = at(game, i, x, y)
        victim = at(rival, 1-i, x+1, y)
        uid = actor["id"]
        assert actor["setup"] is False
        cmd = f"duel view posture {uid} MISSION_SET_UP_FOR_RANGED_ATTACK"
        click = game.send(cmd)
        assert click == dict(sent=0, order=[0, i, uid, 9, x, y, 0, 0]), click
        assert collect(receipt, report) == f"duel stance {i} {uid} 9 {x} {y}"
        assert at(game, i, x, y) == dict(actor, setup=True, moves=actor["moves"]-60)
        assert game.send(f"duel fire {uid} {x+1} {y}") == dict(sent=0, order=[0, i, uid, 19, x+1, y, victim["id"], 0])
        result = list(map(int, collect(receipt, report).split()[3:]))
        assert result == [i, uid, 19, x+1, y, x, y, 0, x, y, 60], result
        after = at(game, i, x, y)
        assert after["setup"] and after["moves"] == 0
        assert 0 < at(rival, 1-i, x+1, y)["hp"] < victim["hp"]
    print("Both UnitPanel setup clicks spent one move and allowed the same-turn shot", flush=True)


def test(stage, folder):
    seed = Path("seed/saves/Probe.Civ5Save")
    (folder / seed).parent.mkdir(parents=True)
    shutil.copyfile(stage / "baseline.json", folder / "baseline.json")
    env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    with Scene(stage.parent, DLL, folder / "prepare", stage / seed, env, "duel") as scene:
        assert scene.send("duel siege fixture")
        shutil.copyfile(scene.send("save"), folder / seed)
    with Peer(stage.parent, DLL, folder / "controls", folder / seed, env, "duel") as game:
        catapult = at(game, 0, 6, 6)["id"]
        defender = at(game, 1, 7, 6)["id"]
        assert not game.send(f"duel judge 1 0 0 {catapult} 19 7 6 0 0")["accepted"]
        assert not game.send(f"duel stance 1 {defender} 9 7 6")
        assert not game.send(f"duel stance 0 {catapult} 9 6 7")
        assert game.send(f"duel stance 0 {catapult} 9 6 6")
        assert not game.send(f"duel stance 0 {catapult} 9 6 6")
        assert at(game, 0, 6, 6)["moves"] == 60
        pending = game.send("save")
    with Peer(stage.parent, DLL, folder / "restored", pending, env, "duel") as game:
        assert at(game, 0, 6, 6)["setup"]
    subprocess.check_call([sys.executable, "-B", Path(__file__).with_name("local_launcher.py"),
                           "--stage", folder, "--dedicated", Path(__file__).stem])


if __name__ == "__main__":
    if os.getenv("CHM_TEST_LOCAL_PORT_0"):
        play(arguments(__doc__), siege, Player, assigned=True)
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--stage", type=Path, required=True)
        stage = parser.parse_args().stage.resolve()
        with TemporaryDirectory(prefix="siege-", dir=stage.parent) as tmp:
            test(stage, Path(tmp))
