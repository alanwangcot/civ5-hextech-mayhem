# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""A match's numbers must not depend on how often its game was interrupted."""
import json
from pathlib import Path
import random
import sqlite3
import sys
from tempfile import TemporaryDirectory
import unittest
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "server/web")]
import build_cards
import backfill
import stats
from store import Store

SEATS = (0, 1, 2, 3)


class Game:
    """Writes the same lines as the recorder. Each turn's actions depend only on the turn."""

    def __init__(self, path):
        self.path, self.turn = path, -1

    def write(self, **row):
        with self.path.open("ab") as stream:
            stream.write(json.dumps(row).encode() + b"\n")

    def players(self):
        out = []
        for i in SEATS:
            out.append(dict(id=i, name=f"玩家{i}", civ=i, techs=list(range(self.turn + i)), science=self.turn * 1.5,
                            cities=[dict(population=self.turn + 1)] * (i + 1), units=[dict(value=40 + i)] * 2,
                            ruins=self.ruins[i], militaryProduction=round(self.made[i][0], 2), otherProduction=round(self.made[i][1], 2)))
        return out

    def load(self, turn):
        """Start from the opening of this turn, as after a crash."""
        self.turn, self.ruins, self.made = turn, [0] * 4, [[0, 0] for _ in SEATS]
        self.write(turn=turn, startTurn=turn, initial=True, players=self.players())

    def saved(self):
        self.write(event="saved", turn=self.turn, seats=[
            dict(id=i, militaryProduction=self.made[i][0], otherProduction=self.made[i][1], ruins=self.ruins[i]) for i in SEATS])

    def act(self, part, count):
        draw = random.Random(f"{self.turn} {part}")
        for _ in range(count):
            a, b = draw.sample(SEATS, 2)
            kind = draw.choice(("damage", "damage", "deficit", "gold", "faith", "ruin", "production"))
            if kind == "damage":
                kill = draw.random() < .4
                self.write(turn=self.turn, player=a, event=kind, target=b, unit=5, damage=draw.randint(1, 60), kill=kill,
                           fullValue=draw.randint(20, 90) if kill else 0)
            elif kind == "deficit":
                self.write(event=kind, turn=self.turn, player=a, unit=5, fullValue=draw.randint(20, 90))
            elif kind == "ruin":
                self.ruins[a] += 1
            elif kind == "production":
                self.made[a][draw.randint(0, 1)] += draw.randint(1, 900) / 100
            else:
                self.write(player=a, turn=self.turn, event=kind, amount=draw.randint(10, 400),
                           kind=draw.choice(("unit", "upgrade")), item=3, city=1, label="")

    def advance(self):
        """End the turn. The next one opens with production, treasury and, every tenth turn, a save."""
        self.write(turn=self.turn, startTurn=0, initial=False, players=self.players())
        self.turn += 1
        self.made = [[0, 0] for _ in SEATS]
        self.act("opening", 6)
        if self.turn % 10 == 0:
            self.saved()

    def play(self, turn):
        while self.turn < turn:
            self.act("orders", 8)
            self.advance()


class MatchStats(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def game(self, name, first=0):
        (self.root / name).mkdir()
        game = Game(self.root / name / stats.LEDGER)
        game.load(first)
        return game

    def numbers(self, name):
        return stats.summary(self.root / name)

    def report(self, name):
        history = stats.History()
        stats.summary(self.root / name, history=history)
        return json.loads(zlib.decompress(history.pack()))

    def test_interruptions_change_nothing(self):
        plain = self.game("plain")
        plain.play(34)
        plain.act("orders", 8)
        expected = self.numbers("plain")
        self.assertTrue(expected["whole"])
        self.assertEqual(expected["turn"], 33)

        broken = self.game("broken")
        broken.play(4)
        broken.act("orders", 5)
        broken.load(0)  # Before the first save the match starts over.
        broken.play(10)
        broken.load(10)  # At once after the save
        broken.act("orders", 8)
        broken.saved()  # A player who joins in the middle of a turn also gets a save.
        broken.load(10)
        broken.play(17)
        broken.act("orders", 3)
        broken.load(10)
        broken.play(20)
        broken.act("orders", 2)
        broken.load(20)
        broken.act("orders", 6)
        with broken.path.open("ab") as stream:  # The power fails while a line is written.
            stream.write(b'{"turn":20,"player":1,"event":"dam')
        broken.load(20)
        broken.play(29)
        broken.act("orders", 8)
        broken.advance()  # Saved, but the server stops before it keeps turn 30.
        broken.load(20)
        broken.play(34)
        broken.act("orders", 8)
        self.assertEqual(self.numbers("broken"), expected)
        report = self.report("broken")
        self.assertEqual(report, self.report("plain"))
        self.assertEqual([f["turn"] for f in report["frames"]], list(range(34)))
        for key, seat in report["frames"][-1]["seats"].items():
            for field in ("ruins", "military", "other", "science"):
                self.assertEqual(seat[field], expected["seats"][key][field])
        self.assertEqual(report["events"][-1]["turn"], 34)

    def test_later_first_turn(self):
        """A match that starts in a later era is whole from its own first turn."""
        self.game("plain", 125).play(134)
        broken = self.game("broken", 125)
        broken.play(128)
        broken.load(125)
        broken.play(130)
        broken.load(130)
        broken.play(134)
        plain, broken = (stats.summary(self.root / name, 125) for name in ("plain", "broken"))
        self.assertEqual((plain["turn"], plain["whole"]), (133, True))
        self.assertEqual(broken, plain)
        self.assertFalse(self.numbers("plain")["whole"], "Turns 0 to 124 would be missing")

    def test_totals(self):
        game = self.game("small")
        game.write(turn=0, player=0, event="damage", target=1, unit=1, damage=30, kill=False, fullValue=0)
        game.write(turn=0, player=0, event="damage", target=1, unit=1, damage=70, kill=True, fullValue=40)
        game.write(turn=0, player=2, event="damage", target=1, unit=1, damage=0, kill=True, fullValue=26)
        game.write(event="deficit", turn=0, player=1, unit=1, fullValue=50)
        game.write(player=0, turn=0, event="gold", amount=100, kind="upgrade", item=1, city=-1, label="")
        game.write(player=0, turn=0, event="gold", amount=60, kind="unit", item=1, city=1, label="")
        seats = self.numbers("small")["seats"]
        self.assertEqual({k: seats["0"][k] for k in ("damage", "kills", "destroyed", "lost", "losses", "gold", "upgradeGold", "upgrades")},
                         dict(damage=100, kills=1, destroyed=40, lost=0, losses=0, gold=160, upgradeGold=100, upgrades=1))
        # The owner loses a disbanded unit. Nobody destroyed it.
        self.assertEqual({k: seats["1"][k] for k in ("received", "lost", "losses", "disbanded", "disbandedValue", "destroyed")},
                         dict(received=100, lost=3, losses=116, disbanded=1, disbandedValue=50, destroyed=0))
        self.assertEqual(seats["0"]["against"], {"1": [100, 1, 40]})
        self.assertEqual((seats["3"]["cities"], seats["3"]["population"], seats["3"]["army"]), (4, 4, 86))
        self.assertIsNone(seats["0"]["augments"])
        report = self.report("small")
        self.assertEqual([f["turn"] for f in report["frames"]], [0])
        self.assertEqual(len(report["events"]), 6)

    def test_missing_lines_are_reported(self):
        self.assertIsNone(self.numbers("nothing"))
        game = self.game("gap")
        game.play(12)
        lines = game.path.read_bytes().splitlines(True)
        turn = lambda n: next(i for i, line in enumerate(lines) if json.loads(line).get("initial") is False and json.loads(line)["turn"] == n)
        for name, kept in dict(torn=[*lines[:5], lines[5][:20] + b"\n", *lines[6:]], skipped=lines[:turn(4)] + lines[turn(4) + 1:],
                               late=lines[turn(4) + 1:]).items():
            (self.root / name).mkdir()
            (self.root / name / stats.LEDGER).write_bytes(b"".join(kept))
        self.assertTrue(self.numbers("gap")["whole"])
        self.assertFalse(self.numbers("torn")["whole"])
        self.assertFalse(self.numbers("skipped")["whole"])
        self.assertIsNone(self.numbers("late"))
        # Without the line of the save, the turn before it is the last one known for certain.
        game = self.game("unsaved")
        game.saved = lambda: None
        game.play(12)
        game.load(10)
        self.assertEqual((self.numbers("unsaved")["whole"], self.numbers("unsaved")["turn"]), (False, 9))

    def test_augments_come_from_the_last_full_list(self):
        self.game("cards")
        player = lambda i, *cards: dict(id=i, minor=False, augments=cards)
        rows = [dict(players=[player(0, 5), player(1), dict(id=22, minor=True)], turn=0), dict(plots=[], turn=0),
                dict(players=[player(0, 5, 261), player(1, 8), dict(id=22, minor=True)], turn=9), dict(news=[], turn=9)]
        rows += [dict(turn=10, sight=dict(players=[dict(id=i)])) for i in SEATS]
        world = self.root / "cards" / stats.WORLD
        world.write_text("".join(json.dumps(r, separators=(",", ":")) + "\n" for r in rows) + '{"players":[{"id":0,"aug')
        seats = self.numbers("cards")["seats"]
        self.assertEqual((seats["0"]["augments"], seats["1"]["augments"]), ([5, 261], [8]))

    def test_card_names_are_current(self):
        self.assertEqual(build_cards.HELP.read_text(encoding="utf-8"), build_cards.encode(build_cards.effects()),
                         "Run server/web/build_cards.py after updating augment effects")
        self.assertEqual(build_cards.OUTPUT.read_text(encoding="utf-8"), build_cards.encode(build_cards.cards()),
                         "Run server/web/build_cards.py")

    def test_recover_picks_and_reports_only_once(self):
        path, backup = self.root / "site.db", self.root / "before.db"
        site = Store(path)
        restored, existing = [71, 81, 23], [5]
        with site.write() as db:
            db.execute("INSERT INTO users(id,name,key,salt,hash,created) VALUES(1,'p','p',x'',x'',1)")
            db.execute("INSERT INTO rooms(id,code,owner,size,state,created) VALUES(1,'abc',1,2,'over',1)")
            for number, reason in enumerate(("remake", "decided", "concede"), 1):
                db.execute("INSERT INTO matches(id,room,map,state,created,result,void) VALUES(?,1,?,'over',1,?,?)",
                           (number, number, json.dumps(dict(reason=reason)), number == 3))
                db.execute("INSERT INTO match_stats VALUES (?,?)", (number, json.dumps(
                    dict(seats={"0": dict(augments=None, kills=50), "1": dict(augments=existing), "2": dict(augments=[])}))))
                folder = self.root / str(number)
                folder.mkdir()
                (folder / "baseline.json").write_text('{"turn":0}')
                self.game(f"{number}/live").play(12)
                roster = [dict(id=i, augments=restored, minor=False) for i in range(3)]
                (folder / "live" / stats.WORLD).write_text(json.dumps(dict(turn=12, players=roster)))
            db.execute("DROP TABLE match_reports")  # The database before the new release.
        backfill.recover(path, self.root)
        self.assertFalse(backup.exists())
        with site.read() as db:
            self.assertFalse(db.execute("SELECT 1 FROM sqlite_master WHERE name='match_reports'").fetchone())
        backfill.recover(path, self.root, backup)
        with sqlite3.connect(backup) as db:
            old = db.execute("SELECT data FROM match_stats WHERE match=2").fetchone()[0]
            self.assertIsNone(json.loads(old)["seats"]["0"]["augments"])
        db.close()
        backfill.recover(path, self.root, backup)  # No second write or redundant backup.
        with site.read() as db:
            self.assertEqual([r[0] for r in db.execute("SELECT match FROM match_reports ORDER BY match")], [2, 3])
            self.assertEqual(db.execute("SELECT data FROM match_stats WHERE match=1").fetchone()[0], old)
            for number in (2, 3):
                seats = json.loads(db.execute("SELECT data FROM match_stats WHERE match=?", (number,)).fetchone()[0])["seats"]
                self.assertEqual(seats, {"0": dict(augments=restored, kills=50), "1": dict(augments=existing), "2": dict(augments=[])})
            self.assertEqual(db.execute("SELECT void FROM matches WHERE id=3").fetchone()[0], 1)


if __name__ == "__main__":
    unittest.main()
