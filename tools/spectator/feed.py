"""Tail a local CHM developer log and expose the latest version of each turn."""
import json
import os
from pathlib import Path
from threading import Lock


class Feed:
    """Keep the active timeline in memory, leaving the game file untouched."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self._lock = Lock()
        self._revision = 0
        self._reset()

    def _reset(self):
        self._identity = None
        self._offset = 0
        self._tail = b''
        self._updated = 0
        self._skipped = 0
        self._frames = {}
        self._events = []
        self._saves = {}
        self._early = {}

    def _row(self, row):
        if not isinstance(row, dict) or type(row.get("turn")) is not int or row["turn"] < 0:
            raise ValueError("Missing game turn")
        turn = row["turn"]
        if row.get("event") in ("damage", "deficit", "gold", "faith"):
            if type(row.get("player")) is not int:
                raise ValueError("Missing player")
            # Two identical charges can be legitimate. Only reloads roll them back.
            self._events.append(row)
            return

        if row.get("event") == "saved":
            # Only a match server writes this. It resumes from a turn's first save,
            # so everything before this line stays valid (server/web/stats.py).
            self._saves.setdefault(turn, (len(self._events), row["seats"]))
            return

        players = row.get("players")
        if not isinstance(players, list) or not players or not all(isinstance(p, dict) and "id" in p for p in players):
            raise ValueError("Missing player list")
        if self._frames:
            last = self._frames[next(reversed(self._frames))]
            if row.get("initial") or turn < last["turn"]:
                # Each load starts with the current turn's initial conditions.
                # Re-running a turn must replace its abandoned events as well.
                self._early = {}
                current = {p["id"]: p.get("civ") for p in players}
                prior = {p["id"]: p.get("civ") for p in last["players"]}
                if turn == 0 or current != prior:
                    self._frames.clear()
                    self._events.clear()
                    self._saves.clear()
                else:
                    self._frames = {t: frame for t, frame in self._frames.items() if t < turn}
                    if turn in self._saves:
                        count, seats = self._saves[turn]
                        del self._events[count:]
                        self._early = {seat["id"]: seat for seat in seats}
                    else:
                        self._events = [event for event in self._events if event["turn"] < turn]
                    self._saves = {t: save for t, save in self._saves.items() if t <= turn}
        if not row.get("initial"):
            for p in players:
                for name in ("militaryProduction", "otherProduction") if p["id"] in self._early else ():
                    p[name] = round(p[name] + self._early[p["id"]][name], 2)
            self._early = {}
        self._frames[turn] = row

    def _line(self, line):
        self._row(json.loads(line.decode("utf-8-sig")))

    def _read(self, stream):
        stat = os.fstat(stream.fileno())
        identity = stat.st_dev, stat.st_ino
        restart = self._identity != identity or stat.st_size < self._offset
        if not restart and self._tail:
            # The game can truncate and regrow the same file between two polls.
            stream.seek(self._offset - len(self._tail))
            restart = stream.read(len(self._tail)) != self._tail
        if restart:
            self._reset()
            self._identity = identity
        stream.seek(self._offset)
        # A final partial line can even split a multibyte player name. Wait for
        # its newline and read it again starting from the last committed byte.
        data = stream.read(stat.st_size - self._offset)
        complete = data[:data.rfind(b"\n")+1]
        if complete:
            for line in complete.split(b"\n"):
                if not line.strip():
                    continue
                try:
                    self._line(line)
                except (ValueError, TypeError):
                    self._skipped += 1
            self._offset += len(complete)
            self._tail = (self._tail + complete)[-256:]
        if restart or complete:
            self._updated = stat.st_mtime
            self._revision += 1

    def poll(self) -> dict:
        with self._lock:
            try:
                with self.path.open("rb") as stream:
                    self._read(stream)
            except FileNotFoundError:
                if self._identity is not None:
                    self._reset()
                    self._revision += 1
            except PermissionError:
                # Windows may briefly deny reads while Civ V rotates its logs.
                pass
            return dict(frames=list(self._frames.values()), events=self._events.copy(),
                        revision=self._revision, updated=self._updated, skipped=self._skipped)
