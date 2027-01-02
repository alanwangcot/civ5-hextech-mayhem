# Copyright (c) 2027 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Participant downloads of finished maps. The web process never runs a game."""
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
from time import time

from pages import Attachment
from store import Refuse

ROOT = Path(__file__).resolve().parents[2]
FINAL = -1
LIFETIME = 3600
BUILD = re.compile(r"[a-zA-Z0-9._-]{1,80}-mp-probe")


def builds(root=ROOT):
    """Release metadata installed beside server/ by bundle.py."""
    try:
        versions = json.loads((root / "games.json").read_text(encoding="ascii"))
    except FileNotFoundError:
        return {}
    return {k: v for k, v in versions.items() if k in ("chm", "bnw") and BUILD.fullmatch(v)}


def package(build, root=ROOT):
    """Resolve only installed releases. Never run a path named in a download request."""
    if not BUILD.fullmatch(build):
        return None
    name = "bnw" if build.endswith("-bnw-mp-probe") else "chm"
    for release in [root, *(root.parent.glob("*/") if root.parent.name == "releases" else ())]:
        if builds(release).get(name) == build:
            stage = release / "games/chm"
            if (stage / "coordinator.py").is_file():
                return stage
    return None


def turn_of(data):
    """The native network save contains two length-prefixed version strings, turn and game type."""
    if data[:4] != b"CIV5":
        raise Refuse("save_unavailable", 409)
    at = 8
    for _ in range(2):
        at += 4 + int.from_bytes(data[at:at + 4], "little")
    # Client join copies are single-player, and must never be offered as network saves.
    if data[at + 4:at + 5] != b"\x01":
        raise Refuse("save_unavailable", 409)
    return int.from_bytes(data[at:at + 4], "little")


def journal(folder):
    # Called only on settled games, after the worker has closed the journal.
    return sqlite3.connect((folder / "duel.sqlite").resolve().as_uri() + "?mode=ro", uri=True)


def playable_end(source, result):
    """A native victory can advance to a turn with no playable human phase.

    Stop immediately before the winning command. A website concession or a
    vote is outside the game core, so we can keep every recorded action.
    """
    if result["reason"] == "victory":
        end = source.execute("SELECT turn,sequence FROM orders WHERE sequence=?", (result["sequence"],)).fetchone()
        if end:
            return end
    return result["turn"], None


def _match(db, matches, user, key):
    ident = re.fullmatch(r"m([1-9][0-9]{0,14})", str(key))
    if matches is None or not ident:
        raise Refuse("match_unknown", 404)
    number = int(ident[1])
    row = db.execute("""SELECT result FROM matches WHERE id=? AND state='over' AND NOT void
                        AND (? IS NULL OR EXISTS (SELECT 1 FROM seats WHERE match=? AND user=?))""",
                     (number, user, number, user)).fetchone()
    if not row or not row[0]:
        raise Refuse("match_unknown", 404)
    result = json.loads(row[0])
    if result["reason"] == "remake":
        raise Refuse("match_unknown", 404)
    directory = Path(matches) / str(number)
    try:
        with closing(journal(directory)) as source:
            initial = source.execute("SELECT build, substr(seed,1,128) FROM saved_match").fetchone()
            last, _ = playable_end(source, result)
            checkpoint = source.execute("SELECT turn FROM checkpoint WHERE build=?", (initial[0],)).fetchone() if initial else None
    except sqlite3.Error:
        raise Refuse("save_unavailable", 404) from None
    if not initial or not BUILD.fullmatch(initial[0]):
        raise Refuse("save_unavailable", 404)
    first = turn_of(initial[1])
    kept = checkpoint[0] if checkpoint and first <= checkpoint[0] <= last else None
    return number, directory, dict(build=initial[0], first=first, last=last, checkpoint=kept)


def _direct(info, turn):
    if type(turn) is not int or turn != FINAL and not info["first"] <= turn <= info["last"]:
        raise Refuse("bad_request")
    return turn in (info["first"], info["checkpoint"])


def request(store, matches, user, body):
    """Describe a map, queue one offline replay, or poll without starting another."""
    owner = user or 0
    with store.read() as db:
        number, folder, info = _match(db, matches, user, body.get("id"))
        if "turn" not in body:
            job = db.execute("""SELECT turn,state FROM save_exports WHERE owner=? AND match=?
                              AND (state='queued' OR (state='ready' AND requested>?))""",
                             (owner, number, time() - LIFETIME)).fetchone()
            if job:
                info["export"] = dict(job)
    if "turn" not in body:
        return dict(info, replay=package(info["build"]) is not None)
    turn = body["turn"]
    if _direct(info, turn):
        return dict(state="ready")
    if not package(info["build"]):
        raise Refuse("save_build_missing", 409)
    with (store.read() if body.get("check") else store.write()) as db:
        previous = db.execute("""SELECT s.* FROM save_exports s JOIN matches m ON m.id=s.match
                               WHERE owner=? AND NOT m.void AND (s.state='queued' OR requested>?)""",
                              (owner, time() - LIFETIME)).fetchone()
        if previous and (previous["match"], previous["turn"]) == (number, turn):
            if previous["state"] != "failed" or body.get("check"):
                return dict(state=previous["state"])
        if body.get("check"):
            return dict(state="expired")
        if previous and previous["state"] == "queued":
            raise Refuse("save_busy", 409)
        db.execute("INSERT OR REPLACE INTO save_exports(owner,match,turn,requested,state) VALUES (?,?,?,?,'queued')",
                   (owner, number, turn, time()))
    return dict(state="queued")


def download(store, matches, user, query):
    key = query.get("id", [""])[0]
    raw = query.get("turn", [""])[0]
    if raw != "final" and not re.fullmatch(r"[0-9]{1,9}", raw):
        raise Refuse("bad_request")
    turn = FINAL if raw == "final" else int(raw)
    with store.read() as db:
        number, folder, info = _match(db, matches, user, key)
        if _direct(info, turn):
            with closing(journal(folder)) as source:
                row = (source.execute("SELECT seed FROM saved_match") if turn == info["first"] else
                       source.execute("SELECT save FROM checkpoint WHERE turn=? AND build=?", (turn, info["build"]))).fetchone()
                data = row[0] if row else b""
        else:
            job = db.execute("""SELECT id FROM save_exports WHERE owner=? AND match=? AND turn=?
                             AND state='ready' AND requested>?""", (user or 0, number, turn, time() - LIFETIME)).fetchone()
            if not job:
                raise Refuse("save_unavailable", 404)
            try:
                data = (Path(matches) / "exports" / f"{job[0]}.Civ5Save").read_bytes()
            except FileNotFoundError:
                raise Refuse("save_unavailable", 404) from None
    actual = turn_of(data)
    if actual != (info["last"] if turn == FINAL else turn):
        raise Refuse("save_unavailable", 409)
    suffix = "-final" if turn == FINAL else ""
    return Attachment(f"CHM-m{number}-T{actual}{suffix}.Civ5Save", data)
