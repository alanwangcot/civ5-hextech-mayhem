# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""A hidden difference in how Civ V rates people for a human player must not move the shared random numbers.

    python hidden_ratings_test.py WORK SAVE [TURNS]

Two copies load the same save of a match. In one of them the players' hidden opinions of each other are changed.
Both play the same turns and must stay equal.
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
import tempfile

import peer
from peer import Peer
from run import DLL
from watch_copy import WORLD, differences

CHANGE = """
do
    local before = DuelRequest
    function DuelRequest(text, state)
        if text ~= "duel view upset" then return before(text, state) end
        local n = 0
        for a = 0, 7 do for b = 0, 7 do
            if a ~= b and Players[a]:IsAlive() and Players[b]:IsAlive() and Teams[Players[a]:GetTeam()]:IsHasMet(Players[b]:GetTeam()) then
                Players[a]:DoForceDenounce(b)
                n = n + 1
            end
        end end
        return tostring(n)
    end
end
"""


def main(work, save, turns=4):
    work, save = Path(work).resolve(), Path(save).resolve()
    write = peer.write_script

    def script(folder, scenario):
        write(folder, scenario)
        with (folder / "peer.lua").open("ab") as lua:
            lua.write((WORLD + CHANGE).encode())
    peer.write_script = script
    run = Path(tempfile.mkdtemp(prefix="hidden-", dir=work))
    env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    with ThreadPoolExecutor(2) as pool:
        games = list(pool.map(lambda name: Peer(work, DLL, run / name, save, env, "duel"), ("one", "other")))
        try:
            print("Pairs changed:", games[1].send("duel view upset"), flush=True)
            seats = [seat for seat, alive in enumerate(games[0].send("duel view alive")) if alive]
            for _ in range(int(turns)):
                turn = games[0].send("state")["turn"]

                def play(game):
                    for seat in seats:
                        game.duel_order(f"duel complete {seat}", turn, seat == seats[-1])
                    return game.send("rng mark")["seed"], game.send("duel view world")
                (seed, world), (other, theirs) = pool.map(play, games)
                print(f"Turn {turn + 1}: random numbers {seed} and {other}, worlds equal: {world == theirs}", flush=True)
                assert seed == other, "A hidden rating moved the random numbers"
                assert world == theirs, differences(world, theirs)
        finally:
            for game in games:
                game.__exit__(None, None, None)
    print("PASS hidden ratings leave the random numbers alone")


if __name__ == "__main__":
    main(*sys.argv[1:])
