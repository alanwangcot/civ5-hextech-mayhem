# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Write the first player's opening save for each map used by the Windows PC test."""
import argparse
import json
from pathlib import Path
import shutil
import tempfile
from uuid import uuid4

from peer import Peer
from run import BUILD, DLL


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="New directory for the saves")
    parser.add_argument("stages", nargs=2, type=Path, help="Directories printed by fresh_stage.py")
    args = parser.parse_args()
    args.out.mkdir(parents=True)
    build = (BUILD / "build-id.txt").read_text().strip()
    maps = []
    for number, stage in enumerate(args.stages, 1):
        stage = stage.resolve()
        room = uuid4().hex
        run = Path(tempfile.mkdtemp(prefix="pc-", dir=stage)) / "server"
        with Peer(stage.parent, DLL, run, stage / "seed/saves/Probe.Civ5Save",
                  dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server", CHM_TEST_ROOM=room), "duel") as game:
            state = game.send("seat save")
            view = game.send("duel view 0")
            shutil.copyfile(game.run / "saves/Client.Civ5Save", args.out / f"Map{number}.Civ5Save")
        units = sorted([u["x"], u["y"]] for u in view["player"]["units"] if u["owner"] == 0)
        spec = json.loads((stage / "seed/spec.json").read_bytes())
        maps.append(dict(file=f"Map{number}.Civ5Save", room=room, seed=state["seed"], turn=state["turn"],
                         civ=spec["slots"][0]["civ"], units=units))
    (args.out / "maps.json").write_text(json.dumps(dict(build=build, maps=maps), indent=1), encoding="utf-8")
    print(json.dumps(maps))
