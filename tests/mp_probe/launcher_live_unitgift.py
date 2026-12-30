# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Send two military unit gifts to one minor, then confirm their arrivals."""
import json
import os
from pathlib import Path
import sys
import tempfile

from join_ui import gift_popup
from launcher_live import Network, play, shared_opening
from launcher_live_opening import collect
from launcher_live_tribute import Tribute
from launcher_live_turns import Player
from online import arguments
from run import DLL


def selection(game, eui):
    ui = eui if eui else game / "Assets/DLC/Expansion2/UI"
    script = (ui / "InGame/InGame.lua").read_bytes()
    if eui:
        start = script.index(b"function()", script.index(b"AssignInterfaceMode( InterfaceModeTypes.INTERFACEMODE_GIFT_UNIT,"))
        return "local GiftUnit = " + script[start:script.index(b"\n\tend,", start)+5].decode("ascii")
    start = script.index(b"function GiftUnit(")
    return "local " + script[start:script.index(b"\nend", start)+4].decode("ascii")


class Donor(Tribute, Player):
    def _launch(self, args, settings):
        game = Path(args[args.index("--game-dir")+1])
        eui = Path(os.environ["CHM_TEST_EUI"]) if self.run.name == "1" and os.getenv("CHM_TEST_EUI") else None
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
do
    local receiver, selected, confirm
    local function GetMouseOverHex() return selected:GetX(), selected:GetY() end
    local function SetInterfaceMode() end
    local GetPlot = Map.GetPlot
    local UI = {GetMouseOverHex=GetMouseOverHex, GetInterfaceModeValue=function() return receiver end,
                SetInterfaceMode=SetInterfaceMode}
    local Network = {SendGiftUnit=function() error("Native gift bypass") end}
    local PopupLayouts, Events = {}, {}
    local function SetPopupText() end
    local function AddButton(_, fn) if fn then confirm = fn end end
    local function print() end
    local Locale = {ConvertTextKey=function(key) return key end}
""" + gift_popup(game).decode("utf-8-sig") + "\n" + selection(game, eui) + """
    function Events.SerialEventGameMessagePopup(info)
        assert(info.Data1 == Game.GetActivePlayer() and info.Data2 == receiver and info.Data3 == selected:GetID())
        PopupLayouts[info.Type](info)
    end
    local old = DuelRequest
    function DuelRequest(text, state)
        local owner, target, name = text:match("^duel view parcel ([01]) (%d+) (%a+)$")
        if owner then
            owner, target = tonumber(owner), tonumber(target)
            local sender, minor = Players[owner], Players[target]
            local capital = sender:GetCapitalCity()
            local unit
            if name == "existing" then
                for u in sender:Units() do
                    if u:GetUnitType() == GameInfoTypes.UNIT_WARRIOR then unit = u; break end
                end
            else
                unit = sender:InitUnit(GameInfoTypes["UNIT_"..name], capital:GetX(), capital:GetY())
            end
            return string.format("[%d,%d,%d,%d,%d]", unit:GetID(), unit:GetUnitType(), unit:GetPlot():GetPlotIndex(),
                GameDefines.MINOR_UNIT_GIFT_TRAVEL_TURNS, minor:GetFriendshipFromUnitGift(owner, false, true))
        end
        local minor, uid = text:match("^duel view sendunit (%d+) (%d+)$")
        if uid then
            receiver, confirm = tonumber(minor), nil
            selected = Players[Game.GetActivePlayer()]:GetUnitByID(tonumber(uid))
            GiftUnit()
            assert(confirm)()
            return "[" .. table.concat({Game.ChmProbeOrder(Game.GetActivePlayer())}, ",") .. "]"
        end
        return old(text, state)
    end
end
""")
        super()._launch(args, settings)


def prepare(stage):
    folder = Path(tempfile.mkdtemp(prefix="unitgift-", dir=stage.parent))
    with Donor(stage.parent, DLL, folder / "seed", stage / "seed/saves/Probe.Civ5Save",
               dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server"), "duel") as game:
        for i in (0, 1):
            hand = game.send(f"duel view {i}")["player"]["draft"]
            game.duel_order(f"duel draft {i} pick {hand['round']} {2-i} {hand['revision']}", 0, False)
        game.duel_order("duel prepare", 0, False)
        minor, team, _ = game.send("duel view settle")
        first = game.send(f"duel view parcel 0 {minor} existing")[:3]

        def command(uid, kind, plot, owner=0):
            return f"duel unitgift {owner} {minor} {uid} {kind} {plot}"

        assert not game.send(command(*first))
        assert game.send(f"duel view minor {minor} meet")
        uid, kind, plot = first
        assert not game.send(command(uid, kind, plot+1))
        assert not game.send(command(uid, kind+1, plot))
        assert not game.send(f"duel unitgift 0 1 {uid} {kind} {plot}")
        (folder / "baseline.json").write_text(json.dumps(game.send("state")))
        game.send("save")
        scout = game.send(f"duel view parcel 0 {minor} SCOUT")[:3]
        assert not game.send(command(*scout))
        spare = game.send(f"duel view parcel 0 {minor} WARRIOR")[:3]
        game.duel_order(command(*first), 0, False)
        settled = game.send("duel view 0")
        assert not game.send(command(*first)) and not game.send(command(*spare))
        assert game.send("duel view 0") == settled
        game.duel_order(f"duel war 1 {team}", 0, False)
        second = game.send(f"duel view parcel 1 {minor} existing")[:3]
        assert not game.send(command(*second, owner=1))
    return folder


def exercise(games, receipt, report, outage):
    gifts = []
    for i, game in enumerate(games):
        minor, _, influence = game.send(f"duel view {i}")["cityStates"][0][:3]
        uid, kind, plot, travel, gain = game.send(f"duel view parcel {i} {minor} existing")
        order = game.send(f"duel view sendunit {minor} {uid}")
        assert order == [0, i, -67, minor, uid, kind, plot, 0], order
        assert collect(receipt, report) == f"duel unitgift {i} {minor} {uid} {kind} {plot}"
        settled = game.send(f"duel view {i}")
        assert not any(u["id"] == uid for u in settled["player"]["units"])
        assert settled["cityStates"][0][5:8] == [kind, travel, 0], settled["cityStates"]
        gifts.append((kind, influence, gain))
    if outage == "unitgift":
        assert all(len(rows) == 1 and rows[0]["joined"] == 1 for rows in report["recoveries"])
    for turn in range(travel):
        for i, game in enumerate(games):
            for uid in game.send("duel view needs")["ready"]:
                assert game.send(f"duel view action {uid} 4")["order"]
                assert collect(receipt, report).startswith(f"duel skip {i} {uid} ")
        for i, game in enumerate(games):
            assert game.send("duel view endnow") == [turn+1, turn, i, 13], game.send("duel view needs")
            assert collect(receipt, report) == f"duel complete {i}"
        shared_opening(turn + 1, receipt, report)
        for i, game in enumerate(games):
            kind, influence, gain = gifts[i]
            row = game.send(f"duel view {i}")["cityStates"][0]
            if turn + 1 == travel:
                assert row[5:8] == [-1, -1, 1] and row[2] == influence+gain*100, (row, gain)
            else:
                assert row[5:8] == [kind, travel-turn-1, 0], row
            print("Seat", i, "turn", turn+1, "city-state", row)


def test(args):
    stage = args.stage.resolve()
    runs = set(stage.glob("live-games-*"))
    play(args, exercise, Donor, assigned=True)
    run, = set(stage.glob("live-games-*")) - runs
    report = json.loads((run / "results.json").read_bytes())
    for i in (0, 1):
        with tempfile.TemporaryDirectory(dir=stage) as tmp, Network(args, stage, Path(tmp), i, True) as link:
            assert link.event()["next"] == len(report["decisions"])+1
            with Donor(stage.parent, DLL, Path(tmp) / str(i), Path(tmp) / "Match.Civ5Save",
                       dict(CHM_TEST_LIVE_FRAMES="1"), "duel") as game:
                link.bind(game)
                view = game.send(f"duel view {i}")
                assert link.event()["joined"] == len(report["decisions"]) and view == report["views"][i]
                print("Rejoined", i, view["cityStates"])


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        test(arguments(__doc__))
