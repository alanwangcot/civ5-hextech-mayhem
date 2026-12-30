# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Confirm war through the game, wait for approval, then fire a separate shot."""
import json
from pathlib import Path
import sys
import tempfile

from join_ui import war_inputs
from launcher_live import play
from launcher_live_opening import collect
from online import arguments
from peer import Peer
from run import DLL


class Encounter(Peer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
local old = DuelRequest
function DuelRequest(text, state)
    if text == "duel view encounter" then
        Teams[0]:Meet(1, true)
        for i = 0, 1 do
            Teams[i]:Meet(22, true)
            Teams[i]:Meet(23, true)
            Players[i]:InitUnit(GameInfoTypes.UNIT_ARCHER, 6+i, 6)
        end
        Game.SetOption("GAMEOPTION_ALWAYS_PEACE", true)
    elseif text == "duel view permit" then
        Game.SetOption("GAMEOPTION_ALWAYS_PEACE", false)
    else
        return old(text, state)
    end
    return tostring(Teams[0]:CanDeclareWar(1))
end
""")
        super()._launch(args, settings)


def prepare(stage):
    folder = Path(tempfile.mkdtemp(prefix="war-", dir=stage.parent))
    source = stage / "seed/saves/Probe.Civ5Save"
    env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    with Encounter(stage.parent, DLL, folder / "seed", source, env, "duel") as server:
        for i in (0, 1):
            hand = server.send(f"duel view {i}")["player"]["draft"]
            server.duel_order(f"duel draft {i} pick {hand['round']} {2-i} {hand['revision']}", 0, False)
        for team in (1, 0, 63, 64, 2147483647):
            assert server.send(f"duel war 0 {team}") is False
        assert not server.send("duel view encounter")
        assert not server.send("duel war 0 1")
        assert server.send("duel view permit")
        (folder / "baseline.json").write_text(json.dumps(server.send("state")))
        server.send("save")
        server.duel_order("duel war 0 1", 0, False)
        for i in (0, 1):
            assert not server.send(f"duel war {i} {1-i}")
    return folder


class WarClient(Peer):
    def _launch(self, args, settings):
        # Extract the callbacks generated for stock (seat 0) and EUI (seat 1).
        war_inputs(Path(args[args.index("--game-dir") + 1]), self.run.name == "1", self.run)
        popup = (self.run / "DeclareWarPopup.lua").read_text(encoding="utf-8-sig")

        def callback(kind):
            key = f"PopupLayouts[ButtonPopupTypes.BUTTONPOPUP_DECLAREWAR{kind}]"
            start = popup.index("local OnYesClicked = function()", popup.index(key))
            return popup[start:popup.index("local buttonText", start)] + "\n OnYesClicked()"

        stock = 'error("No separate EUI confirmation")'
        if (self.run / "DiploList.lua").exists():
            source = (self.run / "DiploList.lua").read_text(encoding="utf-8-sig")
            body = source[source.index("function OnYes()"):source.index("Controls.Yes:RegisterCallback")]
            stock = ("local g_WarTarget = eRivalTeam\n"
                     "local Controls = {WarConfirm={SetHide=function() end}}\nlocal " + body + "\n OnYes()")
        lua = '''
local old=DuelRequest
function DuelRequest(text,state)
    local gesture, target=text:match("^duel view war (%a+) (%d+)$")
    if not gesture then return old(text,state) end
    local seat=Game.GetActivePlayer()
    local team=Teams[Players[seat]:GetTeam()]
    local eRivalTeam=tonumber(target)
    local rivalTeam=Teams[eRivalTeam]
    local iX,iY=7,6
    local plot=Map.GetPlot(iX,iY)
    local Network={SendChangeWar=function() error("Bypassed authority") end}
    if gesture=="invalid" then
        assert(not Game.ChmProbeWarOrder(1,0))
        for _, id in ipairs({seat,-1,63,64,2147483647}) do
            assert(Game.ChmProbeSubmitWar(id))
        end
        Game.DoFromUIDiploEvent(FromUIDiploEventTypes.FROM_UI_DIPLO_EVENT_HUMAN_DECLARES_WAR,seat,0,0)
    elseif gesture=="move" then
        plot=nil
        %MOVE%
    elseif gesture=="shot" then
        assert(ProbeSelect(Map.GetPlot(6,6):GetUnit(0):GetID()))
        %RANGE%
    elseif gesture=="leader" then
        Game.DoFromUIDiploEvent(FromUIDiploEventTypes.FROM_UI_DIPLO_EVENT_HUMAN_DECLARES_WAR,eRivalTeam,1,0)
    elseif gesture=="list" then
        %LIST%
    elseif gesture~="read" then error(gesture) end
    return string.format('{"war":%s,"pending":[%s],"sent":%d,"damage":%d}',
        tostring(team:IsAtWar(eRivalTeam)),table.concat({Game.ChmProbeOrder(seat)},","),
        ProbeNativeSends(), Map.GetPlot(iX,iY):GetUnit(0):GetDamage())
end
'''
        lua = lua.replace("%MOVE%", callback("MOVE")).replace("%RANGE%", callback("RANGESTRIKE"))
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write(lua.replace("%LIST%", stock))
        super()._launch(args, settings)


def declarations(games, receipt, report, outage):
    def click(i, method, team):
        return games[i].send(f"duel view war {method} {team}")

    for i in (0, 1):
        assert click(i, "invalid", 1-i) == dict(war=False, pending=[], damage=0, sent=0)
    for i, method, team in [(0, "shot", 1), (1, "leader", 22), (1, "move", 23), (0, "list", 22)]:
        before = click(i, method, team)
        assert before == dict(war=False, pending=[0, i, -18, team, 0, 0, 0, 0], sent=0, damage=0), before
        assert collect(receipt, report) == f"duel war {i} {team}"
        assert click(i, "read", team) == dict(war=True, pending=[], damage=0, sent=0)
        assert not click(i, method, team)["pending"]
    assert click(1, "read", 0)["war"]
    units = games[0].send("duel view 0")["player"]["units"]
    actor = next(u["id"] for u in units if u["type"] == "UNIT_ARCHER")
    shot = games[0].send(f"duel fire {actor} 7 6")
    assert shot["order"] and not shot["sent"], shot
    result = collect(receipt, report)
    assert result.split()[3:8] == ["0", str(actor), "19", "7", "6"], result
    damage = [click(i, "read", 1-i)["damage"] for i in (0, 1)]
    assert damage[0] == damage[1] and damage[0] > 0, damage


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        play(arguments(__doc__), declarations, WarClient, assigned=True)
