"""Replay the map data contract without launching the game."""
import json
import sqlite3
from random import Random
from struct import pack, pack_into
import sys
import zlib
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools/spectator"))
from feed import Feed
from saved_cities import SavedCities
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
        self.feed = WorldFeed(self.file, SavedCities(folder, Feed(stats)))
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

    def test_build50_city_progress(self):
        folder = self.file.parent
        db = folder / "cities.db"
        con = sqlite3.connect(db)
        con.executescript("""
            CREATE TABLE GameSpeeds AS SELECT 'GAMESPEED_QUICK' Type, 67 GrowthPercent, 67 TrainPercent, 67 ConstructPercent;
            CREATE TABLE Eras AS SELECT 'ERA_ANCIENT' Type, 100 GrowthPercent, 100 TrainPercent, 100 ConstructPercent;
            CREATE TABLE HandicapInfos AS SELECT 'HANDICAP_DEITY' Type, 55 AIGrowthPercent,
                50 AITrainPercent, 50 AIConstructPercent, -5 AIPerEraModifier;
            CREATE TABLE Units AS SELECT 'UNIT_WORKBOAT' Type, 2 ID, 50 Cost;
            CREATE TABLE Buildings AS SELECT 'BUILDING_LIBRARY' Type, 8 ID, 75 Cost, 0 NumCityCostMod;
            CREATE TABLE Processes (Type, ID);
        """)
        con.close()
        stats = folder / "stats"
        net = folder / "net_message_debug.log"
        self.feed = WorldFeed(self.file, SavedCities(folder, Feed(stats), db))
        players = [dict(id=22, team=22, minor=True), dict(id=0, team=0, minor=False, civ=2)]
        city = dict(owner=22, id=8192, x=1, y=0, nameKey="HANOI")
        major = dict(city, owner=0, x=0, nameKey="MAJOR")
        self.add(**dict(self.initial, players=players, cities=[city, major]))

        def report(turn, kind, item, progress, cost, production):
            row = dict(id=8192, kind=kind, item=item, progress=progress, cost=cost, production=production)
            with stats.open("a") as stream:
                stream.write(json.dumps(dict(turn=turn, players=[dict(id=0, civ=2, cities=[row])]))+"\n")

        def save(turn, locked):
            raw = bytearray(pack("<ii", 4, 17)+b"0.1.0-build50-dev"+Random(3).randbytes(70000))
            team = len(raw)
            pos = team+256
            raw.extend(bytes(25000))
            pack_into("<5i", raw, team, 1, 1, 1, 1, 1)
            pack_into("<4i", raw, team+128, 22, 1, -1, -1)
            pack_into("<4i", raw, pos, 6, 8192, 1, 0)
            for off, value in ((32, 6), (136, 2000), (148, 150), (152, 2), (278, 22)):
                pack_into("<i", raw, pos+off, value)
            for i in range(10):
                pack_into("<i", raw, pos+406+28*i, 6)
            pack_into("<ii", raw, pos+410, 15, 6)
            second = pos+16536
            for off in (pos+958, second):
                pack_into("<i5s", raw, off, 5, b"HANOI")
            raw[second+9+3359] = locked
            religion = second+9+6062
            pack_into("<iBii", raw, religion, 3, 1, 0, 1)
            pack_into("<iiBiii", raw, religion+13, 2, -1, 0, 6, 0, 0)
            boat = zlib.crc32(b"UNIT_WORKBOAT") ^ 0xffffffff
            library = zlib.crc32(b"BUILDING_LIBRARY") ^ 0xffffffff
            pack_into("<IiIi", raw, pos+2000, boat, 800, library, 1100)
            queue = second-2235-28
            pack_into("<III", raw, queue-12, 0x317de0e5, 0, 2)
            orders = [(0, boat), (1, library)]
            for i, order in enumerate(reversed(orders) if locked else orders):
                pack_into("<iI", raw, queue+14*i, *order)
            # Same local city ID and queue. Only the human is awaiting production.
            human = len(raw)
            raw.extend(raw[pos:])
            pack_into("<i", raw, human+8, 0)
            pack_into("<i", raw, human+278, 0)
            for off in (958, 16536):
                pack_into("<i5s", raw, human+off, 5, b"MAJOR")
            pack_into("<10B", raw, team+160, 1, 1, 0, 0, 1, 1, 0, 0, 0, 1)
            pack_into("<3i", raw, team+183, 0, 3, 6)
            packed = zlib.compress(raw)
            with (folder / f"AutoSave_{turn:04}.Civ5Save").open("wb") as out:
                out.write(b"HANDICAP_DEITY ERA_ANCIENT ERA_CLASSICAL GAMESPEED_QUICK")
                for i in range(0, len(packed), 65536):
                    chunk = packed[i:i+65536]
                    out.write(pack("<i", len(chunk))+chunk)

        report(6, "unit", 2, 8, 33, 6)
        save(7, False)
        start = self.feed.view()
        first = start["cities"][0]["savedProgress"]
        self.assertNotIn("turnProduction", start["cities"][0])
        self.assertEqual(start["cities"][1]["turnProduction"]["progress"], 17.5)
        change = ("[12.25] Net RECV (0) :NetPushOrder : City ID 8192 (MAJOR) pushing order 1 "
                  "(ORDER_CONSTRUCT), data is 8 (BUILDING_LIBRARY)\n")
        net.write_text("[11.0] Net RECV (0) :NetInitialAIProcessed, 0, Game Turn 6, 0/1\n"+change+
                       "[12.0] Net RECV (0) :NetInitialAIProcessed, 0, Game Turn 7, 0/1\n"+
                       change.replace("RECV", "SEND")+change.replace("(MAJOR)", "(OTHER)")+change[:50])
        self.assertIsNone(self.feed.view(start["session"], start["seq"]))
        with net.open("a") as stream:
            stream.write(change[50:])
        delta = self.feed.view(start["session"], start["seq"])
        switched = delta["changes"][-1]["cities"][1]["turnProduction"]
        self.assertEqual((switched["item"], switched["progress"], switched["cost"]), (8, 11, 50))
        self.assertEqual(self.feed.view()["cities"][1]["turnProduction"], switched)
        self.assertEqual(first, dict(foodNeeded=34, foodStored=20, growthTurns=5, kind="unit",
                                     item=2, progress=8, productionBonus=3.5, cost=23, production=6))
        self.add(turn=8, ms=500)
        self.assertNotIn("savedProgress", self.feed.view()["cities"][0])
        self.assertNotIn("turnProduction", self.feed.view()["cities"][1])
        report(7, "building", 8, 11, 50, 38)
        save(8, True)
        current = self.feed.view()
        changed = current["cities"][0]["savedProgress"]
        # The building completed, then the next item resumed with a single overflow.
        next_order = current["cities"][1]["turnProduction"]
        self.assertEqual((next_order["item"], next_order["progress"], next_order["productionBonus"]), (2, 8, 2.5))
        self.assertEqual(self.feed.view(turn=7)["cities"][1]["turnProduction"], switched)
        # Finish a workboat and immediately order another one of the same type.
        self.add(turn=9, ms=700)
        report(8, "unit", 2, 8, 33, 24)
        save(9, False)
        with net.open("a") as stream:
            stream.write("[13.0] Net RECV (0) :NetInitialAIProcessed, 0, Game Turn 9, 0/1\n"
                         "[13.5] Net RECV (0) :NetPushOrder : City ID 8192 (MAJOR) pushing order 0 "
                         "(ORDER_TRAIN), data is 2 (UNIT_WORKBOAT)\n")
        repeat = self.feed.view()["cities"][1]["turnProduction"]
        self.assertEqual((repeat["item"], repeat["progress"], repeat["productionBonus"]), (2, 0, 2.5))
        self.assertEqual((changed["item"], changed["progress"], changed["cost"], changed["growthTurns"]),
                         (8, 11, 35, -1))
        self.assertEqual(self.feed.view(turn=7)["cities"][0]["savedProgress"], first)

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
