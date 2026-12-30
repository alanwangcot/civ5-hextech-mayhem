# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Recover a blocked SDK frame and missing approval, receipt and End Turn datagrams."""
from collections import Counter
import mmap
import socket
import struct
from threading import Event, Thread
from time import sleep

from launcher_live import Network, play
from launcher_live_bound import finish
from launcher_live_opening import OpeningClient, collect
from online import arguments


seen = Counter()
produced = Event()


class Local(Network):
    def bind(self, game):
        super().bind(game)
        self.routes = []
        self.done = False
        # Route only the two loopback ports of this test SDK process.
        with mmap.mmap(-1, 64, tagname=fr"Local\CHM.Seat.{game.p.pid}") as binding:
            seat, _, port, turn_port = struct.unpack_from("<4i", binding)
            for offset, remote in ((8, port), (12, turn_port)):
                channel = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                channel.bind(("127.0.0.1", 0))
                channel.settimeout(.2)
                struct.pack_into("<i", binding, offset, channel.getsockname()[1])
                worker = Thread(target=self.relay, args=(channel, remote, seat, offset == 12), daemon=True)
                self.routes.append((channel, worker))
                worker.start()

    def relay(self, channel, port, seat, turns):
        helper = ("127.0.0.1", port)
        game = None
        while not self.done:
            try:
                raw, source = channel.recvfrom(65535)
            except socket.timeout:
                continue
            except ConnectionResetError:
                return
            outbound = source == helper
            if not outbound:
                game = source
            if self.forward(raw, seat, outbound, turns):
                channel.sendto(raw, game if outbound else helper)

    def forward(self, raw, seat, outbound, turns):
        loss = None
        if turns and outbound and seat == 0:
            if raw == struct.pack("<4i", 1, 0, 0, 13):
                loss = "local"
            elif raw == struct.pack("<5i", 1, 0, 0, 13, 1):
                loss = "paired"
        elif not turns and len(raw) == 36:
            n, turn, owner, tag, item = struct.unpack_from("<5i", raw)
            if outbound and seat == 0 and tag == -2 and owner == 0:
                seen["pick"] += 1
            if outbound and seat == 0 and tag == -3 and owner == 0:
                loss = "production"
            if not outbound and seat == 0 and tag == item == -1 and n == 2 and turn == 0:
                loss = "receipt"
            if not outbound and seat == 0 and tag == item == -1 and n == 5 and turn == 0:
                loss = "production receipt"
            if not outbound and seat == 1 and tag == item == -1 and turn == 1:
                loss = "new turn"
        if loss:
            seen[loss] += 1
        if loss and seen[loss] == 1:
            print("Dropped", loss, "on seat", seat, flush=True)
            if loss == "production receipt":
                produced.set()
            return False
        return True

    def __exit__(self, *exc):
        try:
            super().__exit__(*exc)
        finally:
            self.done = True
            for channel, thread in getattr(self, "routes", []):
                thread.join()
                channel.close()


def exercise(games, receipt, report, outage):
    def click(i, action, expected):
        assert games[i].send("duel view " + action)
        assert collect(receipt, report) == "duel " + expected

    # An incomplete line keeps the second SDK host in its normal input
    # reader with no game updates. Both networking helpers keep running.
    games[1].p.stdin.write(b"duel view ")
    games[1].p.stdin.flush()
    sleep(.1)
    assert games[0].send("duel view hand pick 2")["pending"]
    sleep(6)
    assert games[1].send("1")["seat"] == 1
    print("Second SDK resumed after a six-second pause", flush=True)
    assert collect(receipt, report) == "duel draft 0 pick 1 2 3"
    click(1, "hand pick 1", "draft 1 pick 1 1 3")
    for i, (x, y, tech, wx, wy) in enumerate(((8, 8, 1, 7, 8), (27, 14, 7, 26, 15))):
        click(i, "action 8192 21", f"found {i} 8192 {x} {y}")
        assert games[i].send("duel view livepopup 8192 construct 28")
        if i == 0:
            # Click the next choice after the SDK applies production but
            # while the helper still lacks its local acknowledgement.
            assert produced.wait(8)
            assert games[i].send(f"duel view science tree {tech}")
        assert collect(receipt, report) == f"duel produce {i} 8192 construct 28"
        if i == 1:
            assert games[i].send(f"duel view science tree {tech}")
        assert collect(receipt, report) == f"duel research {i} {tech}"
        click(i, "action 16385 4", f"skip {i} 16385 {wx} {wy}")
        assert len(games[i].send("duel view hand")["events"]) == 1
        assert games[i].send(f"duel view {i}")["city"]["queue"] == 1
    finish(games, receipt, report, 0, 0, "city")
    # The pick ran once despite its missing reply. Only the dropped
    # approvals needed another delivery, including the paired turn grant.
    assert seen["pick"] == seen["local"] == 1 and seen["production"] == 2, seen
    assert seen["paired"] >= 2 and seen["new turn"] >= 2 and seen["receipt"] >= 2, seen
    print("Recovered local deliveries", dict(seen), flush=True)
    click(0, "action 16385 4", "skip 0 16385 7 8")
    assert not any(report["recoveries"])


if __name__ == "__main__":
    play(arguments(__doc__), exercise, OpeningClient, assigned=True, network=Local)
