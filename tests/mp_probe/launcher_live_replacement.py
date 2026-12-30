# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Found a capital before picking Voyage, then take its replacement and finish the turn."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from fresh_stage import stage_opening
from launcher_live import play, shared_opening
from launcher_live_opening import collect
from launcher_retail import companion
from link import ms
from online import arguments
from peer import QUICK_DUEL
from promotion_live import PromotionPlayer
from windows import TARGET, WINDOW, midpoint


def exercise(games, receipt, report, outage):
    game = games[0]

    def expect(command):
        result = collect(receipt, report)
        assert result == command, (result, command)

    initial = game.send("duel view 0")["player"]
    hand = initial["draft"]
    assert hand["slots"][0] == [744, False], hand
    settler, = [u for u in initial["units"] if u["type"] == "UNIT_SETTLER"]
    assert game.send(f"duel view action {settler['id']} 21")["order"]
    expect("duel found 0 {id} {x} {y}".format(**settler))

    # Voyage requires an unsettled start. Replacing it advances the hand
    # revision, with no award, no pick sound and no spent reroll.
    assert game.send("duel view hand pick 1")["pending"]
    expect("duel draft 0 pick 1 1 3")
    hud = game.send("duel view hand")
    assert hud == dict(pending=False, events=[[0, 1171, 1, 1, 3, 0, False]], notice="REJECTED", sounds=0), hud
    after = game.send("duel view 0")
    updated = after["player"]["draft"]
    assert not after["picks"] and not updated["locked"] and updated["revision"] == 4
    card, rerolled = updated["slots"][0]
    assert card and card != 744 and not rerolled and updated["slots"][1:] == hand["slots"][1:]
    assert not games[1].send("duel view hand")["events"]

    # The replacement and Rome's original pick share one command window.
    other = games[1].send("duel view 1")["player"]["draft"]["slots"][0][0]
    opening = report["openings"][0]
    deadline = sum(row["deadline"] for row in opening) / 2
    deadline += max(10, int((ms() - deadline) / WINDOW) + 8) * WINDOW

    def choose(player):
        assert player.send(f"at {deadline:.4f} duel view hand pick 1")["pending"]
        return player.send("duel view timing")["selection"][6]

    offsets = [row["server"] - row["deadline"] for row in opening]
    with ThreadPoolExecutor(2) as pool:
        center, = {midpoint(t + offset) for t, offset in zip(pool.map(choose, games), offsets)}
    picks = [collect(receipt, report) for _ in games]
    assert sorted(picks) == ["duel draft 0 pick 1 1 4", "duel draft 1 pick 1 1 3"], picks
    for i, row in enumerate(report["decisions"][-2]["receipts"]):
        assert row["at"] + offsets[i] >= center + TARGET, row
        assert sorted(games[i].send(f"duel view {i}")["picks"]) == [[0, 1, card, "pick"], [1, 1, other, "pick"]]
    for i, player in enumerate(games):
        for command in companion(player, i, 0):
            expect(command)
    shared_opening(1, receipt, report)
    if outage == "production":
        assert all(len(entries) == 1 for entries in report["recoveries"])


if __name__ == "__main__":
    if os.getenv("CHM_TEST_LOCAL_PORT_0"):
        play(arguments(__doc__), exercise, PromotionPlayer, assigned=True)
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--work", type=Path, required=True)
        work = parser.parse_args().work.resolve()
        with TemporaryDirectory(prefix="replacement-", dir=work) as tmp:
            folder = Path(tmp)
            _, baseline = stage_opening(work, folder, dict(QUICK_DUEL, seeds=dict(map=1750, sync=121208)))
            assert baseline["draft"]["slots"][0] == [744, False], baseline["draft"]
            (folder / "baseline.json").write_text(json.dumps(baseline))
            subprocess.check_call([sys.executable, "-B", Path(__file__).with_name("local_launcher.py"),
                                   "--stage", folder, "--dedicated", Path(__file__).stem],
                                  env=dict(os.environ, CHM_TEST_OUTAGE="production"))
