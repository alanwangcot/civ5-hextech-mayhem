# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Exercise the staged city governor controls in a running, assigned game."""
import os
from pathlib import Path

from join_ui import queue_controls
from launcher_live import play, shared_opening
from launcher_live_opening import OpeningClient, collect, opening
from online import arguments


def callbacks(game, eui):
    source = queue_controls(game, eui).decode("utf-8-sig", errors="replace").replace("\r\n", "\n")

    def body(start, end):
        offset = source.index(start)
        return source[offset:source.index(end, offset)] + "\n"

    if not eui:
        return (body("function OnEnterCityScreen()", "Events.SerialEventEnterCityScreen.Add") +
                body("function PlotButtonClicked(", "function BuyPlotAnchorButtonClicked(") +
                body("function FocusChanged(", "Controls.BalancedFocusButton:SetVoid1") +
                body("function OnAvoidGrowth(", "Controls.AvoidGrowthButton:RegisterCallback") +
                body("function OnResetForcedTiles(", "Controls.ResetButton:RegisterCallback"))

    # EUI also requests citizen refresh when a banner is hovered.
    banner = (eui / "CityBanners/CityBannerManager.lua").read_bytes()
    enter = banner[banner.index(b"local function OnBannerMouseEnter("):banner.index(b"local CityTooltip =")].decode("ascii")
    start = source.index("function()", source.index("AvoidGrowthButton = {", source.index('"EUI_ItemTooltip",')))
    avoid = source[start:source.index("\n\t},", start)].rstrip(",")
    return """
local g_activePlayerID = Game.GetActivePlayer()
local g_activePlayer = Players[g_activePlayerID]
local GetHeadSelectedCity = UI.GetHeadSelectedCity
local GetPlotByIndex = Map.GetPlotByIndex
local SendUpdateCityCitizens = Network.SendUpdateCityCitizens
local function RefreshCityBanner() end
""" + enter + body("local function GetSelectedCity()", "-- Citizen Focus") + body(
        "local function FocusButtonBehavior(", "for control, focus in pairs(") + body(
        "local function PlotButtonClicked(", "local function BuyPlotAnchorButtonClicked(") + """
local OnAvoidGrowth = """ + avoid + """
local function OnEnterCityScreen() OnBannerMouseEnter(selected:Plot():GetPlotIndex()) end
local function OnResetForcedTiles() PlotButtonClicked(0) end
local FocusChanged = FocusButtonBehavior
"""


class CitizenClient(OpeningClient):
    def _launch(self, args, settings):
        if self.run.name == "1" and os.environ.get("CHM_TEST_EUI"):
            self.eui = Path(os.environ["CHM_TEST_EUI"])
        game = Path(args[args.index("--game-dir")+1])
        with (self.run / "peer.lua").open("a", encoding="utf-8") as stream:
            stream.write("""
do
local selected, refresh
local UI = {GetHeadSelectedCity=function() return selected end, SetInterfaceMode=function() end}
local LuaEvents = {TryQueueTutorial=function() end}
local Network = {SendUpdateCityCitizens=function(id)
    assert(id == selected:GetID())
    refresh = refresh + 1
end}
""" + callbacks(game, self.eui) + """
local duel = DuelRequest
function DuelRequest(text, state)
    local owner = text:match("^duel view assignments ([01])$")
    if owner then
        local c = Players[tonumber(owner)]:GetCapitalCity()
        local workers = {}
        for i = 1, c:GetNumCityPlots()-1 do
            local p = c:GetCityIndexPlot(i)
            if p and c:IsWorkingPlot(p) then
                workers[#workers+1] = string.format("[%d,%d]", i, c:IsForcedWorkingPlot(p) and 1 or 0)
            end
        end
        return string.format("[%d,%s,%d,[%s]]", c:GetFocusType(), tostring(c:IsForcedAvoidGrowth()),
            c:GetSpecialistCount(GameDefines.DEFAULT_SPECIALIST), table.concat(workers,","))
    end
    if text == "duel view tiles" then
        local c = Players[Game.GetActivePlayer()]:GetCapitalCity()
        local choices, blocked = {}, -1
        for i = 1, c:GetNumCityPlots()-1 do
            local p = c:GetCityIndexPlot(i)
            if p and c:CanWork(p) then choices[#choices+1] = i elseif p then blocked = i end
        end
        return string.format('{"valid":[%s],"blocked":%d}',table.concat(choices,","),blocked)
    end
    local seat, kind, value = text:match("^duel view governor ([01]) (%a+) (%-?%d+)$")
    if not seat then return duel(text, state) end
    selected, refresh = Players[tonumber(seat)]:GetCapitalCity(), 0
    if kind == "open" then OnEnterCityScreen()
    elseif kind == "focus" then FocusChanged(tonumber(value))
    elseif kind == "avoid" then OnAvoidGrowth()
    elseif kind == "reset" then OnResetForcedTiles()
    else PlotButtonClicked(tonumber(value)) end
    assert(refresh == (kind == "open" and 1 or 0))
    return "[" .. table.concat({Game.ChmProbeOrder(Game.GetActivePlayer())}, ",") .. "]"
end
end
""")
        super()._launch(args, settings)


def governor(games, receipt, report, outage):
    opening(games, receipt, report, outage)

    def compare(i):
        current = games[i].send(f"duel view {i}")["city"]
        other = games[1-i].send(f"duel view assignments {i}")
        assert [current[k] for k in ("focus", "avoid", "idle", "workers")] == other, (current, other)
        return current

    def choose(kind, item):
        pending = game.send(f"duel view governor {i} {kind} {item}")
        mode = ("focus", "avoid", "work", "unwork", "reset").index(kind)
        assert pending == [0, i, -19, city, mode, item, 0, 0], (kind, item, pending, compare(i))
        assert collect(receipt, report) == f"duel citizen {i} {city} {kind} {item}"
        return compare(i)

    for i, game in enumerate(games):
        before = compare(i)
        city = before["id"]
        tiles = game.send("duel view tiles")
        assert tiles["blocked"] > 0 and len(tiles["valid"]) >= 2, tiles
        assert not game.send(f"duel view governor {i} open 0")
        assert not game.send(f"duel view governor {1-i} focus 1")
        assert not game.send(f"duel view governor {i} focus 6")
        assert not game.send(f"duel view governor {i} work {tiles['blocked']}")
        assert compare(i) == before
        assert choose("focus", 1)["focus"] == 1
        assert not game.send(f"duel view governor {i} focus 1")
        assert choose("focus", -1)["focus"] == -1
        assert choose("avoid", 1)["avoid"]
        state = choose("avoid", 0)
        assert not state["avoid"]
        first = state["workers"][0][0]
        other = next(plot for plot in tiles["valid"] if plot != first)
        removed = choose("unwork", first)
        assert not removed["workers"] and removed["idle"] == 1
        assert choose("work", other)["workers"] == [[other, 1]]
        assert choose("work", first)["workers"] == [[first, 1]]
        reset = choose("reset", 0)
        assert reset["workers"] and not reset["workers"][0][1] and not reset["idle"]
        assert choose("focus", i)["focus"] == i
        if i:
            assert choose("avoid", 1)["avoid"]
        current = compare(i)["workers"][0][0]
        target = next(plot for plot in tiles["valid"] if plot != current)
        assert choose("work", target)["workers"] == [[target, 1]]
    for i, game in enumerate(games):
        assert game.send("turngate click")["held"] == [1, 0, i, 13]
        assert collect(receipt, report) == f"duel complete {i}"
    shared_opening(1, receipt, report)
    for i in (0, 1):
        city = compare(i)
        assert city["focus"] == i and city["avoid"] == bool(i) and city["workers"][0][1], city
    print("Both original cities kept their settings and tile locks across the turn", flush=True)


if __name__ == "__main__":
    play(arguments(__doc__), governor, CitizenClient, assigned=True)
