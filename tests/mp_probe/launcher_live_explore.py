# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Explore through fog, encounter a mountain and continue a legal route next turn."""
from launcher_live import play
from launcher_live_bound import finish, press
from launcher_live_opening import OpeningClient, collect, opening
from online import arguments


class Explorer(OpeningClient):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write("""
do
    local before = DuelRequest
    function DuelRequest(text, state)
        local x, y = text:match("^duel terrain (%d+) (%d+)$")
        if not x then return before(text, state) end
        local plot = Map.GetPlot(tonumber(x), tonumber(y))
        local team = Players[Game.GetActivePlayer()]:GetTeam()
        if not plot:IsRevealed(team, false) then return '"unknown"' end
        if not plot:IsVisible(team, false) then return '"fog"' end
        return plot:IsMountain() and '"mountain"' or '"open"'
    end
end
""")
        super()._launch(args, settings)


def explore(games, receipt, report, outage):
    def warrior(i):
        player = games[i].send(f"duel view {i}")["player"]
        return next(u for u in player["units"] if u["type"] == "UNIT_WARRIOR")

    def click(i, x, y, expected):
        unit = warrior(i)
        uid = unit["id"]
        result = games[i].send(f"duel click {uid} {x} {y}")
        assert result == dict(sent=0, order=[1, i, uid, 0, x, y, 0, 0]), result
        step = list(map(int, collect(receipt, report).split()[3:]))
        assert step == [i, uid, 0, x, y, *expected, unit["x"], unit["y"], unit["moves"]], step
        assert warrior(i) == dict(unit, x=expected[0], y=expected[1], moves=expected[2])
        return uid

    opening(games, receipt, report, outage)
    finish(games, receipt, report, 0, 1, "city")
    assert games[0].send("duel terrain 4 5") == "unknown"
    click(0, 4, 5, (6, 7, 60))
    assert games[0].send("duel terrain 4 5") == "mountain"
    # The same goal is now known to be impassable. Decline a repeat
    # order without spending the remaining movement or losing the unit.
    stopped = warrior(0)
    assert games[0].send(f"duel click {stopped['id']} 4 5")["order"] == [1, 0, stopped["id"], 0, 4, 5, 0, 0]
    assert not collect(receipt, report).split()[3:] and warrior(0) == stopped
    click(0, 6, 6, (6, 6, 0))

    assert games[1].send("duel terrain 29 16") == "unknown"
    start = warrior(1)
    uid = click(1, 29, 16, (27, 15, -60))
    assert games[1].send("duel terrain 29 16") == "open"
    finish(games, receipt, report, 1, 0, "city")
    press(games[1])
    assert collect(receipt, report) == f"duel resume 2 1 {uid} 29 16 1 0"
    assert warrior(1) == dict(start, x=29, y=16, moves=0)
    assert collect(receipt, report) == "duel complete 1"


if __name__ == "__main__":
    play(arguments(__doc__), explore, Explorer, assigned=True)
