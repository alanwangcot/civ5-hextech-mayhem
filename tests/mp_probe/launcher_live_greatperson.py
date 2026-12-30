# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Finish Liberty, choose a Great Person in the BNW popup and recover a lost receipt."""
from functools import partial
import json
from pathlib import Path
import sys
import tempfile

from join_ui import great_person_input
from launcher_live import Network, play, shared_opening
from launcher_live_opening import collect
from launcher_live_turns import Player
from online import arguments
from peer import Peer
from research_live import seed
from run import DLL


class Fixture(Peer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
do
local prior = DuelRequest
function DuelRequest(text, state)
    local seat = text:match("^duel view next policy ([0-7])$")
    if not seat then return prior(text, state) end
    local p = Players[tonumber(seat)]
    p:SetJONSCulture(p:GetNextPolicyCost())
    return tostring(p:GetNumFreeGreatPeople())
end
end
""")
        super()._launch(args, settings)


def prepare(stage):
    folder = Path(tempfile.mkdtemp(prefix="greatperson-", dir=stage.parent))
    env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    with Fixture(stage.parent, DLL, folder / "seed", seed(stage, folder), env, "duel") as server:
        for i in (0, 1):
            # Leave only Meritocracy to choose in the actual policy popup.
            for action in ("branch 1", "policy 2", "policy 3", "policy 1", "policy 4"):
                assert server.send(f"duel view next policy {i}") == 0
                server.duel_order(f"duel policy {i} {action}", 0, False)
            assert server.send(f"duel view next policy {i}") == 0
            assert not server.send(f"duel greatperson {i} 4 1")
        server.duel_order("duel prepare", 0, False)
        (folder / "baseline.json").write_text(json.dumps(server.send("state")))
        server.send("save")
        server.duel_order("duel policy 0 policy 5", 0, False)
        assert server.send("duel view 0")["freePeople"] == 1
        for item, count in ((4, 2), (82, 1), (128, 1), (91, 1)):
            # Wrong count, Scout, Prophet without pantheon, and another civ's Khan.
            assert not server.send(f"duel greatperson 0 {item} {count}")
        server.duel_order("duel greatperson 0 4 1", 0, False)
        assert not server.send("duel greatperson 0 4 1")
    return folder


class PersonClient(Peer):
    def _launch(self, args, settings):
        great_person_input(Path(args[args.index("--game-dir") + 1]), self.run)
        ui = (self.run / "ChooseFreeItem.lua").read_text(encoding="utf-8-sig")
        callback = ui[ui.index("PopulateItems ="):ui.index("function OnClose()")]
        ui = (self.run / "ChooseMayaBonus.lua").read_text(encoding="utf-8-sig")
        maya = ui[ui.index("PopulateItems ="):ui.index("function OnPopup(")]
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
do
local function noop() end
local Network = {SendGreatPersonChoice=function() error("Unexpected P2P award") end}
local choices, buttons, confirm
local UI = {GetUnitPortraitIcon=function(id) choices[#choices+1] = id end}
local IconHookup, print, OnClose = noop, noop, noop
local Locale, Mouse = {ConvertTextKey=noop}, {eLClick=1}
local UIManager, PopupPriority = {QueuePopup=noop}, {}
local box = {LocalizeAndSetText=noop, SetHide=noop, CalculateSize=noop, ReprocessAnchoring=noop,
             DestroyAllChildren=noop, CalculateInternalSize=noop}
local Controls = {TitleLabel=box, DescriptionLabel=box, ItemStack=box, ItemScrollPanel=box,
    ConfirmButton={SetDisabled=noop, RegisterCallback=function(_, _, fn) confirm = fn end}}
local ContextPtr = {SetHide=noop, BuildInstanceForControl=function(_, _, t)
    t.Name, t.Help, t.SelectionAnim = box, box, box
    t.Button = {SetToolTipString=noop, SetDisabled=noop,
        RegisterCallback=function(_, _, fn) buttons[choices[#choices]] = fn end}
end}
local function showOrdinary(seat)
    local PopulateItems, CommitItems, SelectedItems, DisplayPopup, g_NumberOfFreeItems
""" + callback + """
    DisplayPopup(seat, "GreatPeople", 1)
end
local function showMaya(seat)
    local PopulateItems, CommitItems, SelectedItems, DisplayPopup, g_NumberOfFreeItems
""" + maya + """
    DisplayPopup(seat, "GreatPeople", 1)
end
local prior = DuelRequest
function DuelRequest(text, state)
    local maya = text == "duel view maya" or text:match("^duel view maya %d+$") ~= nil
    local item = tonumber(text:match(maya and "^duel view maya (%d+)$" or "^duel view person (%d+)$"))
    if not maya and not item and text ~= "duel view people" then return prior(text, state) end
    local seat = Game.GetActivePlayer()
    choices, buttons = {}, {}
    if maya then showMaya(seat) else showOrdinary(seat) end
    if not item then
        local available = {}
        for _, id in ipairs(choices) do
            if buttons[id] then available[#available+1] = id end
        end
        local left = maya and Players[seat]:GetNumMayaBoosts() or Players[seat]:GetNumFreeGreatPeople()
        return string.format('{"remaining":%d,"choices":[%s],"scientist":%d}',
            left, table.concat(available, ","), GameInfoTypes.UNIT_SCIENTIST)
    end
    assert(not Game.ChmProbeGreatPersonOrder(1-seat, item, 1, maya))
    if buttons[item] then buttons[item]() confirm() end
    return "[" .. table.concat({Game.ChmProbeOrder(seat)}, ",") .. "]"
end
end
""")
        super()._launch(args, settings)


class Liberator(PersonClient, Player):
    """Exercise both the Social Policy and Choose Free Item popups."""


def award(saved, games, receipt, report, outage):
    for i, game in enumerate(games):
        assert 5 in game.send(f"duel view civic {i}")["options"]
        assert not game.send("duel view person 4")
        assert game.send("duel view choose policy 5") == [0, i, -14, 1, 5, 0, 0, 0]
        assert collect(receipt, report) == f"duel policy {i} policy 5"
        assert game.send(f"duel view {i}")["freePeople"] == 1
        assert not game.send(f"duel view can end {i}")

    for i, game in enumerate(games):
        data = game.send("duel view people")
        assert data["remaining"] == 1 and data["scientist"] in data["choices"]
        assert not {82, 91, 128}.intersection(data["choices"])
        item = data["scientist"]
        before = game.send(f"duel view {i}")
        click = game.send(f"duel view person {item}")
        assert click == [0, i, -47, item, 1, 0, 0, 0], click
        assert collect(receipt, report) == f"duel greatperson {i} {item} 1"
        after = game.send(f"duel view {i}")
        assert "freePeople" not in after and not game.send(f"duel view person {item}")
        added, = [u for u in after["player"]["units"] if u not in before["player"]["units"]]
        assert added["type"] == "UNIT_SCIENTIST" and added["owner"] == i
        print("Seat", i, "received Scientist", added["id"], "once", flush=True)
        assert game.send(f"duel view action {added['id']} 4")["order"]
        assert collect(receipt, report).startswith(f"duel skip {i} {added['id']} ")
        assert game.send(f"duel view can end {i}"), game.send("duel view needs")

    if outage == "greatperson":
        assert all(len(events) == 1 and events[0]["joined"] == 3 for events in report["recoveries"])
    for i, game in enumerate(games):
        assert game.send("duel view endnow") == [1, 0, i, 13], game.send("duel view needs")
        assert collect(receipt, report) == f"duel complete {i}"
    shared_opening(1, receipt, report)
    for i, game in enumerate(games):
        saved.append(game.send(f"duel view {i}"))


def rejoin(args, seat, expected):
    stage = args.stage.resolve()
    folder = Path(tempfile.mkdtemp(prefix="people-return-", dir=stage))
    with Network(args, stage, folder, seat, True) as link:
        info = link.event()
        with PersonClient(stage.parent, DLL, folder / str(seat), folder / "Match.Civ5Save",
                          dict(CHM_TEST_LIVE_FRAMES="1"), "duel") as game:
            link.bind(game)
            assert game.send(f"duel view {seat}") == expected
            assert link.event()["joined"] == info["next"] - 1
            verified = link.event()
            assert verified["verified"] == 1 and not verified["correction"], verified
            assert not game.send("duel view person 4")
            print("Returning seat", seat, "retained the award without another choice", flush=True)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        args = arguments(__doc__)
        saved = []
        play(args, partial(award, saved), Liberator, assigned=True)
        for i, expected in enumerate(saved):
            rejoin(args, i, expected)
