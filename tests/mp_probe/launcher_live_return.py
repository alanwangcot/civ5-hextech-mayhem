# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Reload one rescued settler, recover another in play, then choose Return and Take."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from join_ui import return_popup
from launcher_live import play
from launcher_live_opening import collect
from online import arguments
from peer import Peer
from run import DLL


class Civilian(Peer):
    def _launch(self, args, settings):
        game = Path(args[args.index("--game-dir")+1])
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write("""
do
    local before, handlers, PopupLayouts = DuelRequest, {}, {}
    local pGiftingPlayer, pGiftedPlayer, pUnit, popupText
    local Locale = {ConvertTextKey=function(k) return k end}
    local Network = {SendReturnCivilian=function() error("Native civilian bypass") end}
    local function SetPopupText() end
    local function AddButton(k, cb) handlers[k] = cb end
    local function print() end
""" + return_popup(game).decode("utf-8-sig") + """
    function DuelRequest(text, state)
        if text == "duel civilian fixture" then
            local team, other = Teams[Players[0]:GetTeam()], Players[1]:GetTeam()
            team:Meet(other, true)
            assert(not team:IsAtWar(other))
            local function rescue(i, x, y)
                Players[i]:InitUnit(GameInfoTypes.UNIT_WARRIOR, x, y)
                local u = Players[GameDefines.BARBARIAN_PLAYER]:InitUnit(GameInfoTypes.UNIT_SETTLER, x+1, y)
                u:SetOriginalOwner(1-i)
            end
            rescue(0, 6, 10)
            rescue(1, 30, 14)
            return "true"
        end
        local choice = text:match("^duel view civilian (%u+)$")
        if not choice then return before(text, state) end
        local i, kind = Game.GetActivePlayer(), ButtonPopupTypes.BUTTONPOPUP_RETURN_CIVILIAN
        local id, original = Game.ChmProbePendingUnitChoice(i, kind)
        PopupLayouts[kind]({Data1=i, Data2=original, Data3=id})
        assert(handlers["TXT_KEY_POP_RETURN_CIVILIAN_CONFIRMATION_" .. choice])()
        return "[" .. table.concat({Game.ChmProbeOrder(i)}, ",") .. "]"
    end
end
""")
        super()._launch(args, settings)


def targets(player, x, y):
    actor, = [u["id"] for u in player["units"] if (u["x"], u["y"]) == (x, y)]
    victim, = [int(key.split("-")[1]) for key, u in player["hostiles"].items()
               if u[:3] == ["UNIT_SETTLER", x+1, y]]
    return actor, victim


def exercise(games, receipt, report, outage):
    def view(i):
        return games[i].send(f"duel view {i}")

    assert view(0)["civilian"][1] == 1 and "civilian" not in view(1)
    actor, victim = targets(view(1)["player"], 30, 14)
    click = games[1].send(f"duel click {actor} 31 14")
    assert click == dict(sent=0, order=[0, 1, actor, -22, 31, 14, victim, 0]), click
    step = collect(receipt, report).split()
    assert step[:2] == ["duel", "steps"] and list(map(int, step[3:10])) == [1, actor, -22, 31, 14, 31, 14]
    assert all(len(entries) == 1 for entries in report["recoveries"])

    for i, choice, flag in ((0, "RETURN", 1), (1, "TAKE", 0)):
        uid, original = view(i)["civilian"]
        assert original == 1-i
        owner = original if flag else i
        before = {u["id"] for u in view(owner)["player"]["units"]}
        click = games[i].send(f"duel view civilian {choice}")
        assert click == [0, i, -71, uid, original, flag, 0, 0], click
        assert collect(receipt, report) == f"duel returncivilian {i} {uid} {original} {flag}"
        assert "civilian" not in view(i) and all(u["id"] != uid for u in view(i)["player"]["units"])
        new, = [u for u in view(owner)["player"]["units"] if u["id"] not in before]
        if flag:
            assert new["type"] == "UNIT_SETTLER", new
        else:
            assert (new["type"], new["x"], new["y"], new["moves"]) == ("UNIT_WORKER", 31, 14, 0), new


def test(stage, folder):
    seed = Path("seed/saves/Probe.Civ5Save")
    env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    with Civilian(stage.parent, DLL, folder / "seed", stage / seed, env, "duel") as game:
        assert game.send("duel civilian fixture")
        actor, victim = targets(game.send("duel view 0")["player"], 6, 10)
        assert game.send(f"duel judge 1 0 0 {actor} -22 7 10 {victim} 0")["accepted"]
        game.send("duel state")
        pending = game.send("duel view 0")["civilian"]
        uid, original = pending
        assert original == 1
        assert not game.send(f"duel returncivilian 1 {uid} 1 1")
        assert not game.send(f"duel returncivilian 0 {actor} 1 1")
        assert not game.send(f"duel returncivilian 0 {uid} 0 1")
        assert game.send("duel view 0")["civilian"] == pending
        (folder / "baseline.json").write_text(json.dumps(game.send("state")))
        game.send("save")

    subprocess.check_call([sys.executable, "-B", Path(__file__).with_name("local_launcher.py"),
                           "--stage", folder, "--dedicated", Path(__file__).stem],
                          env=dict(os.environ, CHM_TEST_OUTAGE="step"))
    run, = folder.glob("live-games-*")
    report = json.loads((run / "results.json").read_bytes())
    # The save loader uses the array overload. The new capture uses
    # Civ V's CvPopupInfo overload, which the host implements directly.
    calls = json.loads((run / "0/host-report.json").read_bytes())["stubCalls"]["calls"]
    assert sum(c["count"] for c in calls if c["method"] == "ICvUserInterface2::AddPopup") == 1
    with Peer(stage.parent, DLL, folder / "replay", folder / seed, env, "duel") as game:
        for entry in report["decisions"]:
            command = entry["receipts"][0]["command"]
            game.duel_order(command, 0, False)
            if command.startswith("duel returncivilian "):
                assert not game.send(command)
        for i, expected in enumerate(report["views"]):
            assert game.send(f"duel view {i}") == expected, i
    print("Both civilian choices survived replay and could not be repeated", flush=True)


if __name__ == "__main__":
    if os.getenv("CHM_TEST_LOCAL_PORT_0"):
        play(arguments(__doc__), exercise, Civilian, assigned=True)
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--stage", type=Path, required=True)
        stage = parser.parse_args().stage.resolve()
        with TemporaryDirectory(prefix="civilian-", dir=stage.parent) as tmp:
            test(stage, Path(tmp))
