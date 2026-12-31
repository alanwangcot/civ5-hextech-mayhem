# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""With the World Congress off its founding still introduces the players, once and on Civ V's own conditions.

    python congress_test.py WORK RUN

The same three-player game runs with and without the option, up to and past the founding.
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys

from peer import Peer, QUICK_DUEL

ROOT = Path(__file__).resolve().parents[2]
DLL = ROOT / "build/mp-probe/CvGameCore_Expansion2.dll"
SCRIPT = """
do
    local before = DuelRequest
    local function press(seat) Teams[Players[seat]:GetTeam()]:SetHasTech(GameInfoTypes.TECH_PRINTING_PRESS, true) end
    function DuelRequest(text, state)
        if text == "duel congress cities" then
            for seat = 0, 2 do
                for unit in Players[seat]:Units() do
                    if unit:IsFound() then Players[seat]:Found(unit:GetX(), unit:GetY()) break end
                end
                assert(Players[seat]:GetCapitalCity())
            end
            -- The second player knows both others, who don't know each other. Only the third can print.
            Teams[1]:Meet(0, true)
            Teams[1]:Meet(2, true)
            press(2)
            return "true"
        elseif text == "duel congress press" then
            press(1)
            return "true"
        elseif text == "duel congress hide" then
            Players[0]:GetCapitalCity():Plot():SetRevealed(2, false)
            return "true"
        elseif text == "duel view congress" then
            local rows = {}
            for a = 0, 2 do
                for b = 0, 2 do
                    if a ~= b then
                        rows[#rows+1] = string.format("[%d,%d,%s,%s]", a, b, tostring(Teams[a]:IsHasMet(b)),
                            tostring(Players[b]:GetCapitalCity():Plot():IsRevealed(a, false)))
                    end
                end
            end
            return string.format('{"off":%s,"leagues":%d,"pairs":[%s]}', tostring(Game.IsOption("GAMEOPTION_NO_LEAGUES")),
                Game.GetNumActiveLeagues(), table.concat(rows, ","))
        end
        return before(text, state)
    end
end
"""


class Game(Peer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write(SCRIPT)
        super()._launch(args, settings)


def play(work, run, off):
    spec = dict(QUICK_DUEL, slots=[dict(slot=i, civ=f"CIVILIZATION_{civ}") for i, civ in enumerate(("CARTHAGE", "ROME", "EGYPT"))],
                majors=3, minorCivs=[], cityStates=0, gameOptions={"GAMEOPTION_NO_LEAGUES": off})
    with Game(work, DLL, run / f"seed{off}", scenario="duel", spec=spec, paired=True) as game:
        while not game.send("duel view setup"):
            game.send("state")
        assert game.send("duel congress cities")
        save = game.send("save")
    with Game(work, DLL, run / f"match{off}", save, dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server"), "duel") as game:
        turn = game.send("state")["turn"]

        def turns():
            nonlocal turn
            for seat in range(3):
                assert game.duel_order(f"duel complete {seat}", turn, seat == 2) is None
            turn += 1
            view = game.send("duel view congress")
            assert view["off"] == bool(off)
            return view["leagues"], {(a, b): (met, seen) for a, b, met, seen in view["pairs"]}

        # Printing Press alone is not enough, and neither is knowing everyone.
        leagues, pairs = turns()
        assert not leagues and not pairs[0, 2][0] and not pairs[0, 2][1], pairs
        assert game.send("duel congress press")
        leagues, pairs = turns()
        assert leagues == (not off) and all(met and seen for met, seen in pairs.values()), (leagues, pairs)
        # It happens once. The plot of a capital is not uncovered again on a later turn.
        assert game.send("duel congress hide")
        leagues, pairs = turns()
        assert leagues == (not off) and pairs[2, 0] == (True, False), (leagues, pairs)
    return "off" if off else "on"


if __name__ == "__main__":
    work, run = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    with ThreadPoolExecutor(2) as pool:
        for result in pool.map(lambda off: play(work, run, off), (1, 0)):
            print("World Congress", result, "passed", flush=True)
