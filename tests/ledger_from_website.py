#!/usr/bin/env python3
# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Check a finished match's saved numbers after a crash and a pause of the whole match.

    python3 tests/ledger_from_website.py PAYLOAD FOLDER COMMAND...

COMMAND runs tests/mp_probe/website_ledger.py with Windows Python. Afterwards the same
orders run once more without any interruption. Both must give the same numbers.
"""
from contextlib import closing
import json
import os
from pathlib import Path
import signal
import socket
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic, sleep

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "server/web"), str(ROOT / "tests")]
import accounts
import rooms
import site_server
import stats
from store import Store
from test_match_site import Browser

STRAIGHT = """
import coordinator
match = coordinator.Match()
match.recover()
match.resources.close()
"""


def stand_in(payload, folder):
    """The same package with another way to make the opening."""
    folder.mkdir()
    for path in Path(payload).resolve().iterdir():
        if path.name not in ("run_match.py", "new_match.py"):
            (folder / path.name).symlink_to(path)
    (folder / "run_match.py").write_bytes((Path(payload) / "run_match.py").read_bytes())
    (folder / "new_match.py").write_bytes((ROOT / "tests/mp_probe/ledger_opening.py").read_bytes())
    return folder


def crash(feed):
    """Kill the server's own game core. Only its environment names the folder of the live files."""
    mark, killed = f"CHM_SPECTATOR_FEED=Z:{feed}".encode(), 0
    for process in Path("/proc").iterdir():
        try:
            if (process.name.isdigit() and mark in (process / "environ").read_bytes()
                    and b"civ5headless" in (process / "cmdline").read_bytes()):
                os.kill(int(process.name), signal.SIGKILL)
                killed += 1
        except (OSError, ProcessLookupError):
            continue
    assert killed, "The game core was not found"


def straight(payload, match, folder):
    """Every order of the match from its opening, in one run."""
    folder.mkdir()
    with closing(sqlite3.connect(match / "duel.sqlite")) as old, closing(sqlite3.connect(folder / "duel.sqlite")) as new:
        old.backup(new)
        with new:
            new.execute("DELETE FROM checkpoint")
    with TemporaryDirectory(prefix="ledger-") as tmp:
        env = dict(os.environ, WINEPREFIX=str((match.parent / "prefix").resolve()), WINEDEBUG="-all",
                   WINEDLLOVERRIDES="mscoree,mshtml=", CHM_MATCH_DATA=str(folder), CHM_MATCH_OPENING=str(match / "Probe.Civ5Save"),
                   CHM_MATCH_VIEW=str(folder / "live"), RUNTIME_DIRECTORY=tmp)
        (folder / "live").mkdir()
        subprocess.run([sys.executable, "-B", "-c", STRAIGHT], cwd=Path(payload).resolve(), env=env, check=True, timeout=150)
    return folder / "live"


def main():
    payload, folder, command = sys.argv[1], Path(sys.argv[2]).resolve(), sys.argv[3:]
    folder.mkdir(parents=True, exist_ok=True)
    database, requests = folder / "site.sqlite3", folder / "requests"
    requests.mkdir()
    site = site_server.build(database, 0)
    Thread(target=site.serve_forever, daemon=True).start()
    store, players = Store(database), []
    for i, invite in enumerate(accounts.create_invites(store, 2, "test")):
        players.append(Browser(site.server_port))
        assert players[i].post("register", invite=invite, name=f"Tester{i}", password=f"long enough {i}")[0] == 200

    def do(player, path, **body):
        status, value = player.post(path, **body)
        assert status == 200, (path, value)
        return value

    room = do(players[0], "rooms", size=2)["code"]
    do(players[1], "room/join", code=room)
    for player in players:
        do(player, "room/lock", code=room, locked=True, size=2, revision=0)
    for player, member in zip(players, players[0].get("room?code=" + room)[1]["members"]):
        do(player, "room/civ", code=room, civ=member["pool"][0])
    codes = [do(player, "room/open", code=room)["code"] for player in players]
    match = folder / "matches/1"

    def until(check, seconds=60):
        end = monotonic() + seconds
        while not check():
            assert monotonic() < end, check
            sleep(.1)

    def started():
        return (match / "worker.log").read_text(errors="replace").count("Recovered to turn")

    def interrupt():
        for kind in ("crash", "aside"):
            until((requests / kind).exists, 400)
            runs = started()
            if kind == "crash":
                crash(match / "live")
            else:
                rooms.set_aside(store, room)
                until(lambda: players[0].get("room?code=" + room)[1]["match"]["state"] == "aside")
                do(players[0], "room/resume", code=room)
            until(lambda: started() > runs)
            print("The match resumed after", kind, flush=True)
            (requests / (kind + ".done")).touch()

    with socket.create_server(("127.0.0.1", 0)) as spare:
        port = spare.getsockname()[1]
    service = subprocess.Popen([sys.executable, "-B", "-u", ROOT / "server/multiplayer/match_service.py",
                                "--database", database, "--folder", folder / "matches",
                                "--payload", stand_in(payload, folder / "payload"),
                                "--host", "127.0.0.1", "--port", str(port), "--listen", "127.0.0.1"],
                               env=dict(os.environ, CHM_TEST_PAYLOAD=str(Path(payload).resolve())))
    Thread(target=interrupt, daemon=True).start()
    try:
        code = subprocess.run(command, env=dict(os.environ, CHM_TEST_SITE=f"127.0.0.1:{site.server_port}",
                                                CHM_TEST_CODES=",".join(codes), CHM_TEST_REQUESTS=f"Z:{requests}")).returncode
        assert code == 0, code
        until(lambda: players[0].get("room?code=" + room)[1]["match"]["state"] == "over")
    finally:
        service.terminate()
        service.wait(30)

    with store.read() as db:
        saved = json.loads(db.execute("SELECT data FROM match_stats").fetchone()["data"])
    live = straight(payload, match, folder / "straight")
    # A plain run has no live map, so it lists no augments.
    whole = stats.summary(live)
    cards = [saved["seats"][str(i)].pop("augments") for i in (0, 1)]
    for seat in whole["seats"].values():
        seat.pop("augments")
    print(json.dumps(dict(saved=saved, augments=cards), indent=1), flush=True)
    assert saved["whole"] and saved == whole, whole

    lines = [json.loads(line) for line in (match / "live" / stats.LEDGER).read_text(encoding="utf-8").splitlines()]
    starts = [row["turn"] for row in lines if row.get("initial")]
    assert starts == [0, 10, 10], starts
    first = next(i for i, row in enumerate(lines) if row.get("event") == "saved" and row["turn"] == 10)
    early = [row["event"] for row in lines[:first] if row["turn"] == 10]
    print("Before the checkpoint of turn 10:", early, lines[first]["seats"], flush=True)
    with closing(sqlite3.connect(match / "duel.sqlite")) as log:
        picks = [log.execute("SELECT COUNT(*) FROM orders WHERE command LIKE ?", (f"duel draft {i} pick %",)).fetchone()[0]
                 for i in (0, 1)]
    # A card such as Transmute: Chaos adds more cards.
    assert all(len(c) >= n for c, n in zip(cards, picks)), (cards, picks)
    print("Passed", flush=True)


if __name__ == "__main__":
    main()
