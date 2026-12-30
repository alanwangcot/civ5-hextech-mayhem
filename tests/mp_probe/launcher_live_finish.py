"""Verify the SDK's final result through the two original games and a restarted referee."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

from launcher_live import observe, play
from launcher_live_opening import collect
from online import arguments
from peer import Peer
from run import DLL


class LastCity(Peer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write("""
do
    local before = DuelRequest
    function DuelRequest(text, state)
        if text == "duel final fixture" then
            local team, other = Teams[Players[0]:GetTeam()], Players[1]:GetTeam()
            team:Meet(other, true)
            team:DeclareWar(other, false)
            Players[0]:InitCity(8, 8):SetPopulation(4, true)
            local city = Players[1]:InitCity(27, 14)
            city:SetPopulation(4, true)
            city:SetDamage(city:GetMaxHitPoints()-1)
            Players[0]:InitUnit(GameInfoTypes.UNIT_WARRIOR, 26, 14)
            for unit in Players[1]:Units() do
                if unit:GetUnitType() == GameInfoTypes.UNIT_SETTLER then
                    unit:Kill(false, -1)
                    break
                end
            end
            return "true"
        elseif text == "duel complete kills" or text == "duel no domination" then
            local complete = text == "duel complete kills"
            Game.SetOption("GAMEOPTION_COMPLETE_KILLS", complete)
            Game.SetVictoryValid(GameInfoTypes.VICTORY_DOMINATION, false)
            assert(Game.IsOption(GameOptionTypes.GAMEOPTION_COMPLETE_KILLS) == complete)
            return tostring(not Game.IsVictoryValid(GameInfoTypes.VICTORY_DOMINATION))
        end
        return before(text, state)
    end
end
""")
        super()._launch(args, settings)


def finish(games, receipt, report, outage):
    attack = games[0].send("duel view 0")
    defender = games[1].send("duel view 1")
    assert "result" not in attack and "result" not in defender
    actor = next(u for u in attack["player"]["units"] if u["x"] == 26 and u["y"] == 14)
    later, = defender["player"]["units"]
    click = games[0].send(f"duel click {actor['id']} 27 14")
    assert click == dict(sent=0, order=[0, 0, actor["id"], -22, 27, 14, 0, 0])
    time.sleep(.046)
    selected = games[1].send(f"duel click {later['id']} 27 13")
    assert selected == dict(sent=0, order=[0, 1, later["id"], 0, 27, 13, 0, 0])
    step = collect(receipt, report).split()
    assert len(step) == 14 and list(map(int, step[3:10])) == [0, actor["id"], -22, 27, 14, 27, 14], step
    final = [receipt(i) for i in (0, 1)]
    assert all(r == dict(settled=1, finished=dict(team=0, victory=2)) for r in final), final
    if outage:
        assert all(len(row) == 1 for row in report["recoveries"])
    for i in (0, 1):
        view = games[i].send(f"duel view {i}")
        assert view["result"] == final[i]["finished"]
        if i == 0:
            conquered, = view["otherCities"]
            assert not conquered["capture"] and (conquered["x"], conquered["y"]) == (27, 14)
        else:
            assert view["city"] is None and view["player"]["units"] == [] and not view["player"]["active"]
    print("Both seats verified the core's result", final, flush=True)



def test(stage, folder):
    seed = Path("seed/saves/Probe.Civ5Save")
    (folder / seed).parent.mkdir(parents=True)
    shutil.copyfile(stage / "baseline.json", folder / "baseline.json")
    env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    with LastCity(stage.parent, DLL, folder / "prepare", stage / seed, env, "duel") as scene:
        assert scene.send("duel final fixture")
        shutil.copyfile(scene.send("save"), folder / seed)

    # The same city can fall with no victory. Test both a surviving unit
    # under Complete Kills and a fully eliminated player.
    for mode in ("complete kills", "no domination"):
        with LastCity(stage.parent, DLL, folder / mode, folder / seed, env, "duel") as game:
            assert game.send("duel " + mode)
            actor = next(u for u in game.send("duel view 0")["player"]["units"] if u["x"] == 26)
            assert game.send(f"duel judge 1 0 0 {actor['id']} -22 27 14 0 0")["accepted"]
            assert game.send("duel state") == dict(turn=0, active=[True, mode == "complete kills"])
            winner, defender = (game.send(f"duel view {i}") for i in (0, 1))
            assert "result" not in winner and "result" not in defender
            assert defender["city"] is None and bool(defender["player"]["units"]) == (mode == "complete kills")
            assert winner["otherCities"][0]["capture"]
    print("Both disabled Domination controls left the result unset", flush=True)
    subprocess.check_call([sys.executable, "-B", Path(__file__).with_name("local_launcher.py"),
                           "--stage", folder, "--dedicated", Path(__file__).stem],
                          env=dict(os.environ, CHM_TEST_OUTAGE="step"))


if __name__ == "__main__":
    if os.getenv("CHM_TEST_LOCAL_PORT_0"):
        args = arguments(__doc__)
        play(args, finish, assigned=True)
        run, = args.stage.glob("live-games-*")
        report = json.loads((run / "results.json").read_bytes())
        info = report["sessions"][0]["info"]
        with observe(args, 0) as link:
            match = link.request("catchup", room=info["room"], build=info["build"], sequence=0)
            order, = match["orders"]
            assert order["result"] == report["views"][0]["result"]
            assert link.request("duel", action="complete", turn=0) == dict(sequence=1, result=order["result"])
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--stage", type=Path, required=True)
        stage = parser.parse_args().stage.resolve()
        with TemporaryDirectory(prefix="finish-", dir=stage.parent) as tmp:
            test(stage, Path(tmp))
