# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Two players click at random. Both games must keep accepting orders and stay the same.

python local_launcher.py --dedicated --stage STAGE launcher_live_random --seed 7 --seconds 45
With CHM_TEST_STATES=1 the server's game and both players' games are compared in full, after some steps and at each new turn.
python launcher_live_random.py --prepare STAGE ERA SALT [CARDS] prints a new stage: both players of that era (0 to 7),
with cities, armies, money and a number of random cards. The same salt gives the same position.
python launcher_live_random.py --replay STAGE MATCH SEQUENCE does it with a recorded match, played up to that order.
"""
import argparse
from collections import Counter, defaultdict, deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
import os
from pathlib import Path
from queue import Empty
import random
import sqlite3
import sys
import tempfile
import time

import full_state
from launcher_live import Network, play
from link import wait_until
from launcher_live_rules import Cable
from launcher_live_turns import Player
from run import DLL

LINKS = []
# How often each kind of order is tried, before the empty rows of the table get more.
WEIGHTS = dict(move=10, far=3, explore=8, attack=8, storm=5, ranged=6, swap=2, route=2, embark=2, disembark=2, rebase=2, sweep=1,
               airlift=1, paradrop=1, nuke=1, promote=4, build=8, panel=6, disband=1, produce=5, queue=2, buy=2, faith=2,
               plot=2, citizen=4, specialist=3, sell=1, task=1, rename=1, bombard=2, research=3, policy=3, ideology=2,
               pantheon=2, religion=3, person=3, choice=5, spy=2, steal=2, league=2, war=1, minorpeace=1, denounce=1, deal=3,
               answer=3, minor=3, trade=3, home=1, pick=6, use=4, done=3, force=1, takeback=2, wrong=3)


class RandomPlayer(Player):
    def _launch(self, args, settings):
        settings.pop("CHM_PROBE_STEP_FAULT", None)
        settings["CHM_TEST_SELECTED_CAPITAL"] = "1"
        with (self.run / "peer.lua").open("ab") as script:
            script.write(b"\n" + Path(__file__).with_name("RandomOrders.lua").read_bytes())
        super()._launch(args, settings)


class Line(Network):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        LINKS.append(self)


class Freeze(Exception):
    pass


def prepare(stage, era, salt, cards=0):
    folder = Path(tempfile.mkdtemp(prefix=f"random-{era}-{salt}-", dir=stage.parent))
    env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server", CHM_TEST_P06_FIXTURE="1")
    rng = random.Random(salt)
    with RandomPlayer(stage.parent, DLL, folder / "seed", stage / "seed/saves/Probe.Civ5Save", env, "duel") as game:
        for i in (0, 1):
            hand = game.send(f"duel view {i}")["player"]["draft"]
            game.duel_order(f"duel draft {i} pick {hand['round']} {rng.randrange(1, 4)} {hand['revision']}", 0, False)
        game.duel_order("duel prepare", 0, False)
        granted = []
        for _ in range(40 * cards):
            card = rng.randrange(1, 700)
            if len(granted) < cards and card not in granted and game.send(f"duel view grant {card} {min(era + 1, 8)}"):
                granted.append(card)
        plan = game.send(f"duel view position {era} {salt}")
        (folder / "position.json").write_text(json.dumps(dict(plan, cards=granted)))
        (folder / "baseline.json").write_text(json.dumps(game.send("state")))
        game.send("save")
    return folder


def replay(stage, match, last):
    """MATCH holds the save and the journal (Probe.Civ5Save and duel.sqlite) of a match that people played."""
    folder = Path(tempfile.mkdtemp(prefix=f"random-match-{last}-", dir=stage.parent))
    with closing(sqlite3.connect((match / "duel.sqlite").as_uri() + "?mode=ro", uri=True)) as journal:
        orders = journal.execute("select sequence, turn, command, advance, room from orders order by sequence").fetchall()
    env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server", CHM_TEST_ROOM=orders[0][4])
    with RandomPlayer(stage.parent, DLL, folder / "seed", match / "Probe.Civ5Save", env, "duel") as game:
        for sequence, turn, command, advance, _ in orders:
            if sequence > last:
                break
            game.duel_order(command, turn, bool(advance))
            while game.send("duel view units busy"):
                game.send("duel state")
        (folder / "baseline.json").write_text(json.dumps(game.send("state")))
        game.send("save")
    return folder


def options():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--stage", type=Path, required=True)
    p.add_argument("--host", required=True)
    p.add_argument("--unit", required=True)
    p.add_argument("--seed", type=int, default=random.randrange(1, 10 ** 6))
    p.add_argument("--seconds", type=float, default=45, help="Start no new step after this")
    p.add_argument("--steps", type=int, default=10 ** 6)
    p.add_argument("--only", help="Comma-separated kinds of order to try, besides what End Turn needs")
    p.add_argument("--list", help="Only these orders: \"SEAT KIND SEED\" joined by ; to wait for an answer, + not to wait, & for both at once")
    p.add_argument("--delay", type=int, nargs=2, help="Milliseconds each way between each player and the server")
    p.add_argument("--orders", type=int, default=16, help="Orders per player and turn, on average")
    args = p.parse_args()
    if args.delay is None:
        args.delay = random.Random(args.seed).choices((0, 15, 40, 90), k=2)
    return args


def wander(args):
    rng = random.Random(args.seed)
    weights = dict(WEIGHTS)
    if args.only:
        weights = {k: v for k, v in weights.items() if k in args.only.split(",")}
    table, details, reasons = defaultdict(Counter), defaultdict(Counter), defaultdict(Counter)
    last = deque(maxlen=20)

    def scenario(games, receipt, report, outage):
        pool = ThreadPoolExecutor(4)
        rows = [[], []]        # Receipts of each helper, not yet paired
        opened = [report.get("initialTurn", 0)] * 2
        begins = [0]           # When both games may play the turn
        refusals = [0, 0]
        waiting = [None, None]  # The order each player waits for
        lost = []               # Orders that nobody answered

        def take(i, event):
            if "settled" in event and "command" in event:
                rows[i].append(event)
                words = event["command"].split()
                if waiting[i] and words[1] == "steps" and len(words) == 3:
                    # The server found that no order of this window is possible any more.
                    reasons[waiting[i][0]]["server declined"] += 1
                    waiting[i] = None
                elif waiting[i] and str(i) in (words[3::11] if words[1] in ("steps", "resume") else words[2:3]):
                    waiting[i] = None
            elif "refused" in event:
                refusals[i] += 1
                reasons[waiting[i][0] if waiting[i] else "?"]["server " + str(event["refused"])] += 1
                waiting[i] = None
            elif "verified" in event:
                report["checks"][i].append(event)
                if event.get("correction"):
                    print("Correction", i, event, flush=True)
            elif "opened" in event:
                opened[i] = event["opened"]
                begins[0] = max(begins[0], event["deadline"])
            else:
                print("Event", i, event, flush=True)
                if event.get("reload"):
                    time.sleep(1)
                    raise Freeze(f"The game of player {i} has to load the match again: {event}")
                if "joined" in event:
                    report["recoveries"][i].append(event)
            while rows[0] and rows[1]:
                pair = [rows[0].pop(0), rows[1].pop(0)]
                assert pair[0]["command"] == pair[1]["command"] and pair[0]["settled"] == pair[1]["settled"], pair
                report["decisions"].append(dict(receipts=pair))
                print(f"  {pair[0]['settled']} {pair[0]['command']}", flush=True)

        def drain():
            for i, link in enumerate(LINKS):
                while True:
                    try:
                        raw = link.events.get_nowait()
                    except Empty:
                        break
                    if not raw:
                        raise Freeze(f"Helper {i} stopped: " + link.log.read_text()[-1500:])
                    take(i, json.loads(raw))

        def held():
            return list(pool.map(lambda g: g.send("duel view held"), games))

        def quiet(limit=12):
            """Wait until nobody waits for an answer. Return the state of both games."""
            start, silent = time.monotonic(), None
            while True:
                drain()
                now = held()
                drain()
                ended = [s["ended"] for s in now]
                if not any(s["order"] or s["turn"] for s in now) and not rows[0] and not rows[1]:
                    same = now[0]["at"] == now[1]["at"] == opened[0] == opened[1]
                    if same and not all(ended) and all(s["active"] or not s["alive"] for s in now):
                        # The game can be done with an order before this test has read the answer.
                        silent = silent or time.monotonic()
                        if any(waiting) and time.monotonic() - silent < 2:
                            time.sleep(.01)
                            continue
                        if begins[0]:
                            wait_until(begins[0])
                            begins[0] = 0
                        for i, (kind, r) in enumerate(w or (None, None) for w in waiting):
                            if kind:
                                # Nobody told this player why nothing happened.
                                reasons[kind]["lost"] += 1
                                lost.append(r["what"])
                                print("Lost", i, r["what"], r["order"], flush=True)
                                waiting[i] = None
                        return now
                if time.monotonic() - start > limit:
                    raise Freeze(f"No answer after {limit} s: {now}, opened {opened}, unpaired {rows}")
                time.sleep(.01)

        def same(when):
            # A difference while all games are at rest is a split, even one that nobody has noticed.
            if full_state.check(games, when):
                raise Freeze(f"The games differ {when}. See the STATE lines: server, player 0, player 1")

        def click(i, kinds, seed):
            # The first kind that this player can do now
            for kind in kinds.split():
                r = games[i].send(f"duel view random {kind} {seed}")
                if r.get("error") or r["what"] is not None:
                    break
                table[kind]["nothing to do"] += 1
            r["seat"], r["seed"], r["turn"] = i, seed, opened[i]
            return r

        def note(r):
            kind = r["as"]
            if r.get("error"):
                table[kind]["script error"] += 1
                print("Script error", r, flush=True)
                return
            if r["what"] is None:
                return
            outcome = "sent" if r["order"] else "refused here" if r["notices"] else "no effect"
            table[kind][outcome] += 1
            if r["detail"]:
                details[f"{kind} {r['detail']}"][outcome] += 1
            for reason in r["notices"]:
                reasons[kind][reason] += 1
            if r["order"] and "pending" not in r["notices"]:
                waiting[r["seat"]] = (kind, r)
            tried = r["kind"] if r["kind"] == kind else f"{r['kind']}/{kind}"
            last.append((r["seat"], r["turn"], tried, r["seed"], r["what"], outcome, r["notices"]))
            print(f"{r['seat']} t{r['turn']} {tried} {r['seed']}: {r['what']} -> {outcome} {r['order'] or ''} {r['notices'] or ''}", flush=True)

        def choose():
            tried = {k: w * (3 if not table[k]["sent"] else 1) for k, w in weights.items()}
            return " ".join(rng.choices(list(tried), list(tried.values()), k=6))

        drain()
        start, step = time.monotonic(), 0
        try:
            quiet(20)
            same("at the start")
            for step, group in enumerate(args.list.split(";") if args.list else (), 1):
                for part in group.split("+"):
                    batch = [(int(i), kind, int(seed)) for i, kind, seed in map(str.split, part.split("&"))]
                    for r in pool.map(lambda b: click(*b), batch):
                        note(r)
                quiet()
                same(f"after step {step}")
            while not args.list and time.monotonic() - start < args.seconds and step < args.steps:
                step += 1
                # One player, both at the same time, or one player twice without waiting.
                style = rng.choices(("one", "both", "twice", "double"), (5, 4, 1, 1))[0]
                seats = [0, 1] if style == "both" else [rng.randrange(2)]
                batch = [(i, choose(), rng.randrange(1, 2 ** 31 - 1)) for i in seats]
                if not rng.randrange(args.orders // 2 + 1):
                    # Finish the turn: what Civ V still asks for, then End Turn, now and then with a last order behind it.
                    turn = opened[0]
                    for _ in range(80):
                        now = quiet()
                        if opened[0] != turn:
                            break
                        for i, state in enumerate(now):
                            if state["ended"] or not state["alive"]:
                                continue
                            r = click(i, "settle", rng.randrange(1, 2 ** 31 - 1))
                            note(r)
                            if r["what"] in ("End Turn", "Shift+Enter") and not rng.randrange(3):
                                kind = rng.choice(("takeback", "takeback", "takeback", "move", "panel", "produce", "research"))
                                note(click(i, kind, rng.randrange(1, 2 ** 31 - 1)))
                    else:
                        raise Freeze(f"Turn {turn} did not end: {held()}")
                    same(f"at the start of turn {opened[0]}")
                    continue
                for r in pool.map(lambda b: click(*b), batch) if len(batch) > 1 else [click(*batch[0])]:
                    note(r)
                if style == "twice":
                    note(click(seats[0], r["kind"], r["seed"]))
                elif style == "double":
                    note(click(seats[0], choose(), rng.randrange(1, 2 ** 31 - 1)))
                quiet()
                if not rng.randrange(6):
                    same(f"after step {step}")
            quiet()
            same("at the end")
        except (Freeze, AssertionError, RuntimeError) as error:
            print(f"\nFAILED with --seed {args.seed} at step {step}, turn {opened}", flush=True)
            print(error, flush=True)
            print("Last orders:", *last, sep="\n  ", flush=True)
            print("Last decisions:", *[d["receipts"][0]["command"][:200] for d in report["decisions"][-12:]], sep="\n  ", flush=True)
            for link in LINKS:
                print(link.folder.name, link.log.read_text()[-1500:], flush=True)
            summary(step)
            try:
                full_state.check(games, "after the failure", 1)
            except Exception as problem:  # A game that has ended can't answer.
                print("No state after the failure:", repr(problem)[:300], flush=True)
            raise error
        summary(step)
        for link in LINKS:
            noise = [line for line in link.log.read_text().splitlines() if "nresolved" in line]
            assert not noise, noise[:5]
        assert not lost, f"{len(lost)} orders vanished: {lost[:5]}"

    def summary(step):
        names = ("sent", "refused here", "no effect", "nothing to do", "script error")
        print(f"\nSeed {args.seed}, delay {args.delay}, {step} steps\n{'order':<12}" + "".join(f"{n:>15}" for n in names))
        for kind in WEIGHTS | table:
            print(f"{kind:<12}" + "".join(f"{table[kind][n] or '-':>15}" for n in names),
                  " ".join(f"{k}:{v}" for k, v in reasons[kind].items()))
        for key in sorted(details):
            print("  ", key, dict(details[key]))
        print(flush=True)

    return scenario


if __name__ == "__main__":
    if sys.argv[1:2] == ["--prepare"]:
        print(prepare(Path(sys.argv[2]).resolve(), *map(int, sys.argv[3:])))
    elif sys.argv[1:2] == ["--replay"]:
        print(replay(Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve(), int(sys.argv[4])))
    else:
        chosen = options()
        print("Seed", chosen.seed, "delay", chosen.delay, flush=True)
        cables = []
        for i, delay in enumerate(chosen.delay):
            key = f"CHM_TEST_LOCAL_PORT_{i}"
            cables.append(Cable(int(os.environ[key]), delay / 1000))
            os.environ[key] = str(cables[i].listener.getsockname()[1])
        turn = json.loads((chosen.stage / "baseline.json").read_bytes())["turn"]
        play(chosen, wander(chosen), RandomPlayer, assigned=True, network=Line, continuing=turn > 0)
