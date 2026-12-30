# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Play Carthage from a local SDK process while a player joins Rome through CHM-Play."""
import json
import os
from pathlib import Path
import tempfile

from launcher_live import Network
from launcher_retail import companion
from link import wait_until
from online import arguments
from promotion_live import PromotionPlayer
from run import DLL


def partner(args):
    if not os.getenv("CHM_INVITE_PORT"):
        raise SystemExit("Use an invitation-enabled server with seat0.chmjoin in RUNTIME_DIRECTORY.")
    stage = args.stage.resolve()
    run = Path(tempfile.mkdtemp(prefix="partner-", dir=stage))
    print("SDK report folder", run, flush=True)
    with Network(args, stage, run / "net", 0, True) as link:
        info = link.event()
        if info["seat"] != 0 or info["turn"] or info["next"] != 1:
            raise ValueError("The scripted partner needs seat 0 in a fresh game.")
        with PromotionPlayer(stage.parent, DLL, run / "0", link.folder / "Match.Civ5Save",
                             dict(CHM_TEST_LIVE_FRAMES="1"), "duel") as game, \
                (run / "checks.jsonl").open("w", encoding="utf8", buffering=1) as log:
            link.bind(game)
            initial = game.send("duel view 0")
            assert initial["seat"] == 0 and initial["player"]["build"] == info["build"]
            print("Open this invitation in CHM-Play", Path(os.environ["RUNTIME_DIRECTORY"]) / "seat1.chmjoin",
                  flush=True)
            expected, settled = None, 0
            while True:
                # The other seat is a person. Leave time for the menus, the
                # map, an interruption or a return with the same invitation.
                event = link.event(timeout=None)
                if "command" in event:
                    assert event["settled"] == settled + 1
                    settled += 1
                    if event["command"] == expected:
                        expected = next(actions, None)
                    continue
                print(json.dumps(event), file=log)
                if "refused" in event:
                    raise RuntimeError(f"SDK choice declined at decision {settled}: {expected}")
                if "joined" in event:
                    print("Partner connected at decision", event["joined"], flush=True)
                if "opened" in event:
                    assert expected is None and event["settled"] == settled
                    turn = event["opened"]
                    wait_until(event["deadline"])
                    print("Turn", turn, flush=True)
                    actions = companion(game, 0, turn)
                    expected = next(actions)
                if "finished" in event:
                    assert event["settled"] == settled
                    assert game.send("duel view 0")["result"] == event["finished"]
                    print("Game finished", event["finished"], "after", settled, "decisions", flush=True)
                    return


if __name__ == "__main__":
    partner(arguments(__doc__))
