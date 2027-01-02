# Copyright (c) 2027 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Save downloads, permissions, build retention and off-line scheduling."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import struct
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from time import time
import unittest
from unittest.mock import patch

from test_match_site import Browser, accounts, panel_server, site_server, Store
import hold
import match_exports as saves
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server/multiplayer"))
from save_replay import SaveJobs

BUILD = "0.1.0-123456789abc-mp-probe"


def save(turn, kind=1):
    return (b"CIV5" + struct.pack("<II", 8, 4) + b"1.03" + struct.pack("<I", 6) + b"403694"
            + struct.pack("<IB", turn, kind) + b"test data")


class Exports(unittest.TestCase):
    def server(self, server):
        Thread(target=server.serve_forever, kwargs=dict(poll_interval=.02), daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return Browser(server.server_port)

    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.maps = self.root / "maps"
        self.game = self.maps / "7"
        self.game.mkdir(parents=True)
        self.db = self.root / "app.db"
        self.site = self.server(site_server.build(self.db, 0, matches=self.maps))
        self.store = Store(self.db)
        with self.store.write() as db:
            for user in (1, 2):
                db.execute("INSERT INTO users(id,name,key,salt,hash,created) VALUES(?,?,?,X'',X'',0)",
                           (user, f"player{user}", f"player{user}"))
                db.execute("INSERT INTO sessions VALUES (?,?,?)", (accounts.digest(str(user)), user, time()))
            db.execute("INSERT INTO rooms(id,code,owner,size,state,created) VALUES(1,'ROOM',1,2,'over',0)")
            db.execute("INSERT INTO matches(id,room,map,state,created,result) VALUES(7,1,1,'over',0,?)",
                       (json.dumps(dict(reason="concede", turn=55)),))
            db.execute("INSERT INTO seats(match,seat,user,civ) VALUES(7,0,1,'ROME')")
        with closing(sqlite3.connect(self.game / "duel.sqlite")) as db, db:
            db.execute("CREATE TABLE saved_match(build TEXT, seed BLOB)")
            db.execute("INSERT INTO saved_match VALUES(?,?)", (BUILD, save(25)))
            db.execute("CREATE TABLE checkpoint(build TEXT,turn INTEGER,save BLOB)")
            db.execute("INSERT INTO checkpoint VALUES(?,50,?)", (BUILD, save(50)))
        self.site.jar["chm"] = "1"

    def test_participant_and_panel_download(self):
        site = self.site
        self.assertEqual(site.post("save", id="m7"), (200, dict(build=BUILD, first=25, last=55, checkpoint=50, replay=False)))
        for turn in (25, 50):
            self.assertEqual(site.get(f"save?id=m7&turn={turn}"), (200, save(turn)))
            self.assertEqual(site.headers["Content-Disposition"], f'attachment; filename="CHM-m7-T{turn}.Civ5Save"')
            self.assertEqual(site.headers["Cache-Control"], "no-store")
        self.assertEqual(site.post("save", id="m7", turn=42), (409, dict(error="save_build_missing")))
        panel = self.server(panel_server.build(self.db, self.root, 0, matches=self.maps))
        self.assertEqual(panel.get("save?id=m7&turn=25")[0], 401)
        self.assertEqual(panel.post("enter", ticket=panel_server.ticket(self.root, 0).split("#")[-1])[0], 200)
        self.assertEqual(panel.get("save?id=m7&turn=25"), (200, save(25)))

    def test_hidden_maps_and_other_players(self):
        for user, response in [("2", 404), ("", 401)]:
            self.site.jar["chm"] = user
            self.assertEqual(self.site.get("save?id=m7&turn=25")[0], response)
            self.assertEqual(self.site.post("save", id="m7", turn=25)[0], response)
        self.site.jar["chm"] = "1"
        for key in ("../7", "o-7", "7", "m07", "m7/../../site.db"):
            self.assertEqual(self.site.post("save", id=key)[0], 404)
        for change in ("state='open'", "state='over',void=1", """void=0,result='{"reason":"remake","turn":55}'"""):
            with self.store.write() as db:
                db.execute("UPDATE matches SET " + change)
            self.assertEqual(self.site.get("save?id=m7&turn=25")[0], 404)

    def test_native_header_and_range(self):
        for turn in (True, 24, 56, -2, "50", 1.5, None):
            self.assertEqual(self.site.post("save", id="m7", turn=turn)[0], 400)
        for seed in (save(25, kind=0), b"not a save", b"CIV5"):
            with closing(sqlite3.connect(self.game / "duel.sqlite")) as db, db:
                db.execute("UPDATE saved_match SET seed=?", (seed,))
            self.assertEqual(self.site.get("save?id=m7&turn=25")[0], 409)

    def test_native_win_ends_before_the_deciding_order(self):
        result = dict(reason="victory", sequence=99, turn=55)
        with self.store.write() as db:
            db.execute("UPDATE matches SET result=?", (json.dumps(result),))
        with closing(sqlite3.connect(self.game / "duel.sqlite")) as db, db:
            db.execute("CREATE TABLE orders(turn INTEGER, sequence INTEGER)")
            db.execute("INSERT INTO orders VALUES(54,99)")
            self.assertEqual(saves.playable_end(db, result), (54, 99))
        self.assertEqual(self.site.post("save", id="m7")[1]["last"], 54)
        self.assertEqual(self.site.post("save", id="m7", turn=55)[0], 400)

    def test_release_identity_and_retention(self):
        release = self.root / "releases" / "original"
        current = release.parent / "current"
        stage = release / "games" / "chm"
        stage.mkdir(parents=True)
        (stage / "coordinator.py").touch()
        (release / "games.json").write_text(json.dumps(dict(chm=BUILD, bnw=BUILD.replace("-mp", "-bnw-mp"))))
        (self.game / "package").write_text(str(stage / "run_match.py"))
        self.assertEqual(saves.package(BUILD, current), stage)
        self.assertEqual(hold.games(self.store, self.maps), ["original"])
        with patch.object(saves, "builds", return_value=saves.builds(release)):
            self.site.jar.clear()
            self.assertEqual(self.site.get("builds")[1]["chm"], BUILD)
        with self.store.write() as db:
            db.execute("UPDATE matches SET void=1")
        self.assertEqual(hold.games(self.store, self.maps), [])

    def test_queue_preemption_and_final_export(self):
        events = []

        class Worker:
            def __init__(self, command, folder, prefix):
                self.process = self
                self.returncode = None
                self.dest = Path(command[5])
                self.turn = int(command[7])
                self.last = int(command[8])
                events.append(self.turn)

            def running(self):
                return self.returncode is None

            def stop(self):
                events.append("stopped")

        jobs = SaveJobs(self.store, self.maps, Worker)
        with patch("match_exports.package", return_value=self.root), patch("save_replay.package", return_value=self.root):
            for number in (33, -1):
                key = "final" if number == -1 else number
                turn = 55 if number == -1 else number
                endpoint = f"save?id=m7&turn={key}"
                self.assertEqual(self.site.post("save", id="m7", turn=number)[1]["state"], "queued")
                self.assertEqual(self.site.post("save", id="m7", turn=35)[0], 409)
                self.assertEqual(self.site.get(endpoint)[0], 404)
                with self.store.write() as db:
                    db.execute("UPDATE save_exports SET requested=?", (time() - 2 * saves.LIFETIME,))
                self.assertEqual(self.site.post("save", id="m7", turn=number, check=True)[1]["state"], "queued")
                self.assertEqual(self.site.post("save", id="m7")[1]["export"], dict(turn=number, state="queued"))
                jobs.clean_at = 0
                jobs.idle()
                jobs.interrupt()
                jobs.idle()
                self.assertEqual(events[-3:], [number, "stopped", number])
                worker = jobs.active[1]
                worker.dest.write_bytes(save(turn))
                worker.returncode = 0
                jobs.idle()
                self.assertEqual(self.site.post("save", id="m7", turn=number, check=True)[1]["state"], "ready")
                self.assertEqual(self.site.post("save", id="m7")[1]["export"], dict(turn=number, state="ready"))
                self.assertEqual(self.site.get(endpoint), (200, save(turn)))
            with self.store.write() as db:
                db.execute("UPDATE save_exports SET requested=0")
            jobs.clean_at = 0
            jobs.idle()
            self.assertFalse(list(jobs.cache.glob("*.Civ5Save")))
            self.assertEqual(self.site.get(endpoint)[0], 404)
            self.assertNotIn("export", self.site.post("save", id="m7")[1])


if __name__ == "__main__":
    unittest.main()
