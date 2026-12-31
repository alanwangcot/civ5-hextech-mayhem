# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Transmute gives only augments that the player could also be offered.

    python transmute_test.py WORK RUN [ROUND ...]

The Iroquois transmute on a Highlands map until nothing is left, once per draft round.
"""
from pathlib import Path
import re
import sqlite3
import sys

from peer import Peer, QUICK_DUEL

ROOT = Path(__file__).resolve().parents[2]
DLL = ROOT / "build/mp-probe/CvGameCore_Expansion2.dll"
SPEC = dict(QUICK_DUEL, map=dict(script="Assets/Maps/Highlands.lua", size="WORLDSIZE_DUEL"),
            slots=[dict(slot=0, civ="CIVILIZATION_IROQUOIS"), dict(slot=1, civ="CIVILIZATION_ROME")])
SCRIPT = """
do
    local before = DuelRequest
    function DuelRequest(text, state)
        if text ~= "duel view bonuses" then return before(text, state) end
        local cards = {}
        for _, event in ipairs(Game.ChmGetHistory()) do
            if event.player == 0 and event.action == "bonus" then cards[#cards+1] = event.card end
        end
        return "[" .. table.concat(cards, ",") .. "]"
    end
end
"""
GRANT, REVOKE = 3, 4
GOLD, PRISMATIC, CHAOS, ALL_FOR_ONE = 267, 475, 666, 667
HIGHLANDS = {64: "P04", 73: "P13", 124: "G33", 130: "G40"}
TIERS = dict(SILVER=0, GOLD=1, PRISMATIC=2)


class Game(Peer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write(SCRIPT)
        super()._launch(args, settings)


def catalog():
    with sqlite3.connect(":memory:") as db:
        for name in "CHM_Rules", "CHM_YPools", "CHM_ZRoundValues":
            db.executescript((ROOT / f"gameplay/{name}.sql").read_text(encoding="utf-8"))
        cards = {card: (code, TIERS[tier], mask, native) for card, code, tier, mask, native in
                 db.execute("SELECT CardID, Code, Tier, RoundMask, NativeCiv FROM CHM_Augments")}
    header = (ROOT / "native/pool/CHMPoolCatalog.h").read_text(encoding="utf-8")
    return cards, {int(card): civ for card, civ in re.findall(r'\{(\d+),\d+,\d+,"(CIVILIZATION_\w+)"\}', header)}


def main(work, run, rounds):
    cards, civs = catalog()
    with Game(work, DLL, run / "seed", scenario="duel", spec=SPEC, paired=True) as game:
        while not game.send("duel view setup"):
            game.send("state")
        save = game.send("save")
    for number in rounds:
        with Game(work, DLL, run / f"round{number}", save, dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server"), "duel") as game:
            drawn = game.send("duel view bonuses")
            # Chaos comes last. With nothing left in the higher tiers it gives Silver.
            for transmute, tier in (GOLD, 1), (PRISMATIC, 2), (CHAOS, 0):
                while True:
                    assert game.send(f"duel regent 0 {GRANT} {transmute * 10 + number}") is not False
                    now = game.send("duel view bonuses")
                    assert game.send(f"duel regent 0 {REVOKE} {transmute * 10}") is not False
                    if len(now) == len(drawn):
                        break
                    new = now[-1]
                    assert len(now) == len(drawn) + 1 and new not in drawn
                    assert cards[new][1] == tier, cards[new]
                    drawn = now
        for card in drawn:
            code, _, mask, native = cards[card]
            assert mask & 1 << number - 1, f"{code} isn't offered in round {number}"
            assert native != "CIVILIZATION_IROQUOIS" and civs.get(card) in (None, "CIVILIZATION_IROQUOIS"), code
            assert card not in HIGHLANDS and card not in (GOLD, PRISMATIC, CHAOS, ALL_FOR_ONE), code
        # What a round allows but the player can't be offered now.
        kept = [cards[card][0] for card in cards if cards[card][2] & 1 << number - 1 and card not in drawn]
        assert 466 in drawn, "The Iroquois have their own Gold augment in every round"
        print(f"Round {number}: {len(drawn)} drawn, {len(kept)} kept back: {' '.join(kept)}", flush=True)
    print("Transmute passed", flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), [int(n) for n in sys.argv[3:]] or range(1, 9))
