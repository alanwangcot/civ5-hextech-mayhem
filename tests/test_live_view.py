# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Try to find anything on the live map that a viewer should not have.

A made-up 2v2 changes at random. Everything one side must not know carries a
number or word that appears nowhere else, so a leak shows up in the raw answer.
"""
import json
from pathlib import Path
import random
import re
import sys
from tempfile import TemporaryDirectory
from threading import Thread
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "server/web"), str(ROOT / "tests")]
import accounts
import live
import panel_server
import site_server
from store import Store
import stats
import test_match_stats
from test_match_site import Browser

WIDTH, HEIGHT = 9, 7
SIZE = WIDTH * HEIGHT
IRON, NO = 5, -1
MINOR, BARBARIANS = 22, 63
WEST, EAST = {0, 2}, {1, 3}


class World:
    """Writes the two files as the match server's game does."""

    def __init__(self, folder, seed=1):
        self.folder, self.random, self.secret = Path(folder), random.Random(seed), 700000
        self.folder.mkdir(parents=True, exist_ok=True)
        self.turn, self.ms, self.hidden = 5, 0, {}
        self.plots = [dict(i=i, terrain=1, kind=2, feature=NO, resource=NO, improvement=NO, route=NO, owner=NO, rivers=0,
                           pillaged=False, routePillaged=False, yields=[1, 0, 0, 0, 0, 0]) for i in range(SIZE)]
        self.units, self.cities, self.sight, self.next = {}, [], {}, 8192
        for seat in range(4):
            self.sight[seat] = dict(tiles=[[0] for _ in range(SIZE)], unseen=[])

    def mark(self, *seats):
        """A number only these seats may ever receive."""
        self.secret += 1
        self.hidden[self.secret] = set(seats)
        return self.secret

    def city(self, owner, tile, **more):
        private = dict(surplus=self.mark(owner), foodStored=self.mark(owner), foodNeeded=self.mark(owner), growthTurns=3,
                       kind="building", item=self.mark(owner), progress=self.mark(owner), cost=self.mark(owner),
                       productionTurns=self.mark(owner), productionBonus=0, majority=2,
                       religions=[dict(id=2, followers=self.mark(owner), pressure=1, holy=False, beliefs=[])])
        city = dict(id=self.mark(owner), owner=owner, x=tile % WIDTH, y=tile // WIDTH, name=f"City{owner}-{tile}",
                    nameKey=f"TXT_{owner}_{tile}", population=4, capital=not any(c["owner"] == owner for c in self.cities),
                    hp=200, maxHp=200, strength=9, **private)
        self.cities = [*self.cities, {**city, **more}]
        return self.cities[-1]

    def unit(self, owner, tile, **more):
        number = self.mark(owner)
        self.units[owner, number] = dict(id=number, owner=owner, x=tile % WIDTH, y=tile // WIDTH, type=3, hp=100, maxHp=100,
                                         embarked=False, civilian=False, **more)
        return owner, number

    def look(self, seat, tile, state, *memory):
        self.sight[seat]["tiles"][tile] = [state, *(memory or ([NO, NO, NO] if state & 3 == 1 else []))]

    def players(self):
        rows = []
        for seat in range(4):
            rows.append(dict(id=seat, civ=10 + seat, team=seat, name=f"Leader{seat}", minor=False, barbarian=False, alive=True,
                             color="#ffffff", secondary="#000000", capitalX=self.mark(seat), ruins=1, augments=[self.mark(seat)],
                             policies=[dict(id=self.mark(seat), count=2)], people=[dict(**{"class": self.mark(seat)}, total=1, held=1)],
                             wonders=[self.mark(seat)], culture=self.mark(seat), currentCulture=self.mark(seat), cpt=self.mark(seat),
                             happiness=self.mark(seat), tourism=self.mark(seat), goldenAges=1, goldenTurns=0,
                             goldenProgress=self.mark(seat), goldenThreshold=500, allies=[f"Ally{self.mark(seat)}"]))
        rows.append(dict(id=MINOR, civ=30, team=MINOR, name="Geneva", minor=True, barbarian=False, alive=True, color="#ffffff",
                         secondary="#000000", capitalX=NO, wars=[1, 3],
                         quests=[dict(player=seat, kind="ROUTE", turns=self.mark(seat), **{"global": False}) for seat in range(4)]))
        rows.append(dict(id=BARBARIANS, civ=31, team=63, name="Barbarians", minor=True, barbarian=True, alive=True, color="#ffffff",
                         secondary="#542020", capitalX=NO))
        return rows

    def report(self, **more):
        rows = [dict(id=seat, name=f"Leader{seat}", civ=10 + seat, techs=list(range(self.mark(seat) % 40)), science=self.mark(seat),
                     gold=self.mark(seat), gpt=self.mark(seat), faith=self.mark(seat), fpt=self.mark(seat), pantheon=NO, religion=NO,
                     religionName="", beliefs=[self.mark(seat)], cities=[dict(population=4, production=self.mark(seat), food=self.mark(seat))],
                     units=[dict(value=self.mark(seat))], ruins=1, militaryProduction=self.mark(seat),
                     otherProduction=self.mark(seat)) for seat in range(4)]
        self.append("CHMSpectator", dict(turn=self.turn, startTurn=5, players=rows, **more))

    def fight(self, player, target, value):
        self.append("CHMSpectator", dict(turn=self.turn, player=player, event="damage", target=target, unit=1, damage=30, kill=True, fullValue=value))

    def saved(self):
        self.append("CHMSpectator", dict(event="saved", turn=self.turn, seats=[
            dict(id=seat, militaryProduction=1, otherProduction=2, ruins=1) for seat in range(4)]))

    def append(self, name, row):
        with (self.folder / f"{name}.jsonl").open("a", encoding="utf-8") as file:
            file.write(json.dumps(row) + "\n")

    def frame(self, initial=False, **more):
        self.ms = 0 if initial else self.ms + 1000
        old = None if initial else self.sent
        rows = lambda now, before: [row for row in now if initial or row not in before]
        sight = dict(players=[dict(id=seat, unseen=look["unseen"], tiles=[
            [i, *tile] for i, tile in enumerate(look["tiles"]) if tile != ([0] if initial else old["sight"][seat][i])])
            for seat, look in self.sight.items()])
        row = dict(turn=self.turn, ms=self.ms, plots=rows(self.plots, old and old["plots"]), sight=sight, cities=self.cities, **more)
        if initial:
            row.update(initial=True, width=WIDTH, height=HEIGHT, wrapX=False, wrapY=False, units=list(self.units.values()))
            (self.folder / "CHMWorld.jsonl").write_bytes(b"")
        else:
            row["unitChanges"] = rows(self.units.values(), old["units"].values())
            row["unitRemoved"] = [dict(owner=key[0], id=key[1]) for key in old["units"] if key not in self.units]
        self.append("CHMWorld", row)
        self.sent = json.loads(json.dumps(dict(plots=self.plots, sight={k: v["tiles"] for k, v in self.sight.items()})))
        self.sent["sight"] = {int(k): v for k, v in self.sent["sight"].items()}
        self.sent["units"] = {key: dict(unit) for key, unit in self.units.items()}


def client(state, packet):
    """What live.js keeps."""
    if "world" in packet:
        state.update(plots={}, units={}, facts=packet["world"])
    state["plots"].update({row[0]: row for row in packet.get("plots", ())})
    for owner, number in packet.get("gone", ()):
        state["units"].pop((owner, number), None)
    state["units"].update({(u["owner"], u["id"]): u for u in packet.get("units", ())})
    for name in ("cities", "players", "shot"):
        if name in packet:
            state[name] = packet[name]
    return state


class LiveView(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.world = World(Path(self.temp.name) / "live")

    def board(self):
        board = live.Board(self.world.folder)
        board.read()
        self.assertEqual((board._skipped, board.ledger._skipped), (0, 0))
        return board

    def start(self):
        """Everyone knows a corner. Tile 40 is seen by nobody at first."""
        w = self.world
        for seat, tile in enumerate((0, 8, 18, 26)):
            for near in (tile, tile + 1 if seat % 2 == 0 else tile - 1):
                w.look(seat, near, 2)
                w.plots[near]["owner"] = seat
            w.city(seat, tile)
            w.unit(seat, tile)
        w.frame(initial=True, players=w.players())
        w.report(initial=True)
        self.shown = self.board()
        return w

    def views(self):
        self.shown.read()
        return [live.View(self.shown, frozenset(side)) for side in (WEST, EAST)]

    def text(self, side=WEST):
        self.shown.read()
        return json.dumps(live.View(self.shown, frozenset(side)).packet(None, 0))

    def clean(self, side, text):
        """No number that belongs to someone else may appear anywhere in the answer."""
        for number in map(int, set(re.findall(r"\b7\d{5}\b", text))):
            self.assertTrue(self.world.hidden[number] & side, f"{number} belongs to {self.world.hidden[number]}, sent to {side}: "
                            + text[max(0, text.index(str(number)) - 200):][:260])

    def test_enemy_cards_cities_and_production(self):
        w = self.start()
        for i in range(SIZE):  # Even with the whole map in sight.
            w.look(0, i, 2)
        w.frame(players=w.players())
        w.report()
        text = self.text()
        self.clean(WEST, text)
        state = client({}, json.loads(text))
        enemy = next(c for c in state["cities"] if c["owner"] == 1)
        self.assertEqual(set(enemy), set(live.BANNER) | {"id"})
        rows = {p["id"]: p for p in state["players"]}
        self.assertEqual(set(rows[1]), set(live.ROSTER))
        self.assertEqual(set(rows[3]), set(live.ROSTER))
        self.assertIn("science", rows[2], "A teammate's card is shared")
        self.assertIn("augments", rows[2])
        self.assertIn("item", next(c for c in state["cities"] if c["owner"] == 2))
        own = next(row for row in state["plots"].values() if row[0] == 0)
        self.assertEqual(len(own), 11)
        self.assertTrue(all(len(row) == 10 for row in state["plots"].values() if row[7] not in WEST), "Only own yields")

    def test_units(self):
        w = self.start()
        spy, sub = w.unit(1, 40), w.unit(3, 41)
        w.look(0, 41, 2)
        w.sight[0]["unseen"] = [list(sub)]
        w.frame()
        state = client({}, json.loads(self.text()))
        self.assertEqual({u["owner"] for u in state["units"].values()}, WEST)
        w.look(2, 40, 2)
        w.look(2, 41, 2)  # The teammate detects submarines.
        w.frame()
        text = self.text()
        self.clean(WEST, text)
        seen = [u for u in client({}, json.loads(text))["units"].values() if u["owner"] not in WEST]
        self.assertEqual({(u["owner"], u["x"], u["y"]) for u in seen}, {(1, 4, 4), (3, 5, 4)})
        self.assertTrue(all(u["id"] >= 1000000 for u in seen), "Engine numbers count every unit ever built")
        del spy

    def test_aircraft_visibility(self):
        w = self.start()
        own = w.unit(0, 0, air=True, carrier="0/123")
        w.look(0, 8, 2)
        w.unit(1, 8, air=True)
        hidden = w.unit(1, 8, air=True, carrier="1/456")
        w.sight[0]["unseen"] = [list(hidden)]
        w.frame()
        text = self.text()
        self.clean(WEST, text)
        units = client({}, json.loads(text))["units"]
        self.assertEqual(units[own]["carrier"], "0/123")
        visible = [u for u in units.values() if u["owner"] == 1 and u.get("air")]
        self.assertEqual(len(visible), 1)
        self.assertNotIn("carrier", visible[0])

    def test_resources_nobody_has_discovered(self):
        w = self.start()
        w.plots[0].update(resource=IRON)
        w.plots[30].update(resource=IRON, yields=[1, 3, 0, 0, 0, 0])
        w.look(0, 0, 2 + 4)
        w.look(0, 30, 2 + 4)
        w.look(0, 31, 2)
        w.frame()
        plots = client({}, json.loads(self.text()))["plots"]
        self.assertEqual((plots[0][4], plots[30][4]), (NO, NO))
        self.assertEqual(plots[30][1:4] + plots[30][5:], plots[31][1:4] + plots[31][5:], "Nothing may hint at it")
        # A teammate knows iron but has never been there. Then they arrive.
        w.look(2, 30, 2)
        w.frame()
        self.assertEqual(client({}, json.loads(self.text()))["plots"][30][4], IRON)

    def test_fog_keeps_the_last_look(self):
        w = self.start()
        w.plots[40].update(owner=1, feature=7, improvement=2)
        city = w.city(1, 40)
        w.look(0, 40, 2)
        w.frame()
        self.shown.read()
        view = live.View(self.shown, frozenset(WEST))
        packet = view.packet(None, 0)
        w.look(0, 40, 1, 1, 2, NO)
        w.frame()
        w.plots[40].update(feature=NO, improvement=9, pillaged=True, owner=3)
        city.update(owner=3, name="Taken", population=9)
        w.frame()
        self.shown.read()
        late = view.packet(view.session, packet["seq"])
        state = client(client({}, packet), late)
        self.assertEqual(state["plots"][40][3:], [7, NO, 2, NO, 1, 0, 4])
        old, = [c for c in state["cities"] if c["y"] * WIDTH + c["x"] == 40]
        self.assertEqual((old["owner"], old["name"], old["population"], old["fog"]), (1, "City1-40", 4, True))
        self.assertNotIn("Taken", json.dumps(late))
        # A razed city stays on the map until someone looks again.
        w.cities = [c for c in w.cities if c is not city]
        w.frame()
        self.assertIn("City1-40", self.text())
        w.look(2, 40, 2)
        w.frame()
        self.assertNotIn("City1-40", self.text())

    def test_unknown_city_in_remembered_land(self):
        w = self.start()
        w.look(0, 40, 1)
        w.city(1, 40)
        w.plots[40]["owner"] = 1
        w.frame()
        text = self.text()
        self.assertNotIn("City1-40", text)
        self.assertEqual(client({}, json.loads(text))["plots"][40][7], NO)
        # The same after the website restarts and only has the file.
        self.shown = self.board()
        self.assertNotIn("City1-40", self.text())
        w.frame(initial=True, players=w.players())
        self.shown = self.board()
        self.assertNotIn("City1-40", self.text())

    def test_moments(self):
        w = self.start()
        sub = w.unit(3, 41)
        w.look(0, 41, 2)
        w.sight[0]["unseen"] = [list(sub)]
        w.frame()
        self.shown.read()
        west, east = self.views()
        marks = [(v, v.packet(None, 0)["seq"]) for v in (west, east)]
        spot = lambda tile, **more: dict(x=tile % WIDTH, y=tile // WIDTH, **more)
        news = [dict(kind="wonder", owner=1, building=w.mark(1), city="City1", turns=3), dict(kind="augment", owner=3, card=w.mark(3)),
                dict(kind="augment", owner=3, card=w.mark(3), target=0), dict(kind="war", owner=1, target=MINOR),
                dict(kind="war", owner=1, target=0), dict(kind="wonder", owner=2, building=w.mark(2), city="City2", turns=3)]
        hits = [spot(40, amount=w.mark(1), owner=1, city=False), spot(41, amount=w.mark(3), owner=3, city=False),
                spot(0, amount=w.mark(0), owner=0, city=True)]
        w.frame(news=news, hits=hits, shot=spot(40, reason="settler", owner=1))
        self.shown.read()
        got, other = [v.packet(v.session, seq) for v, seq in marks]
        self.clean(WEST, json.dumps(got))
        self.assertEqual([(e["kind"], e["owner"]) for e in got["news"]], [("war", 1), ("wonder", 2)])
        self.assertEqual([h["y"] * WIDTH + h["x"] for h in got["hits"]], [0])
        self.assertNotIn("shot", got)
        self.assertEqual(len(other["news"]), 5)
        # A fight in sight names nobody. One around a hidden submarine is not shown.
        w.frame(shot=spot(41, reason="battle", owner=3))
        self.shown.read()
        self.assertNotIn("shot", west.packet(west.session, got["seq"]))
        w.unit(1, 41)
        w.frame(shot=spot(41, reason="battle", owner=1))
        self.shown.read()
        self.assertEqual(set(west.packet(west.session, got["seq"])["shot"]), {"x", "y", "ms", "reason"})

    def test_city_states(self):
        w = self.start()
        w.city(MINOR, 44)
        w.frame()
        self.assertNotIn("Geneva", self.text())
        w.look(0, 44, 2)
        w.frame()
        text = self.text()
        self.clean(WEST, text)
        state = next(p for p in json.loads(text)["players"] if p["id"] == MINOR)
        self.assertEqual((state["wars"], {q["player"] for q in state["quests"]}), ([], WEST))

    def test_combat_totals(self):
        w = self.start()
        w.fight(0, 1, 50)
        w.fight(0, 1, 30)
        w.fight(3, 2, 40)
        w.fight(1, MINOR, 70)
        rows = {p["id"]: p for p in json.loads(self.text())["players"]}
        self.assertEqual((rows[0]["kills"], rows[0]["destroyed"], rows[0]["vs"]), (2, 80, {"1": 80}))
        self.assertEqual((rows[2]["losses"], rows[2]["lostTo"]), (40, {"3": 40}))
        # The game loads the save of the next turn. Only what came after the save is played again.
        w.turn += 1
        w.fight(0, 1, 7)
        w.saved()
        w.fight(0, 1, 10)
        w.report(initial=True)
        w.fight(0, 1, 50)
        rows = {p["id"]: p for p in json.loads(self.text())["players"]}
        self.assertEqual((rows[0]["kills"], rows[0]["destroyed"], rows[0]["ruins"]), (4, 137, 2))

    def test_interruptions_change_no_totals(self):
        """The running match must show what its finished page will, whenever someone looks."""
        class Game(test_match_stats.Game):
            def players(self):
                return [dict(p, cities=[dict(c, production=2, food=3) for c in p["cities"]]) for p in super().players()]

        def play(name, breaks, first=0):
            folder = Path(self.temp.name) / name
            folder.mkdir()
            game, ledger = Game(folder / stats.LEDGER), live.Ledger(folder / stats.LEDGER)
            game.load(first)
            ledger.read()
            for turn in range(first + 1, first + 25):
                game.play(turn)
                ledger.read()
                if turn - first in breaks:
                    game.act("orders", 5)
                    ledger.read()
                    with game.path.open("ab") as stream:  # The game dies while it writes a line.
                        stream.write(b'{"turn":20,"player":1,"event":"dam')
                    ledger.read()
                    game.load(max(first, turn // 10 * 10))
                    ledger.read()
                    game.play(turn)
            game.act("orders", 5)
            ledger.read()
            finished = stats.summary(folder, first)["seats"]
            cards = {seat: ledger.player(seat, set(range(4))) for seat in range(4)}
            for seat, card in cards.items():
                done = finished[str(seat)]
                self.assertEqual({k: card[k] for k in ("kills", "destroyed", "losses", "upgrade", "ruins", "militaryProduction", "otherProduction")},
                                 dict(kills=done["kills"], destroyed=done["destroyed"], losses=done["losses"], upgrade=done["upgradeGold"],
                                      ruins=done["ruins"], militaryProduction=done["military"], otherProduction=done["other"]))
                self.assertEqual(card["vs"], {int(k): v[2] for k, v in done["against"].items() if v[2]})
            return cards
        self.assertEqual(play("broken", {4, 10, 13, 20, 24}), play("whole", ()))
        # A later starting era begins on a later turn.
        self.assertEqual(play("late", {4, 10, 13, 20, 24}, 125), play("late whole", (), 125))

    def test_random_play(self):
        """Changes must rebuild exactly the fresh view, and neither may contain a foreign number."""
        w = self.start()
        views = [(live.View(self.shown, None if side is None else frozenset(side)), side, {}, [0])
                 for side in (WEST, EAST, {0}, {3}, None)]
        for step in range(250):
            chance = w.random
            for _ in range(chance.randrange(6)):
                seat, tile = chance.randrange(4), chance.randrange(SIZE)
                old = w.sight[seat]["tiles"][tile][0] & 3
                resource = 4 * (w.plots[tile]["resource"] != NO and seat != 1)
                if old == 2:
                    plot = w.plots[tile]
                    w.look(seat, tile, 1 + resource, plot["owner"], plot["improvement"], plot["route"])
                else:
                    w.look(seat, tile, 2 + resource)
            for key in chance.sample(sorted(w.units), min(3, len(w.units))):
                tile = chance.randrange(SIZE)
                w.units[key] = dict(w.units[key], x=tile % WIDTH, y=tile // WIDTH, hp=chance.randrange(1, 100))
            if chance.random() < .3:
                w.unit(chance.randrange(4), chance.randrange(SIZE))
            if chance.random() < .1 and len(w.units) > 4:
                del w.units[chance.choice(sorted(w.units))]
            if chance.random() < .1:
                free = [i for i in range(SIZE) if not any(c["y"] * WIDTH + c["x"] == i for c in w.cities)]
                w.city(chance.randrange(4), chance.choice(free))
            w.sight = {seat: dict(look, unseen=[list(key) for key in w.units if key[0] != seat and key[1] % 5 == 0])
                       for seat, look in w.sight.items()}
            if chance.random() < .1:
                w.turn += 1
                w.report()
            tile = chance.randrange(SIZE)
            w.frame(hits=[dict(x=tile % WIDTH, y=tile // WIDTH, amount=5, owner=chance.randrange(4), city=False)],
                    **(dict(players=w.players()) if chance.random() < .3 else {}))
            if step == 120:
                w.frame(initial=True, players=w.players())
            self.shown.read()
            for view, side, state, last in views:
                if chance.random() < .3:
                    continue  # A slow browser
                packet = view.packet(view.session, last[0]) if state else view.packet(None, 0)
                last[0] = packet["seq"]
                client(state, json.loads(json.dumps(packet)))
                fresh = client({}, json.loads(json.dumps(live.View(self.shown, view.seats).packet(None, 0))))
                self.assertEqual(state["plots"], fresh["plots"])
                self.assertEqual(state["players"], fresh["players"])
                self.assertEqual(state["cities"], fresh["cities"])
                place = lambda units: sorted((u["owner"], u["x"], u["y"], u["hp"]) for u in units.values())
                self.assertEqual(place(state["units"]), place(fresh["units"]))
                if side is None:
                    self.assertEqual(len(state["units"]), len(w.units))
                    continue
                self.clean(side, json.dumps(packet))
                sees = lambda i: any(w.sight[seat]["tiles"][i][0] & 3 == 2 for seat in side)
                self.assertEqual(set(state["plots"]), {i for i in range(SIZE) if any(w.sight[s]["tiles"][i][0] for s in side)})
                for unit in state["units"].values():
                    self.assertTrue(unit["owner"] in side or sees(unit["y"] * WIDTH + unit["x"]))
                expected = [key for key, unit in w.units.items() if key[0] in side or any(
                    w.sight[s]["tiles"][unit["y"] * WIDTH + unit["x"]][0] & 3 == 2 and list(key) not in w.sight[s]["unseen"] for s in side)]
                self.assertEqual(len(state["units"]), len(expected))
                for hit in packet.get("hits", ()):
                    self.assertTrue(hit.get("owner") in side or sees(hit["y"] * WIDTH + hit["x"]))

    def test_files_that_stop_and_start(self):
        w = self.start()
        view = live.View(self.shown, frozenset(WEST))
        first = view.packet(None, 0)
        path = w.folder / "CHMWorld.jsonl"
        path.write_bytes(b"")  # The game starts its map over and is still writing.
        self.shown.read()
        self.assertTrue(self.shown.ready)
        self.assertEqual(view.packet(view.session, first["seq"])["seq"], first["seq"])
        w.turn += 1
        w.frame(initial=True, players=w.players())
        whole = path.read_bytes()
        path.write_bytes(whole[:-40])
        self.shown.read()
        path.write_bytes(whole)
        self.shown.read()
        packet = view.packet(view.session, first["seq"])
        self.assertNotIn("world", packet, "The browser keeps its map and camera")
        self.assertGreaterEqual(packet["ms"], first["ms"])
        self.assertEqual(packet["turn"], w.turn)


class Access(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.store = Store(self.root / "site.sqlite3")
        self.site = site_server.build(self.store.path, 0, matches=self.root / "matches")
        self.panel = panel_server.build(self.store.path, self.root, 0, matches=self.root / "matches")
        for server in (self.site, self.panel):
            Thread(target=server.serve_forever, daemon=True).start()
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
        self.people = []
        for name in ("Ada", "Bob", "Cyn", "Dan", "Eve"):
            browser = Browser(self.site.server_port)
            invite, = accounts.create_invites(self.store, 1, "")
            self.assertEqual(browser.post("register", invite=invite, name=name, password="harbour-Lantern")[0], 200)
            self.people.append(browser)
        with self.store.write() as db:
            db.execute("INSERT INTO rooms (id,code,owner,size,state,created) VALUES (1,'ABC234',1,4,'playing',0)")
            db.executemany("INSERT INTO members (room,user,joined,seen) VALUES (1,?,0,0)", [(i,) for i in (1, 2, 3, 4)])
        self.match(1)

    def match(self, number, sides=None):
        with self.store.write() as db:
            db.execute("INSERT INTO matches (id,room,map,state,created) VALUES (?,1,?,'open',0)", (number, number))
            db.executemany("INSERT INTO seats (match,seat,user,civ) VALUES (?,?,?,'ROME')", [(number, i, i + 1) for i in range(4)])
        self.status(number, sides)
        w = self.world = World(self.root / "matches" / str(number) / "live", number)
        for seat in range(4):
            w.look(seat, seat * 10, 2)
            w.unit(seat, seat * 10)
        players = w.players()
        self.held = [p["augments"] for p in players if "augments" in p]
        w.frame(initial=True, players=players)
        w.report(initial=True)

    def status(self, number, sides, state="playing"):
        with self.store.write() as db:
            db.execute("UPDATE matches SET status=? WHERE id=?", (json.dumps(dict(turn=5, seats=[], paused=False, sides=sides)), number))
            db.execute("UPDATE rooms SET state=?", (state,))
        time.sleep(live.READ_SECONDS)

    def look(self, person, view="full", **more):
        query = "&".join(f"{k}={v}" for k, v in dict(code="abc234", view=view, **more).items())
        return person.get("live?" + query)

    def test_who_sees_what(self):
        for view in ("full", "west", "east", "own", "0", ""):
            status, answer = self.look(self.people[0], view)
            self.assertEqual((status, answer["view"], answer["views"], answer["own"]), (200, "own", ["own"], [0]))
            self.assertEqual([row[0] for row in answer["plots"]], [0], "No teammates before the sides are decided")
        status, answer = self.look(self.people[4], "west")
        self.assertEqual((answer["view"], answer["views"], len(answer["plots"])), ("full", ["full"], SIZE))
        self.assertEqual({p["name"] for p in answer["players"]}, {"Ada", "Bob", "Cyn", "Dan", "Geneva", "Barbarians"})

        self.status(1, [[0, 2], [1, 3]])
        for person, tiles in zip(self.people, ([0, 20], [10, 30], [0, 20], [10, 30])):
            answer = self.look(person, "full")[1]
            self.assertEqual([row[0] for row in answer["plots"]], tiles)
        views = [len(self.look(self.people[4], view)[1]["plots"]) for view in ("full", "west", "east")]
        self.assertEqual(views, [SIZE, 2, 2])

        # The page leaves out the augments of a plain match.
        self.assertEqual(answer["mod"], "chm")
        with self.store.write() as db:
            db.execute("UPDATE rooms SET custom=?", (json.dumps(dict(mod="bnw")),))
        self.assertEqual(self.look(self.people[0])[1]["mod"], "bnw")

        # Another view's place in the feed is worth nothing.
        full = self.look(self.people[4], "full")[1]
        stolen = self.look(self.people[0], "full", session=full["session"], after=full["seq"])[1]
        self.assertEqual([row[0] for row in stolen["plots"]], [0, 20])

    def test_strangers_and_odd_requests(self):
        self.assertEqual(self.look(Browser(self.site.server_port))[0], 401)
        self.assertEqual(self.look(Browser(self.panel.server_port))[0], 401)
        self.assertEqual(self.people[4].get("live?code=ZZZZZZ")[0], 404)
        self.assertEqual(self.people[4].get("live")[0], 404)
        self.assertEqual(self.people[4].get("live?code=../../etc")[0], 404)
        for after in ("-1", "x", "999999", "%C2%B2"):
            self.assertIn("world", self.look(self.people[4], session="a", after=after)[1])
        for path in ("/live/../store.py", "/matches/1/live/CHMWorld.jsonl", "/live.py"):
            self.assertEqual(self.people[4].call("GET", path)[0], 404)
        with self.store.write() as db:  # A player whose seat is missing is still a player.
            db.execute("DELETE FROM seats WHERE seat=3")
        answer = self.look(self.people[3])[1]
        self.assertEqual((answer["views"], answer.get("waiting"), "plots" in answer), (["own"], True, False))
        with self.store.write() as db:
            db.execute("UPDATE users SET disabled=1 WHERE id=5")
        self.assertEqual(self.look(self.people[4])[0], 401)

    def test_administrator(self):
        admin = Browser(self.panel.server_port)
        link = panel_server.ticket(self.root, self.panel.server_port)
        self.assertEqual(admin.post("enter", ticket=link.split("#")[1])[0], 200)
        self.status(1, [[0, 2], [1, 3]])
        counts = [len(self.look(admin, view)[1]["plots"]) for view in ("full", "west", "east")]
        self.assertEqual(counts, [SIZE, 2, 2])
        self.assertTrue(self.look(admin)[1]["admin"])
        self.assertFalse(self.look(self.people[4])[1]["admin"])
        self.assertEqual(admin.call("GET", "/live.html")[0], 200)
        self.assertEqual(admin.get("augments?code=abc234"), (200, dict(seats=self.held)))
        self.assertEqual((self.people[0].get("augments?code=abc234")[0], admin.get("augments?code=nothing")[0]), (404, 404))

    def test_remake_restart_and_finish(self):
        first = self.look(self.people[0])[1]
        self.world.look(0, 1, 2)
        self.world.frame()
        time.sleep(live.READ_SECONDS)
        change = self.look(self.people[0], session=first["session"], after=first["seq"])[1]
        self.assertEqual(([row[0] for row in change["plots"]], "world" in change), ([1], False))
        # The website restarts.
        self.site.RequestHandlerClass.live.boards.clear()
        again = self.look(self.people[0], session=first["session"], after=change["seq"])[1]
        self.assertIn("world", again)
        with self.store.write() as db:
            db.execute("INSERT INTO matches (id,room,map,state,created) VALUES (2,1,2,'making',0)")
        waiting = self.look(self.people[4], session=again["session"], after=again["seq"])[1]
        self.assertEqual((waiting["match"], waiting["waiting"]), (2, True))
        with self.store.write() as db:
            db.execute("DELETE FROM matches WHERE id=2")
        self.match(2)
        self.assertEqual(self.look(self.people[0])[1]["match"], 2)
        self.status(2, [[0, 2], [1, 3]], "over")
        done = self.look(self.people[0])[1]
        self.assertEqual((done["state"], [row[0] for row in done["plots"]]), ("over", [0, 20]))


if __name__ == "__main__":
    unittest.main()
