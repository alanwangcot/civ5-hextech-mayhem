# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Compare everything the server's game and the players' games know, after every order of a live test.

Set CHM_TEST_STATES=1 and run any launcher_live_* test through local_launcher.py. Each new difference is
printed once as STATE LABEL SECTION FIELD SERVER PLAYER0 PLAYER1, and the test fails at its end (not with "log").
A scenario can also call check(games, label) itself. Without the variable nothing here runs.
"""
import asyncio
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
from time import monotonic, sleep

ON = os.getenv("CHM_TEST_STATES")
GAMES, SEEN, FOUND, ASKED = [], set(), [], 0


def flat(state):
    return {(section, field): value for section, fields in state.items() for field, value in fields.items()}


async def serve(match):
    """Beside the coordinator: answer the test's questions about the server's own game."""
    if not ON:
        return
    folder = Path(os.environ["RUNTIME_DIRECTORY"])
    while True:
        await asyncio.sleep(.02)
        ask = folder / "state.ask"
        if ask.exists() and match.game and match.window is None:
            n = int(ask.read_text())  # The test counts, as this server may restart in between.
            ask.unlink()
            answer = dict(sequence=match.sequence, state=match.game.send("duel view everything"))
            (folder / "state.new").write_text(json.dumps(answer))
            (folder / f"state-{n-1}.json").unlink(missing_ok=True)
            (folder / "state.new").replace(folder / f"state-{n}.json")


def server():
    global ASKED
    ASKED += 1
    folder = Path(os.environ["RUNTIME_DIRECTORY"])
    answer = folder / f"state-{ASKED}.json"
    (folder / "state.next").write_text(str(ASKED))
    (folder / "state.next").replace(folder / "state.ask")
    end = monotonic() + 20
    while not answer.exists():
        assert monotonic() < end, "The server's game did not answer"
        sleep(.02)
    return json.loads(answer.read_text())


def check(games=None, label="", seconds=3):
    """Every game must agree within a few seconds, once units have stopped moving."""
    games = [game for game in games or GAMES if game and game.p.poll() is None]  # Someone may have left.
    if not ON or not games:
        return []
    start = monotonic()
    end = start + seconds
    while True:
        # A frame that passes between two reads can only settle a move, never start one.
        with ThreadPoolExecutor() as pool:
            tasks = [pool.submit(server), *(pool.submit(game.send, "duel view everything") for game in games)]
            reads = [task.result() for task in tasks]
        reads = [flat(reads[0]["state"]), *map(flat, reads[1:])]
        keys = {key for read in reads for key in read}
        rows = [(key, [read.get(key, 0) for read in reads]) for key in keys if len({str(read.get(key, 0)) for read in reads}) > 1]
        if all(row[0] in SEEN for row in rows) or monotonic() > end:
            break
        sleep(.2)
    new = sorted(row for row in rows if row[0] not in SEEN)
    for (section, field), values in new[:60]:
        print("STATE", label, "|", section, "|", field, "|", *values, flush=True)
    if len(new) > 60:
        print("STATE", label, "|", len(new) - 60, "more", flush=True)
    SEEN.update(key for key, _ in new)
    FOUND.extend(new)
    if not new:
        print("Same state", label, len(keys), "values", len(rows), "known differences", round(monotonic() - start, 1), "s", flush=True)
    return new


def finish():
    assert ON == "log" or not FOUND, f"{len(FOUND)} differences between the games"
