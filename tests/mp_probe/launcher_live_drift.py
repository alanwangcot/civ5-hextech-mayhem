# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""One player's game used three more random numbers than the server. It is put right while the match goes on.

Run it on a two-player stage with local_launcher.py --seats 2.
"""
from contextlib import ExitStack
from pathlib import Path
import tempfile

from launcher_live_rules import Table
from online import arguments
from watch_copy import differences
import launcher_live_rules
from launcher_live_crowd import Explorer


class Corrected(Table):
    def receipt(self, seat, timeout=55):
        while True:
            event = self.links[seat].event(timeout)
            assert "reload" not in event, event
            if "verified" in event:
                self.report["checks"][seat].append(event)
            elif "joined" in event:
                self.report["recoveries"][seat].append(event)
            else:
                return event


def main():
    args = arguments(__doc__)
    args.stage = args.stage.resolve()
    run = Path(tempfile.mkdtemp(prefix="drift-", dir=args.stage))
    launcher_live_rules.RulesPlayer = Explorer
    with ExitStack() as stack:
        table = Corrected(args, stack, run)
        first = [table.join(seat)["turn"] for seat in table.seats][0]
        table.opening(first)
        for turn in range(first, first + 4):
            if turn > first:
                for _ in range(3):
                    table.games[1].send("rng fault")
            table.play(turn)
            table.opening(turn + 1)
            worlds = [game.send("duel view world") for game in table.games]
            assert worlds[0] == worlds[1], differences(*worlds)
            seeds = [game.send("rng mark")["seed"] for game in table.games]
            assert seeds[0] == seeds[1], seeds
        fixed = [[check["correction"] for check in checks if check["correction"]] for checks in table.report["checks"]]
        # End Turn can overtake the confirmation of a correction made during the turn.
        assert not fixed[0] and set(fixed[1]) == {"random"}, fixed
        assert not any(table.report["recoveries"][seat][1:] for seat in table.seats), table.report["recoveries"]
        print("PASS three times three extra random numbers, corrected without loading the match again", flush=True)


if __name__ == "__main__":
    main()
