# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Host one disposable game where the operator can hold a one-gold repair. See HELD_TURN.md."""
import argparse
import asyncio
from datetime import datetime, timezone
from functools import partial
from ipaddress import ip_address
import json
import os
from pathlib import Path
import sys
import tempfile
from uuid import uuid4

import coordinator

DRIFT = 100  # Hundredths of gold


class HeldTurn(coordinator.Match):
    # The operator creates hold-seat0 or hold-seat1 here and deletes it to
    # release. Players cannot reach this folder or request either step.
    control = coordinator.STAGE

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.released = set()

    def note(self, event, seat, **data):
        print("HELD", json.dumps(dict(utc=datetime.now(timezone.utc).isoformat(timespec="milliseconds"), event=event,
                                      seat=seat, turn=self.turn, decision=self.sequence, **data)), flush=True)

    def compare(self, seat, req):
        reply = super().compare(seat, req)
        holding = (self.control / f"hold-seat{seat}").exists()
        if reply.get("matched"):
            if seat in self.released:
                self.released.remove(seat)
                self.note("verified", seat, closing=bool(req.get("barrier")))
            balance = req["observed"]["gold100"]
            if holding and req.get("sample") and balance >= 0:
                # Send the ordinary guarded treasury write in reverse. Only the
                # affected game changes. The authority keeps its own balance.
                self.note("sent extra gold", seat, server=balance)
                return dict(room=self.room, sequence=self.sequence,
                            treasury=[self.turn, seat, 0, 0, 0, balance, balance + DRIFT])
            return reply
        repair = reply.get("treasury")
        if repair and repair[5] - repair[6] == DRIFT:
            detail = dict(closing=bool(req.get("barrier")), client=repair[5], server=repair[6])
            if holding:
                # The helper treats this as any unexplained difference. It
                # keeps the turn closed and reads the game again.
                self.note("withheld", seat, **detail)
                return dict(unhandled=True)
            self.released.add(seat)
            self.note("repair sent", seat, **detail)
        return reply


def prepare():
    """Point one extracted Linux payload at this referee."""
    stage = coordinator.STAGE
    if stage.name != "payload" or not (stage / "Probe.Civ5Save").is_file():
        raise SystemExit("Copy this script into a freshly extracted payload folder and run it there.")
    script = stage / "isolate.sh"
    source = script.read_bytes()
    normal = b"/opt/chm-mp-probe/coordinator.py"
    if source.count(normal) != 3:
        raise SystemExit("Unexpected isolate.sh. Extract a fresh payload.")
    Path(__file__).chmod(0o644)
    script.write_bytes(source.replace(normal, b"/opt/chm-mp-probe/held_turn.py"))
    print("This payload now runs held-turn tests only. Use a chm-mp-held-* match name.")


def service():
    # A held payload must never resume somebody's ordinary saved match.
    if not Path(os.environ.get("RUNTIME_DIRECTORY", "")).name.startswith("chm-mp-held-"):
        raise SystemExit("Held-turn tests need a match name starting with chm-mp-held-")
    coordinator.Match = HeldTurn
    asyncio.run(coordinator.main())


async def relay(port, reader, writer):
    # As on Linux, forward the encrypted bytes. Tickets stay in seat_access.
    async def copy(source, target):
        try:
            while data := await source.read(65536):
                target.write(data)
                await target.drain()
        except ConnectionError:
            pass
        finally:
            target.close()

    try:
        inner, outer = await asyncio.open_connection("127.0.0.1", port)
    except OSError:
        writer.close()
        return
    await asyncio.gather(copy(reader, outer), copy(inner, writer))


async def host(args, runtime):
    from peer import Peer
    from run import DLL, ROOT
    sys.path.insert(0, str(ROOT / "server/multiplayer"))
    import seat_access

    def launch(run, scenario, save, settings):
        return Peer(args.stage.parent, DLL, run / "authority", save, dict(CHM_TEST_MP="1", **settings), scenario)

    HeldTurn.control = args.stage
    match = HeldTurn(launch, args.stage / "seed/saves/Probe.Civ5Save")
    servers = []
    try:
        match.recover()
        match.watch_worker()
        servers.append(await seat_access.listen(match, local=True))
        servers.append(await asyncio.start_server(partial(relay, args.port), str(args.listen), args.port))
        for seat in (0, 1):
            print(runtime / f"seat{seat}.chmjoin")
        print("Accepting invitations. Press Enter to stop and delete this game.", flush=True)
        await asyncio.to_thread(sys.stdin.readline)
    finally:
        for server in servers:
            server.close()
        match.resources.close()
        match.game = None  # A deliberate stop is not a lost worker.
        match.log.close()


def private_address(value):
    # held_turn_smoke.py listens on a second loopback address.
    address = ip_address(value)
    if address.is_global or address.is_unspecified or address.is_multicast:
        raise argparse.ArgumentTypeError("Use this PC's own address on the existing private network")
    return address


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("prepare", help="Linux: convert the extracted payload that contains this script")
    windows = commands.add_parser("host", help="Windows: host from a local fresh_stage.py directory")
    windows.add_argument("--stage", type=Path, required=True, help="Directory printed by fresh_stage.py")
    windows.add_argument("--listen", type=private_address, required=True, help="This PC's private IP address")
    windows.add_argument("--port", type=int, required=True)
    args = parser.parse_args()
    if args.command == "prepare":
        prepare()
        return
    args.stage = args.stage.resolve()
    if not (args.stage / "seed/saves/Probe.Civ5Save").is_file():
        parser.error("Use the directory printed by fresh_stage.py")
    with tempfile.TemporaryDirectory(prefix="held-", dir=args.stage) as folder:
        for name in ("CHM_MATCH_DATA", "CHM_TEST_OUTAGE", "CHM_TEST_STALL"):
            os.environ.pop(name, None)
        os.environ.update(RUNTIME_DIRECTORY=folder, CHM_TEST_ROOM=uuid4().hex,
                          CHM_INVITE_HOST=str(args.listen), CHM_INVITE_PORT=str(args.port))
        tempfile.tempdir = folder
        asyncio.run(host(args, Path(folder)))


if __name__ == "__main__":
    # The isolated Linux service starts its referee without arguments.
    if len(sys.argv) == 1 and "RUNTIME_DIRECTORY" in os.environ:
        service()
    else:
        main()
