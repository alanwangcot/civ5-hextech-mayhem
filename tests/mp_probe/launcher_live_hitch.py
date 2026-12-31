# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Silently interrupt only one local player's TLS link through a turn completion."""
from contextlib import closing
import json
import os
from pathlib import Path
from select import select
import socket
from socketserver import BaseRequestHandler, ThreadingTCPServer
from tempfile import TemporaryDirectory
from threading import Event, Thread
from time import monotonic, sleep

from launcher_live import Network, play, shared_opening
from launcher_live_opening import OpeningClient, collect, opening
from launcher_live_status import StatusClient, wait
from online import arguments


class Player(StatusClient, OpeningClient):
    pass


class Route(ThreadingTCPServer):
    # While the route is down a new connection hears nothing: it waits in the short
    # queue, or once that is full gets no answer at all.
    request_queue_size = 0

    def get_request(self):
        online.wait()
        return super().get_request()


class LocalRoute(BaseRequestHandler):
    def handle(self):
        with closing(socket.create_connection(("127.0.0.1", self.server.destination))) as upstream:
            upstream.settimeout(None)
            ends = (self.request, upstream)
            try:
                while online.is_set():
                    for source in select(ends, [], [], .1)[0]:
                        data = source.recv(65536)
                        if not data:
                            return
                        if online.is_set():
                            (upstream if source is self.request else self.request).sendall(data)
                # Neither endpoint receives a close or additional data.
                online.wait(90)
            except ConnectionError:
                pass


def hitch(games, receipt, report, outage):
    opening(games, receipt, report, outage)
    wait(games[1], [1, 2, 2])
    started = monotonic()
    online.clear()
    try:
        wait(games[1], [1, 0, 2], timeout=25)
        assert games[1].send("turngate click")["held"] == [1, 0, 1, 13]
        # Outlast both the silent-link detection and the old 45s retry limit.
        sleep(max(0, started + 65 - monotonic()))
        wait(games[1], [1, 0, 2])
    finally:
        online.set()
    back = monotonic()
    returned = receipt(0, reconnect=True)
    waited = monotonic() - back
    print(f"Back {waited:.1f} s after the route returned", flush=True)
    assert waited < 10, waited
    assert returned["worker"] == report["sessions"][0]["joined"]["worker"]
    assert returned["joined"] == len(report["decisions"]) + 1, returned
    assert collect(receipt, report) == "duel complete 1"
    wait(games[0], [0, 2, 2])
    assert games[0].send("turngate click")["held"] == [1, 0, 0, 13]
    assert collect(receipt, report) == "duel complete 0"
    shared_opening(1, receipt, report)
    assert list(map(len, report["recoveries"])) == [1, 0]
    print("Only the interrupted client rejoined. Both original clients reached turn 1.", flush=True)


if __name__ == "__main__":
    args = arguments(__doc__)
    if args.unit != "local" or not os.getenv("CHM_INVITE_PORT"):
        raise SystemExit("Use local_launcher.py --dedicated with CHM_INVITE_PORT")
    online = Event()
    online.set()
    runtime = Path(os.environ["RUNTIME_DIRECTORY"])
    with TemporaryDirectory(dir=runtime) as folder, Route(("127.0.0.1", 0), LocalRoute) as relay:
        first = json.loads((runtime / "seat0.chmjoin").read_bytes())
        relay.destination = first["port"]
        first["port"] = relay.server_address[1]
        (Path(folder) / "seat0.chmjoin").write_text(json.dumps(first))

        def route(args, stage, path, seat, assigned):
            environment = None if seat else dict(os.environ, RUNTIME_DIRECTORY=folder)
            return Network(args, stage, path, seat, assigned, env=environment)

        Thread(target=relay.serve_forever, daemon=True).start()
        try:
            play(args, hitch, Player, assigned=True, network=route)
        finally:
            online.set()
            relay.shutdown()
