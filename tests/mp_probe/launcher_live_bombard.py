# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Use stock and optional EUI city bombard buttons against actual SDK units."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from launcher_live import play
from launcher_live_opening import collect
from online import arguments
from peer import Peer
from run import DLL


class Siege(Peer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write("""
do
    local before = DuelRequest
    function DuelRequest(text, state)
        if text ~= "duel bombard fixture" then return before(text, state) end
        local team, other = Teams[Players[0]:GetTeam()], Players[1]:GetTeam()
        team:Meet(other, true)
        team:DeclareWar(other, false)
        local a = assert(Players[0]:InitCity(6, 10))
        local b = assert(Players[1]:InitCity(27, 19))
        Players[1]:InitUnit(GameInfoTypes.UNIT_WARRIOR, 7, 10)
        local target = Players[0]:InitUnit(GameInfoTypes.UNIT_WARRIOR, 28, 19)
        target:SetDamage(target:GetMaxHitPoints()-1, -1)
        Players[0]:InitUnit(GameInfoTypes.UNIT_WORKER, 28, 19)
        assert(a:CanRangeStrikeAt(7, 10) and b:CanRangeStrikeAt(28, 19))
        return "true"
    end
end
""")
        super()._launch(args, settings)


def callback(game, eui):
    if eui:
        src = (eui / "InGame/InGame.lua").read_text(encoding="utf-8-sig", errors="replace")
        start = src.index("function()", src.index("AssignInterfaceMode( InterfaceModeTypes.INTERFACEMODE_CITY_RANGE_ATTACK,"))
        return "local CityBombard = " + src[start:src.index("\n\tend,", start)] + "\nend\n"
    src = (game / "Assets/DLC/Expansion2/UI/InGame/WorldView/WorldView.lua").read_text(
        encoding="utf-8-sig", errors="replace")
    start = src.index("function CityBombard(")
    return "local " + src[start:src.index("\nInterfaceModeMessageHandler", start)] + "\n"


class Player(Peer):
    def _launch(self, args, settings):
        game = Path(args[args.index("--game-dir")+1])
        eui = Path(os.environ["CHM_TEST_EUI"]) if self.run.name == "1" and os.getenv("CHM_TEST_EUI") else None
        # The pinned headless UI has no selected-city list or mouse.
        settings["CHM_TEST_SELECTED_CAPITAL"] = "1"
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write("""
do
    local x, y, dirty
    local function GetMouseOverHex() return x, y end
    local function GetHeadSelectedCity() return Players[Game.GetActivePlayer()]:GetCapitalCity() end
    local function SetInterfaceMode() end
    local UI = {GetHeadSelectedCity=GetHeadSelectedCity, GetMouseOverHex=GetMouseOverHex,
        ClearSelectedCities=function() end, SetInterfaceMode=SetInterfaceMode}
    local UIManager = {GetShift=function() return false end}
    local Events = {SpecificCityInfoDirty=function() dirty = true end}
    local GetPlot = Map.GetPlot
    local GAMEMESSAGE_DO_TASK = GameMessageTypes.GAMEMESSAGE_DO_TASK
    local TASK_RANGED_ATTACK = TaskTypes.TASK_RANGED_ATTACK
    local CityUpdateTypes, InterfaceModeTypes = {}, {}
""" + callback(game, eui) + """
    local before = DuelRequest
    function DuelRequest(text, state)
        local a, b = text:match("^duel view bombard (%d+) (%d+)$")
        if not a then return before(text, state) end
        x, y, dirty = tonumber(a), tonumber(b), false
        assert(CityBombard())
        if not dirty then return "false" end
        return "[" .. table.concat({Game.ChmProbeOrder(Game.GetActivePlayer())}, ",") .. "]"
    end
end
""")
        super()._launch(args, settings)


def at(view, x, y):
    return next((u for u in view["player"]["units"] if (u["x"], u["y"], u["type"]) == (x, y, "UNIT_WARRIOR")), None)


def bombard(games, receipt, report, outage):
    def view(i):
        return games[i].send(f"duel view {i}")

    for i, (x, y) in enumerate(((7, 10), (28, 19))):
        city = view(i)["city"]
        victim = at(view(1-i), x, y)
        assert victim and not city["bombarded"]
        click = games[i].send(f"duel view bombard {x} {y}")
        assert click == [0, i, city["id"], -32, x, y, victim["id"], 0], click
        decision = collect(receipt, report).split()
        assert decision[:2] == ["duel", "steps"] and len(decision) == 14
        assert list(map(int, decision[3:])) == [i, city["id"], -32, x, y, x-1, y, 0, x-1, y, 1]
        after = view(i)
        assert after["city"]["bombarded"]
        target = at(view(1-i), x, y)
        key = f"{1-i}-{victim['id']}"
        if i:
            assert target is None and key not in after["player"]["hostiles"]
        else:
            assert 0 < target["hp"] < victim["hp"]
            assert after["player"]["hostiles"][key][3] == target["hp"]
            assert not games[i].send(f"duel view bombard {x} {y}")
    print("Both cities spent one shot, with matching defender HP and removal", flush=True)


def test(stage, folder):
    seed = Path("seed/saves/Probe.Civ5Save")
    (folder / seed).parent.mkdir(parents=True)
    shutil.copyfile(stage / "baseline.json", folder / "baseline.json")
    env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    with Siege(stage.parent, DLL, folder / "prepare", stage / seed, env, "duel") as scene:
        assert scene.send("duel bombard fixture")
        shutil.copyfile(scene.send("save"), folder / seed)
    with Peer(stage.parent, DLL, folder / "stale", folder / seed, env, "duel") as game:
        a = game.send("duel view 0")
        b = game.send("duel view 1")
        target = at(a, 28, 19)
        attack = f"0 1 {b['city']['id']} -32 28 19 {target['id']} 0"
        move = f"0 0 {target['id']} 0 29 19 0 0"
        only, = game.send(f"duel judge 1 {move} {attack}")["accepted"]
        assert only[:7] == [0, target["id"], 0, 29, 19, 29, 19]
        assert not game.send("duel view 1")["city"]["bombarded"]
        worker, = [u for u in game.send("duel view 0")["player"]["units"] if u["type"] == "UNIT_WORKER"]
        assert (worker["x"], worker["y"]) == (28, 19)
        victim = at(b, 7, 10)
        assert not game.send(f"duel judge 2 0 0 {a['city']['id']} -32 28 19 0 0")["accepted"]
        assert not game.send(f"duel judge 3 0 1 {b['city']['id']} -32 7 10 0 0")["accepted"]
        shot = f"0 0 {a['city']['id']} -32 7 10 {victim['id']} 0"
        assert game.send(f"duel judge 4 {shot}")["accepted"]
        assert not game.send(f"duel judge 5 {shot}")["accepted"]

    subprocess.check_call([sys.executable, "-B", Path(__file__).with_name("local_launcher.py"),
                           "--stage", folder, "--dedicated", Path(__file__).stem])
    run, = folder.glob("live-games-*")
    report = json.loads((run / "results.json").read_bytes())
    with Peer(stage.parent, DLL, folder / "replay", folder / seed, env, "duel") as game:
        for entry in report["decisions"]:
            game.duel_order(entry["receipts"][0]["command"], 0, False)
            game.send("duel state")
        for i in (0, 1):
            assert game.send(f"duel view {i}") == report["views"][i]
    print("Earlier escape prevented the shot, and consumed attacks stayed spent after replay", flush=True)


if __name__ == "__main__":
    if os.getenv("CHM_TEST_LOCAL_PORT_0"):
        play(arguments(__doc__), bombard, Player, assigned=True)
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--stage", type=Path, required=True)
        stage = parser.parse_args().stage.resolve()
        with TemporaryDirectory(prefix="bombard-", dir=stage.parent) as tmp:
            test(stage, Path(tmp))
