# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""The link between a room on the website and a player's launcher.

A player's one-time code gives their launcher a token for this room only. The
token cannot sign in, change the account or act for anyone else.
"""
import json
import secrets
from time import time

from accounts import Brake, code, digest, tidy
import custom
from rooms import Rooms, latest, played, said, speak
from store import Refuse
import watch

CODE_SECONDS = 600
TOKEN_SECONDS = 7 * 86400
COUNTDOWN = 10
# A launcher reports every second or two.
OPEN_SECONDS = 15


class Play:
    def __init__(self, store):
        self.store, self.brake = store, Brake(20, 300)

    def code(self, value, user):
        """A short code for this player's own launcher. A new one replaces the last."""
        with self.store.write() as db:
            room = Rooms._room(db, value, "ready", "playing")
            Rooms._member(db, room, user)
            now, made = time(), code(10)
            db.execute("DELETE FROM launches WHERE expires < ? OR (code AND room=? AND user=?)", (now, room["id"], user))
            db.execute("INSERT INTO launches VALUES (?,?,?,1,?)", (digest(made), room["id"], user, now + CODE_SECONDS))
        return made

    def redeem(self, address, value):
        self.brake.check(address)
        token = secrets.token_urlsafe(32)
        with self.store.write() as db:
            row = db.execute("""DELETE FROM launches WHERE hash=? AND code AND expires > ?
                RETURNING room, user""", (digest(tidy(value)), time())).fetchone()
            if row:
                # One launcher for each player. An older one stops following the room.
                db.execute("DELETE FROM launches WHERE NOT code AND room=? AND user=?", (row["room"], row["user"]))
                db.execute("INSERT INTO launches VALUES (?,?,?,0,?)",
                           (digest(token), row["room"], row["user"], time() + TOKEN_SECONDS))
            else:
                row = watch.redeem(db, value, token)
        if not row:
            self.brake.fail(address)
            raise Refuse("code_wrong", 403)
        return token

    @staticmethod
    def _place(db, key):
        """The room and player that a launcher's token names."""
        row = db.execute("""SELECT launches.room, launches.user FROM launches
            JOIN users ON users.id = launches.user JOIN members ON members.room = launches.room
            AND members.user = launches.user WHERE launches.hash=? AND NOT code AND expires > ? AND NOT disabled""",
                         (key, time())).fetchone()
        if not row:
            raise Refuse("signed_out", 401)
        return row

    def say(self, token, text, mark=None):
        """A chat line typed on the game's room screen."""
        with self.store.write() as db:
            if watch.place(db, digest(token)):
                return
            row = self._place(db, digest(token))
            speak(db, row["room"], row["user"], text, mark)

    def follow(self, token, ready):
        """What this launcher should do now. It also reports its player's ready button."""
        now, key = time(), digest(token)
        with self.store.write() as db:
            if spectator := watch.follow(db, key):
                return spectator
            row = self._place(db, key)
            room = db.execute("SELECT * FROM rooms WHERE id=?", (row["room"],)).fetchone()
            match = latest(db, room["id"])
            playing = room["state"] == "playing" and match["state"] == "open"
            db.execute("UPDATE launches SET expires=? WHERE hash=?", (now + TOKEN_SECONDS, key))
            db.execute("UPDATE members SET seen=?, opened=?, ready=? WHERE room=? AND user=?",
                       (now, now, ready and playing, room["id"], row["user"]))
            players = db.execute("""SELECT users.id, users.name, members.civ, members.ready, members.opened FROM members
                JOIN users ON users.id = members.user WHERE room=? ORDER BY joined, users.id""", (room["id"],)).fetchall()
            invitation = starts = None
            if playing:
                starts = match["starts"]
                if starts is None or starts > now and not match["again"]:
                    here = all(p["ready"] and p["opened"] > now - OPEN_SECONDS for p in players)
                    # Anyone can still step back during the countdown.
                    fresh = (starts or now + COUNTDOWN) if here else None
                    if fresh != starts:
                        db.execute("UPDATE matches SET starts=? WHERE id=?", (fresh, match["id"]))
                    starts = fresh
                invitation = db.execute("SELECT invitation FROM seats WHERE match=? AND user=?",
                                        (match["id"], row["user"])).fetchone()["invitation"]
            chat, chosen = said(db, room["id"]), played(db, room, match)
        status = json.loads(match["status"]) if match and match["status"] else {}
        return dict(
            room=room["code"], size=room["size"], state=room["state"], you=row["user"], owner=room["owner"],
            settings=custom.summary(chosen["settings"], not room["custom"], chosen["mod"]), chat=chat,
            players=[dict(id=p["id"], name=p["name"], civ=p["civ"], ready=bool(p["ready"]),
                          here=bool(p["opened"] and p["opened"] > now - OPEN_SECONDS)) for p in players],
            match=match and dict(id=match["id"], map=match["map"], state=match["state"], turn=status.get("turn", 0),
                                 result=json.loads(match["result"]) if match["result"] else None),
            starts=None if starts is None else max(0, round(starts - now, 2)),
            invitation=invitation and json.loads(invitation))
