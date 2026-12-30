# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Quick Duel map 1750. Sync 1831208338 deals S66 to Carthage, 914278 deals it to both."""
from launcher_live import play, shared_opening
from launcher_live_opening import collect
from launcher_retail import companion
from online import arguments
from promotion_live import PromotionPlayer


def exercise(games, receipt, report, outage):
    def expect(command):
        assert collect(receipt, report) == command, command

    both = games[1].send("duel view 1")["player"]["draft"]["slots"][0][0] == 266
    for seat, game in enumerate(games):
        if not seat:
            assert game.send("duel view 0")["player"]["draft"]["slots"][0] == [266, False]
            assert game.send("duel view hand pick 1")["pending"]
            expect("duel draft 0 pick 1 1 3")
        for command in companion(game, seat, 0):
            expect(command)

    for turn in (1, 2, 3):
        shared_opening(turn, receipt, report)
        if both:
            # Either AI receipt can arrive first. No client is scripted during these turns.
            assert sorted(collect(receipt, report) for _ in games) == ["duel complete 0", "duel complete 1"]
            continue
        expect("duel complete 0")
        first = games[0].send("duel view 0")
        assert not first["player"]["active"] and not first.get("eliminated")
        unit = next(u for u in first["player"]["units"] if u["id"] == 16385)
        assert (unit["x"], unit["y"]) == [(6, 8), (5, 6), (6, 5)][turn - 1], unit
        assert games[0].send("duel view action 16385 4") == dict(sent=0, order=[])
        if turn in (1, 2):
            # A human can issue ordinary unit commands while the other seat
            # remains alive under AI control.
            unit = next(u for u in games[1].send("duel view 1")["player"]["units"] if u["id"] == 16385)
            action = "MISSION_FORTIFY" if turn == 1 else "COMMAND_WAKE"
            assert games[1].send(f"duel view posture 16385 {action}")["order"]
            verb = "stance 1 16385 7" if turn == 1 else "wake 1 16385"
            expect(f"duel {verb} {unit['x']} {unit['y']}")
        for command in companion(games[1], 1, turn):
            expect(command)

    shared_opening(4, receipt, report)
    for seat, game in enumerate(games):
        assert game.send(f"duel view {seat}")["player"]["active"]
        for command in companion(game, seat, 4):
            expect(command)
    shared_opening(5, receipt, report)


if __name__ == "__main__":
    play(arguments(__doc__), exercise, PromotionPlayer, assigned=True)
