# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""The administrator's orders to a match. Called only from the separate administrator process.

The match service copies them into the match's private folder. The match's own rules
carry out each one once, in order, and report the last number in its status.
"""
import json
from time import time

import rooms
from store import Refuse

KINDS = ("pause", "unpause", "update", "timer", "computer", "restore", "remake", "end")


def _add(db, match, kind, data):
    db.execute("INSERT INTO controls (match,kind,data,made) VALUES (?,?,?,?)", (match, kind, json.dumps(data), time()))


def set_timer(store, code, seconds):
    """Every turn's length from now on, for the current map and later ones."""
    # This also checks the value.
    rooms.change(store, code, "timer", seconds)
    with store.write() as db:
        room = rooms.Rooms._room(db, code)
        if (match := rooms.latest(db, room["id"])) and match["state"] != "over":
            _add(db, match["id"], "timer", dict(seconds=seconds))


def send(store, code, kind, seat=None):
    """seat is the player concerned. For an end it is any seat of the winning side, or None for no result."""
    if kind not in KINDS or kind == "timer" or (seat is None) != (kind not in ("computer", "restore", "end")) and kind != "end":
        raise Refuse("bad_request")
    with store.write() as db:
        # A saved match can only be ended. Everything else needs the running game.
        room = rooms.Rooms._room(db, code, "playing", *(["aside"] if kind == "end" else []))
        match = rooms.latest(db, room["id"])
        if not match or match["state"] != ("open" if room["state"] == "playing" else "aside"):
            raise Refuse("match_busy", 409)
        if seat is not None and seat not in range(room["size"]):
            raise Refuse("bad_request")
        if kind == "end" and seat is not None and room["state"] == "aside" and not sides(room, match):
            raise Refuse("no_sides", 409)
        _add(db, match["id"], kind, dict() if kind in ("pause", "unpause", "update", "remake") else
             dict(winner=seat) if kind == "end" else dict(seat=seat))


def change_augment(store, code, seat, card, power):
    """Give a player an augment with the strength of one round, 1 to 8. A strength of 0 removes it."""
    if not 0 < card < 10000 or power not in range(9):
        raise Refuse("bad_request")
    with store.write() as db:
        room = rooms.Rooms._room(db, code, "playing")
        match = rooms.latest(db, room["id"])
        if not match or match["state"] != "open":
            raise Refuse("match_busy", 409)
        # The match says whether its rules allow this. Only tournament matches do.
        if not json.loads(match["status"] or "{}").get("tools"):
            raise Refuse("no_augments", 409)
        if seat not in range(room["size"]):
            raise Refuse("bad_request")
        _add(db, match["id"], "augment", dict(seat=seat, card=card, power=power))


def sides(room, match):
    """The two sides as the match last reported them. In a two-player match they are clear from the start."""
    status = json.loads(match["status"] or "{}")
    return status.get("sides") or ([[0], [1]] if room["size"] == 2 else None)


def recent(db, match):
    """The latest orders for the panel, and whether each was carried out or refused by the game."""
    status = json.loads(match["status"] or "{}")
    last, refused = status.get("controlled", 0), status.get("refused", ())
    return [dict(id=c["id"], kind=c["kind"], made=c["made"], done=c["id"] <= last or match["state"] == "over",
                 refused=c["id"] in refused, **json.loads(c["data"]))
            for c in db.execute("SELECT * FROM controls WHERE match=? ORDER BY id DESC LIMIT 6", (match["id"],))]


# The match service calls these two.
def deliver(store, match, folder):
    """Write the match's whole list of orders when there is a new one."""
    with store.read() as db:
        rows = db.execute("SELECT * FROM controls WHERE match=? ORDER BY id", (match,)).fetchall()
    if all(row["done"] for row in rows):
        return
    partial = folder / "controls.partial"
    partial.write_text(json.dumps([dict(id=r["id"], kind=r["kind"], data=json.loads(r["data"])) for r in rows]), encoding="utf-8")
    partial.replace(folder / "controls.json")
    with store.write() as db:
        db.execute("UPDATE controls SET done=? WHERE match=? AND id<=? AND done IS NULL", (time(), match, rows[-1]["id"]))


def settled(store):
    """A saved match that the administrator ended, with its result. Its game doesn't have to run for that."""
    sql = """SELECT controls.id, controls.data, controls.match FROM controls JOIN matches ON matches.id = controls.match
        JOIN rooms ON rooms.id = matches.room WHERE controls.done IS NULL AND controls.kind='end' AND matches.state='aside'
        AND rooms.state='aside' ORDER BY controls.id LIMIT 1"""
    with store.read() as db:
        if not (row := db.execute(sql).fetchone()):
            return None
        match = db.execute("SELECT * FROM matches WHERE id=?", (row["match"],)).fetchone()
        room = db.execute("SELECT * FROM rooms WHERE id=?", (match["room"],)).fetchone()
    with store.write() as db:
        db.execute("UPDATE controls SET done=? WHERE id=?", (time(), row["id"]))
    both, winner = sides(room, match), json.loads(row["data"])["winner"]
    if winner is not None and not both:
        # The game stopped before it knew the sides, just as this order arrived.
        return None
    return room, match, dict(
        reason="stopped" if winner is None else "decided", turn=json.loads(match["status"] or "{}").get("turn", 0), sides=both,
        winner=None if winner is None else next(i for i, side in enumerate(both) if winner in side))
