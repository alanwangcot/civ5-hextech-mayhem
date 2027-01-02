# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""The match site's database. Every change runs in one immediate transaction."""
from contextlib import closing, contextmanager
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, key TEXT NOT NULL UNIQUE,
  salt BLOB NOT NULL, hash BLOB NOT NULL, created REAL NOT NULL,
  disabled INTEGER NOT NULL DEFAULT 0, host INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS sessions (
  hash BLOB PRIMARY KEY, user INTEGER NOT NULL REFERENCES users(id), seen REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS session_user ON sessions(user);
CREATE TABLE IF NOT EXISTS invites (
  code TEXT PRIMARY KEY, note TEXT NOT NULL, created REAL NOT NULL,
  user INTEGER REFERENCES users(id), used REAL
);
CREATE TABLE IF NOT EXISTS resets (
  user INTEGER PRIMARY KEY REFERENCES users(id), hash BLOB NOT NULL, expires REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS rooms (
  id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, owner INTEGER NOT NULL REFERENCES users(id),
  size INTEGER NOT NULL, state TEXT NOT NULL, created REAL NOT NULL, ready REAL, seed TEXT,
  custom TEXT, revision INTEGER NOT NULL DEFAULT 0, terms TEXT
);
CREATE TABLE IF NOT EXISTS presets (
  id INTEGER PRIMARY KEY, user INTEGER NOT NULL REFERENCES users(id), kind TEXT NOT NULL,
  name TEXT NOT NULL, value TEXT NOT NULL, saved REAL NOT NULL, UNIQUE (user, kind, name)
);
CREATE TABLE IF NOT EXISTS members (
  room INTEGER NOT NULL REFERENCES rooms(id), user INTEGER NOT NULL REFERENCES users(id),
  joined REAL NOT NULL, seen REAL NOT NULL, locked INTEGER NOT NULL DEFAULT 0,
  pool TEXT, civ TEXT, ready INTEGER NOT NULL DEFAULT 0, opened REAL, PRIMARY KEY (room, user)
);
CREATE INDEX IF NOT EXISTS member_user ON members(user);
CREATE TABLE IF NOT EXISTS trades (
  room INTEGER NOT NULL REFERENCES rooms(id), giver INTEGER NOT NULL, taker INTEGER NOT NULL,
  PRIMARY KEY (room, giver, taker)
);
CREATE TABLE IF NOT EXISTS chat (
  id INTEGER PRIMARY KEY, room INTEGER NOT NULL REFERENCES rooms(id), user INTEGER NOT NULL REFERENCES users(id),
  time REAL NOT NULL, text TEXT NOT NULL, mark TEXT, UNIQUE (room, user, mark)
);
CREATE INDEX IF NOT EXISTS chat_room ON chat(room);
CREATE TABLE IF NOT EXISTS matches (
  id INTEGER PRIMARY KEY, room INTEGER NOT NULL REFERENCES rooms(id), map INTEGER NOT NULL,
  state TEXT NOT NULL, again INTEGER NOT NULL DEFAULT 0, created REAL NOT NULL, starts REAL, ended REAL,
  status TEXT, result TEXT, error TEXT, void INTEGER NOT NULL DEFAULT 0, terms TEXT, UNIQUE (room, map)
);
CREATE TABLE IF NOT EXISTS seats (
  match INTEGER NOT NULL REFERENCES matches(id), seat INTEGER NOT NULL, user INTEGER NOT NULL REFERENCES users(id),
  civ TEXT NOT NULL, invitation TEXT, PRIMARY KEY (match, seat)
);
CREATE TABLE IF NOT EXISTS match_stats (match INTEGER PRIMARY KEY REFERENCES matches(id), data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS match_reports (match INTEGER PRIMARY KEY REFERENCES matches(id), data BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS launches (
  hash BLOB PRIMARY KEY, room INTEGER NOT NULL REFERENCES rooms(id), user INTEGER NOT NULL REFERENCES users(id),
  code INTEGER NOT NULL, expires REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS old_players (
  id TEXT PRIMARY KEY, name TEXT NOT NULL, host INTEGER NOT NULL, removed INTEGER NOT NULL,
  user INTEGER REFERENCES users(id)
);
CREATE TABLE IF NOT EXISTS old_matches (
  place INTEGER PRIMARY KEY, id TEXT NOT NULL UNIQUE, time TEXT NOT NULL, winner TEXT NOT NULL, sides TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS old_resets (player TEXT NOT NULL, time TEXT NOT NULL, after INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS score_resets (player TEXT NOT NULL, time REAL NOT NULL);
CREATE TABLE IF NOT EXISTS settings (name TEXT PRIMARY KEY, value INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS draft_rules (size INTEGER PRIMARY KEY, options INTEGER NOT NULL, bans TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS house_settings (size INTEGER PRIMARY KEY, value TEXT NOT NULL);
-- The administrator's own decisions. A player is named as in score_resets.
CREATE TABLE IF NOT EXISTS score_changes (
  id INTEGER PRIMARY KEY, player TEXT NOT NULL, amount REAL NOT NULL, reason TEXT NOT NULL, time REAL NOT NULL,
  undone INTEGER NOT NULL DEFAULT 0
);
-- Tournament matches played elsewhere, which the administrator entered. sides holds the winners, then the losers,
-- named as in score_resets. civs is {player: civilization} as far as it is known.
CREATE TABLE IF NOT EXISTS added_matches (
  id INTEGER PRIMARY KEY, ended REAL NOT NULL, sides TEXT NOT NULL, civs TEXT NOT NULL, made REAL NOT NULL,
  void INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS controls (
  id INTEGER PRIMARY KEY, match INTEGER NOT NULL REFERENCES matches(id), kind TEXT NOT NULL, data TEXT NOT NULL,
  made REAL NOT NULL, done REAL
);
-- The administrator's codes and launchers for watching, and each match's ticket for them.
CREATE TABLE IF NOT EXISTS watches (
  hash BLOB PRIMARY KEY, room INTEGER NOT NULL REFERENCES rooms(id), code INTEGER NOT NULL, expires REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS watch_tickets (match INTEGER PRIMARY KEY REFERENCES matches(id), invitation TEXT NOT NULL);
-- A replay is requested by a participant (0 for the panel). Save files stay out of the site database.
CREATE TABLE IF NOT EXISTS save_exports (
  id INTEGER PRIMARY KEY AUTOINCREMENT, owner INTEGER UNIQUE NOT NULL, match INTEGER NOT NULL REFERENCES matches(id),
  turn INTEGER NOT NULL, requested REAL NOT NULL, state TEXT NOT NULL
);
"""
# Columns that a database from an earlier release still lacks.
ADDED = (("rooms", "terms"), ("matches", "terms"))


class Refuse(Exception):
    """An expected refusal. The page translates the code."""

    def __init__(self, code, status=400, **info):
        super().__init__(code)
        self.code, self.status, self.info = code, status, info


class Store:
    def __init__(self, path):
        self.path = str(path)
        with closing(self._connect()) as db:
            db.execute("PRAGMA journal_mode = WAL")
            db.executescript(SCHEMA)
            # The site, the panel and the match service can all start at once.
            db.execute("BEGIN IMMEDIATE")
            for table, column in ADDED:
                if column not in [row["name"] for row in db.execute(f"PRAGMA table_info({table})")]:
                    db.execute(f"ALTER TABLE {table} ADD COLUMN {column} TEXT")
            db.execute("COMMIT")

    def _connect(self):
        # A busy disk can hold up another process's write for several seconds.
        db = sqlite3.connect(self.path, timeout=30, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        return db

    @contextmanager
    def read(self):
        with closing(self._connect()) as db:
            db.execute("BEGIN")
            yield db

    @contextmanager
    def write(self):
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                yield db
            except BaseException:
                db.execute("ROLLBACK")
                raise
            db.execute("COMMIT")
