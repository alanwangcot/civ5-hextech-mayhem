# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Build-local ModBuddy metadata and a single-player SDK selection test. No deployment."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import runpy
import select
import shutil
import socket
import struct
import subprocess
import tempfile
import time
from uuid import UUID
import xml.etree.ElementTree as ET

from peer import Peer
from sp_controller import respond, wire

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BUILD = ROOT / "build/sp-smoke"
PACKAGE = BUILD / "local/CHM Move Test (v 1)"
DLL = PACKAGE / "CvGameCore_Expansion2.dll"
GUID = UUID("c2d2d92d-ce02-4cd7-a1e1-694f54d3c624")


def package(game, sdk):
    version = (BUILD / "build-id.txt").read_text().strip()
    assert version.endswith("-sp-smoke") and GUID.bytes_le in (BUILD / DLL.name).read_bytes()
    sql = BUILD / "CHM_Gameplay.sql"
    runpy.run_path(str(ROOT / "tools/package.py"))["make_gameplay_sql"](sql, game, version)
    PACKAGE.mkdir(parents=True, exist_ok=True)
    sources = [BUILD / DLL.name, sql, HERE / "LocalMove.xml", HERE / "LocalMove.lua"]
    for source in sources:
        shutil.copyfile(source, PACKAGE / source.name)
    # Call the SDK metadata task alone. This project has no deployment targets.
    subprocess.run(["C:/Windows/Microsoft.NET/Framework/v4.0.30319/MSBuild.exe",
                    HERE / "sp_manifest.proj", "/t:Manifest", "/nologo", "/nr:false",
                    f"/p:Sdk={sdk.resolve().parent}"], check=True)
    mod = ET.parse(PACKAGE / "CHM Move Test.modinfo")
    assert mod.findtext("Properties/SupportsMultiplayer") == "0"
    assert {n.get("ID") for n in ET.parse(PACKAGE / "LocalMove.xml").iter()} >= {
        "Arm", "Label", "Status", "Pick", "Port", "Receipt"}
    assert mod.find("EntryPoints/EntryPoint[@type='InGameUIAddin']").get("file") == "LocalMove.xml"
    assert {entry.text for entry in mod.findall("Files/File")} == {s.name for s in sources}
    for entry in mod.findall("Files/File"):
        assert hashlib.md5((PACKAGE / entry.text).read_bytes(), usedforsecurity=False).hexdigest().upper() == entry.get("md5")
    return version


class Smoke(Peer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("ab") as script:
            script.write(b"\n" + (PACKAGE / "LocalMove.lua").read_bytes())
        super()._launch(args, settings)


def check(work, version):
    run = Path(tempfile.mkdtemp(prefix="run-", dir=BUILD))
    print(run, flush=True)
    results = {}
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock, ThreadPoolExecutor(1) as thread:
        sock.bind(("127.0.0.1", 0))
        sock.settimeout(2)
        port = sock.getsockname()[1]
        press = f"sp press {port}"
        with Smoke(work, DLL, run / "local", scenario="sp_smoke") as p:
            start = p.send("state")
            assert start["build"] == version and not start["net"] and not start["draft"]["locked"]
            settler = next(u["id"] for u in start["units"] if u["type"] == "UNIT_SETTLER")
            p.send(f"sp select {settler}")
            assert p.send(press)["phase"] == "idle"
            p.send("sp pick")
            assert p.send("state")["draft"]["locked"]
            initial = p.send("sp select")
            assert initial["guid"] == GUID.fields[0] and not initial["hidden"] and initial["phase"] == "idle"

            def still(cmd, expected):
                state = p.send(cmd)
                assert state["position"] == [7, 7, 120] and state["seed"] == initial["seed"], state
                assert state["sends"] == state["native"] == state["turn"] == 0, state
                assert state["phase"] == expected, state
                return state

            def hold():
                p.send("sp select")
                armed = still(press, "armed")
                held = still("sp click 6", "held")
                assert armed["actor"] == 16385 and held["label"] == "Cancel" and "held" in held["status"]
                return [held["seq"], 0, 0, 16385, 0, 7, 6, 0, 0]

            still("sp press 0", "idle")
            for cmd in ("sp click 6 1", "sp click 5", "sp cancel"):
                still(press, "armed")
                still(cmd, "rejected")
                assert not select.select([sock], [], [], 0)[0]
            order = hold()
            data, address = sock.recvfrom(128)
            assert data == wire.pack(*order)
            for cmd in ("sp click 6", "sp cancel", "sp force"):
                still(cmd, "held")
            assert not select.select([sock], [], [], 0)[0]
            for i in range(9):
                wrong = order.copy()
                wrong[i] += 1
                sock.sendto(wire.pack(*wrong), address)
                still("sp tick", "held")
            for wrong in (data[:-1], data + struct.pack("<3i", 7, 6, 60)):
                sock.sendto(wrong, address)
                still("sp tick", "held")
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as other:
                other.sendto(data, address)
                still("sp tick", "held")
            results["canceled"] = still(press, "canceled")
            order = hold()
            data, address = sock.recvfrom(128)
            time.sleep(2.1)
            sock.sendto(data, address)
            results["late"] = still("sp tick", "expired")

            # A receipt-sensitive move can be canceled before dispatch. Once
            # submitted, an unknown outcome can only be abandoned locally.
            track = f"sp track {port}"
            p.send("sp select")
            still(track, "armed")
            still(press, "canceled")
            still(track, "armed")
            still("sp click 6", "pending")
            assert still(press, "pending")["label"] == "Wait"
            data, address = sock.recvfrom(128)
            end = struct.pack("<3i", 7, 6, 60)
            for bad in (data, data + struct.pack("<3i", 7, 5, 60), data + struct.pack("<3i", 7, 6, 120)):
                sock.sendto(bad, address)
                still("sp tick", "pending")
            time.sleep(2.1)
            unknown = still("sp tick", "unknown")
            assert unknown["resolved"] == 0 and unknown["label"] == "Stop test"
            assert sock.recvfrom(128) == (data, address)
            still("sp force", "unknown")
            still("sp click 6", "unknown")
            assert not select.select([sock], [], [], 0)[0]
            results["unknown"] = unknown
            results["abandoned"] = still(press, "abandoned")
            still(track, "armed")
            still("sp click 6", "pending")
            current, address = sock.recvfrom(128)
            sock.sendto(data + end, address)
            still("sp tick", "pending")
            seq, turn = wire.unpack(current)[:2]
            sock.sendto(wire.pack(seq, turn, -1, 0, 0, 0, 0, 0, 0), address)
            results["refused"] = still("sp tick", "denied")

            future = thread.submit(respond, sock, True)
            order = hold()
            assert future.result() == (order[0], 0, 16385, 7, 6)
            results["denied"] = still("sp tick", "denied")
            order = hold()
            data, address = sock.recvfrom(128)
            assert data == wire.pack(*order)
            deadline = time.perf_counter() + .2
            while time.perf_counter() + .017 < deadline:
                still("sp tick", "held")
                time.sleep(1 / 60)
            time.sleep(max(0, deadline - time.perf_counter()))
            sock.sendto(data, address)
            sock.sendto(data, address)
            released = p.send("sp tick")
            assert released["resolved"] == order[0] and released["phase"] == "released", released
            assert released["position"] == [7, 6, 60] and released["native"] == released["sends"] == 0
            assert p.send("sp tick")["position"] == released["position"]
            timing = p.send("duel view timing")
            selected, dispatched = timing["selection"], timing["dispatch"][0]
            assert selected[:6] == dispatched[:6] == order[1:7] and not timing["dispatch"][1]
            results.update(approved=released, dispatch_ms=dispatched[6] - selected[6])
            p.send("sp select")
            p.send("sp click 7")
            normal = p.send("sp tick")
            assert normal["native"] == normal["sends"] == 1 and normal["position"] == [7, 7, 0]
            assert p.send("turn")["turn"] == 1
            results["ordinary"] = normal
            results["next"] = p.send("sp tick")
            save = p.send("save")
        with Smoke(work, DLL, run / "reload", save=save, scenario="sp_smoke") as p:
            loaded = p.send("sp tick")
            assert loaded["position"] == [7, 7, 120] and loaded["turn"] == 1 and loaded["phase"] == "idle"
            assert loaded["seed"] == results["next"]["seed"]
            results["reload"] = loaded

        # The optional controls must be absent in network play. Use the multiplayer receipt here.
        env = dict(CHM_TEST_MP="1", CHM_PROBE_GATE_PORT=str(port))
        with Smoke(work, DLL, run / "network", env=env, scenario="sp_smoke") as p:
            assert p.send("state")["net"]
            p.send("pick 2")
            p.send("sp select")
            hidden = p.send(f"sp network {port}")
            assert hidden["hidden"] and hidden["phase"] == "idle"
            p.send("sp ordinary")
            assert p.send("sp click 6")["position"] == [7, 7, 120]
            data, address = sock.recvfrom(128)
            assert wire.unpack(data) == (101, 0, 0, 16385, 0, 7, 6, 0, 0)
            sock.sendto(data + struct.pack("<6i", 7, 6, 60, 7, 7, 120), address)
            network = p.send("sp tick")
            assert network["resolved"] == 101 and network["position"] == [7, 6, 60]
            results["network"] = network
    (run / "results.json").write_text(json.dumps(results, indent=2) + "\n")
    print(f"Passed. Selection to SDK dispatch {results['dispatch_ms']:.2f} ms")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--game", type=Path, required=True)
    parser.add_argument("--sdk", type=Path, default=runpy.run_path(str(ROOT / "tools/build.py"))["DEFAULT_SDK"])
    parser.add_argument("--work", type=Path, required=True)
    args = parser.parse_args()
    check(args.work.resolve(), package(args.game, args.sdk))
