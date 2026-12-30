# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Confirm a real Quick Duel disband in and outside owned borders. Set CHM_TEST_OUTAGE=disband."""
import os
from pathlib import Path

from draft_live import DraftClient
from launcher_live import play
from launcher_live_opening import collect
from online import arguments


class Player(DraftClient):
    def _launch(self, args, settings):
        assets = Path(args[args.index("--game-dir") + 1]) / "Assets"
        panel = assets / "DLC/Expansion2/UI/InGame/WorldView/UnitPanel.lua"
        popup = assets / "UI/InGame/PopupsGeneric/ConfirmCommandPopup.lua"
        if self.run.name == "1" and os.getenv("CHM_TEST_EUI"):
            eui = Path(os.environ["CHM_TEST_EUI"])
            panel = eui / "UnitPanel/UnitPanel.lua"
            popup = eui / "InGame/PopupsGeneric/ConfirmCommandPopup.lua"
        source = panel.read_text(encoding="utf-8-sig")
        start = source.index("function OnUnitActionClicked(")
        callback = source[start:source.index("\nend", start) + 4]
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write("""
do
local previous, buttons, PopupLayouts, PopupInputHandlers = DuelRequest, {}, {}, {}
local function L(key) return key end
local Locale = {ConvertTextKey=L}
local Controls = {CloseButton={SetHide=function() end}}
local UI = {GetHeadSelectedUnit=function() return nil end}
local function SetTopIcon() end
local function SetPopupText() end
local function AddButton(key, callback) buttons[key] = callback or false end
""" + popup.read_text(encoding="utf-8-sig") + """
function DuelRequest(text, state)
    local mode, id, other = text:match("^duel view disband (%a+) (%d+) (%d+)$")
    if not mode then return previous(text, state) end
    local owner = Game.GetActivePlayer()
    local g_activePlayer, bOkayToProcess = Players[owner], true
    local unit = assert(g_activePlayer:GetUnitByID(tonumber(id)))
    assert(unit:CanScrap() and ProbeSelect(tonumber(id)))
    local """ + callback + """
    for index, action in pairs(GameInfoActions) do
        if action.Type == "COMMAND_DELETE" then
            local plot = unit:GetPlot()
            local refund = plot:GetOwner() == owner and unit:GetScrapGold() or 0
            OnUnitActionClicked(index)
            assert(not Game.ChmProbeOrder(owner))
            -- The SDK host has no renderer. Run the original popup layout and button.
            PopupLayouts[ButtonPopupTypes.BUTTONPOPUP_CONFIRMCOMMAND]({Data1=index, Option1=false})
            if mode == "switch" then assert(ProbeSelect(tonumber(other))) end
            if mode == "cancel" then assert(buttons.TXT_KEY_POPUP_NO == false)
            else buttons.TXT_KEY_POPUP_YES() end
            return string.format('{"type":%d,"tile":%d,"refund":%d,"sent":%d,"order":[%s]}',
                unit:GetUnitType(), plot:GetPlotIndex(), refund, ProbeNativeSends(),
                table.concat({Game.ChmProbeOrder(owner)}, ","))
        end
    end
    error("Delete command missing")
end
end
""")
        super()._launch(args, settings)


def exercise(games, receipt, report, outage):
    for i, game in enumerate(games):
        def view():
            return game.send(f"duel view {i}")

        units = view()["player"]["units"]
        warrior = next(u["id"] for u in units if u["type"] == "UNIT_WARRIOR")
        settler = next(u for u in units if u["type"] == "UNIT_SETTLER")
        assert game.send(f"duel view hand pick {2-i}")["pending"]
        assert collect(receipt, report) == f"duel draft {i} pick 1 {2-i} 3"
        before = view()
        for mode in ("cancel", "switch"):
            click = game.send(f"duel view disband {mode} {warrior} {settler['id']}")
            assert not click["sent"] and not click["order"] and view() == before, click

        if i == 0:
            assert game.send(f"duel view action {settler['id']} 21")["order"]
            assert collect(receipt, report) == "duel found 0 {id} {x} {y}".format(**settler)
        before = view()
        click = game.send(f"duel view disband yes {warrior} 0")
        kind, tile, refund = click["type"], click["tile"], click["refund"]
        assert (refund > 0 if not i else refund == 0), click
        assert not click["sent"] and click["order"] == [0, i, -73, warrior, kind, tile, refund, 0], click
        assert collect(receipt, report) == f"duel disband {i} {warrior} {kind} {tile} {refund}"
        if not i and outage == "disband":
            assert all(len(events) == 1 and events[0]["joined"] == len(report["decisions"])
                       for events in report["recoveries"])
        after = view()
        assert after["gold100"] == before["gold100"] + 100 * refund
        assert {u["id"] for u in after["player"]["units"]} == {
            u["id"] for u in before["player"]["units"] if u["id"] != warrior}
        print("Disband", i, "treasury", before["gold100"], after["gold100"], flush=True)


if __name__ == "__main__":
    play(arguments(__doc__), exercise, Player, assigned=True)
