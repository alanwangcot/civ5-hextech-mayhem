# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Rooms gather players, deal civilizations and queue for the match server.

Every room keeps its own settings and draft. A custom room has them in the custom
column. Its creator can change them all, and its matches never count towards the
scores. A tournament room has them in the terms column, and its creator can only
switch the turn timer. Each map keeps a copy of the settings it was made with.

open   Players come and go. The creator can change the size.
draft  Everyone locked in. Each player holds a pool and locks one civilization.
ready  Every civilization is locked. The room waits for the match server.
playing The match server runs this room. Only one room plays at a time.
aside  A saved, unfinished match. Any of its players can queue it again.
over   The match has a result.
closed The room ended without one.
"""
import json
import secrets
from time import time

from accounts import code
import custom
from draft import CIVS, SIZES, deal, rules
from store import Refuse

GATHERING = ("open", "draft", "ready")
LIVE = "('open','draft','ready','playing')"
IDLE_SECONDS = 1800
AWAY_SECONDS = 20
# A room keeps its whole chat. The page and the game show the latest messages.
CHAT, CHAT_LENGTH, CHAT_BURST, CHAT_SECONDS = 50, 200, 8, 10


def latest(db, room):
    """The room's newest match. A remake adds another."""
    return db.execute("SELECT * FROM matches WHERE room=? ORDER BY map DESC LIMIT 1", (room,)).fetchone()


def terms(db, room):
    """The mod, settings and draft of a room. Its next map is made with them."""
    if text := room["custom"] or room["terms"]:
        return json.loads(text)
    # A tournament room from before rooms kept their own.
    return dict(mod="chm", settings=custom.defaults(room["size"]), draft=dict(rules(db, room["size"]), free=False))


def played(db, room, match):
    """The same for the map being played, which a later change to the room leaves alone."""
    return json.loads(match["terms"]) if match and match["terms"] else terms(db, room)


def said(db, room):
    rows = db.execute("""SELECT chat.id, chat.user, users.name, chat.text FROM chat JOIN users ON users.id = chat.user
        WHERE room=? ORDER BY chat.id DESC LIMIT ?""", (room, CHAT)).fetchall()
    return [dict(id=row["id"], player=row["user"], name=row["name"], text=row["text"]) for row in reversed(rows)]


def speak(db, room, user, text, mark=None):
    """One line of plain text from a player in this room. A launcher repeats a line under the same mark."""
    if mark and db.execute("SELECT 1 FROM chat WHERE room=? AND user=? AND mark=?", (room, user, mark)).fetchone():
        return
    text = "".join(c for c in " ".join(text.split()) if c.isprintable())[:CHAT_LENGTH]
    if not text:
        raise Refuse("bad_request")
    now = time()
    if db.execute("SELECT COUNT(*) FROM chat WHERE room=? AND user=? AND time>?",
                  (room, user, now - CHAT_SECONDS)).fetchone()[0] >= CHAT_BURST:
        raise Refuse("slow_down", 429, seconds=CHAT_SECONDS)
    db.execute("INSERT INTO chat (room,user,time,text,mark) VALUES (?,?,?,?,?)", (room, user, now, text, mark))


class Rooms:
    def __init__(self, store):
        self.store = store
        self.swept = 0

    def _sweep(self, db):
        """Close rooms that every player has left open and walked away from."""
        db.execute("""UPDATE rooms SET state = CASE WHEN EXISTS (SELECT 1 FROM matches WHERE room = rooms.id)
            THEN 'aside' ELSE 'closed' END WHERE state IN ('open','draft','ready') AND NOT EXISTS
            (SELECT 1 FROM members WHERE room = rooms.id AND seen > ?)""", (time() - IDLE_SECONDS,))

    @staticmethod
    def _current(db, user):
        # A match set aside does not stop its players from joining another room.
        return db.execute(f"""SELECT rooms.code FROM members JOIN rooms ON rooms.id = members.room
            WHERE members.user=? AND rooms.state IN {LIVE}""", (user,)).fetchone()

    @staticmethod
    def _room(db, value, *states):
        room = db.execute("SELECT * FROM rooms WHERE code=?", (value,)).fetchone()
        if not room or room["state"] == "closed":
            raise Refuse("room_unknown", 404)
        if states and room["state"] not in states:
            raise Refuse("room_moved_on", 409)
        return room

    @staticmethod
    def _member(db, room, user):
        row = db.execute("SELECT * FROM members WHERE room=? AND user=?", (room["id"], user)).fetchone()
        if not row:
            raise Refuse("not_member", 403)
        return row

    def _owner(self, db, value, user, *states):
        room = self._room(db, value, *states)
        if room["owner"] != user:
            raise Refuse("not_owner", 403)
        return room

    @staticmethod
    def _reopen(db, room):
        """A changed roster or size needs everyone's agreement and a new deal."""
        db.execute("UPDATE members SET locked=0, pool=NULL, civ=NULL WHERE room=?", (room["id"],))
        db.execute("DELETE FROM trades WHERE room=?", (room["id"],))
        db.execute("UPDATE rooms SET state='open', ready=NULL, seed=NULL WHERE id=?", (room["id"],))

    @staticmethod
    def _save(db, room, chosen):
        column = "custom" if room["custom"] else "terms"
        db.execute(f"UPDATE rooms SET {column}=?, revision=revision+1 WHERE id=?", (json.dumps(chosen), room["id"]))

    def _keep(self, db, room, chosen):
        """Save changed settings. Players confirm the new revision."""
        if chosen != terms(db, room):
            self._save(db, room, chosen)
            self._reopen(db, room)

    def _resize(self, db, room, size):
        if size not in SIZES:
            raise Refuse("size")
        if db.execute("SELECT COUNT(*) FROM members WHERE room=?", (room["id"],)).fetchone()[0] > size:
            raise Refuse("too_many_players", 409)
        if size == room["size"]:
            return
        old = terms(db, room)
        if room["custom"]:
            new = dict(old, **{kind: custom.fit(kind, old[kind], size, room["size"]) for kind in custom.KINDS})
        else:
            # Each size has its own tournament map. Only the switched-off timer stays.
            new = custom.fresh(db, size)
            if not old["settings"]["timer"]:
                new["settings"]["timer"] = 0
        self._save(db, room, new)
        db.execute("UPDATE rooms SET size=? WHERE id=?", (size, room["id"]))
        self._reopen(db, room)

    def current(self, user):
        with self.store.read() as db:
            row = self._current(db, user)
        return row["code"] if row else None

    def lobby(self):
        now = time()
        if now - self.swept > 60:
            self.swept = now
            with self.store.write() as db:
                self._sweep(db)
        with self.store.read() as db:
            return [dict(row, custom=bool(row["custom"])) for row in db.execute(f"""SELECT rooms.code, rooms.size, rooms.state,
                rooms.custom IS NOT NULL AS custom, users.name AS owner, (SELECT COUNT(*) FROM members WHERE room = rooms.id) AS players
                FROM rooms JOIN users ON users.id = rooms.owner WHERE rooms.state IN {LIVE}
                ORDER BY rooms.state='playing' DESC, rooms.created""")]

    def unfinished(self, user):
        with self.store.read() as db:
            return [row["code"] for row in db.execute("""SELECT rooms.code FROM members JOIN rooms ON rooms.id = members.room
                WHERE members.user=? AND rooms.state='aside' ORDER BY rooms.created""", (user,))]

    def create(self, user, size, kind="tournament"):
        if kind not in ("tournament", "custom"):
            raise Refuse("bad_request")
        if size not in SIZES:
            raise Refuse("size")
        now = time()
        with self.store.write() as db:
            self._sweep(db)
            if self._current(db, user):
                raise Refuse("in_room", 409)
            value = code(6)
            while db.execute("SELECT 1 FROM rooms WHERE code=?", (value,)).fetchone():
                value = code(6)
            column = "custom" if kind == "custom" else "terms"
            room = db.execute(f"INSERT INTO rooms (code,owner,size,state,created,{column}) VALUES (?,?,?,'open',?,?)",
                              (value, user, size, now, json.dumps(custom.fresh(db, size)))).lastrowid
            db.execute("INSERT INTO members (room,user,joined,seen) VALUES (?,?,?,?)", (room, user, now, now))
        return value

    def view(self, value, user):
        """Everyone signed in may see the room and every pool."""
        now = time()
        with self.store.read() as db:
            room = self._room(db, value)
            rows = db.execute("""SELECT members.*, users.name FROM members JOIN users ON users.id = members.user
                WHERE room=? ORDER BY joined, user""", (room["id"],)).fetchall()
            trades = [[t["giver"], t["taker"]] for t in
                      db.execute("SELECT giver, taker FROM trades WHERE room=?", (room["id"],))]
            match = latest(db, room["id"])
            chosen = played(db, room, match)
            seats = [s["user"] for s in db.execute("SELECT user FROM seats WHERE match=? ORDER BY seat",
                                                   (match["id"],))] if match else []
            chat = said(db, room["id"])
            ahead = db.execute("""SELECT COUNT(*) FROM rooms WHERE state='playing' OR (state='ready' AND ready < ?)""",
                               (room["ready"],)).fetchone()[0] if room["state"] == "ready" else 0
        mine = next((m for m in rows if m["user"] == user), None)
        if mine and mine["seen"] < now - 5:
            with self.store.write() as db:
                db.execute("UPDATE members SET seen=? WHERE room=? AND user=?", (now, room["id"], user))
        return dict(
            code=room["code"], size=room["size"], state=room["state"], owner=room["owner"], seed=room["seed"],
            custom=bool(room["custom"]), revision=room["revision"], **chosen,
            trades=trades, ahead=ahead, chat=chat,
            match=match and dict(
                id=f"m{match['id']}", map=match["map"], state=match["state"], seats=seats, failed=bool(match["error"]),
                starts=None if match["starts"] is None else max(0, round(match["starts"] - now)),
                status=json.loads(match["status"]) if match["status"] else None,
                result=json.loads(match["result"]) if match["result"] else None),
            members=[dict(id=m["user"], name=m["name"], locked=bool(m["locked"]), civ=m["civ"],
                          pool=json.loads(m["pool"]) if m["pool"] else None,
                          ready=bool(m["ready"]), opened=bool(m["opened"] and m["opened"] > now - AWAY_SECONDS),
                          here=m["user"] == user or m["seen"] > now - AWAY_SECONDS) for m in rows])

    def join(self, value, user):
        now = time()
        with self.store.write() as db:
            self._sweep(db)
            room = self._room(db, value)
            if db.execute("SELECT 1 FROM members WHERE room=? AND user=?", (room["id"], user)).fetchone():
                return
            self._room(db, value, "open")
            if self._current(db, user):
                raise Refuse("in_room", 409)
            count = db.execute("SELECT COUNT(*) FROM members WHERE room=?", (room["id"],)).fetchone()[0]
            if count >= room["size"]:
                raise Refuse("room_full", 409)
            db.execute("INSERT INTO members (room,user,joined,seen) VALUES (?,?,?,?)", (room["id"], user, now, now))

    def _remove(self, db, room, user):
        self._member(db, room, user)
        if latest(db, room["id"]):
            # A match in progress keeps its players.
            raise Refuse("room_moved_on", 409)
        db.execute("DELETE FROM launches WHERE room=? AND user=?", (room["id"], user))
        db.execute("DELETE FROM members WHERE room=? AND user=?", (room["id"], user))
        self._reopen(db, room)
        if room["owner"] == user:
            heir = db.execute("SELECT user FROM members WHERE room=? ORDER BY joined, user LIMIT 1",
                              (room["id"],)).fetchone()
            if heir:
                db.execute("UPDATE rooms SET owner=? WHERE id=?", (heir["user"], room["id"]))
            else:
                db.execute("UPDATE rooms SET state='closed' WHERE id=?", (room["id"],))

    def say(self, value, user, text):
        with self.store.write() as db:
            room = self._room(db, value)
            self._member(db, room, user)
            speak(db, room["id"], user, text)

    def leave(self, value, user):
        with self.store.write() as db:
            self._remove(db, self._room(db, value, *GATHERING), user)

    def resume(self, value, user):
        """Queue a match that was set aside."""
        with self.store.write() as db:
            room = self._room(db, value, "aside")
            self._member(db, room, user)
            for m in db.execute("SELECT user FROM members WHERE room=?", (room["id"],)).fetchall():
                if self._current(db, m["user"]):
                    raise Refuse("in_room" if m["user"] == user else "player_busy", 409)
            now = time()
            db.execute("UPDATE rooms SET state='ready', ready=? WHERE id=?", (now, room["id"]))
            db.execute("UPDATE members SET seen=? WHERE room=? AND user=?", (now, room["id"], user))

    def shelve(self, value, user):
        """Take a saved match out of the queue again."""
        with self.store.write() as db:
            room = self._room(db, value, "ready")
            self._member(db, room, user)
            if not latest(db, room["id"]):
                raise Refuse("room_moved_on", 409)
            db.execute("UPDATE rooms SET state='aside' WHERE id=?", (room["id"],))

    def remove(self, value, user, target):
        with self.store.write() as db:
            room = self._owner(db, value, user, *GATHERING)
            if target == user:
                raise Refuse("not_member")
            self._remove(db, room, target)

    def resize(self, value, user, size):
        with self.store.write() as db:
            self._resize(db, self._owner(db, value, user, "open"), size)

    def timer(self, value, user, on):
        """Switch the turn timer, the one setting a tournament room's creator can change."""
        with self.store.write() as db:
            room = self._owner(db, value, user, "open")
            chosen = terms(db, room)
            old = chosen["settings"]
            if bool(old["timer"]) != on:
                timer = custom.usual_timer(db, room["size"], old["speed"]) if on else 0
                self._keep(db, room, dict(chosen, settings=dict(old, timer=timer)))

    def customize(self, value, user, kind, wanted, *, fit=False):
        """Replace a custom room's settings or its draft. Everyone has to lock in again."""
        with self.store.write() as db:
            room = self._owner(db, value, user, "open")
            if not room["custom"]:
                raise Refuse("not_custom", 409)
            check = custom.fit if fit else custom.check
            self._keep(db, room, dict(terms(db, room), **{kind: check(kind, wanted, room["size"])}))

    def chosen(self, value, kind):
        """A custom room's settings or draft, to save as a preset."""
        with self.store.read() as db:
            room = self._room(db, value)
        if not room["custom"] or kind not in custom.KINDS:
            raise Refuse("not_custom", 409)
        return json.loads(room["custom"])[kind]

    def lock(self, value, user, locked, size, revision=None):
        """The player confirms the size and settings on their own screen. A late click cannot agree to new ones."""
        with self.store.write() as db:
            room = self._room(db, value, "open")
            self._member(db, room, user)
            if locked and (size != room["size"] or revision != room["revision"]):
                raise Refuse("room_moved_on", 409)
            db.execute("UPDATE members SET locked=? WHERE room=? AND user=?", (locked, room["id"], user))
            rows = db.execute("SELECT user, locked FROM members WHERE room=? ORDER BY joined, user",
                              (room["id"],)).fetchall()
            if len(rows) < room["size"] or not all(m["locked"] for m in rows):
                return
            seed, draft = secrets.token_hex(8), terms(db, room)["draft"]
            if draft["free"]:
                db.execute("UPDATE rooms SET state='draft' WHERE id=?", (room["id"],))
                return
            for m, pool in zip(rows, deal(seed, len(rows), draft["options"], draft["bans"])):
                db.execute("UPDATE members SET pool=? WHERE room=? AND user=?",
                           (json.dumps(pool), room["id"], m["user"]))
            db.execute("UPDATE rooms SET state='draft', seed=? WHERE id=?", (seed, room["id"]))

    def choose(self, value, user, civ):
        with self.store.write() as db:
            room = self._room(db, value, "draft")
            member = self._member(db, room, user)
            if member["civ"]:
                raise Refuse("civ_locked", 409)
            draft = terms(db, room)["draft"]
            if civ not in (CIVS.keys() - set(draft["bans"]) if draft["free"] else json.loads(member["pool"])):
                raise Refuse("civ_unknown", 409)
            if db.execute("SELECT 1 FROM members WHERE room=? AND civ=?", (room["id"], civ)).fetchone():
                raise Refuse("civ_taken", 409)
            db.execute("UPDATE members SET civ=? WHERE room=? AND user=?", (civ, room["id"], user))
            db.execute("DELETE FROM trades WHERE room=? AND ? IN (giver, taker)", (room["id"], user))
            if not db.execute("SELECT 1 FROM members WHERE room=? AND civ IS NULL", (room["id"],)).fetchone():
                db.execute("UPDATE rooms SET state='ready', ready=? WHERE id=?", (time(), room["id"]))

    def _traders(self, db, value, giver, taker):
        room = self._room(db, value, "draft")
        if giver == taker:
            raise Refuse("not_member")
        if terms(db, room)["draft"]["free"]:
            # A free pick has no pools to trade.
            raise Refuse("offer_gone", 409)
        pair = [self._member(db, room, user) for user in (giver, taker)]
        if any(m["civ"] for m in pair):
            raise Refuse("civ_locked", 409)
        return room, pair

    def offer(self, value, user, target):
        with self.store.write() as db:
            room, _ = self._traders(db, value, user, target)
            db.execute("INSERT OR IGNORE INTO trades VALUES (?,?,?)", (room["id"], user, target))

    def withdraw(self, value, user, giver, taker):
        """Either side can drop an offer."""
        if user not in (giver, taker):
            raise Refuse("not_member", 403)
        with self.store.write() as db:
            room = self._room(db, value, "draft")
            db.execute("DELETE FROM trades WHERE room=? AND giver=? AND taker=?", (room["id"], giver, taker))

    def accept(self, value, user, giver):
        with self.store.write() as db:
            room, pair = self._traders(db, value, giver, user)
            if not db.execute("SELECT 1 FROM trades WHERE room=? AND giver=? AND taker=?",
                              (room["id"], giver, user)).fetchone():
                raise Refuse("offer_gone", 409)
            for m, other in (pair, pair[::-1]):
                db.execute("UPDATE members SET pool=? WHERE room=? AND user=?", (other["pool"], room["id"], m["user"]))
            # Other offers were made for the pools these two no longer hold.
            db.execute("DELETE FROM trades WHERE room=? AND (giver IN (?,?) OR taker IN (?,?))",
                       (room["id"], giver, user, giver, user))


# Called only from the separate administrator process.
def change(store, value, kind, wanted):
    """Set any room's settings, draft, mod, size or timer.

    Before a map exists everyone confirms again. After that a change waits for the
    room's next map. Only the timer also belongs to the current one.
    """
    rooms = Rooms(store)
    with store.write() as db:
        room = rooms._room(db, value, *GATHERING, "playing", "aside")
        match, chosen = latest(db, room["id"]), terms(db, room)
        if match and kind not in ("settings", "timer"):
            raise Refuse("room_moved_on", 409)
        if kind == "size":
            return rooms._resize(db, room, wanted)
        if kind == "timer":
            new = dict(chosen, settings=custom.check("settings", dict(chosen["settings"], timer=wanted), room["size"]))
        elif kind in custom.CHECKS:
            new = dict(chosen, **{kind: custom.check(kind, wanted, room["size"])})
        else:
            raise Refuse("bad_request")
        if not match:
            return rooms._keep(db, room, new)
        now = played(db, room, match)
        if kind == "timer":
            now["settings"] = custom.check("settings", dict(now["settings"], timer=wanted), room["size"])
        db.execute("UPDATE matches SET terms=? WHERE id=?", (json.dumps(now), match["id"]))
        if new != chosen:
            rooms._save(db, room, new)


def close(store, value):
    """End a room without a result. The match server stops a match that no longer plays."""
    with store.write() as db:
        if not db.execute(f"UPDATE rooms SET state='closed' WHERE code=? AND (state IN {LIVE} OR state='aside')",
                          (value,)).rowcount:
            raise Refuse("room_unknown", 404)


def set_aside(store, value):
    with store.write() as db:
        if not db.execute("UPDATE rooms SET state='aside' WHERE code=? AND state='playing'", (value,)).rowcount:
            raise Refuse("room_unknown", 404)


def kick(store, value, user):
    rooms = Rooms(store)
    with store.write() as db:
        rooms._remove(db, rooms._room(db, value, *GATHERING), user)
