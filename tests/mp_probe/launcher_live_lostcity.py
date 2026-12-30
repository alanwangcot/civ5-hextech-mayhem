# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Answer the choices Civ V still insists on after the cities behind them are gone. Then end the turn."""
import json
from pathlib import Path
import sys
import tempfile

from join_ui import religion_input
from launcher_live import play, shared_opening
from launcher_live_greatperson import PersonClient
from launcher_live_ideology import Fixture, IdeologyClient
from launcher_live_opening import collect
from launcher_retail import companion, finish_turn
from online import arguments
from promotion_live import PromotionPlayer
from research_live import seed
from run import DLL


class Losses(Fixture):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
do
local old = DuelRequest
-- Tournament rules: a player without cities plays on with the remaining units.
local function second(seat)
    local home = Players[seat]:GetCapitalCity()
    for i = 0, Map.GetNumPlots()-1 do
        local plot = Map.GetPlotByIndex(i)
        local distance = Map.PlotDistance(plot:GetX(), plot:GetY(), home:GetX(), home:GetY())
        if distance > 3 and distance < 7 and Players[seat]:CanFound(plot:GetX(), plot:GetY()) then
            return Players[seat]:InitCity(plot:GetX(), plot:GetY())
        end
    end
end
function DuelRequest(text, state)
    if text == "duel view prophets" then
        Game.SetOption("GAMEOPTION_COMPLETE_KILLS", true)
        local rows = {}
        for seat = 0, 1 do
            local city = assert(second(seat))
            if seat == 1 then
                Game.FoundPantheon(1, Game.GetAvailablePantheonBeliefs()[1])
                Game.FoundReligion(1, GameInfoTypes.RELIGION_BUDDHISM, "", Game.GetAvailableFounderBeliefs()[1],
                                   Game.GetAvailableFollowerBeliefs()[1], -1, -1, city)
            end
            local unit = Players[seat]:InitUnit(GameInfoTypes.UNIT_PROPHET, city:GetX(), city:GetY())
            rows[#rows+1] = string.format("[%d,%d]", unit:GetID(), city:Plot():GetPlotIndex())
        end
        return "[" .. table.concat(rows, ",") .. "]"
    end
    local first, last = text:match("^duel view losses (%d+) (%d+)$")
    if not first then return old(text, state) end
    -- One city changes hands before its religion is founded, the other is
    -- razed before the enhancement. Then the first player loses the capital
    -- and has no topic, as after a card which stops science in the first turns.
    Players[0]:ChangeNumFreeGreatPeople(1)
    Players[1]:AcquireCity(Map.GetPlotByIndex(tonumber(first)):GetPlotCity(), true, false)
    Map.GetPlotByIndex(tonumber(last)):GetPlotCity():Kill()
    Players[0]:GetCapitalCity():Kill()
    Players[0]:ClearResearchQueue()
    for i = 0, 1 do Teams[i]:SetCurrentEra(GameInfoTypes.ERA_ANCIENT) end
    return string.format("[%d,%d,%s]", Players[0]:GetNumCities(), Players[1]:GetNumCities(), tostring(Players[0]:IsAlive()))
end
end
""")
        super()._launch(args, settings)


def prepare(stage):
    folder = Path(tempfile.mkdtemp(prefix="lostcity-", dir=stage.parent))
    mode = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    with Losses(stage.parent, DLL, folder / "seed", seed(stage, folder), mode, "duel") as server:
        server.duel_order("duel prepare", 0, False)
        assert server.send("duel view modern")
        server.duel_order("duel complete 0", 0, False)
        server.duel_order("duel complete 1", 0, True)
        server.duel_order("duel prepare", 1, False)
        prophets = server.send("duel view prophets")
        for i, (uid, tile) in enumerate(prophets):
            server.duel_order(f"duel prophet {i} {uid} {tile}" + " enhance" * i, 1, False)
        server.send("duel state")
        assert server.send("duel view losses {} {}".format(*(tile for _, tile in prophets))) == [0, 2, True]
        # The captured city's own question belongs to another test.
        city = next(c for c in server.send("duel view 1")["otherCities"] if c["capture"])
        server.duel_order(f"duel capture 1 {city['id']} puppet", 1, False)
        assert server.send("duel view reset turn")
        (folder / "tiles.json").write_text(json.dumps([tile for _, tile in prophets]))
        (folder / "baseline.json").write_text(json.dumps(server.send("state")))
        server.send("save")
    return folder


class Client(PromotionPlayer, IdeologyClient, PersonClient):
    def _launch(self, args, settings):
        settings.pop("CHM_PROBE_STEP_FAULT", None)
        religion_input(Path(args[args.index("--game-dir") + 1]), self.run)
        ui = (self.run / "ChooseReligionPopup.lua").read_text(encoding="utf-8-sig")
        callback = ui[ui.index("function OnYes( )"):ui.index("Controls.Yes:RegisterCallback")]
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
do
local function bypass() error("Unexpected P2P order") end
local Network = {SendFoundReligion=bypass, SendEnhanceReligion=bypass}
local Locale = {Lookup=function(name) return name end}
local Controls = {ChooseConfirm={SetHide=function() end}}
local Events = {AudioPlay2DSound=function() end}
local function OnClose() end
local g_CurrentReligionID, g_CurrentReligionName, g_iCityX, g_iCityY, g_Beliefs, OnYes, g_bFoundingReligion
""" + callback + """
local old = DuelRequest
function DuelRequest(text, state)
    local seat = Game.GetActivePlayer()
    local p = Players[seat]
    if text == "duel view blocking" then
        for name, value in pairs(EndTurnBlockingTypes) do
            if value == p:GetEndTurnBlockingType() then return string.format("%q", name) end
        end
        return "null"
    end
    local kind, tile = text:match("^duel view faith (%a+) (%d+)$")
    if not kind then return old(text, state) end
    -- The popup keeps the tile from the notification.
    local plot = Map.GetPlotByIndex(tonumber(tile))
    g_iCityX, g_iCityY = plot:GetX(), plot:GetY()
    g_bFoundingReligion = kind == "found"
    if g_bFoundingReligion then
        g_CurrentReligionID = GameInfoTypes.RELIGION_CHRISTIANITY
        g_Beliefs = {Game.GetAvailablePantheonBeliefs()[1], Game.GetAvailableFounderBeliefs()[1], Game.GetAvailableFollowerBeliefs()[1]}
    else
        g_CurrentReligionID = p:GetReligionCreatedByPlayer()
        g_Beliefs = {[4]=Game.GetAvailableFollowerBeliefs()[1], [5]=Game.GetAvailableEnhancerBeliefs()[1]}
    end
    g_CurrentReligionName = GameInfo.Religions[g_CurrentReligionID].Description
    OnYes()
    return "[" .. table.concat({Game.ChmProbeOrder(seat)}, ",") .. "]"
end
end
""")
        super()._launch(args, settings)


def losses(games, receipt, report, outage, tiles):
    order = games[0].send("duel view order id")

    def answer(i, click, command):
        held = games[i].send("duel view " + click)
        assert held, f"Seat {i} could not answer '{click}' and stays blocked by {games[i].send('duel view blocking')}"
        got = collect(receipt, report)
        assert got.startswith(command), (got, command)
        print("Seat", i, got, flush=True)

    for i, game in enumerate(games):
        print("Seat", i, "is blocked by", game.send("duel view blocking"), flush=True)
        assert not game.send(f"duel view can end {i}")
    answer(0, f"faith found {tiles[0]}", "duel religion 0 ")
    answer(1, f"faith enhance {tiles[1]}", "duel enhance 1 ")
    for i, game in enumerate(games):
        view = game.send(f"duel view {i}")
        assert "founding" not in view and "enhancing" not in view, view
        answer(i, f"ideology {order}", f"duel ideology {i} {order} ")
        for left in reversed(range(2 - i)):
            tenet = game.send("duel view tenets")[0]
            answer(i, f"tenet {tenet}", f"duel policy {i} policy {tenet}")
    person = games[0].send("duel view people")["choices"][0]
    answer(0, f"person {person}", f"duel greatperson 0 {person} 1")
    # Nobody appears without a city, and nothing asks this player for a topic.
    view = games[0].send("duel view 0")
    assert "freePeople" not in view and view["tech"] == -1, view
    assert games[0].send("duel view blocking") in ("NO_ENDTURN_BLOCKING_TYPE", "ENDTURN_BLOCKING_UNITS")
    for expected in finish_turn(games[0], 0, 0):
        assert collect(receipt, report) == expected
    for expected in companion(games[1], 1, 0):
        assert collect(receipt, report) == expected
    shared_opening(1, receipt, report)
    print("Both players reached the next turn", flush=True)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        args = arguments(__doc__)
        tiles = json.loads((args.stage / "tiles.json").read_bytes())
        play(args, lambda *run: losses(*run, tiles), Client, assigned=True)
