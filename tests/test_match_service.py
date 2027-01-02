# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Rooms through the match queue with a small stand-in for the game itself."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import sleep, time
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "server/web"), str(ROOT / "server/multiplayer")]
from match_service import Service
from play import Play
import controls
import custom
import hold
import records
import rooms
from store import Refuse, Store
import watch

# Writes what run_match.py leaves in its folder, then follows orders from the test.
GAME = """
import json, sys, time
from pathlib import Path
folder = Path(sys.argv[1])
order = json.loads((folder / "match.json").read_text())
with (folder / "starts").open("a") as f: f.write("x")
(folder / "baseline.json").write_text('{"turn": 0}')
for i in range(len(order["civs"])):
    path = folder / f"seat{i}.chmjoin"
    if not path.exists(): path.write_text(json.dumps(dict(host=order["host"], port=order["port"], ticket=f"{folder.name}-{i}")))
path = folder / "watch.chmjoin"
if not path.exists(): path.write_text(json.dumps(dict(host=order["host"], port=order["port"], ticket=folder.name + "-watch")))
def say(**state):
    base = dict(turn=0, seats=[], paused=False, sides=None, over=None)
    (folder / "partial").write_text(json.dumps(dict(base, **state)))
    (folder / "partial").replace(folder / "status.json")
say()
while True:
    time.sleep(.01)
    path = folder / "tell"
    if path.exists():
        told = json.loads(path.read_text()); path.unlink()
        if "exit" in told: sys.exit(told["exit"])
        say(**told)
        if told.get("over"): sys.exit(0)
"""


class MatchService(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root / "game.py").write_text(GAME)
        self.store = Store(self.root / "site.sqlite3")
        self.rooms, self.play = rooms.Rooms(self.store), Play(self.store)
        with self.store.write() as db:
            for i in range(1, 7):
                db.execute("INSERT INTO users (id,name,key,salt,hash,created) VALUES (?,?,?,x'',x'',0)", (i, f"P{i}", f"p{i}"))
        self.service = self.start()

    def start(self, **more):
        service = Service(self.store, self.root / "matches", [sys.executable, self.root / "game.py"], "example.test", 9, **more)
        self.addCleanup(service.close)
        return service

    def ready_room(self, *users):
        value = self.rooms.create(users[0], 2)
        self.rooms.join(value, users[1])
        for user in users:
            self.rooms.lock(value, user, True, 2, 0)
        for member in self.rooms.view(value, users[0])["members"]:
            self.rooms.choose(value, member["id"], member["pool"][0])
        return value

    def until(self, check, service=None):
        for _ in range(1000):
            (service or self.service).step()
            if value := check():
                return value
            sleep(.01)
        self.fail("The room did not get there")

    def state(self, value):
        with self.store.read() as db:
            return db.execute("SELECT state FROM rooms WHERE code=?", (value,)).fetchone()["state"]

    def match(self, value):
        return self.rooms.view(value, 1)["match"]

    def opened(self, value, number=1, service=None):
        return self.until(lambda: (m := self.match(value)) and m["map"] == number and m["state"] == "open" and m, service)

    def tell(self, **state):
        path = self.service.worker.folder / "tell"
        path.with_suffix(".new").write_text(json.dumps(state))
        path.with_suffix(".new").replace(path)

    def token(self, value, user):
        return self.play.redeem("here", self.play.code(value, user))

    def test_ready_check_countdown_and_private_invitations(self):
        value = self.ready_room(1, 2)
        first, second = self.token(value, 1), self.token(value, 2)
        self.assertIsNone(self.play.follow(first, True)["invitation"])
        self.opened(value)
        a = self.play.follow(first, True)
        self.assertIsNone(a["starts"])
        b = self.play.follow(second, True)
        self.assertGreater(b["starts"], 9)
        self.assertNotEqual(a["invitation"]["ticket"], b["invitation"]["ticket"])
        # Stepping back stops the countdown for everyone.
        self.assertIsNone(self.play.follow(second, False)["starts"])
        self.assertIsNone(self.play.follow(first, True)["starts"])
        self.play.follow(second, True)
        with self.store.write() as db:
            db.execute("UPDATE matches SET starts=?", (time() - 1,))
        self.assertEqual(self.play.follow(second, False)["starts"], 0)

    def test_launcher_codes(self):
        value = self.ready_room(1, 2)
        old, new = self.play.code(value, 1), self.play.code(value, 1)
        for wrong in (old, "ABCDEFGH23", ""):
            with self.assertRaises(Refuse):
                self.play.redeem("here", wrong)
        token = self.play.redeem("here", new.lower())
        with self.assertRaises(Refuse):
            self.play.redeem("here", new)
        with self.assertRaises(Refuse):
            self.play.redeem("here", token)
        with self.assertRaises(Refuse):
            self.play.follow(new, False)
        with self.assertRaises(Refuse):
            self.play.code(value, 3)
        self.assertEqual(self.play.follow(token, False)["you"], 1)
        # Opening it again elsewhere ends the first launcher's link.
        self.token(value, 1)
        with self.assertRaises(Refuse):
            self.play.follow(token, False)
        with self.store.write() as db:
            db.execute("UPDATE users SET disabled=1 WHERE id=2")
        with self.assertRaises(Refuse):
            self.play.follow(self.token(value, 2), False)

    def test_administrator_watches_without_a_place_in_the_room(self):
        value = self.ready_room(1, 2)
        with self.assertRaises(Refuse):
            watch.code(self.store, value)  # Nothing to watch yet
        self.opened(value)
        with self.store.write() as db:
            db.execute("DELETE FROM chat")
            before = [tuple(row) for row in db.execute("SELECT * FROM members")]
        old, new = watch.code(self.store, value), watch.code(self.store, value)
        with self.assertRaises(Refuse):
            self.play.redeem("here", old)
        token = self.play.redeem("here", new.lower())
        for used in (new, token):
            with self.assertRaises(Refuse):
                self.play.redeem("here", used)
        seen = self.play.follow(token, True)
        self.assertEqual((seen["you"], seen["starts"], seen["chat"], seen["invitation"]["ticket"]), (0, 0, None, "1-watch"))
        self.assertEqual([p["name"] for p in seen["players"]], ["P1", "P2"])
        self.assertNotIn("1-watch", json.dumps([self.play.follow(self.token(value, 1), False), self.rooms.view(value, 1)]))
        self.play.say(token, "hello")
        with self.store.read() as db:
            self.assertFalse(db.execute("SELECT 1 FROM chat").fetchone())
            # The ready check, the empty-match rule and the launchers see no difference.
            self.assertEqual([tuple(r)[:3] for r in db.execute("SELECT * FROM members")], [r[:3] for r in before])
            self.assertFalse(db.execute("SELECT 1 FROM members WHERE user NOT IN (1,2)").fetchone())
        # A remake moves the same launcher to the next map.
        self.tell(over=dict(reason="remake", turn=3, sides=None, winner=None))
        self.opened(value, 2)
        self.assertEqual(self.play.follow(token, False)["invitation"]["ticket"], "2-watch")
        # A second launcher replaces the first, and an old code or token ends.
        other = self.play.redeem("here", watch.code(self.store, value))
        with self.assertRaises(Refuse):
            self.play.follow(token, False)
        late = watch.code(self.store, value)
        with self.store.write() as db:
            db.execute("UPDATE watches SET expires=?", (time() - 1,))
        for call in (lambda: self.play.redeem("here", late), lambda: self.play.follow(other, False)):
            with self.assertRaises(Refuse):
                call()

    def test_one_match_at_a_time_and_a_saved_result(self):
        one, two = self.ready_room(1, 2), self.ready_room(3, 4)
        seats = self.opened(one)["seats"]
        self.assertEqual(sorted(seats), [1, 2])
        order = json.loads((self.service.worker.folder / "match.json").read_text())
        chosen = {m["id"]: "CIVILIZATION_" + m["civ"] for m in self.rooms.view(one, 1)["members"]}
        self.assertEqual(order["civs"], [chosen[user] for user in seats])
        self.assertEqual((self.state(two), self.rooms.view(two, 3)["ahead"]), ("ready", 1))
        with self.assertRaises(Refuse):
            self.rooms.leave(one, 1)
        over = dict(reason="concede", turn=30, sequence=9, sides=[[1], [0]], winner=0)
        self.tell(turn=30, over=over)
        self.until(lambda: self.state(one) == "over")
        self.assertEqual(self.match(one)["result"], over)
        self.assertIsNone(self.rooms.current(1))
        self.opened(two)

    def test_remake_keeps_players_and_goes_first(self):
        one, two = self.ready_room(1, 2), self.ready_room(3, 4)
        token = self.token(one, 1)
        self.opened(one)
        before = self.play.follow(token, False)["invitation"]
        self.tell(over=dict(reason="remake", turn=3, sequence=1, sides=None, winner=None))
        match = self.opened(one, 2)
        self.assertEqual(self.state(two), "ready")
        self.assertEqual(sorted(match["seats"]), [1, 2])
        after = self.play.follow(token, False)
        self.assertEqual(after["starts"], 0)
        self.assertNotEqual(after["invitation"]["ticket"], before["ticket"])

    def test_numbers_are_saved_with_the_result(self):
        def saved():
            with self.store.read() as db:
                return {r["match"]: json.loads(r["data"]) for r in db.execute("SELECT * FROM match_stats")}

        def play(users, over, ledger):
            value = self.ready_room(*users)
            match = self.opened(value)
            live = self.service.worker.folder / "live"
            if ledger is not None:
                live.mkdir()
                (live / "CHMSpectator.jsonl").write_bytes(ledger)
            self.tell(over=dict(dict(turn=1, sequence=4, sides=[[0], [1]], winner=1), **over))
            self.until(lambda: self.match(value)["result"])
            return self.match(value)["result"]["reason"]

        players = [dict(id=i, techs=[0], science=1, cities=[], units=[], ruins=0, militaryProduction=0, otherProduction=0) for i in (0, 1)]
        rows = [dict(turn=0, initial=True, players=players),
                dict(turn=0, player=1, event="damage", target=0, damage=9, kill=True, fullValue=40)]
        ledger = "".join(json.dumps(row) + "\n" for row in rows).encode()
        self.assertEqual(play((1, 2), dict(reason="concede"), ledger), "concede")
        self.assertEqual([(s["destroyed"], s["losses"]) for s in saved()[1]["seats"].values()], [(0, 40), (40, 0)])
        report = records.game(self.store, "m1")["report"]
        self.assertEqual(set(report["players"].values()), {"u1", "u2"})
        self.assertEqual(report["frames"][0]["seats"]["0"]["cities"], [])
        self.assertEqual(report["events"], rows[1:])
        # The result never waits for the numbers.
        self.assertEqual(play((1, 2), dict(reason="victory"), None), "victory")
        self.assertEqual(play((1, 2), dict(reason="eliminated"), b'{"turn":0,"initial":true}\n'), "eliminated")
        self.assertEqual(list(saved()), [1])

    def test_empty_match_is_set_aside_and_resumed(self):
        self.service = self.start(empty=.2)
        one = self.ready_room(1, 2)
        self.opened(one)
        folder = self.service.worker.folder
        with self.store.write() as db:
            db.execute("UPDATE matches SET starts=1")
        self.until(lambda: self.state(one) == "aside")
        self.assertEqual(self.rooms.unfinished(1), [one])
        # Its players can use another room meanwhile. Nobody is pulled out of one.
        other = self.rooms.create(2, 2)
        with self.assertRaisesRegex(Refuse, "player_busy"):
            self.rooms.resume(one, 1)
        self.rooms.leave(other, 2)
        self.rooms.resume(one, 1)
        self.opened(one)
        self.assertEqual((folder, (folder / "starts").read_text()), (self.service.worker.folder, "xx"))
        self.assertEqual(self.match(one)["starts"], 0)

    def test_players_present_keep_an_idle_match(self):
        self.service = self.start(empty=.2)
        one = self.ready_room(1, 2)
        self.opened(one)
        self.tell(turn=1, seats=[0])
        for _ in range(50):
            self.service.step()
            sleep(.01)
        self.assertEqual(self.state(one), "playing")

    def test_failure_is_kept_and_can_be_retried(self):
        one, two = self.ready_room(1, 2), self.ready_room(3, 4)
        self.opened(one)
        self.tell(exit=1)
        self.until(lambda: self.state(one) == "aside")
        self.assertTrue(self.match(one)["failed"])
        self.opened(two)
        self.rooms.resume(one, 1)
        rooms.close(self.store, two)
        self.assertFalse(self.opened(one)["failed"])

    def test_service_restart_resumes_the_running_match(self):
        one, two = self.ready_room(1, 2), self.ready_room(3, 4)
        self.opened(one)
        process = self.service.worker.process
        self.service.close()
        self.assertIsNotNone(process.returncode)
        self.service = self.start()
        self.service.step()
        self.assertEqual(self.service.room["code"], one)
        self.opened(one)
        self.assertEqual(self.state(two), "ready")

    def test_update_leaves_a_match_on_its_own_game(self):
        value = self.ready_room(1, 2)
        first = self.opened(value)["id"][1:]
        script = (self.root / "matches" / str(first) / "package").read_text()
        self.service.close()
        newer = self.root / "newer.py"
        newer.write_text(GAME)

        def package(match):
            return Path((self.root / "matches" / str(match) / "package").read_text()).name
        updated = Service(self.store, self.root / "matches", [sys.executable, newer], "example.test", 9)
        self.addCleanup(updated.close)
        self.service = updated
        self.opened(value)
        self.assertEqual((package(first), updated.worker.process.args[-2]), ("game.py", Path(script)))
        # The players' games run that build, so a remake can't change it either.
        self.tell(over=dict(reason="remake", turn=3, sides=[[0], [1]], winner=None))
        again = self.opened(value, 2)["id"][1:]
        self.assertEqual(package(again), "game.py")
        self.tell(over=dict(reason="concede", turn=9, sides=[[0], [1]], winner=0))
        self.until(lambda: self.state(value) == "over")
        self.assertEqual(package(self.opened(self.ready_room(3, 4))["id"][1:]), "newer.py")

    def test_pause_for_an_update(self):
        self.assertEqual(hold.pause(self.store, 0), "")
        value = self.ready_room(1, 2)
        self.opened(value)

        def orders():
            path = self.service.worker.folder / "controls.json"
            return [c["kind"] for c in json.loads(path.read_text())] if path.exists() else []

        def during(work, answer):
            """Run work in the background while the match service goes on and the game answers its order."""
            with ThreadPoolExecutor(1) as pool:
                result = pool.submit(work)
                self.until(lambda: answer() or result.done())
                self.until(result.done)
                return result.result()
        self.tell(seats=[0, 1], run="a")
        self.until(lambda: hold.running(self.store)[1].get("seats") == [0, 1])
        held = during(lambda: hold.pause(self.store, 0),
                      lambda: orders() == ["update"] and (self.tell(seats=[0, 1], run="a", paused=True) or True))
        self.assertEqual(json.loads(held), dict(code=value, seats=[0, 1], run="a"))
        # The old report still names both players. It must not count as their return.
        self.assertFalse(hold.resume(self.store, held, .3))
        with self.store.write() as db:
            db.execute("DELETE FROM controls WHERE kind='unpause'")
        self.assertEqual(hold.pause(self.store, 0), "", "It is paused already")
        self.service.close()
        self.service = self.start()
        self.opened(value)
        self.assertTrue(during(lambda: hold.resume(self.store, held, 5), lambda: self.tell(seats=[0, 1], run="b", paused=True) or True))
        self.until(lambda: orders() == ["update", "unpause"])
        # An older game doesn't know the notice, and a missing player holds up nobody for long.
        self.tell(seats=[0])
        self.until(lambda: hold.running(self.store)[1].get("seats") == [0])
        during(lambda: hold.pause(self.store, 0), lambda: orders()[-1] == "pause" and (self.tell(seats=[0], paused=True) or True))
        self.assertFalse(during(lambda: hold.resume(self.store, held, .3), lambda: True))

    def test_damaged_room_does_not_block_the_queue(self):
        one, two = self.ready_room(1, 2), self.ready_room(3, 4)
        with self.store.write() as db:
            db.execute("UPDATE members SET civ='../../x' WHERE user=1")
        self.opened(two)
        self.assertEqual(self.state(one), "closed")

    def orders(self, number=1):
        path = self.root / f"matches/{number}/controls.json"
        return json.loads(path.read_text()) if path.exists() else []

    def test_administrator_orders_reach_the_match_once(self):
        value = self.ready_room(1, 2)
        with self.assertRaises(Refuse):
            controls.send(self.store, value, "pause")
        self.opened(value)
        controls.send(self.store, value, "pause")
        controls.set_timer(self.store, value, 90)
        controls.send(self.store, value, "computer", 1)
        self.assertEqual(self.orders(), [])
        self.service.step()
        sent = [("pause", {}), ("timer", dict(seconds=90)), ("computer", dict(seat=1))]
        self.assertEqual([(o["kind"], o["data"]) for o in self.orders()], sent)
        self.assertEqual(self.rooms.view(value, 1)["settings"]["timer"], 90)
        # A list that was written but not noted before a crash is written again, with the same numbers.
        before = self.orders()
        with self.store.write() as db:
            db.execute("UPDATE controls SET done=NULL WHERE id>1")
        self.service.close()
        service = self.start()
        self.until(lambda: self.root.joinpath("matches/1/starts").read_text() == "xx", service)
        service.step()
        self.assertEqual(self.orders(), before)
        self.assertEqual(json.loads((self.root / "matches/1/match.json").read_text())["rules"]["timer"], 90)
        with self.store.read() as db:
            self.assertFalse(db.execute("SELECT 1 FROM controls WHERE done IS NULL").fetchone())
            match = db.execute("SELECT * FROM matches").fetchone()
            self.assertEqual([c["done"] for c in controls.recent(db, match)], [False] * 3)
        self.service = service
        self.tell(turn=3, controlled=2, sides=[[1], [0]])
        self.until(lambda: self.match(value)["status"]["turn"] == 3)
        with self.store.read() as db:
            match = db.execute("SELECT * FROM matches").fetchone()
            self.assertEqual([c["done"] for c in controls.recent(db, match)], [False, True, True])
        for wrong in (dict(kind="computer"), dict(kind="computer", seat=2), dict(kind="pause", seat=0), dict(kind="timer"), dict(kind="exec")):
            with self.assertRaises(Refuse, msg=wrong):
                controls.send(self.store, value, **wrong)
        for seconds in (5, "fast", None, True, 601):
            with self.assertRaises(Refuse, msg=seconds):
                controls.set_timer(self.store, value, seconds)
        self.assertEqual(len(self.orders()), 3)

    def test_administrator_changes_augments(self):
        value = self.ready_room(1, 2)
        change = lambda *order: controls.change_augment(self.store, value, *order)
        with self.assertRaises(Refuse):
            change(1, 121, 3)
        self.opened(value)
        # A custom match, or one from an earlier release, doesn't offer it.
        with self.assertRaises(Refuse) as refused:
            change(1, 121, 3)
        self.assertEqual(refused.exception.code, "no_augments")
        self.tell(turn=3, controlled=0, tools=True, refused=[], sides=[[0], [1]])
        self.until(lambda: self.match(value)["status"].get("tools"))
        for wrong in ((2, 121, 3), (-1, 121, 3), (1, 0, 3), (1, 10000, 3), (1, 121, 9), (1, 121, -1)):
            with self.assertRaises(Refuse, msg=wrong):
                change(*wrong)
        change(1, 121, 3)
        change(0, 85, 0)
        self.service.step()
        self.assertEqual([(o["kind"], o["data"]) for o in self.orders()],
                         [("augment", dict(seat=1, card=121, power=3)), ("augment", dict(seat=0, card=85, power=0))])
        self.tell(turn=3, controlled=2, tools=True, refused=[2], sides=[[0], [1]])
        self.until(lambda: self.match(value)["status"]["controlled"] == 2)
        with self.store.read() as db:
            match = db.execute("SELECT * FROM matches").fetchone()
            self.assertEqual([(c["card"], c["done"], c["refused"]) for c in controls.recent(db, match)], [(85, True, True), (121, True, False)])

    def test_administrator_ends_a_saved_match(self):
        value = self.ready_room(1, 2)
        self.opened(value)
        self.tell(turn=30, sides=[[1], [0]])
        self.until(lambda: self.match(value)["status"]["turn"] == 30)
        rooms.set_aside(self.store, value)
        self.until(lambda: self.match(value)["state"] == "aside")
        with self.assertRaises(Refuse):
            controls.send(self.store, value, "pause")
        controls.send(self.store, value, "end", 0)
        self.until(lambda: self.state(value) == "over")
        self.assertEqual(self.match(value)["result"], dict(reason="decided", turn=30, sides=[[1], [0]], winner=1))
        self.assertEqual({r["score"] for r in records.table(self.store)["rows"]}, {1010, 990})
        # Without a result the match is over too, and nothing counts.
        value = self.ready_room(1, 2)
        self.opened(value)
        rooms.set_aside(self.store, value)
        self.until(lambda: self.match(value)["state"] == "aside")
        controls.send(self.store, value, "end")
        self.until(lambda: self.state(value) == "over")
        self.assertEqual(self.match(value)["result"]["reason"], "stopped")
        self.assertEqual([m["reason"] for m in records.profile(self.store, "u1")["matches"]], ["stopped", "decided"])
        self.assertEqual({r["score"] for r in records.table(self.store)["rows"]}, {1010, 990})

    def test_administrator_changes_the_next_map(self):
        value = self.ready_room(1, 2)
        self.opened(value)
        chosen = dict(self.rooms.view(value, 1)["settings"], map="Pangaea", options=custom.options("Pangaea"))
        rooms.change(self.store, value, "settings", chosen)
        self.assertEqual(self.rooms.view(value, 1)["settings"]["map"], "Highlands")
        controls.send(self.store, value, "remake")
        self.service.step()
        self.assertEqual([o["kind"] for o in self.orders()], ["remake"])
        self.tell(over=dict(reason="remake", turn=3, sides=None, winner=None, host=True))
        self.opened(value, 2)
        self.assertEqual(self.rooms.view(value, 1)["settings"]["map"], "Pangaea")
        self.assertEqual(json.loads((self.root / "matches/2/match.json").read_text())["settings"]["map"], "Pangaea")

    def test_administrator_stops_a_match(self):
        one = self.ready_room(1, 2)
        self.opened(one)
        rooms.set_aside(self.store, one)
        self.until(lambda: self.service.worker is None)
        self.assertEqual(self.match(one)["state"], "aside")
        self.rooms.resume(one, 2)
        self.opened(one)
        rooms.close(self.store, one)
        self.until(lambda: self.service.worker is None)
        with self.store.read() as db:
            self.assertEqual(db.execute("SELECT state, result FROM matches").fetchone()[:], ("dropped", None))


if __name__ == "__main__":
    unittest.main()
