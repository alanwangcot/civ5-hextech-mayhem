# Copyright (c) 2027 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Recreate a native multiplayer save in a disposable worker, never on the live map."""
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
from time import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web"))
from match_exports import FINAL, LIFETIME, journal, package, playable_end, turn_of


def recreate(folder, turn, last, build, launch_game, victory=None):
    """Use the game's own recovery code, cutting off at the start of the requested turn.

    A concession or administrator stop need not advance the game. FINAL includes the
    orders of the last open turn too. Only this worker sees the truncated journal.
    """
    from coordinator import Match

    target = last if turn == FINAL else turn
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        storage = work / "copy"
        storage.mkdir()
        os.environ.update(RUNTIME_DIRECTORY=tmp, CHM_MATCH_DATA=str(storage))
        with closing(journal(folder)) as source, closing(sqlite3.connect(storage / "duel.sqlite")) as db:
            source.backup(db)
            with db:
                if turn != FINAL:
                    db.execute("DELETE FROM orders WHERE turn>=?", (turn,))
                elif victory:
                    db.execute("DELETE FROM orders WHERE sequence>=?", (victory,))
                db.execute("DELETE FROM checkpoint WHERE turn>?", (target,))
                db.execute("DELETE FROM pending_window")
                db.execute("DELETE FROM pending_completion")
                end = db.execute("SELECT coalesce(max(sequence),0) FROM orders").fetchone()[0]
                db.execute("DELETE FROM elimination WHERE sequence>?", (end,))
        replay = Match(launch_game)
        try:
            replay.recover()
            if replay.build != build or replay.turn != target or replay.sequence != end:
                raise ValueError("The recorded turn could not be reproduced")
            if replay.result:
                raise ValueError("This game has already ended. Select the start of the turn.")
            data = replay.game.send("save").read_bytes()
            if turn_of(data) != target:
                raise ValueError("The game advanced while saving")
            return data
        finally:
            replay.resources.close()
            replay.log.close()


def run(stage, dest, build, turn, last, victory, folder):
    sys.path.insert(0, stage)
    os.environ["CHM_MATCH_MOD"] = "bnw" if build.endswith("-bnw-mp-probe") else "chm"
    from coordinator import WineGame

    class ExportGame(WineGame):
        def duel_order(self, *args):
            # Normal recovery can skip an invalid move to save a live game.
            # A historical export must fail visibly instead of changing history.
            try:
                return super().duel_order(*args)
            except RuntimeError as error:
                raise ValueError("Unable to replay a recorded move") from error

    data = recreate(Path(folder), int(turn), int(last), build, ExportGame, int(victory))
    # No output is downloadable until the parent sees a successful exit.
    Path(dest).write_bytes(data)


class SaveJobs:
    """One low priority worker. A real game takes the slot immediately."""
    def __init__(self, store, folder, worker):
        self.store, self.folder, self.worker = store, folder, worker
        self.cache = folder / "exports"
        self.active = None
        self.clean_at = 0

    def interrupt(self):
        if self.active:
            self.active[1].stop()
            self.active = None  # Leave it queued for the next idle period.

    def idle(self):
        now = time()
        if self.active:
            key, process = self.active
            if process.running():
                return
            self.active = None
            state = "ready" if process.process.returncode == 0 and (self.cache / f"{key}.Civ5Save").is_file() else "failed"
            with self.store.write() as db:
                db.execute("UPDATE save_exports SET state=?,requested=? WHERE id=?", (state, now, key))
        if now >= self.clean_at:
            self.clean_at = now + 300
            with self.store.write() as db:
                # The download window starts at completion. A live match may occupy
                # the worker for many hours before an export gets its first chance.
                db.execute("""DELETE FROM save_exports WHERE (state!='queued' AND requested<?)
                           OR match IN (SELECT id FROM matches WHERE void)""", (now - LIFETIME,))
                wanted = {f"{r[0]}.Civ5Save" for r in db.execute("SELECT id FROM save_exports WHERE state='ready'")}
            for path in self.cache.glob("*.Civ5Save"):
                if path.name not in wanted:
                    path.unlink(missing_ok=True)
        with self.store.read() as db:
            job = db.execute("""SELECT s.id,s.match,s.turn,m.result FROM save_exports s JOIN matches m ON m.id=s.match
                                WHERE s.state='queued' AND m.state='over' AND NOT m.void ORDER BY s.id LIMIT 1""").fetchone()
        if not job:
            return
        key, number, turn, result = job
        folder = self.folder / str(number)
        try:
            with closing(journal(folder)) as db:
                build, = db.execute("SELECT build FROM saved_match").fetchone()
                last, victory = playable_end(db, json.loads(result))
            stage = package(build)
            if not stage:
                raise ValueError("Original build no longer available")
            self.cache.mkdir(exist_ok=True)
            dest = self.cache / f"{key}.Civ5Save"
            command = [sys.executable, "-B", "-u", Path(__file__).resolve(), stage, dest, build,
                       str(turn), str(last), str(victory or 0)]
            self.active = (key, self.worker(command, folder, self.folder / "prefix"))
        except (OSError, sqlite3.Error, ValueError, TypeError) as error:
            print(f"Could not prepare export {key}: {error}", flush=True)
            with self.store.write() as db:
                db.execute("UPDATE save_exports SET state='failed' WHERE id=?", (key,))


if __name__ == "__main__":
    run(*sys.argv[1:])
