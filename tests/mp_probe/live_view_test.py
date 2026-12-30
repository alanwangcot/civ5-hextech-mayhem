# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Play the same turns with and without the live recorder. The game must not differ.

Reports how long each step of a refresh holds the game, which is how long it could
hold an order. --late N first plays N turns with eight computer civilizations and
16 city-states on a Standard map, then uses that save.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "server/multiplayer")]
from live_view import script
from peer import Peer

CIVS = ["ROME", "EGYPT", "KOREA", "GREECE", "CHINA", "INDIA", "PERSIA", "ENGLAND"]

def late_save(work, dll, run, turns):
    sys.path.insert(0, str(work / "host/python"))
    from civ5headless.spec import resolve
    from tournament import match_spec
    spec = match_spec(["CIVILIZATION_" + name for name in CIVS], dict(map=5, sync=6))
    spec["cityStates"] = 16
    spec = resolve(spec, work / "Civ5DebugDatabase.db")
    for slot in spec["slots"][1:8]:
        slot["status"] = "computer"
    run.mkdir(parents=True)
    (run / "spec.json").write_text(json.dumps(spec), encoding="utf-8")
    exe = Path((work / "host/out/latest.txt").read_text().strip()) / "civ5headless.exe"
    subprocess.run([exe, "newgame", "--spec", run / "spec.json", "--out", run, "--dll", dll, "--turns", str(turns),
                    "--db", work / "Civ5DebugDatabase.db", "--loc-db", work / "Localization-Merged.db", "--no-mods",
                    "--game-dir", work / "game", "--profiles", work / "host/profiles", "--game-log-flags", "0", "--no-dumps"],
                   check=True, stdout=(run / "out.txt").open("wb"), stderr=subprocess.STDOUT, cwd=run)
    return max(run.rglob("*.Civ5Save"), key=lambda path: path.stat().st_mtime)


class Watched(Peer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf-8") as file:
            file.write(script())
        folder = self.run / "live"
        folder.mkdir()
        super()._launch(args, dict(settings, CHM_SPECTATOR_FEED=str(folder)))


class Control(Peer):
    """Without the recorder again, to see whether this save always plays out the same way."""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("run", type=Path)
    parser.add_argument("--save", type=Path)
    parser.add_argument("--late", type=int)
    parser.add_argument("--computers", action="store_true", help="--save came from --late")
    parser.add_argument("--turns", type=int, default=2)
    parser.add_argument("--refreshes", type=int, default=12, help="per turn")
    parser.add_argument("--dll", type=Path, default=ROOT / "build/mp-probe/CvGameCore_Expansion2.dll")
    args = parser.parse_args()
    work, run = args.work.resolve(), args.run.resolve()
    save = late_save(work, args.dll, run / "late", args.late) if args.late else args.save
    print("save", save.name, save.stat().st_size, flush=True)
    human = not args.late and not args.computers
    results, refreshes = {}, []
    for kind in (Watched, Peer, Control):
        settings = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server") if human else {}
        states = []
        with kind(work, args.dll, run / kind.__name__, save, settings, "duel") as game:
            game.send("state")  # The first answer waits for the save to load.
            for turn in range(args.turns + 1):
                for _ in range(args.refreshes):
                    if kind is Watched:
                        steps, more = [], True
                        while more:
                            start = time.perf_counter()
                            answer = game.send("duel view world 1")
                            steps.append((time.perf_counter() - start) * 1000)
                            assert answer["ok"], answer
                            more = answer["more"]
                        refreshes.append(steps)
                states.append(game.send("state"))
                if turn == args.turns:
                    break
                if human:
                    now = states[-1]["turn"]
                    game.duel_order("duel complete 0", now, False)
                    game.duel_order("duel complete 1", now, True)
                else:
                    # Computer players carry on by themselves. A "duel view" question doesn't move them.
                    for _ in range(60):
                        game.send("state")
            data = Path(game.send("save")).read_bytes()
        results[kind] = states, hashlib.sha256(data).hexdigest(), len(data)
        print(kind.__name__, "turns", [s["turn"] for s in states], "save", *results[kind][1:], flush=True)
    logs = {path.name: path.stat().st_size for path in (run / "Watched/live").iterdir()}
    print("logs", logs)
    for name, group in (("first", refreshes[:1]), ("later", refreshes[1:])):
        steps, whole = sorted(ms for r in group for ms in r), sorted(sum(r) for r in group)
        print(f"{name}: steps median {steps[len(steps) // 2]:.1f}, 90% {steps[len(steps) * 9 // 10]:.1f}, longest {steps[-1]:.1f} ms;",
              f"whole refresh median {whole[len(whole) // 2]:.1f}, longest {whole[-1]:.1f} ms in up to {max(map(len, group))} steps")
    for steps in refreshes:
        print(" ".join(f"{ms:.0f}" for ms in steps))
    assert results[Peer] == results[Control], "This save does not repeat, so it cannot show a difference"
    assert results[Peer] == results[Watched], "The recorder changed the game"
    print("The game is the same with and without the recorder")


if __name__ == "__main__":
    main()
