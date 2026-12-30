"""Verify queued human moves on the Standard turn-27 End Turn barrier."""
import argparse
from contextlib import ExitStack
import json
from pathlib import Path
import tempfile

from fields import archives, clear_archives
from peer import Peer
from run import DLL
from scale import advance, compare, orders_for_turn
from turn_gate import confirm


def opening(work, run, save):
    with Peer(work, DLL, run / "opening", save, dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server"), "duel") as game:
        assert game.send("state")["turn"] == 0
        for turn in range(26):
            views = [game.send(f"duel view {i}") for i in range(2)]
            commands = orders_for_turn(views, turn)
            for command in commands:
                game.duel_order(command, turn, command == commands[-1])
        return game.send("save")


def begin(game):
    state = game.send("turngate begin 28")
    if state["blocker"] == 0:
        assert game.send("turngate policy")["applied"]


def press(game):
    for _ in range(10):
        state = game.send("turngate state")
        if state["canEnd"] and state["blocker"] == -1:
            break
    else:
        raise AssertionError(state)
    held = game.send("turngate click")
    assert held["held"] == [28, 27, state["seat"], 13] and not held["sent"], held
    return held["held"]


def trial(work, run, save, seat, blocked, resolve):
    unit, waypoint, target = ((65542, [40, 41], [40, 42]), (16385, [55, 23], [55, 24]))[seat]
    with ExitStack() as stack:
        games = [stack.enter_context(Peer(work, DLL, run / role, save,
                                           dict(CHM_TEST_MP="1", CHM_TEST_SEAT=role), "auto_move"))
                 for role in ("server", "0", "1")]
        server, owner, other = games[0], games[1 + seat], games[2 - seat]

        def move():
            assert owner.send("route select")
            assert server.send("route deliver") and other.send("route deliver")

        def routes():
            return [g.send("duel view route") for g in games]

        for game in games:
            assert game.send("state")["turn"] == 26
            assert game.send(f"route setup {seat}")
            if resolve and game != server:
                assert game.send("route enable")
        move()
        advance(games, orders_for_turn(compare(games, 26), 26), 26)
        views = compare(games, 27)
        initial = routes()
        assert all(r["at"] == waypoint and r["goal"] == target and r["moves"] == 120 for r in initial)
        for game in games:
            clear_archives(game)
        if blocked:
            move()  # Another warrior uses the destination before the queued move resumes.
        for command in orders_for_turn(views, 27)[:-2]:
            for game in games:
                game.duel_order(command, 27, False)
        begin(other)
        assert confirm(other, press(other))["applied"]
        server.duel_order(f"duel complete {1-seat}", 27, False)
        assert owner.send(f"turngate remote 27 {1-seat}")["applied"]
        begin(owner)

        if resolve:
            # updateTestEndTurn requests AutoMoves before the first End Turn click.
            # The normal button stays disabled and Shift+Enter cannot bypass the hold.
            expected = [27, seat, unit, *target, 26, 0]
            for action in ("state", "force", "state"):
                state = owner.send("turngate " + action)
                held = routes()
                assert not state["canEnd"] and not state["held"] and not state["sent"], state
                assert all(r["auto"] == (expected if g == owner else []) for g, r in zip(games, held)), held
                assert held[1 + seat]["requests"] == initial[1 + seat]["requests"]
            order = held[1 + seat]["auto"]
            for field in range(len(order)):
                altered = order.copy()
                altered[field] += 1
                assert not server.send("route resume " + " ".join(map(str, altered)))
            resume = "route resume " + " ".join(map(str, order))
            for game in games:
                assert game.send(resume)
                for _ in range(2000):
                    assert game.send("duel state") == dict(turn=27, active=[True, True])
                    if not game.send("duel view route")["busy"]:
                        break
                else:
                    raise AssertionError("Queued move did not settle")
                assert not game.send(resume)
            awake = routes()
            assert all(r["at"] == (waypoint if blocked else target) and r["moves"] == (120 if blocked else 60)
                       and r["ready"] and not r["busy"] and not r["auto"] for r in awake), awake
            state = awake[1 + seat]["status"]
            assert state["blocker"] == 3 and not state["canEnd"] and not state["held"], state
            assert owner.send("route skip")  # Explicit player choice for that unit.
            assert server.send("route deliver skip") and other.send("route deliver skip")
            compare(games, 27)
            local = archives(owner, seat, 27)
            assert local[f"unit-{seat}-{unit}.bin"] and local == archives(server, seat, 27, server=True)

        pending = press(owner)
        if not resolve:
            held = routes()
            assert not any(r["auto"] for r in held)
            assert held[1 + seat]["requests"] > initial[1 + seat]["requests"]
        assert all(r["status"]["ready"] == [seat == 1, seat == 0] and not r["early"] for r in held)
        assert confirm(owner, pending)["applied"]
        assert other.send(f"turngate remote 27 {seat}")["applied"] and server.send("route complete")
        for game in games:
            assert game.send("turngate barrier 27")["applied"]
        for game in games:
            for _ in range(2000):
                state = game.send("turngate state")
                if state["turn"] == 28 and state["active"] == [True, True]:
                    break
                if state["turn"] == 27 and not state["all"]:
                    break
            else:
                raise AssertionError("Turn stalled")
        final = routes()
        assert all(not r["early"] for r in final)
        assert all(r["status"]["sent"] == 1 for r in final[1:])
        if not blocked and not resolve:
            # The engine only sends unready for its local player. The referee
            # uses active player 0, so it only reopens when seat 0 moved.
            for r in final:
                local = r["status"]["seat"] == seat
                assert r["late"] == int(local)
                assert r["status"]["turn"] == (27 if local else 28)
                assert r["moves"] == (60 if local else 120)
        else:
            assert all(not r["late"] for r in final)
            compare(games, 28)
        return dict(owner=seat, blocked=blocked, resolved=resolve, held=held, awake=awake if resolve else None,
                    final=final)


def main():
    if not __debug__:
        raise SystemExit("Run without -O so the probe assertions execute.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--save", type=Path, required=True, help="Standard turn-zero save from scale.py")
    args = parser.parse_args()
    work = args.work.resolve()
    run = Path(tempfile.mkdtemp(prefix="auto-move-", dir=work))
    print(run, flush=True)
    save = opening(work, run, args.save.resolve(strict=True))
    results = []
    for seat in (0, 1):
        for resolve in (False, True):
            for blocked in (False, True):
                results.append(trial(work, run / str(len(results)), save, seat, blocked, resolve))
                (run / "results.json").write_text(json.dumps(results, indent=2))
    print("PASS both seats, queued and blocked moves, late unready control and native AutoMoves hold")


if __name__ == "__main__":
    main()
