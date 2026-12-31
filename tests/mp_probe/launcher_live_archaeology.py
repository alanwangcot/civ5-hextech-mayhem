# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Complete an actual multi-turn excavation and choose a relic or landmark."""
import json
import os
from pathlib import Path
import sys
import tempfile

from fresh_stage import stage_opening
from join_ui import archaeology_input
from launcher_live import play, shared_opening
from launcher_live_opening import collect
from launcher_live_war import WarClient
from launcher_retail import finish_turn
from online import arguments
from peer import Peer, QUICK_DUEL
from launcher_live_limit import Player, prepare_turn
from run import DLL


class Fixture(Peer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
do
local old = DuelRequest
function DuelRequest(text, state)
    if text == "duel view sites" then
        for i=0,1 do
            Teams[Players[i]:GetTeam()]:SetHasTech(GameInfoTypes.TECH_ARCHAEOLOGY, true, i, false)
        end
        Teams[Players[0]:GetTeam()]:SetHasTech(GameInfoTypes.TECH_BRONZE_WORKING, true, 0, false)
        local sites = {}
        for id=0,Map.GetNumPlots()-1 do
            local plot = Map.GetPlotByIndex(id)
            if plot:GetResourceType(Players[0]:GetTeam()) == GameInfoTypes.RESOURCE_ARTIFACTS
                and plot:GetNumUnits() == 0 and plot:GetOwner() == -1 and not plot:IsWater() then
                sites[#sites+1] = string.format("[%d,%d,%d]", id, plot:GetArchaeologyArtifactType(), plot:GetFeatureType())
            end
        end
        return "[" .. table.concat(sites, ",") .. "]"
    end
    local seat, tile = text:match("^duel view digger ([01]) (%d+)$")
    if seat then
        local plot = Map.GetPlotByIndex(tonumber(tile))
        local unit = Players[tonumber(seat)]:InitUnit(GameInfoTypes.UNIT_ARCHAEOLOGIST, plot:GetX(), plot:GetY())
        assert(unit:CanBuild(plot, GameInfoTypes.BUILD_ARCHAEOLOGY_DIG))
        return tostring(unit:GetID())
    end
    return old(text, state)
end
end
""")
        super()._launch(args, settings)


def prepare(work):
    folder = Path(tempfile.mkdtemp(prefix="archaeology-", dir=work))
    with tempfile.TemporaryDirectory(dir=work) as source:
        save, _ = stage_opening(work, Path(source), QUICK_DUEL)
        env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
        with Fixture(work, DLL, folder / "seed", save, env, "duel") as server:
            for i in (0, 1):
                hand = server.send(f"duel view {i}")["player"]["draft"]
                server.duel_order(f"duel draft {i} pick {hand['round']} {2-i} {hand['revision']}", 0, False)
            server.duel_order("duel prepare", 0, False)
            sites = server.send("duel view sites")
            print("SDK antiquity sites", sites, flush=True)
            fields = [tile for tile, kind, feature in sites if feature < 0]
            first = next(tile for tile, kind, feature in sites if kind == 2)
            second = next(tile for tile in fields if tile != first)
            for i, tile in enumerate((first, second)):
                uid = server.send(f"duel view digger {i} {tile}")
                assert not server.send(f"duel archaeology {i} {uid} {tile} 1")
            (folder / "baseline.json").write_text(json.dumps(server.send("state")))
            server.send("save")
    return folder


class Client(Player, WarClient):
    def _launch(self, args, settings):
        settings.pop("CHM_PROBE_STEP_FAULT", None)
        archaeology_input(Path(args[args.index("--game-dir") + 1]), self.run)
        ui = (self.run / "ChooseArchaeologyPopup.lua").read_text(encoding="utf-8-sig")
        display = ui[ui.index("local pPlot = pPlayer:GetNextDigCompletePlot()"):ui.index("UI.LookAt(pPlot")]
        close = ui[ui.index("local g_chmDig"):ui.index("Controls.CloseButton:RegisterCallback")]
        lost = ui[ui.index("GameEvents.ChmProbeDigLost.Add("):]
        confirm = ui[ui.index("function SelectArchaeologyChoice"):ui.index("Controls.ConfirmYes:RegisterCallback")]
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
do
local old = DuelRequest
local Network, Events = {}, {AudioPlay2DSound=function() end}
local Controls = {ChooseConfirm={SetHide=function() end}, ConfirmText={LocalizeAndSetText=function() end}}
local closed, OnClose = 0
local UIManager = {DequeuePopup=function() closed = closed + 1 end}
local g_iChoice, SelectArchaeologyChoice, OnConfirmYes
""" + close + lost + confirm + """
function DuelRequest(text, state)
    local seat = Game.GetActivePlayer()
    local pPlayer = Players[seat]
    if text == "duel view digger" then
        for u in pPlayer:Units() do
            if u:GetUnitType() == GameInfoTypes.UNIT_ARCHAEOLOGIST then
                return string.format("[%d,%d,%d,%d,%d]", u:GetID(), u:GetX(), u:GetY(),
                    u:GetPlot():GetPlotIndex(), GameInfoTypes.BUILD_ARCHAEOLOGY_DIG)
            end
        end
        return "[]"
    end
    local choice = tonumber(text:match("^duel view excavate (%d+)$"))
    if text == "duel view closed" then
        OnConfirmYes()
        return tostring(closed == 1 and g_chmDig == nil and not Game.ChmProbeOrder(seat))
    end
    if choice or text == "duel view popup" then
        """ + display + """
        SelectArchaeologyChoice(choice or 1)
        if not choice then return tostring(g_chmDig) end
        OnConfirmYes()
        return "[" .. table.concat({Game.ChmProbeOrder(seat)}, ",") .. "]"
    end
    local index = tonumber(text:match("^duel view site (%d+)$"))
    if index then
        local p = Map.GetPlotByIndex(index)
        local expected = Game.GetArtifactName(p)
        return string.format('{"type":%d,"owner":%d,"second":%d,"preview":"%s","landmark":%s}',
            p:GetArchaeologyArtifactType(), p:GetOwner(), p:GetArchaeologyArtifactPlayer2(), expected,
            tostring(p:GetImprovementType() == GameInfoTypes.IMPROVEMENT_LANDMARK))
    end
    local work = tonumber(text:match("^duel view relic (%d+)$"))
    if work then
        local row = GameInfo.GreatWorks[Game.GetGreatWorkType(work)]
        return string.format('["%s",%d]', row.Description, Game.GetGreatWorkCreator(work))
    end
    return old(text, state)
end
end
""")
        super()._launch(args, settings)


def other_site(stage, decisions, uid, tile):
    # Repeat the same capture with a second dig completed by the same player.
    # A stale confirmation must not use the nearest surviving Archaeologist.
    env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    with tempfile.TemporaryDirectory() as tmp, Fixture(
        stage.parent, DLL, Path(tmp) / "second", stage / "seed/saves/Probe.Civ5Save", env, "duel"
    ) as server:
        other = server.send("duel view digger 1 332")
        for row in decisions:
            command = row["receipts"][0]["command"]
            turn = server.send("duel state")["turn"]
            server.duel_order(command, turn, command == "duel complete 1")
            if command.startswith(f"duel build 1 {uid} "):
                server.duel_order(f"duel build 1 {other} 29 12 8", turn, False)
            if command.startswith(f"duel resume {turn} 1 {uid} "):
                server.duel_order(f"duel resume {turn} 1 {other} 29 -1 0 0", turn, False)
        before = server.send("duel view 1")
        assert before["archaeology"] == 332 and not server.send("duel view can end 1")
        assert not server.send(f"duel archaeology 1 {uid} {tile} 1")
        assert server.send("duel view 1") == before
        server.duel_order(f"duel archaeology 1 {other} 332 2", turn, False)
        server.send("duel state")
        after = server.send("duel view 1")
        assert "archaeology" not in after and len(after["city"]["works"]) == 1
        assert server.send("duel view can end 1")
        print("Kept second dig 332 until its own choice", other, flush=True)


def capture(games, receipt, report, turn, uid, tile):
    attacker, owner = games
    assert owner.send("duel view popup") == tile
    warrior, = (u["id"] for u in attacker.send("duel view 0")["player"]["units"]
                if u["type"] == "UNIT_WARRIOR" and (u["x"], u["y"]) == (7, 8))
    wake = attacker.send(f"duel view posture {warrior} COMMAND_WAKE")["order"]
    assert wake[:4] == [turn, 0, -15, warrior], wake
    woken = collect(receipt, report)
    if woken == "duel reopen 0":  # Its own dig took longer, so it had ended the turn.
        woken = collect(receipt, report)
    assert woken == f"duel wake 0 {warrior} 7 8"
    for y, mission, target in ((7, 0, 0), (6, -22, uid)):
        if target:
            war = attacker.send("duel view war list 1")
            assert war["pending"] == [turn, 0, -18, 1, 0, 0, 0, 0], war
            assert collect(receipt, report) == "duel war 0 1"
        click = attacker.send(f"duel click {warrior} 7 {y}")["order"]
        assert click == [turn, 0, warrior, mission, 7, y, target, 0], click
        step = collect(receipt, report).split()
        assert list(map(int, step[3:10])) == [0, warrior, mission, 7, y, 7, y], step
    assert owner.send("duel view closed")
    after = owner.send("duel view 1")
    assert "archaeology" not in after and not owner.send("duel view digger"), after
    assert "works" not in after["city"] and owner.send("duel view can end 1")
    for game in games:
        assert not game.send(f"duel view site {tile}")["landmark"]
    print("Captured pending dig, closed stale confirmation", turn, tile, flush=True)
    other_site(owner.run.parent.parent, report["decisions"], uid, tile)


def exercise(games, receipt, report, outage):
    def view(i):
        return games[i].send(f"duel view {i}")

    def same(command):
        a, b = [game.send(command) for game in games]
        assert a == b, (a, b)
        return a

    sites = []
    for i, game in enumerate(games):
        uid, x, y, tile, build = game.send("duel view digger")
        site = same(f"duel view site {tile}")
        assert site["owner"] == -1
        sites.append((uid, tile, site))
        click = game.send(f"duel view improve {uid} {build}")
        assert click == dict(sent=0, order=[0, i, uid, 33, x, y, build, 0]), click
        assert collect(receipt, report) == f"duel build {i} {uid} {build} {x} {y}"
        work = same(f"duel view work {i} {uid} {build} {x} {y}")
        assert work["build"] == build and not work["ready"] and work["progress"] > 0, work
        print("Started", i, tile, site, work, flush=True)

    interrupted = os.getenv("CHM_TEST_DIG_CAPTURE") == "1"
    done = set()
    for turn in range(16):
        ended = set()
        for i, game in enumerate(games):
            prepare_turn(game, i, turn, receipt, report)
            if not turn or i in done:
                assert not game.send("duel view needs")["walks"]
                continue
            # End Turn first sends the excavation on. A finished one asks for a choice and keeps the turn open.
            for expected in finish_turn(game, i, turn):
                actual = collect(receipt, report)
                if expected == f"duel complete {i}":
                    assert actual == f"duel resume {turn} {i} {sites[i][0]} {build} -1 0 0", actual
                    if "archaeology" in view(i):
                        break
                    actual = collect(receipt, report)
                assert actual == expected, (actual, expected)
            else:
                ended.add(i)
        for i, game in enumerate(games):
            before = view(i)
            if "archaeology" not in before:
                continue
            uid, tile, site = sites[i]
            assert i not in done and before["archaeology"] == tile
            assert not game.send(f"duel view can end {i}")
            if interrupted and i == 1:
                capture(games, receipt, report, turn, uid, tile)
                if 0 in ended:
                    games[0].send("duel view endnow")
                    assert collect(receipt, report) == "duel complete 0"
                done.add(i)
                continue
            # Ordinary relics cannot be converted to culture. Camps have no second origin.
            invalid = 3 if i else 4
            assert game.send(f"duel view excavate {invalid}") == [turn, i, -55, uid, tile, invalid, 0, 0]
            assert receipt(i) == dict(refused="choice", turn=turn, settled=len(report["decisions"]))
            assert view(i) == before
            choice = 3 if not i else 1
            assert game.send(f"duel view excavate {choice}") == [turn, i, -55, uid, tile, choice, 0, 0]
            assert collect(receipt, report) == f"duel archaeology {i} {uid} {tile} {choice}"
            after = view(i)
            assert "archaeology" not in after and not game.send("duel view digger"), after
            if i:
                assert same(f"duel view site {tile}")["landmark"] and "works" not in after["city"]
            else:
                work, = after["city"]["works"]
                assert same(f"duel view relic {work[2]}") == [site["preview"], site["second"]]
            done.add(i)
            print("Completed", turn, i, site, after["city"].get("works", "landmark"), flush=True)
        for i, game in enumerate(games):
            for expected in () if i in ended else finish_turn(game, i, turn):
                assert collect(receipt, report) == expected

        shared_opening(turn+1, receipt, report)
        if interrupted and 1 in done:
            assert "archaeology" not in view(1)
            return
        if len(done) == 2:
            break
    assert len(done) == 2 and len(view(0)["city"]["works"]) == 1
    assert same(f"duel view site {sites[1][1]}")["landmark"]
    if outage == "archaeology":
        assert all(len(events) == 1 for events in report["recoveries"])


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        play(arguments(__doc__), exercise, Client, assigned=True)
