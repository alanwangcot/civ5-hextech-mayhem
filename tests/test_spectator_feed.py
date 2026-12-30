"""Run with python tests/test_spectator_feed.py, optionally passing --db PATH."""
import argparse
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools" / "spectator"))
from example import example
from feed import Feed


def snapshot(turn, initial=False, civ=33, name="黃金"):
    return dict(turn=turn, initial=initial, players=[dict(id=0, civ=civ, name=name, cities=[])])


def event(turn, kind="gold"):
    return dict(turn=turn, player=0, amount=120, event=kind)


def rows(*items):
    return b"".join(json.dumps(o, ensure_ascii=False).encode("utf-8") + b"\r\n" for o in items)


class TestFeed(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.log = Path(d.name) / "CHMSpectator.jsonl"
        self.feed = Feed(self.log)

    def append(self, *items):
        with self.log.open("ab") as f:
            f.write(rows(*items))
        return self.feed.poll()

    def test_partial_line_multibyte_names_and_repeated_poll(self):
        self.assertEqual(self.feed.poll(), dict(frames=[], events=[], revision=0, updated=0, skipped=0))
        first = snapshot(1)
        second = snapshot(2)
        data = rows(second)
        split = data.index("黃".encode("utf-8")) + 1
        self.log.write_bytes(b"\xef\xbb\xbf" + rows(first) + data[:split])
        status = self.feed.poll()
        self.assertEqual(status["frames"], [first])
        self.assertEqual(self.feed.poll(), status)
        with self.log.open("ab") as f:
            f.write(data[split:])
        complete = self.feed.poll()
        self.assertEqual(complete["frames"], [first, second])
        self.assertGreater(complete["revision"], status["revision"])
        self.assertGreater(complete["updated"], 0)
        self.assertEqual(complete["skipped"], 0)

    def test_same_turn_events_preserved_until_resync(self):
        one = event(1, "faith")
        twice = event(2, "gold")
        old = self.append(snapshot(1, True), one, snapshot(1), twice, twice, snapshot(2), event(3), snapshot(3))
        self.assertEqual(old["events"], [one, twice, twice, event(3)])
        after = self.append(snapshot(2, True))
        self.assertEqual(after["events"], [one])
        self.assertEqual(after["frames"], [snapshot(1), snapshot(2, True)])
        damage = dict(turn=2, player=0, target=1, event="damage", damage=20, kill=False, value=15)
        after = self.append(damage, snapshot(2), snapshot(2))
        self.assertEqual(after["events"], [one, damage])
        self.assertEqual(after["frames"], [snapshot(1), snapshot(2)])
        self.assertEqual(self.feed.poll(), Feed(self.log).poll() | {"revision": after["revision"]})

    def test_deficit_disband_belongs_to_its_owner_and_rewinds(self):
        disband = dict(event="deficit", player=0, turn=9, unit=3, fullValue=80)
        loaded = self.append(snapshot(8, True), disband, snapshot(9))
        self.assertEqual(loaded["events"], [disband])
        self.assertEqual(self.append(snapshot(9, True))["events"], [])

    def test_match_server_resumes_from_the_save_not_the_turn(self):
        def report(turn, made, initial=False):
            row = snapshot(turn, initial)
            row["players"][0].update(militaryProduction=made, otherProduction=0)
            return row

        def saved(turn, made):
            return dict(event="saved", turn=turn, seats=[dict(id=0, militaryProduction=made, otherProduction=1.5, ruins=0)])
        before, after = dict(event(5, "deficit"), fullValue=26), event(5, "faith")
        state = self.append(report(0, 0, True), report(4, 9), before, saved(5, 7.25), after, saved(5, 9))
        self.assertEqual(state["events"], [before, after])
        # The second save was for a player who joined later. A match resumes from the first.
        state = self.append(report(5, 0, True))
        self.assertEqual(state["events"], [before])
        state = self.append(after, report(5, 3), event(6))
        self.assertEqual(state["events"], [before, after, event(6)])
        self.assertEqual((state["frames"][-1]["players"][0]["militaryProduction"], state["frames"][-1]["players"][0]["otherProduction"]), (10.25, 1.5))
        # Again from the same save, now without the turns after it.
        state = self.append(report(5, 0, True), report(5, 3), report(6, 2))
        self.assertEqual((state["events"], state["skipped"]), ([before], 0))
        self.assertEqual([f["players"][0]["militaryProduction"] for f in state["frames"]], [0, 9, 10.25, 2])

    def test_new_match_replaces_previous_timeline(self):
        self.append(event(6), snapshot(6))
        new = self.append(snapshot(0, True))
        self.assertEqual(new["events"], [])
        self.assertEqual(new["frames"], [snapshot(0, True)])
        other = snapshot(70, True, civ=1)
        new = self.append(event(1), snapshot(1), other)
        self.assertEqual(new["events"], [])
        self.assertEqual(new["frames"], [other])

    def test_file_rotation_rewrite_and_removal(self):
        a = self.append(snapshot(38), event(39))
        self.log.write_bytes(rows(snapshot(21), event(22), snapshot(22)))
        b = self.feed.poll()
        self.assertEqual(b["events"], [event(22)])
        self.assertEqual(b["frames"], [snapshot(21), snapshot(22)])
        self.assertGreater(b["revision"], a["revision"])
        self.log.write_bytes(b"")
        self.assertEqual(self.feed.poll()["frames"], [])
        self.append(snapshot(16))
        replacement = self.log.with_suffix(".new")
        replacement.write_bytes(rows(snapshot(19)))
        replacement.replace(self.log)
        c = self.feed.poll()
        self.assertEqual(c["frames"], [snapshot(19)])
        self.log.unlink()
        removed = self.feed.poll()
        self.assertGreater(removed["revision"], c["revision"])
        self.assertEqual((removed["updated"], removed["frames"], removed["events"]), (0, [], []))
        self.assertEqual(self.feed.poll(), removed)

    def test_malformed_line_does_not_hide_newer_frames(self):
        self.log.write_bytes(b'junk\n\n{"turn":2}\n\xff\n' + rows(snapshot(4)))
        loaded = self.feed.poll()
        self.assertEqual(loaded["skipped"], 3)
        self.assertEqual(loaded["frames"], [snapshot(4)])
        self.assertEqual(self.append(snapshot(5))["skipped"], 3)

    def test_preview_can_round_trip_a_full_match(self):
        db = getattr(self, "db", None)
        if db is None:
            self.skipTest("Pass --db Civ5DebugDatabase.db to exercise the local sample")
        demo = example(db)
        self.assertTrue(demo["demo"])
        self.assertEqual(len(demo["frames"]), 15)
        for frame in demo["frames"]:
            self.assertEqual(len(frame["players"]), 8)
            for p in frame["players"]:
                self.assertTrue(p["greatPeople"] and p["units"] and p["cities"])
                self.assertAlmostEqual(p["militaryProduction"] + p["otherProduction"],
                                       sum(c["production"] for c in p["cities"]))
            self.append(*(e for e in demo["events"] if e["turn"] == frame["turn"]), frame)
        live = self.feed.poll()
        self.assertEqual(live["frames"], demo["frames"])
        self.assertEqual(live["events"], demo["events"])
        self.assertEqual(live["skipped"], 0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", type=Path)
    args, extra = parser.parse_known_args()
    TestFeed.db = args.db
    unittest.main(argv=[sys.argv[0], *extra])
