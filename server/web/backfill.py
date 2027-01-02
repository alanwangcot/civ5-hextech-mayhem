#!/usr/bin/env python3
# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Recover absent picks and turn reports from the retained recordings of finished matches.

    python3 -B backfill.py DATABASE MATCHES
    python3 -B backfill.py DATABASE MATCHES --apply --backup NEW_DATABASE_COPY

The first command only previews the changes. Run with the match service's file access.
Never overwrite an existing pick list, even an empty one, or a previously saved report.
"""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3

import stats
from store import Store


def recover(database, matches, backup=None):
    changes, seats, picks, reports = [], 0, 0, 0
    with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        existing = set()
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='match_reports'").fetchone():
            existing = {r[0] for r in db.execute("SELECT match FROM match_reports")}
        for number, result, original in db.execute("""
                SELECT m.id, m.result, s.data FROM matches m LEFT JOIN match_stats s ON s.match=m.id
                WHERE m.state='over' ORDER BY m.id"""):
            if json.loads(result)["reason"] == "remake":
                continue
            folder = matches / str(number)
            live = folder / "live"
            old = json.loads(original) if original else None
            new, packed = None, None
            if number not in existing and (live / stats.LEDGER).is_file():
                first = json.loads((folder / "baseline.json").read_text(encoding="utf-8"))["turn"]
                history = stats.History()
                new = stats.summary(live, first, history)
                if new:
                    packed = history.pack()
            # A retained world feed can repair the summary even if the turn ledger is gone.
            missing = [k for k, v in old["seats"].items() if v.get("augments") is None] if old else []
            found = {}
            if missing:
                choices = {int(k): v["augments"] for k, v in new["seats"].items()} if new else stats.cards(live / stats.WORLD)
                found = {k: choices[int(k)] for k in missing if choices.get(int(k)) is not None}
                for key, cards in found.items():
                    old["seats"][key]["augments"] = cards
            elif new and not old:
                found = {k: v["augments"] for k, v in new["seats"].items() if v["augments"] is not None}
            if not (found or packed):
                continue
            amount = sum(map(len, found.values()))
            print(f"Game {number}   {len(found)} seats   {amount} picks   {'new report' if packed else 'picks only'}")
            changes.append((number, original, json.dumps(old or new) if found or not old else None, packed))
            seats += len(found)
            picks += amount
            reports += int(packed is not None)

        print(f"{len(changes)} matches, {reports} reports, {seats} seats, {picks} picks")
        if not changes or not backup:
            return
        # Do not share credentials with other local users. Refuse to replace any earlier copy.
        backup.touch(mode=0o600, exist_ok=False)
        with closing(sqlite3.connect(backup)) as copy:
            db.backup(copy)
            if copy.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
                raise RuntimeError("The database copy failed its check")
    with Store(database).write() as db:
        for number, original, repaired, packed in changes:
            if repaired:
                if original:
                    if not db.execute("UPDATE match_stats SET data=? WHERE match=? AND data=?",
                                      (repaired, number, original)).rowcount:
                        raise RuntimeError(f"Game {number} changed during recovery")
                else:
                    db.execute("INSERT INTO match_stats VALUES (?, ?)", (number, repaired))
            if packed:
                db.execute("INSERT INTO match_reports VALUES (?, ?)", (number, packed))
    print("Saved the reports and recovered picks.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("database", type=Path)
    parser.add_argument("matches", type=Path)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--backup", type=Path)
    args = parser.parse_args()
    if not args.matches.is_dir():
        parser.error("Expected the directory that contains the numbered match folders")
    if args.apply != bool(args.backup):
        parser.error("Use --apply and --backup together, or neither for a read-only preview")
    if not args.apply:
        print("Preview only. No database changes.")
    recover(args.database, args.matches, args.backup)
