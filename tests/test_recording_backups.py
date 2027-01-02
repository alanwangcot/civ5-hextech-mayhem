# Copyright (c) 2027 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""The optional raw-recording worker, isolated from the normal site database backups."""
from contextlib import closing, nullcontext
import json
import os
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from time import time
import unittest
from unittest.mock import patch
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server/web"))
import panel_server
import recording_backups as rb
from test_match_site import Browser


class Recordings(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.panel = self.root / "private" / "recordings"
        self.matches = self.root / "matches"
        self.drive = self.root / "data"
        self.dest = self.drive / "chm-recordings"
        for folder in (self.matches, self.panel, self.dest):
            folder.mkdir(parents=True)
        self.zip = self.dest / "1.zip"

    def match(self, number=1, finished=True):
        game = self.matches / str(number)
        (game / "live").mkdir(parents=True)
        for name in ("game.key", "game.crt", "watch.chmjoin", "seat1.chmjoin", "worker.log"):
            (game / name).write_bytes(b"private")
        (game / "match.json").write_text(json.dumps(dict(civs=["ROME"], rules=dict(timer=True), mod="chm",
                                                         settings={}, host="private", port=100, listen="private")))
        (game / "baseline.json").write_text('{"turn":0}')
        (game / "Probe.Civ5Save").write_bytes(b"start")
        (game / "status.json").write_text(json.dumps(dict(over={"reason": "concede"} if finished else None)))
        for name in rb.LIVE:
            (game / name).write_bytes(b'{"turn":0}\n')
        with closing(sqlite3.connect(game / "duel.sqlite")) as con, con:
            con.executescript("""CREATE TABLE saved_match(room TEXT, build TEXT, seed BLOB);
                                 INSERT INTO saved_match VALUES ('room','v1',X'12');
                                 CREATE TABLE checkpoint(turn INTEGER, save BLOB);
                                 INSERT INTO checkpoint VALUES (10,X'1234');
                                 CREATE TABLE orders(sequence INTEGER PRIMARY KEY);
                                 INSERT INTO orders VALUES (1);""")
        return game

    def daily(self):
        with patch.object(rb, "on_drive", return_value=nullcontext(self.dest)):
            return rb.daily(self.panel, self.matches, self.drive)

    def enable(self, **more):
        self.daily()  # Initial check when the operator mounts the drive.
        rb.configure(self.panel, dict(rb.DEFAULTS, enabled=True, **more))

    def test_disabled_without_or_with_a_drive(self):
        self.match()
        self.assertFalse(rb.view(self.panel)["policy"]["enabled"])
        self.assertFalse(self.daily()["enabled"])
        self.assertEqual(list(self.dest.iterdir()), [])
        self.enable()
        # An existing directory is insufficient, even when a service bind makes it look mounted.
        with patch("os.path.ismount", return_value=True):
            result = rb.daily(self.panel, self.matches, self.drive)
        self.assertEqual(result["error"], "drive_missing")
        self.assertFalse(result["mounted"])
        self.assertEqual(list(self.dest.iterdir()), [])
        missing = self.root / "absent"
        self.assertEqual(rb.daily(self.panel, self.matches, missing)["error"], "drive_missing")
        self.assertFalse(missing.exists())

    def test_restore_and_skip_unchanged_games(self):
        self.match()
        self.enable()
        self.assertEqual(self.daily()["written"], 1)
        with patch.object(rb, "snapshot", side_effect=AssertionError("copied twice")):
            self.assertEqual(self.daily()["written"], 0)
        restored = self.root / "restore"
        data = rb.restore(self.zip, restored)
        self.assertEqual((data["match"], data["build"]), (1, "v1"))
        self.assertEqual((restored / "Probe.Civ5Save").read_bytes(), b"start")
        with closing(sqlite3.connect(restored / "duel.sqlite")) as db:
            self.assertEqual(db.execute("SELECT * FROM checkpoint").fetchone(), (10, b"\x12\x34"))
            self.assertEqual(db.execute("SELECT * FROM orders").fetchone(), (1,))
        with ZipFile(self.zip) as z:
            self.assertEqual(set(z.namelist()), set(rb.REQUIRED + rb.LIVE + ("recording.json",)))
            self.assertFalse(any(b"private" in z.read(f) for f in z.namelist()))
        with self.assertRaises(FileExistsError):
            rb.restore(self.zip, restored)

    def test_ongoing_match_only_committed_rows_and_final_refresh(self):
        game = self.match(finished=False)
        self.enable()
        with closing(sqlite3.connect(game / "duel.sqlite")) as db:
            db.execute("INSERT INTO orders VALUES (2)")
            self.assertEqual(self.daily()["written"], 1)
            rb.restore(self.zip, self.root / "first")
            with closing(sqlite3.connect(self.root / "first" / "duel.sqlite")) as copy:
                self.assertEqual(copy.execute("SELECT * FROM orders").fetchall(), [(1,)])
            db.commit()
        (game / rb.LIVE[0]).write_bytes(b'{"turn":1}\n{"turn":2}\n')
        self.assertEqual(self.daily()["written"], 1)
        self.assertIsNone(rb.check(self.zip)["ended"])
        (game / "status.json").write_text('{"over":{"reason":"draw"}}')
        self.assertEqual(self.daily()["written"], 1)
        self.assertIsNotNone(rb.check(self.zip)["ended"])
        rb.restore(self.zip, self.root / "next")
        with closing(sqlite3.connect(self.root / "next" / "duel.sqlite")) as copy:
            self.assertEqual(copy.execute("SELECT * FROM orders").fetchall(), [(1,), (2,)])
        self.assertEqual(self.daily()["written"], 0)

    def test_expiry_applies_only_to_ended_archives(self):
        first = self.match()
        self.match(2, finished=False)
        old = time() - 86400 * 70
        os.utime(first / "status.json", (old, old))
        self.enable()
        self.assertEqual(self.daily()["written"], 2)
        other = self.dest / "notes.zip"
        other.write_bytes(b"elsewhere")
        rb.configure(self.panel, dict(rb.DEFAULTS, enabled=True, days=60))
        self.assertEqual(self.daily()["expired"], 1)
        self.assertTrue((self.dest / "2.zip").exists() and other.exists())
        self.assertFalse(self.zip.exists())
        self.assertTrue((first / "duel.sqlite").is_file())
        self.assertEqual(self.daily()["written"], 0)

    def test_full_drive_and_corrupt_log_leave_previous_copy_intact(self):
        game = self.match(finished=False)
        self.enable()
        self.assertEqual(self.daily()["written"], 1)
        before = self.zip.read_bytes()
        (game / rb.LIVE[0]).write_text('{"turn":27}\n')
        with patch("shutil.disk_usage") as usage:
            usage.return_value.free = 50 * rb.MIB
            self.assertEqual(self.daily()["error"], "low_space")
        files, ended = rb.details(game)
        self.assertFalse(rb.capture(game, self.zip, files, dict(match=1, ended=ended, files=files), 1))
        (game / "duel.sqlite").write_bytes(b"unreadable")
        self.assertEqual(self.daily()["failed"], [1])
        self.assertEqual(self.zip.read_bytes(), before)
        self.assertEqual(list(self.dest.iterdir()), [self.zip])
        self.zip.write_bytes(b"truncated")
        self.assertEqual(self.daily()["failed"], [1])
        self.assertEqual(rb.view(self.panel)["history"][0]["error"], "archive")

    def test_verify_prevents_restore_of_extra_files(self):
        self.match()
        self.enable()
        self.daily()
        with ZipFile(self.zip, "a") as archive:
            archive.writestr("../extra", b"x")
        with self.assertRaises(ValueError):
            rb.restore(self.zip, self.root / "target")
        self.assertFalse((self.root / "extra").exists())

    def test_admin_control_and_history(self):
        self.match()
        folder = self.panel.parent
        server = panel_server.build(self.root / "site.db", folder, 0)
        Thread(target=server.serve_forever, kwargs=dict(poll_interval=.02), daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        browser = Browser(server.server_port)
        self.assertEqual(browser.post("recordings", **rb.DEFAULTS)[0], 401)
        self.assertEqual(browser.post("save", match=1)[0], 401)
        self.assertEqual(browser.get("save?match=1")[0], 401)
        link = panel_server.ticket(folder, server.server_port)
        self.assertEqual(browser.post("enter", ticket=link.split("#")[1])[0], 200)
        self.assertEqual(browser.get("state")[1]["recordings"]["policy"], rb.DEFAULTS)
        settings = dict(rb.DEFAULTS, enabled=True, days=15, limitGiB=30)
        self.assertEqual(browser.post("recordings", **settings)[1]["error"], "drive_missing")
        self.daily()
        for bad in [dict(settings, days=-1), dict(settings, limitGiB=True), dict(settings, reserveMiB=0),
                    dict(settings, drive="/")]:
            self.assertEqual(browser.post("recordings", **bad)[1]["error"], "bad_request")
        self.assertEqual(browser.post("recordings", **settings)[0], 200)
        report = self.daily()
        current = browser.get("state")[1]["recordings"]
        self.assertEqual((current["policy"], current["history"][0]), (settings, report))
        self.assertEqual(browser.post("recordings", **rb.DEFAULTS)[0], 200)
        self.assertFalse(self.daily()["enabled"])


if __name__ == "__main__":
    unittest.main()
