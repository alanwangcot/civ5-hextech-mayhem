# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Several players explore a map with city-states and barbarians. Every game must hold the same world.

Run it on a four-player stage with local_launcher.py --seats 4. CHM_TEST_TURNS sets the number of turns.
"""
from contextlib import ExitStack
import os
from pathlib import Path
from random import Random
import tempfile
from time import monotonic

import launcher_live_rules
from launcher_live_rules import RulesPlayer, Table
from online import arguments
from watch_copy import WORLD, differences


# Every tile a unit that can fight may step on or attack, with camps, ruins and barbarians.
STEPS = """
do
    local old = DuelRequest
    function DuelRequest(text, state)
        if text ~= "duel view steps" then return old(text, state) end
        local player, rows = Players[Game.GetActivePlayer()], {}
        for unit in player:Units() do
            for direction = 0, 5 do
                local p = unit:IsCombatUnit() and unit:CanMove() and not unit:IsEmbarked() and
                    Map.PlotDirection(unit:GetX(), unit:GetY(), direction)
                local other = p and p:IsVisible(player:GetTeam(), false) and p:GetNumUnits() > 0 and p:GetUnit(0)
                if p and not p:IsCity() and not p:IsWater() and unit:CanMoveThrough(p) and
                    (not other or other:GetOwner() == GameDefines.BARBARIAN_PLAYER) then
                    rows[#rows+1] = string.format("[%d,%d,%d]", unit:GetID(), p:GetX(), p:GetY())
                end
            end
        end
        return "[" .. table.concat(rows, ",") .. "]"
    end
end
"""


class Explorer(RulesPlayer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write(WORLD + STEPS)
        super()._launch(args, settings)


def wander(table, seat, random):
    """Up to three units walk one tile or fight. The server may refuse what has changed since the click."""
    game, moved = table.games[seat], set()
    while len(moved) < 3 and (steps := [step for step in game.send("duel view steps") if step[0] not in moved]):
        unit, x, y = random.choice(steps)
        moved.add(unit)
        if game.send(f"duel click {unit} {x} {y}")["order"]:
            assert table.collect().split()[1] in ("steps", "cancel")


def main():
    args = arguments(__doc__)
    args.stage = args.stage.resolve()
    turns, random = int(os.getenv("CHM_TEST_TURNS", "15")), Random(5)
    run = Path(tempfile.mkdtemp(prefix="crowd-", dir=args.stage))
    launcher_live_rules.RulesPlayer = Explorer  # The table opens one for each seat.
    with ExitStack() as stack:
        table = Table(args, stack, run)
        first = [table.join(seat)["turn"] for seat in table.seats][0]
        table.opening(first)
        began = monotonic()
        for turn in range(first, first + turns):
            for seat in table.seats:
                if turn > first:
                    wander(table, seat, random)
            table.play(turn)
            table.opening(turn + 1)
            worlds = [game.send("duel view world") for game in table.games]
            for seat, world in enumerate(worlds[1:], 1):
                assert world == worlds[0], (turn + 1, seat, differences(worlds[0], world))
        fixed = [check for checks in table.report["checks"] for check in checks if check["correction"]]
        others = {k: v.count("u,") for k, v in worlds[0].items() if k != "map"}
        steps = sum(row["receipts"][0]["command"].startswith("duel steps") for row in table.report["decisions"])
        print(f"{turns} turns, {len(table.report['decisions'])} orders with {steps} moves, {monotonic() - began:.0f} s. "
              f"Corrections {fixed}. Units of each player {others}", flush=True)
        assert not fixed and steps > turns


if __name__ == "__main__":
    main()
