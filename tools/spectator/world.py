"""Materialize the current map, one end-of-turn view and a short live delta window."""
from collections import deque
from time import time_ns

from feed import Feed


def _key(unit):
    return unit["owner"], unit["id"]


class WorldFeed(Feed):
    def __init__(self, path, saved=None):
        self._saved = saved
        super().__init__(path)

    def _reset(self):
        super()._reset()
        self._current = None
        self._units = {}
        self._history = {}
        self._recent = deque(maxlen=40)
        self._session = str(time_ns())
        self._seq = 0

    def _snapshot(self):
        # Row objects are immutable once parsed. Only the list of tile references
        # and the current unit index need a copy for later replay.
        view = self._current.copy()
        view["plots"] = self._current["plots"].copy()
        view["units"] = list(self._units.values())
        return view

    def _row(self, row):
        if not isinstance(row, dict) or type(row.get("turn")) is not int:
            raise ValueError("Missing turn")
        if row.get("initial"):
            width, height = row["width"], row["height"]
            tiles = [None] * (width*height)
            for plot in row["plots"]:
                tiles[plot["i"]] = plot
            if None in tiles:
                raise ValueError("Incomplete map")
            self._session = str(time_ns())
            self._recent.clear()
            self._history.clear()
            self._seq = 0
            self._units = {}
            self._current = dict(width=width, height=height, wrapX=row.get("wrapX", False),
                                 wrapY=row.get("wrapY", False),
                                 turn=row["turn"], plots=tiles, peopleStartTurn=row.get("peopleStartTurn"))
        elif not self._current:
            return
        elif row["turn"] != self._current["turn"]:
            self._history[self._current["turn"]] = self._snapshot()
            # A turn can start without a city delta. Retire the old snapshot
            # even if the next autosave hasn't been written yet.
            cities = self._current.get("cities", [])
            if "cities" not in row and any("religionTurn" in c for c in cities):
                row["cities"] = [{k: v for k, v in c.items() if k not in ("religionTurn", "majority", "religions", "savedProgress", "turnProduction")}
                                 for c in cities]
        if "units" in row:
            self._units = {_key(u): u for u in row["units"]}
        for unit in row.get("unitRemoved", ()):
            self._units.pop(_key(unit), None)
        for unit in row.get("unitChanges", ()):
            self._units[_key(unit)] = unit
        if not row.get("initial"):
            for plot in row.get("plots", ()):
                self._current["plots"][plot["i"]] = plot
        for field in ("cities", "players", "turn", "ms"):
            if field in row:
                self._current[field] = row[field]
        if "shot" in row:
            self._current["shot"] = dict(row["shot"], ms=row["ms"])
        self._seq += 1
        if not row.get("initial"):
            self._recent.append((self._seq, row))

    def view(self, session=None, after=-1, turn=None):
        """A late join or slow browser gets state without re-announcing past events."""
        with self._lock:
            try:
                with self.path.open("rb") as stream:
                    self._read(stream)
            except FileNotFoundError:
                if self._identity is not None:
                    self._reset()
            except PermissionError:
                pass
            if not self._current:
                return {"waiting": True}
            live = turn is None
            head = self._current["turn"]
            if self._saved:
                cities = self._saved.supplement(self._session, self._current)
                if cities:
                    self._row(dict(turn=head, ms=self._current["ms"], cities=cities))
            result = dict(session=self._session, seq=self._seq, live=live,
                          turns=[*self._history, head])
            if not live:
                view = self._history.get(turn) if turn != head else self._snapshot()
                if view is None:
                    return {"expired": True}
                return dict(result, initial=True, **view)
            if session == self._session and after == self._seq:
                return None
            if session != self._session or not (max(1, self._seq-len(self._recent)) <= after < self._seq):
                return dict(result, initial=True, **self._snapshot())
            result["changes"] = [row for seq, row in self._recent if seq > after]
            return result
