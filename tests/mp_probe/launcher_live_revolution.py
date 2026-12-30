# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Change ideology through the stock and EUI confirmation after a rival generates tourism."""
from functools import partial
import json
import os
from pathlib import Path
import sys
import tempfile

from join_ui import social_policy_input
from launcher_live import play, shared_opening
from launcher_live_ideology import Fixture, IdeologyClient, rejoin
from launcher_live_opening import collect
from online import arguments
from research_live import seed
from run import DLL


class Pressure(Fixture):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
local initial = DuelRequest
function DuelRequest(text, state)
    if text == "duel view contact" then
        Teams[0]:Meet(1, true)
        Teams[0]:SetHasTech(GameInfoTypes.TECH_RADIO, true, 0, false)
        Players[0]:GetCapitalCity():SetNumRealBuilding(GameInfoTypes.BUILDING_EIFFEL_TOWER, 1)
        return tostring(GameInfoTypes.POLICY_BRANCH_FREEDOM)
    end
    if text == "duel view grant" then
        for i = 0, 1 do Players[i]:SetNumFreeTenets(3, true) end
        return "true"
    end
    local seat = text:match("^duel view next tenet ([01])$")
    if seat then return tostring(Players[tonumber(seat)]:GetAvailableTenets(1)[1]) end
    if text == "duel view pressure" then
        return "["..Players[0]:GetTourism()..","..Players[0]:GetInfluenceOn(1)..","..
            Players[1]:GetPublicOpinionUnhappiness().."]"
    end
    return initial(text, state)
end
""")
        super()._launch(args, settings)


def prepare(stage):
    folder = Path(tempfile.mkdtemp(prefix="revolution-", dir=stage.parent))
    source = seed(stage, folder)
    mode = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    with Pressure(stage.parent, DLL, folder / "seed", source, mode, "duel") as server:
        server.duel_order("duel prepare", 0, False)
        assert server.send("duel view modern")
        for seat in (0, 1):
            server.duel_order(f"duel complete {seat}", 0, seat == 1)
        server.duel_order("duel prepare", 1, False)
        freedom = server.send("duel view contact")
        order = server.send("duel view order id")
        for seat, branch in enumerate((freedom, order)):
            server.duel_order(f"duel ideology {seat} {branch} 100", 1, False)
        assert server.send("duel view grant")
        for seat in (0, 1):
            for _ in range(3):
                item = server.send(f"duel view next tenet {seat}")
                server.duel_order(f"duel policy {seat} policy {item}", 1, False)
        for turn in range(1, 5):
            for seat in (0, 1):
                server.duel_order(f"duel complete {seat}", turn, seat == 1)
            server.duel_order("duel prepare", turn + 1, False)
            if "pressure" in server.send("duel view 1"):
                break
        assert server.send("duel view reset turn")
        view = server.send("duel view 1")
        tourism, influence, unhappiness = server.send("duel view pressure")
        assert min(tourism, influence, unhappiness) > 0 and view["pressure"] == [freedom, unhappiness]
        for i, target, current, count in ((0, order, freedom, 3), (1, freedom, order, 2),
                                           (1, freedom, freedom, 3), (1, order, order, 3), (1, 0, order, 3)):
            assert not server.send(f"duel policy {i} switch {target} {current} {count}")
        assert server.send("duel view 1") == view
        (folder / "baseline.json").write_text(json.dumps(server.send("state")))
        server.send("save")
    return folder


class Client(IdeologyClient):
    def _launch(self, args, settings):
        game = Path(args[args.index("--game-dir") + 1])
        eui = Path(os.environ["CHM_TEST_EUI"]) if self.run.name == "1" and os.getenv("CHM_TEST_EUI") else None
        ui = social_policy_input(game, eui).decode("utf8")
        binding = Path(__file__).with_name("PolicyInput.lua").read_text(encoding="utf8")
        if eui:
            show = ui[ui.index("Controls.SwitchIdeologyButton:RegisterCallback"):ui.index("local function ChooseTenet(")]
            confirm = ui[ui.index("Controls.ChangeIdeologyConfirmYes:RegisterCallback"):
                         ui.index("Controls.ChangeIdeologyConfirmNo:RegisterCallback")]
        else:
            show = ui[ui.index("function ChooseChangeIdeology("):ui.index("function OnChangeIdeologyConfirmYes(")]
            confirm = ui[ui.index("function OnChangeIdeologyConfirmYes("):
                         ui.index("Controls.ChangeIdeologyConfirmYes:RegisterCallback")]
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
do
local prior = DuelRequest
local Network = {SendChangeIdeology=function() error("Sent native ideology change") end}
local GetActivePlayer, GameInfoPolicyBranchTypes = Game.GetActivePlayer, GameInfo.PolicyBranchTypes
local Events = {AudioPlay2DSound=function() end}
local ChooseChangeIdeology, OnChangeIdeologyConfirmYes
local Controls = {
    ChangeIdeologyConfirm={SetHide=function() end},
    LabelConfirmChangeIdeology={LocalizeAndSetText=function() end},
    SwitchIdeologyButton={RegisterCallback=function(_,_,f) ChooseChangeIdeology=f end},
    ChangeIdeologyConfirmYes={RegisterCallback=function(_,_,f) OnChangeIdeologyConfirmYes=f end}
}
""" + binding + show + confirm + """
function DuelRequest(text, state)
    local seat = Game.GetActivePlayer()
    if text == "duel view bonus" then
        return tostring(Game.GetNumFreePolicies(Players[seat]:GetPublicOpinionPreferredIdeology()))
    end
    if text == "duel view switch" or text == "duel view stale" then
        ChooseChangeIdeology()
        if text == "duel view stale" then chmChange[3] = chmChange[3] - 1 end
        OnChangeIdeologyConfirmYes()
    elseif text == "duel view repeat" then
        Network.SendChangeIdeology()
    else return prior(text, state) end
    return "[" .. table.concat({Game.ChmProbeOrder(seat)}, ",") .. "]"
end
end
""")
        super()._launch(args, settings)


def revolt(saved, games, receipt, report, outage):
    rome = games[1]
    before = rome.send("duel view 1")
    original = games[0].send("duel view 0")
    branch, target = before["ideology"]["id"], before["pressure"][0]
    count = len(before["ideology"]["tenets"])
    bonus = rome.send("duel view bonus")
    assert bonus == 1  # Second adopter, on top of the retained tenet.
    assert not rome.send("duel view stale")
    assert rome.send("duel view 1") == before
    assert rome.send("duel view switch") == [0, 1, -14, 3, target, branch, count, 0]
    assert collect(receipt, report) == f"duel policy 1 switch {target} {branch} {count}"
    after = rome.send("duel view 1")
    assert after["ideology"] == dict(id=target, free=count - 2 + bonus, tenets=[]), after["ideology"]
    assert "pressure" not in after and after["anarchy"] > 0 and after["culture"] == 0
    assert not rome.send("duel view repeat") and rome.send("duel view 1") == after
    assert games[0].send("duel view 0")["ideology"] == original["ideology"]
    chosen = []
    for _ in range(after["ideology"]["free"]):
        item = rome.send("duel view tenets")[0]
        assert rome.send(f"duel view tenet {item}") == [0, 1, -14, 1, item, 0, 0, 0]
        assert collect(receipt, report) == f"duel policy 1 policy {item}"
        chosen.append(item)
    if outage:
        assert all(len(side) == 1 for side in report["recoveries"])
    for seat, game in enumerate(games):
        assert game.send("turngate click")["held"] == [1, 0, seat, 13]
        assert collect(receipt, report) == f"duel complete {seat}"
    shared_opening(1, receipt, report)
    for seat, game in enumerate(games):
        saved.append(game.send(f"duel view {seat}"))
    assert saved[1]["ideology"] == dict(id=target, free=0, tenets=sorted(chosen))
    assert saved[1].get("anarchy", 0) == after["anarchy"] - 1
    print("Rome adopted its preferred ideology, spent its carryover and adopter bonus, and served one turn of anarchy.", flush=True)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        args = arguments(__doc__)
        saved = []
        play(args, partial(revolt, saved), Client, assigned=True)
        for i, expected in enumerate(saved):
            rejoin(args, i, expected)
