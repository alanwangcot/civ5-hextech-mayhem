# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Pause the running match for an update and let it go on afterwards. chm-match runs this as the panel's account.

    hold.py DATABASE pause          prints what resume needs, or nothing when there is no match to pause
    hold.py DATABASE resume TEXT
    hold.py DATABASE games FOLDER   prints releases needed for play or offline save exports
"""
import json
from pathlib import Path
import sys
from time import sleep, time

import controls
import rooms
from store import Refuse, Store

PAUSE_SECONDS, READ_SECONDS, RETURN_SECONDS = 20, 5, 120


def running(store):
    """The room being played and its match's last report, once players can be in it."""
    with store.read() as db:
        room = db.execute("SELECT * FROM rooms WHERE state='playing'").fetchone()
        match = room and rooms.latest(db, room["id"])
        return (room["code"], json.loads(match["status"] or "{}")) if match and match["state"] == "open" else (None, {})


def until(test, seconds):
    end = time() + seconds
    while not (found := test()) and time() < end:
        sleep(.2)
    return found


def pause(store, read=READ_SECONDS):
    code, status = running(store)
    # A match that a player has paused stays paused after the update.
    if not code or status.get("paused") or status.get("over"):
        return ""
    try:
        # A match from before these updates doesn't know their notice.
        controls.send(store, code, "update" if status.get("run") else "pause")
    except Refuse:
        return ""
    if not until(lambda: running(store)[1].get("paused"), PAUSE_SECONDS):
        return ""
    sleep(read)  # Long enough to read the notice
    return json.dumps(dict(code=code, seats=status.get("seats", []), run=status.get("run")))


def resume(store, text, seconds=RETURN_SECONDS):
    """Wait for the players' games to connect again. Whoever stays away is then treated like any absent player."""
    held = json.loads(text)

    def back():
        code, status = running(store)
        # The last report from before the update still stands until the match runs again.
        return code == held["code"] and (not held["run"] or status.get("run") != held["run"]) and set(held["seats"]) <= set(status.get("seats", []))
    returned = until(back, seconds)
    try:
        controls.send(store, held["code"], "unpause")
    except Refuse:
        return False  # The match has ended or could not start again.
    return bool(returned)


def games(store, folder):
    """Keep the original worker, game core and signed player package together.

    A finished map can be reconstructed from its orders only with its original game.
    The note names /opt/chm-match/releases/NAME/games/chm/run_match.py.
    """
    found = set()
    with store.read() as db:
        for row in db.execute("""SELECT m.id FROM matches m JOIN rooms r ON r.id=m.room
                              WHERE (m.state != 'over' AND r.state NOT IN ('over','closed'))
                              OR (m.state='over' AND NOT m.void AND json_extract(m.result,'$.reason')!='remake')"""):
            note = folder / str(row["id"]) / "package"
            if note.is_file() and (parts := Path(note.read_text(encoding="utf-8")).parts)[-4:-3]:
                found.add(parts[-4])
    return sorted(found)


if __name__ == "__main__":
    store = Store(Path(sys.argv[1]))
    if sys.argv[2] == "pause":
        print(pause(store))
    elif sys.argv[2] == "games":
        print(*games(store, Path(sys.argv[3])), sep="\n")
    else:
        print("Everyone is back." if resume(store, sys.argv[3]) else "Not everyone is back yet.")
