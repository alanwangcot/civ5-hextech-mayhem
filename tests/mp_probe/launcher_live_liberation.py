# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Use --stage with a fresh Quick Duel. Reload a pending capture, then return the city to its fallen city-state."""
import argparse
from functools import partial
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from launcher_live import play
from launcher_live_capture import city
from launcher_live_minor_capture import Client, Scene, settle
from launcher_live_opening import collect
from online import arguments
from run import DLL


class Occupied(Scene):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write("""
do
local before = DuelRequest
function DuelRequest(text, state)
    local minor = tonumber(text:match("^duel occupy (%d+)$"))
    if not minor then return before(text, state) end
    -- Rome takes the city-state's only city. Carthage's units are already beside it.
    local c = Players[minor]:GetCapitalCity()
    local x, y = c:GetX(), c:GetY()
    local rome = Players[1]:GetTeam()
    for _, enemy in ipairs({Players[0]:GetTeam(), Players[minor]:GetTeam()}) do
        Teams[rome]:Meet(enemy, true)
        Teams[rome]:DeclareWar(enemy, false)
    end
    Players[1]:AcquireCity(c, true, false)
    c = Map.GetPlot(x, y):GetPlotCity()
    assert(c:GetOwner() == 1 and c:GetOriginalOwner() == minor and not Players[minor]:IsAlive())
    c:SetDamage(c:GetMaxHitPoints()-1)
    return tostring(c:GetID())
end
end
""")
        super()._launch(args, settings)


def liberate(scene, games, receipt, report, outage):
    minor, (x, y), guard = scene["minor"], scene["city"], scene["guard"][0]

    def verify(owner):
        for game in games:
            assert game.send(f"duel view guard {minor} {guard} {x} {y}") == [-1, owner, minor, False]

    # Both games loaded this undecided city. The popup callback reads the
    # Liberate offer from the restored state, never from this script.
    verify(0)
    town = city(games[0].send("duel view 0"), x, y)
    assert town["capture"] and town["occupied"] and town["id"] == scene["captured"], town
    uid = town["id"]
    assert games[0].send(f"duel view capture {uid} liberate") == [1, 0, -28, uid, 3, 0, 0, 0]
    assert collect(receipt, report) == f"duel capture 0 {uid} liberate"
    settled = report["initialSequence"] + len(report["decisions"])
    assert all(len(r) == 1 and r[0]["joined"] == settled for r in report["recoveries"]), report["recoveries"]
    verify(minor)
    final = games[0].send("duel view 0")
    assert not any((c["x"], c["y"]) == (x, y) for c in final["otherCities"])
    # The city-state is alive again and allied with its liberator.
    state = next(row for row in final["cityStates"] if row[0] == minor)
    assert state[3] == 0, state
    print("Liberated city-state", minor, "at", x, y, flush=True)


def test(stage, folder):
    seed = stage / "seed/saves/Probe.Civ5Save"
    with Occupied(stage.parent, DLL, folder / "seed", seed, dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server"), "duel") as game:
        scene = settle(game)
        x, y = scene["city"]
        held = game.send(f"duel occupy {scene['minor']}")
        # Rome took this city from its original owner, so it has nobody to liberate.
        assert not game.send(f"duel capture 1 {held} liberate")
        game.duel_order(f"duel capture 1 {held} puppet", 1, False)
        assert game.send(f"duel judge 1 1 0 {scene['spear']} -22 {x} {y} 0 0")["accepted"]
        game.send("duel state")
        town = city(game.send("duel view 0"), x, y)
        assert town["capture"], town
        assert not game.send(f"duel capture 1 {town['id']} liberate")
        (folder / "baseline.json").write_text(json.dumps(game.send("state")))
        (folder / "battle.json").write_text(json.dumps(dict(scene, captured=town["id"])))
        game.send("save")

    subprocess.check_call([sys.executable, "-B", Path(__file__).with_name("local_launcher.py"),
                           "--stage", folder, "--dedicated", Path(__file__).stem],
                          env=dict(os.environ, CHM_TEST_OUTAGE="capture"))


if __name__ == "__main__":
    if os.getenv("CHM_TEST_LOCAL_PORT_0"):
        args = arguments(__doc__)
        scene = json.loads((args.stage / "battle.json").read_bytes())
        play(args, partial(liberate, scene), Client, assigned=True, continuing=True)
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--stage", type=Path, required=True)
        stage = parser.parse_args().stage.resolve()
        with TemporaryDirectory(prefix="liberation-", dir=stage.parent) as tmp:
            test(stage, Path(tmp))
