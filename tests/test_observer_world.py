"""Replay the map data contract without launching the game."""
import json
from random import Random
from struct import pack, pack_into
import sys
import zlib
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools/spectator"))
from feed import Feed
from saved_religion import SavedReligion
from world import WorldFeed


class TestWorldFeed(unittest.TestCase):
    def setUp(self):
        root = TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.file = Path(root.name) / "CHMWorld.jsonl"
        self.feed = WorldFeed(self.file)
        self.initial = {
            "initial": True, "turn": 7, "ms": 0, "width": 2, "height": 1,
            "units": [{"id": 5, "owner": 0, "x": 0}, {"id": 5, "owner": 1, "x": 1}],
            "players": [{"id": 0, "name": "李"}], "cities": [],
            "plots": [{"i": 1, "improvement": 8}, {"i": 0, "improvement": -1}],
            "shot": {"x": 1, "y": 0, "reason": "siege"}
        }

    def add(self, **fields):
        with self.file.open("ab") as f:
            f.write(json.dumps(fields, ensure_ascii=False).encode() + b"\n")

    def test_rollback_partial_line_and_rejoin(self):
        self.assertEqual(self.feed.view(), {"waiting": True})
        self.add(**self.initial)
        first = self.feed.view()
        self.assertEqual(first["plots"][0]["i"], 0)
        self.assertIsNone(self.feed.view(first["session"], first["seq"]))
        partial = json.dumps({"turn": 7, "ms": 250, "cities": [{"name": "杭州"}]}, ensure_ascii=False).encode()
        at = partial.index("杭".encode())+1
        with self.file.open("ab") as f:
            f.write(partial[:at])
        self.assertIsNone(self.feed.view(first["session"], first["seq"]))
        with self.file.open("ab") as f:
            f.write(partial[at:] + b"\n")
        self.add(turn=7, ms=500, news=[{"kind":"war"}], hits=[{"amount":12}])
        updates = self.feed.view(first["session"], first["seq"])
        self.assertEqual(len(updates["changes"]), 2)
        self.assertEqual(updates["changes"][0]["cities"][0]["name"], "杭州")
        self.add(turn=8, ms=1000, unitRemoved=[{"id":5,"owner":0}],
                 unitChanges=[{"id":5,"owner":1,"x":0}], plots=[{"i":1,"improvement":-1}])
        last = self.feed.view()
        self.assertNotIn("news", last)
        self.assertEqual(last["turns"], [7,8])
        self.assertEqual(last["units"], [{"id":5,"owner":1,"x":0}])
        self.assertEqual(last["plots"][1]["improvement"], -1)
        before = self.feed.view(turn=7)
        self.assertFalse(before["live"])
        self.assertEqual(len(before["units"]), 2)
        self.assertEqual(before["plots"][1]["improvement"], 8)
        self.file.write_bytes(b"")
        self.add(**self.initial)
        new = self.feed.view(last["session"], last["seq"])
        self.assertNotEqual(last["session"], new["session"])
        self.assertEqual(new["turns"], [7])
        self.assertTrue(self.feed.view(turn=8)["expired"])

    def test_build50_city_faith(self):
        folder = self.file.parent
        stats = folder / "CHMSpectator.jsonl"
        players = [dict(id=0, civ=1, minor=False, pantheon=66, religion=3, beliefs=[66, 43]),
                   dict(id=1, civ=2, minor=False, religion=12, beliefs=[5, 6])]
        stats.write_text(json.dumps(dict(turn=7, players=players))+"\n", encoding="utf8")
        self.feed = WorldFeed(self.file, SavedReligion(folder, Feed(stats)))
        city = dict(owner=0, id=8192, x=1, y=0, nameKey="CAPITAL")
        self.add(**dict(self.initial, players=players, cities=[city]))

        def save(turn, pressure, owner=0):
            raw = bytearray(pack("<ii", 4, 17)+b"0.1.0-build50-dev"+Random(2).randbytes(70000))
            position = len(raw)
            raw.extend(bytes(24000))
            pack_into("<4i", raw, position, 6, 8192, 1, 0)
            pack_into("<i", raw, position+32, 12)
            pack_into("<i", raw, position+278, owner)
            for offset in (958, 16536):
                pack_into("<i7s", raw, position+offset, 7, b"CAPITAL")
            start = position+16536+11+6062
            pack_into("<iBii", raw, start, 3, 1, 0, 2)
            pack_into("<iiBiii", raw, start+13, 2, 0, 0, 6, 1000, 0)
            pack_into("<iiBiii", raw, start+34, 2, 12, 1, 6, pressure, 0)
            packed = zlib.compress(raw)
            with (folder / f"AutoSave_{turn:04}.Civ5Save").open("wb") as out:
                for i in range(0, len(packed), 65536):
                    chunk = packed[i:i+65536]
                    out.write(pack("<i", len(chunk))+chunk)

        save(6, 900)
        save(7, 1710)
        first = self.feed.view()
        capital = first["cities"][0]
        self.assertEqual(capital["majority"], 12)  # Same followers, higher pressure.
        self.assertEqual(capital["religions"][0]["beliefs"], [66])
        self.assertEqual(capital["religions"][1], dict(id=12, followers=6, holy=True,
                                                     pressureChange=81, beliefs=[5, 6]))
        self.assertIsNone(self.feed.view(first["session"], first["seq"]))
        self.add(turn=8, ms=500)
        pending = self.feed.view()
        self.assertNotIn("majority", pending["cities"][0])
        save(8, 950)
        delta = self.feed.view(pending["session"], pending["seq"])
        self.assertEqual(delta["changes"][-1]["cities"][0]["majority"], 0)
        self.assertEqual(self.feed.view(turn=7)["cities"][0]["majority"], 12)
        self.add(turn=9, ms=1000)
        save(9, 3000, owner=1)
        self.assertNotIn("majority", self.feed.view()["cities"][0])
        self.add(turn=10, ms=1500, cities=[dict(city, majority=-1, religions=[])])
        save(10, 3000)
        self.assertEqual(self.feed.view()["cities"][0]["majority"], -1)

    def test_slow_consumer(self):
        self.add(**self.initial)
        first = self.feed.view()
        for ms in range(1,80):
            self.add(ms=ms, turn=7, plots=[{"i":1,"improvement":ms}], news=[{"kind":"peace"}])
        new = self.feed.view(first["session"], first["seq"])
        self.assertEqual(new["plots"][1]["improvement"], 79)
        self.assertNotIn("news", new)


if __name__ == "__main__":
    unittest.main()
