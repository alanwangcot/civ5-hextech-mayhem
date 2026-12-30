# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Play a two-way peace negotiation through the original stock and EUI callbacks."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from deal_terms import GOLD, PEACE, both, click, command, deal, offers, relation
from join_ui import peace_inputs
from launcher_live import play
from launcher_live_opening import collect
from online import arguments
from peer import Peer
from run import DLL


class Scene(Peer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write("""
do
    local before = DuelRequest
    function DuelRequest(text, state)
        if text == "duel peace fixture" then
            Teams[0]:Meet(1, true)
            for i = 0, 1 do Players[i]:ChangeGold(100) end
            return tostring(Teams[0]:CanDeclareWar(1))
        elseif text == "duel peace locked" or text == "duel peace unlocked" then
            Game.SetOption("GAMEOPTION_NO_CHANGING_WAR_PEACE", text == "duel peace locked")
            return tostring(Teams[0]:CanChangeWarPeace(1))
        end
        return before(text, state)
    end
end
""")
        super()._launch(args, settings)


TREATY = deal(*both(PEACE))


def callbacks(src, eui):
    def method(name):
        start = src.index("function " + name + "(")
        return "local " + src[start:src.index("\nend", start)+4] + "\n"

    code = method("OnOpenPlayerDealScreen") + method("OnBack")
    if eui:
        code += "local min, huge = math.min, math.huge\n"
        for name in ("AddDeclarationOfFriendship", "AddGoldTrade", "AddGoldPerTurnTrade", "AddResourceTrade"):
            start = src.index("local function " + name + "(")
            code += src[start:src.index("\n\tend", start)+5] + "\n"
        code += """
local PocketDoFHandler = AddDeclarationOfFriendship
local function PocketGoldHandler(us)
    AddGoldTrade({TakeFocus=function() end}, us == 1 and g_iUs or g_iThem, 30)
end
local function PocketGoldPerTurnHandler(us)
    AddGoldPerTurnTrade({TakeFocus=function() end}, us == 1 and g_iUs or g_iThem, us == 1 and 1 or 2)
end
local function PocketResourceHandler(us, id)
    AddResourceTrade(us == 1 and g_iUs or g_iThem, id)
end
"""
    else:
        for name in ("PocketDoFHandler", "PocketGoldHandler", "PocketGoldPerTurnHandler", "PocketResourceHandler"):
            code += method(name)
    for item in ("AllowEmbassy", "OpenBorders"):
        if eui:
            start = src.index("local function Add" + item + "(")
            code += src[start:src.index("\n\tend", start)+5] + "\n"
            code += f"local function Pocket{item}Handler(us) Add{item}(us == 1 and g_iUs or g_iThem) end\n"
        else:
            code += method("Pocket" + item + "Handler")
    if eui:
        at = src.index("function()", src.index("Controls.ProposeButton:RegisterCallback("))
        return code + "local OnPropose = " + src[at:src.index("\nend)", at)+4] + "\n"
    at = src.index("if( g_iUs   ~= -1 )", src.index("function OnShowHide("))
    show = src[at:src.index("-- reset all the controls", at)]
    return code + method("OnPropose") + "displaySides = function()\n" + show + "\nend\n"


class TradePlayer(Peer):
    def _launch(self, args, settings):
        game = Path(args[args.index("--game-dir")+1])
        eui = Path(os.environ["CHM_TEST_EUI"]) if self.run.name == "1" and os.getenv("CHM_TEST_EUI") else None
        peace_inputs(game, eui, self.run)
        src = (self.run / "TradeLogic.lua").read_text(encoding="utf-8-sig", errors="replace")
        with (self.run / "peer.lua").open("a", encoding="utf-8") as stream:
            stream.write("""
do
    local before, closed = DuelRequest, false
    local g_Deal, g_iPeaceDuration = Game.ChmProbeTradeFixture(), Game.GetPeaceDuration()
    local g_iDealDuration = Game.GetDealDuration()
    local g_iUs, g_iThem, g_PVPTrade, g_bPVPTrade, g_bTradeReview
    local PROPOSE_TYPE, WITHDRAW_TYPE, ACCEPT_TYPE, CANCEL_TYPE, REFUSE_TYPE = 1, 2, 3, 0, 1
    -- One player's open offer to the other. The SDK lists it for both.
    local function openOffer(from, to)
        for a, b, last in Game.ChmProbeDealStatus(from):gmatch("%[(%d+),(%d+),(%-?%d+)") do
            if tonumber(a) == from and (not to or tonumber(b) == to) and last == "-1" then return tonumber(b) end
        end
    end
    local UI = {
        ShiftKeyDown=function() return false end,
        DoProposeDeal=function() error("Native proposal bypass") end,
        DoFinalizePlayerDeal=function() error("Native finalization bypass") end,
        HasMadeProposal=function(a) return openOffer(a) or -1 end,
        ProposedDealExists=function(a,b) return openOffer(a, b) ~= nil end,
        LoadProposedDeal=function(a,b) assert(Game.ChmProbeTradeFixture(a,b)) end
    }
    local function displaySides() end
    local ContextPtr = {SetHide=function(_, hide)
        closed = hide
        if not hide then displaySides() end
    end, CallParentShowHideHandler=function() end}
    local function DoClearDeal() g_Deal:ClearItems() end
    local function DoUpdateButtons() end
    local function DoClearTable() end
    local function DisplayDeal() end
    local function DoUIDealChangedByHuman() end
""" + callbacks(src, eui) + """
    function DuelRequest(text, state)
        local cmd = text:match("^duel view negotiate (%a+)$")
        if not cmd then return before(text, state) end
        local seat = Game.GetActivePlayer()
        if cmd == "war" then
            Game.ChmProbeSubmitWar(1-seat)
        else
            OnOpenPlayerDealScreen(1-seat)
            if cmd == "embassy" or cmd == "borders" or cmd == "one" then
                local add = cmd == "borders" and PocketOpenBordersHandler or PocketAllowEmbassyHandler
                assert(g_Deal:GetNumItems() == 0)
                add(1)
                if cmd ~= "one" then add(0) end
            elseif cmd == "friendship" then
                PocketDoFHandler(1)
            elseif cmd == "buy" or cmd == "sell" then
                local us = cmd == "buy" and 1 or 0
                PocketGoldHandler(us)
                PocketResourceHandler(1-us, GameInfoTypes.RESOURCE_DYE)
            elseif cmd == "exchange" or cmd == "gift" then
                -- Seat 1 owns the iron, whichever player proposes.
                PocketResourceHandler(seat, GameInfoTypes.RESOURCE_IRON)
                if cmd == "exchange" then
                    PocketGoldPerTurnHandler(seat)
                    PocketResourceHandler(1-seat, GameInfoTypes.RESOURCE_DYE)
                end
            end
            local single = cmd == "one" or cmd == "gift"
            local reply = cmd == "accept" or cmd == "decline" or cmd == "withdraw"
            assert(reply or g_Deal:GetNumItems() == (single and 1 or cmd == "exchange" and 3 or 2))
            if cmd == "edit" then
                g_Deal:AddGoldTrade(seat, 5)
                assert(g_Deal:GetNumItems() == 3)
                Players[seat]:ChangeGold(-100)
            end
            if cmd == "decline" then OnBack(REFUSE_TYPE)
            elseif cmd == "accept" then OnPropose(ACCEPT_TYPE)
            elseif cmd == "withdraw" then OnPropose(WITHDRAW_TYPE)
            else OnPropose(PROPOSE_TYPE) end
            if cmd == "edit" then Players[seat]:ChangeGold(100) end
            assert(closed == (cmd ~= "edit"))
        end
        return "[" .. table.concat({Game.ChmProbeOrder(seat)}, ",") .. "]"
    end
end
""")
        super()._launch(args, settings)


def negotiate(games, receipt, report, outage):
    def views():
        return [g.send(f"duel view {i}") for i, g in enumerate(games)]

    def check(offer=None, accepted=False):
        for i, value in enumerate(views()):
            assert relation(value, 1-i) == (dict(truce=1) if accepted else dict(war=1)), value["relations"]
            assert offers(value) == ([] if offer is None else [[offer, 1-offer, -1, *TREATY]]), value.get("deals")
            assert not accepted or [row[2] for row in value["deals"]] == [10], value["deals"]

    def submit(i, action):
        held = games[i].send(f"duel view negotiate {action}")
        assert held == click(i, action, 1-i, TREATY), (action, held)
        assert collect(receipt, report) == command(i, action, 1-i, TREATY)
        check(i if action == "offer" else None, action == "accept")

    treasury = [v["gold100"] for v in views()]
    assert games[0].send("duel view negotiate war") == [0, 0, -18, 1, 0, 0, 0, 0]
    assert collect(receipt, report) == "duel war 0 1"
    check()
    for game in games:
        assert not game.send("duel view negotiate edit")
    check()
    submit(0, "offer")
    submit(1, "decline")
    submit(1, "offer")
    submit(1, "withdraw")
    submit(1, "offer")
    submit(0, "accept")
    assert [v["gold100"] for v in views()] == treasury
    for game in games:
        assert not game.send("duel view negotiate war")
    print("Decline and withdrawal kept the war. Acceptance made mutual peace with no gold exchanged.", flush=True)


def test(stage, folder):
    seed = Path("seed/saves/Probe.Civ5Save")
    (folder / seed).parent.mkdir(parents=True)
    shutil.copyfile(stage / "baseline.json", folder / "baseline.json")
    env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    with Scene(stage.parent, DLL, folder / "prepare", stage / seed, env, "duel") as scene:
        assert scene.send("duel peace fixture")
        shutil.copyfile(scene.send("save"), folder / seed)
    with Scene(stage.parent, DLL, folder / "controls", folder / seed, env, "duel") as game:
        offer = command(0, "offer", 1, TREATY)
        assert not game.send(offer)
        game.duel_order("duel war 0 1", 0, False)
        assert not game.send(command(1, "accept", 0, TREATY))
        assert not game.send(command(0, "offer", 1, deal((PEACE, 0))))  # A treaty binds both players.
        assert not game.send(command(0, "offer", 1, deal((GOLD, 0, 5))))  # Nothing but a treaty ends a war.
        for other in (0, 2, 7):
            assert not game.send(command(0, "offer", other, TREATY))
        assert not game.send("duel peace locked")
        assert not game.send(offer)
        assert game.send("duel peace unlocked")
        game.duel_order(offer, 0, False)
        assert not game.send(offer)
        for seat, action in ((1, "offer"), (0, "accept"), (1, "withdraw"), (0, "counter")):
            assert not game.send(command(seat, action, 1-seat, TREATY)), action
        pending = game.send("save")
    with Peer(stage.parent, DLL, folder / "pending", pending, env, "duel") as game:
        assert offers(game.send("duel view 1")) == [[0, 1, -1, *TREATY]]
        accept = command(1, "accept", 0, TREATY)
        game.duel_order(accept, 0, False)
        assert not game.send(accept)
        assert not game.send("duel war 0 1")
        for turn in range(11):
            game.duel_order("duel prepare", turn, False)
            for i in (0, 1):
                hand = game.send(f"duel view {i}")["player"]["draft"]
                if hand and not hand["locked"]:
                    game.duel_order(f"duel draft {i} pick {hand['round']} {2-i} {hand['revision']}", turn, False)
            game.duel_order("duel complete 0", turn, False)
            game.duel_order("duel complete 1", turn, True)
        assert not relation(game.send("duel view 0"), 1)
        game.duel_order("duel war 0 1", 11, False)
        print("The SDK restored the original offer and later lifted its treaty lock.", flush=True)

    subprocess.check_call([sys.executable, "-B", Path(__file__).with_name("local_launcher.py"),
                           "--stage", folder, "--dedicated", Path(__file__).stem])
    run, = folder.glob("live-games-*")
    report = json.loads((run / "results.json").read_bytes())
    with Peer(stage.parent, DLL, folder / "replay", folder / seed, env, "duel") as game:
        for entry in report["decisions"]:
            game.duel_order(entry["receipts"][0]["command"], 0, False)
        for i in (0, 1):
            assert game.send(f"duel view {i}") == report["views"][i]


if __name__ == "__main__":
    if os.getenv("CHM_TEST_LOCAL_PORT_0"):
        play(arguments(__doc__), negotiate, TradePlayer, assigned=True)
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--stage", type=Path, required=True)
        stage = parser.parse_args().stage.resolve()
        with TemporaryDirectory(prefix="peace-", dir=stage.parent) as tmp:
            test(stage, Path(tmp))
