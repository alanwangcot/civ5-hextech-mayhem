# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Prepare a private turn-zero contest before launching a normal dedicated game."""
import argparse
import json
from pathlib import Path
import tempfile

from fields import visible_archer
from peer import Peer
from run import DLL


HEALTH = {"ranged": (1, 1), "threshold": (18, 18), "exchange": (52, 67),
          "shooter": (16, 18), "hidden": (52, 67)}


def stage_contest(stage, kind, output):
    original = stage / "seed/saves/Probe.Civ5Save"
    env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    with Peer(stage.parent, DLL, output / "seed", original, env, "duel") as game:
        for seat in (0, 1):
            hand = game.send(f"duel view {seat}")["player"]["draft"]
            game.duel_order(f"duel draft {seat} pick {hand['round']} {2-seat} {hand['revision']}", 0, False)
        encounter = "ruin" if kind in ("ruin", "upgrade") else "ranged"
        game.duel_order(f"duel encounter {encounter}", 0, False)
        if kind in HEALTH and kind != "ranged":
            # This seed deals exactly 18 to an 18 HP archer. A shooter
            # with 15 HP instead of 16 leaves that defender at one HP.
            if kind == "hidden":
                game.send("contest exchange")
            assert game.send(f"contest {kind}")["hp"] == list(HEALTH[kind])
        if kind == "upgrade":
            # This Duel seed yields a warrior upgrade after fourteen draws.
            # Save the actual SDK stream before either player selects a unit.
            for _ in range(14):
                game.send("rng fault")
            assert game.send("rng mark")["seed"] == 1974814922
        baseline = game.send("state")
        assert baseline["turn"] == 0 and baseline["draft"]["locked"]
        save = game.send("save")
    (output / "baseline.json").write_text(json.dumps(baseline, indent=2))
    return save


def gesture(kind, views, seat):
    # Read the live roster. The setup script and its old IDs are gone on load.
    if kind in ("ruin", "upgrade"):
        unit = next(u for u in views[seat]["player"]["units"] if u["type"] == "UNIT_WARRIOR")
        return f"duel click {unit['id']} 7 7"
    actor = next(u for u in views[seat]["player"]["units"] if u["type"] == "UNIT_ARCHER")
    enemy = visible_archer(views[seat])
    hp = HEALTH[kind]
    assert actor["hp"] == hp[seat] and enemy["hp"] == hp[1-seat] and enemy["owner"] == 1-seat
    return f"duel fire {actor['id']} {enemy['x']} {enemy['y']}"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, required=True, help="Unmodified private Quick Duel stage")
    parser.add_argument("--kind", required=True, choices=("ruin", "upgrade", *HEALTH))
    args = parser.parse_args()
    original = args.stage.resolve()
    destination = Path(tempfile.mkdtemp(prefix=args.kind + "-", dir=original.parent))
    stage_contest(original, args.kind, destination)
    print(destination, flush=True)
