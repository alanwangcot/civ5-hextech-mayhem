# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Three of four players fall: to an attack, in their own attack as the last open player, and to end the match.

tests/match_eliminations.py prepares the map and the server, then runs this.
"""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import tempfile

from launcher_retail import finish_turn
from online import arguments
from website_match import Party


def main():
    args = arguments(__doc__)
    args.stage = args.stage.resolve()
    with ExitStack() as stack:
        table = Party(args, stack, Path(tempfile.mkdtemp(prefix="eliminations-", dir=args.stage)))
        table.enter(json.loads(os.environ["CHM_TEST_INVITATIONS"]))
        table.opening(0)
        columns = [x for _, _, x in table.games[0].send("duel view homes")]
        settler, attacker, last, hunter = sorted(table.seats, key=columns.__getitem__)

        def strike(seat, target):
            game = table.games[seat]
            uid, x, y = next(foe[:3] for foe in game.send("duel view foes") if foe[3] == target)
            assert game.send(f"duel click {uid} {x} {y}")["order"][1:3] == [seat, uid]
            words = table.collect().split()
            assert words[:2] == ["duel", "steps"] and words[3:5] == [str(seat), str(uid)], words

        def fallen(seat):
            event = table.receipt(seat)
            assert event == dict(eliminated=seat, settled=len(table.report["decisions"])), event
            view = table.games[seat].send(f"duel view {seat}")
            assert view["eliminated"] and not view["player"]["units"], view
            table.report["players"].remove(seat)

        for seat in (attacker, last):
            hand = table.games[seat].send(f"duel view {seat}")["player"]["draft"]
            assert table.games[seat].send("duel view hand pick 1")["pending"]
            assert table.collect() == f"duel draft {seat} pick {hand['round']} 1 {hand['revision']}"
        strike(hunter, settler)
        fallen(settler)
        table.play(0, seats=[hunter])
        for expected in finish_turn(table.games[last], last, 0):
            assert table.collect() == expected
        # Everyone else has ended the turn, so this loss closes it.
        strike(attacker, hunter)
        fallen(attacker)
        assert table.collect() == "duel advance"
        table.opening(1)
        print("Two of four players opened turn 1", flush=True)
        strike(last, hunter)
        fallen(last)
        event = table.receipt(hunter)
        assert event["over"]["reason"] == "eliminated" and hunter in event["over"]["sides"][event["over"]["winner"]], event


if __name__ == "__main__":
    main()
