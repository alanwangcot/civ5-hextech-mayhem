# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Show the launcher an eight-player room, then eliminate its player while the others play on.

    room_seats.py [FOLDER]

RoomPlayTest.exe and the network helper hold the player's real code. This script stands for
the website, the match server and Civ V. FOLDER keeps the test server's certificate.
"""
from contextlib import ExitStack
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mmap
from pathlib import Path
import sqlite3
import struct
import subprocess
import sys
import tempfile
from threading import Thread
from time import monotonic, sleep

from helper_seats import BUILD, Game, ROOT, SEAT, SEATS, Server
sys.path.append(str(ROOT / "server/multiplayer"))
from seat_access import identity

CIVS = ("ROME", "EGYPT", "GREECE", "ROME", "CHINA", "JAPAN", "INDIA", "MAYA")
ME = 6


class Site(BaseHTTPRequestHandler):
    room, marks, said = None, set(), []
    troubles = {}  # What goes wrong with a line, once

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        reply = dict(token="t")
        if self.path == "/api/say":
            trouble = self.troubles.pop(body["text"], None)
            self.said.append(body["text"])
            if trouble == 429 or trouble == 400:
                self.send_response(trouble)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            if body["mark"] not in self.marks:
                self.marks.add(body["mark"])
                self.room["chat"].append(dict(id=len(self.marks), player=ME, name="P6", text=body["text"]))
            if trouble == "lost":
                # The line arrived, but its answer does not.
                self.close_connection = True
                return
        if self.path == "/api/follow":
            self.room["players"][SEAT]["ready"] = body["ready"]
            reply = self.room
        data = json.dumps(reply).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


class Desk:
    """The launcher and the values it shares with Civ V's room screen."""

    def __init__(self, stack, folder, site):
        folder.mkdir()
        self.file = folder / "ModUserData/CHM Room-1.db"
        self.place = "menu"
        self.civ = stack.enter_context(subprocess.Popen([sys.executable, "-c", "input()"], stdin=subprocess.PIPE))
        stack.callback(self.civ.kill)
        self.log = (folder / "launcher.log").open("w+")
        self.launcher = stack.enter_context(subprocess.Popen(
            [ROOT / "build/mp-session/RoomPlayTest.exe", site, "0123456789", folder, BUILD, str(self.civ.pid)],
            stdin=subprocess.PIPE, stdout=self.log, stderr=self.log))
        stack.callback(self.launcher.kill)

    def values(self, **new):
        if not self.file.exists():
            return {}
        db = sqlite3.connect(self.file, timeout=5)
        try:
            with db:
                db.executemany("INSERT OR REPLACE INTO SimpleValues VALUES (?,?)", new.items())
            return dict(db.execute("SELECT Name, Value FROM SimpleValues"))
        except sqlite3.OperationalError:
            return {}
        finally:
            db.close()

    def until(self, check, seconds=15):
        """Answer as Civ V's room screen does until it looks right. Return its lines."""
        end = monotonic() + seconds
        while True:
            lines = (self.values().get("state") or "").split("\n")
            if len(lines) >= 8:
                if lines[2]:
                    self.values(seen=lines[2] + "|" + self.place)
                if check(lines):
                    return lines
            assert self.launcher.poll() is None and monotonic() < end, (lines, Path(self.log.name).read_text())
            sleep(.1)

    def close(self):
        self.civ.communicate(b"\n", timeout=10)
        assert self.launcher.wait(30) == 0, Path(self.log.name).read_text()


def main():
    run = Path(tempfile.mkdtemp(prefix="room-", dir=ROOT / "build/mp-session"))
    tls, mark = identity(Path(sys.argv[1]) if len(sys.argv) > 1 else run, "127.0.0.1", "IP")

    def deal(number, server):
        """The match server has put one map online."""
        port = server.listener.getsockname()[1]
        Site.room.update(starts=0, match=dict(id=number, map=number, state="open"), invitation=dict(
            host="127.0.0.1", port=port, certificate=mark, ticket=f"{number:064x}", build=BUILD))

    players = [dict(id=i + 1, name=f"P{i + 1}", civ=civ, ready=False, here=i != 3) for i, civ in enumerate(CIVS)]
    Site.room = dict(room="ABC234", state="playing", you=ME, players=players, starts=None, invitation=None,
                     settings=[["地图：高地", "Map: Highlands"], ["规则：赶尽杀绝", "Rules: Complete Kills"]],
                     chat=[dict(id=0, player=1, name="P1", text="Tab\there")],
                     match=dict(id=1, map=1, state="open"))
    web = ThreadingHTTPServer(("127.0.0.1", 0), Site)
    Thread(target=web.serve_forever, daemon=True).start()
    site = f"http://127.0.0.1:{web.server_port}"

    with ExitStack() as stack:
        desk = Desk(stack, run / "first", site)
        lines = desk.until(lambda lines: lines[7] == "Ready")
        rows = [line.split("\t") for line in lines[8:]]
        assert lines[6] == "Starts when everyone is ready" and len(rows) == SEATS, lines
        assert rows[SEAT] == ["P6 (you)", "CIVILIZATION_JAPAN", "Game open", "y"], rows
        assert rows[3] == ["P4", "CIVILIZATION_ROME", "Not open", ""], rows
        assert desk.values()["settings"] == "Map: Highlands\nRules: Complete Kills", desk.values()
        desk.values(ready="1|1")
        desk.until(lambda lines: lines[6] == "Waiting for 7 players" and lines[7] == "Not ready")
        for player in players:
            # Player 4 was ready, but has closed the game.
            player["ready"] = player["id"] != 7
        lines = desk.until(lambda lines: lines[6] == "Waiting for P4 and P7")
        rows = [line.split("\t")[2:] for line in lines[8:]]
        assert rows == [["Ready", "yr" if i == SEAT else "r"] if i not in (3, 6) else
                        ["Game open" if i == 6 else "Not open", ""] for i in range(SEATS)], rows
        print("The room shows eight players and names the last two", flush=True)

        # Typed lines reach the website once and in order, whatever happens to the answers.
        typed = ["first", "lost", "007", "too many", "\u200b", "last [ICON_GOLD]"]
        Site.troubles = {"lost": "lost", "too many": 429, "\u200b": 400}
        desk.values(**{f"say{i}": ">" + text for i, text in enumerate(typed, 9)})
        shown = ["chat", "P1\tTab here\t"] + [f"P6\t{text}\ty" for text in typed if text != "\u200b"]
        end = monotonic() + 15
        while desk.values().get("chat", "").split("\n") != shown:
            desk.until(lambda lines: True)
            assert monotonic() < end, (desk.values(), Site.said)
        assert Site.said == ["first", "lost", "lost", "007", "too many", "too many", "\u200b", "last [ICON_GOLD]"], Site.said
        assert not [name for name in desk.values() if name.startswith("say")]
        print("Six typed lines arrived once each and in order", flush=True)

        def enter(number):
            server = Server(SEATS, tls)
            deal(number, server)
            # Each map is a new process here. Civ V itself keeps one.
            civ = stack.enter_context(subprocess.Popen([sys.executable, "-c", "input()"], stdin=subprocess.PIPE))
            stack.callback(civ.kill)
            desk.values(process=str(civ.pid))
            desk.until(lambda lines: lines[1] == "load")
            desk.place = "game"
            with mmap.mmap(-1, 68, tagname=fr"Local\CHM.Seat.{civ.pid}") as block:
                seat, _, port, turn_port, turn, _, _, _, _, seats = struct.unpack("<5iI32s3i", block[:])
            assert (seat, turn, seats) == (SEAT, 0, SEATS), (seat, turn, seats)
            game = Game(dict(turn=turn, port=port, turnPort=turn_port))
            desk.until(lambda lines: lines[1] == "close")
            assert game.order()[3] == -12
            return server, game

        def eliminate(server, game):
            game.eliminated = True
            server.order("duel research 7 6", eliminated=[SEAT])
            game.take(server.sequence)
            game.moves.settimeout(.5)
            try:
                while True:
                    game.order()
            except (TimeoutError, ConnectionError):
                pass
            # Civ V still shows the defeat screen, so the launcher stays out of the way.
            sleep(2)
            assert desk.until(lambda lines: True)[1] == "close"

        server, game = enter(1)
        names = desk.values()["names"].split("\n")
        assert names == [f"CIVILIZATION_{civ}\tP{i + 1}" for i, civ in enumerate(CIVS)], names
        eliminate(server, game)
        # The others vote for a new map while the defeat screen is still open.
        server, game = enter(2)
        print("A remake moved the eliminated player to the new map", flush=True)

        eliminate(server, game)
        desk.place = "menu"
        beaten = "Your game is over. The result will be on the website once the others finish."
        lines = desk.until(lambda lines: lines[6] == beaten)
        assert not lines[7], "An eliminated player cannot return"

        # A launcher opened again later learns the same from the server.
        deal(2, Server(SEATS, tls, gone=True))
        later = Desk(stack, run / "later", site)
        later.until(lambda lines: lines[6] == beaten and not lines[7])
        Site.room["state"] = "over"
        for each in (desk, later):
            each.until(lambda lines: lines[6] == "Match over. The result is on the website.")
            each.close()
    print("An eliminated player waited for the others to finish", flush=True)


if __name__ == "__main__":
    main()
