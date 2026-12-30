#!/usr/bin/env python3
# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Copy the website's database while it is in use, check the copy, then keep it.

    backup.py DATABASE FOLDER daily|NAME

"daily" replaces last month's copy of the same day, so at most 31 daily copies exist.
"""
from contextlib import closing
from datetime import date
import os
from pathlib import Path
import re
import sqlite3
import sys


def backup(database, folder, name):
    if name == "daily":
        name = f"day-{date.today():%d}"
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,80}", name):
        raise SystemExit("Unusable backup name")
    draft, final = folder / f"{name}.partial", folder / f"{name}.db"
    # A copy cut short by a power loss is started again from an empty file.
    os.close(os.open(draft, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600))
    with closing(sqlite3.connect(f"{database.as_uri()}?mode=rw", uri=True, timeout=30)) as source, \
            closing(sqlite3.connect(draft)) as copy:
        source.backup(copy)
        copy.execute("PRAGMA journal_mode = DELETE")
        if copy.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise SystemExit("The copy is damaged. Earlier copies are unchanged.")
        players = copy.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    os.replace(draft, final)
    print(f"{final.name}: {final.stat().st_size // 1024} KB, {players} players")


if __name__ == "__main__":
    backup(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3])
