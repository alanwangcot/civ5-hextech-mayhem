#!/usr/bin/env python3
# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Play the website's rooms, one match at a time.

This process and the website share only the room database. Each map runs in its
own process and folder. run_match.py there never sees accounts or other rooms.
"""
import argparse
import json
import os
from pathlib import Path
import secrets
import signal
import subprocess
import sys
from time import sleep, time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "web")]
import controls
from draft import CIVS
from rooms import latest, played, terms
import stats
from store import Store
import watch
from save_replay import SaveJobs

EMPTY_SECONDS = 1800
# A player in the room screen has not joined the game yet, but is not gone.
MENU_SECONDS = 60
REMAKE_BEFORE = {2: 15, 4: 15, 6: 20, 8: 20}


class Worker:
    """One game in its own process group."""

    def __init__(self, command, folder, prefix):
        self.folder = folder
        with (folder / "worker.log").open("ab") as log:
            self.process = subprocess.Popen([*command, folder], stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                            start_new_session=True, env=dict(os.environ, WINEPREFIX=str(prefix)))

    def running(self):
        return self.process.poll() is None

    def stop(self):
        # Every accepted order is already in the journal.
        for sent in (signal.SIGTERM, signal.SIGKILL):
            try:
                os.killpg(self.process.pid, sent)
                self.process.wait(12)
            except ProcessLookupError:
                break
            except subprocess.TimeoutExpired:
                continue
        self.process.wait()

    def status(self):
        try:
            return json.loads((self.folder / "status.json").read_text(encoding="utf-8"))
        except FileNotFoundError:
            return None


class Service:
    def __init__(self, store, folder, command, host, port, listen=None, empty=EMPTY_SECONDS):
        self.store, self.folder, self.command = store, Path(folder), command
        self.host, self.port, self.listen, self.empty = host, port, listen, empty
        self.worker = self.match = self.room = self.shown = self.quiet = None
        self.exports = SaveJobs(store, self.folder, Worker)

    def step(self):
        if ended := controls.settled(self.store):
            room, match, over = ended
            self.finish(room, match, self.folder / str(match["id"]), over)
        if self.worker:
            self.watch()
        elif chosen := self.take():
            self.exports.interrupt()
            self.launch(*chosen)
        else:
            self.exports.idle()

    def take(self):
        with self.store.write() as db:
            # A match still marked as playing was interrupted by a restart of this service.
            room = db.execute("""SELECT * FROM rooms WHERE state IN ('playing','ready')
                ORDER BY state='playing' DESC, ready LIMIT 1""").fetchone()
            if not room:
                return None
            db.execute("UPDATE rooms SET state='playing' WHERE id=?", (room["id"],))
            match = latest(db, room["id"])
            if not match or match["state"] == "over":
                match = self.new_map(db, room, match)
                if not match:
                    # One damaged room must not block every other.
                    print(f"Room {room['code']} is not a complete draft", flush=True)
                    db.execute("UPDATE rooms SET state='closed' WHERE id=?", (room["id"],))
                    return None
            else:
                # A map from before maps kept their settings gets its room's.
                db.execute("UPDATE matches SET state='making', error=NULL, terms=? WHERE id=?",
                           (json.dumps(played(db, room, match)), match["id"]))
                match = latest(db, room["id"])
            seats = db.execute("SELECT s.civ, u.name FROM seats s JOIN users u ON u.id=s.user WHERE s.match=? ORDER BY s.seat",
                               (match["id"],)).fetchall()
            return room, match, seats

    @staticmethod
    def new_map(db, room, previous):
        members = db.execute("SELECT user, civ FROM members WHERE room=?", (room["id"],)).fetchall()
        if len(members) != room["size"] or any(m["civ"] not in CIVS for m in members):
            return None
        # The game draws a new order of the seats each turn. Shuffle them anyway.
        secrets.SystemRandom().shuffle(members)
        number = previous["map"] + 1 if previous else 1
        match = db.execute("INSERT INTO matches (room,map,state,again,created,terms) VALUES (?,?,'making',?,?,?)",
                           (room["id"], number, bool(previous), time(), json.dumps(terms(db, room)))).lastrowid
        db.executemany("INSERT INTO seats (match,seat,user,civ) VALUES (?,?,?,?)",
                       [(match, i, m["user"], m["civ"]) for i, m in enumerate(members)])
        return latest(db, room["id"])

    def launch(self, room, match, seats):
        folder = self.folder / str(match["id"])
        folder.mkdir(mode=0o750, parents=True, exist_ok=True)
        # The last report belongs to the previous run of this map.
        (folder / "status.json").unlink(missing_ok=True)
        chosen = json.loads(match["terms"])
        timer = chosen["settings"]["timer"]
        settings = dict(civs=["CIVILIZATION_" + seat["civ"] for seat in seats], host=self.host, port=self.port, listen=self.listen,
                        rules=dict(timer=True if timer == "auto" else timer, remakeBefore=REMAKE_BEFORE[room["size"]],
                                   names=[seat["name"] for seat in seats], tools=not room["custom"] and chosen["mod"] == "chm"),
                        settings=chosen["settings"], mod=chosen["mod"])
        (folder / "match.json").write_text(json.dumps(settings), encoding="utf-8")
        self.room, self.match, self.shown, self.quiet = room, match, None, time()
        self.worker = Worker(self.package(room, match, folder), folder, self.folder / "prefix")
        print(f"Room {room['code']}, map {match['map']}: starting", flush=True)

    def package(self, room, match, folder):
        """The command for the game package this map began with. An update must not change it, because a saved
        match opens only in its own build. The players' games also run that build, so a remake stays on it."""
        note, script = folder / "package", self.command[-1]
        if not note.exists():
            if match["again"]:
                with self.store.read() as db:
                    earlier = db.execute("SELECT id FROM matches WHERE room=? AND map=?", (room["id"], match["map"] - 1)).fetchone()
                before = self.folder / str(earlier["id"]) / "package" if earlier else note
                script = before.read_text(encoding="utf-8") if before.exists() else script
            note.write_text(str(script), encoding="utf-8")
        kept = Path(note.read_text(encoding="utf-8"))
        return [*self.command[:-1], kept if kept.is_file() else self.command[-1]]

    def watch(self):
        with self.store.read() as db:
            state = db.execute("SELECT state FROM rooms WHERE id=?", (self.room["id"],)).fetchone()["state"]
            here = db.execute("SELECT 1 FROM members WHERE room=? AND opened > ?",
                              (self.room["id"], time() - MENU_SECONDS)).fetchone()
        running, status = self.worker.running(), self.worker.status()
        if state != "playing":
            return self.stop("dropped" if state == "closed" else "aside")
        if status and status != self.shown:
            self.show(status)
        if status and status["over"]:
            # The game ends its own sessions first.
            if not running:
                self.finish(self.room, self.match, self.worker.folder, status["over"])
                self.worker = None
            return None
        if not running:
            return self.stop("aside", error=f"The game stopped ({self.worker.process.returncode})")
        controls.deliver(self.store, self.match["id"], self.worker.folder)
        if here or status and status["seats"]:
            self.quiet = time()
        elif time() - self.quiet > self.empty:
            self.stop("aside")

    def show(self, status):
        with self.store.write() as db:
            db.execute("UPDATE matches SET status=? WHERE id=?", (json.dumps(status), self.match["id"]))
            if self.shown is None:
                for seat in range(self.room["size"]):
                    invitation = json.loads((self.worker.folder / f"seat{seat}.chmjoin").read_text(encoding="ascii"))
                    db.execute("UPDATE seats SET invitation=? WHERE match=? AND seat=?",
                               (json.dumps(invitation), self.match["id"], seat))
                watch.keep(db, self.match["id"], self.worker.folder)
                # Players already in a game go to a remake's map at once, without a ready check or countdown.
                # A first countdown cut short by an interruption starts over with the ready check.
                now = time()
                db.execute("UPDATE matches SET state='open', starts=CASE WHEN starts < ? THEN starts WHEN again THEN ? END "
                           "WHERE id=?", (now, now, self.match["id"]))
                print(f"Room {self.room['code']}, map {self.match['map']}: open", flush=True)
        self.shown = status

    def stop(self, state, error=None):
        self.worker.stop()
        with self.store.write() as db:
            db.execute("UPDATE matches SET state=?, error=? WHERE id=?", (state, error, self.match["id"]))
            db.execute("UPDATE rooms SET state='aside' WHERE id=? AND state='playing'", (self.room["id"],))
        print(f"Room {self.room['code']}, map {self.match['map']}: {error or state}", flush=True)
        self.worker = None

    def finish(self, room, match, folder, over):
        """Save the result. The seats table names the player and civilization of each seat."""
        numbers, report = None, None
        if over["reason"] != "remake":
            try:
                first = json.loads((folder / "baseline.json").read_text(encoding="utf-8"))["turn"]
                history = stats.History()
                numbers = stats.summary(folder / "live", first, history)
                if numbers:
                    report = history.pack()
            except Exception as error:
                # The result counts without them.
                print(f"Room {room['code']}: no match numbers, {error!r}", flush=True)
        with self.store.write() as db:
            if numbers:
                db.execute("INSERT OR REPLACE INTO match_stats VALUES (?,?)", (match["id"], json.dumps(numbers)))
            if report:
                db.execute("INSERT OR REPLACE INTO match_reports VALUES (?,?)", (match["id"], report))
            db.execute("UPDATE matches SET state='over', ended=?, result=? WHERE id=?",
                       (time(), json.dumps(over), match["id"]))
            # A voted remake keeps the room at the front. take() then makes its next map.
            if over["reason"] != "remake":
                db.execute("UPDATE rooms SET state='over' WHERE id=? AND state IN ('playing','aside')", (room["id"],))
        print(f"Room {room['code']}, map {match['map']}: {over['reason']}", flush=True)

    def close(self):
        """Stop the game but leave its room playing. The next start resumes it."""
        self.exports.interrupt()
        if self.worker:
            self.worker.stop()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--folder", type=Path, required=True, help="Private folder for saved matches")
    parser.add_argument("--payload", type=Path, required=True, help="Unpacked game package with run_match.py")
    parser.add_argument("--host", required=True, help="Address the players' launchers connect to")
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--listen", help="Local address to listen on without a forwarder")
    args = parser.parse_args()
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    service = Service(Store(args.database), args.folder.resolve(),
                      [sys.executable, "-B", "-u", args.payload.resolve() / "run_match.py"],
                      args.host, args.port, args.listen)
    try:
        while True:
            service.step()
            sleep(.5)
    finally:
        service.close()


if __name__ == "__main__":
    main()
