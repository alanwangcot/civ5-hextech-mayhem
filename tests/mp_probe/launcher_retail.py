# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Play one prepared private DX11 seat against an SDK companion in a fresh dedicated game."""
import argparse
from collections import deque
from contextlib import ExitStack
from itertools import count
import json
import os
from pathlib import Path
from queue import Empty, Queue
import subprocess
import tempfile
from time import sleep
from threading import Thread

from launcher_live import Network, shared_opening
from launcher_live_opening import collect
from promotion_live import PromotionPlayer
from run import DLL, ROOT


class Retail(Network):
    def __init__(self, args, run, build, drift):
        profile = args.profile.resolve()
        if os.getenv("CHM_INVITE_PORT"):
            invitation = Path(os.environ["RUNTIME_DIRECTORY"]).resolve() / f"seat{args.seat}.chmjoin"
            command = ["--play-invite", invitation, profile]
        else:
            command = ["--play-server", args.host, args.unit, str(args.seat), build, profile]
        env = dict(os.environ, CHM_TEST_RETAIL_DRIVER="1")
        if drift:
            env["CHM_TEST_PICK_DRIFT"] = str(args.seat)
        self.log = run / "retail-helper.log"
        self.events = Queue()
        # Keep stdin open for launcher lifetime only. No game controls go to DX11.
        with self.log.open("wb") as log:
            self.p = subprocess.Popen([ROOT / "build/mp-session/CHM-Match-Test.exe", *command],
                                      cwd=args.game, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                      stderr=log, creationflags=subprocess.CREATE_NO_WINDOW)
        Thread(target=self.read, daemon=True).start()


def companion(game, seat, turn):
    """Yield one expected journal command per in-game callback, waiting for both receipts between clicks."""
    yield from develop(game, seat, turn)
    yield from finish_turn(game, seat, turn)


def develop(game, seat, turn):
    view = game.send(f"duel view {seat}")
    player = view["player"]
    hand = player["draft"]
    if hand and not hand["locked"]:
        slot = 2 - seat % 2
        if hand["slots"][slot-1][0] == 266:  # The AI would play the next turns
            slot = 3
        assert game.send(f"duel view hand pick {slot}")["pending"]
        yield f"duel draft {seat} pick {hand['round']} {slot} {hand['revision']}"
    settler = next((u for u in player["units"] if u["type"] == "UNIT_SETTLER"), None)
    if settler and not view["city"]:
        assert game.send(f"duel view action {settler['id']} 21")["order"]
        yield f"duel found {seat} {settler['id']} {settler['x']} {settler['y']}"
    production = game.send("duel view production")
    if production:
        priorities = ("BUILDING_MONUMENT", "BUILDING_GRANARY", "BUILDING_LIBRARY")
        buildings = [r for r in production if r["kind"] == "construct"]
        processes = [r for r in production if r["kind"] == "maintain"]
        row = next((r for name in priorities for r in buildings if r["name"] == name),
                   (buildings or processes or production)[0])
        assert game.send("duel view livepopup {city} {kind} {item}".format(**row))
        yield f"duel produce {seat} {row['city']} {row['kind']} {row['item']}"
    yield from research(game, seat, turn)
    while True:
        civic = game.send(f"duel view civic {seat}")
        if civic["options"]:
            kind, item = "policy", min(civic["options"])
        elif civic["available"]:
            kind = "branch"
            item = civic["tradition"] if civic["tradition"] >= 0 else min(civic["available"])
        else:
            break
        assert game.send(f"duel view choose {kind} {item}")
        yield f"duel policy {seat} {kind} {item}"


def research(game, seat, turn):
    while science := game.send("duel view research"):
        item = min(science)
        click = game.send(f"duel view science tree {item}")
        assert click[:4] == [turn, seat, -4, item], click
        yield f"duel research {seat} {item}" + (f" {click[4]}" if click[4] else "")


def finish_turn(game, seat, turn):
    for uid in game.send("duel view needs")["ready"]:
        click = game.send(f"duel view action {uid} 4")
        assert not click["sent"] and click["order"][:4] == [turn, seat, uid, 4], click
        x, y = click["order"][4:6]
        yield f"duel skip {seat} {uid} {x} {y}"
    while choice := game.send("duel view promotion"):
        uid, item = choice
        click = game.send(f"duel view promote {uid} {item}")
        assert click == dict(sent=0, order=[turn, seat, -20, uid, item, 0, 0, 0]), click
        yield f"duel promote {seat} {uid} {item}"
    walks = game.send("duel view needs").get("walks")
    # Units on their way go on first, as in Civ V. End Turn follows them by itself.
    if walks:
        sleep(.3)  # Civ V needs a few frames after the last order to open the button.
    if game.send("duel view endnow") != ([] if walks else [turn+1, turn, seat, 13]):
        raise RuntimeError(f"SDK seat {seat} cannot end turn {turn}. Outstanding orders {game.send('duel view needs')}")
    yield f"duel complete {seat}"


def after_walks(game, seat, turn, collect):
    """The next order, once units on their way went on and those that arrived with movement left are skipped."""
    while (command := collect()).startswith("duel resume "):
        sleep(.3)
        needs = game.send("duel view needs")
        if needs["ready"] and not needs["walks"]:
            # They ask for an order before the turn can end.
            for uid in needs["ready"]:
                assert game.send(f"duel view action {uid} 4")["order"]
                while (skipped := collect()).startswith("duel resume "):
                    pass
                assert skipped.startswith(f"duel skip {seat} {uid} "), skipped
            sleep(.3)
            game.send("duel view endnow")
    return command


def close_turn(game, seat, turn, collect):
    """finish_turn for a player whose units may still be on their way."""
    for expected in finish_turn(game, seat, turn):
        actual = after_walks(game, seat, turn, collect)
        assert actual == expected, (actual, expected)


class GameClosed(Exception):
    pass


def play(args):
    stage = args.stage.resolve()
    package = args.game / "Assets/DLC/HextechMayhem"
    baseline = json.loads((stage / "baseline.json").read_bytes())
    build = baseline["build"]
    if (not baseline["net"] or baseline["turn"] or not build.endswith("-mp-probe") or
            (package / "build-id.txt").read_text().strip() != build or
            (package / DLL.name).read_bytes() != DLL.read_bytes()):
        raise ValueError("Use a fresh multiplayer stage and the identical private gameplay DLL.")
    human, bot = args.seat, 1 - args.seat
    drift = os.environ.pop("CHM_TEST_PICK_DRIFT", None)
    if drift and drift != str(human):
        raise ValueError("CHM_TEST_PICK_DRIFT must select the DX11 seat.")
    run = Path(tempfile.mkdtemp(prefix="retail-", dir=stage))
    print(run, flush=True)
    report = dict(decisions=[], openings=[])
    pending = [deque(), deque()]
    with ExitStack() as stack:
        log = stack.enter_context((run / "events.jsonl").open("w", encoding="utf-8", buffering=1))

        def record(**event):
            print(json.dumps(event), file=log)

        links = [None, None]
        sdk = links[bot] = stack.enter_context(Network(args, stage, run / "net", bot, True))
        info = sdk.event()
        assert info["seat"] == bot and info["next"] == 1 and info["turn"] == 0 and info["build"] == build
        game = stack.enter_context(PromotionPlayer(stage.parent, DLL, run / str(bot), sdk.folder / "Match.Civ5Save",
                                          dict(CHM_TEST_LIVE_FRAMES="1"), "duel"))
        sdk.bind(game)
        assert game.send(f"duel view {bot}")["seed"] == info["seed"]
        retail = links[human] = stack.enter_context(Retail(args, run, build, drift))
        opening = retail.event()
        assert opening["seat"] == human and all(opening[k] == info[k] for k in ("room", "build", "turn", "next", "seed"))
        pid = retail.event()["bound"]
        record(retail=pid, seat=human, companion=game.p.pid, build=build)
        print("Choose Join Server in Civ V. Play your seat and close the game to finish.", flush=True)

        def next_action(actions):
            code = retail.p.poll()
            if code == 0:
                raise GameClosed
            if code is not None:
                raise RuntimeError(f"DX11 helper exited. See {retail.log}")
            return next(actions, None)

        class MatchFinished(Exception):
            pass

        def take(who):
            # Human turns and the initial menu have no fixed time limit.
            while not pending[who]:
                for seat, link in enumerate(links):
                    try:
                        raw = link.events.get(timeout=0.05)
                    except Empty:
                        if game.p.poll() is not None:
                            raise RuntimeError(f"SDK game exited. See {game.log.name}")
                        continue
                    if raw is None:
                        if seat == human and link.p.wait(timeout=15) == 0:
                            raise GameClosed
                        raise RuntimeError(f"Seat {seat} helper exited. See {link.log}")
                    event = json.loads(raw)
                    record(seat=seat, event=event)
                    if "opened" in event or "command" in event or "finished" in event:
                        pending[seat].append(event)
                    else:
                        print("Seat", seat, event, flush=True)
                        if seat == bot and "refused" in event:
                            raise RuntimeError(f"SDK input declined on turn {event['turn']}")
            return pending[who].popleft()

        def receipt(who):
            event = take(who)
            if "finished" in event:
                second = take(1-who)
                assert event == second and event["settled"] == len(report["decisions"]), (event, second)
                game_end = game.send("duel view limit")
                assert event["finished"] == game.send(f"duel view {bot}")["result"]
                record(result=event["finished"], settled=event["settled"], scores=game_end)
                print("Both seats verified the final result", event, game_end, flush=True)
                raise MatchFinished
            return event

        try:
            for turn in count():
                shared_opening(turn, receipt, report)
                record(opened=turn, both=report["openings"][-1])
                actions = companion(game, bot, turn)
                expected = next_action(actions)
                ended = set()
                while len(ended) < 2:
                    # Human commands can precede or interleave any scripted click.
                    command = collect(receipt, report)
                    record(confirmed=len(report["decisions"]), command=command)
                    if command.startswith("duel complete "):
                        ended.add(int(command.split()[-1]))
                    if command == expected:
                        expected = next_action(actions)
                assert expected is None
        except MatchFinished:
            # The player can view the victory and score screens until they quit.
            if retail.p.wait():
                raise RuntimeError(f"DX11 helper exited. See {retail.log}")
            record(closed=pid, confirmed=len(report["decisions"]))
        except GameClosed:
            record(closed=pid, confirmed=len(report["decisions"]))
            print("Civ V closed. Confirmations saved to", log.name, flush=True)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O so the game callbacks and checks execute.")
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("stage", "game", "profile"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--host", required=True)
    parser.add_argument("--unit", required=True)
    parser.add_argument("--seat", type=int, choices=(0, 1), required=True, help="Human DX11 seat")
    play(parser.parse_args())
