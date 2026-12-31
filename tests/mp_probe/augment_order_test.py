# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""The administrator's augment orders in the match server's game, and what it refuses.

    python augment_order_test.py WORK RUN

Civ V plays the turns of a player with S66. Nobody can remove it from them during those turns.
"""
from pathlib import Path
import sys

from peer import Peer, QUICK_DUEL

ROOT = Path(__file__).resolve().parents[2]
DLL = ROOT / "build/mp-probe/CvGameCore_Expansion2.dll"
SCRIPT = """
do
    local before = DuelRequest
    function DuelRequest(text, state)
        if text == "duel view removable" then return tostring(Game.ChmCanUse(670, 1, 266)) end
        local seat = text:match("^duel view held (%d)$")
        if seat then
            local cards = {}
            for _, grant in ipairs(Game.ChmGetDevGrants(tonumber(seat))) do cards[#cards+1] = grant.card end
            table.sort(cards)
            return "[" .. table.concat(cards, ",") .. "]"
        end
        return before(text, state)
    end
end
"""
GRANT, REVOKE, AI_TURNS, REMOVER = 3, 4, 266, 670


class Game(Peer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write(SCRIPT)
        super()._launch(args, settings)


def main(work, run):
    with Game(work, DLL, run / "seed", scenario="duel", spec=QUICK_DUEL, paired=True) as game:
        while not game.send("duel view setup"):
            game.send("state")
        save = game.send("save")
    with Game(work, DLL, run / "match", save, dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server"), "duel") as game:
        turn = game.send("state")["turn"]

        def complete():
            nonlocal turn
            for seat in (1, 0):  # The server also ends a turn that Civ V played.
                assert game.duel_order(f"duel complete {seat}", turn, seat == 0) is None
            turn += 1

        def change(seat, kind, card, power=0):
            done = game.send(f"duel regent {seat} {kind} {card * 10 + power}") is not False
            assert game.human_phase(game.send("duel state"), turn), (seat, kind, card)
            return done

        assert change(0, GRANT, REMOVER, 1) and change(1, GRANT, AI_TURNS, 1) and change(1, GRANT, 61, 1)
        assert not change(1, GRANT, 61, 2), "They already have it"
        assert not change(0, REVOKE, 61), "They don't have it"
        assert not change(0, GRANT, 999, 1) and not change(0, GRANT, 13, 9) and not change(2, GRANT, 13, 1)
        assert not change(1, REVOKE, 61, 1), "Only a grant has a round"
        assert game.send("duel view held 0") == [REMOVER] and game.send("duel view held 1") == [61, AI_TURNS]
        assert game.send("duel view removable") is True, "Its AI turns have not started"
        complete()
        for passed in range(3):
            assert game.send("duel view removable") is False
            assert not change(1, REVOKE, AI_TURNS)
            assert change(1, REVOKE, 61) == (passed == 0), "Other changes still work"
            complete()
        assert game.send("duel view removable") is True and change(1, REVOKE, AI_TURNS)
        assert AI_TURNS not in game.send("duel view held 1")
        complete()
    print("Augment orders passed", flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
