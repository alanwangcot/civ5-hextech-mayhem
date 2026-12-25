"""Replay the map data contract without launching the game."""
import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools/spectator"))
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
