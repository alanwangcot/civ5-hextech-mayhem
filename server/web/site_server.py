# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""The public match site. It has no administrator actions and starts no programs."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from accounts import SESSION_DAYS, Accounts, tidy
from custom import MODS, SETUP, Presets
from draft import CIVS, SIZES, rules
import live
import match_exports
from pages import HERE, Page, field, load, serve
from play import Play
import records
from rooms import Rooms
from store import Refuse, Store


class Site(Page):
    accounts = rooms = play = presets = store = live = None
    matches = None
    proxied = False

    def address(self):
        # The service only listens on loopback. nginx overwrites this header.
        return self.headers.get("X-Real-IP", "") if self.proxied else self.client_address[0]

    def player(self):
        user = self.accounts.session(self.cookie("chm"))
        if not user:
            raise Refuse("signed_out", 401)
        return user

    @staticmethod
    def _cookie(name, value, days):
        return f"{name}={value}; Path=/; Max-Age={days * 86400}; HttpOnly; SameSite=Lax"

    def _signed_in(self, opened):
        token, mark = opened
        return {}, [self._cookie("chm", token, SESSION_DAYS), self._cookie("chm_device", mark, 365)]

    def get(self, path):
        if path == "builds":
            return match_exports.builds()
        if path == "civs":
            return CIVS
        if path == "setup":
            return dict(SETUP, mods=[mod for mod, ready in MODS.items() if ready])
        user = self.player()
        if path == "save":
            return match_exports.download(self.store, self.matches, user["id"], parse_qs(urlsplit(self.path).query))
        if path == "me":
            with self.store.read() as db:
                stats = records.stats_open(db)
            return dict(user, room=self.rooms.current(user["id"]), stats=stats)
        if path == "lobby":
            return dict(rooms=self.rooms.lobby(), room=self.rooms.current(user["id"]),
                        unfinished=self.rooms.unfinished(user["id"]))
        if path == "rules":
            with self.store.read() as db:
                return {size: rules(db, size) for size in SIZES}
        if path == "room":
            value = parse_qs(urlsplit(self.path).query).get("code", [""])[0]
            return self.rooms.view(tidy(value[:20]), user["id"])
        if path == "presets":
            return self.presets.list(user["id"])
        if path == "live":
            return live.answer(self, user["id"])
        if path == "scores":
            return records.table(self.store)
        if path == "player":
            return records.profile(self.store, parse_qs(urlsplit(self.path).query).get("id", [""])[0])
        if path == "match":
            return records.game(self.store, parse_qs(urlsplit(self.path).query).get("id", [""])[0])
        if path == "stats":
            return records.overall(self.store)
        raise Refuse("not_found", 404)

    def post(self, path, body):
        text = lambda name: field(body, name, str)
        number = lambda name: field(body, name, int)
        if path == "register":
            return self._signed_in(self.accounts.register(self.address(), text("invite"), text("name"), text("password")))
        if path == "login":
            return self._signed_in(self.accounts.login(self.address(), text("name"), text("password"),
                                                       self.cookie("chm_device")))
        if path == "reset":
            return self._signed_in(self.accounts.reset(self.address(), text("name"), text("code"), text("password")))
        # A launcher has no login. Its code or token names one player in one room.
        if path == "launch":
            return dict(token=self.play.redeem(self.address(), text("code")))
        if path == "follow":
            value = self.play.follow(text("token"), field(body, "ready", bool))
            if "seen" not in body:
                return value  # A launcher from before 2.0.2
            mark = sha256(json.dumps(value).encode()).hexdigest()[:16]
            return dict(same=True) if text("seen") == mark else dict(value, mark=mark)
        if path == "say":
            return self.play.say(text("token"), text("text"), text("mark") if "mark" in body else None)
        if path == "logout":
            if token := self.cookie("chm"):
                self.accounts.logout(token)
            return {}, [self._cookie("chm", "", 0)]

        user = self.player()["id"]
        if path == "save":
            return match_exports.request(self.store, self.matches, user, body)
        if path == "password":
            return self._signed_in(self.accounts.change_password(self.address(), user, text("old"), text("password")))
        if path == "name":
            return self.accounts.change_name(user, text("name"))
        if path == "username":
            return self.accounts.change_username(user, text("username"), text("password"))
        if path == "rooms":
            return dict(code=self.rooms.create(user, number("size"), text("kind") if "kind" in body else "tournament"))
        if path == "preset/remove":
            return self.presets.remove(user, number("id"))
        value, rooms = tidy(text("code")), self.rooms
        if path == "room/join":
            return rooms.join(value, user)
        if path == "room/open":
            return dict(code=self.play.code(value, user))
        if path == "room/resume":
            return rooms.resume(value, user)
        if path == "room/shelve":
            return rooms.shelve(value, user)
        if path == "room/say":
            return rooms.say(value, user, text("text"))
        if path == "room/leave":
            return rooms.leave(value, user)
        if path == "room/remove":
            return rooms.remove(value, user, number("player"))
        if path == "room/size":
            return rooms.resize(value, user, number("size"))
        if path == "room/timer":
            return rooms.timer(value, user, field(body, "on", bool))
        if path == "room/lock":
            return rooms.lock(value, user, field(body, "locked", bool), number("size"),
                              number("revision") if "revision" in body else None)
        if path in ("room/settings", "room/draft"):
            return rooms.customize(value, user, path[5:], field(body, "value", dict))
        if path == "room/mod":
            return rooms.customize(value, user, "mod", text("mod"))
        if path == "room/preset":
            return rooms.customize(value, user, *self.presets.read(user, number("id")), fit=True)
        if path == "preset/save":
            return self.presets.save(user, text("kind"), text("name"), rooms.chosen(value, text("kind")))
        if path == "room/civ":
            return rooms.choose(value, user, text("civ"))
        if path == "room/offer":
            return rooms.offer(value, user, number("player"))
        if path == "room/accept":
            return rooms.accept(value, user, number("player"))
        if path == "room/withdraw":
            return rooms.withdraw(value, user, number("giver"), number("taker"))
        raise Refuse("not_found", 404)


def build(database, port, *, proxied=False, art=None, matches=None):
    store = Store(database)
    page = type("SitePage", (Site,), dict(
        store=store, accounts=Accounts(store), rooms=Rooms(store), play=Play(store),
        presets=Presets(store), proxied=proxied, live=live.Live(store, matches), matches=matches,
        files=load(HERE / "static", *([art] if art else [])) | live.shared()))
    return serve(page, port)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--port", type=int, default=8090)
    parser.add_argument("--art", type=Path, help="Folder of pictures from build_art.py")
    parser.add_argument("--matches", type=Path, help="The match service's folder, for the live maps. Read only")
    parser.add_argument("--behind-nginx", action="store_true", help="Trust nginx's X-Real-IP header")
    args = parser.parse_args()
    server = build(args.database, args.port, proxied=args.behind_nginx, art=args.art, matches=args.matches)
    print(f"http://127.0.0.1:{server.server_port}/", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
