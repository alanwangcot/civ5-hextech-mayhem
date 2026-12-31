# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""The server lets a player end the turn without a due policy only when the room allows Policy Saving.

    python policy_test.py WORK RUN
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
    function DuelRequest(text, state)
        if text == "duel policy setup" then
            for seat = 0, 1 do
                for unit in Players[seat]:Units() do
                    if unit:IsFound() then Players[seat]:Found(unit:GetX(), unit:GetY()) break end
                end
                for unit in Players[seat]:Units() do unit:Kill(false, -1) end
            end
            return "true"
        elseif text == "duel policy culture" then
            Players[0]:ChangeJONSCulture(Players[0]:GetNextPolicyCost())
            return "true"
        elseif text == "duel view policy" then
            local p, city = Players[0], Players[0]:GetCapitalCity()
            return string.format('{"saving":%s,"pending":%s,"culture":%d,"cost":%d,"city":%d,"monument":%d,"tech":%d,"branch":%d}',
                tostring(Game.IsOption("GAMEOPTION_POLICY_SAVING")), tostring(Game.ChmProbePolicyPending(0)), p:GetJONSCulture(),
                p:GetNextPolicyCost(), city:GetID(), GameInfoTypes.BUILDING_MONUMENT, GameInfoTypes.TECH_POTTERY,
                GameInfoTypes.POLICY_BRANCH_TRADITION)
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


def play(work, run, saving):
    spec = dict(QUICK_DUEL, slots=[dict(slot=i, civ=f"CIVILIZATION_{civ}") for i, civ in enumerate(("EGYPT", "ROME"))],
                majors=2, minorCivs=[], cityStates=0, gameOptions={"GAMEOPTION_POLICY_SAVING": saving})
    with Game(work, DLL, run / f"seed{saving}", scenario="duel", spec=spec, paired=True) as game:
        while not game.send("duel view setup"):
            game.send("state")
        assert game.send("duel policy setup")
        save = game.send("save")
    with Game(work, DLL, run / f"match{saving}", save, dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server"), "duel") as game:
        turn = game.send("state")["turn"]

        def read():
            return game.send("duel view policy"), game.send("duel view can end 0"), game.send("duel view can end 0 force")

        def advance():
            nonlocal turn
            for seat in (0, 1):
                assert game.duel_order(f"duel complete {seat}", turn, seat == 1) is None
            turn += 1

        now, *_ = read()
        assert now["saving"] == bool(saving), now
        game.duel_order(f"duel research 0 {now['tech']}", turn, False)
        game.duel_order(f"duel produce 0 {now['city']} construct {now['monument']}", turn, False)
        assert read()[1:] == (True, True), read()
        # Culture that arrives during the turn asks for a policy on the next one, as in Civ V.
        assert game.send("duel policy culture")
        now, *can = read()
        assert now["culture"] >= now["cost"] and not now["pending"] and can == [True, True], (now, can)
        advance()
        held = [not saving] * 3
        now, *can = read()
        assert [now["pending"], *(not c for c in can)] == held, (now, can)
        # The clock ends the turn all the same. The culture stays and the reminder comes back.
        had = now["culture"]
        advance()
        now, *can = read()
        assert now["culture"] >= had and [now["pending"], *(not c for c in can)] == held, (now, can)
        game.duel_order(f"duel policy 0 branch {now['branch']}", turn, False)
        after, *can = read()
        assert after["culture"] < after["cost"] and not after["pending"] and can == [True, True], (after, can)
    return f"Policy Saving {'on' if saving else 'off'}: passed, culture {had} then {now['culture']}, cost {now['cost']}"


def main():
    work, run = map(Path, sys.argv[1:])
    run.mkdir()
    with ThreadPoolExecutor(2) as pool:
        for line in pool.map(lambda saving: play(work, run, saving), (0, 1)):
            print(line, flush=True)


if __name__ == "__main__":
    main()
