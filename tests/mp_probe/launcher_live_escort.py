# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Escort a Settler, found a city and move a garrison and Worker onto its tile."""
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


class Escort(Peer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write("""
do
    local before = DuelRequest
    function DuelRequest(text, state)
        if text ~= "duel escort fixture" then return before(text, state) end
        Players[0]:InitUnit(GameInfoTypes.UNIT_WARRIOR, 8, 7)
        Players[0]:InitUnit(GameInfoTypes.UNIT_WORKER, 7, 8)
        Players[1]:InitUnit(GameInfoTypes.UNIT_WORKER, 27, 13)
        return "true"
    end
end
""")
        super()._launch(args, settings)


def unit(view, kind, x=None):
    return next(u for u in view["player"]["units"] if u["type"] == "UNIT_" + kind and (x is None or u["x"] == x))


def arrange(stage, folder):
    seed = Path("seed/saves/Probe.Civ5Save")
    (folder / seed).parent.mkdir(parents=True)
    shutil.copyfile(stage / "baseline.json", folder / "baseline.json")
    env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    with Escort(stage.parent, DLL, folder / "prepare", stage / seed, env, "duel") as scene:
        assert scene.send("duel escort fixture")
        shutil.copyfile(scene.send("save"), folder / seed)
    return folder / seed, env


def escort(games, receipt, report, outage):
    def view(i):
        return games[i].send(f"duel view {i}")

    def found(i, settler):
        x, y, uid = settler["x"], settler["y"], settler["id"]
        assert games[i].send(f"duel view action {uid} 21") == dict(sent=0, order=[0, i, uid, 21, x, y, 0, 0])
        assert collect(receipt, report) == f"duel found {i} {uid} {x} {y}"
        assert view(i)["city"]["owner"] == i

    def move(i, actor, destination):
        x, y, uid = destination["x"], destination["y"], actor["id"]
        click = games[i].send(f"duel click {uid} {x} {y}")
        assert click == dict(sent=0, order=[0, i, uid, 0, x, y, 0, 0]), click
        step = list(map(int, collect(receipt, report).split()[3:]))
        assert step[:7] == [i, uid, 0, x, y, x, y] and step[7] < actor["moves"]
        assert step[8:] == [actor["x"], actor["y"], actor["moves"]]
        result = next(u for u in view(i)["player"]["units"] if u["id"] == uid)
        assert result == dict(actor, x=x, y=y, moves=step[7])

    a, b = [unit(view(i), "SETTLER") for i in (0, 1)]
    move(0, unit(view(0), "WARRIOR", 7), a)
    found(0, a)
    found(1, b)
    move(1, unit(view(1), "WARRIOR"), b)
    move(1, unit(view(1), "WORKER"), b)
    for i, tile in enumerate((a, b)):
        stack = [u["type"] for u in view(i)["player"]["units"] if (u["x"], u["y"]) == (tile["x"], tile["y"])]
        assert sorted(stack) == (["UNIT_WARRIOR", "UNIT_WORKER"] if i else ["UNIT_WARRIOR"]), stack


def test(stage, folder):
    seed, env = arrange(stage, folder)
    with Peer(stage.parent, DLL, folder / "check", seed, env, "duel") as game:
        own = game.send("duel view 0")
        # A movement order cannot bypass the SDK's own military or civilian slot limits.
        warrior, worker = unit(own, "WARRIOR", 7), unit(own, "WORKER")
        assert not game.send(f"duel judge 1 0 0 {warrior['id']} 0 8 7 0 0")["accepted"]
        assert not game.send(f"duel judge 2 0 0 {worker['id']} 0 8 8 0 0")["accepted"]
        assert game.send("duel view 0") == own

    subprocess.check_call([sys.executable, "-B", Path(__file__).with_name("local_launcher.py"),
                           "--stage", folder, "--dedicated", Path(__file__).stem])


if __name__ == "__main__":
    if os.getenv("CHM_TEST_LOCAL_PORT_0"):
        play(arguments(__doc__), escort, assigned=True)
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--stage", type=Path, required=True)
        stage = parser.parse_args().stage.resolve()
        with TemporaryDirectory(prefix="escort-", dir=stage.parent) as tmp:
            test(stage, Path(tmp))
