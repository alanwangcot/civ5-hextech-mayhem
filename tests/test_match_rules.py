# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Match rules against a stand-in match: restarts, votes, results and silent players."""
import asyncio
import json
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "server/multiplayer"), str(ROOT / "tests/mp_probe")]
import coordinator
import match_rules
from match_rules import MatchRules, command


class Stream:
    def __init__(self):
        self.lines, self.closed = [], False
        self.transport = self

    def abort(self):
        self.closed = True

    close = abort


class Game:
    homes = [[0, True, 20], [1, True, 5]]
    seats, played = 2, ()  # Civ V has already played these seats' turns

    def send(self, text):
        if text == "duel view regents":
            return [0] * self.seats
        if text.startswith("duel view delegated "):
            return int(text[-1]) in self.played
        if text == "duel view homes":
            return self.homes
        if text == "duel view clock":
            return 40
        if text.startswith("duel view routes"):
            return []
        raise AssertionError(text)


class Match:
    storage = Path("no folder")

    def __init__(self, log, seats=2):
        self.log, self.game, self.regents, self.augments = log, Game(), [], []
        self.watching = SimpleNamespace(heard=[], tell=lambda message: self.watching.heard.append(message.get("chat")))
        self.game.seats = seats
        self.turn, self.sequence = 1, 10
        self.seats, self.living = seats, set(range(seats))
        self.joined, self.watchers = set(self.living), set(self.living)
        self.clients = {i: Stream() for i in self.living}
        self.completed, self.result, self.held, self.window = set(), None, None, None
        self.verified, self.ready_at = set(), {}
        self.open_at = match_rules.ms()
        self.opened = 0

    @staticmethod
    def send(stream, message):
        stream.lines.append(message)

    def try_open(self):
        self.opened += 1

    def release_held(self):
        pass

    def duel(self, seat, request):
        assert request == dict(turn=self.turn, action="complete")
        self.completed.add(seat)

    def regent(self, seat, kind, side):
        self.regents.append((seat, kind, side))

    def augment(self, seat, kind, value):
        self.augments.append((seat, kind, value))
        return value != 9990

    def rescue(self, seat, sequence, cause):
        assert sequence == self.sequence
        return dict(reload=cause)


class RulesTest(unittest.TestCase):
    def setUp(self):
        self.log = sqlite3.connect(":memory:")
        self.addCleanup(self.log.close)
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.storage, self.orders = Path(folder.name), []
        self.now = 1000000.0
        real = match_rules.ms
        match_rules.ms = lambda: self.now
        self.addCleanup(setattr, match_rules, "ms", real)

    def rules(self, seats=2, **settings):
        match = Match(self.log, seats)
        match.storage = self.storage
        match.rules = MatchRules(match, dict(dict(timer=True, remakeBefore=15), **settings))
        return match, match.rules

    def tick(self, rules):
        asyncio.run(rules.tick())

    def notices(self, match, seat):
        return [m["chat"] for m in match.clients[seat].lines if m.get("sender") == -2]

    def admin(self, rules, kind, **data):
        """The match service's list of the administrator's orders, with one more."""
        self.orders.append(dict(id=len(self.orders) + 5, kind=kind, data=data))
        (self.storage / "controls.json").write_text(json.dumps(self.orders))
        self.tick(rules)

    def test_admin_pause(self):
        match, rules = self.rules()
        rules.opened()
        self.admin(rules, "pause")
        self.assertTrue(rules.halted)
        self.now += 100000
        self.tick(rules)
        self.assertEqual((rules.left, self.notices(match, 1)[0]), (40000, "pause|-1"))
        # A restart reads the same list and repeats nothing.
        rules.say(1, "/unpause")
        match, again = self.rules()
        self.tick(again)
        self.assertEqual((again.halted, again.controlled, self.notices(match, 0)), (False, 5, []))
        self.leave(match, again, 1)
        self.now += 6000
        self.tick(again)
        self.assertTrue(again.halted)
        self.admin(again, "unpause")
        self.assertFalse(again.halted, "Nobody has to wait for an absent player")

    def test_admin_update(self):
        match, rules = self.rules()
        self.admin(rules, "update")
        self.assertEqual((rules.halted, self.notices(match, 0)[:2]), (True, ["update", "pause|-1"]))
        self.admin(rules, "unpause")
        self.assertFalse(rules.halted)

    def test_admin_timer(self):
        match, rules = self.rules(timer=0)
        rules.opened()
        self.tick(rules)
        self.assertIsNone(rules.length)
        self.admin(rules, "timer", seconds=90)
        self.assertEqual((rules.length, rules.left, match.clients[0].lines[-2]["timer"]), (90000, 90000, [1, int(self.now + 90000), 90000, 0]))
        self.now += 80000
        self.tick(rules)
        self.admin(rules, "timer", seconds="auto")
        self.assertEqual((rules.deadline - self.now, rules.length), (40000, 40000), "The new time starts now")
        self.assertEqual(self.notices(match, 0)[-1], "timer|-1")
        self.now += 39000
        self.admin(rules, "timer", seconds=0)
        self.assertEqual(match.clients[0].lines[-2]["timer"], [1, 0, 0, 0])
        self.now += 3600000
        self.tick(rules)
        self.assertFalse(rules.expired)
        # The change outlives a restart, although the match was made with another timer.
        _, again = self.rules(timer=90)
        again.opened()
        self.assertIsNone(again.length)

    def test_admin_timer_while_a_turn_closes(self):
        """Neither switching the timer nor a restart may leave a turn whose time was up unfinished."""
        for seconds in (0, 30, "auto"):
            for restart in (False, True):
                with self.subTest(seconds=seconds, restart=restart):
                    self.setUp()
                    match, rules = self.rules()
                    rules.opened()
                    self.now += 41000
                    self.tick(rules)
                    self.assertTrue(rules.expired)
                    self.admin(rules, "timer", seconds=seconds)
                    self.assertTrue(rules.expired)
                    if restart:
                        match, rules = self.rules()
                        rules.opened()
                    # One game closes its own turn. The other never answers and is let go.
                    match.completed = {0}
                    for _ in range(200):
                        self.now += 250
                        for seat, stream in match.clients.items():
                            if stream.closed and seat in match.joined:
                                match.joined.discard(seat)
                            if stream.closed and seat not in match.joined and seat not in rules.left_at:
                                rules.disconnected(seat, True)
                        self.tick(rules)
                    self.assertEqual(match.completed, {0, 1})
                    match.turn, match.completed = 2, set()
                    rules.advanced()
                    rules.opened()
                    self.assertEqual(rules.length, {0: None, 30: 30000, "auto": 40000}[seconds])

    def test_admin_timer_before_a_turn_opens(self):
        match, rules = self.rules(first=0)
        match.turn, match.open_at = 0, None
        self.admin(rules, "timer", seconds=30)
        match.open_at = self.now
        rules.opened()
        self.assertIsNone(rules.length, "The first turn has no limit")
        self.admin(rules, "timer", seconds=60)
        self.assertIsNone(rules.length)
        match.turn, match.open_at = 1, None
        rules.advanced()
        self.admin(rules, "timer", seconds=45)
        self.assertIsNone(rules.length)
        match.open_at = self.now + 500
        rules.opened()
        self.assertEqual((rules.length, rules.left), (45000, 45500))

    def test_admin_computer_and_restore(self):
        for seats in (2, 4):
            with self.subTest(seats=seats):
                self.setUp()
                match, rules = self.four() if seats == 4 else self.rules()
                match.open_at = self.now
                rules.opened()
                self.tick(rules)
                self.admin(rules, "pause")
                self.admin(rules, "computer", seat=1)
                self.assertEqual(match.regents, [], "It waits for the end of a pause")
                self.admin(rules, "unpause")
                self.assertEqual(match.regents, [(1, match_rules.ABSENT, 0)])
                self.assertEqual(match.clients[1].lines[-1]["over"]["reason"], "replaced")
                self.assertTrue(match.clients[1].closed)
                self.assertIn("replaced|1", self.notices(match, 0))
                self.assertEqual(rules.shut, {1})
                match.watchers.discard(1)
                del match.clients[1]
                match.completed = match.living - {1}
                for _ in range(20):
                    self.now += 60000
                    self.tick(rules)
                self.assertFalse(rules.halted, "Nobody waits for a barred player")
                self.assertEqual(match.completed, match.living)
                self.assertIsNone(rules.over, "Their side stays in the match")
                rules.say(0, "/claim")
                self.tick(rules)
                self.assertIsNone(rules.over)
                # The bar outlives a restart.
                restarted = MatchRules(match, dict(timer=True, remakeBefore=15))
                self.assertEqual(restarted.shut, {1})
                self.admin(rules, "computer", seat=1)
                self.assertEqual(len(match.regents), 1)
                self.admin(rules, "restore", seat=1)
                self.assertEqual((rules.shut, self.notices(match, 0)[-1]), (set(), "restored|1"))
                self.now += 60000
                self.tick(rules)
                self.assertFalse(rules.halted, "The AI plays on without another wait")
                match.clients[1] = Stream()
                self.join(match, rules, 1)
                self.tick(rules)
                self.assertEqual(match.regents[-1], (1, match_rules.BACK, 0))
                self.assertEqual(self.notices(match, 0)[-1], "returned|1")
                self.admin(rules, "restore", seat=1)
                self.assertEqual(self.notices(match, 0)[-1], "returned|1", "Nothing to give back")

    def test_admin_undoes_a_vote(self):
        match, rules = self.four()
        rules.say(0, "/kick big")
        rules.say(3, "/yes")
        self.tick(rules)
        self.assertEqual(rules.shut, {2})
        self.admin(rules, "pause")
        self.admin(rules, "restore", seat=2)
        self.assertEqual(rules.shut, {2}, "The game changes the seat after the pause")
        match2, rules = match, MatchRules(match, dict(timer=True, remakeBefore=15))
        rules.regents = [0, 0, match_rules.REMOVED, 0]
        self.admin(rules, "unpause")
        self.assertEqual((match.regents[-1], rules.shut), ((2, match_rules.ABSENT, 0), set()))

    def test_admin_replaces_someone_who_never_came(self):
        match, rules = self.rules()
        match.turn, match.open_at = 0, None
        match.joined.discard(1)
        match.clients.pop(1)
        self.admin(rules, "computer", seat=1)
        self.assertEqual((rules.shut, match.regents), ({1}, []))
        match.open_at = self.now
        self.tick(rules)
        self.assertEqual(match.regents, [(1, match_rules.ABSENT, 0)])

    def test_admin_ends_a_match(self):
        for kind, data, reason, winner, notice in (
                ("remake", {}, "remake", None, "remake|-1"), ("end", dict(winner=None), "stopped", None, "stopped"),
                ("end", dict(winner=0), "decided", 1, "decided|1"), ("end", dict(winner=1), "decided", 0, "decided|0")):
            with self.subTest(kind=kind, data=data):
                self.setUp()
                match, rules = self.rules()
                match.turn, match.game.homes = 40, [[0, False, 20], [1, False, 5]]
                self.admin(rules, "pause")
                self.admin(rules, kind, **data)
                self.assertEqual((rules.over["reason"], rules.over["winner"], rules.over["sides"]),
                                 (reason, winner, [[1], [0]] if kind == "end" else None))
                self.assertEqual(self.notices(match, 0)[-1], notice)
                self.assertTrue(rules.done.is_set())
                self.admin(rules, "remake")
                self.assertEqual(rules.over["reason"], reason, "The first end stands")

    def test_commands(self):
        for text, word in (("/FF ", "ff"), ("／pause", "pause"), ("/投降", "ff"), ("/重开", "remake"),
                           ("/what", ""), ("hello /ff", None), ("gg", None)):
            self.assertEqual(command(text)[0], word, text)
        self.assertEqual(command("/Kick Big Bea "), ("kick", "Big Bea"))
        self.assertEqual(command("／踢 小明"), ("kick", "小明"))
        self.assertEqual(command("/ff now"), ("", ""))

    def test_clock_stops_and_survives_a_restart(self):
        match, rules = self.rules()
        rules.opened()
        self.now += 10000
        self.tick(rules)
        self.assertTrue(rules.say(0, "/pause"))
        self.now += 3600000
        self.tick(rules)
        self.assertEqual((rules.left, rules.expired), (30000, False))
        self.assertEqual(match.clients[1].lines[-1]["chat"], "pause|0")
        _, restarted = self.rules()
        self.assertTrue(restarted.paused)
        restarted.opened()
        self.now += 100000
        self.tick(restarted)
        self.assertFalse(restarted.expired)
        restarted.say(1, "/unpause")
        self.now += 39000
        self.tick(restarted)
        self.assertFalse(restarted.expired)
        self.now += 1000
        self.tick(restarted)
        self.assertTrue(restarted.expired)
        # A turn whose time was already up does not get more after a restart.
        _, again = self.rules()
        again.opened()
        self.assertTrue(again.expired)

    def test_clock_waits_for_an_empty_match(self):
        match, rules = self.rules()
        rules.opened()
        match.joined.clear()
        self.now += 5000
        self.tick(rules)
        self.now += 10000000
        self.tick(rules)
        self.assertFalse(rules.expired)
        match.joined.add(0)
        self.tick(rules)
        self.assertEqual(rules.deadline - self.now, 35000)

    def test_absent_and_loading_players(self):
        match, rules = self.rules(wait=0)
        rules.opened()
        match.joined.discard(1)
        rules.disconnected(1, True)
        self.now += 39000
        rules.loads(1)
        self.now += 2000
        self.tick(rules)
        self.assertTrue(rules.expired)
        self.assertEqual(match.completed, set(), "A game that is loading keeps its turn")
        self.assertFalse(rules.replaced(1, 10))
        match.completed.add(0)
        self.now += match_rules.LOADING
        self.tick(rules)
        self.assertEqual(match.completed, {0, 1})
        self.assertTrue(rules.replaced(1, 10), "The running copy is out of date")
        self.assertFalse(rules.replaced(0, 10))
        _, restarted = self.rules(wait=0)
        self.assertTrue(restarted.replaced(1, 10))
        restarted.loads(1)
        self.assertFalse(restarted.replaced(1, 10), "A new copy already includes the server's choice")

    def test_silent_player_is_released(self):
        match, rules = self.rules()
        rules.opened()
        self.now += 40000
        self.tick(rules)
        self.now += match_rules.GRACE - 1000
        self.tick(rules)
        self.assertEqual(match.joined, {0, 1})
        match.completed.add(0)
        self.now += 1000
        self.tick(rules)
        self.assertTrue(match.clients[1].closed and not match.clients[0].closed)
        self.assertEqual(match.completed, {0, 1})

    def test_rescued_player(self):
        match, rules = self.rules()
        rules.open = True
        status = lambda: json.loads((self.storage / "status.json").read_text())["stuck"]
        rules.rescued(1, False)
        self.tick(rules)
        self.assertEqual((self.notices(match, 0)[0], status()), ("rescue|1", []))
        rules.rescued(1, True)
        self.tick(rules)
        self.assertEqual((self.notices(match, 0)[-1], status()), ("stuck|1", [1]))
        rules.joined(1)
        self.tick(rules)
        self.assertEqual(status(), [])

    def test_silent_game_loads_again(self):
        # Player 1's game never answers after the turn's last order, and later never opens the next turn.
        match, rules = self.rules(timer=False)
        self.tick(rules)
        again = lambda: [m for m in match.clients[1].lines if "reload" in m]
        match.held, match.verified = 0, {0}
        for seconds in range(0, 90, 10):
            self.tick(rules)
            self.assertEqual(again(), [], seconds)
            self.now += 10000
        self.tick(rules)
        self.tick(rules)
        self.assertEqual(again(), [dict(reload="silent")])
        self.assertFalse(any("reload" in m for m in match.clients[0].lines))
        # An answer in time starts the wait afresh.
        match.held, match.open_at, match.ready_at = None, None, {0: self.now}
        self.now += 80000
        self.tick(rules)
        match.ready_at[1] = self.now
        self.tick(rules)
        del match.ready_at[1]
        self.now += 80000
        self.tick(rules)
        self.assertEqual(len(again()), 1)
        # Nobody waits for a player who is gone, still loading or whose turn has ended.
        match.completed = {1}
        self.now += 200000
        self.tick(rules)
        self.assertEqual(len(again()), 1)

    def test_team_votes(self):
        Game.homes = [[0, True, 30], [1, True, 4], [2, True, 9], [3, True, 25]]
        self.addCleanup(setattr, Game, "homes", [[0, True, 20], [1, True, 5]])
        match, rules = self.rules(4)
        self.tick(rules)
        self.assertEqual(rules.sides, [[1, 2], [0, 3]])
        rules.say(1, "/ff")
        rules.say(1, "/ff")
        self.assertIsNone(rules.over, "One player cannot vote twice")
        self.assertEqual(self.notices(match, 0)[-1], "vote|ff|1|1|2|0|30|0")
        match.watchers.discard(2)
        self.tick(rules)
        self.assertIsNone(rules.over, "A teammate leaving does not pass a vote")
        match.watchers.add(2)
        rules.say(0, "/ff")
        self.assertIsNone(rules.over, "The other side has its own vote")
        rules.say(2, "/ff")
        self.assertEqual((rules.over["reason"], rules.over["winner"]), ("concede", 1))
        self.assertEqual(self.rules(4)[1].over, rules.over)

    def test_draw(self):
        Game.homes = [[0, True, 30], [1, True, 4], [2, True, 9], [3, True, 25]]
        self.addCleanup(setattr, Game, "homes", [[0, True, 20], [1, True, 5]])
        match, rules = self.rules(4)
        rules.say(0, "/draw")
        self.assertEqual(self.notices(match, 0)[-1], "noside")
        self.tick(rules)
        rules.say(1, "/draw")
        rules.say(2, "/yes")
        self.assertEqual([self.notices(match, i)[-1] for i in range(4)],
                         [f"vote|draw|1|2/2|0/2|-1|30|{asked}" for asked in (1, 0, 0, 1)], "West agrees, East is still asked")
        rules.say(0, "/draw")
        self.assertIsNone(rules.over, "One of two is not more than half")
        rules.say(3, "/no")
        self.assertEqual((self.notices(match, 1)[-1], rules.ballot), ("rejected|draw|-1", None))
        for seat in (0, 1, 3):
            rules.say(seat, "/draw")
        self.assertIsNone(rules.over)
        rules.say(2, "/yes")
        self.assertEqual((rules.over["reason"], rules.over["winner"], rules.over["sides"]), ("draw", None, [[1, 2], [0, 3]]))
        self.assertEqual(self.notices(match, 0)[-1], "draw")

    def test_draw_needs_both_sides(self):
        match, rules = self.rules()
        self.tick(rules)
        self.leave(match, rules, 1)
        rules.say(0, "/draw")
        self.assertIsNone(rules.over, "Nobody on the other side can agree")
        self.join(match, rules, 1)
        rules.say(1, "/yes")
        self.assertEqual(rules.over["reason"], "draw")

    def test_later_first_turn(self):
        """A later starting era begins on a later turn, still without a clock."""
        match, rules = self.rules(first=100, timer=60)
        match.turn = 100
        rules.opened()
        self.assertIsNone(rules.length)
        match.turn = 115
        rules.say(0, "/remake")
        self.assertEqual(self.notices(match, 0), ["late|115"])
        match.turn = 101
        rules.opened()
        self.assertEqual(rules.length, 60000)

    def test_first_turn_waits(self):
        """The first turn waits for everyone, whatever its number. A later one opens without an absent player."""
        for first in (0, 125):
            for turn, ready, shut, opens in ((first, {0}, set(), False), (first, {0, 1}, set(), True), (first + 1, {0}, set(), True),
                                             (first, {0}, {1}, True)):
                sent = []
                match = SimpleNamespace(turn=turn, living={0, 1}, completed=set(), ready_at=dict.fromkeys(ready, 0),
                                        open_at=None, rules=SimpleNamespace(first=first, shut=shut, opened=lambda: None),
                                        watched=lambda: {0}, announce_opening=sent.append)
                coordinator.Match.try_open(match, 0)
                self.assertEqual(bool(sent), opens, (first, turn, ready, shut))

    def test_no_clock(self):
        match, rules = self.rules(timer=0)
        rules.opened()
        self.assertIsNone(rules.length)

    def test_remake(self):
        match, rules = self.rules()
        match.turn = 15
        rules.say(0, "/remake")
        self.assertEqual(self.notices(match, 0), ["late|15"])
        self.assertEqual(self.notices(match, 1), [])
        match.turn = 14
        match.watchers.discard(1)
        rules.say(0, "/remake")
        self.assertIsNone(rules.over, "Nobody can remake while the opponent is away")
        self.assertEqual(self.notices(match, 0)[-1], "vote|remake|0|1|2|-1|30|0")
        match.watchers.add(1)
        rules.say(0, "/remake")
        self.assertIsNone(rules.over)
        rules.say(1, "/remake")
        self.assertEqual(rules.over["reason"], "remake")
        self.tick(rules)
        self.assertTrue(rules.done.is_set())
        self.assertEqual(match.clients[0].lines[-1]["over"]["reason"], "remake")

    def test_team_remake(self):
        match, rules = self.rules(6)
        for seat in (0, 4, 5):
            rules.say(seat, "/remake")
        self.assertIsNone(rules.over, "Half of the connected players is not enough")
        self.assertEqual(self.notices(match, 0)[-1], "vote|remake|0|3|4|-1|30|0")
        match.watchers -= {1, 2}
        self.tick(rules)
        self.assertIsNone(rules.over, "Players leaving do not pass a vote")
        rules.say(0, "/remake")
        self.assertEqual(rules.over["reason"], "remake")

    def test_vote_expires(self):
        match, rules = self.rules(4)
        rules.opened()
        rules.say(0, "/remake")
        self.assertEqual(self.notices(match, 0)[-1], "vote|remake|0|1|3|-1|30|0")
        self.assertEqual(self.notices(match, 1)[-1], "vote|remake|0|1|3|-1|30|1", "Everyone else is asked")
        self.assertFalse(rules.halted, "A vote stops nobody's turn")
        self.now += 10000
        rules.say(1, "/yes")
        self.assertEqual(self.notices(match, 2)[-1], "vote|remake|0|2|3|-1|20|1")
        self.now += 19000
        self.tick(rules)
        self.assertIsNotNone(rules.ballot)
        self.now += 1000
        self.tick(rules)
        self.assertEqual(self.notices(match, 3)[-1], "expired|remake|-1")
        rules.say(2, "/yes")
        self.assertEqual(self.notices(match, 2)[-1], "novote")
        rules.say(2, "/remake")
        rules.say(3, "/remake")
        self.assertIsNone(rules.over, "Votes from the cancelled ballot do not count")
        rules.say(1, "/yes")
        self.assertEqual(rules.over["reason"], "remake")

    def test_vote_refused(self):
        match, rules = self.rules(4)
        rules.say(0, "/remake")
        rules.say(1, "/no")
        self.assertIsNotNone(rules.ballot, "Three of four can still agree")
        rules.say(2, "/no")
        self.assertEqual(self.notices(match, 0)[-1], "rejected|remake|-1")
        self.assertIsNone(rules.ballot)
        rules.say(0, "/remake")
        rules.say(1, "/no")
        rules.say(1, "/yes")
        rules.say(2, "/yes")
        self.assertEqual(rules.over["reason"], "remake", "A player may change their mind")

    def test_one_vote_at_a_time(self):
        match, rules = self.rules()
        self.tick(rules)
        rules.say(0, "/remake")
        rules.say(1, "/ff")
        self.assertEqual(self.notices(match, 1)[-1], "busy")
        self.assertIsNone(rules.over)
        rules.say(1, "/no")
        rules.say(1, "/ff")
        self.assertEqual(rules.over["reason"], "concede")

    def test_side_vote_is_its_own(self):
        Game.homes = [[0, True, 30], [1, True, 4], [2, True, 9], [3, True, 25]]
        self.addCleanup(setattr, Game, "homes", [[0, True, 20], [1, True, 5]])
        match, rules = self.rules(4)
        self.tick(rules)
        rules.say(1, "/ff")
        self.assertEqual([self.notices(match, i)[-1][-1] for i in range(4)], list("0010"), "Only the teammate is asked")
        rules.say(0, "/yes")
        self.assertEqual(self.notices(match, 0)[-1], "novote")
        self.assertIsNone(rules.over)

    def leave(self, match, rules, seat):
        match.joined.discard(seat)
        match.watchers.discard(seat)
        rules.disconnected(seat, True)

    def join(self, match, rules, seat):
        match.joined.add(seat)
        match.watchers.add(seat)
        rules.joined(seat)

    def test_match_waits_for_a_player(self):
        match, rules = self.rules()
        rules.opened()
        self.leave(match, rules, 1)
        self.now += match_rules.RETURNING - 1000
        self.tick(rules)
        self.assertFalse(rules.halted, "A short drop does not pause")
        self.now += 1000
        self.tick(rules)
        self.assertTrue(rules.halted)
        self.assertEqual(self.notices(match, 0), ["sides|1|0", "hold|1|120"])
        left = rules.left
        self.now += 60000
        self.tick(rules)
        rules.loads(1)
        self.now += 50000
        self.tick(rules)
        self.assertTrue(rules.halted, "Still paused while their game loads")
        self.join(match, rules, 1)
        self.tick(rules)
        self.assertEqual((rules.halted, rules.expired), (False, False))
        self.assertEqual(self.notices(match, 0)[-1], "back|1")
        self.assertEqual(rules.deadline - self.now, left, "The pause cost nobody any time")

    def test_wait_has_an_end(self):
        match, rules = self.rules()
        rules.opened()
        self.leave(match, rules, 1)
        for step in (5000, 60000, 59000):
            self.now += step
            self.tick(rules)
        self.assertTrue(rules.halted)
        self.now += 1000
        self.tick(rules)
        self.assertFalse(rules.halted)
        self.assertEqual(self.notices(match, 0)[-1], "regent|1")
        self.assertEqual((match.regents, match.completed), ([(1, match_rules.ABSENT, 0)], set()))
        match.completed.add(0)
        self.tick(rules)
        self.assertEqual(match.completed, {0, 1}, "Nobody waits for the clock once the others are done")
        match.turn, match.completed = 2, set()
        rules.advanced()
        rules.opened()
        self.tick(rules)
        self.assertFalse(rules.halted, "One absence pauses the match once")
        self.assertEqual(match.completed, set(), "Civ V has not played yet")
        match.game.played = (1,)
        self.tick(rules)
        self.assertEqual(match.completed, {1})
        self.assertNotIn("away|1", self.notices(match, 0))
        self.join(match, rules, 1)
        self.tick(rules)
        self.assertEqual(match.regents[1:], [(1, match_rules.BACK, 0)])
        self.assertEqual(self.notices(match, 0)[-1], "returned|1")
        self.leave(match, rules, 1)
        match.completed.clear()
        self.now += 6000
        self.tick(rules)
        self.assertTrue(rules.halted, "A new absence gets a new wait")

    def test_return_as_time_runs_out(self):
        """Civ V itself hangs when a player reconnects at zero. Here every such turn has to end."""
        loop = asyncio.new_event_loop()
        self.addCleanup(loop.close)
        longest = {}
        for answers in (True, False):  # Whether the returning game closes its own turn
            for loading in (0, 3000, 40000):
                for away in (500, 4000, 7000):
                    for offset in range(-6000, 6001, 250):  # When the game starts to load, measured from zero
                        log = sqlite3.connect(":memory:")
                        match = Match(log)
                        match.rules = rules = MatchRules(match, dict(timer=True, remakeBefore=15))
                        rules.opened()
                        zero = self.now + 40000
                        back = zero + offset
                        gone, joined, closes, left = back - away, back + loading, None, False
                        while match.living - match.completed:
                            self.now += 250
                            self.assertLess(self.now, zero + 300000, (answers, loading, away, offset))
                            if 0 in match.living - match.completed and rules.expired:
                                match.completed.add(0)
                            if gone <= self.now and not left:
                                left = True
                                match.joined.discard(1)
                                rules.disconnected(1, True)
                            if joined is not None and back <= self.now < joined and 1 not in rules.loading:
                                rules.loads(1)
                            if joined is not None and joined <= self.now:
                                joined, match.clients[1] = None, Stream()
                                match.joined.add(1)
                                rules.joined(1)
                            stream = match.clients[1]
                            if left and 1 in match.joined and rules.expired and not rules.halted and answers:
                                closes = closes or self.now + 500
                                if self.now >= closes:
                                    match.completed.add(1)
                            if stream.closed and 1 in match.joined - match.completed:
                                match.joined.discard(1)
                            loop.run_until_complete(rules.tick())
                        longest[answers] = max(longest.get(answers, 0), (self.now - max(zero, back + loading)) / 1000)
                        log.close()
        self.assertLess(longest[True], 10, longest)
        self.assertLess(longest[False], 45, longest)

    def test_turn_without_a_clock(self):
        match, rules = self.rules(timer=False)
        self.leave(match, rules, 1)
        self.now += 5000
        self.tick(rules)
        rules.say(0, "/unpause")
        self.tick(rules)
        self.assertEqual((match.regents, match.completed), ([(1, match_rules.ABSENT, 0)], set()))
        match.completed.add(0)
        self.tick(rules)
        self.assertEqual(match.completed, {0, 1})

    def four(self, **settings):
        Game.homes = [[0, True, 30], [1, True, 4], [2, True, 9], [3, True, 25]]
        self.addCleanup(setattr, Game, "homes", [[0, True, 20], [1, True, 5]])
        match, rules = self.rules(4, names=["Alan", "Bea", "Big Cai", "Bo"], **settings)
        self.tick(rules)
        return match, rules

    def test_kick(self):
        match, rules = self.four()
        rules.say(0, "/kick")
        rules.say(0, "/kick b")
        rules.say(0, "/kick Alan")
        self.assertEqual(self.notices(match, 0)[-3:], ["whom|1,2,3"] * 3)
        rules.say(0, "/kick big")
        self.assertEqual(self.notices(match, 1)[-1], "vote|kick|0|1|2|2|30|1")
        self.assertEqual(self.notices(match, 2)[-1], "vote|kick|0|1|2|2|30|0", "The player concerned has no vote")
        rules.say(2, "/no")
        self.assertEqual(self.notices(match, 2)[-1], "novote")
        rules.say(3, "/yes")
        self.tick(rules)
        self.assertEqual(match.regents, [(2, match_rules.REMOVED, 0b0110)])
        self.assertEqual(self.notices(match, 0)[-1], "kicked|2")
        self.assertEqual(match.clients[2].lines[-1]["over"]["reason"], "kicked")
        self.assertTrue(match.clients[2].closed)
        self.assertIsNone(rules.over, "Their side still has a player")
        match.watchers.discard(2)
        match.completed = {0, 1, 3}
        self.tick(rules)
        self.assertEqual(match.completed, {0, 1, 2, 3})
        self.assertFalse(rules.halted)
        rules.say(0, "/who")
        self.assertEqual(self.notices(match, 0)[-1], "who|0:done,1:done,2:computer,3:done")
        rules.say(0, "/kick 2")
        self.assertEqual(self.notices(match, 0)[-1], "vote|kick|0|1|2|1|30|0")
        rules.say(3, "/yes")
        self.tick(rules)
        self.tick(rules)
        self.assertEqual((rules.over["reason"], rules.over["winner"]), ("eliminated", 1), "Two AIs do not hold a side")

    def test_kick_someone_whose_game_hangs(self):
        """The vote also counts while a turn waits for that game before it closes or opens."""
        for stuck in (dict(held=0), dict(open_at=None)):
            match, rules = self.four()
            vars(match).update(stuck)
            self.assertIn(3, rules.present())
            rules.say(0, "/kick 4")
            rules.say(1, "/yes")
            self.tick(rules)
            self.assertEqual((rules.present(), match.regents), ({0, 1, 2}, []), "The others go on without them")
            match.held, match.open_at = None, self.now
            self.tick(rules)
            self.assertEqual((match.regents[0][:2], match.clients[3].closed), ((3, match_rules.REMOVED), True))
            self.assertEqual(rules.present(), {0, 1, 2})

    def test_kick_needs_company(self):
        match, rules = self.rules()
        rules.say(0, "/kick 2")
        self.assertEqual(self.notices(match, 0)[-1], "duel")
        match, rules = self.four()
        for seat in (1, 2, 3):
            self.leave(match, rules, seat)
        rules.say(0, "/kick Bea")
        self.assertIsNone(rules.expelled, "One player alone removes nobody")

    def test_nobody_has_to_wait(self):
        match, rules = self.rules()
        rules.opened()
        self.leave(match, rules, 1)
        self.now += 6000
        self.tick(rules)
        rules.say(0, "/unpause")
        self.tick(rules)
        self.assertFalse(rules.halted)
        self.assertEqual(self.notices(match, 0)[-2:], ["unpause|0", "regent|1"])
        self.join(match, rules, 1)
        self.tick(rules)
        self.leave(match, rules, 1)
        self.now += 6000
        self.tick(rules)
        self.assertTrue(rules.halted, "A later absence pauses again")
        rules.say(0, "/pause")
        self.now += 3600000
        self.tick(rules)
        rules.say(0, "/unpause")
        self.tick(rules)
        self.assertFalse(rules.halted)

    def test_no_wait_when_nobody_is_there_or_needed(self):
        match, rules = self.rules()
        rules.opened()
        for seat in (0, 1):
            self.leave(match, rules, seat)
        self.tick(rules)
        self.now += 600000
        self.tick(rules)
        self.join(match, rules, 0)
        self.tick(rules)
        self.assertFalse(rules.halted)
        self.now += 6000
        self.tick(rules)
        self.assertTrue(rules.halted, "The other player gets the full wait")
        match.completed.add(1)
        self.tick(rules)
        self.assertFalse(rules.halted, "Their turn is already over")

    def test_first_turn_is_not_paused_before_it_opens(self):
        match, rules = self.rules()
        match.turn, match.open_at = 0, None
        self.leave(match, rules, 1)
        self.now += 60000
        self.tick(rules)
        self.assertFalse(rules.halted)

    def test_claim(self):
        match, rules = self.rules()
        self.tick(rules)
        rules.say(0, "/claim")
        self.assertEqual(self.notices(match, 0)[-1], "here")
        self.leave(match, rules, 1)
        self.now += match_rules.CLAIM - 60000
        self.tick(rules)
        rules.say(0, "/claim")
        self.assertEqual(self.notices(match, 0)[-1], "wait|61")
        self.now += 60000
        self.tick(rules)
        rules.say(0, "/claim")
        self.assertEqual((rules.over["reason"], rules.over["winner"]), ("absent", 1))

    def test_team_claim_needs_the_whole_side_gone(self):
        match, rules = self.rules(4)
        rules.say(0, "/claim")
        self.assertEqual(self.notices(match, 0)[-1], "noside")
        Game.homes = [[0, True, 30], [1, True, 4], [2, True, 9], [3, True, 25]]
        self.addCleanup(setattr, Game, "homes", [[0, True, 20], [1, True, 5]])
        match.sequence += 1
        self.tick(rules)
        self.leave(match, rules, 1)
        self.now += match_rules.CLAIM
        self.tick(rules)
        rules.say(0, "/claim")
        self.assertEqual(self.notices(match, 0)[-1], "here")
        self.leave(match, rules, 2)
        self.now += match_rules.CLAIM
        self.tick(rules)
        rules.say(0, "/claim")
        self.assertEqual((rules.over["reason"], rules.over["winner"]), ("absent", 1))

    def test_more_time(self):
        match, rules = self.rules()
        rules.say(0, "/time")
        self.assertEqual(self.notices(match, 0)[-1], "notime")
        rules.opened()
        for left in (2, 1, 0):
            rules.say(0, "/time")
            self.assertEqual(self.notices(match, 1)[-1], f"time|0|60|{left}")
        self.assertEqual((rules.length, rules.deadline - self.now), (220000, 220000))
        rules.say(0, "/time")
        self.assertEqual(self.notices(match, 0)[-1], "nomore|3")
        _, restarted = self.rules()
        restarted.opened()
        restarted.say(0, "/time")
        self.assertEqual(self.notices(restarted.match, 0)[-1], "nomore|3")
        restarted.say(1, "/time")
        self.assertEqual(restarted.length, 100000)

    def test_the_watching_administrator_types(self):
        match, rules = self.rules(tools=True)
        heard = match.watching.heard
        rules.host_says("/pause")
        self.assertTrue(rules.paused)
        self.assertEqual((heard[-1], self.notices(match, 1)), ("pause|-1", ["pause|-1"]))
        rules.host_says("/who")
        self.assertEqual((heard[-1], self.notices(match, 1)), ("who|0:playing,1:playing", ["pause|-1"]))
        self.tick(rules)
        for text in ("/help", "/", "/remake", "/ff", "/what", "/grant", "/grant 1 56", "/grant 1 56 2 3", "/grant x 56 2",
                     "/grant -1 56 2", "/grant 1 ５６ 2", "/grant 1 5600000 2", "/revoke 1 56 2"):
            rules.host_says(text)
            self.assertEqual(heard.pop(), "hosthelp", text)
        # The pause stays, and the change waits only for a decision that is being made.
        match.window = {}
        rules.host_says("/grant 1 56 2")
        rules.host_says("/revoke 0 677")
        self.tick(rules)
        self.assertEqual(match.augments, [])
        match.window = None
        self.tick(rules)
        self.assertEqual(match.augments, [(1, match_rules.GRANT, 562), (0, match_rules.REVOKE, 6770)])
        self.assertTrue(rules.paused)
        self.tick(rules)
        self.assertEqual(len(match.augments), 2)
        # The game refuses it, or there is no such player.
        before = len(heard)
        rules.host_says("/revoke 0 999")
        rules.host_says("/grant 7 56 2")
        self.tick(rules)
        self.assertEqual([h for h in heard[before:] if h], ["unchanged", "unchanged"])
        self.assertEqual((len(match.augments), self.notices(match, 1)), (3, ["pause|-1", "sides|1|0"]))

    def test_the_panel_changes_augments(self):
        match, rules = self.rules(tools=True)
        self.admin(rules, "augment", seat=1, card=56, power=2)
        self.admin(rules, "pause")
        self.admin(rules, "augment", seat=0, card=677, power=0)
        self.assertEqual(match.augments, [(1, match_rules.GRANT, 562), (0, match_rules.REVOKE, 6770)])
        # The game refuses the first of these, and there is no such player for the second. The panel hears of both.
        self.admin(rules, "augment", seat=0, card=999, power=0)
        self.admin(rules, "augment", seat=7, card=56, power=2)
        self.assertEqual((rules.controlled, rules.refused), (9, [8, 9]))
        self.assertNotIn("unchanged", match.watching.heard)
        # A restart repeats none and remembers what was refused.
        match, again = self.rules(tools=True)
        again.listening()
        self.tick(again)
        status = json.loads((self.storage / "status.json").read_text())
        self.assertEqual((match.augments, status["tools"], status["refused"], status["controlled"]), ([], True, [8, 9], 9))
        match, plain = self.rules()
        self.admin(plain, "augment", seat=1, card=56, power=2)
        self.assertEqual((match.augments, plain.controlled), ([], 10))

    def test_only_a_tournament_match_has_the_tools(self):
        match, rules = self.rules()
        rules.host_says("/grant 1 56 2")
        rules.say(0, "/grant 1 56 2")
        self.tick(rules)
        self.assertEqual((match.augments, match.watching.heard[0], self.notices(match, 0)), ([], "hosthelp", ["unknown", "sides|1|0"]))

    def test_who_and_help(self):
        match, rules = self.rules(4)
        match.completed.add(1)
        self.leave(match, rules, 2)
        self.now += 6000
        match.joined.discard(3)
        rules.loads(3)
        rules.say(0, "/who")
        rules.say(0, "/help")
        rules.say(0, "/nonsense")
        self.assertEqual(self.notices(match, 0), ["who|0:playing,1:done,2:away,3:loading", "help", "unknown"])
        self.assertEqual(self.notices(match, 1), [])

    def test_side_eliminated(self):
        Game.homes = [[0, True, 30], [1, True, 4], [2, True, 9], [3, True, 25]]
        self.addCleanup(setattr, Game, "homes", [[0, True, 20], [1, True, 5]])
        match, rules = self.rules(4)
        self.tick(rules)
        match.living -= {0, 1}
        self.tick(rules)
        self.assertIsNone(rules.over, "Each side still has a player")
        match.living -= {3}
        self.tick(rules)
        self.assertEqual((rules.over["reason"], rules.over["winner"]), ("eliminated", 0))

    def test_loss_before_founding(self):
        Game.homes = [[0, True, 30], [1, False, 4], [2, True, 9], [3, False, 25]]
        self.addCleanup(setattr, Game, "homes", [[0, True, 20], [1, True, 5]])
        match, rules = self.rules(4)
        match.living.discard(1)
        self.tick(rules)
        self.assertIsNone(rules.sides, "One living player has yet to found a city")
        Game.homes[3][1] = True
        match.sequence += 1
        self.tick(rules)
        self.assertEqual(rules.sides, [[1, 2], [0, 3]])

    def test_results(self):
        for change, winner, reason in ((dict(living={0}), 1, "eliminated"),
                                       (dict(result=dict(team=1, victory=2)), 0, "victory")):
            self.log.execute("DROP TABLE IF EXISTS match_rules")
            match, rules = self.rules()
            vars(match).update(change)
            self.tick(rules)
            self.assertEqual((rules.over["reason"], rules.over["winner"], rules.over["sides"]), (reason, winner, [[1], [0]]))
            self.assertFalse(rules.done.is_set(), "The last order still has to arrive")

    def test_conceding_needs_both_capitals(self):
        Game.homes = [[0, True, 20], [1, False, 5]]
        self.addCleanup(setattr, Game, "homes", [[0, True, 20], [1, True, 5]])
        match, rules = self.rules()
        self.tick(rules)
        rules.say(0, "/ff")
        self.assertEqual(self.notices(match, 0), ["early"])
        Game.homes = [[0, True, 20], [1, True, 5]]
        match.sequence += 1
        self.tick(rules)
        rules.say(0, "/ff")
        self.assertEqual(rules.over["winner"], 0)


if __name__ == "__main__":
    unittest.main()
