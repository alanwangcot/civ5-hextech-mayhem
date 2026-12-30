# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Play one seat of an eight-player match against the real network helper.

This script stands for the server and for Civ V, so it needs neither. It covers what
the helper does with several other players: their moves in one window, their End Turns,
a silent correction, an elimination, and this player's own click and End Turn.
"""
import base64
import ctypes
import json
import os
from pathlib import Path
import queue
import socket
import struct
import subprocess
import tempfile
from threading import Thread

ROOT = Path(__file__).resolve().parents[2]
HELPER = ROOT / "build/mp-session/CHM-Network-Test.exe"
ROOM, BUILD = "0" * 32, "seats-mp-probe"
SEATS, SEAT = 8, 5
SAVE = b"save" * 450000  # As long as after many turns on a large map
kernel = ctypes.WinDLL("kernel32")


def ticks():
    value = ctypes.c_int64()
    kernel.QueryPerformanceCounter(ctypes.byref(value))
    return value.value


def ms():
    rate = ctypes.c_int64()
    kernel.QueryPerformanceFrequency(ctypes.byref(rate))
    return ticks() * 1000 / rate.value


def window(at):
    """The midpoint of the 20 ms command window that holds this time."""
    return int(at // 20 * 20 + 10)


class Server:
    def __init__(self, seats, tls=None, gone=False):
        self.seats, self.tls, self.gone = seats, tls, gone
        self.turn = self.sequence = 0
        self.listener = socket.create_server(("127.0.0.1", 0))
        self.asked = queue.Queue()
        self.fixes = []
        Thread(target=self.run, daemon=True).start()

    def send(self, **fields):
        self.stream.sendall(json.dumps(fields).encode() + b"\n")

    def run(self):
        self.stream, _ = self.listener.accept()
        if self.tls:
            self.stream = self.tls.wrap_socket(self.stream, server_side=True)
        with self.stream, self.stream.makefile("rb") as lines:
            for line in lines:
                row = json.loads(line)
                op = row.get("op")
                if "ticket" in row:
                    self.send(seat=SEAT)
                elif op == "enter" and self.gone:
                    self.send(eliminated=True)
                elif op == "time":
                    self.send(seat=SEAT, time=ms())
                elif op == "enter":
                    self.send(seats=self.seats, room=ROOM, build=BUILD, sequence=0, turn=self.turn, seed=1, completed=0,
                              held=False, save=base64.b64encode(SAVE).decode())
                elif op == "catchup":
                    self.send(room=ROOM, build=BUILD, sequence=0, turn=self.turn, worker=1, coordinator=1, orders=[],
                              held=False, barrier=False)
                elif op == "report":
                    fix = self.fixes.pop(0) if self.fixes else None
                    self.send(room=ROOM, sequence=row["sequence"], matched=not fix, remaining=3,
                              sample=row["sample"], **(fix or {}))
                elif op == "ready":
                    self.send(turn=row["turn"], sequence=row["sequence"], opens=ms() + 50)
                elif op != "pulse":
                    self.asked.put(row)

    def order(self, command, before=None, **fields):
        self.sequence += 1
        self.send(room=ROOM, sequence=self.sequence, turn=self.turn, command=command, before=before, **fields)


class Game:
    """The packets a bound Civ V exchanges with its helper."""

    def __init__(self, opening):
        self.turn = opening["turn"]
        self.eliminated = False
        self.moves, self.ends = (socket.socket(socket.AF_INET, socket.SOCK_DGRAM) for _ in range(2))
        for link, port in ((self.moves, opening["port"]), (self.ends, opening["turnPort"])):
            link.bind(("127.0.0.1", 0))
            link.connect(("127.0.0.1", port))
            link.settimeout(5)
        self.fixed, self.rosters = [], []
        self.register(1)

    def register(self, sequence):
        self.moves.send(struct.pack("<9i", sequence, self.turn, SEAT, -1, -1, 0, 0, 0, 0))

    def click(self, sequence, *order):
        self.moves.send(struct.pack("<9iqi", sequence, self.turn, SEAT, *order, 0, 0, ticks(), sequence))

    def end_turn(self):
        request = struct.pack("<4i", self.turn + 1, self.turn, SEAT, 13)
        self.ends.send(request)
        return request

    def order(self):
        """Answer the helper's own checks. Return the next packet that carries a decision."""
        while True:
            data = self.moves.recv(4096)
            words = struct.unpack(f"<{len(data) // 4}i", data)
            if len(words) == 9 and words[3] in (-6, -10):
                view = dict(seat=SEAT, seed=1, player=dict(turn=self.turn, net=True, build=BUILD))
                if self.eliminated:
                    view["eliminated"] = True
                if words[3] == -10:
                    self.fixed.append(words)
                self.moves.send(json.dumps(dict(nonce=words[0], view=view)).encode())
            elif len(words) == 9 and words[3] == -12:
                self.moves.send(data)
                return words
            elif len(words) == 9 and words[3] == -24:
                self.rosters.append(words[4:6])
            elif words[3] != -1:
                return words

    def take(self, sequence):
        """Read one decision and report that it has been applied."""
        words = self.order()
        assert words[0] == sequence and words[1] == self.turn, words
        self.register(sequence + 1)
        return words


def step(owner, unit, x, y):
    # Order, arrival, moves left, then origin and starting moves.
    return [owner, unit, 0, x, y, x, y, 60, x - 1, y, 120]


def start(folder, server):
    folder.mkdir()
    port = server.listener.getsockname()[1]
    return subprocess.Popen([HELPER, "127.0.0.1", "local", str(SEAT), BUILD, "--assigned"], cwd=folder, text=True,
                            env=dict(os.environ, **{f"CHM_TEST_LOCAL_PORT_{SEAT}": str(port)}),
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def main():
    run = Path(tempfile.mkdtemp(prefix="seats-", dir=ROOT / "build/mp-session"))
    small = start(run / "four", Server(4))
    assert small.wait(20) == 1, "Seat 5 joined a four-player match"
    assert "Invalid seat count" in small.stderr.read()

    server = Server(SEATS)
    helper = start(run / "eight", server)
    events = queue.Queue()
    Thread(target=lambda: [events.put(json.loads(line)) for line in helper.stdout], daemon=True).start()

    def event(key):
        while True:
            row = events.get(timeout=5)
            if key in row:
                return row

    try:
        opening = event("port")
        assert opening["seat"] == SEAT
        # The first comparison finds player 2's unit out of place on this PC.
        server.fixes.append(dict(opponent=[0, 2, 30, 4, 5, 60, 100]))
        game = Game(opening)
        event("joined")
        assert game.order()[3] == -12
        assert game.fixed and game.fixed[0][1:] == (0, 2, -10, 30, 4, 5, 60, 100), game.fixed
        assert event("verified")["correction"] == "opponent"
        event("opened")
        print("Opened after a silent correction of player 2", flush=True)

        # Every other seat's choice applies here. The last word keeps this player's own click.
        for seat in (0, 1, 2, 3, 4, 6, 7):
            server.order(f"duel research {seat} 5")
            assert game.take(server.sequence) == (server.sequence, 0, seat, -4, 5, 0, 0, 0, 0, server.sequence + 1)

        # Two others move in a window that closed before this player's click.
        # The click stays, and the server judges it with one of them later.
        others = [step(seat, 40 + seat, 10 + seat, 7) for seat in (0, 7)]
        earlier = window(ms()) - 40
        mine = (90, 0, 20, 21)
        game.click(server.sequence + 1, *mine)
        asked = server.asked.get(timeout=5)
        assert asked["op"] == "submit" and tuple(asked["order"][:6]) == (0, SEAT, *mine), asked

        def steps(center, rows, **fields):
            text = " ".join(str(v) for row in rows for v in row)
            server.order(f"duel steps {center} {text}", 77, **fields)
            words = game.take(server.sequence)
            count = len(rows)
            for i, row in enumerate(rows):
                assert words[15*i:15*i+15] == (server.sequence, 0, *row[:5], 0, 0, *row[5:]), (i, words)
            assert words[15*count+1] == 77
            return words[15*count], words[15*count+2:]

        assert steps(earlier, others) == (server.sequence + 1, ())
        own = step(SEAT, mine[0], *mine[2:])
        assert steps(window(asked["stamp"]), [others[1], own]) == (0, ())
        print("Kept a click behind two other moves, then played it", flush=True)

        # Five players click in one window. The server settles two at a time
        # and names those still waiting. This player's click wins last.
        game.click(server.sequence + 1, 91, 0, 22, 21)
        center = window(server.asked.get(timeout=5)["stamp"])
        rows = [step(seat, 50 + seat, 10 + seat, 9) for seat in (3, 6, 0, 2)]
        none = [[-1, -1, 0]] * 2
        assert steps(center, rows[:2], targets=none, waiting=[0, 2, SEAT]) == (server.sequence + 1, (-1, -1, 0) * 2)
        assert steps(center, rows[2:], targets=none, waiting=[SEAT]) == (server.sequence + 1, (-1, -1, 0) * 2)
        assert steps(center, [step(SEAT, 91, 22, 21)]) == (0, ())

        # A click that is no longer waiting has lost its window and is let go.
        game.click(server.sequence + 1, 92, 0, 23, 21)
        center = window(server.asked.get(timeout=5)["stamp"])
        assert steps(center, rows[:2], waiting=[1]) == (0, ())
        print("Settled a five-player window two moves at a time", flush=True)

        # Another player's elimination leaves this game running.
        server.order("duel research 1 6", eliminated=[1])
        game.take(server.sequence)
        server.send(roster=[0b11111101, 0b11101101])
        living = [seat for seat in range(SEATS) if seat != 1]
        for seat in living:
            if seat == SEAT:
                request = game.end_turn()
                assert server.asked.get(timeout=5)["action"] == "complete"
            server.order(f"duel complete {seat}", advance=seat == living[-1])
            words = game.take(server.sequence)
            assert words[:5] == (server.sequence, 0, seat, -5, 13) and len(words) == (9 if seat == living[-1] else 10), words
            if seat == SEAT:
                assert game.ends.recv(64) == request
        assert game.ends.recv(64) == request + struct.pack("<i", 1), "No grant after the last End Turn"
        assert (0b11111101, 0b11101101) in game.rosters, game.rosters
        server.turn = game.turn = 1
        game.register(server.sequence + 1)
        assert game.order()[3] == -12
        while event("opened")["opened"] != 1:
            pass
        print("Seven living players ended the turn", flush=True)

        # Its own elimination ends this helper's part without a result.
        game.eliminated = True
        server.order("duel research 7 6", eliminated=[2, SEAT])
        game.take(server.sequence)
        game.moves.settimeout(.5)
        try:
            while True:
                game.order()
        except (TimeoutError, ConnectionError):
            pass
        assert event("eliminated")["eliminated"] == SEAT
        helper.stdin.close()
        assert helper.wait(10) == 0, helper.stderr.read()
    except BaseException:
        helper.kill()
        print(helper.stderr.read())
        raise
    print("One helper followed all eight seats", flush=True)


if __name__ == "__main__":
    main()
