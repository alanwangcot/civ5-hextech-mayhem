# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Embark at the coast, continue the order next turn, and disembark through normal map clicks."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from launcher_live import play
from launcher_live_bound import finish, press
from launcher_live_opening import OpeningClient, collect, opening
from online import arguments
from peer import Peer
from run import DLL


class Crossing(Peer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write("""
do
    local before = DuelRequest
    function DuelRequest(text, state)
        if text ~= "duel crossing fixture" then return before(text, state) end
        Teams[1]:SetHasTech(GameInfoTypes.TECH_OPTICS, true, 1, false)
        assert(Teams[1]:CanEmbark() and not Teams[0]:CanEmbark())
        local unit = assert(Players[1]:InitUnit(GameInfoTypes.UNIT_HORSEMAN, 25, 15))
        assert(unit:CanEmbarkOnto(unit:GetPlot(), Map.GetPlot(24, 15), true))
        local worker = assert(Players[1]:InitUnit(GameInfoTypes.UNIT_WORKER, 25, 14))
        assert(worker:CanEmbarkOnto(worker:GetPlot(), Map.GetPlot(24, 14)))
        return "true"
    end
end
""")
        super()._launch(args, settings)


def callbacks(game):
    source = (game / "Assets/DLC/Expansion2/UI/InGame/WorldView/WorldView.lua").read_text(
        encoding="utf-8-sig", errors="replace")
    start = source.index("function EmbarkInputHandler(")
    stock = "local " + source[start:source.index("\nend", start)] + "\nend\n"
    if os.getenv("CHM_TEST_EUI"):
        source = (Path(os.environ["CHM_TEST_EUI"]) / "InGame/InGame.lua").read_text(
            encoding="utf-8-sig", errors="replace")
        start = source.index("local function doBark(")
        stop = source.index("\nend", source.index("AssignInterfaceMode( InterfaceModeTypes.INTERFACEMODE_DISEMBARK,", start))
        return stock + source[start:stop] + "\nlocal DisembarkInputHandler = modes[2]\n"
    start = source.index("function DisembarkInputHandler(")
    return stock + "local " + source[start:source.index("\nend", start)] + "\nend\n"


class Player(OpeningClient):
    def _launch(self, args, settings):
        game = Path(args[args.index("--game-dir")+1])
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write("""
do
    local x, y, selected
    local function GetMouseOverHex() return x, y end
    local function GetHeadSelectedUnit() return selected end
    local function ShiftKeyDown() return false end
    local UI = {GetHeadSelectedUnit=GetHeadSelectedUnit, GetMouseOverHex=GetMouseOverHex,
                ShiftKeyDown=ShiftKeyDown, SetInterfaceMode=function() end}
    local UIManager = {GetShift=ShiftKeyDown}
    local GetPlot, GAMEMESSAGE_PUSH_MISSION = Map.GetPlot, GameMessageTypes.GAMEMESSAGE_PUSH_MISSION
    local modes, InterfaceModeTypes = {}, {INTERFACEMODE_EMBARK=1, INTERFACEMODE_DISEMBARK=2}
    local function AssignInterfaceMode(id, action) modes[id]=action end
""" + callbacks(game) + """
    local before = DuelRequest
    function DuelRequest(text, state)
        local id, col = text:match("^duel shore (%d+) (%d+)$")
        if not id then return before(text, state) end
        x, y = tonumber(col), 14
        assert(ProbeSelect(tonumber(id)))
        selected = Players[Game.GetActivePlayer()]:GetUnitByID(tonumber(id))
        if selected:IsEmbarked() then DisembarkInputHandler() else EmbarkInputHandler() end
        assert(ProbeNativeSends()==0)
        return "[" .. table.concat({Game.ChmProbeOrder(Game.GetActivePlayer())}, ",") .. "]"
    end
end
""")
        super()._launch(args, settings)


def unit(view, kind):
    return next(u for u in view["player"]["units"] if u["type"] == "UNIT_" + kind)


def arrange(stage, folder):
    seed = Path("seed/saves/Probe.Civ5Save")
    (folder / seed).parent.mkdir(parents=True)
    shutil.copyfile(stage / "baseline.json", folder / "baseline.json")
    env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    with Crossing(stage.parent, DLL, folder / "prepare", stage / seed, env, "duel") as scene:
        assert scene.send("duel crossing fixture")
        shutil.copyfile(scene.send("save"), folder / seed)
    return folder / seed, env


def crossing(games, receipt, report, outage):
    def rider():
        return unit(games[1].send("duel view 1"), "HORSEMAN")

    def move(turn, x):
        initial = rider()
        uid = initial["id"]
        click = games[1].send(f"duel click {uid} {x} 15")
        assert click == dict(sent=0, order=[turn, 1, uid, 0, x, 15, 0, 0]), click
        step = list(map(int, collect(receipt, report).split()[3:]))
        assert step == [1, uid, 0, x, 15, 24, 15, 0, initial["x"], 15, initial["moves"]], step
        result = rider()
        assert result["embarked"] and (result["x"], result["y"], result["moves"]) == (24, 15, 0)

    def worker():
        return unit(games[1].send("duel view 1"), "WORKER")

    def shore(turn, x):
        initial = worker()
        uid = initial["id"]
        click = games[1].send(f"duel shore {uid} {x}")
        assert click == [turn, 1, uid, 0, x, 14, 0, 0], click
        step = list(map(int, collect(receipt, report).split()[3:]))
        assert step == [1, uid, 0, x, 14, x, 14, 0, initial["x"], 14, initial["moves"]], step
        result = worker()
        assert result.get("embarked", False) == (x == 24)
        assert (result["x"], result["y"], result["moves"]) == (x, 14, 0)

    def skip_guards():
        # An augment can bring a second one.
        for i in (0, 1):
            for guard in games[i].send(f"duel view {i}")["player"]["units"]:
                if guard["type"] == "UNIT_WARRIOR":
                    assert games[i].send(f"duel view action {guard['id']} 4")["order"]
                    assert collect(receipt, report) == f"duel skip {i} {guard['id']} {guard['x']} {guard['y']}"

    original = rider()
    uid = original["id"]
    move(0, 23)
    shore(0, 24)
    opening(games, receipt, report, outage)
    finish(games, receipt, report, 0, 0, "city")
    shore(1, 25)
    skip_guards()
    # End Turn sends the rider on. It stops with movement left, so the turn stays open.
    press(games[1])
    assert collect(receipt, report) == f"duel resume 1 1 {uid} 23 15 0 0"
    afloat = rider()
    assert afloat["embarked"] and (afloat["x"], afloat["y"], afloat["moves"]) == (23, 15, 60), afloat
    move(1, 25)
    finish(games, receipt, report, 1, 1, "city")
    wid = worker()["id"]
    assert games[1].send(f"duel view action {wid} 4")["order"]
    assert collect(receipt, report) == f"duel skip 1 {wid} 25 14"
    skip_guards()
    press(games[1])
    assert collect(receipt, report) == f"duel resume 2 1 {uid} 25 15 1 0"
    assert rider() == dict(original, moves=0)
    assert collect(receipt, report) == "duel complete 1"


def test(stage, folder):
    seed, env = arrange(stage, folder)
    with Peer(stage.parent, DLL, folder / "check", seed, env, "duel") as game:
        own = game.send("duel view 0")
        # The opposing warrior has no embarkation ability.
        actor = unit(own, "WARRIOR")
        assert not game.send(f"duel judge 1 0 0 {actor['id']} 0 8 6 0 0")["accepted"]
        assert game.send("duel view 0") == own

    subprocess.check_call([sys.executable, "-B", Path(__file__).with_name("local_launcher.py"),
                           "--stage", folder, "--dedicated", Path(__file__).stem])


if __name__ == "__main__":
    if os.getenv("CHM_TEST_LOCAL_PORT_0"):
        play(arguments(__doc__), crossing, Player, assigned=True)
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--stage", type=Path, required=True)
        stage = parser.parse_args().stage.resolve()
        with TemporaryDirectory(prefix="crossing-", dir=stage.parent) as tmp:
            test(stage, Path(tmp))
