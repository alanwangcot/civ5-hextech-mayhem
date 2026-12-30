# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""The referee can prepare a local join file without changing the live game."""
from base64 import b64decode
import json
from pathlib import Path
import tempfile

from launcher_live import observe
from online import arguments
from peer import Peer
from run import DLL


def main():
    args = arguments(__doc__)
    stage = args.stage.resolve()
    run = Path(tempfile.mkdtemp(prefix="assigned-", dir=stage))
    print(run, flush=True)
    build = json.loads((stage / "baseline.json").read_bytes())["build"]
    original = stage / "seed/saves/Probe.Civ5Save"
    with Peer(stage.parent, DLL, run / "reference", original,
              dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server"), "duel") as reference:
        views = [reference.send(f"duel view {i}") for i in range(2)]
    results = []
    for i in (1, 0):
        with observe(args, i) as player:
            assert player.request("enter", local_load=True, build="wrong") == {"incompatible": True}
            info = player.request("enter", local_load=True, build=build)
            save = run / f"seat{i}.Civ5Save"
            data = b64decode(info.pop("save"))
            assert ("CHM-" + info["room"]).encode() in data
            assert info["turn"] == info["sequence"] == 0 and info["build"] == build
            assert info["seed"] == views[i]["seed"]
            save.write_bytes(data)
            joined = player.request("catchup", sequence=0, room=info["room"], build=build)
            assert not joined["orders"] and joined["room"] == info["room"]
            assert player.request("enter", local_load=True, build=build) == {"incompatible": True}
            assert player.request("report", sequence=0, observed=views[i]) == {"matched": True}
            results.append(dict(info=info, worker=joined["worker"], bytes=len(data)))
        # There is no PID assignment here. A copy of a join file alone
        # must leave the local single-player loader alone.
        with Peer(stage.parent, DLL, run / str(i), save, {}, "duel") as client:
            assert not client.send("state")["net"]
            assert client.send("duel state") == dict(turn=0, active=[True, True])
    assert results[0]["info"] == results[1]["info"]
    assert results[0]["worker"] == results[1]["worker"]
    (run / "results.json").write_text(json.dumps(results, indent=2))
    print("Same referee prepared both local loads with unchanged human views and seed", info["seed"])


if __name__ == "__main__":
    main()
