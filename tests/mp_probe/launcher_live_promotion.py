# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Take Carthage's second-hand XP reward, spend both promotions and finish turn 10."""
from launcher_live import play, shared_opening
from launcher_live_opening import collect
from launcher_retail import companion
from online import arguments
from promotion_live import PromotionPlayer


class PromotionCheck(PromotionPlayer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
local old = DuelRequest
function DuelRequest(text, state)
    local owner, uid, item = text:match("^duel view level (%d) (%d+) (%d+)$")
    if not owner then return old(text, state) end
    local unit = Players[tonumber(owner)]:GetUnitByID(tonumber(uid))
    return string.format("[%d,%d,%s,%s]", unit:GetLevel(), unit:GetExperience(),
        tostring(unit:IsHasPromotion(tonumber(item))), tostring(unit:IsPromotionReady()))
end
""")
        super()._launch(args, settings)


def promotions(games, receipt, report, outage):
    chosen = []
    for turn in range(11):
        for seat, game in enumerate(games):
            for expected in companion(game, seat, turn):
                actual = collect(receipt, report)
                assert actual == expected, (actual, expected)
                if turn != 10 or seat != 0:
                    continue
                if actual.startswith("duel skip "):
                    assert game.send("duel view 0")["player"]["draft"]["locked"] == 49
                    assert game.send("duel view needs")["blocker"] == 9
                    assert not game.send("duel view can end 0")
                if actual.startswith("duel promote "):
                    uid, item = map(int, actual.split()[3:])
                    chosen.append(item)
                    for peer in games:
                        state = peer.send(f"duel view level 0 {uid} {item}")
                        assert state == [1 + len(chosen), 30, True, len(chosen) == 1], state
                    assert not game.send(f"duel view promote {uid} {item}")["order"]
                    assert game.send("duel view can end 0") == (len(chosen) == 2)
        shared_opening(turn + 1, receipt, report)
    assert len(set(chosen)) == len(chosen) == 2
    print("Both games applied two distinct promotions and entered turn 11", flush=True)


if __name__ == "__main__":
    play(arguments(__doc__), promotions, PromotionCheck, assigned=True)
