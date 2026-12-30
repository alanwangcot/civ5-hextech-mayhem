# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Stage a coup in a city-state through the Espionage Overview. Both games and the server roll the same dice."""
import json
from pathlib import Path
import sys
import tempfile

from join_ui import espionage_input
from launcher_live import play, shared_opening
from launcher_live_espionage import Agents
from launcher_live_opening import collect
from launcher_retail import companion
from online import arguments
from peer import Peer
from research_live import seed
from run import DLL


class Rivals(Peer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
do
local old = DuelRequest
function DuelRequest(text, state)
    if text ~= "duel view court" then return old(text, state) end
    local id = GameDefines.MAX_MAJOR_CIVS
    while not Players[id]:GetCapitalCity() do id = id+1 end
    local minor = Players[id]
    Teams[0]:Meet(1, true)
    Teams[0]:SetCurrentEra(GameInfoTypes.ERA_RENAISSANCE)
    for i = 0, 1 do
        Teams[i]:Meet(minor:GetTeam(), true)
        minor:GetCapitalCity():Plot():SetRevealed(i, true)
        minor:ChangeMinorCivFriendshipWithMajor(i, 110 + 20 * i)
        Players[i]:SetFaith(-100)  -- No pantheon to choose in this test.
    end
    return string.format("[%d,%d,%d]", id, minor:GetAlly(), minor:GetCapitalCity():GetID())
end
end
""")
        super()._launch(args, settings)


def prepare(stage):
    folder = Path(tempfile.mkdtemp(prefix="coup-", dir=stage.parent))
    env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    with Rivals(stage.parent, DLL, folder / "seed", seed(stage, folder), env, "duel") as game:
        minor, ally, city = game.send("duel view court")
        assert ally == 1
        assert not game.send(f"duel coup 0 0 {minor} 1")  # Nobody is there yet.
        (folder / "minor.json").write_text(json.dumps([minor, city]))
        (folder / "baseline.json").write_text(json.dumps(game.send("state")))
        game.send("save")
    return folder


class Plotters(Agents):
    def _launch(self, args, settings):
        # The button's own confirmation, from the staged Espionage Overview.
        espionage_input(Path(args[args.index("--game-dir") + 1]), self.run)
        ui = (self.run / "EspionageOverview.lua").read_text(encoding="utf8")
        start = ui.index("local OnCoupClicked")
        button = ui[start:ui.index("if (city and Players[city:GetOwner()]:IsMinorCiv())", start)]
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
do
local Network = {SendStageCoup=function() error("Native coup escaped") end}
local box = setmetatable({}, {__index=function() return function() return 0, 0 end end})
local Controls = setmetatable({}, {__index=function() return box end})
local old = DuelRequest
function DuelRequest(text, state)
    if text ~= "duel view coup" then return old(text, state) end
    local seat = Game.GetActivePlayer()
    local v = Players[seat]:GetEspionageSpies()[1]
    local plot = Map.GetPlot(v.CityX, v.CityY)
    local city = plot and plot:GetPlotCity()
    if not city or not Players[seat]:CanSpyStageCoup(v.AgentID) then return "[]" end
    local g_ConfirmAction, g_DenyAction
""" + button + """
    OnCoupClicked()
    g_ConfirmAction()
    -- One stray local draw while the click is held, as in the nuclear strike test.
    Game.Rand(100, "Discarded local draw")
    return "[" .. table.concat({Game.ChmProbeOrder(seat)}, ",") .. "]"
end
end
""")
        super()._launch(args, settings)


def coups(games, receipt, report, outage, minor, city):
    def row(i):
        return next(r for r in games[i].send(f"duel view {i}")["cityStates"] if r[0] == minor)

    def spy(i):
        return games[i].send(f"duel view {i}")["agents"][0]

    def accept(expected):
        actual = collect(receipt, report)
        assert actual == expected, (actual, expected)

    for i in (0, 1):
        assert not games[i].send("duel view coup")
        click = games[i].send(f"duel view agent spy {minor} {city}")
        assert click == [0, i, -56, 0, minor, city, 0, 0], click
        accept(f"duel spy {i} 0 {minor} {city} 0")
    turn = 0
    while not spy(0)["state"].endswith("RIGGING_ELECTION"):
        for i, game in enumerate(games):
            for expected in companion(game, i, turn):
                accept(expected)
        turn += 1
        assert turn < 9
        shared_opening(turn, receipt, report)
    print("Turn", turn, spy(0)["state"], "influence", row(0)[2], row(1)[2], "ally", row(0)[3], flush=True)

    done = 0
    for i in (0, 1, 0, 1):
        ally = row(i)[3]
        click = games[i].send("duel view coup")
        if not click:
            assert ally == i or spy(i)["state"].endswith("DEAD"), (ally, spy(i))
            continue
        assert click == [turn, i, -84, 0, minor, ally, 0, 0], click
        accept(f"duel coup {i} 0 {minor} {ally}")
        dead = spy(i)["state"].endswith("DEAD")
        assert row(0)[3] == row(1)[3] == (ally if dead else i), (row(0), row(1))
        seeds = [game.send(f"duel view {n}")["seed"] for n, game in enumerate(games)]
        assert seeds[0] == seeds[1], seeds
        print("Seat", i, "failed and lost the spy" if dead else "is the new ally", row(0)[2], row(1)[2], flush=True)
        done += 1
    assert done
    for i, game in enumerate(games):
        for expected in companion(game, i, turn):
            accept(expected)
    shared_opening(turn+1, receipt, report)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        args = arguments(__doc__)
        minor, city = json.loads((args.stage / "minor.json").read_bytes())
        play(args, lambda *run: coups(*run, minor, city), Plotters, assigned=True)
