# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""One player's Civ V stands still while the network helper beside it keeps running.

For 20 seconds nothing happens. After 30 the player counts as disconnected, and Civ V plays the seat
once the match has waited. The player gets it back when the game runs steadily, not while it stutters.
The opponent moves in the meantime, so the frozen game still has an order to confirm when it runs again.
Run it on a two-player stage with CHM_MATCH_RULES='{"timer":300,"remakeBefore":15,"wait":12}'.
"""
from contextlib import ExitStack
from pathlib import Path
from random import Random
import tempfile
from threading import Thread
from time import monotonic, sleep

import launcher_live_rules
from launcher_live_crowd import STEPS, wander
from launcher_live_rules import RulesPlayer, Table
from online import arguments
from watch_copy import WORLD, differences

FREEZE = """
do
    local old = DuelRequest
    function DuelRequest(text, state)
        local seconds = text:match("^duel view freeze (%d+)$")
        if not seconds then return old(text, state) end
        local until_ = os.clock() + tonumber(seconds)
        while os.clock() < until_ do end
        return "true"
    end
end
"""


class Sleeper(RulesPlayer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write(WORLD + STEPS + FREEZE)
        super()._launch(args, settings)


def freeze(game, seconds):
    """No frame runs in this game until the thread ends."""
    thread = Thread(target=game.send, args=(f"duel view freeze {seconds}",))
    thread.start()
    return thread


def gone(table):
    return any("disconnected" in text for _, text in table.games[0].send("duel view heard"))


def main():
    args = arguments(__doc__)
    args.stage = args.stage.resolve()
    run = Path(tempfile.mkdtemp(prefix="hang-", dir=args.stage))
    launcher_live_rules.RulesPlayer = Sleeper  # The table opens one for each seat.
    with ExitStack() as stack:
        table = Table(args, stack, run)
        for seat in table.seats:
            table.join(seat)
        table.opening(0)
        table.play(0)
        table.opening(1)

        freeze(table.games[1], 20).join()
        sleep(1)
        assert not gone(table) and not table.timer(0)[0], "A slow game stays in the match"

        table.report["players"] = (0,)
        began, frozen = monotonic(), freeze(table.games[1], 60)
        sleep(3)
        before = len(table.report["decisions"])
        wander(table, 0, Random(5))
        moves = [row["receipts"][0]["command"] for row in table.report["decisions"][before:]]
        assert moves, "No unit could move"
        table.heard(0, "disconnected. The match waits up to", seconds=45)
        print("Disconnected after", round(monotonic() - began, 1), "seconds", flush=True)
        assert monotonic() - began > 30
        assert table.collect() == "duel regent 1 1 0"
        table.heard(0, "a Deity AI plays for them")

        frozen.join()
        sleep(6)
        freeze(table.games[1], 7).join()
        steady = monotonic()
        assert table.collect() == "duel regent 1 0 0"
        print("Back", round(monotonic() - steady, 1), "seconds after the last pause", flush=True)
        assert monotonic() - steady > 9
        table.heard(0, "is back and plays again")

        late = [table.receipt(1)["command"] for _ in range(len(moves) + 2)]
        assert late == moves + ["duel regent 1 1 0", "duel regent 1 0 0"], late
        table.report["players"] = (0, 1)
        table.play(1)
        table.opening(2)
        worlds = [game.send("duel view world") for game in table.games]
        assert worlds[0] == worlds[1], differences(*worlds)
        assert not any(check["correction"] for checks in table.report["checks"] for check in checks)
    print("Passed", flush=True)


if __name__ == "__main__":
    main()
