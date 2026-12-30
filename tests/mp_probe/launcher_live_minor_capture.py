# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Use --stage with a fresh Quick Duel. Capture one actual city-state and recover its Puppet decision."""
import argparse
from functools import partial
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from launcher_live import play
from launcher_live_capture import Player, city
from launcher_live_opening import collect
from online import arguments
from peer import Peer
from run import DLL


class Scene(Peer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write("""
do
local before = DuelRequest
local function land(p)
    return p and not p:IsWater() and not p:IsImpassable() and not p:IsMountain()
        and not p:IsCity() and not p:IsUnit() and not p:IsGoody(-1) and not p:HasBarbarianCamp()
end
local function nextTo(p, d) return Map.PlotDirection(p:GetX(), p:GetY(), d % 6) end
local function positions(c)
    for d = 0, 5 do
        local a, s = nextTo(c, d), nextTo(c, d+1)
        if land(a) and land(s) then
            for f = 0, 5 do
                local g = nextTo(a, f)
                if land(g) and g:GetPlotIndex() ~= s:GetPlotIndex() then return a, s, g end
            end
        end
    end
end
function DuelRequest(text, state)
    if text ~= "duel settle minor" and text ~= "duel minor fixture" then return before(text, state) end
    for i = GameDefines.MAX_MAJOR_CIVS, GameDefines.MAX_CIV_PLAYERS-1 do
        local p = Players[i]
        if p:IsAlive() and p:IsMinorCiv() then
            local c = p:GetCapitalCity()
            if text == "duel settle minor" then
                local start = c or p:GetStartingPlot()
                if start and positions(start) then
                    if c then return "true" end
                    assert(p:InitCity(start:GetX(), start:GetY()))
                    for u in p:Units() do
                        if u:GetUnitType() == GameInfoTypes.UNIT_SETTLER then u:Kill(false, -1) end
                    end
                    return "true"
                end
            elseif c and c:GetGameTurnAcquired() < Game.GetGameTurn() then
                local a, s, g = positions(c)
                if a then
                    Teams[0]:Meet(p:GetTeam(), true)
                    assert(Teams[0]:CanDeclareWar(p:GetTeam()))
                    c:SetPopulation(4, true)
                    c:SetDamage(c:GetMaxHitPoints()-1)
                    local archer = Players[0]:InitUnit(GameInfoTypes.UNIT_ARCHER, a:GetX(), a:GetY())
                    local spear = Players[0]:InitUnit(GameInfoTypes.UNIT_SPEARMAN, s:GetX(), s:GetY())
                    local guard = p:InitUnit(GameInfoTypes.UNIT_WARRIOR, g:GetX(), g:GetY())
                    guard:SetDamage(guard:GetMaxHitPoints()-1, -1)
                    return string.format('{"minor":%d,"team":%d,"id":%d,"city":[%d,%d],"guard":[%d,%d,%d],"archer":%d,"spear":%d}',
                        i, p:GetTeam(), c:GetID(), c:GetX(), c:GetY(), guard:GetID(), g:GetX(), g:GetY(), archer:GetID(), spear:GetID())
                end
            end
        end
    end
    error("No city-state with free land for combat")
end
end
""")
        super()._launch(args, settings)


class Client(Player):
    def _launch(self, args, settings):
        # Inspect the casualty inside each disposable SDK game, without changing shared visibility.
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write("""
do
local before = DuelRequest
function DuelRequest(text, state)
    local declare = text:match("^duel view declare (%d+)$")
    if declare then
        assert(Game.ChmProbeSubmitWar(tonumber(declare)))
        return "[" .. table.concat({Game.ChmProbeOrder(Game.GetActivePlayer())}, ",") .. "]"
    end
    local owner, guard, target = text:match("^duel view drift (%d+) (%d+) (%d+)$")
    if owner then
        local p = Players[tonumber(owner)]
        local unit, city = p:GetUnitByID(tonumber(guard)), p:GetCityByID(tonumber(target))
        unit:SetDamage(unit:GetDamage() - 1, -1)
        city:SetDamage(city:GetDamage() - 2)
        return string.format("[%d,%d]", unit:GetCurrHitPoints(), city:GetMaxHitPoints() - city:GetDamage())
    end
    local minor, id, x, y = text:match("^duel view guard (%d+) (%d+) (%d+) (%d+)$")
    if not minor then return before(text, state) end
    local unit = Players[tonumber(minor)]:GetUnitByID(tonumber(id))
    local c = Map.GetPlot(tonumber(x), tonumber(y)):GetPlotCity()
    return string.format("[%d,%d,%d,%s]", unit and not unit:IsDead() and not unit:IsDelayedDeath() and unit:GetCurrHitPoints() or -1,
        c:GetOwner(), c:GetOriginalOwner(), tostring(c:IsPuppet()))
end
end
""")
        super()._launch(args, settings)


def capture(scene, games, receipt, report, outage):
    minor, team = scene["minor"], scene["team"]
    x, y = scene["city"]
    guard, gx, gy = scene["guard"]
    view = lambda: games[0].send("duel view 0")

    def verify(hp, owner, puppet=False):
        for game in games:
            assert game.send(f"duel view guard {minor} {guard} {x} {y}") == [hp, owner, minor, puppet]

    def attack(actor, mission, tx, ty, victim=0):
        gesture = "fire" if mission == 19 else "click"
        order = [0, actor, mission, tx, ty]
        click = games[0].send(f"duel {gesture} {actor} {tx} {ty}")
        assert click == dict(sent=0, order=[1, *order, victim, 0]), click
        step = collect(receipt, report).split()
        assert step[:2] == ["duel", "steps"] and len(step) == 14 and list(map(int, step[3:8])) == order, step
        if mission == -22:
            assert list(map(int, step[8:10])) == [tx, ty]

    guard_key, city_key = f"{minor}-{guard}", f"{minor}-{scene['id']}"
    verify(1, minor)
    before = view()
    assert guard_key not in before["player"]["hostiles"] and city_key not in before.get("enemyCities", {})
    assert games[0].send(f"duel view declare {team}") == [1, 0, -18, team, 0, 0, 0, 0]
    assert collect(receipt, report) == f"duel war 0 {team}"
    verify(1, minor)
    revealed = view()
    assert revealed["player"]["hostiles"][guard_key][:4] == ["UNIT_WARRIOR", gx, gy, 1]
    assert revealed["enemyCities"][city_key][:3] == [x, y, 1]
    # On just one client the guard and the capital disagree at the same time.
    assert games[0].send(f"duel view drift {minor} {guard} {scene['id']}") == [2, 3]
    note = receipt(0, during=True)
    assert note["correction"] == "opponent,cityHp" and note["settled"] == len(report["decisions"]), note
    assert view() == revealed
    verify(1, minor)
    attack(scene["archer"], 19, gx, gy, guard)
    verify(-1, minor)
    cleared = view()
    assert guard_key not in cleared["player"]["hostiles"] and cleared["enemyCities"][city_key][:3] == [x, y, 1]
    gold = cleared["gold100"]
    attack(scene["spear"], -22, x, y)
    verify(-1, 0)
    won = view()
    town = city(won, x, y)
    assert town["capture"] and town["occupied"] and not town["puppet"] and won["gold100"] > gold, town
    uid = town["id"]
    assert games[0].send(f"duel view capture {uid} puppet") == [1, 0, -28, uid, 1, 0, 0, 0]
    assert collect(receipt, report) == f"duel capture 0 {uid} puppet"
    settled = report["initialSequence"] + len(report["decisions"])
    assert all(len(r) == 1 and r[0]["joined"] == settled for r in report["recoveries"]), report["recoveries"]
    verify(-1, 0, True)
    final = view()
    assert not city(final, x, y)["capture"] and final["gold100"] == won["gold100"]
    assert city_key not in final.get("enemyCities", {}) and guard_key not in final["player"]["hostiles"]
    print("City-state", minor, "gold100 before, captured, restored", gold, won["gold100"], final["gold100"])


def settle(game):
    for i in (0, 1):
        hand = game.send(f"duel view {i}")["player"]["draft"]
        game.duel_order(f"duel draft {i} pick 1 {2-i} {hand['revision']}", 0, False)
    game.duel_order("duel prepare", 0, False)
    assert game.send("duel settle minor")
    # The SDK scales plunder to zero on the founding turn.
    game.duel_order("duel complete 0", 0, False)
    game.duel_order("duel complete 1", 0, True)
    return game.send("duel minor fixture")


def test(stage, folder):
    seed = stage / "seed/saves/Probe.Civ5Save"
    with Scene(stage.parent, DLL, folder / "seed", seed, dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server"), "duel") as game:
        scene = settle(game)
        before = game.send("duel view 0")
        (folder / "baseline.json").write_text(json.dumps(game.send("state")))
        (folder / "battle.json").write_text(json.dumps(scene))
        game.send("save")
        guard, gx, gy = scene["guard"]
        x, y = scene["city"]
        archer, spear = scene["archer"], scene["spear"]
        assert not game.send(f"duel judge 1 1 0 {archer} 19 {gx} {gy} {guard} 0")["accepted"]
        assert not game.send(f"duel judge 2 1 0 {spear} -22 {x} {y} 0 0")["accepted"]
        assert game.send("duel view 0") == before
        game.duel_order(f"duel war 0 {scene['team']}", 1, False)
        ally = next(u for u in before["player"]["units"] if u["id"] == spear)
        assert not game.send(f"duel judge 3 1 0 {archer} 19 {ally['x']} {ally['y']} {spear} 0")["accepted"]
        assert game.send(f"duel judge 4 1 0 {archer} 19 {gx} {gy} {guard} 0")["accepted"]

    subprocess.check_call([sys.executable, "-B", Path(__file__).with_name("local_launcher.py"),
                           "--stage", folder, "--dedicated", Path(__file__).stem],
                          env=dict(os.environ, CHM_TEST_OUTAGE="capture"))


if __name__ == "__main__":
    if os.getenv("CHM_TEST_LOCAL_PORT_0"):
        args = arguments(__doc__)
        scene = json.loads((args.stage / "battle.json").read_bytes())
        play(args, partial(capture, scene), Client, assigned=True, continuing=True)
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--stage", type=Path, required=True)
        stage = parser.parse_args().stage.resolve()
        with TemporaryDirectory(prefix="minor-capture-", dir=stage.parent) as tmp:
            test(stage, Path(tmp))
