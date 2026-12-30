# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""The administrator's way into a running match as a spectator.

Only the separate administrator process makes a code. It works once, like a player's
launch code, and gives the launcher a token that can follow this room and nothing else.
The match itself hands out a ticket for watching, which opens the whole map but no seat.
"""
import json
from time import time

from accounts import code as new_code, digest, tidy
import custom
import rooms

CODE_SECONDS, TOKEN_SECONDS = 120, 12 * 3600


def code(store, value):
    with store.write() as db:
        room = rooms.Rooms._room(db, value, "playing")
        now, made = time(), new_code(10)
        db.execute("DELETE FROM watches WHERE expires < ? OR (code AND room=?)", (now, room["id"]))
        db.execute("INSERT INTO watches VALUES (?,?,1,?)", (digest(made), room["id"], now + CODE_SECONDS))
    return made


# The website calls these for a launcher that no player's code belongs to.
def redeem(db, value, token):
    row = db.execute("DELETE FROM watches WHERE hash=? AND code AND expires > ? RETURNING room",
                     (digest(tidy(value)), time())).fetchone()
    if row:
        # As for a player, an older launcher stops following the room.
        db.execute("DELETE FROM watches WHERE NOT code AND room=?", (row["room"],))
        db.execute("INSERT INTO watches VALUES (?,?,0,?)", (digest(token), row["room"], time() + TOKEN_SECONDS))
    return row


def place(db, key):
    return db.execute("SELECT room FROM watches WHERE hash=? AND NOT code AND expires > ?", (key, time())).fetchone()


def follow(db, key):
    """What a player's launcher would hear, without a seat or a ready button.

    No chat, as from a site without one: the launcher would look for its own player's name."""
    if not (row := place(db, key)):
        return None
    room = db.execute("SELECT * FROM rooms WHERE id=?", (row["room"],)).fetchone()
    match = rooms.latest(db, room["id"])
    ticket = match and room["state"] == "playing" and match["state"] == "open" and db.execute(
        "SELECT invitation FROM watch_tickets WHERE match=?", (match["id"],)).fetchone()
    players = db.execute("""SELECT users.id, users.name, members.civ FROM members JOIN users ON users.id = members.user
        WHERE room=? ORDER BY joined, users.id""", (room["id"],)).fetchall()
    status = json.loads(match["status"]) if match and match["status"] else {}
    return dict(
        room=room["code"], size=room["size"], state=room["state"], you=0, owner=room["owner"], watching=True,
        settings=custom.summary(rooms.played(db, room, match)["settings"], scored=not room["custom"]), chat=None,
        players=[dict(id=p["id"], name=p["name"], civ=p["civ"], ready=True, here=True) for p in players],
        match=match and dict(id=match["id"], map=match["map"], state=match["state"], turn=status.get("turn", 0),
                             result=json.loads(match["result"]) if match["result"] else None),
        starts=0 if ticket else None, invitation=json.loads(ticket["invitation"]) if ticket else None)


# The match service calls this once a map is open.
def keep(db, match, folder):
    try:
        ticket = json.loads((folder / "watch.chmjoin").read_text(encoding="ascii"))
    except FileNotFoundError:
        return  # A game package from before watching
    db.execute("INSERT OR REPLACE INTO watch_tickets VALUES (?,?)", (match, json.dumps(ticket)))
