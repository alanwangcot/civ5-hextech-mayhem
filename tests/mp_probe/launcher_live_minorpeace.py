# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Declare war and make peace through the city-state panel on two assigned seats."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from join_ui import minor_popup, war_inputs
from launcher_live import play
from launcher_live_opening import collect
from launcher_live_tribute import Tribute
from online import arguments
from run import DLL


def buttons(game, eui, folder):
    panel = minor_popup(game, eui)
    start = panel.index(b"Controls.WarButton:RegisterCallback" if eui else b"function OnWarButtonClicked")
    end = panel.index(b"Controls.NoUnitSpawningButton:RegisterCallback" if eui else
                      b"function OnStopStartSpawning", start)
    war_inputs(game, eui, folder)
    popup = (folder / "DeclareWarPopup.lua").read_text(encoding="utf-8-sig")
    yes = popup.index("local OnYesClicked = function()", popup.index("BUTTONPOPUP_DECLAREWARMOVE]"))
    return panel[start:end].decode("ascii"), popup[yes:popup.index("local buttonText", yes)]


class Diplomacy(Tribute):
    def _launch(self, args, settings):
        game = Path(args[args.index("--game-dir")+1])
        eui = Path(os.environ["CHM_TEST_EUI"]) if self.run.name == "1" and os.getenv("CHM_TEST_EUI") else None
        controls, confirm = buttons(game, eui, self.run)
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
do
    local bnw_mode, kiMadePeace = true, 1
    local g_iMinorCivTeamID, g_minorCivTeamID, m_iLastAction, m_lastAction
    local Mouse, Controls = {eLClick=1}, {}
    for _, name in ipairs({"WarButton", "PeaceButton"}) do
        Controls[name] = {RegisterCallback=function(self, _, handler) self.click=handler end}
    end
    local Network = {SendChangeWar=function() error("Bypassed authority") end}
    local UI = {AddPopup=function(info)
        assert(info.Type == ButtonPopupTypes.BUTTONPOPUP_DECLAREWARMOVE and info.Option1)
        local eRivalTeam = info.Data1
""" + confirm + """
        OnYesClicked()
    end}
""" + controls + """
    local old = DuelRequest
    function DuelRequest(text, state)
        local id = text:match("^duel view ally (%d+)$")
        if id then
            if not Teams[0]:IsHasMet(1) then Teams[0]:Meet(1, true) end
            Players[tonumber(id)]:ChangeMinorCivFriendshipWithMajor(1, 100)
            return "true"
        end
        local action, team = text:match("^duel view panel (%a+) (%d+)$")
        if not action then return old(text, state) end
        local seat = Game.GetActivePlayer()
        g_iMinorCivTeamID, g_minorCivTeamID = tonumber(team), tonumber(team)
        local us, them = Players[seat]:GetTeam(), tonumber(team)
        local war = Teams[us]:IsAtWar(them)
        Controls[action.."Button"].click()
        assert(Teams[us]:IsAtWar(them) == war and Teams[them]:IsAtWar(us) == war)
        return "[" .. table.concat({Game.ChmProbeOrder(seat)}, ",") .. "]"
    end
end
""")
        super()._launch(args, settings)


def exercise(games, receipt, report, outage):
    def row(i):
        return games[i].send(f"duel view {i}")["cityStates"][0]

    team = row(0)[10]
    expected = [0, 0]
    for i, action, tag, name in ((0, "War", -18, "war"), (1, "War", -18, "war"),
                                 (1, "Peace", -77, "minorpeace"), (0, "Peace", -77, "minorpeace")):
        click = f"duel view panel {action} {team}"
        order = games[i].send(click)
        assert order == [0, i, tag, team, 0, 0, 0, 0], order
        assert collect(receipt, report) == f"duel {name} {i} {team}"
        expected[i] = int(action == "War")
        for seat in (0, 1):
            assert row(seat)[10:13] == [team, expected[seat], 0], row(seat)
        assert not games[i].send(click)


def test(stage, folder):
    env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    with Diplomacy(stage.parent, DLL, folder / "seed", stage / "seed/saves/Probe.Civ5Save", env, "duel") as game:
        for i in (0, 1):
            hand = game.send(f"duel view {i}")["player"]["draft"]
            game.duel_order(f"duel draft {i} pick {hand['round']} {2-i} {hand['revision']}", 0, False)
        game.duel_order("duel prepare", 0, False)
        minor, team, _ = game.send("duel view settle")
        assert game.send(f"duel view minor {minor} meet")
        peace = f"duel minorpeace 0 {team}"
        assert not game.send(peace)
        (folder / "baseline.json").write_text(json.dumps(game.send("state")))
        game.send("save")

        # Only the negative test has an allied city-state. Its ally joins
        # the war, and neither can be removed by a unilateral peace request.
        assert game.send(f"duel view ally {minor}")
        game.duel_order("duel war 0 1", 0, False)
        before = game.send("duel view 0")
        row = before["cityStates"][0]
        assert row[3] == 1 and row[10:13] == [team, 1, 1], row
        assert not game.send("duel minorpeace 0 1") and not game.send(peace)
        assert game.send("duel view 0") == before

    subprocess.check_call([sys.executable, "-B", Path(__file__).with_name("local_launcher.py"),
                           "--stage", folder, "--dedicated", Path(__file__).stem])


if __name__ == "__main__":
    if os.getenv("CHM_TEST_LOCAL_PORT_0"):
        play(arguments(__doc__), exercise, Diplomacy, assigned=True)
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--stage", type=Path, required=True)
        stage = parser.parse_args().stage.resolve()
        with TemporaryDirectory(prefix="minorpeace-", dir=stage.parent) as tmp:
            test(stage, Path(tmp))
