# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Confirm the SDK鈥檚 score victory at a paired End Turn, including replay."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from launcher_live import observe, play
from launcher_live_opening import collect
from online import arguments
from policy_live import PolicyClient
from run import DLL, ROOT


class TimeScene(PolicyClient):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write("""
do
    local before = DuelRequest
    function DuelRequest(text, state)
        if text ~= "duel time fixture" then return before(text, state) end
        -- Keep elapsed turns for native victory eligibility, while the
        -- private launcher's opening starts at journal turn zero.
        Game.SetGameTurn(0)
        Players[0]:GetCapitalCity():SetPopulation(8, true)
        Game.SetMaxTurns(Game.GetElapsedGameTurns() + 1)
        assert(Game.IsVictoryValid(GameInfoTypes.VICTORY_TIME))
        return tostring(Game.GetElapsedGameTurns())
    end
end
""")
        super()._launch(args, settings)


def score(games, receipt, report, outage):
    for i, game in enumerate(games):
        assert "result" not in game.send(f"duel view {i}")
        assert game.send("duel view endnow") == [1, 0, i, 13], game.send("duel view needs")
        assert collect(receipt, report) == f"duel complete {i}"
    for i, game in enumerate(games):
        final = receipt(i)
        assert final == dict(settled=2, finished=dict(team=0, victory=0)), final
        view = game.send(f"duel view {i}")
        assert view["result"] == final["finished"] and view["player"]["turn"] == 1
        assert len(report["recoveries"][i]) == 1
    assert len(report["openings"]) == 1
    # The players are still on the results screen. No helper retains a
    # live seat or sends another pulse to a game that may be shutting down.
    for seat in (0, 1):
        with observe(args, seat) as link:
            end = link.request("enter", local_load=True, build=report["sessions"][seat]["info"]["build"])
            assert end["result"] == final["finished"] and not end.get("save"), end
        if os.getenv("CHM_INVITE_PORT"):
            # The same invitation must report a finished match before launching Civ V.
            runtime = Path(os.environ["RUNTIME_DIRECTORY"])
            with TemporaryDirectory(dir=runtime) as folder:
                reply = subprocess.run([ROOT / "build/mp-session/CHM-Network-Test.exe", "--invite"],
                                       input=(runtime / f"seat{seat}.chmjoin").read_bytes() + b"\n",
                                       cwd=folder, capture_output=True, timeout=18,
                                       creationflags=subprocess.CREATE_NO_WINDOW)
                assert reply.returncode == 3 and not reply.stdout and not reply.stderr
                assert not (Path(folder) / "Match.Civ5Save").exists()
    print("Both clients verified Time victory on the new turn without opening it", flush=True)


def test(stage, folder):
    seed = Path("seed/saves/Probe.Civ5Save")
    (folder / seed).parent.mkdir(parents=True)
    shutil.copyfile(stage / "baseline.json", folder / "baseline.json")
    env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    with TimeScene(stage.parent, DLL, folder / "prepare", stage / seed, env, "duel") as game:
        # The SDK deliberately ignores score victories in the first ten turns.
        for turn in range(12):
            game.duel_order("duel prepare", turn, False)
            for i in (0, 1):
                hand = game.send(f"duel view {i}")["player"]["draft"]
                if hand and not hand["locked"]:
                    game.duel_order(f"duel draft {i} pick {hand['round']} {2-i} {hand['revision']}", turn, False)
                civic = game.send(f"duel view civic {i}")
                if civic["tradition"] >= 0:
                    game.duel_order(f"duel policy {i} branch {civic['tradition']}", turn, False)
                elif civic["options"]:
                    game.duel_order(f"duel policy {i} policy {min(civic['options'])}", turn, False)
            if turn == 11:
                break
            game.duel_order("duel complete 0", turn, False)
            game.duel_order("duel complete 1", turn, True)
        assert game.send("duel time fixture") == 11
        shutil.copyfile(game.send("save"), folder / seed)

    subprocess.check_call([sys.executable, "-B", Path(__file__).with_name("local_launcher.py"),
                           "--stage", folder, "--dedicated", Path(__file__).stem],
                          env=dict(os.environ, CHM_TEST_OUTAGE="advance"))


if __name__ == "__main__":
    if "--host" in sys.argv:
        args = arguments(__doc__)
        play(args, score, PolicyClient, assigned=True)
        run, = args.stage.glob("live-games-*")
        report = json.loads((run / "results.json").read_bytes())
        info = report["sessions"][0]["info"]
        with observe(args, 0) as link:
            match = link.request("catchup", room=info["room"], build=info["build"], sequence=0)
            first, last = match["orders"]
            assert "result" not in first and last["advance"]
            assert last["result"] == report["views"][0]["result"]
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--stage", type=Path, required=True)
        stage = parser.parse_args().stage.resolve()
        with TemporaryDirectory(prefix="score-", dir=stage.parent) as tmp:
            test(stage, Path(tmp))
