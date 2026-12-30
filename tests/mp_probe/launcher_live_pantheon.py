# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Select one pantheon belief simultaneously, then retry the losing seat at the new price."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
import tempfile

from join_ui import pantheon_input
from launcher_live import play
from launcher_live_opening import collect
from link import ms
from online import arguments
from peer import Peer
from run import DLL
from windows import WINDOW, midpoint


class Believers(Peer):
    def _launch(self, args, settings):
        # Both capitals must still be able to afford the second pantheon.
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write("""
local duel = DuelRequest
function DuelRequest(text, state)
    if text ~= "duel view faith" then return duel(text, state) end
    local price = Game.GetMinimumFaithNextPantheon()
    for i = 0, 1 do Players[i]:ChangeFaith(price*2) end
    return tostring(price)
end
""")
        super()._launch(args, settings)


def prepare(stage):
    folder = Path(tempfile.mkdtemp(prefix="pantheon-", dir=stage.parent))
    source = stage / "seed/saves/Probe.Civ5Save"
    env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    with Believers(stage.parent, DLL, folder / "seed", source, env, "duel") as server:
        for i in (0, 1):
            player = server.send(f"duel view {i}")["player"]
            hand = player["draft"]
            server.duel_order(f"duel draft {i} pick {hand['round']} {2-i} {hand['revision']}", 0, False)
            unit = next(u for u in player["units"] if u["type"] == "UNIT_SETTLER")
            server.duel_order(f"duel found {i} {unit['id']} {unit['x']} {unit['y']}", 0, False)
            assert server.send(f"duel pantheon {i} 0 100") is False
        assert server.send("duel view faith") > 0
        for item in (2147483647, 1000):
            assert server.send(f"duel pantheon 1 {item} 100") is False
        (folder / "baseline.json").write_text(json.dumps(server.send("state")))
        server.send("save")
    return folder


class BeliefClient(Peer):
    def _launch(self, args, settings):
        pantheon_input(Path(args[args.index("--game-dir") + 1]), self.run)
        ui = (self.run / "ChoosePantheonPopup.lua").read_text(encoding="utf-8-sig")
        callback = ui[ui.index("function SelectPantheon("):ui.index("Controls.Yes:RegisterCallback")]
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write("""
do
local Network = {SendFoundPantheon = function() error("Bypassed the dedicated game") end}
local g_bPantheons, g_BeliefID = 1
local Controls = {ConfirmText={LocalizeAndSetText=function() end}, ChooseConfirm={SetHide=function() end}}
local Events = {AudioPlay2DSound=function() end}
local function OnClose() end
local SelectPantheon, OnYes
""" + callback + """
local duel = DuelRequest
function DuelRequest(text, state)
    local reform = text:match("^duel view reform") ~= nil
    local prefix = reform and "duel view reform" or "duel view belief"
    local item = text:match("^" .. prefix .. " (%d+)$")
    if not item and text ~= prefix then return duel(text, state) end
    g_bPantheons = reform and 0 or 1
    local seat = Game.GetActivePlayer()
    if item then
        assert(not Game.ChmProbePantheonOrder(1-seat, tonumber(item), reform))
        SelectPantheon(tonumber(item))
        OnYes()
    end
    local p = Players[seat]
    local choices = reform and Game.GetAvailableReformationBeliefs() or Game.GetAvailablePantheonBeliefs()
    local blocker = reform and EndTurnBlockingTypes.ENDTURN_BLOCKING_ADD_REFORMATION_BELIEF
                            or EndTurnBlockingTypes.ENDTURN_BLOCKING_FOUND_PANTHEON
    return string.format('{"price":%d,"faith":%d,"belief":%d,"available":[%s],"pending":[%s],"blocked":%s}',
        Game.GetMinimumFaithNextPantheon(), p:GetFaith(), p:GetBeliefInPantheon(),
        table.concat(choices, ","), table.concat({Game.ChmProbeOrder(seat)}, ","),
        tostring(p:GetEndTurnBlockingType() == blocker))
end
end
""")
        super()._launch(args, settings)


def contest(games, receipt, report, outage):
    before = [g.send("duel view belief") for g in games]
    belief, other = before[0]["available"][:2]
    deadline = sum(r["deadline"] for r in report["openings"][0]) / 2
    deadline += max(10, int((ms() - deadline) / WINDOW) + 8) * WINDOW

    def click(i):
        pending = games[i].send(f"at {deadline:.4f} duel view belief {belief}")
        assert pending == dict(before[i], pending=[0, i, -27, belief, 0, 0, 0, 0]), pending
        return pending

    with ThreadPoolExecutor(2) as pool:
        report["clicks"] = list(pool.map(click, (0, 1)))
    clicks = [game.send("duel view timing")["selection"][6] for game in games]
    command = collect(receipt, report).split()
    for clicked, opened in zip(clicks, report["openings"][0]):
        assert midpoint(clicked + opened["server"] - opened["deadline"]) == int(command[4]), clicks
    winner = int(command[2])
    loser = 1 - winner
    assert command[:4] == ["duel", "pantheon", str(winner), str(belief)]
    assert receipt(loser) == dict(refused="choice", turn=0, settled=1)
    after = [g.send("duel view belief") for g in games]
    assert not any(row["pending"] or belief in row["available"] for row in after)
    assert after[winner]["belief"] == belief and after[loser]["belief"] == -1
    assert after[winner]["faith"] == before[winner]["faith"] - before[winner]["price"]
    assert after[loser]["faith"] == before[loser]["faith"]
    assert after[loser]["price"] == after[winner]["price"] > before[winner]["price"]
    assert not games[loser].send(f"duel view belief {belief}")["pending"]
    assert games[loser].send(f"duel view belief {other}")["pending"]
    assert collect(receipt, report).split()[:4] == ["duel", "pantheon", str(loser), str(other)]
    if outage == "pantheon":
        assert all(len(rows) == 1 and rows[0]["joined"] == 1 for rows in report["recoveries"])
    final = games[loser].send("duel view belief")
    assert final["belief"] == other and final["faith"] == before[loser]["faith"] - after[loser]["price"]
    print("Belief", belief, "went to", winner, "and seat", loser, "paid", after[loser]["price"], "for", other)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        play(arguments(__doc__), contest, BeliefClient, assigned=True)
