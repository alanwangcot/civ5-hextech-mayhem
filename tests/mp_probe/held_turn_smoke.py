# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Hold one extra gold through End Turn with the held_turn.py host, two SDK games and the real helpers."""
import argparse
from contextlib import contextmanager
from functools import partial
import json
import os
from pathlib import Path
from queue import Queue
import socket
import subprocess
import sys
from threading import Thread
from types import SimpleNamespace

from held_turn import DRIFT
from launcher_live import play, shared_opening
from launcher_live_opening import collect
from launcher_retail import companion, develop, finish_turn
from promotion_live import PromotionPlayer


@contextmanager
def host(stage):
    with socket.create_server(("127.0.0.1", 0)) as probe:
        port = probe.getsockname()[1]
    # The host keeps 127.0.0.1 for its inner listener. Both helpers use the
    # relay on another loopback address, as they would on a private network.
    p = subprocess.Popen([sys.executable, "-B", Path(__file__).with_name("held_turn.py"), "host",
                          "--stage", stage, "--listen", "127.0.0.2", "--port", str(port)],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    lines = Queue()

    def read():
        for line in p.stdout:
            print(line, end="", flush=True)
            lines.put(line.strip())
        lines.put(None)

    def following(timeout=30):
        line = lines.get(timeout=timeout)
        if line is None:
            raise RuntimeError(f"The held-turn host stopped with {p.wait()}")
        return line

    def note(event, closing):
        while True:
            line = following()
            if line.startswith("HELD "):
                row = json.loads(line[5:])
                assert row["seat"] == 1, row
                if (row["event"], row.get("closing")) == (event, closing):
                    return row

    reader = Thread(target=read, daemon=True)
    reader.start()
    try:
        while not (line := following(180)).startswith("Accepting invitations"):
            if line.endswith(".chmjoin"):
                os.environ.update(RUNTIME_DIRECTORY=str(Path(line).parent), CHM_INVITE_PORT=str(port))
        yield note
    finally:
        p.stdin.close()
        try:
            p.wait(timeout=60)
        except subprocess.TimeoutExpired:
            p.kill()
            raise
        reader.join()
    if p.returncode:
        raise RuntimeError(f"The held-turn host failed with {p.returncode}")


def held(note, hold, games, receipt, report, outage):
    def views():
        return [game.send(f"duel view {i}") for i, game in enumerate(games)]

    def accept(expected):
        actual = collect(receipt, report)
        assert actual == expected, (actual, expected)

    for expected in companion(games[0], 0, 0):
        accept(expected)
    for expected in develop(games[1], 1, 0):
        accept(expected)

    # One more choice makes the idle helper sample the game. Wait for the
    # referee to see its own extra gold before pressing End Turn.
    hold.touch()
    orders = finish_turn(games[1], 1, 0)
    first = next(orders)
    assert first.startswith("duel skip 1 "), first
    accept(first)
    fault = note("withheld", False)
    assert fault["client"] - fault["server"] == DRIFT, fault
    for expected in orders:
        if expected == "duel complete 1":
            break  # Pressed, but the referee must not confirm it yet.
        accept(expected)

    # The first two reads are immediate. Later ones follow the three-second pulse.
    checks = [note("withheld", True) for _ in range(4)]
    for row in checks:
        assert (row["turn"], row["decision"]) == (0, len(report["decisions"])), row
        assert row["client"] - row["server"] == DRIFT, row
    blocked = views()
    assert [v["player"]["turn"] for v in blocked] == [0, 0], blocked
    assert blocked[1]["gold100"] == checks[-1]["client"], blocked[1]
    print("End Turn stayed closed through", len(checks), "withheld checks", flush=True)

    # Release only. No click, helper request or game command follows.
    hold.unlink()
    accept("duel complete 1")
    shared_opening(1, receipt, report)
    repaired, verified = note("repair sent", True), note("verified", True)
    assert repaired["turn"] == verified["turn"] == 0, (repaired, verified)
    for i, view in enumerate(views()):
        closing = [r for r in report["checks"][i] if r["closing"]]
        assert [(r["verified"], r["correction"]) for r in closing] == [(0, "treasury" if i else None)], closing
        latest = report["checks"][i][-1]
        assert latest["verified"] == 1 and not latest["closing"] and not latest["correction"], latest
        assert view["player"]["turn"] == 1 and not report["recoveries"][i]
    report["held"] = dict(fault=fault, checks=checks, repaired=repaired, verified=verified)
    print("Release alone repaired seat 1. Both original games verified turn 1", flush=True)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O so the game callbacks and checks execute.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, required=True, help="Directory printed by fresh_stage.py")
    stage = parser.parse_args().stage.resolve()
    for name in ("CHM_TEST_OUTAGE", "CHM_TEST_PICK_DRIFT"):
        os.environ.pop(name, None)
    hold = stage / "hold-seat1"
    hold.unlink(missing_ok=True)
    try:
        with host(stage) as note:
            # Afterward play() compares both open games and every decision with the referee.
            play(SimpleNamespace(stage=stage, host=None, unit=None), partial(held, note, hold),
                 PromotionPlayer, assigned=True)
    finally:
        hold.unlink(missing_ok=True)
