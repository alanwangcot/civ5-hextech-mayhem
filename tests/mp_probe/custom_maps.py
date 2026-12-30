#!/usr/bin/env python3
# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Create real maps from custom room settings on Linux and read the settings back from the game.

    python3 tests/mp_probe/custom_maps.py PAYLOAD all          # every map on the smallest size
    python3 tests/mp_probe/custom_maps.py PAYLOAD Oval Terra   # some maps
    python3 tests/mp_probe/custom_maps.py PAYLOAD rules        # other settings, saved and loaded again

PAYLOAD is an unpacked game package. CHM_PLAYERS fills more seats with computers to try larger maps.
"""
from contextlib import closing
import json
import os
from pathlib import Path
import random
import sqlite3
import sys
from tempfile import TemporaryDirectory
from time import monotonic
import traceback

ROOT = Path(__file__).resolve().parents[2]
PAYLOAD = Path(sys.argv[1]).resolve()
sys.path[:0] = [str(PAYLOAD), str(ROOT / "server/multiplayer"), str(ROOT / "server/web")]
import custom
from game_setup import maps, request
import new_match
from wine_worker import command, new_game

CIVS = ["CIVILIZATION_ROME", "CIVILIZATION_EGYPT"]
REPORT = """
do
    local before = DuelRequest
    function DuelRequest(text, state)
        if text ~= "duel made" then return before(text, state) end
        local rules, wins, starts, states, camps, ruins, land = {}, {}, {}, 0, 0, 0, 0
        for row in GameInfo.GameOptions() do
            if Game.IsOption(row.Type) then rules[#rules+1] = '"' .. row.Type .. '"' end
        end
        for row in GameInfo.Victories() do
            if Game.IsVictoryValid(row.ID) then wins[#wins+1] = '"' .. row.Type .. '"' end
        end
        for i = 0, GameDefines.MAX_CIV_PLAYERS - 1 do
            local p = Players[i]
            if p and p:IsAlive() and not p:IsBarbarian() then
                if p:IsMinorCiv() then states = states + 1 else
                    local plot = p:GetStartingPlot()
                    starts[#starts+1] = plot and string.format("[%d,%d]", plot:GetX(), plot:GetY()) or "null"
                end
            end
        end
        for i = 0, Map.GetNumPlots() - 1 do
            local plot = Map.GetPlotByIndex(i)
            if not plot:IsWater() then land = land + 1 end
            local what = plot:GetImprovementType()
            if what == GameInfoTypes.IMPROVEMENT_BARBARIAN_CAMP then camps = camps + 1 end
            if what == GameInfoTypes.IMPROVEMENT_GOODY_HUT then ruins = ruins + 1 end
        end
        local w, h = Map.GetGridSize()
        return string.format('{"map":%q,"world":%q,"speed":%q,"era":%q,"rules":[%s],"wins":[%s],"starts":[%s],"states":%d,"camps":%d,"ruins":%d,"grid":[%d,%d],"land":%d,"turns":%d}',
            (PreGame and PreGame.GetMapScript() or ""):gsub("\\\\", "/"), GameInfo.Worlds[Map.GetWorldSize()].Type,
            GameInfo.GameSpeeds[Game.GetGameSpeedType()].Type, GameInfo.Eras[Game.GetStartEra()].Type,
            table.concat(rules, ","), table.concat(wins, ","), table.concat(starts, ","), states, camps, ruins, w, h,
            math.floor(land * 100 / Map.GetNumPlots()), Game.GetMaxTurns())
    end
end
"""


class Maker(new_match.WinePeer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write(REPORT)
        super()._launch(args, settings)


def make(settings, *, again=False):
    """Create one map. With again, also save and load it like the match server."""
    from peer import Peer
    settings = custom.settings(settings, 2)
    started = monotonic()
    spec, resolved = request(PAYLOAD / "Civ5DebugDatabase.db", CIVS, settings)
    for slot in resolved["slots"][2:int(os.getenv("CHM_PLAYERS", "2"))]:
        slot["status"] = "computer"
        resolved["majors"] += 1
    with TemporaryDirectory(prefix="custom-") as tmp:
        tmp = Path(tmp)
        (tmp / "spec.json").write_text(json.dumps(resolved), encoding="utf-8")
        made = {}

        def create():
            made["game"] = Maker(tmp / "seed", lambda run: new_game(PAYLOAD, run, tmp / "spec.json"), {},
                                 new_match.victories(resolved))
            return made["game"]

        if again:
            opening = new_match.opening((PAYLOAD / "build-id.txt").read_text().strip(), spec, create,
                                        lambda save: Maker(tmp / "check", lambda run: command(PAYLOAD, run, save),
                                                           dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")))
            with Maker(tmp / "read", lambda run: command(PAYLOAD, run, opening[0]),
                       dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")) as game:
                got = game.send("duel made")
        else:
            with create() as game:
                got = game.send("duel made")
    check(settings, resolved, got)
    return dict(got, seconds=round(monotonic() - started, 1))


def check(settings, resolved, got):
    if got["map"]:
        assert got["map"] == resolved["map"]["file"].replace("\\", "/"), got
    for name in ("world", "speed", "era"):
        assert got[name] == settings[name], (name, got)
    asked = {name for name, option in resolved["gameOptions"].items() if option["value"]}
    # The server's own scripts always switch these on. See custom.py.
    if custom.SETUP["eras"][settings["era"]]["noReligion"]:
        asked.add("GAMEOPTION_NO_RELIGION")  # The game adds this itself.
    assert set(got["rules"]) == asked | set(custom.ALWAYS), (asked, got)
    assert set(got["wins"]) == set(settings["victories"]), got
    players = resolved["majors"]
    assert len(got["starts"]) == players and None not in got["starts"] and len(set(map(tuple, got["starts"]))) == players, got
    # The map scripts themselves drop city-states that have no room.
    assert got["states"] <= resolved["cityStates"], got
    if "GAMEOPTION_NO_GOODY_HUTS" in asked:
        assert not got["ruins"], got


def main():
    names = sys.argv[2:]
    base = custom.defaults(2)
    if names == ["rules"]:
        cases = [
            dict(base, map="Archipelago", options=custom.options("Archipelago"), world="WORLDSIZE_TINY", speed="GAMESPEED_STANDARD",
                 era="ERA_MEDIEVAL", difficulty="HANDICAP_PRINCE", cityStates=5, barbarians="raging",
                 victories=["VICTORY_TIME", "VICTORY_DOMINATION"], turns=120, rules=["GAMEOPTION_NO_GOODY_HUTS"]),
            dict(base, map="Four_Corners", options=custom.options("Four_Corners"), world="WORLDSIZE_SMALL", speed="GAMESPEED_MARATHON",
                 timer=90, era="ERA_FUTURE", cityStates=None, barbarians="none", victories=[], rules=sorted(custom.SETUP["rules"])),
        ]
    else:
        with closing(sqlite3.connect(f"file:{PAYLOAD / 'Civ5DebugDatabase.db'}?mode=ro", uri=True)) as db:
            known = maps(db)
        names = sorted(custom.SETUP["maps"]) if names == ["all"] else names
        assert set(names) <= known.keys(), set(names) - known.keys()
        world = os.getenv("CHM_WORLD", base["world"])
        # Any listed option value may be chosen, so try a different mix on every run.
        cases = [dict(base, map=name, world=world, cityStates=None, barbarians="normal", options={
            option: int(random.choice(list(row["values"]))) for option, row in custom.SETUP["maps"][name]["options"].items()})
                 for name in names]
    failed = 0
    for case in cases:
        try:
            print("OK  ", case["map"], case["options"], json.dumps(make(case, again=names == ["rules"])), flush=True)
        except Exception as error:
            failed += 1
            print("FAIL", case["map"], case["options"], repr(error)[:600], flush=True)
            traceback.print_exc()
    print(f"{len(cases) - failed} of {len(cases)} maps", flush=True)
    return bool(failed)


if __name__ == "__main__":
    raise SystemExit(main())
