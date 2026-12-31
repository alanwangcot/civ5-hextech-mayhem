# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Accounts, rooms and drafts over real HTTP, with a private temporary database."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timedelta, timezone
from http.client import HTTPConnection
from http.cookies import SimpleCookie
import json
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
from threading import Thread
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server/web"))
import accounts
import draft
import panel_server
import records
import rooms
import site_server
from store import Store

SITE_POSTS = ("password", "name", "username", "rooms", "room/join", "room/leave", "room/remove", "room/size", "room/lock",
              "room/civ", "room/offer", "room/accept", "room/withdraw", "room/open", "room/resume", "room/shelve")
PANEL_POSTS = ("invites", "invites/revoke", "players/reset", "players/update", "players/names", "rooms/close", "rooms/aside", "rooms/remove", "rules", "house",
               "rooms/change", "rooms/timer", "rooms/control", "rooms/augment",
               "scores/try", "scores/add", "scores/check", "scores/import", "scores/link", "scores/reset", "scores/count", "scores/stats", "scores/change", "scores/undo")


class Browser:
    def __init__(self, port):
        self.port, self.jar = port, {}

    def call(self, method, path, body=None, **headers):
        host = f"127.0.0.1:{self.port}"
        send = {"Host": host, "Cookie": "; ".join(f"{k}={v}" for k, v in self.jar.items())}
        if body is not None:
            send.update({"Origin": "http://" + host, "Content-Type": "application/json"})
        send.update({k.replace("_", "-"): v for k, v in headers.items()})
        link = HTTPConnection("127.0.0.1", self.port, timeout=15)
        try:
            data = body if isinstance(body, (bytes, type(None))) else json.dumps(body).encode()
            link.request(method, path, data, {k: v for k, v in send.items() if v is not None})
            answer = link.getresponse()
            raw = answer.read()
            for value in answer.headers.get_all("Set-Cookie") or ():
                for name, morsel in SimpleCookie(value).items():
                    assert morsel["httponly"] and morsel["samesite"]
                    self.jar[name] = morsel.value
            self.headers = answer.headers
            return answer.status, json.loads(raw) if "json" in answer.headers["Content-Type"] else raw
        finally:
            link.close()

    def get(self, path):
        return self.call("GET", "/api/" + path)

    def post(self, path, **body):
        return self.call("POST", "/api/" + path, body)


class MatchSite(unittest.TestCase):
    def setUp(self):
        self.folder = TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        root = Path(self.folder.name)
        self.database, self.private = root / "site.sqlite3", root / "panel"
        self.private.mkdir()
        self.site = self.run_server(site_server.build(self.database, 0))
        self.panel = self.run_server(panel_server.build(self.database, self.private, 0))
        self.store = Store(self.database)

    def run_server(self, server):
        Thread(target=server.serve_forever, kwargs=dict(poll_interval=.02), daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server.server_port

    def refused(self, result, status, error):
        self.assertEqual((result[0], result[1].get("error")), (status, error))

    def ok(self, result):
        self.assertEqual(result[0], 200, result)
        return result[1]

    def player(self, name, password="harbour-Lantern"):
        browser = Browser(self.site)
        invite, = accounts.create_invites(self.store, 1, "")
        self.ok(browser.post("register", invite=invite, name=name, password=password))
        browser.id = self.ok(browser.get("me"))["id"]
        return browser

    def players(self, count, name="玩家"):
        # Hashing is deliberately slow. Register in parallel, then list in order.
        with ThreadPoolExecutor(4) as pool:
            return list(pool.map(self.player, [f"{name}{i}" for i in range(count)]))

    def gather(self, count):
        people = self.players(count)
        code = self.ok(people[0].post("rooms", size=count))["code"]
        for p in people[1:]:
            self.ok(p.post("room/join", code=code.lower()))
        return people, code

    def admin(self):
        browser = Browser(self.panel)
        link = panel_server.ticket(self.private, self.panel)
        self.ok(browser.post("enter", ticket=link.split("#")[1]))
        return browser

    def test_eight_players_draft_together(self):
        people, code = self.gather(8)
        for p in people:
            self.ok(p.post("room/lock", code=code, locked=True, size=8, revision=0))
        views = [self.ok(p.get("room?code=" + code)) for p in people]
        room = views[0]
        self.assertTrue(all(v == room for v in views))
        self.assertEqual((room["state"], len(room["members"])), ("draft", 8))
        dealt = [civ for m in room["members"] for civ in m["pool"]]
        self.assertEqual((len(dealt), len(set(dealt))), (32, 32))
        self.assertFalse(set(dealt) & set(room["draft"]["bans"]))
        # The recorded seed reproduces the whole deal.
        self.assertEqual([m["pool"] for m in room["members"]],
                         draft.deal(room["seed"], 8, 4, room["draft"]["bans"]))

        # Two players swap complete pools after both agree.
        a, b = people[2], people[5]
        before = {m["id"]: m["pool"] for m in room["members"]}
        self.refused(b.post("room/accept", code=code, player=a.id), 409, "offer_gone")
        self.ok(a.post("room/offer", code=code, player=b.id))
        self.ok(people[3].post("room/offer", code=code, player=b.id))
        self.ok(b.post("room/accept", code=code, player=a.id))
        room = self.ok(a.get("room?code=" + code))
        after = {m["id"]: m["pool"] for m in room["members"]}
        self.assertEqual((after[a.id], after[b.id]), (before[b.id], before[a.id]))
        self.assertEqual(room["trades"], [])
        self.refused(b.post("room/accept", code=code, player=people[3].id), 409, "offer_gone")

        self.refused(a.post("room/civ", code=code, civ=before[a.id][0]), 409, "civ_unknown")
        for p in people:
            self.ok(p.post("room/civ", code=code, civ=after[p.id][1]))
        room = self.ok(a.get("room?code=" + code))
        self.assertEqual(room["state"], "ready")
        self.assertEqual({m["id"]: m["civ"] for m in room["members"]}, {k: v[1] for k, v in after.items()})
        self.refused(a.post("room/civ", code=code, civ=after[a.id][0]), 409, "room_moved_on")

    def test_draft_rules(self):
        with self.store.read() as db:
            by_size = {size: draft.rules(db, size) for size in draft.SIZES}
        large = {"INCA", "SPAIN", "SHOSHONE", "HUNS", "BABYLON", "ARABIA", "MONGOL", "POLAND"}
        small = large | {"CARTHAGE", "KOREA", "AZTEC"}
        for size, options, bans in ((2, 5, small), (4, 5, small), (6, 5, large), (8, 4, large)):
            self.assertEqual((by_size[size]["options"], set(by_size[size]["bans"])), (options, bans))
            pools = draft.deal("seed", size, options, by_size[size]["bans"])
            self.assertEqual((len(pools), {len(p) for p in pools}), (size, {options}))
        self.assertEqual(len(draft.CIVS), 43)
        self.assertNotIn("VENICE", small)
        seen = Counter(civ for i in range(400) for pool in draft.deal(str(i), 8, 4, by_size[8]["bans"]) for civ in pool)
        self.assertEqual(len(seen), 35)
        self.assertTrue(all(330 < n < 398 for n in seen.values()), seen)

    def test_room_changes_need_fresh_agreement(self):
        a, b, c = self.players(3)
        code = self.ok(a.post("rooms", size=4))["code"]
        for p in (b, c):
            self.ok(p.post("room/join", code=code))
        self.refused(a.post("room/size", code=code, size=2), 409, "too_many_players")
        self.refused(b.post("room/size", code=code, size=6), 403, "not_owner")
        self.refused(a.post("rooms", size=2), 409, "in_room")
        for p in (a, b, c):
            self.ok(p.post("room/lock", code=code, locked=True, size=4, revision=0))
        self.assertEqual(self.ok(a.get("room?code=" + code))["state"], "open")  # Still one short.
        self.ok(c.post("room/leave", code=code))
        self.ok(a.post("room/size", code=code, size=2))
        # B's screen still showed 2v2. The new 1v1 needs both to agree again.
        self.refused(b.post("room/lock", code=code, locked=True, size=4), 409, "room_moved_on")
        self.assertFalse(any(m["locked"] for m in self.ok(a.get("room?code=" + code))["members"]))
        for p in (a, b):
            self.ok(p.post("room/lock", code=code, locked=True, size=2, revision=1))
        first = self.ok(a.get("room?code=" + code))
        self.assertEqual(first["state"], "draft")
        self.refused(c.post("room/join", code=code), 409, "room_moved_on")
        self.refused(b.post("room/remove", code=code, player=a.id), 403, "not_owner")
        self.ok(a.post("room/remove", code=code, player=b.id))
        room = self.ok(a.get("room?code=" + code))
        self.assertEqual((room["state"], room["seed"], room["members"][0]["pool"]), ("open", None, None))
        self.ok(b.post("room/join", code=code))
        self.ok(a.post("room/leave", code=code))
        self.assertEqual(self.ok(b.get("room?code=" + code))["owner"], b.id)
        self.ok(b.post("room/leave", code=code))
        self.refused(b.get("room?code=" + code), 404, "room_unknown")

    def test_simultaneous_requests(self):
        people = self.players(4)
        code = self.ok(people[0].post("rooms", size=2))["code"]
        with ThreadPoolExecutor(3) as pool:
            joined = list(pool.map(lambda p: p.post("room/join", code=code)[0], people[1:]))
        self.assertEqual(sorted(joined), [200, 409, 409])
        invite, = accounts.create_invites(self.store, 1, "")
        with ThreadPoolExecutor(4) as pool:
            made = list(pool.map(lambda i: Browser(self.site).post(
                "register", invite=invite, name=f"racer{i}", password="harbour-Lantern")[0], range(4)))
        self.assertEqual(sorted(made), [200, 400, 400, 400])

    def test_players_only_change_their_own_seat(self):
        people, code = self.gather(2)
        a, b = people
        outsider = self.player("Outsider")
        for path, body in (("room/lock", dict(locked=True, size=2)), ("room/leave", {}),
                           ("room/remove", dict(player=b.id))):
            self.assertEqual(outsider.post(path, code=code, **body)[0], 403, path)
        for p in people:
            self.ok(p.post("room/lock", code=code, locked=True, size=2, revision=0))
        room = self.ok(outsider.get("room?code=" + code))
        pools = {m["id"]: m["pool"] for m in room["members"]}
        self.refused(outsider.post("room/civ", code=code, civ=pools[a.id][0]), 403, "not_member")
        self.refused(a.post("room/civ", code=code, civ=pools[b.id][0]), 409, "civ_unknown")
        self.refused(outsider.post("room/withdraw", code=code, giver=a.id, taker=b.id), 403, "not_member")
        self.refused(a.post("room/accept", code=code, player=a.id), 400, "not_member")
        # Extra fields never act for someone else.
        self.ok(a.post("room/civ", code=code, civ=pools[a.id][0], user=b.id, player=b.id))
        room = self.ok(a.get("room?code=" + code))
        self.assertEqual({m["id"]: m["civ"] for m in room["members"]}, {a.id: pools[a.id][0], b.id: None})

    def test_no_player_reaches_administration(self):
        player = self.player("Ordinary")
        for path in PANEL_POSTS + ("enter", "state", "augments"):
            self.refused(player.post(path, code="", player=1, disabled=False, host=True), 404, "not_found")
        for path in ("state", "../panel/state", "admin", "invites"):
            self.assertEqual(player.get(path)[0], 404)
        for path in ("/panel.js", "/../panel/index.html", "/%2e%2e/store.py", "/store.py", "/site.sqlite3"):
            self.assertEqual(player.call("GET", path)[0], 404)
        # A player's session means nothing to the panel, even from the server itself.
        thief = Browser(self.panel)
        thief.jar = dict(player.jar, chm_panel=player.jar["chm"])
        for path in ("state", "augments?code=ABC234"):
            self.refused(thief.get(path), 401, "signed_out")
        for path in PANEL_POSTS:
            self.refused(thief.post(path), 401, "signed_out")
        self.refused(thief.post("enter", ticket="guess"), 401, "signed_out")
        with sqlite3.connect(self.database) as db:
            columns = {row[1] for row in db.execute("PRAGMA table_info(users)")}
        self.assertEqual(columns, {"id", "name", "key", "salt", "hash", "created", "disabled", "host"})

    def test_panel_ticket_works_once(self):
        link = panel_server.ticket(self.private, self.panel)
        ticket = link.split("#")[1]
        self.assertEqual((self.private / "ticket").stat().st_mode & 0o777, 0o600)
        self.assertNotIn(ticket, (self.private / "ticket").read_text())
        browser = Browser(self.panel)
        self.assertEqual(browser.call("POST", "/api/enter", dict(ticket=ticket), Host="evil.example",
                                      Origin="http://evil.example")[0], 403)
        self.assertEqual(browser.call("POST", "/api/enter", dict(ticket=ticket), Origin="http://evil.example")[0], 403)
        self.ok(browser.post("enter", ticket=ticket))
        self.ok(browser.get("state"))
        self.refused(Browser(self.panel).post("enter", ticket=ticket), 401, "signed_out")

    def test_panel_actions(self):
        admin, (a, b) = self.admin(), self.players(2)
        codes = self.ok(admin.post("invites", count=3, note="周六"))["codes"]
        self.ok(admin.post("invites/revoke", code=codes[0]))
        self.refused(Browser(self.site).post("register", invite=codes[0], name="late", password="harbour-Lantern"),
                     400, "invite_unknown")
        code = self.ok(a.post("rooms", size=2))["code"]
        self.ok(b.post("room/join", code=code))
        self.ok(admin.post("rooms/remove", code=code, player=b.id))
        self.assertEqual(len(self.ok(a.get("room?code=" + code))["members"]), 1)
        # Only the panel makes a code for watching, and only for a running match.
        self.refused(admin.post("rooms/watch", code=code), 409, "room_moved_on")
        with self.store.write() as db:
            db.execute("UPDATE rooms SET state='playing' WHERE code=?", (code,))
        watching = self.ok(admin.post("rooms/watch", code=code))["code"]
        for path in ("rooms/watch", "room/watch", "watch"):
            self.refused(a.post(path, code=code), 404, "not_found")
        self.refused(Browser(self.panel).post("rooms/watch", code=code), 401, "signed_out")
        self.assertNotIn(watching, json.dumps(self.ok(a.get("room?code=" + code))))
        self.assertEqual(self.ok(Browser(self.site).post("launch", code=watching)).keys(), {"token"})
        self.refused(Browser(self.site).post("launch", code=watching), 403, "code_wrong")
        with self.store.write() as db:
            db.execute("UPDATE rooms SET state='open' WHERE code=?", (code,))
        self.ok(admin.post("rooms/close", code=code))
        self.refused(a.get("room?code=" + code), 404, "room_unknown")
        self.refused(admin.post("rules", size=8, options=5, bans=["INCA"] + sorted(draft.CIVS)[:5]), 400, "too_many_bans")
        self.ok(admin.post("rules", size=2, options=3, bans=["VENICE"]))
        self.assertEqual(self.ok(a.get("rules"))["2"], dict(options=3, bans=["VENICE"]))

        reset = self.ok(admin.post("players/reset", player=a.id))["code"]
        stranger = Browser(self.site)
        self.refused(stranger.post("reset", name="玩家1", code=reset, password="another-Lantern"), 403, "reset_wrong")
        self.ok(stranger.post("reset", name="玩家0", code=reset.lower(), password="another-Lantern"))
        self.refused(a.get("me"), 401, "signed_out")  # Every older session ended.
        self.refused(stranger.post("reset", name="玩家0", code=reset, password="third-Lantern"), 403, "reset_wrong")
        self.ok(admin.post("players/update", player=b.id, disabled=True, host=False))
        self.refused(b.get("me"), 401, "signed_out")
        self.refused(b.post("login", name="玩家1", password="harbour-Lantern"), 403, "disabled")
        state = self.ok(admin.get("state"))
        self.assertNotIn("hash", json.dumps(state))

    def test_passwords_and_names(self):
        invite, = accounts.create_invites(self.store, 1, "")
        browser = Browser(self.site)
        for name, password, error in (("a", "harbour-Lantern", "name_format"), ("<b>x</b>", "harbour-Lantern", "name_format"),
                                      ("甲" * 17, "harbour-Lantern", "name_format"), ("Alice", "short", "password_length"),
                                      ("Alice", "Password123", "password_common"), ("Alice", "19980716", "password_common"),
                                      ("Alice", "aaaabbbb", "password_common"), ("Alice", "xxalice2026", "password_name")):
            self.refused(browser.post("register", invite=invite, name=name, password=password), 400, error)
        self.ok(browser.post("register", invite=invite, name="Ａlice", password="harbour-Lantern"))
        self.assertEqual(self.ok(browser.get("me"))["name"], "Alice")
        other, = accounts.create_invites(self.store, 1, "")
        self.refused(browser.post("register", invite=other, name="ALICE", password="harbour-Lantern"), 400, "name_taken")
        with sqlite3.connect(self.database) as db:
            everything = "\n".join(db.iterdump())
        self.assertNotIn("Lantern", everything)
        self.assertNotIn(browser.jar["chm"], everything)

    def test_changed_names(self):
        a, b = self.player("Alice"), self.player("Bob")
        me = lambda player: {k: v for k, v in self.ok(player.get("me")).items() if k in ("name", "username")}
        self.assertEqual(me(a), dict(name="Alice", username="alice"))
        code = self.ok(a.post("rooms", size=2))["code"]
        self.ok(b.post("room/join", code=code))

        # The displayed name needs no password and shows everywhere at once. The username stays.
        for name, error in (("x", "name_format"), ("[ICON_GOLD]", "name_format"), ("BOB", "name_taken"), ("bob", "name_taken")):
            self.refused(a.post("name", name=name), 400, error)
        self.ok(a.post("name", name="海克斯队长"))
        self.assertEqual(me(a), dict(name="海克斯队长", username="alice"))
        room = self.ok(b.get("room?code=" + code))
        self.assertEqual([m["name"] for m in room["members"]], ["海克斯队长", "Bob"])
        self.assertNotIn("alice", json.dumps([room, self.ok(b.get("lobby")), self.ok(b.get("scores"))]).lower())
        self.ok(a.post("name", name="ALICE"))  # Her own username is free for herself
        self.ok(a.post("name", name="海克斯队长"))

        # The username needs the password. Every open page stays signed in.
        self.refused(a.post("username", username="captain", password="wrong-Lantern"), 403, "password_wrong")
        self.refused(a.post("username", username="captain", password="x" * 200), 403, "password_wrong")
        self.refused(a.post("username", username="Bob", password="harbour-Lantern"), 400, "name_taken")
        self.refused(a.post("username", username="lantern", password="harbour-Lantern"), 400, "password_name")
        self.ok(a.post("username", username="Captain", password="harbour-Lantern"))
        self.assertEqual(me(a), dict(name="海克斯队长", username="captain"))
        again = Browser(self.site)
        self.refused(again.post("login", name="alice", password="harbour-Lantern"), 403, "login_wrong")
        self.refused(again.post("login", name="海克斯队长", password="harbour-Lantern"), 403, "login_wrong")
        self.ok(again.post("login", name="CAPTAIN", password="harbour-Lantern"))

        # Nobody can register or take either of her names. Her old one is free again.
        invite, = accounts.create_invites(self.store, 1, "")
        for name in ("captain", "海克斯队长"):
            self.refused(again.post("register", invite=invite, name=name, password="harbour-Lantern"), 400, "name_taken")
            self.refused(b.post("name", name=name), 400, "name_taken")
            self.refused(b.post("username", username=name, password="harbour-Lantern"), 400, "name_taken")
        self.ok(Browser(self.site).post("register", invite=invite, name="Alice", password="harbour-Lantern"))

        # A running match keeps its names, except for the administrator.
        with self.store.write() as db:
            db.execute("UPDATE rooms SET state='playing' WHERE code=?", (code,))
        self.refused(a.post("name", name="Hidden"), 409, "name_in_match")
        self.ok(a.post("username", username="captain2", password="harbour-Lantern"))
        admin = self.admin()
        self.assertIn(("海克斯队长", "captain2"), [(p["name"], p["username"]) for p in self.ok(admin.get("state"))["players"]])
        for name, username, status, error in (("Bob", "captain", 400, "name_taken"), ("Carol", "BOB", 400, "name_taken"),
                                              ("", "captain", 400, "name_format"), ("Carol", "c", 400, "name_format")):
            self.refused(admin.post("players/names", player=a.id, name=name, username=username), status, error)
        self.refused(admin.post("players/names", player=999, name="Carol", username="carol"), 404, "user_unknown")
        self.assertEqual(me(a), dict(name="海克斯队长", username="captain2"))
        self.ok(admin.post("players/names", player=a.id, name="Carol", username="Carol"))
        self.assertEqual(me(a), dict(name="Carol", username="carol"))
        self.ok(again.post("login", name="carol", password="harbour-Lantern"))
        # A reset code goes with the new username.
        value = self.ok(admin.post("players/reset", player=a.id))["code"]
        self.refused(again.post("reset", name="captain2", code=value, password="another-Lantern"), 403, "reset_wrong")
        self.ok(again.post("reset", name="Carol", code=value, password="another-Lantern"))

    def test_guessing_slows_without_a_lockout(self):
        owner, attacker = self.player("Target"), Browser(self.site)
        results = [attacker.post("login", name="target", password=f"guess-number-{i}") for i in range(7)]
        self.assertEqual([r[0] for r in results], [403] * 6 + [429])
        self.assertLessEqual(results[-1][1]["seconds"], 61)
        # The owner's own browser is unaffected by a stranger's guesses.
        self.ok(owner.post("logout"))
        self.ok(owner.post("login", name="Target", password="harbour-Lantern"))
        attacker.jar["chm_device"] = "é"
        self.refused(attacker.post("login", name="target", password="harbour-Lantern"), 429, "slow_down")
        # A changed password forgets other devices but keeps this one.
        elsewhere = Browser(self.site)
        elsewhere.jar = dict(owner.jar)
        self.ok(owner.post("password", old="harbour-Lantern", password="another-Lantern"))
        self.refused(elsewhere.get("me"), 401, "signed_out")
        self.refused(elsewhere.post("login", name="Target", password="another-Lantern"), 429, "slow_down")
        self.ok(owner.post("login", name="Target", password="another-Lantern"))

    def test_other_sites_and_bad_requests(self):
        player = self.player("Careful")
        body = dict(size=2)
        for headers in (dict(Origin="http://evil.example"), dict(Origin=None), dict(Origin="null"),
                        dict(Content_Type="text/plain")):
            self.assertEqual(player.call("POST", "/api/rooms", body, **headers)[0], 403)
        for raw, status in ((b"[1]", 400), (b"{", 400), (b"[" * 5000, 400), (b"{}" + b" " * 9000, 413)):
            self.assertEqual(player.call("POST", "/api/rooms", raw)[0], status)
        for value in (True, "2", 3, 2.0, None, -2):
            self.assertEqual(player.post("rooms", size=value)[0], 400)
        signed_out = Browser(self.site)
        for path in SITE_POSTS:
            self.refused(signed_out.post(path), 401, "signed_out")
        for path in ("me", "lobby", "rules", "room?code=AAAAAA", "scores", "player?id=u1", "match?id=m1", "stats"):
            self.refused(signed_out.get(path), 401, "signed_out")
        self.assertEqual(player.call("GET", "/")[0], 200)
        self.assertIn("default-src 'none'", player.headers["Content-Security-Policy"])
        self.assertEqual(self.ok(player.get("lobby"))["rooms"], [])

    def finished(self, users, sides, winner, ended, reason="concede", numbers=None, custom=None):
        """A result as the match service saves it. Seats are numbered in the order of users."""
        with self.store.write() as db:
            room = db.execute("INSERT INTO rooms (code,owner,size,state,created,custom) VALUES (?,?,?,'over',0,?)",
                              (f"R{ended:.0f}", users[0], len(users), custom)).lastrowid
            match = db.execute("INSERT INTO matches (room,map,state,created,ended,result) VALUES (?,1,'over',0,?,?)",
                               (room, ended, json.dumps(dict(reason=reason, turn=40, sides=sides, winner=winner)))).lastrowid
            db.executemany("INSERT INTO seats (match,seat,user,civ) VALUES (?,?,?,?)",
                           [(match, i, user, civ) for i, (user, civ) in enumerate(zip(users, ("ROME", "CHINA", "INCA", "HUNS")))])
            if numbers:
                db.execute("INSERT INTO match_stats VALUES (?,?)", (match, json.dumps(numbers)))
        return match

    @staticmethod
    def numbers(*seats):
        """A summary as stats.py makes it, from (destroyed, losses, augments) of each seat."""
        empty = dict.fromkeys(records.ADDED, 0)
        return dict(turn=39, whole=True, seats={str(i): dict(empty, destroyed=d, losses=l, cities=2, against={}, augments=cards)
                                               for i, (d, l, cards) in enumerate(seats)})

    def test_match_numbers_and_totals(self):
        admin, people = self.admin(), self.players(4)
        a, b, c, d = (p.id for p in people)
        read = lambda path: self.ok(people[3].get(path))
        clock = 1798459200
        first = self.finished([a, b], [[1], [0]], 0, clock, numbers=self.numbers((100, 300, [1, 5]), (300, 100, [1])))
        plain = self.finished([b, a], [[1], [0]], 0, clock + 60)
        team = self.finished([c, a, d, b], [[1, 2], [0, 3]], 1, clock + 120,
                             numbers=self.numbers((50, 0, None), (200, 60, [5, 9999]), (0, 0, []), (10, 210, [1])))
        # A remake keeps nothing, even if numbers were saved for it.
        remake = self.finished([a, b], None, None, clock + 180, "remake", numbers=self.numbers((9000, 1, [2]), (1, 9000, [2])))

        page = read(f"match?id=m{first}")
        self.assertEqual((page["reason"], page["turn"], page["numbers"]["turn"], page["numbers"]["whole"]), ("concede", 40, 39, True))
        self.assertEqual({p["name"]: page["numbers"]["players"][p["id"]]["destroyed"] for side in page["sides"] for p in side},
                         {"玩家0": 100, "玩家1": 300})
        self.assertEqual(page["cards"], {k: records.CARDS[k] for k in ("1", "5")})
        self.assertIsNone(read(f"match?id=m{plain}")["numbers"])
        for missing in (f"m{remake}", "m999", "o-x", "", "m1 OR 1=1"):
            self.refused(people[0].get("match?id=" + missing.replace(" ", "%20")), 404, "match_unknown")

        # The sums are divided, not the ratios averaged: 300 / 360, and one match has no numbers.
        row = read(f"player?id=u{a}")
        self.assertEqual({k: row["total"][k] for k in ("played", "wins", "measured", "destroyed", "losses")},
                         dict(played=3, wins=1, measured=2, destroyed=300, losses=360))
        self.assertEqual({r["civ"]: (r["played"], r["wins"], r["destroyed"], r["losses"]) for r in row["civs"]},
                         {"ROME": (1, 0, 100, 300), "CHINA": (2, 1, 200, 60)})
        self.assertEqual([(r["size"], r["played"], r["measured"]) for r in row["sizes"]], [(2, 2, 1), (4, 1, 1)])
        self.assertEqual([(r["card"], r["played"], r["wins"]) for r in row["augments"]], [("5", 2, 0), ("1", 1, 0), ("9999", 1, 0)])
        self.assertNotIn("9999", row["cards"])
        self.assertEqual([m["mine"] for m in row["matches"]], [dict(destroyed=200, losses=60), None, dict(destroyed=100, losses=300)])

        data = read("stats")
        self.assertEqual((data["matches"], data["measured"]), (3, 2))
        self.assertEqual({r["name"]: (r["destroyed"], r["losses"]) for r in data["players"]},
                         {"玩家0": (300, 360), "玩家1": (310, 310), "玩家2": (50, 0), "玩家3": (0, 0)})
        self.assertEqual(data["sizes"], [dict(size=2, played=2, timed=2, turns=80), dict(size=4, played=1, timed=1, turns=40)])
        self.assertEqual([(r["card"], r["played"], r["wins"]) for r in data["augments"]], [("1", 3, 2), ("5", 2, 0), ("9999", 1, 0)])

        scores = read("scores")["rows"]
        self.ok(admin.post("scores/count", match=first, counts=False))
        self.refused(people[0].get(f"match?id=m{first}"), 404, "match_unknown")
        self.assertEqual(read(f"player?id=u{a}")["total"]["losses"], 60)
        self.assertEqual(read("stats")["measured"], 1)
        self.ok(admin.post("scores/count", match=first, counts=True))
        self.assertEqual((read("stats"), read("scores")["rows"]), (data, scores))

        # An old match has a result and nothing else.
        self.ok(admin.post("scores/import", data=dict(
            players=[dict(id=i, name=n, host=False, removed=False) for i, n in (("one", "旧甲"), ("two", "旧乙"))],
            matches=[dict(id="x", time="2026-12-28T19:00", winner="left", left=["one"], right=["two"])], resets=[])))
        page = read("match?id=o-x")
        self.assertEqual((page["reason"], page["turn"], page["numbers"], page["cards"]), (None, None, None, {}))
        self.assertEqual([[(p["name"], p["civ"]) for p in side] for side in page["sides"]], [[("旧甲", None)], [("旧乙", None)]])
        old = read("player?id=o-one")
        self.assertEqual((old["total"]["played"], old["total"]["measured"], old["civs"], old["augments"]), (1, 0, [], []))
        self.assertEqual([(r["size"], r["played"], r["timed"]) for r in read("stats")["sizes"]], [(2, 3, 2), (4, 1, 1)])
        self.assertNotIn("旧甲", [r["name"] for r in read("stats")["players"]])

    def test_tournament_statistics_can_be_closed(self):
        admin, (a, b) = self.admin(), self.players(2)
        match = self.finished([a.id, b.id], [[1], [0]], 0, 1798459200, numbers=self.numbers((100, 300, [1]), (300, 100, [5])))
        kept = ("scores", f"player?id=u{a.id}", f"match?id=m{match}")
        pages, before = [self.ok(a.get(path)) for path in kept], self.ok(a.get("stats"))
        saved = lambda: [tuple(r) for r in self.rows("SELECT * FROM match_stats")]
        numbers = saved()
        self.assertTrue(pages[0]["stats"] and self.ok(admin.get("state"))["scores"]["stats"])

        for value in (0, "false", None):
            self.refused(admin.post("scores/stats", open=value), 400, "bad_request")
        self.ok(a.get("stats"))

        for _ in range(2):
            self.ok(admin.post("scores/stats", open=False))
            self.refused(a.get("stats"), 403, "stats_closed")
        self.assertFalse(self.ok(admin.get("state"))["scores"]["stats"])
        self.assertEqual([self.ok(a.get(path)) for path in kept], [dict(pages[0], stats=False), *pages[1:]])
        # A restarted site stays closed, and a match that ends meanwhile keeps its numbers.
        again = Browser(self.run_server(site_server.build(self.database, 0)))
        again.jar = dict(a.jar)
        self.refused(again.get("stats"), 403, "stats_closed")
        self.finished([a.id, b.id], [[1], [0]], 1, 1798459260, numbers=self.numbers((7, 0, []), (0, 7, [])))
        self.assertEqual(saved()[:1], numbers)

        self.ok(admin.post("scores/stats", open=True))
        after = self.ok(a.get("stats"))
        self.assertEqual((before["measured"], after["measured"]), (1, 2))
        self.assertTrue(self.ok(a.get("scores"))["stats"])

    def test_score_changes(self):
        """The administrator's changes count from their moment on, are shown with their reason and can be undone."""
        admin, (a, b, c) = self.admin(), self.players(3)
        read = lambda path: self.ok(a.get(path))
        now = time.time()
        self.finished([a.id, b.id], [[0], [1]], 0, now - 3600)
        before = read("scores")
        self.assertEqual([r["score"] for r in before["rows"]], [1010, 990])
        self.ok(admin.post("scores/import", data=dict(
            players=[dict(id=i, name=n, host=False, removed=False) for i, n in (("one", "旧甲"), ("two", "旧乙"))], matches=[], resets=[])))
        self.ok(admin.post("scores/change", player=f"u{a.id}", amount=-25.5, reason="  赛后  补罚 "))
        self.ok(admin.post("scores/change", player=f"u{c.id}", amount=300, reason="补录 <b>线下</b> 成绩"))
        self.ok(admin.post("scores/change", player="o-one", amount=5, reason="旧账"))
        later = self.finished([a.id, b.id], [[0], [1]], 0, now + 60)
        scores = {r["id"]: r for r in read("scores")["rows"]}
        # Someone who never played is listed too, and an old name only once it has points or matches.
        self.assertEqual({i: scores[i]["score"] for i in scores}, {f"u{c.id}": 1300, "o-one": 1005, f"u{a.id}": 994.8, f"u{b.id}": 979.7})
        page = read(f"player?id=u{a.id}")
        self.assertEqual([(x["amount"], x["reason"], x["after"], x["older"]) for x in page["changes"]], [(-25.5, "赛后 补罚", 984.5, 1)])
        self.assertEqual([m["id"] for m in page["matches"]], [f"m{later}", "m1"])
        self.assertEqual(page["matches"][0]["sides"][0][0]["before"], 984.5)
        self.assertEqual((read(f"player?id=u{c.id}")["changes"][0]["older"], read(f"player?id=u{b.id}")["changes"]), (0, []))

        state = self.ok(admin.get("state"))["scores"]
        self.assertEqual([(x["name"], x["amount"], x["undone"]) for x in state["changes"]], [("旧甲", 5, 0), ("玩家2", 300, 0), ("玩家0", -25.5, 0)])
        self.assertEqual({p["name"] for p in state["people"]}, {"玩家0", "玩家1", "玩家2", "旧甲", "旧乙"})
        for change in state["changes"]:
            self.ok(admin.post("scores/undo", change=change["id"], undone=True))
        self.assertEqual({r["score"] for r in read("scores")["rows"]}, {1019, 981})
        self.assertEqual(read(f"player?id=u{a.id}")["changes"], [])
        self.ok(admin.post("scores/undo", change=state["changes"][2]["id"], undone=False))
        self.assertEqual(read(f"player?id=u{a.id}")["score"], 994.8)
        # A linked name brings its changes along.
        self.ok(admin.post("scores/undo", change=state["changes"][0]["id"], undone=False))
        self.ok(admin.post("scores/link", player="one", user=c.id))
        self.assertEqual(read(f"player?id=u{c.id}")["score"], 1005)

        self.ok(admin.post("scores/change", player=f"u{b.id}", amount=-500, reason="多次缺席"))
        self.assertEqual(read(f"player?id=u{b.id}")["score"], 950)
        self.assertEqual(self.ok(admin.get("state"))["scores"]["changes"][0]["amount"], read(f"player?id=u{b.id}")["changes"][0]["amount"])
        self.refused(admin.post("scores/change", player=f"u{b.id}", amount=-1, reason="x"), 400, "minimum")

        for amount in (0, True, None, "5", .05, 1.25, 10001, -10001):
            self.refused(admin.post("scores/change", player=f"u{a.id}", amount=amount, reason="x"), 400, "amount")
        for reason in ("", "   ", "x" * 101, "a\u0000b"):
            self.refused(admin.post("scores/change", player=f"u{a.id}", amount=1, reason=reason), 400, "reason")
        for player in ("u99", "o-nobody", "", str(a.id)):
            self.refused(admin.post("scores/change", player=player, amount=1, reason="x"), 404, "player_unknown")
        self.refused(admin.post("scores/undo", change=99, undone=True), 404, "change_unknown")
        for path in ("scores/change", "scores/undo"):
            self.refused(a.post(path, code="ABCDEF", player=f"u{a.id}", amount=1, reason="x"), 404, "not_found")

    def test_added_matches(self):
        """A match played elsewhere takes its place by its time, after the administrator has seen what it changes."""
        admin, (a, b, c, d) = self.admin(), self.players(4)
        ids = [f"u{p.id}" for p in (a, b, c, d)]
        read = lambda path: self.ok(a.get(path))
        scores = lambda: {r["id"]: r["score"] for r in read("scores")["rows"]}
        now = time.time()
        self.finished([a.id, b.id], [[0], [1]], 0, now - 3600)
        self.assertEqual(scores(), {ids[0]: 1010, ids[1]: 990})
        self.ok(admin.post("scores/import", data=dict(players=[dict(id="one", name="旧甲", host=False, removed=False)], matches=[], resets=[])))
        match = dict(ended=now - 7200, winners=[ids[1]], losers=["o-one"], civs={ids[1]: "ROME", "o-one": "CHINA"})
        if not {"ROME", "CHINA"} <= set(self.ok(admin.get("state"))["civs"]):
            self.fail("other civilization names")

        # Looking changes nothing. The match before it counts first, so the later one is recounted.
        seen = self.ok(admin.post("scores/try", **match))
        self.assertFalse(seen["again"])
        self.assertEqual({p["name"]: (p["delta"], p["old"]["score"], p["new"]["score"]) for p in seen["players"]},
                         {"玩家1": (10, 990, 999.5), "旧甲": (-10, 1000, 990), "玩家0": (None, 1010, 1010.5)})
        self.assertEqual(scores(), {ids[0]: 1010, ids[1]: 990})
        self.ok(admin.post("scores/add", **match))
        self.assertEqual(scores(), {ids[0]: 1010.5, ids[1]: 999.5, "o-one": 990})
        self.assertTrue(self.ok(admin.post("scores/try", **dict(match, winners=["o-one"], losers=[ids[1]], ended=now - 7000)))["again"])

        # Players see it with its civilizations, as a match without numbers.
        page = read(f"player?id={ids[1]}")
        self.assertEqual([(m["id"], m["added"], m["turn"]) for m in page["matches"]], [("m1", False, 40), ("a1", True, None)])
        self.assertEqual([[p["civ"] for p in side] for side in page["matches"][1]["sides"]], [["ROME"], ["CHINA"]])
        self.assertEqual((read("match?id=a1")["numbers"], read("stats")["matches"]), (None, 2))
        self.assertIn(("ROME", 1), [(r["civ"], r["wins"]) for r in page["civs"]])

        # It can be taken out and back. A linked name keeps it, and an import can't drop its player.
        listed = self.ok(admin.get("state"))["scores"]["matches"]
        self.assertEqual([(m["id"], m["added"], m["sides"]) for m in listed], [(1, False, [["玩家0"], ["玩家1"]]), (1, True, [["玩家1"], ["旧甲"]])])
        self.ok(admin.post("scores/count", match=1, counts=False, added=True))
        self.assertEqual(scores(), {ids[0]: 1010, ids[1]: 990})
        self.assertEqual([m["void"] for m in self.ok(admin.get("state"))["scores"]["matches"]], [False, True])
        self.ok(admin.post("scores/link", player="one", user=b.id))
        self.refused(admin.post("scores/count", match=1, counts=True, added=True), 400, "same_match")
        self.ok(admin.post("scores/link", player="one", user=c.id))
        self.ok(admin.post("scores/count", match=1, counts=True, added=True))
        self.assertEqual(scores(), {ids[0]: 1010.5, ids[1]: 999.5, ids[2]: 990})
        self.refused(admin.post("scores/import", data=dict(players=[], matches=[], resets=[])), 400, "added_player")
        self.refused(admin.post("scores/count", match=9, counts=True, added=True), 404, "match_unknown")

        # Full teams, and what is refused.
        self.ok(admin.post("scores/add", ended=int(now), winners=ids[:2], losers=ids[2:], civs={}))
        self.assertEqual([len(s) for s in read("scores")["matches"][0]["sides"]], [2, 2])
        for change, status, error in ((dict(ended=now + 3600), 400, "ended"), (dict(ended=0), 400, "ended"), (dict(ended=True), 400, "ended"),
                                      (dict(ended="now"), 400, "ended"), (dict(losers=[]), 400, "teams"), (dict(losers=ids[2:]), 400, "teams"),
                                      (dict(losers=[5]), 400, "teams"), (dict(losers=[ids[1]]), 400, "twice"), (dict(losers=["u99"], civs={}), 404, "player_unknown"),
                                      (dict(civs={ids[1]: "ATLANTIS"}), 400, "bad_request"), (dict(civs={ids[3]: "ROME"}), 400, "bad_request")):
            for path in ("scores/try", "scores/add"):
                self.refused(admin.post(path, **dict(match, **change)), status, error)
        self.refused(a.post("scores/add", code="ABCDEF", **match), 404, "not_found")

    def test_traffic_costs(self):
        """The panel adds up what deploy/traffic.py counted, by China's calendar."""
        file = Path(self.private) / "traffic.json"
        noon = datetime(2027, 1, 2, 12, tzinfo=timezone(timedelta(hours=8))).timestamp()
        self.assertIsNone(panel_server.traffic(file, noon))
        self.assertIsNone(panel_server.traffic(None, noon))
        self.assertIsNone(self.ok(self.admin().get("state"))["traffic"])
        file.write_text(json.dumps(dict(since=1, updated=noon - 60, boot="secret", peers={"1.2.3.4 5": 6}, days={
            "2026-11-30": dict(game=1), "2026-12-01": dict(game=2, other=5), "2026-12-31": dict(download=10), "2027-01-01": dict(workflow=100),
            "2027-01-02": dict(site=1000, game=3)})))
        data = panel_server.traffic(file, noon)
        self.assertEqual([data[k] for k in ("today", "month", "before", "all")],
                         [[3, 0, 0, 1000, 0], [3, 0, 100, 1000, 0], [2, 10, 0, 0, 5], [6, 10, 100, 1000, 5]])
        self.assertEqual((len(data["days"]), data["days"][0][0], data["days"][-1], data["late"]), (30, "2026-12-04", ["2027-01-02", [3, 0, 0, 1000, 0]], False))
        self.assertAlmostEqual(data["price"] * 10 ** 9, .8)
        self.assertNotIn("1.2.3.4", json.dumps(data))
        self.assertTrue(panel_server.traffic(file, noon + 900)["late"])

    def test_a_match_without_a_result(self):
        admin, (a, b) = self.admin(), self.players(2)
        scored = self.finished([a.id, b.id], [[0], [1]], 0, 1798459200)
        rows = self.ok(a.get("scores"))["rows"]
        early = self.finished([a.id, b.id], None, None, 1798459260, "stopped", numbers=self.numbers((9, 1, []), (1, 9, [])))
        late = self.finished([a.id, b.id], [[1], [0]], None, 1798459320, "stopped")
        self.assertEqual(self.ok(a.get("scores"))["rows"], rows)
        page = self.ok(a.get(f"player?id=u{a.id}"))
        self.assertEqual([(m["id"], m["winner"], m["reason"]) for m in page["matches"]],
                         [(f"m{late}", None, "stopped"), (f"m{early}", None, "stopped"), (f"m{scored}", 0, "concede")])
        self.assertEqual((page["played"], page["total"]["played"]), (1, 1))
        shown = self.ok(a.get(f"match?id=m{early}"))
        self.assertEqual(([len(side) for side in shown["sides"]], shown["winner"], shown["numbers"]["whole"]), ([2, 0], None, True))
        self.assertEqual(self.ok(a.get("stats"))["measured"], 0)
        decided = self.finished([a.id, b.id], [[1], [0]], 0, 1798459380, "decided")
        self.assertEqual(self.ok(a.get(f"player?id=u{b.id}"))["matches"][0]["id"], f"m{decided}")
        self.assertEqual({r["name"]: r["wins"] for r in self.ok(a.get("scores"))["rows"]}, {"玩家0": 1, "玩家1": 1})

    def test_a_draw(self):
        admin, (a, b) = self.admin(), self.players(2)
        drawn = self.finished([a.id, b.id], [[1], [0]], None, 1798459200, "draw", numbers=self.numbers((9, 1, []), (1, 9, [])))
        self.assertEqual([r for r in self.ok(a.get("scores"))["rows"] if r["played"]], [])
        page = self.ok(a.get(f"player?id=u{a.id}"))
        self.assertEqual([(m["id"], m["winner"], m["reason"]) for m in page["matches"]], [(f"m{drawn}", None, "draw")])
        shown = self.ok(a.get(f"match?id=m{drawn}"))
        self.assertEqual((shown["reason"], [[p["id"] for p in side] for side in shown["sides"]]), ("draw", [[f"u{b.id}"], [f"u{a.id}"]]))
        # A custom room's draw has a page too, and stays out of the history.
        own = self.finished([a.id, b.id], [[0], [1]], None, 1798459260, "draw", custom="{}")
        shown = self.ok(a.get(f"match?id=m{own}"))
        self.assertEqual((shown["reason"], shown["winner"], shown["custom"]), ("draw", None, True))
        self.assertEqual(len(self.ok(a.get(f"player?id=u{a.id}"))["matches"]), 1)

    def rows(self, sql):
        with self.store.read() as db:
            return db.execute(sql).fetchall()

    def test_custom_matches_count_nowhere(self):
        """Scores, statistics, player pages and the panel stay the same with custom matches between tournament ones."""
        admin, people = self.admin(), self.players(5)
        a, b, c, d, e = (p.id for p in people)
        read = lambda path: self.ok(people[0].get(path))
        everything = lambda: [read(path) for path in ("scores", "stats", *(f"player?id=u{i}" for i in (a, b, c, d, e)))]
        clock, custom = 1798459200, json.dumps(dict(mod="chm", settings={}, draft={}))
        self.finished([a, b], [[1], [0]], 0, clock, numbers=self.numbers((100, 300, [1, 5]), (300, 100, [1])))
        self.finished([c, a, d, b], [[1, 2], [0, 3]], 1, clock + 120,
                      numbers=self.numbers((50, 0, None), (200, 60, [5]), (0, 0, []), (10, 210, [1])))
        before = everything()
        self.assertEqual((before[1]["matches"], before[1]["measured"]), (2, 2))

        # One before, one between and one after the tournament matches, also for a player with no other match.
        big = self.numbers((9000, 1, [2, 5]), (1, 9000, [2]))
        duel = self.finished([b, a], [[1], [0]], 1, clock - 60, numbers=big, custom=custom)
        plain = self.finished([a, c], [[1], [0]], 0, clock + 60, custom=custom)
        self.finished([e, a, b, c], [[1, 2], [0, 3]], 1, clock + 180, numbers=self.numbers(*[(7, 7, [3])] * 4), custom=custom)
        remake = self.finished([a, e], None, None, clock + 240, "remake", custom=custom)
        self.assertEqual(everything(), before)
        self.assertEqual(before[-1]["total"]["played"], 0)
        with self.store.read() as db:
            self.assertEqual(len(records.overview(db)["matches"]), 2)

        # A custom match keeps its own page, without scores.
        page = read(f"match?id=m{duel}")
        self.assertEqual((page["custom"], page["reason"], page["turn"], page["winner"], page["numbers"]["whole"]),
                         (True, "concede", 40, 1, True))
        self.assertEqual([[(p["name"], p["civ"]) for p in side] for side in page["sides"]],
                         [[("玩家0", "CHINA")], [("玩家1", "ROME")]])
        self.assertFalse({"before", "after", "delta"} & page["sides"][0][0].keys())
        self.assertEqual(page["numbers"]["players"][f"u{b}"]["destroyed"], 9000)
        self.assertEqual(set(page["cards"]), {"2", "5"})
        self.assertIsNone(read(f"match?id=m{plain}")["numbers"])
        self.refused(people[0].get(f"match?id=m{remake}"), 404, "match_unknown")

        # A later tournament match counts as if the custom ones never happened.
        self.finished([a, b], [[0], [1]], 0, clock + 300, numbers=self.numbers((40, 20, [1]), (20, 40, [])))
        after = everything()
        self.assertEqual((after[1]["matches"], after[1]["measured"]), (3, 3))
        self.assertEqual((after[2]["total"]["destroyed"], after[2]["total"]["losses"]), (340, 380))

    def test_scores_from_results_and_old_records(self):
        admin, people = self.admin(), self.players(4)
        a, b, c, d = (p.id for p in people)
        table = lambda: {r["name"]: r for r in self.ok(people[0].get("scores"))["rows"]}
        self.assertEqual(table(), {})
        # 28 December 2026, 20:00 in Beijing.
        clock = 1798459200
        first = self.finished([a, b, c, d], [[1, 2], [0, 3]], 0, clock)
        self.finished([a, b], None, None, clock + 60, "remake")
        self.assertEqual({n: (r["score"], r["wins"], r["losses"]) for n, r in table().items()},
                         {"玩家1": (1020, 1, 0), "玩家2": (1020, 1, 0), "玩家0": (980, 0, 1), "玩家3": (980, 0, 1)})

        old = dict(players=[dict(id=i, name=n, host=h, removed=False) for i, n, h in
                            (("one", "旧甲", True), ("two", "旧乙", False), ("three", "旧丙", False))],
                   matches=[dict(id="x", time="2026-12-28T19:00", winner="left", left=["one"], right=["two"]),
                            dict(id="y", time="2026-12-28T21:00", winner="right", left=["two"], right=["three"])],
                   resets=[dict(playerId="three", time="2026-12-28T21:01", after=2)])
        for bad in ({}, dict(players=[]), dict(old, matches=[dict(old["matches"][0], right=["nobody"])]),
                    dict(old, players=old["players"] * 2), dict(old, players=[dict(old["players"][0], name=5)]),
                    dict(old, players=[dict(p, name="same") for p in old["players"]])):
            self.refused(admin.post("scores/import", data=bad), 400, "bad_file")
        preview = self.ok(admin.post("scores/check", data=old))
        self.assertTrue(all(p["old"][k] == p["new"][k] for p in preview["players"] for k in ("score", "wins", "losses", "rank")))
        self.assertNotIn("旧甲", table())
        self.ok(admin.post("scores/import", data=old))
        self.assertEqual([table()[n]["score"] for n in ("旧甲", "旧乙", "旧丙")], [1010, 980.5, 1000])

        # 玩家0 is 旧甲, so the old win now comes before the loss on this site.
        self.ok(admin.post("scores/link", player="one", user=a))
        rows = table()
        self.assertNotIn("旧甲", rows)
        self.assertEqual((rows["玩家0"]["wins"], rows["玩家0"]["losses"], rows["玩家0"]["host"]), (1, 1, True))
        self.assertEqual(rows["玩家0"]["score"], 1010 - 20.5)
        self.refused(admin.post("scores/link", player="two", user=a), 400, "same_match")
        self.refused(admin.post("scores/link", player="two", user=99), 404, "player_unknown")
        # The same backup again keeps the link and adds nothing.
        self.ok(admin.post("scores/import", data=old))
        self.assertEqual(table(), rows)

        page = self.ok(people[1].get(f"player?id=u{a}"))
        self.assertEqual([(m["reason"], m["time"]) for m in page["matches"]],
                         [("concede", "2026-12-28T20:00"), (None, "2026-12-28T19:00")])
        self.assertEqual({p["name"]: p["civ"] for side in page["matches"][0]["sides"] for p in side},
                         {"玩家0": "ROME", "玩家1": "CHINA", "玩家2": "INCA", "玩家3": "HUNS"})
        self.refused(people[0].get("player?id=o-one"), 404, "player_unknown")
        self.assertEqual(self.ok(people[0].get("player?id=o-two"))["name"], "旧乙")

        self.ok(admin.post("scores/count", match=first, counts=False))
        self.assertNotIn("玩家3", table())
        self.ok(admin.post("scores/count", match=first, counts=True))
        self.assertEqual(table(), rows)
        self.ok(admin.post("scores/reset", player="o-two"))
        self.ok(admin.post("scores/reset", player=f"u{b}"))
        self.assertEqual([(table()[n]["score"], table()[n]["played"]) for n in ("旧乙", "玩家1")], [(1000, 2), (1000, 1)])
        # The next match starts from the reset score.
        self.finished([a, b], [[1], [0]], 0, time.time() + 1)
        self.assertGreater(table()["玩家1"]["score"], 1009)
        self.ok(admin.post("players/update", player=d, disabled=True, host=False))
        self.assertNotIn("玩家3", table())

    def test_room_chat(self):
        people, code = self.gather(2)
        self.ok(people[0].post("room/say", code=code, text="  你好 \n [COLOR_RED]  gl hf\u202e "))
        self.ok(people[1].post("room/say", code=code, text="hi"))
        seen = self.ok(people[1].get("room?code=" + code))["chat"]
        self.assertEqual([(m["name"], m["text"]) for m in seen], [("玩家0", "你好 [COLOR_RED] gl hf"), ("玩家1", "hi")])
        stranger = self.player("路人")
        self.assertEqual(self.ok(stranger.get("room?code=" + code))["chat"], seen)
        self.refused(stranger.post("room/say", code=code, text="x"), 403, "not_member")
        self.refused(people[0].post("room/say", code=code, text=" \t "), 400, "bad_request")
        self.refused(people[0].post("room/say", code=code, text="x" * 201), 400, "bad_request")
        for _ in range(rooms.CHAT_BURST - 1):
            self.ok(people[0].post("room/say", code=code, text="spam"))
        self.refused(people[0].post("room/say", code=code, text="spam"), 429, "slow_down")
        self.ok(people[1].post("room/say", code=code, text="others can still write"))

    def test_nothing_new_costs_almost_nothing(self):
        people, code = self.gather(2)
        path = "/api/room?code=" + code

        def ask(**headers):
            with closing(HTTPConnection("127.0.0.1", self.site, timeout=5)) as line:
                line.request("GET", path, headers=dict(headers, Cookie="; ".join(f"{k}={v}" for k, v in people[0].jar.items())))
                answer = line.getresponse()
                return answer.status, answer.read(), {k.lower(): v for k, v in answer.getheaders()}
        status, body, headers = ask()
        self.assertEqual((status, headers["cache-control"]), (200, "private, no-cache"))
        self.assertNotIn("content-security-policy", headers)
        # nginx weakens the mark when it compresses the answer.
        for mark in (headers["etag"], "W/" + headers["etag"]):
            again = ask(**{"If-None-Match": mark})
            self.assertEqual(again[:2], (304, b""))
            self.assertLess(sum(len(k) + len(v) + 4 for k, v in again[2].items()), 160)
        self.ok(people[1].post("room/say", code=code, text="hi"))
        status, newer, headers = ask(**{"If-None-Match": headers["etag"]})
        self.assertEqual((status, json.loads(newer)["chat"][0]["text"]), (200, "hi"))
        # The launcher asks in its own way. One from before sends no mark and always gets everything.
        for p in people:
            self.ok(p.post("room/lock", code=code, locked=True, size=2, revision=0))
        for p, m in zip(people, self.ok(people[0].get("room?code=" + code))["members"]):
            self.ok(p.post("room/civ", code=code, civ=m["pool"][0]))
        token = self.ok(people[0].post("launch", code=self.ok(people[0].post("room/open", code=code))["code"]))["token"]
        first = self.ok(people[0].post("follow", token=token, ready=False, seen=""))
        self.assertEqual(self.ok(people[0].post("follow", token=token, ready=False, seen=first["mark"])), dict(same=True))
        self.assertNotIn("mark", self.ok(people[0].post("follow", token=token, ready=False)))
        self.ok(people[1].post("room/say", code=code, text="again"))
        self.assertEqual(self.ok(people[0].post("follow", token=token, ready=False, seen=first["mark"]))["chat"][-1]["text"], "again")

    def test_chat_from_the_game(self):
        people, code = self.gather(2)
        for p in people:
            self.ok(p.post("room/lock", code=code, locked=True, size=2, revision=0))
        for p, m in zip(people, self.ok(people[0].get("room?code=" + code))["members"]):
            self.ok(p.post("room/civ", code=code, civ=m["pool"][0]))
        first, second = (self.ok(p.post("launch", code=self.ok(p.post("room/open", code=code))["code"]))["token"] for p in people)
        # A launcher whose answer was lost sends the line again. Another player's mark is not the same.
        for token, text, mark in ((first, "hi", "a-1"), (first, "hi", "a-1"), (second, "hi", "a-1"), (first, "hi", "a-2")):
            self.ok(people[0].post("say", token=token, text=text, mark=mark))
        self.ok(people[0].post("say", token=first, text="no mark"))
        self.ok(people[0].post("say", token=first, text="no mark"))
        room = self.ok(people[0].post("follow", token=second, ready=False))
        self.assertEqual([(m["name"], m["text"]) for m in room["chat"]],
                         [("玩家0", "hi"), ("玩家1", "hi"), ("玩家0", "hi"), ("玩家0", "no mark"), ("玩家0", "no mark")])
        self.assertEqual(room["settings"][0][0][:3], "地图：")
        self.refused(people[0].post("say", token="x", text="hi"), 401, "signed_out")

    def test_abandoned_room_closes(self):
        people, code = self.gather(2)
        with self.store.write() as db:
            db.execute("UPDATE members SET seen = seen - ?", (rooms.IDLE_SECONDS + 5,))
        self.ok(people[0].post("rooms", size=2))
        self.refused(people[1].get("room?code=" + code), 404, "room_unknown")


if __name__ == "__main__":
    unittest.main()
