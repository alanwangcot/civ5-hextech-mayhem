# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Annex, raze, staff and automate cities and stop a city-state's gift units. Set CHM_TEST_OUTAGE=citytask to lose the first order."""
import json
import os
from pathlib import Path
import sys
import tempfile

from join_ui import city_tasks, minor_popup, queue_controls
from launcher_live import play, shared_opening
from launcher_live_opening import collect
from launcher_live_turns import Player
from online import arguments
from run import DLL


class CityScreen(Player):
    def _launch(self, args, settings):
        settings.pop("CHM_PROBE_STEP_FAULT", None)
        if self.run.name == "1" and os.environ.get("CHM_TEST_EUI"):
            self.eui = Path(os.environ["CHM_TEST_EUI"])
        game = Path(args[args.index("--game-dir") + 1])
        eui = self.eui
        popups = self.run / "popups"
        popups.mkdir()
        city_tasks(game, eui, popups)
        view, minor = queue_controls(game, eui), minor_popup(game, None)

        def function(script, name):
            start = script.index(b"function " + name)
            return script[start:script.index(b"\nend", start) + 5]

        with (self.run / "peer.lua").open("ab") as script:
            script.write(b"""
do
    local old = DuelRequest
    local T = GameInfoTypes
    local PopupLayouts, PopupInputHandlers, ButtonPopupTypes = {}, {}, {BUTTONPOPUP_ANNEX_CITY=1, BUTTONPOPUP_CONFIRM_CITY_TASK=2}
    local L = function(k) return k end
    local Locale = {ConvertTextKey=L}
    local handlers, popupText, strToolTip, buttonText = {}
    local Network = setmetatable({}, {__index=function() return function() error("Native city order escaped") end end})
    local function SetPopupText() end
    local SetTopImage, SetTopIcon, SetPopupTitle, HideWindow = SetPopupText, SetPopupText, SetPopupText, SetPopupText
    local function AddButton(k, cb) handlers[k] = cb end
    local anything = setmetatable({}, {__index=function() return function() end end})
    local Controls = setmetatable({}, {__index=function() return anything end})
    local Events = setmetatable({}, {__index=function() return {Add=SetPopupText} end})
    local selected
    local UI = {GetHeadSelectedCity=function() return selected end}
    local function GetSelectedModifiableCity() return selected end
    local g_iMinorCivID
    local bAlt, bShift, bCtrl
""")
            for name in ("AnnexCityPopup.lua", "ConfirmCityTaskPopup.lua"):
                script.write(b"do\n" + (popups / name).read_bytes().removeprefix(b"\xef\xbb\xbf") + b"\nend\n")
            script.write(b"local OnSlackersSelected, OnUnrazeButton, OnStopStartSpawning\n")
            script.write(function(view, b"OnSlackersSelected("))
            if not eui:
                script.write(function(view, b"OnUnrazeButton("))
            script.write(function(minor, b"OnStopStartSpawning("))
            script.write(b"""
    local function towns(count)
        local rows = {}
        for i = 0, Map.GetNumPlots()-1 do
            local plot = Map.GetPlotByIndex(i)
            local clear = plot:GetOwner() == -1 and not plot:IsWater() and not plot:IsMountain() and not plot:IsGoody()
                and plot:GetNumUnits() == 0 and plot:GetResourceType() == -1
            for owner = 0, GameDefines.MAX_CIV_PLAYERS-1 do
                for city in Players[owner]:Cities() do
                    clear = clear and Map.PlotDistance(plot:GetX(), plot:GetY(), city:GetX(), city:GetY()) >= 4
                end
            end
            for _, other in ipairs(rows) do
                clear = clear and Map.PlotDistance(plot:GetX(), plot:GetY(), other:GetX(), other:GetY()) >= 4
            end
            if clear then rows[#rows+1] = plot end
            if #rows == count then return rows end
        end
        error("Not enough open land")
    end
    function DuelRequest(text, state)
        -- The order has settled the question what to build here. Taking it back asks nothing again.
        local owner, id = text:match("^duel view cityscreen unasked ([01]) (%d+)$")
        if owner then
            local city = Players[tonumber(owner)]:GetCityByID(tonumber(id))
            city:PopOrder(0, 0, 0)
            assert(city:GetOrderQueueLength() == 0, "The queue is not empty")
            assert(not Game.ChmProbeProductionPending(city), "The answered question is still open")
            return "true"
        end
        if text == "duel view cityscreen asked" then
            local rows = {}
            for city in Players[Game.GetActivePlayer()]:Cities() do
                if Game.ChmProbeProductionPending(city) then rows[#rows+1] = city:GetID() end
            end
            return "[" .. table.concat(rows, ",") .. "]"
        end
        if text == "duel view cityscreen setup" then
            assert(TaskTypes.TASK_ANNEX_PUPPET and TaskTypes.TASK_UNRAZE and TaskTypes.TASK_REMOVE_SLACKER)
            local plots, rows = towns(4), {}
            local friend
            for i = GameDefines.MAX_MAJOR_CIVS, GameDefines.MAX_CIV_PLAYERS-1 do
                if Players[i]:IsAlive() and Players[i]:GetMinorCivTrait() == MinorCivTraitTypes.MINOR_CIV_TRAIT_MILITARISTIC then
                    friend = friend or i
                end
            end
            assert(friend, "Stage the match with --city-states MINOR_CIV_BUDAPEST")
            for seat = 0, 1 do
                local home = Players[seat]:GetCapitalCity()
                home:SetPopulation(4, true)
                while home:GetOrderQueueLength() > 0 do home:PopOrder(0, 0, 0) end
                local ids = {}
                for n = 1, 2 do
                    local plot = plots[2*seat+n]
                    local town = Players[1-seat]:InitCity(plot:GetX(), plot:GetY())
                    town:SetPopulation(4, true)
                    Players[seat]:AcquireCity(town, true, false)
                    town = plot:GetPlotCity()
                    assert(town:GetOwner() == seat and Game.ChmProbeCapturePending(town))
                    ids[n] = town:GetID()
                end
                Teams[Players[seat]:GetTeam()]:Meet(Players[friend]:GetTeam(), true)
                Players[friend]:ChangeMinorCivFriendshipWithMajor(seat, 50)
                rows[seat+1] = string.format('{"home":%d,"puppet":%d,"ruin":%d}', home:GetID(), ids[1], ids[2])
            end
            return string.format('{"monument":%d,"minor":%d,"annex":%d,"raze":%d,"keep":%d,"idle":%d,"auto":%d,"units":[%s]}', GameInfoTypes.BUILDING_MONUMENT, friend,
                TaskTypes.TASK_ANNEX_PUPPET, TaskTypes.TASK_RAZE, TaskTypes.TASK_UNRAZE, TaskTypes.TASK_REMOVE_SLACKER,
                TaskTypes.TASK_SET_AUTOMATED_PRODUCTION, table.concat(rows, ","))
        end
        local owner, id = text:match("^duel view town ([01]) (%d+)$")
        if owner then
            local city = Players[tonumber(owner)]:GetCityByID(tonumber(id))
            local worked = {}
            for i = 1, city:GetNumCityPlots()-1 do
                local plot = city:GetCityIndexPlot(i)
                if plot and city:IsWorkingPlot(plot) then worked[#worked+1] = i end
            end
            return string.format('{"puppet":%s,"razing":%d,"idle":%d,"population":%d,"worked":[%s],"auto":%s,"queue":%d,"making":%s,' ..
                '"unhappiness":%d}', tostring(city:IsPuppet()), city:GetRazingTurns(), city:GetSpecialistCount(GameDefines.DEFAULT_SPECIALIST),
                city:GetPopulation(), table.concat(worked, ","), tostring(city:IsProductionAutomated()), city:GetOrderQueueLength(),
                string.format("%q", city:GetProductionNameKey()), Players[tonumber(owner)]:GetUnhappiness())
        end
        local major, minor = text:match("^duel view gifts ([01]) (%d+)$")
        if major then return tostring(not Players[tonumber(minor)]:IsMinorCivUnitSpawningDisabled(tonumber(major))) end
        local verb, id, item = text:match("^duel view press (%a+) (%d+) (%-?%d+)$")
        if not verb then return old(text, state) end
        id, item = tonumber(id), tonumber(item)
        selected, handlers = Players[Game.GetActivePlayer()]:GetCityByID(id), {}
        if verb == "annex" then
            PopupLayouts[1]({Data1=id})
            handlers.TXT_KEY_POPUP_ANNEX_CITY()
        elseif verb == "confirm" then
            PopupLayouts[2]({Data1=id, Data2=item})
            handlers.TXT_KEY_POPUP_YES()
        elseif verb == "unraze" then OnUnrazeButton()
        elseif verb == "idle" then OnSlackersSelected(0, item)
        elseif verb == "work" then Game.ChmProbeSubmitCitizen(selected, 2, item)
        elseif verb == "auto" then Game.ChmProbeSubmitCityTask(id, TaskTypes.TASK_SET_AUTOMATED_PRODUCTION, item)
        elseif verb == "build" then
            Game.CityPushOrder(selected, OrderTypes.ORDER_CONSTRUCT, T.BUILDING_MONUMENT, false, false, true)
        elseif verb == "gifts" then
            g_iMinorCivID = id
            OnStopStartSpawning()
        else error(verb) end
        assert(ProbeNativeSends() == 0)
        return "[" .. table.concat({Game.ChmProbeOrder(Game.GetActivePlayer())}, ",") .. "]"
    end
end
""")
        super()._launch(args, settings)


def prepare(stage):
    folder = Path(tempfile.mkdtemp(prefix="cityscreen-", dir=stage.parent))
    with CityScreen(stage.parent, DLL, folder / "seed", stage / "seed/saves/Probe.Civ5Save",
                    dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server"), "duel") as game:
        for i in (0, 1):
            hand = game.send(f"duel view {i}")["player"]["draft"]
            game.duel_order(f"duel draft {i} pick {hand['round']} {2-i} {hand['revision']}", 0, False)
        game.duel_order("duel prepare", 0, False)
        plan = game.send("duel view cityscreen setup")
        annex, raze, keep, idle, auto = (plan[k] for k in ("annex", "raze", "keep", "idle", "auto"))
        # Before its capture is decided, a city answers only that popup.
        for i, row in enumerate(plan["units"]):
            assert game.send(f"duel citytask {i} {row['puppet']} {annex} 0") is False
            assert game.send(f"duel citytask {i} {row['ruin']} {raze} 0") is False
            game.duel_order(f"duel capture {i} {row['puppet']} puppet", 0, False)
            game.duel_order(f"duel capture {i} {row['ruin']} annex", 0, False)
            game.duel_order(f"duel produce {i} {row['ruin']} construct {plan['monument']}", 0, False)
            assert game.send(f"duel view cityscreen unasked {i} {row['ruin']}")
        (folder / "cityscreen.json").write_text(json.dumps(plan))
        (folder / "baseline.json").write_text(json.dumps(game.send("state")))
        game.send("save")

        row = plan["units"][0]
        home, puppet, ruin = row["home"], row["puppet"], row["ruin"]
        for owner, city, task, item in ((1, puppet, annex, 0),  # Another player's city
                                        (0, puppet, raze, 0),   # Annex it first
                                        (0, puppet, auto, 1), (0, puppet, annex, 1),
                                        (0, ruin, annex, 0), (0, ruin, keep, 0),
                                        (0, home, raze, 0), (0, home, annex, 0),
                                        (0, home, idle, 1), (0, home, idle, 0),  # Everyone works
                                        (0, home, auto, 0), (0, home, auto, 2),
                                        (0, home, 0, 0), (0, 999999, raze, 0)):
            assert game.send(f"duel citytask {owner} {city} {task} {item}") is False, (owner, city, task, item)
        game.duel_order(f"duel citytask 0 {ruin} {raze} 0", 0, False)
        assert game.send(f"duel citytask 0 {ruin} {raze} 0") is False
        minor = plan["minor"]
        assert game.send(f"duel minorunits 0 {minor} 0") is False  # They are already coming
        game.duel_order(f"duel minorunits 0 {minor} 1", 0, False)
        assert game.send(f"duel minorunits 0 {minor} 1") is False
        assert game.send(f"duel minorunits 0 1 1") is False  # A player, not a city-state
    return folder


def cityscreen(games, receipt, report, outage, plan):
    annex, raze, keep, idle, auto = (plan[k] for k in ("annex", "raze", "keep", "idle", "auto"))

    def town(i, city):
        a, b = [game.send(f"duel view town {i} {city}") for game in games]
        assert a == b, (i, city, a, b)
        return a

    def press(i, verb, city, item, task, value=0):
        held = games[i].send(f"duel view press {verb} {city} {item}")
        assert held == [0, i, -93, city, task, value, 0, 0], (verb, held)
        assert collect(receipt, report) == f"duel citytask {i} {city} {task} {value}"
        return town(i, city)

    for i, row in enumerate(plan["units"]):
        home, puppet, ruin = row["home"], row["puppet"], row["ruin"]
        before = town(i, puppet)
        assert before["puppet"] and before["auto"], before
        first = len(report["decisions"]) + 1
        after = press(i, "annex" if i == 0 else "confirm", puppet, annex, annex)
        assert not after["puppet"] and not after["auto"], after
        if outage == "citytask" and i == 0:
            assert all(len(rows) == 1 and rows[0]["joined"] == first for rows in report["recoveries"]), report["recoveries"]

        # The computer picks production at once when the city has none.
        after = press(i, "auto", home, 1, auto, 1)
        assert after["auto"] and after["queue"] == 1, after
        assert not press(i, "auto", home, 0, auto, 0)["auto"]
        # A city in resistance has nothing to build yet.
        assert press(i, "auto", ruin, 1, auto, 1)["auto"]
        after = press(i, "confirm", ruin, raze, raze)
        assert after["razing"] == after["population"], after  # One citizen a turn
        after = press(i, "unraze" if games[i].eui is None else "confirm", ruin, keep, keep)
        assert not after["razing"] and not after["puppet"], after
        assert press(i, "auto", ruin, 1, auto, 1)["auto"]

        # Take two citizens off their tiles, then put them back to work.
        for left in (1, 2):
            tile = town(i, home)["worked"][0]
            assert games[i].send(f"duel view press work {home} {tile}") == [0, i, -19, home, 3, tile, 0, 0]
            assert collect(receipt, report) == f"duel citizen {i} {home} unwork {tile}"
            assert town(i, home)["idle"] == left
        # EUI's heading puts everyone to work. The stock box takes one at a time.
        count = 1 if games[i].eui is None else 2
        after = press(i, "idle", home, 0, idle, count)
        assert after["population"] == 4 and after["idle"] + len(after["worked"]) == 4, after

        minor = plan["minor"]
        for stop in (1, 0):
            assert games[i].send(f"duel view press gifts {minor} 0") == [0, i, -94, minor, stop, 0, 0, 0]
            assert collect(receipt, report) == f"duel minorunits {i} {minor} {stop}"
            assert [game.send(f"duel view gifts {i} {minor}") for game in games] == [not stop] * 2

    # Let the automated cities work through a turn on every copy.
    for i, game in enumerate(games):
        # As in Civ V, an annexed city needs something to build before End Turn. Nobody asks
        # about the city which was to burn until the next turn.
        city = plan["units"][i]["puppet"]
        if not town(i, city)["queue"]:
            assert game.send(f"duel view press build {city} 0")[2] == -3
            assert collect(receipt, report).startswith(f"duel produce {i} ")
            assert town(i, city)["queue"] == 1
        assert not town(i, plan["units"][i]["ruin"])["queue"]
        science = game.send("duel view research")
        if science:
            assert game.send(f"duel view science popup {min(science)}")
            assert collect(receipt, report) == f"duel research {i} {min(science)}"
        for uid in game.send("duel view needs")["ready"]:
            assert game.send(f"duel view action {uid} 4")["order"]
            assert collect(receipt, report).startswith(f"duel skip {i} {uid} ")
    for i, game in enumerate(games):
        assert game.send("duel view endnow") == [1, 0, i, 13], (
            game.send("duel view needs"), game.send("duel view cityscreen asked"), plan["units"][i])
        assert collect(receipt, report) == f"duel complete {i}"
    shared_opening(1, receipt, report)
    for i, row in enumerate(plan["units"]):
        assert not town(i, row["puppet"])["puppet"] and town(i, row["ruin"])["auto"]
    print("Annexed, razed, kept, staffed and automated cities and stopped gift units on both seats", flush=True)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        args = arguments(__doc__)
        plan = json.loads((args.stage.resolve() / "cityscreen.json").read_text())
        play(args, lambda *rest: cityscreen(*rest, plan), CityScreen, assigned=True)
