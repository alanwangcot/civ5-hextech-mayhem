# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""The administrator panel. It listens on loopback and is reached through SSH.

`panel_server.py ticket` runs as the forced command of the administrator's SSH
key and prints a link that works once. Local programs, including a compromised
public site, can reach the port but cannot obtain that ticket.
"""
import argparse
from datetime import datetime, timedelta, timezone
import hmac
import json
import os
from pathlib import Path
import secrets
from threading import Lock
from time import time
from urllib.parse import parse_qs, urlsplit

import accounts
import controls
import custom
from draft import CIVS, SIZES, rules, set_rules
import live
import match_exports
import recording_backups
from pages import HERE, TYPES, Page, field, load, serve
import records
import rooms
from store import Refuse, Store
import watch

TICKET_SECONDS = 120
SESSION_SECONDS = 12 * 3600
# Alibaba Cloud's price in yuan for a GB sent to the internet. Received data is free. A day starts at midnight in China, as on the bill.
PRICE, GB, CHINA = 0.8, 10 ** 9, timezone(timedelta(hours=8))
SENT = ("game", "download", "workflow", "site", "other")
# The site's own settings forms
FORMS = ("text.js", "custom.js", "custom.css", "exports.js")


def ticket(folder, port):
    value = secrets.token_urlsafe(32)
    path = folder / "ticket"
    draft = folder / f"ticket.{os.getpid()}"
    with os.fdopen(os.open(draft, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="ascii") as f:
        f.write(f"{int(time()) + TICKET_SECONDS} {accounts.digest(value).hex()}")
    os.replace(draft, path)
    return f"http://127.0.0.1:{port}/#{value}"


def traffic(path, now):
    """What deploy/traffic.py has counted: totals for the table and the last 30 days for the chart."""
    if not path or not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    today = datetime.fromtimestamp(now, CHINA).date()
    month, before = today.replace(day=1), (today.replace(day=1) - timedelta(days=1)).replace(day=1)
    add = lambda start, end: [sum(day.get(kind, 0) for name, day in data["days"].items() if start <= name < end) for kind in SENT]
    since, tomorrow = today - timedelta(days=29), today + timedelta(days=1)
    return dict(
        price=PRICE / GB, since=data["since"], updated=data["updated"], late=now - data["updated"] > 900,
        today=add(str(today), str(tomorrow)), month=add(str(month), str(tomorrow)), before=add(str(before), str(month)), all=add("", "9"),
        days=[[str(day), add(str(day), str(day + timedelta(days=1)))] for day in (since + timedelta(days=i) for i in range(30))])


class Panel(Page):
    store = folder = live = traffic = matches = None
    sessions, lock = {}, Lock()
    # A scorekeeper backup is the largest thing sent here.
    largest = 4 << 20

    def allowed_host(self):
        # A hostile page can point its own name at 127.0.0.1. Refuse the name.
        return self.headers.get("Host", "").rsplit(":", 1)[0] == "127.0.0.1"

    def _admit(self, value):
        path = self.folder / "ticket"
        with self.lock:
            try:
                expires, expected = path.read_text(encoding="ascii").split()
            except (FileNotFoundError, ValueError):
                raise Refuse("signed_out", 401) from None
            if int(expires) < time() or not hmac.compare_digest(expected, accounts.digest(value).hex()):
                raise Refuse("signed_out", 401)
            path.unlink()
            token, now = secrets.token_urlsafe(32), time()
            for old in [k for k, until in self.sessions.items() if until < now]:
                del self.sessions[old]
            self.sessions[accounts.digest(token)] = now + SESSION_SECONDS
        return {}, [f"chm_panel={token}; Path=/; HttpOnly; SameSite=Strict"]

    def _require(self):
        token = self.cookie("chm_panel")
        with self.lock:
            if not token or self.sessions.get(accounts.digest(token), 0) < time():
                raise Refuse("signed_out", 401)

    def get(self, path):
        self._require()
        if path == "save":
            return match_exports.download(self.store, self.matches, None, parse_qs(urlsplit(self.path).query))
        if path == "live":
            return live.answer(self, None)
        if path == "setup":
            return dict(custom.SETUP, mods=[mod for mod, ready in custom.MODS.items() if ready],
                        cards={card: row for card, row in records.CARDS.items() if len(row) == 4})
        if path == "augments":
            return dict(seats=self.live.augments(accounts.tidy(parse_qs(urlsplit(self.path).query).get("code", [""])[0][:32])))
        if path not in ("state", "rooms"):
            raise Refuse("not_found", 404)
        with self.store.read() as db:
            if path == "rooms":
                return self._rooms(db)
            rows = lambda sql: [dict(r) for r in db.execute(sql)]
            return dict(
                invites=rows("""SELECT invites.code, invites.note, invites.created, users.name AS player, invites.used
                    FROM invites LEFT JOIN users ON users.id = invites.user ORDER BY invites.created DESC, invites.code"""),
                players=rows("""SELECT id, name, key AS username, created, disabled, host,
                    (SELECT MAX(seen) FROM sessions WHERE user = users.id) AS seen FROM users ORDER BY key"""),
                rooms=self._rooms(db), civs=CIVS, scores=records.overview(db), rules={size: rules(db, size) for size in SIZES},
                house={size: custom.house(db, size) for size in SIZES}, traffic=traffic(self.traffic, time()),
                recordings=recording_backups.view(self.folder / "recordings"))

    @staticmethod
    def _rooms(db):
        out = []
        for room in db.execute("""SELECT rooms.*, users.name AS host FROM rooms JOIN users ON users.id = rooms.owner
                WHERE rooms.state NOT IN ('over','closed') ORDER BY rooms.created""").fetchall():
            match = rooms.latest(db, room["id"])
            chosen, played = rooms.terms(db, room), rooms.played(db, room, match)
            out.append(dict(
                {k: room[k] for k in ("code", "size", "state")}, owner=room["host"], custom=bool(room["custom"]), terms=chosen,
                members=[dict(r) for r in db.execute("""SELECT users.id, users.name, members.locked, members.civ, members.seen
                    FROM members JOIN users ON users.id = members.user WHERE members.room=? ORDER BY members.joined""", (room["id"],))],
                match=match and dict(
                    {k: match[k] for k in ("map", "state", "error")}, status=json.loads(match["status"] or "null"),
                    terms=played, waits=chosen != played, sides=controls.sides(room, match), controls=controls.recent(db, match),
                    seats=[s["user"] for s in db.execute("SELECT user FROM seats WHERE match=? ORDER BY seat", (match["id"],))])))
        return out

    def post(self, path, body):
        if path == "enter":
            return self._admit(field(body, "ticket", str))
        self._require()
        if path == "save":
            return match_exports.request(self.store, self.matches, None, body)
        if path == "recordings":
            try:
                recording_backups.configure(self.folder / "recordings", body)
            except ValueError as error:
                raise Refuse(str(error)) from None
            return {}
        if path == "invites":
            count = field(body, "count", int)
            if not 1 <= count <= 50:
                raise Refuse("bad_request")
            return dict(codes=accounts.create_invites(self.store, count, field(body, "note", str).strip()[:60]))
        if path == "invites/revoke":
            return accounts.revoke_invite(self.store, field(body, "code", str))
        if path == "players/reset":
            return dict(code=accounts.create_reset(self.store, field(body, "player", int)))
        if path == "players/names":
            return accounts.rename_user(self.store, field(body, "player", int), field(body, "name", str), field(body, "username", str))
        if path == "players/update":
            return accounts.update_user(self.store, field(body, "player", int),
                                        field(body, "disabled", bool), field(body, "host", bool))
        if path == "rooms/close":
            return rooms.close(self.store, field(body, "code", str))
        if path == "rooms/aside":
            return rooms.set_aside(self.store, field(body, "code", str))
        if path == "rooms/remove":
            return rooms.kick(self.store, field(body, "code", str), field(body, "player", int))
        if path == "rooms/change":
            # Settings and draft are objects, the mod a word and the size a number. The room's own checks decide.
            return rooms.change(self.store, field(body, "code", str), field(body, "kind", str), body.get("value"))
        if path == "rooms/timer":
            return controls.set_timer(self.store, field(body, "code", str), body.get("seconds"))
        if path == "rooms/control":
            return controls.send(self.store, field(body, "code", str), field(body, "kind", str),
                                 field(body, "seat", int) if body.get("seat") is not None else None)
        if path == "rooms/augment":
            return controls.change_augment(self.store, field(body, "code", str), field(body, "seat", int),
                                           field(body, "card", int), field(body, "power", int))
        if path == "rooms/watch":
            # The only place that makes this code. It opens the whole map in Civ V.
            return dict(code=watch.code(self.store, field(body, "code", str)))
        if path == "house":
            return custom.set_house(self.store, field(body, "size", int), field(body, "value", dict))
        if path == "scores/check":
            return records.bring_in(self.store, field(body, "data", dict), save=False)
        if path == "scores/import":
            return records.bring_in(self.store, field(body, "data", dict), save=True)
        if path == "scores/link":
            return records.link(self.store, field(body, "player", str), field(body, "user", int))
        if path == "scores/reset":
            return records.reset(self.store, field(body, "player", str))
        if path == "scores/change":
            return records.change(self.store, field(body, "player", str), body.get("amount"), field(body, "reason", str))
        if path == "scores/undo":
            return records.undo(self.store, field(body, "change", int), field(body, "undone", bool))
        if path == "scores/count":
            return records.count(self.store, field(body, "match", int), field(body, "counts", bool), body.get("added") is True)
        if path in ("scores/try", "scores/add"):
            return records.add_match(self.store, body.get("ended"), field(body, "winners", list), field(body, "losers", list),
                                     field(body, "civs", dict), save=path == "scores/add")
        if path == "scores/stats":
            return records.open_stats(self.store, field(body, "open", bool))
        if path == "rules":
            bans = field(body, "bans", list)
            if not all(isinstance(civ, str) for civ in bans):
                raise Refuse("bad_request")
            return set_rules(self.store, field(body, "size", int), field(body, "options", int), bans)
        raise Refuse("not_found", 404)


def build(database, folder, port, *, matches=None, art=None, traffic=None):
    store = Store(database)
    page = type("PanelPage", (Panel,), dict(
        store=store, folder=Path(folder), sessions={}, lock=Lock(), live=live.Live(store, matches), matches=matches, traffic=traffic,
        files=load(HERE / "panel", *([art] if art else [])) | live.shared(page=True) | {
            "/" + name: (TYPES[Path(name).suffix], (HERE / "static" / name).read_bytes()) for name in FORMS}))
    return serve(page, port)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("serve", "ticket"))
    parser.add_argument("--folder", type=Path, required=True, help="Private folder of the panel's own account")
    parser.add_argument("--database", type=Path)
    parser.add_argument("--port", type=int, default=8091)
    parser.add_argument("--matches", type=Path, help="The match service's folder, for the live maps. Read only")
    parser.add_argument("--art", type=Path, help="Folder of pictures from build_art.py")
    parser.add_argument("--traffic", type=Path, help="What deploy/traffic.py has counted")
    args = parser.parse_args()
    if args.command == "ticket":
        print(ticket(args.folder, args.port))
        return
    server = build(args.database, args.folder, args.port, matches=args.matches, art=args.art, traffic=args.traffic)
    print(f"http://127.0.0.1:{server.server_port}/", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
