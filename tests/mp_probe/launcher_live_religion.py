# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Found two religions with a prior pantheon and the Byzantine bonus belief."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
import tempfile

from fresh_stage import stage_opening
from join_ui import religion_input
from launcher_live import play, shared_opening
from launcher_live_opening import collect
from launcher_live_turns import Player
from link import ms
from online import arguments
from peer import Peer, QUICK_DUEL
from run import DLL
from windows import WINDOW, midpoint


class Fixture(Peer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
do
local old = DuelRequest
function DuelRequest(text, state)
    if text == "duel view prophets" then
        local prophets = {}
        for seat = 0, 1 do
            local p = Players[seat]
            local city = p:GetCapitalCity()
            local unit = p:InitUnit(GameInfoTypes.UNIT_PROPHET, city:GetX(), city:GetY())
            assert(p:IsTraitBonusReligiousBelief() == (seat == 1))
            prophets[#prophets+1] = string.format("[%d,%d]", unit:GetID(), city:Plot():GetPlotIndex())
        end
        Players[0]:ChangeFaith(Game.GetMinimumFaithNextPantheon())
        return string.format('[%s,%d,%d]', table.concat(prophets, ","), Game.GetAvailablePantheonBeliefs()[1],
            Game.GetNumReligionsStillToFound())
    end
    return old(text, state)
end
end
""")
        super()._launch(args, settings)


def prepare(work):
    folder = Path(tempfile.mkdtemp(prefix="faith-", dir=work))
    spec = dict(QUICK_DUEL, slots=[QUICK_DUEL["slots"][0], dict(slot=1, civ="CIVILIZATION_BYZANTIUM")])
    with tempfile.TemporaryDirectory(dir=work) as source:
        save, _ = stage_opening(work, Path(source), spec)
        env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
        with Fixture(work, DLL, folder / "seed", save, env, "duel") as server:
            for i in (0, 1):
                hand = server.send(f"duel view {i}")["player"]["draft"]
                server.duel_order(f"duel draft {i} pick {hand['round']} {2-i} {hand['revision']}", 0, False)
            server.duel_order("duel prepare", 0, False)
            first, second, belief, count = server.send("duel view prophets")
            assert count >= 2
            server.duel_order(f"duel pantheon 0 {belief} 100", 0, False)
            uid, tile = first
            before = server.send("duel view 0")
            assert not server.send(f"duel prophet 1 {uid} {tile}")
            assert not server.send(f"duel prophet 0 {uid} {second[1]}")
            assert not server.send(f"duel religion 0 1 {tile} 65537 0 100")
            assert server.send("duel view 0") == before
            (folder / "baseline.json").write_text(json.dumps(server.send("state")))
            server.send("save")

            # Bad city and duplicate beliefs cannot cancel the still-pending choice.
            server.duel_order(f"duel prophet 0 {uid} {tile}", 0, False)
            server.send("duel state")
            assert not server.send(f"duel prophet 0 {uid} {tile}")
            assert not server.send(f"duel religion 0 1 {second[1]} 65537 0 100")
            assert not server.send(f"duel religion 0 1 {tile} 65537 0 100")
            assert server.send("duel view 0")["founding"] == tile
    return folder


class Founder(Player):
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
local g_CurrentReligionID, g_CurrentReligionName, g_iCityX, g_iCityY, g_Beliefs, OnYes
local g_bFoundingReligion = true
""" + callback + """
local old = DuelRequest
function DuelRequest(text, state)
    local id = text:match("^duel view beliefs (%d+)$")
    local seat = Game.GetActivePlayer()
    local p = Players[seat]
    local city = p:GetCapitalCity()
    if text == "duel view temple" then return tostring(city:Plot():GetPlotIndex()) end
    if text == "duel view enhance options" then
        return string.format("[%d,%d]", Game.GetAvailableFollowerBeliefs()[1], Game.GetAvailableEnhancerBeliefs()[1])
    end
    local follower, enhancer = text:match("^duel view enhance (%d+) (%d+)$")
    if not id and not follower then return old(text, state) end
    assert(not Game.ChmProbePendingReligion(1-seat))
    assert(not Game.ChmProbeReligionOrder(1-seat, 1, 0, 0, 0))
    g_bFoundingReligion = id ~= nil
    g_CurrentReligionID = tonumber(id) or p:GetReligionCreatedByPlayer()
    g_CurrentReligionName = GameInfo.Religions[g_CurrentReligionID].Description
    g_iCityX, g_iCityY = city:GetX(), city:GetY()
    if follower then
        g_Beliefs = {[4]=tonumber(follower), [5]=tonumber(enhancer)}
        OnYes()
        return "[" .. table.concat({Game.ChmProbeOrder(seat)}, ",") .. "]"
    end
    local pantheon = p:HasCreatedPantheon() and p:GetBeliefInPantheon() or Game.GetAvailablePantheonBeliefs()[1]
    g_Beliefs = {pantheon, Game.GetAvailableFounderBeliefs()[1], Game.GetAvailableFollowerBeliefs()[1]}
    if p:IsTraitBonusReligiousBelief() then
        for _, belief in ipairs(Game.GetAvailableBonusBeliefs()) do
            if belief ~= g_Beliefs[1] and belief ~= g_Beliefs[2] and belief ~= g_Beliefs[3] then
                g_Beliefs[6] = belief
                break
            end
        end
    end
    OnYes()
    local chosen = {g_Beliefs[1], g_Beliefs[2], g_Beliefs[3], g_Beliefs[6]}
    return string.format('{"beliefs":[%s],"order":[%s]}', table.concat(chosen, ","),
        table.concat({Game.ChmProbeOrder(seat)}, ","))
end
end
""")
        super()._launch(args, settings)


def exercise(games, receipt, report, outage):
    cities = []
    for i, game in enumerate(games):
        tile = game.send("duel view temple")
        cities.append(tile)
        units = game.send(f"duel view {i}")["player"]["units"]
        uid, = [u["id"] for u in units if u["type"] == "UNIT_PROPHET"]
        click = game.send(f"duel view posture {uid} MISSION_FOUND_RELIGION")
        assert click == dict(sent=0, order=[0, i, -38, 0, uid, tile, 0, 0]), click
        report["clicks"].append(click)
        assert collect(receipt, report) == f"duel prophet {i} {uid} {tile}"
        view = game.send(f"duel view {i}")
        assert view["founding"] == tile and not game.send(f"duel view can end {i}")
        assert not any(u["type"] == "UNIT_PROPHET" for u in view["player"]["units"])

    # Let both choosers confirm the same religion and founder/follower pair.
    deadline = sum(r["deadline"] for r in report["openings"][0]) / 2
    deadline += max(10, int((ms() - deadline) / WINDOW) + 8) * WINDOW

    def confirm(i):
        return games[i].send(f"at {deadline:.4f} duel view beliefs 1")

    with ThreadPoolExecutor(2) as pool:
        picks = list(pool.map(confirm, (0, 1)))
    report["clicks"].extend(picks)
    assert picks[0]["beliefs"][1:3] == picks[1]["beliefs"][1:3]
    assert [len(p["beliefs"]) for p in picks] == [3, 4]
    for i, pick in enumerate(picks):
        assert pick["order"][:5] == [0, i, -38, 1, cities[i]], pick
    clicks = [game.send("duel view timing")["selection"][6] for game in games]
    command = collect(receipt, report).split()
    for clicked, opened in zip(clicks, report["openings"][0]):
        assert midpoint(clicked + opened["server"] - opened["deadline"]) == int(command[-1]), clicks
    winner = int(command[2])
    loser = 1 - winner
    assert command[:5] == ["duel", "religion", str(winner), "1", str(cities[winner])]
    assert receipt(loser) == dict(refused="choice", turn=0, settled=3)
    assert games[loser].send(f"duel view {loser}")["founding"] == cities[loser]
    assert not games[loser].send(f"duel view can end {loser}")
    picks[loser] = games[loser].send("duel view beliefs 2")
    report["clicks"].append(picks[loser])
    assert collect(receipt, report).split()[:5] == ["duel", "religion", str(loser), "2", str(cities[loser])]
    if outage == "prophet":
        assert all(len(events) == 1 and events[0]["joined"] == 1 for events in report["recoveries"])
    for i, game in enumerate(games):
        view = game.send(f"duel view {i}")
        assert "founding" not in view and game.send(f"duel view can end {i}")
        assert view["religion"] == dict(id=1 if i == winner else 2, holy=cities[i], beliefs=picks[i]["beliefs"]), view
        print("Seat", i, "founded", view["religion"], flush=True)
        assert game.send("duel view endnow") == [1, 0, i, 13], game.send("duel view needs")
        assert collect(receipt, report) == f"duel complete {i}"
    shared_opening(1, receipt, report)
    for i, game in enumerate(games):
        assert game.send(f"duel view {i}")["religion"]["beliefs"] == picks[i]["beliefs"]


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        play(arguments(__doc__), exercise, Founder, assigned=True)
