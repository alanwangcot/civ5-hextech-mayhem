# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Two assigned Quick Duel games declare war and resolve an adjacent naval melee attack."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from launcher_live import play
from launcher_live_fleet import boat
from launcher_live_opening import collect
from online import arguments
from peer import Peer
from run import DLL


class Ships(Peer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
do
    local old = DuelRequest
    function DuelRequest(text, state)
        if text == "duel ships" then
            Teams[0]:Meet(1, true)
            for y = 13, 15 do
                local p = Map.GetPlot(24, y)
                assert(p:IsWater() and not p:IsUnit())
            end
            Players[1]:InitUnit(GameInfoTypes.UNIT_TRIREME, 24, 13)
            local target = Players[0]:InitUnit(GameInfoTypes.UNIT_TRIREME, 24, 14)
            target:SetDamage(target:GetMaxHitPoints() - 1, -1)
            -- Retain sight after the defender sinks.
            Players[0]:InitUnit(GameInfoTypes.UNIT_FRIGATE, 24, 15)
            return tostring(Teams[1]:CanDeclareWar(0))
        elseif text == "duel view fleet war" then
            Game.DoFromUIDiploEvent(FromUIDiploEventTypes.FROM_UI_DIPLO_EVENT_HUMAN_DECLARES_WAR, 0, 1, 0)
            assert(ProbeNativeSends() == 0)
            return "[" .. table.concat({Game.ChmProbeOrder(1)}, ",") .. "]"
        end
        return old(text, state)
    end
end
""")
        super()._launch(args, settings)


def arrange(stage, folder):
    seed = Path("seed/saves/Probe.Civ5Save")
    (folder / seed).parent.mkdir(parents=True)
    shutil.copyfile(stage / "baseline.json", folder / "baseline.json")
    with Ships(stage.parent, DLL, folder / "prepare", stage / seed,
               dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server"), "duel") as game:
        assert game.send("duel ships")
        shutil.copyfile(game.send("save"), folder / seed)

        def views():
            return [game.send(f"duel view {i}") for i in (0, 1)]

        peaceful = views()
        defender, actor = (boat(v, "TRIREME")["id"] for v in peaceful)
        assert not game.send(f"duel judge 1 0 1 {actor} -22 24 14 {defender} 0")["accepted"]
        assert views() == peaceful
        game.duel_order("duel war 1 0", 0, False)
        hostile = views()
        assert not game.send(f"duel judge 2 0 1 {actor} -22 24 14 {defender+1} 0")["accepted"]
        assert views() == hostile


def naval(games, receipt, report, outage):
    def view(i):
        return games[i].send(f"duel view {i}")

    assert games[1].send("duel view fleet war") == [0, 1, -18, 0, 0, 0, 0, 0]
    assert collect(receipt, report) == "duel war 1 0"
    defender, actor = (boat(view(i), "TRIREME") for i in (0, 1))
    victim, uid = defender["id"], actor["id"]
    assert defender["hp"] == 1 and view(1)["player"]["hostiles"][f"0-{victim}"][3] == 1
    click = games[1].send(f"duel click {uid} 24 14")
    assert click == dict(sent=0, order=[0, 1, uid, -22, 24, 14, victim, 0]), click
    step = list(map(int, collect(receipt, report).split()[3:]))
    carthage, rome = view(0)["player"], view(1)
    ship = boat(rome, "TRIREME")
    assert step == [1, uid, -22, 24, 14, 24, 14, ship["moves"], 24, 13, actor["moves"]], step
    assert (ship["id"], ship["x"], ship["y"]) == (uid, 24, 14)
    assert ship["hp"] > 0 and ship["xp"] > actor["xp"] and ship["moves"] < actor["moves"], ship
    assert all(u["id"] != victim for u in carthage["units"]) and f"0-{victim}" not in rome["player"]["hostiles"]
    assert carthage["hostiles"][f"1-{uid}"][:4] == ["UNIT_TRIREME", 24, 14, ship["hp"]]
    print("Naval melee survivor", ship, flush=True)


if __name__ == "__main__":
    if os.getenv("CHM_TEST_LOCAL_PORT_0"):
        play(arguments(__doc__), naval, Ships, assigned=True)
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--stage", type=Path, required=True)
        stage = parser.parse_args().stage.resolve()
        with TemporaryDirectory(prefix="naval-", dir=stage.parent) as tmp:
            arrange(stage, Path(tmp))
            subprocess.check_call([sys.executable, "-B", Path(__file__).with_name("local_launcher.py"),
                                   "--stage", tmp, "--dedicated", Path(__file__).stem])
