# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Custom rooms over real HTTP: what they accept, who can change them and what the match server receives."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json
import os
from pathlib import Path
import sqlite3
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "server/multiplayer"), str(ROOT / "server/web")]
import custom
from draft import CIVS
import game_setup
import match_service
import records
import rooms
from store import Store
import test_match_site
from tournament import WORLDS, match_spec

DATABASE = Path(os.getenv("CHM_DATABASE", ROOT / "Reference/Civ5DebugDatabase.db"))


class CustomRooms(unittest.TestCase):
    setUp, run_server, refused, ok, player, players, gather = (
        getattr(test_match_site.MatchSite, name) for name in ("setUp", "run_server", "refused", "ok", "player", "players", "gather"))

    def room(self, count=2, size=None):
        people = self.players(count)
        code = self.ok(people[0].post("rooms", size=size or count, kind="custom"))["code"]
        for p in people[1:]:
            self.ok(p.post("room/join", code=code))
        return people, code

    def view(self, player, code):
        return self.ok(player.get("room?code=" + code))

    def lock(self, player, code):
        room = self.view(player, code)
        return player.post("room/lock", code=code, locked=True, size=room["size"], revision=room["revision"])

    def test_starts_like_a_tournament_match(self):
        host = self.player("Host")
        for size in WORLDS:
            code = self.ok(host.post("rooms", size=size, kind="custom"))["code"]
            room = self.view(host, code)
            self.assertEqual((room["settings"], room["mod"]), (custom.SETUP["tournament"][str(size)], "chm"))
            self.assertEqual(room["settings"]["difficulty"], "HANDICAP_DEITY")
            self.assertEqual((room["draft"]["free"], room["draft"]["options"]), (False, 4 if size == 8 else 5))
            self.assertTrue(self.ok(host.get("lobby"))["rooms"][0]["custom"])
            self.ok(host.post("room/leave", code=code))
        plain = self.ok(host.post("rooms", size=2))["code"]
        room = self.view(host, plain)
        self.assertEqual((room["custom"], room["settings"], room["mod"]), (False, custom.SETUP["tournament"]["2"], "chm"))
        self.assertFalse(self.ok(host.get("lobby"))["rooms"][0]["custom"])
        for kind in ("settings", "draft"):
            self.refused(host.post("room/" + kind, code=plain, value={}), 409, "not_custom")
        self.refused(host.post("preset/save", code=plain, kind="draft", name="x"), 409, "not_custom")
        self.refused(host.post("rooms", size=2, kind="ranked"), 400, "bad_request")

    def test_only_listed_settings(self):
        host = self.player("Host")
        code = self.ok(host.post("rooms", size=4, kind="custom"))["code"]
        good = custom.defaults(4)
        send = lambda **change: host.post("room/settings", code=code, value=dict(deepcopy(good), **change))
        wrong = dict(
            map=["highlands", "../../Maps/Highlands", "Assets\\Maps\\Highlands.lua", "HorseMania", "", None, 3, ["Highlands"], {}],
            options=[{}, dict(good["options"], **{"3": 7}), dict(good["options"], **{"3": "5"}), dict(good["options"], **{"3": True}),
                     dict(good["options"], **{"9": 1}), {"1": 2}, None, [2, 2, 5, 1, 1, 3]],
            world=["WORLDSIZE_GIANT", None, 1], speed=["GAMESPEED_FAST", None], difficulty=["HANDICAP_AI_DEFAULT", 7],
            era=["ERA_STONE", 0], cityStates=[-1, 42, 1.5, True, "4"], barbarians=["some", None, []],
            victories=[["VICTORY_TIME", "VICTORY_LUCK"], "VICTORY_TIME", None, [1], ["VICTORY_TIME"] * 6],
            timer=[None, 5, 601, True, "fast", 60.5, "0"],
            rules=[["GAMEOPTION_NO_SCIENCE"], ["GAMEOPTION_DYNAMIC_TURNS"], ["print('x')"], "GAMEOPTION_COMPLETE_KILLS", [["x"]]])
        for name, values in wrong.items():
            for value in values:
                with self.subTest(name=name, value=value):
                    self.refused(send(**{name: value}), 400, "settings")
        for turns in (-5, 10, 1501, None, True, "50", 60.0):
            self.refused(send(turns=turns), 400, "turns")
        self.refused(send(extra=1), 400, "settings")
        self.refused(host.post("room/settings", code=code, value={k: v for k, v in good.items() if k != "era"}), 400, "settings")
        self.refused(host.post("room/settings", code=code, value=[good]), 400, "bad_request")
        self.refused(send(world="WORLDSIZE_DUEL"), 400, "world_small")
        self.refused(send(turns=100, victories=["VICTORY_DOMINATION"]), 400, "turns_time")
        self.refused(send(speed="GAMESPEED_MARATHON"), 400, "timer_marathon")
        self.assertEqual(self.view(host, code)["revision"], 0)
        self.ok(send(map="Ring", options=custom.options("Ring"), world="WORLDSIZE_HUGE", speed="GAMESPEED_MARATHON", timer=0,
                     era="ERA_FUTURE", cityStates=41, barbarians="raging", turns=1500,
                     victories=["VICTORY_CULTURAL", "VICTORY_TIME", "VICTORY_TIME"], rules=sorted(custom.SETUP["rules"])))
        room = self.view(host, code)
        self.assertEqual((room["revision"], room["settings"]["victories"]), (1, ["VICTORY_TIME", "VICTORY_CULTURAL"]))
        # Diplomatic Victory is a vote in the World Congress.
        chosen = dict(custom.defaults(4), victories=["VICTORY_TIME", "VICTORY_DIPLOMATIC"])
        self.assertEqual(custom.settings(chosen, 4)["victories"], ["VICTORY_TIME"])
        chosen["rules"] = []
        self.assertEqual(custom.settings(chosen, 4)["victories"], ["VICTORY_TIME", "VICTORY_DIPLOMATIC"])
        ban = lambda **change: host.post("room/draft", code=code, value=dict(dict(free=False, options=5, bans=[]), **change))
        for change in (dict(options=0), dict(options=11), dict(options=True), dict(bans=["ATLANTIS"]), dict(bans="ROME"),
                       dict(free=1), dict(seed=4)):
            self.refused(ban(**change), 400, "settings")
        many = sorted(CIVS)[4:]
        self.refused(ban(bans=many, options=2), 400, "too_many_bans")
        self.refused(ban(bans=many + sorted(CIVS)[:1], free=True), 400, "too_many_bans")
        self.ok(ban(bans=many, free=True))

    def test_only_the_creator_changes_an_open_room(self):
        (host, guest, stranger), code = self.room(3, size=4)
        value, plan = custom.defaults(4), dict(free=False, options=1, bans=[])
        self.ok(host.post("preset/save", code=code, kind="settings", name="mine"))
        preset = self.ok(host.get("presets"))[0]["id"]
        self.ok(guest.post("preset/save", code=code, kind="settings", name="copy"))
        theirs = self.ok(guest.get("presets"))[0]["id"]
        for path, body in (("settings", dict(value=value)), ("draft", dict(value=plan)), ("mod", dict(mod="chm")), ("preset", dict(id=theirs))):
            self.refused(guest.post("room/" + path, code=code, **body), 403, "not_owner")
        # Presets belong to one account, whatever number is sent.
        self.assertEqual([p["name"] for p in self.ok(guest.get("presets"))], ["copy"])
        self.refused(guest.post("preset/remove", id=preset), 404, "preset_unknown")
        self.refused(guest.post("room/preset", code=code, id=preset), 404, "preset_unknown")
        for wrong in ("civ6", "", None):
            self.assertEqual(host.post("room/mod", code=code, mod=wrong)[0], 400)
        self.assertEqual(self.ok(host.get("setup"))["mods"], ["chm", "bnw"])
        self.ok(host.post("room/mod", code=code, mod="bnw"))
        self.assertEqual(self.view(guest, code)["mod"], "bnw")
        # The server can still leave it out.
        with patch.dict(custom.MODS, bnw=False):
            self.refused(host.post("room/mod", code=code, mod="bnw"), 400, "settings")
        for path in ("room/settings", "room/draft", "room/mod", "room/preset", "preset/save", "preset/remove"):
            stranger.jar, jar = {}, stranger.jar
            self.refused(stranger.post(path, code=code), 401, "signed_out")
            stranger.jar = jar
        self.refused(test_match_site.Browser(self.site).get("presets"), 401, "signed_out")

    def test_changes_need_fresh_agreement(self):
        (host, guest), code = self.room()
        old = self.view(guest, code)
        self.ok(self.lock(host, code))
        self.ok(host.post("room/settings", code=code, value=dict(old["settings"], speed="GAMESPEED_EPIC")))
        self.assertFalse(any(m["locked"] for m in self.view(host, code)["members"]))
        # The guest's page still showed the old speed.
        for body in (dict(revision=old["revision"]), {}):
            self.refused(guest.post("room/lock", code=code, locked=True, size=2, **body), 409, "room_moved_on")
        self.ok(self.lock(host, code))
        same = self.view(host, code)
        self.ok(host.post("room/settings", code=code, value=same["settings"]))
        self.assertEqual(self.view(host, code), same)  # Saving without a change keeps everyone's agreement.
        self.ok(self.lock(guest, code))
        self.assertEqual(self.view(host, code)["state"], "draft")
        for path, body in (("settings", dict(value=same["settings"])), ("draft", dict(value=same["draft"]))):
            self.refused(host.post("room/" + path, code=code, **body), 409, "room_moved_on")

    def test_own_draft_rules(self):
        (host, guest), code = self.room()
        bans = sorted(set(CIVS) - {"ROME", "EGYPT", "INCA", "SPAIN"})
        self.ok(host.post("room/draft", code=code, value=dict(free=False, options=2, bans=bans)))
        for p in (host, guest):
            self.ok(self.lock(p, code))
        members = self.view(host, code)["members"]
        self.assertEqual({c for m in members for c in m["pool"]}, {"ROME", "EGYPT", "INCA", "SPAIN"})
        # Tournament rooms keep the administrator's list.
        self.assertIn("INCA", self.ok(host.get("rules"))["2"]["bans"])

    def test_free_pick(self):
        (host, guest), code = self.room()
        self.ok(host.post("room/draft", code=code, value=dict(free=True, options=5, bans=["INCA"])))
        for p in (host, guest):
            self.ok(self.lock(p, code))
        self.refused(host.post("room/civ", code=code, civ="INCA"), 409, "civ_unknown")
        self.refused(host.post("room/civ", code=code, civ="ATLANTIS"), 409, "civ_unknown")
        self.refused(host.post("room/offer", code=code, player=guest.id), 409, "offer_gone")
        self.ok(host.post("room/civ", code=code, civ="ROME"))
        self.refused(guest.post("room/civ", code=code, civ="ROME"), 409, "civ_taken")
        self.ok(guest.post("room/civ", code=code, civ="SPAIN"))
        self.assertEqual(self.view(host, code)["state"], "ready")

    def test_size_keeps_the_settings_possible(self):
        host = self.player("Host")
        code = self.ok(host.post("rooms", size=2, kind="custom"))["code"]
        self.ok(host.post("room/draft", code=code, value=dict(free=False, options=10, bans=sorted(CIVS)[:20])))
        for size, world, options in ((4, "WORLDSIZE_TINY", 5), (8, "WORLDSIZE_STANDARD", 2), (2, "WORLDSIZE_DUEL", 2)):
            self.ok(host.post("room/size", code=code, size=size))
            room = self.view(host, code)
            self.assertEqual((room["settings"]["world"], room["draft"]["options"]), (world, options))
        self.ok(host.post("room/settings", code=code, value=dict(room["settings"], world="WORLDSIZE_HUGE")))
        self.ok(host.post("room/size", code=code, size=6))
        self.assertEqual(self.view(host, code)["settings"]["world"], "WORLDSIZE_HUGE")

    def test_presets(self):
        host = self.player("Host")
        code = self.ok(host.post("rooms", size=2, kind="custom"))["code"]
        value = dict(custom.defaults(2), map="Oval", options=custom.options("Oval"))
        plan = dict(free=False, options=3, bans=["POLAND", "ROME"])
        self.ok(host.post("room/settings", code=code, value=value))
        self.ok(host.post("room/draft", code=code, value=plan))
        self.ok(host.post("preset/save", code=code, kind="settings", name="  椭圆   1v1 "))
        self.ok(host.post("preset/save", code=code, kind="draft", name="周末"))
        for name in ("", "   ", "x" * 25, "a\u202eb", "a\x00b"):
            self.refused(host.post("preset/save", code=code, kind="draft", name=name), 400, "preset_name")
        self.refused(host.post("preset/save", code=code, kind="mod", name="x"), 409, "not_custom")
        self.ok(host.post("room/leave", code=code))
        # A larger room gets the preset with a large enough world.
        code = self.ok(host.post("rooms", size=6, kind="custom"))["code"]
        rows = {p["name"]: p["id"] for p in self.ok(host.get("presets"))}
        self.assertEqual(rows.keys(), {"椭圆 1v1", "周末"})
        for number in rows.values():
            self.ok(host.post("room/preset", code=code, id=number))
        room = self.view(host, code)
        self.assertEqual(room["settings"], dict(value, world="WORLDSIZE_SMALL"))
        self.assertEqual(room["draft"], dict(plan, bans=["POLAND", "ROME"]))
        self.ok(host.post("preset/save", code=code, kind="draft", name="周末"))
        for i in range(custom.PRESETS - 1):
            self.ok(host.post("preset/save", code=code, kind="draft", name=str(i)))
        self.refused(host.post("preset/save", code=code, kind="draft", name="one more"), 409, "presets_full")
        self.ok(host.post("preset/remove", id=rows["周末"]))
        self.refused(host.post("room/preset", code=code, id=rows["周末"]), 404, "preset_unknown")

    def test_tournament_timer_switch(self):
        """The creator can only switch the timer of a tournament room, and the match still counts."""
        (host, guest), code = self.gather(2)
        self.refused(guest.post("room/timer", code=code, on=False), 403, "not_owner")
        self.refused(host.post("room/timer", code=code, on=0), 400, "bad_request")
        self.ok(self.lock(guest, code))
        self.ok(host.post("room/timer", code=code, on=True))  # It is on already, so nobody has to confirm again.
        old = self.view(guest, code)
        self.assertEqual((old["revision"], old["settings"]["timer"], [m["locked"] for m in old["members"]]), (0, "auto", [False, True]))
        self.ok(host.post("room/timer", code=code, on=False))
        room = self.view(guest, code)
        self.assertEqual((room["settings"], room["draft"]), (dict(old["settings"], timer=0), old["draft"]))
        self.assertFalse(any(m["locked"] for m in room["members"]))
        self.refused(guest.post("room/lock", code=code, locked=True, size=2, revision=old["revision"]), 409, "room_moved_on")
        # Another size has its own map. The timer stays off.
        self.ok(host.post("room/size", code=code, size=6))
        self.assertEqual(self.view(host, code)["settings"], dict(custom.defaults(6), timer=0))
        self.ok(host.post("room/timer", code=code, on=True))
        self.ok(host.post("room/size", code=code, size=2))
        self.assertEqual(self.view(host, code)["settings"], custom.defaults(2))
        self.ok(host.post("room/timer", code=code, on=False))
        self.play_through(host, guest, code)
        self.refused(host.post("room/timer", code=code, on=True), 409, "room_moved_on")
        service, folder = self.serve()
        sent = json.loads((folder / "1/match.json").read_text())
        self.assertEqual((sent["settings"], sent["mod"]), (dict(custom.defaults(2), timer=0), "chm"))
        self.assertEqual((sent["rules"]["timer"], sent["rules"]["tools"]), (0, True))
        self.finish(dict(reason="concede", turn=30, sides=[[0], [1]], winner=0))
        self.assertEqual(len(records.table(self.store)["rows"]), 2)

    def test_administrator_changes_any_room(self):
        (host, guest), code = self.gather(2)
        custom.set_house(self.store, 2, dict(custom.defaults(2), timer=0, speed="GAMESPEED_MARATHON"))
        with self.assertRaises(custom.Refuse):
            custom.set_house(self.store, 8, custom.defaults(2))
        self.assertEqual(self.view(host, code)["settings"], custom.defaults(2))  # Only new rooms follow the defaults.
        later = self.player("Later")
        other = self.ok(later.post("rooms", size=2))["code"]
        self.assertEqual(self.view(later, other)["settings"]["speed"], "GAMESPEED_MARATHON")
        self.ok(later.post("room/timer", code=other, on=True))
        self.assertEqual(self.view(later, other)["settings"]["timer"], 120)

        for p in (host, guest):
            self.ok(self.lock(p, code))
        value = dict(custom.defaults(2), map="Oval", options=custom.options("Oval"))
        for kind, wanted in (("settings", dict(value, map="X")), ("draft", {}), ("mod", "civ6"), ("timer", 5), ("size", 3), ("owner", 1)):
            with self.assertRaises(custom.Refuse):
                rooms.change(self.store, code, kind, wanted)
        self.assertEqual(self.view(host, code)["state"], "draft")
        rooms.change(self.store, code, "settings", value)
        room = self.view(host, code)
        self.assertEqual((room["state"], room["settings"], room["custom"]), ("open", value, False))
        self.play_through(host, guest, code)
        service, folder = self.serve()
        # The map in play keeps its settings. Its timer changes at once, and the next map has everything.
        after = dict(value, map="Lakes", options=custom.options("Lakes"))
        rooms.change(self.store, code, "settings", after)
        rooms.change(self.store, code, "timer", 60)
        self.assertEqual(self.view(host, code)["settings"], dict(value, timer=60))
        for kind, wanted in (("draft", dict(free=True, options=5, bans=[])), ("mod", "chm"), ("size", 4)):
            with self.assertRaises(custom.Refuse):
                rooms.change(self.store, code, kind, wanted)
        self.finish(dict(reason="remake", turn=3, sides=None, winner=None), state="playing")
        service.worker = None
        service.step()
        service.worker.process.wait()
        self.assertEqual(json.loads((folder / "2/match.json").read_text())["settings"], dict(after, timer=60))
        self.assertEqual(self.view(host, code)["settings"], dict(after, timer=60))

    def test_database_from_an_earlier_release(self):
        """Its rooms and matches get the original settings, and its accounts and results stay."""
        (host, guest), code = self.gather(2)
        a, b = self.players(2, "旧")
        saved = self.ok(a.post("rooms", size=2))["code"]
        self.ok(b.post("room/join", code=saved))
        self.play_through(a, b, saved)
        self.serve()
        with self.store.write() as db:
            db.execute("UPDATE rooms SET state='aside' WHERE code=?", (saved,))
            for sql in ("ALTER TABLE rooms DROP COLUMN terms", "ALTER TABLE matches DROP COLUMN terms", "DROP TABLE house_settings"):
                db.execute(sql)
        with ThreadPoolExecutor(6) as pool:  # The three services start together.
            list(pool.map(lambda _: Store(self.database), range(6)))
        for player, value in ((host, code), (a, saved)):
            self.assertEqual(self.view(player, value)["settings"], custom.defaults(2))
        self.ok(host.post("room/timer", code=code, on=False))
        self.assertEqual(self.view(host, code)["settings"]["timer"], 0)
        self.ok(a.post("room/resume", code=saved))
        service, folder = self.serve("again")
        self.assertEqual(json.loads((folder / "1/match.json").read_text())["settings"], custom.defaults(2))

    def play_through(self, host, guest, code):
        for p in (host, guest):
            self.ok(self.lock(p, code))
        for p, member in zip((host, guest), self.view(host, code)["members"]):
            self.ok(p.post("room/civ", code=code, civ=member["pool"][0]))

    def serve(self, name="matches"):
        """The match service with a game that ends at once."""
        folder = Path(self.folder.name) / name
        service = match_service.Service(self.store, folder, [sys.executable, "-c", "import sys"], "127.0.0.1", 1)
        service.step()
        service.worker.process.wait()
        return service, folder

    def finish(self, result, state="over"):
        with self.store.write() as db:
            db.execute("UPDATE matches SET state='over', ended=1, result=?", (json.dumps(result),))
            db.execute("UPDATE rooms SET state=? WHERE state='playing'", (state,))

    def test_match_server_gets_the_settings_and_scores_stay(self):
        (host, guest), code = self.room()
        value = dict(custom.defaults(2), map="Lakes", options=custom.options("Lakes"), timer=90, difficulty="HANDICAP_KING")
        self.ok(host.post("room/settings", code=code, value=value))
        self.play_through(host, guest, code)
        _, folder = self.serve()
        sent = json.loads((folder / "1/match.json").read_text())
        self.assertEqual(sorted(sent["rules"].pop("names")), ["玩家0", "玩家1"])
        self.assertEqual((sent["settings"], sent["mod"], sent["rules"]), (value, "chm", dict(timer=90, remakeBefore=15, tools=False)))
        self.finish(dict(reason="concede", turn=30, sides=[[0], [1]], winner=0))
        self.assertEqual(records.table(self.store)["rows"], [])
        with self.store.write() as db:
            db.execute("UPDATE rooms SET terms=custom, custom=NULL")  # The same result in a tournament room does count.
        self.assertEqual(len(records.table(self.store)["rows"]), 2)


@unittest.skipUnless(DATABASE.exists(), "Needs the game's database")
class GameSetup(unittest.TestCase):
    """The lists and the new-game file against the game's own database."""

    def setUp(self):
        self.db = sqlite3.connect(f"file:{DATABASE}?mode=ro", uri=True)
        self.addCleanup(self.db.close)

    def test_every_listed_choice_exists(self):
        known = game_setup.maps(self.db)
        for size in WORLDS:
            custom.settings(custom.defaults(size), size)
        for name, row in custom.SETUP["maps"].items():
            for option, choice in row["options"].items():
                for value in choice["values"]:
                    value = dict(custom.defaults(2), map=name, options=dict(custom.options(name), **{option: int(value)}))
                    _, made = game_setup.request(DATABASE, ["CIVILIZATION_ROME", "CIVILIZATION_EGYPT"], custom.settings(value, 2))
                    self.assertEqual(made["map"]["file"], known[name])
                    self.assertEqual({k: v["value"] for k, v in made["map"]["options"].items()}, value["options"])

    def test_tournament_settings_are_the_same_either_way(self):
        civs = [f"CIVILIZATION_{civ}" for civ in sorted(CIVS)]
        for size in WORLDS:
            spec, plain = game_setup.request(DATABASE, civs[:size])
            self.assertEqual(spec, match_spec(civs[:size]))
            _, made = game_setup.request(DATABASE, civs[:size], custom.defaults(size))
            self.assertEqual(dict(made, seeds=0), dict(plain, seeds=0))
            self.assertEqual([s["status"] for s in made["slots"]], ["taken"] * size + ["closed"] * (22 - size))
            self.assertNotEqual(made["seeds"], plain["seeds"])

    def test_unknown_names_stop_the_match(self):
        civs = ["CIVILIZATION_ROME", "CIVILIZATION_EGYPT"]
        for change in (dict(map="../Highlands"), dict(world="X"), dict(speed="X"), dict(options={"9": 1}), dict(options={"1": 99}),
                       dict(victories=["X"]), dict(rules=["X"]), dict(barbarians="X")):
            with self.assertRaises((KeyError, ValueError)):
                game_setup.request(DATABASE, civs, dict(custom.defaults(2), **change))
        with self.assertRaises(ValueError):
            game_setup.request(DATABASE, ["CIVILIZATION_ROME", "CIVILIZATION_BARBARIAN"], custom.defaults(2))


if __name__ == "__main__":
    unittest.main()
