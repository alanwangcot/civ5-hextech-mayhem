# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Run directly with --stage to capture cities, reload a pending decision and exercise the BNW popup."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from join_ui import capture_popup
from launcher_live import play
from launcher_live_opening import collect
from online import arguments
from peer import Peer
from production_live import CityClient
from run import DLL


class CityScene(Peer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write("""
do
    local before = DuelRequest
    function DuelRequest(text, state)
        if text ~= "duel city fixture" then return before(text, state) end
        local team, other = Teams[Players[0]:GetTeam()], Players[1]:GetTeam()
        team:Meet(other, true)
        team:DeclareWar(other, false)
        assert(team:IsAtWar(other))
        local function town(owner, x, y, hp)
            local city = assert(Players[owner]:InitCity(x, y))
            city:SetPopulation(4, true)
            if hp then
                city:SetDamage(city:GetMaxHitPoints() - hp)
                Players[1-owner]:InitUnit(GameInfoTypes.UNIT_WARRIOR, x-1, y)
            end
        end
        town(0, 8, 8)
        town(1, 27, 14)
        town(1, 13, 11, 1)
        town(1, 28, 10, 10)
        town(0, 28, 19, 1)
        Players[0]:InitUnit(GameInfoTypes.UNIT_ARCHER, 29, 10)
        return "true"
    end
end
""")
        super()._launch(args, settings)


class Player(CityClient):
    def _launch(self, args, settings):
        game = Path(args[args.index("--game-dir")+1])
        with (self.run / "peer.lua").open("ab") as f:
            f.write(b"""
do
    local before = DuelRequest
    local PopupLayouts, ButtonPopupTypes = {}, {BUTTONPOPUP_CITY_CAPTURED=1}
    local Locale = {ConvertTextKey=function(k) return k end}
    local handlers, sent = {}, 0
    local function native() sent = sent+1 end
    local Network = {SendDoTask=native, SendLiberateMinor=native}
    local function SetPopupText() end
    local function AddButton(k, cb) handlers[k] = cb end
""")
            f.write(capture_popup(game))
            f.write(b"""
    function DuelRequest(text, state)
        local owner, target, hp = text:match("^duel view damage (%d+) (%d+) (%d+)$")
        if owner then
            local city = assert(Players[tonumber(owner)]:GetCityByID(tonumber(target)))
            city:SetDamage(city:GetMaxHitPoints() - tonumber(hp))
            return tostring(city:GetMaxHitPoints() - city:GetDamage())
        end
        local id, kind = text:match("^duel view capture (%d+) (%a+)$")
        if not id then return before(text, state) end
        handlers = {}
        -- A bought city-state has no previous owner. Data5 stays empty here,
        -- so a Liberate button can only come from the server rules.
        local bought = Players[Game.GetActivePlayer()]:GetCityByID(tonumber(id)):GetPreviousOwner() == -1
        PopupLayouts[1]({Data1=tonumber(id), Data2=0, Data3=0, Data4=0, Data5=-1, Option1=bought, Option2=not bought})
        local key = ({annex="ANNEX_CITY",puppet="PUPPET_CAPTURED_CITY",raze="RAZE_CAPTURED_CITY",liberate="LIBERATE_CITY"})[kind]
        assert((handlers.TXT_KEY_POPUP_LIBERATE_CITY ~= nil) == (kind == "liberate"))
        assert(handlers["TXT_KEY_POPUP_" .. key])()
        assert(sent == 0)
        return "[" .. table.concat({Game.ChmProbeOrder(Game.GetActivePlayer())}, ",") .. "]"
    end
end
""")
        super()._launch(args, settings)


def city(view, x, y):
    return next(c for c in view["otherCities"] if c["x"] == x and c["y"] == y)


def unit(view, x, y):
    return next(u for u in view["player"]["units"] if u["x"] == x and u["y"] == y)


def capture(games, receipt, report, outage):
    def view(i):
        return games[i].send(f"duel view {i}")

    def attack(i, x, y, shot=False):
        actor = unit(view(i), x, y)
        tx = x-1 if shot else x+1
        gesture = "fire" if shot else "click"
        click = games[i].send(f"duel {gesture} {actor['id']} {tx} {y}")
        order = [0, i, actor["id"], 19 if shot else -22, tx, y, 0, 0]
        assert click == dict(sent=0, order=order), click
        step = collect(receipt, report).split()
        assert step[:2] == ["duel", "steps"] and list(map(int, step[3:8])) == order[1:6], step
        assert list(map(int, step[8:10])) == [x if shot else tx, y], step

    def choose(i, x, y, kind):
        before = city(view(i), x, y)
        assert before["capture"] and before["occupied"] and before["resistance"] > 0, before
        assert before["owner"] == i and before["hp"] > 1 and before["population"] == 2
        uid = before["id"]
        action = ["annex", "puppet", "raze"].index(kind)
        click = games[i].send(f"duel view capture {uid} {kind}")
        assert click == [0, i, -28, uid, action, 0, 0, 0], click
        assert collect(receipt, report) == f"duel capture {i} {uid} {kind}"
        after = city(view(i), x, y)
        assert not after["capture"] and after["puppet"] == (kind == "puppet")
        assert (after["razing"] > 0) == (kind == "raze"), after
        assert any(r["city"] == uid for r in games[i].send("duel view production")) == (kind == "annex")
        return uid

    # Player 0 has reloaded while deciding. Player 1 acts independently.
    assert city(view(0), 13, 11)["capture"]
    attack(1, 27, 19)
    assert all(len(row) == 1 for row in report["recoveries"])
    annexed = choose(0, 13, 11, "annex")
    choose(1, 28, 19, "raze")
    assert games[0].send(f"duel view livepopup {annexed} train 1")
    assert collect(receipt, report) == f"duel produce 0 {annexed} train 1"
    assert city(view(0), 13, 11)["unit"] == 1
    victim = city(view(1), 28, 10)
    assert victim["hp"] == 10
    attack(0, 29, 10, True)
    assert city(view(1), 28, 10)["hp"] == 1
    assert view(0)["enemyCities"][f"1-{victim['id']}"] == [28, 10, 1, victim["maxHp"]]
    # The new shot stands. Restore the surviving city in either view before
    # a real melee order changes its owner, population and city ID.
    for i in (0, 1):
        before = view(i)
        assert games[i].send(f"duel view damage 1 {victim['id']} 40") == 40
        notice = receipt(i, during=True)
        assert notice["correction"] == "cityHp" and notice["settled"] == len(report["decisions"])
        assert view(i) == before
    attack(0, 27, 10)
    choose(0, 28, 10, "puppet")


def test(stage, folder):
    seed = Path("seed/saves/Probe.Civ5Save")
    (folder / seed).parent.mkdir(parents=True)
    shutil.copyfile(stage / "baseline.json", folder / "baseline.json")
    env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    with CityScene(stage.parent, DLL, folder / "prepare", stage / seed, env, "duel") as scene:
        assert scene.send("duel city fixture")
        original = scene.send("save")
    with Peer(stage.parent, DLL, folder / "server", original, env, "duel") as game:
        opening = game.send("duel view 0")
        assert not any(c["capture"] for c in [opening["city"], *opening["otherCities"]])
        actor = unit(opening, 12, 11)
        assert game.send(f"duel judge 1 0 0 {actor['id']} -22 13 11 0 0")["accepted"]
        game.send("duel state")
        captured = city(game.send("duel view 0"), 13, 11)
        assert captured["capture"]
        assert not game.send(f"duel capture 1 {captured['id']} annex")
        assert not game.send(f"duel capture 0 {opening['city']['id']} puppet")
        assert not game.send(f"duel view produce 0 {captured['id']} train 1")
        shutil.copyfile(game.send("save"), folder / seed)

    subprocess.check_call([sys.executable, "-B", Path(__file__).with_name("local_launcher.py"),
                           "--stage", folder, "--dedicated", Path(__file__).stem],
                          env=dict(os.environ, CHM_TEST_OUTAGE="step"))
    run, = folder.glob("live-games-*")
    report = json.loads((run / "results.json").read_bytes())
    for i, count in enumerate((2, 1)):
        host = json.loads((run / str(i) / "host-report.json").read_bytes())
        calls = host["stubCalls"]["calls"]
        assert sum(c["count"] for c in calls if c["method"] == "ICvUserInterface2::AddPopup") == count, i

    with Peer(stage.parent, DLL, folder / "replay", folder / seed, env, "duel") as game:
        assert city(game.send("duel view 0"), 13, 11) == captured
        for entry in report["decisions"]:
            command = entry["receipts"][0]["command"]
            game.duel_order(command, 0, False)
            if command.startswith("duel capture "):
                assert not game.send(command)
        for i, expected in enumerate(report["views"]):
            assert game.send(f"duel view {i}") == expected, i
        resolved = game.send("save")
    with Peer(stage.parent, DLL, folder / "resolved", resolved, env, "duel") as game:
        for i, expected in enumerate(report["views"]):
            assert game.send(f"duel view {i}")["otherCities"] == expected["otherCities"]
    print("Restored pending capture once per city, then replayed and reloaded the three decisions", flush=True)


if __name__ == "__main__":
    if os.getenv("CHM_TEST_LOCAL_PORT_0"):
        play(arguments(__doc__), capture, Player, assigned=True)
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--stage", type=Path, required=True)
        stage = parser.parse_args().stage.resolve()
        with TemporaryDirectory(prefix="capture-", dir=stage.parent) as tmp:
            test(stage, Path(tmp))
