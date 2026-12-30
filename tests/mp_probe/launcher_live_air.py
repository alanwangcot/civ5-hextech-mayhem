# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Use both map panels to rebase aircraft to a city and a carrier, intercept and strike a defended unit."""
import json
import os
from pathlib import Path
import sys
import tempfile

from join_ui import air_controls
from launcher_live import Network, play
from launcher_live_opening import collect
from launcher_live_turns import Player
from online import arguments
from run import DLL


def callbacks(game, eui):
    if eui:
        src = air_controls(eui).decode("utf-8-sig", "replace")
        start = src.index("function()", src.index("AssignInterfaceModeMessageHandler( row.ID,"))
        default = src[start:src.index("\n\t\tend)", start)] + "\nend\n"
        start = src.index("local function DoUnitRangeStrikeAttack()")
        strike = src[start:src.index("\nend", start)] + "\nend\n"
        return ("local interfaceModeMission = GameInfoTypes.MISSION_REBASE\nlocal Rebase = " +
                default + strike + "local AirStrike = DoUnitRangeStrikeAttack\n")
    src = (game / "Assets/DLC/Expansion2/UI/InGame/WorldView/WorldView.lua").read_text(encoding="utf-8-sig")
    start = src.index("function missionTypeLButtonUpHandler(")
    default = "local " + src[start:src.index("\nend", start)] + "\nend\n"
    start = src.index("function AirStrike(")
    strike = "local " + src[start:src.index("\nend", start)] + "\nend\n"
    return default + strike + "local Rebase = missionTypeLButtonUpHandler\n"


class Airforce(Player):
    def _launch(self, args, settings):
        game = Path(args[args.index("--game-dir")+1])
        eui = Path(os.environ["CHM_TEST_EUI"]) if self.run.name == "1" and os.getenv("CHM_TEST_EUI") else None
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
do
    local selected, x, y, mode
    local function GetMouseOverHex() return x, y end
    local function GetHeadSelectedUnit() return selected end
    local function SetInterfaceMode() end
    local function ClearRangeStrikeArrow() end
    local function noShift() return false end
    local GetPlot, DOMAIN_AIR = Map.GetPlot, DomainTypes.DOMAIN_AIR
    local GAMEMESSAGE_PUSH_MISSION = GameMessageTypes.GAMEMESSAGE_PUSH_MISSION
    local UIManager = {GetShift=noShift}
    local UI = {GetMouseOverHex=GetMouseOverHex, GetHeadSelectedUnit=GetHeadSelectedUnit, ShiftKeyDown=noShift,
                GetInterfaceMode=function() return mode end, SetInterfaceMode=SetInterfaceMode,
                CanDoInterfaceMode=function(id) return id == InterfaceModeTypes.INTERFACEMODE_REBASE end}
""" + callbacks(game, eui) + """
    local old = DuelRequest
    function DuelRequest(text, state)
        if text == "duel view airfields" then
            Teams[0]:Meet(1, true)
            Teams[0]:DeclareWar(1, false)
            local decks = {}
            for i = 0, 1 do
                local owner, a, b = Players[i], 11+i*6, 11+i*2
                local home = owner:GetCapitalCity()
                local city = assert(owner:InitCity(a, b))
                local plane = owner:InitUnit(GameInfoTypes.UNIT_FIGHTER, home:GetX(), home:GetY())
                assert(plane:CanRebaseAt(plane:GetPlot(), a, b), "Rebase "..i)
                local fighter = owner:InitUnit(GameInfoTypes.UNIT_FIGHTER, a, b)
                assert(fighter:CanAirPatrol(fighter:GetPlot()))
                local bomber = owner:InitUnit(GameInfoTypes.UNIT_BOMBER, a, b)
                local tx = a+1-2*i
                Players[1-i]:InitUnit(GameInfoTypes.UNIT_INFANTRY, tx, b)
                assert(bomber:CanRangeStrikeAt(tx, b), "Strike "..i)
                -- A carrier in range of the city, with open water beside it.
                local jet, free = owner:InitUnit(GameInfoTypes.UNIT_JET_FIGHTER, a, b)
                function free(plot)
                    return plot and plot:IsWater() and not plot:IsLake() and plot:GetFeatureType() < 0 and
                        plot:GetNumUnits() == 0 and plot:GetOwner() ~= 1-i
                end
                for n = 0, Map.GetNumPlots()-1 do
                    local sea = Map.GetPlotByIndex(n)
                    if not decks[i+1] and free(sea) and Map.PlotDistance(a, b, sea:GetX(), sea:GetY()) < 9 then
                        for direction = 0, 5 do
                            local goal = Map.PlotDirection(sea:GetX(), sea:GetY(), direction)
                            if not decks[i+1] and free(goal) then
                                owner:InitUnit(GameInfoTypes.UNIT_CARRIER, sea:GetX(), sea:GetY())
                                assert(jet:CanRebaseAt(jet:GetPlot(), sea:GetX(), sea:GetY()), "Carrier "..i)
                                decks[i+1] = string.format("[%d,%d]", goal:GetX(), goal:GetY())
                            end
                        end
                    end
                end
                assert(decks[i+1], "No water in range")
            end
            return string.format('{"width":%d,"decks":[%s]}', Map.GetGridSize(), table.concat(decks, ","))
        end
        local seat, aboard = text:match("^duel view tile ([01]) (%d+)$")
        if seat then
            local unit = Players[tonumber(seat)]:GetUnitByID(tonumber(aboard))
            return string.format("[%d,%d]", unit:GetX(), unit:GetY())
        end
        local action, id, col, row = text:match("^duel view flight (%a+) (%d+) (%d+) (%d+)$")
        if not action then return old(text, state) end
        assert(ProbeSelect(tonumber(id)))
        selected = Players[Game.GetActivePlayer()]:GetUnitByID(tonumber(id))
        x, y = tonumber(col), tonumber(row)
        if action == "rebase" then
            mode = InterfaceModeTypes.INTERFACEMODE_REBASE
            assert(Rebase())
        else
            mode = InterfaceModeTypes.INTERFACEMODE_AIRSTRIKE
            assert(AirStrike())
        end
        assert(ProbeNativeSends() == 0)
        return "[" .. table.concat({Game.ChmProbeOrder(Game.GetActivePlayer())}, ",") .. "]"
    end
end
""")
        super()._launch(args, settings)


def plane(view, kind, city):
    return next(u for u in view["player"]["units"] if u["type"] == "UNIT_"+kind
                and (u["x"], u["y"]) == (city["x"], city["y"]))


def tile(city):
    return WIDTH*city["y"] + city["x"]


def prepare(stage):
    global WIDTH
    folder = Path(tempfile.mkdtemp(prefix="air-", dir=stage.parent))
    with Airforce(stage.parent, DLL, folder / "seed", stage / "seed/saves/Probe.Civ5Save",
                  dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server"), "duel") as game:
        for i in (0, 1):
            hand = game.send(f"duel view {i}")["player"]["draft"]
            game.duel_order(f"duel draft {i} pick {hand['round']} {2-i} {hand['revision']}", 0, False)
        game.duel_order("duel prepare", 0, False)
        (folder / "decks.json").write_text(json.dumps(scene := game.send("duel view airfields")))
        WIDTH = scene["width"]
        (folder / "baseline.json").write_text(json.dumps(game.send("state")))
        game.send("save")

        a, b = [game.send(f"duel view {i}") for i in (0, 1)]
        home, city, enemy = a["city"], a["otherCities"][0], b["otherCities"][0]
        uid = plane(a, "FIGHTER", home)["id"]
        bomber = plane(a, "BOMBER", city)["id"]
        for origin, dest, target in ((tile(home)+1, tile(city), city["id"]), (tile(home), tile(city), city["id"]+1),
                                     (tile(home), tile(enemy), enemy["id"]), (tile(home), tile(city)+1, city["id"])):
            assert not game.send(f"duel rebase 0 {uid} {origin} {dest} {target}")
        assert not game.send(f"duel stance 0 {bomber} 12 11 11")
        assert game.send("duel view 0") == a
        victim = next(u for u in b["player"]["units"] if u["type"] == "UNIT_INFANTRY")
        assert not game.send(f"duel judge 1 0 0 {bomber} -22 12 11 {victim['id']+1} 0")["accepted"]
    return folder


def exercise(games, receipt, report, outage):
    global WIDTH
    WIDTH, decks = json.loads((games[0].run.parents[1] / "decks.json").read_text()).values()

    def view(i):
        return games[i].send(f"duel view {i}")

    def unit(i, uid):
        return next((u for u in view(i)["player"]["units"] if u["id"] == uid), None)

    for i, game in enumerate(games):
        before = view(i)
        home, city = before["city"], before["otherCities"][0]
        uid = plane(before, "FIGHTER", home)["id"]
        patrol = plane(before, "FIGHTER", city)["id"]
        x, y = city["x"], city["y"]
        click = game.send(f"duel view flight rebase {uid} {x} {y}")
        assert click == [0, i, -59, uid, tile(home), tile(city), city["id"], 0], click
        assert collect(receipt, report) == f"duel rebase {i} {uid} {tile(home)} {tile(city)} {city['id']}"
        current = unit(i, uid)
        assert (current["x"], current["y"], current["moves"]) == (x, y, 0)
        click = game.send(f"duel view posture {patrol} MISSION_AIRPATROL")
        assert click == dict(sent=0, order=[0, i, patrol, 12, x, y, 0, 0]), click
        assert collect(receipt, report) == f"duel stance {i} {patrol} 12 {x} {y}"
        assert unit(i, patrol)["intercept"] and not unit(i, patrol)["outOfInterceptions"]
    if outage == "rebase":
        assert all(len(rows) == 1 and rows[0]["joined"] == 1 for rows in report["recoveries"])

    for i, game in enumerate(games):
        # The carrier takes a jet from the city along to its next tile.
        before = view(i)
        city, ship = before["otherCities"][0], next(u for u in before["player"]["units"] if u["type"] == "UNIT_CARRIER")
        jet = plane(before, "JET_FIGHTER", city)["id"]
        click = game.send("duel view flight rebase {} {x} {y}".format(jet, **ship))
        assert click == [0, i, -59, jet, tile(city), tile(ship), 0, 0], click
        assert collect(receipt, report) == f"duel rebase {i} {jet} {tile(city)} {tile(ship)} 0"
        assert game.send("duel push {} {} {}".format(ship["id"], *decks[i]))["order"]
        assert collect(receipt, report).startswith("duel steps ")
        for other in games:
            tiles = [other.send(f"duel view tile {i} {uid}") for uid in (ship["id"], jet)]
            assert tiles == [decks[i]]*2, (decks[i], tiles)

    for i, game in enumerate(games):
        before = view(i)
        city = before["otherCities"][0]
        uid = plane(before, "BOMBER", city)["id"]
        fighter = next(u for u in view(1-i)["player"]["units"] if u.get("intercept"))
        if i:
            # Wake the other patrol so the second run has no interception.
            click = games[0].send(f"duel view posture {fighter['id']} COMMAND_WAKE")
            assert click["order"][2:4] == [-15, fighter["id"]], click
            assert collect(receipt, report) == "duel wake 0 {id} {x} {y}".format(**fighter)
        victim = next(u for u in view(1-i)["player"]["units"] if u["type"] == "UNIT_INFANTRY")
        x, y = victim["x"], victim["y"]
        click = game.send(f"duel view flight attack {uid} {x} {y}")
        assert click == [0, i, uid, -22, x, y, victim["id"], 0], click
        command = collect(receipt, report).split()
        assert command[:2] == ["duel", "steps"] and list(map(int, command[3:8])) == [i, uid, -22, x, y], command
        bomber, target = unit(i, uid), unit(1-i, victim["id"])
        fighter = unit(1-i, fighter["id"])
        print("Seat", i, "bomber", bomber, "target", target, "fighter", fighter, flush=True)
        assert target["hp"] < victim["hp"]
        if i:
            assert not fighter["intercept"] and not fighter["outOfInterceptions"] and not bomber["moves"]
        else:
            assert fighter["outOfInterceptions"] and bomber is None


def test(args):
    play(args, exercise, Airforce, assigned=True)
    stage = args.stage.resolve()
    run, = (r for r in stage.glob("live-games-*") if (r / "results.json").is_file())
    saved = json.loads((run / "results.json").read_bytes())["views"]
    for i in (0, 1):
        with tempfile.TemporaryDirectory(dir=stage) as tmp, Network(args, stage, Path(tmp), i, True) as link:
            assert link.event()["next"] == 12
            with Airforce(stage.parent, DLL, Path(tmp) / str(i), Path(tmp) / "Match.Civ5Save",
                          dict(CHM_TEST_LIVE_FRAMES="1"), "duel") as game:
                link.bind(game)
                view = game.send(f"duel view {i}")
                assert link.event()["joined"] == 11 and view == saved[i]
                print("Rejoined seat", i, "with the same aircraft, combat results and patrol")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        test(arguments(__doc__))
