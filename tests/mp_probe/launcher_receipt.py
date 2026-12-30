# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Test the private C# single-player receipt controller with a local or isolated remote referee."""
import argparse
import asyncio
from functools import partial
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

from peer import Peer
from sp_roundtrip import DLL

LAUNCHER = DLL.parent.parent / "mp-session/CHM-Match-Test.exe"


def exercise(stage, run, host, unit, port=None):
    settings = os.environ.copy()
    if port is not None:
        settings["CHM_TEST_LOCAL_PORT_0"] = str(port)
    save = stage / "seed/saves/Probe.Civ5Save"
    for drop in (False, True):
        folder = run / ("dropped" if drop else "immediate")
        fault = {"CHM_PROBE_STEP_FAULT": "1"} if drop else {}
        command = [LAUNCHER, "--sp-controller", host, unit]
        if drop:
            command.append("--drop-first")
        with Peer(stage.parent, DLL, folder, save, env=fault, scenario="sp_roundtrip") as player, \
             (folder / "controller.log").open("wb") as log, \
             subprocess.Popen(command, cwd=folder, env=settings, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=log, creationflags=subprocess.CREATE_NO_WINDOW) as controller:
            try:
                line = controller.stdout.readline()
                if not line:
                    raise RuntimeError(f"Controller failed to start. See {log.name}")
                ready = json.loads(line)
                assert player.send("duel view sp") == ready["start"]
                # Python drives the gesture and observes the SDK only. The DLL and
                # compiled launcher exchange both datagrams without a Python relay.
                gate = player.send(f"sp track {ready['port']} 16385 7 6")
                phases = [gate["phase"]]
                limit = time.monotonic() + 10
                while gate["phase"] in ("pending", "unknown"):
                    assert time.monotonic() < limit, log.name
                    time.sleep(1 / 60)
                    gate = player.send("sp poll")
                    if phases[-1] != gate["phase"]:
                        phases.append(gate["phase"])
                assert gate["phase"] == "confirmed" and gate["native"] == gate["sends"] == 0, gate
                assert gate["seq"] == 1 and gate["actor"] == 16385
                correction = player.send("duel view correction")
                assert correction == [1, 59 if drop else 60, 60, 60, 0], correction
                timing = player.send("duel view timing")
                selected, dispatch = timing["selection"], timing["dispatch"][0]
                assert selected[:6] == dispatch[:6] == [0, 0, 16385, 0, 7, 6] and not timing["dispatch"][1]
                payload, _ = controller.communicate(timeout=15)
                if controller.returncode:
                    raise RuntimeError(f"Controller stopped. See {log.name}")
                result = json.loads(payload)
                assert player.send("duel view sp") == result["receipt"]["view"]
                assert result["receipt"]["step"] == [0, 16385, 0, 7, 6, 7, 6, 60]
                if drop:
                    assert phases == ["pending", "unknown", "confirmed"]
                    assert len(result["decision_ms"]) == 2 and result["repliesSent"] == 1
                result.update(phases=phases, correction=correction, ping_ms=ready["ping_ms"],
                              dispatch_ms=dispatch[6] - selected[6], gate=gate)
                (folder / "results.json").write_text(json.dumps(result, indent=2) + "\n")
                print(folder.name, phases, correction, round(result["dispatch_ms"], 2), "ms", flush=True)
            finally:
                if controller.poll() is None:
                    controller.kill()


async def local(stage, run):
    from coordinator import Match

    def launch(folder, scenario, save, settings):
        assert scenario == "sp_roundtrip"
        return Peer(stage.parent, DLL, folder / "authority", save, settings, scenario)

    tempfile.tempdir = os.environ["RUNTIME_DIRECTORY"] = str(run)
    match = Match(launch, stage / "seed/saves/Probe.Civ5Save")
    try:
        async with await asyncio.start_server(partial(match.connect, 0), "127.0.0.1", 0) as server:
            port = server.sockets[0].getsockname()[1]
            await asyncio.to_thread(exercise, stage, run, "127.0.0.1", "local", port)
    finally:
        match.resources.close()
        match.log.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, required=True, help="Private SP stage with seed/saves/Probe.Civ5Save")
    parser.add_argument("--host", help="SSH alias of the isolated SP worker")
    parser.add_argument("--unit", help="Private SP coordinator runtime name")
    args = parser.parse_args()
    if not __debug__ or bool(args.host) != bool(args.unit):
        parser.error("Enable assertions and supply both --host and --unit or neither")
    stage = args.stage.resolve()
    run = Path(tempfile.mkdtemp(prefix="controller-", dir=stage))
    print(run, flush=True)
    if args.host:
        exercise(stage, run, args.host, args.unit)
    else:
        asyncio.run(local(stage, run))
