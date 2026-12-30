# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Name cities, units and the World Congress from both skins' dialogs. Set CHM_TEST_OUTAGE=rename to lose the first name."""
import json
import os
from pathlib import Path
import sys
import tempfile

from join_ui import league_input, name_popups
from launcher_live import play, shared_opening
from launcher_live_opening import collect
from launcher_live_turns import Player
from online import arguments
from run import DLL

KINDS = ("city", "unit", "congress")


class Names(Player):
    def _launch(self, args, settings):
        settings.pop("CHM_PROBE_STEP_FAULT", None)
        if self.run.name == "1" and os.environ.get("CHM_TEST_EUI"):
            self.eui = Path(os.environ["CHM_TEST_EUI"])
        game = Path(args[args.index("--game-dir") + 1])
        popups = self.run / "popups"
        popups.mkdir()
        name_popups(game, self.eui, popups)
        league_input(game, popups)
        congress = (popups / "LeagueOverview.lua").read_bytes()
        start = congress.index(b"function OnChangeNameOK()")
        congress = congress[start:congress.index(b"\nend", start) + 5]
        with (self.run / "peer.lua").open("ab") as script:
            script.write(b"""
do
    local old = DuelRequest
    local typed, accept, selected, refused
    GameEvents.ChmProbeOrderNotice.Add(function(reason) refused = reason end)
    local Network = setmetatable({}, {__index=function() return function() error("Native name escaped") end end})
    local nothing = function() end
    local anything = setmetatable({}, {__index=function() return nothing end})
    local box = setmetatable({GetText=function() return typed end}, {__index=function() return nothing end})
    local button = {RegisterCallback=function(_, _, callback) accept = callback end}
    local Controls = setmetatable({EditCityName=box, EditUnitName=box, EditBox=box, NewName=box, AcceptButton=button},
        {__index=function() return anything end})
    local ContextPtr, UIManager, Mouse = anything, anything, {}
    local Events = setmetatable({}, {__index=function() return {Add=nothing} end})
    local ButtonPopupTypes, PopupInputHandlers, PopupLayouts = {BUTTONPOPUP_RENAME_CITY=1, BUTTONPOPUP_RENAME_UNIT=2}, {}, {}
    local KeyEvents, Keys = {}, {}
    local L = function(k) return k end
    local Locale = {IsNilOrEmpty=function(text) return not text or text == "" end}
    local SetTopImage, SetBottomImage, SetPopupTitle, HideWindow = nothing, nothing, nothing, nothing
    local function AddButton(key, callback) if key == "TXT_KEY_ACCEPT_BUTTON" then accept = callback end end
    local UI = {GetHeadSelectedCity=function() return selected end, GetHeadSelectedUnit=function() return selected end}
    local m_iCurrentLeague
    local buttons = {}
""")
            for i, name in enumerate(("SetCityName.lua", "SetUnitName.lua")):
                script.write(b"do\n" + (popups / name).read_bytes().removeprefix(b"\xef\xbb\xbf") + b"\nend\n")
                script.write(b"buttons[%d] = accept\n" % i)
            script.write(congress)
            script.write(b"""
    function DuelRequest(text, state)
        if text == "duel view names setup" then
            local team = Teams[Players[0]:GetTeam()]
            team:Meet(Players[1]:GetTeam(), true)
            team:SetHasTech(GameInfoTypes.TECH_PRINTING_PRESS, true, 0, false)
            local rows = {}
            for seat = 0, 1 do
                local home = Players[seat]:GetCapitalCity()
                local unit = Players[seat]:InitUnit(GameInfoTypes.UNIT_WORKER, home:GetX(), home:GetY())
                rows[#rows+1] = string.format('{"city":%d,"unit":%d}', home:GetID(), unit:GetID())
            end
            return "[" .. table.concat(rows, ",") .. "]"
        end
        local owner = text:match("^duel view names ([01])$")
        if owner then
            local player, league = Players[tonumber(owner)], Game.GetActiveLeague()
            local units = {}
            for unit in player:Units() do units[#units+1] = string.format('"%d":%q', unit:GetID(), unit:GetNameNoDesc()) end
            return string.format('{"city":%q,"units":{%s},"league":%d,"congress":%q,"host":%s}',
                player:GetCapitalCity():GetNameKey(), table.concat(units, ","), league and league:GetID() or -1,
                league and league:GetName() or "", tostring(league ~= nil and league:CanChangeCustomName(tonumber(owner))))
        end
        local kind, id, hex = text:match("^duel view name ([012]) (%d+) (%x*)$")
        if not kind then return old(text, state) end
        kind, id = tonumber(kind), tonumber(id)
        refused = nil
        typed = hex:gsub("%x%x", function(byte) return string.char(tonumber(byte, 16)) end)
        if kind == 2 then
            m_iCurrentLeague = id
            OnChangeNameOK()
        else
            local player = Players[Game.GetActivePlayer()]
            selected = kind == 0 and player:GetCityByID(id) or kind == 1 and player:GetUnitByID(id)
            if PopupLayouts[kind+1] then PopupLayouts[kind+1]({}); accept() else buttons[kind]() end
        end
        assert(ProbeNativeSends() == 0)
        local held = "[" .. table.concat({Game.ChmProbeOrder(Game.GetActivePlayer())}, ",") .. "]"
        return held == "[]" and refused and '"' .. refused .. '"' or held
    end
end
""")
        super()._launch(args, settings)


def prepare(stage):
    folder = Path(tempfile.mkdtemp(prefix="names-", dir=stage.parent))
    with Names(stage.parent, DLL, folder / "seed", stage / "seed/saves/Probe.Civ5Save",
               dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server"), "duel") as game:
        for i in (0, 1):
            hand = game.send(f"duel view {i}")["player"]["draft"]
            game.duel_order(f"duel draft {i} pick {hand['round']} {2-i} {hand['revision']}", 0, False)
        game.duel_order("duel prepare", 0, False)
        plan = game.send("duel view names setup")
        (folder / "names.json").write_text(json.dumps(plan))
        (folder / "baseline.json").write_text(json.dumps(game.send("state")))
        game.send("save")

        city, unit = plan[0]["city"], plan[0]["unit"]
        own = game.send("duel view names 0")["city"]
        thief = 1 if plan[1]["unit"] != unit else 2  # Two players' units can share a number.
        for owner, kind, item, name in ((thief, "unit", unit, b"Thief"), (0, "city", 999999, b"Nowhere"),
                                        (0, "city", city, b""), (0, "city", city, b"   "), (0, "city", city, b"A" * 16),
                                        (0, "city", city, b"[ICON_GOLD]"), (0, "city", city, b"100%"), (0, "unit", unit, b"{1_X}"),
                                        (0, "city", city, b"Two\nlines"), (0, "city", city, b"\xe4\xb8"), (0, "city", city, b"\xff\xfe"),
                                        (0, "city", city, b"\xc0\xaf"), (0, "city", city, own.encode()),  # Its name already
                                        (0, "congress", 0, b"Too early")):
            assert game.send(f"duel rename {owner} {kind} {item} {name.hex() or '-'}") is False, (owner, kind, item, name)
        assert game.send("duel view names 0")["city"] == own
        game.duel_order(f"duel rename 0 city {city} {'长安'.encode().hex()}", 0, False)
        assert game.send("duel view names 0")["city"] == "长安"
    return folder


def names(games, receipt, report, outage, plan):
    def facts(i):
        a, b = [game.send(f"duel view names {i}") for game in games]
        assert a == b, (i, a, b)
        return a

    def name(turn, i, kind, item, typed, kept=None):
        kept = typed if kept is None else kept
        data = kept.encode()
        held = games[i].send(f"duel view name {kind} {item} {typed.encode().hex()}")
        assert held == [turn, i, -95, kind, item, len(data), 0, 0], (typed, held)
        assert collect(receipt, report) == f"duel rename {i} {KINDS[kind]} {item} {data.hex() or '-'}"
        return facts(i)

    def refused(i, kind, item, typed, why="name"):
        assert games[i].send(f"duel view name {kind} {item} {typed.encode().hex()}") == why, typed

    for i, row in enumerate(plan):
        city, unit = row["city"], row["unit"]
        first = len(report["decisions"]) + 1
        # Fifteen three-byte characters are the longest a city can have.
        long = "一二三四五六七八九十甲乙丙丁戊"
        assert name(0, i, 0, city, long)["city"] == long
        if outage == "rename" and i == 0:
            assert all(len(rows) == 1 and rows[0]["joined"] == first for rows in report["recoveries"]), report["recoveries"]
        assert name(0, i, 0, city, "New Carthage")["city"] == "New Carthage"
        refused(i, 0, city, "New Carthage", [])  # Nothing to change
        # A longer name loses whole characters, never part of one.
        assert name(0, i, 1, unit, long + "己庚", long)["units"][str(unit)] == long
        # A Chinese keyboard types a wide space.
        assert name(0, i, 1, unit, "É\u3000mile")["units"][str(unit)] == "É\u3000mile"
        if games[i].eui is None:
            refused(i, 1, unit, "100% <best>")
        else:
            # EUI drops these characters itself.
            assert name(0, i, 1, unit, "[Bob]%", "Bob")["units"][str(unit)] == "Bob"
        assert name(0, i, 1, unit, "")["units"][str(unit)] == ""

    for i, game in enumerate(games):
        science = game.send("duel view research")
        if science:
            assert game.send(f"duel view science popup {min(science)}")
            assert collect(receipt, report) == f"duel research {i} {min(science)}"
        needs = game.send("duel view needs")
        for uid in needs["ready"]:
            assert game.send(f"duel view action {uid} 4")["order"]
            assert collect(receipt, report).startswith(f"duel skip {i} {uid} ")
    for i, game in enumerate(games):
        if game.send("duel view endnow") != [1, 0, i, 13]:
            raise AssertionError(game.send("duel view needs"))
        assert collect(receipt, report) == f"duel complete {i}"
    shared_opening(1, receipt, report)

    views = [facts(i) for i in (0, 1)]
    host = next(i for i in (0, 1) if views[i]["host"])
    title = "天下大会 " + "盟" * 30  # 103 bytes
    assert name(1, host, 2, views[host]["league"], title)["congress"] == title
    refused(1 - host, 2, views[host]["league"], "Not the host")
    assert not outage or all(len(rows) == 1 for rows in report["recoveries"])
    print("Named cities, units and the Congress from both seats", flush=True)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        args = arguments(__doc__)
        plan = json.loads((args.stage.resolve() / "names.json").read_text())
        play(args, lambda *rest: names(*rest, plan), Names, assigned=True)
