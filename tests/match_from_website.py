#!/usr/bin/env python3
# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Run the website and match service on Linux with a real game package, for scripted players.

    python3 tests/match_from_website.py PAYLOAD FOLDER COMMAND...

COMMAND runs tests/mp_probe/website_match.py with Windows Python. FOLDER is new and private.
CHM_TEST_SIZE sets the number of players: 2, 4, 6 or 8.
CHM_TEST_CUSTOM, such as {"map": "Oval", "timer": 90}, plays a custom room with those changes.
CHM_TEST_MOD=bnw plays it on plain Brave New World.
CHM_TEST_ADMIN=1 has the administrator pause, remake and end the match from the panel.
CHM_TEST_ROOM_STEP=update replaces the match service and its game package in the middle of the match.
CHM_TEST_ROOM_STEP=next opens a second room for the same players once the first match is over.
CHM_TEST_WATCH=1 gives tests/mp_probe/watch_match.py the panel's button for watching.
"""
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import re
import shutil
import signal
import socket
import subprocess
import sys
from threading import Thread
from time import monotonic, sleep

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "server/web"), str(ROOT / "tests")]
import accounts
import custom
import hold
import panel_server
import site_server
from store import Store
from test_match_site import Browser


def panel_browser(database, folder):
    private = folder / "panel"
    private.mkdir(mode=0o700)
    server = panel_server.build(database, private, 0, matches=folder / "matches")
    Thread(target=server.serve_forever, daemon=True).start()
    panel = Browser(server.server_port)
    assert panel.post("enter", ticket=panel_server.ticket(private, server.server_port).split("#")[1])[0] == 200
    return panel


def watching(panel, room, log):
    """Press the panel's buttons for the Windows script and hand it the answers, or stop the server's game."""
    class Button(BaseHTTPRequestHandler):
        def answer(self, status, value):
            self.send_response(status)
            self.end_headers()
            self.wfile.write(json.dumps(value).encode())

        def do_GET(self):
            if self.path == "/crash":
                os.kill(int(re.findall(r"worker (\d+)", log.read_text())[-1]), signal.SIGKILL)
                self.send_response(200)
                self.end_headers()
                return
            if self.path.startswith("/augment/"):
                seat, card, power = map(int, self.path.split("/")[2:])
                self.answer(*panel.post("rooms/augment", code=room, seat=seat, card=card, power=power))
                return
            if self.path == "/augments":
                order = next(r for r in panel.get("state")[1]["rooms"] if r["code"] == room)["match"]["controls"][0]
                self.answer(200, dict(order, seats=panel.get("augments?code=" + room)[1]["seats"]))
                return
            status, value = panel.post("rooms/watch", code=room)
            self.send_response(status)
            self.end_headers()
            self.wfile.write(value.get("code", "").encode())
    server = HTTPServer(("127.0.0.1", 0), Button)
    Thread(target=server.serve_forever, daemon=True).start()
    return f"127.0.0.1:{server.server_port}"


def another(make):
    """Let the Windows script ask for one more room. The answer has a new code for every player."""
    class Button(BaseHTTPRequestHandler):
        def do_GET(self):
            codes = make()
            self.send_response(200)
            self.end_headers()
            self.wfile.write(",".join(codes).encode())
    server = HTTPServer(("127.0.0.1", 0), Button)
    Thread(target=server.serve_forever, daemon=True).start()
    return f"127.0.0.1:{server.server_port}"


def organize(database, folder, room, errors):
    """Give the administrator's orders through the panel's own pages. The players say when each map is ready."""
    def until(check):
        end = monotonic() + 180
        while not (found := check()):
            assert monotonic() < end, look()
            sleep(.2)
        return found

    def look():
        return next((r for r in panel.get("state")[1]["rooms"] if r["code"] == room), None)

    def act(path, **body):
        status, value = panel.post("rooms/" + path, code=room, **body)
        assert status == 200, (path, value)
        until(lambda: (r := look()) is None or r["match"]["controls"][0]["done"])
        print("Panel:", path, body, flush=True)

    try:
        panel = panel_browser(database, folder)

        def ready(number):
            with Store(database).read() as db:
                return db.execute("SELECT 1 FROM chat WHERE text=?", (f"map {number}",)).fetchone()

        until(lambda: ready(1))
        act("control", kind="pause")
        assert until(look)["match"]["status"]["paused"]
        act("control", kind="unpause")
        act("control", kind="remake")
        until(lambda: ready(2))
        act("timer", seconds=90)
        act("control", kind="end")
    except BaseException as error:
        errors.append(error)
        raise


def update(database, folder, service, start, errors):
    """What chm-match does for a release from GitHub: pause, restart on the new package, go on."""
    try:
        store, end = Store(database), monotonic() + 200
        while len(hold.running(store)[1].get("seats", [])) < 2:
            assert monotonic() < end
            sleep(.5)
        sleep(4)
        held, began = hold.pause(store), monotonic()
        assert held, "The match was not paused"
        service[0].terminate()
        service[0].wait(40)
        service[0] = start("new")
        assert hold.resume(store, held), "The players did not come back"
        print("Updated during the match in", round(monotonic() - began, 1), "seconds", flush=True)
        (folder / "updated").touch()
    except BaseException as error:
        errors.append(error)
        raise


def main():
    payload, folder, command = sys.argv[1], Path(sys.argv[2]), sys.argv[3:]
    folder.mkdir(parents=True, exist_ok=True)
    size = int(os.getenv("CHM_TEST_SIZE", "2"))
    database = folder / "site.sqlite3"
    site = site_server.build(database, 0)
    Thread(target=site.serve_forever, daemon=True).start()
    players = []
    for i, invite in enumerate(accounts.create_invites(Store(database), size, "test")):
        player = Browser(site.server_port)
        status, value = player.post("register", invite=invite, name=f"Tester{i}", password=f"long enough {i}")
        assert status == 200, value
        players.append(player)

    def do(player, path, **body):
        status, value = player.post(path, **body)
        assert status == 200, (path, value)
        return value

    mod = os.getenv("CHM_TEST_MOD", "chm")
    wanted = json.loads(os.getenv("CHM_TEST_CUSTOM", "null")) or (dict(map="Oval") if mod == "bnw" else None)
    rooms = []

    def make():
        room = do(players[0], "rooms", size=size, kind="custom" if wanted else "tournament")["code"]
        rooms.append(room)
        if wanted:
            options = dict(options=custom.options(wanted["map"])) if "map" in wanted else {}
            do(players[0], "room/settings", code=room, value=dict(custom.defaults(size), **dict(options, **wanted)))
        if mod != "chm":
            custom.MODS[mod] = True
            do(players[0], "room/mod", code=room, mod=mod)
        for player in players[1:]:
            do(player, "room/join", code=room)
        revision = players[0].get("room?code=" + room)[1]["revision"]
        for player in players:
            do(player, "room/lock", code=room, locked=True, size=size, revision=revision)
        view = players[0].get("room?code=" + room)[1]
        for player, member in zip(players, view["members"]):
            do(player, "room/civ", code=room, civ=member["pool"][0])
        return [do(player, "room/open", code=room)["code"] for player in players]

    codes = make()
    room = rooms[0]

    with socket.create_server(("127.0.0.1", 0)) as spare:
        port = spare.getsockname()[1]

    def start(release):
        # Each release has its own copy of the game package. A match can't open in the newer one.
        package = folder / "releases" / release / "games/chm"
        shutil.copytree(payload, package, copy_function=os.link)
        if release != "old":
            (package / "build-id.txt").unlink()
            (package / "build-id.txt").write_text("0.1.0-newer-mp-probe")
        return subprocess.Popen([sys.executable, "-B", "-u", ROOT / "server/multiplayer/match_service.py",
                                 "--database", database, "--folder", folder / "matches", "--payload", package,
                                 "--host", "127.0.0.1", "--port", str(port), "--listen", "127.0.0.1"])
    service = [start("old")]
    admin, errors = os.getenv("CHM_TEST_ADMIN"), []
    updated = os.getenv("CHM_TEST_ROOM_STEP") == "update"
    if updated:
        updater = Thread(target=update, args=(database, folder, service, start, errors), daemon=True)
        updater.start()
    if admin:
        organizer = Thread(target=organize, args=(database, folder, room, errors), daemon=True)
        organizer.start()
    env = dict(os.environ, CHM_TEST_SITE=f"127.0.0.1:{site.server_port}", CHM_TEST_CODES=",".join(codes),
               CHM_TEST_UPDATED="Z:" + str((folder / "updated").resolve()))
    if os.getenv("CHM_TEST_ROOM_STEP") == "next":
        env["CHM_TEST_NEXT"] = another(make)
    if os.getenv("CHM_TEST_WATCH"):
        env["CHM_TEST_WATCH"] = watching(panel_browser(database, folder), room, folder / "matches/1/worker.log")
    try:
        code = subprocess.run(command, env=env).returncode
    finally:
        service[0].terminate()
        service[0].wait(30)
    assert code == 0 and not errors, (code, errors)
    match = players[1].get("room?code=" + rooms[-1])[1]["match"]
    if admin:
        organizer.join(20)
        assert not errors and not organizer.is_alive(), errors
        assert (match["map"], match["result"]["reason"], match["result"]["winner"]) == (2, "stopped", None), match
        assert players[0].get("scores")[1]["rows"] == [], "A match without a result isn't scored"
        history = players[0].get("player?id=u1")[1]["matches"]
        assert [m["reason"] for m in history] == ["stopped"], history
        print("Website shows", json.dumps(match))
        return
    assert match["result"]["reason"] == "concede", match
    rows = players[0].get("scores")[1]["rows"]
    assert len(rows) == (0 if wanted else size), rows
    # A custom match counts nowhere and still has its own page with the game's numbers.
    page = players[0].get("match?id=" + match["id"])[1]
    assert page.get("custom", False) == bool(wanted) and page["numbers"]["whole"], page
    assert players[0].get("stats")[1]["matches"] == (0 if wanted else len(rooms))
    print("Website shows", json.dumps(match), "Scores", len(rows))


if __name__ == "__main__":
    main()
