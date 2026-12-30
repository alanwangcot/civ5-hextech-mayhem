# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Create the opening save of a match. The server runs this for each new map.

    python3 new_match.py FOLDER CIVILIZATION_EGYPT CIVILIZATION_ROME

A custom room's settings come from match.json in that folder.
"""
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from peer import Peer, write_script

STAGE = Path(__file__).resolve().parent
PLAIN = "-bnw-mp-probe"  # Brave New World without CHM. It deals no cards.


def opening(version, spec, create, load):
    assert version.endswith("-mp-probe")
    # No forced game type, player reassignment or CHM commands during creation.
    with create() as seed:
        # A later starting era begins on a later turn.
        first = seed.send("duel state")["turn"]
        assert first == 0 or spec.get("era", "ERA_ANCIENT") != "ERA_ANCIENT", first
        for _ in range(2000):
            seats = seed.send("duel view setup")
            if seats:
                break
            assert seed.send("duel state")["turn"] == first
        else:
            raise RuntimeError("The starting AI turns did not finish")
        assert all(p["human"] and p["active"] and p["simultaneous"] and
                   p["difficulty"] == spec["difficulty"] for p in seats), seats
        for slot, player in zip(spec["slots"], seats, strict=True):
            assert slot["civ"] == "random" or player["civ"] == slot["civ"], (slot, player)
        for tech in ("pottery", "writing"):
            assert len({p[tech] for p in seats}) == 1 and seats[0][tech] > 0, seats
        if spec.get("maxTurns"):
            limit = seed.send("duel view limit")
            assert limit["turns"] == spec["maxTurns"] and limit["time"] >= 0 and not limit["elapsed"], limit
        baseline = seed.send("state")
        assert baseline["net"] and baseline["turn"] == first and baseline["build"] == version
        start = seed.send("duel view 0")
        save = seed.send("save")

    if spec.get("maxTurns") and spec["maxTurns"] < limit["minimum"]:
        raise SystemExit(f"Time victory requires at least {limit['minimum']} turns.")
    # Load through the same SDK path as the dedicated worker before staging it.
    with load(save) as game:
        assert game.send("state") == baseline
        assert game.send("duel view setup") == seats
        if spec.get("maxTurns"):
            assert game.send("duel view limit") == limit
            print("Time victory enabled at", limit["turns"], "turns", flush=True)
        assert game.send("duel view 0") == start
        for seat in range(len(seats)):
            view = game.send(f"duel view {seat}")
            player, hand = view["player"], view["player"]["draft"]
            assert view["seat"] == seat and not view["picks"] and not view["city"]
            assert player["net"] and player["turn"] == first and player["active"]
            if version.endswith(PLAIN):
                assert hand is None, hand
                print("Fresh seat", seat, seats[seat], flush=True)
                continue
            assert hand["round"] == 1 and not hand["locked"] and len(hand["slots"]) == 3
            assert all(card and not used for card, used in hand["slots"]), hand
            print("Fresh seat", seat, seats[seat], "draft revision", hand["revision"], flush=True)
    return save, baseline


def victories(resolved):
    """The game host turns every victory back on after reading its settings. Set them again in the new game."""
    return "".join(f"Game.SetVictoryValid({int(v['id'])}, {'true' if v['enabled'] else 'false'})\n"
                   for v in resolved["victories"].values())


class WinePeer(Peer):
    def __init__(self, run, args, env, script=""):
        self.run = run
        run.mkdir()
        write_script(run, "duel")
        with (run / "peer.lua").open("a", encoding="utf-8") as peer:
            peer.write("\n" + script)
        self._launch(args(run), dict(os.environ, CHM_TEST_PEER="1", **env))


def create_match(civs, settings=None):
    """Return a new opening save and its first state. Run from the Linux payload."""
    from game_setup import request
    from wine_worker import command, core, new_game

    spec, resolved = request(STAGE / "Civ5DebugDatabase.db", civs, settings)
    with TemporaryDirectory(prefix="new-match-") as tmp:
        tmp = Path(tmp)
        (tmp / "spec.json").write_text(json.dumps(resolved), encoding="utf-8")
        save, baseline = opening(
            (core(STAGE) / "build-id.txt").read_text().strip(), spec,
            lambda: WinePeer(tmp / "seed", lambda run: new_game(STAGE, run, tmp / "spec.json"), {}, victories(resolved)),
            lambda save: WinePeer(tmp / "check", lambda run: command(STAGE, run, save),
                                  dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")))
        return save.read_bytes(), baseline


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    match = folder / "match.json"
    settings = json.loads(match.read_text(encoding="utf-8")).get("settings") if match.exists() else None
    data, state = create_match(sys.argv[2:], settings)
    (folder / "baseline.json").write_text(json.dumps(state))
    partial = folder / "opening.partial"
    partial.write_bytes(data)
    partial.replace(folder / "Probe.Civ5Save")
