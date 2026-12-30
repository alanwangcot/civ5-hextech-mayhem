# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Run a simultaneous contest on two assigned clients with delayed network links."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import json
import os
from random import Random
import socket
from types import SimpleNamespace

from contest_live import ContestPeer
from contest_stage import gesture
from fields import visible_archer
from launcher_live import Network, observe, play
from launcher_live_opening import collect
from link import ms, wait_until
from online import arguments
from windows import PROFILES, WINDOW, delays, midpoint


def main():
    args = arguments(__doc__)
    kind = os.environ["CHM_TEST_CONTEST"]
    assert kind in ("ruin", "upgrade", "ranged", "threshold", "shooter", "exchange")
    index = int(os.environ["CHM_TEST_PROFILE"])
    profile = PROFILES[index]
    adjacent = kind in ("threshold", "shooter") or (kind != "exchange" and bool(os.getenv("CHM_TEST_NEXT_WINDOW")))
    if kind == "shooter":
        assert profile[0] == 150, "Use profile 1 or 3 so the 16 HP archer fires first"
    up, down = delays(profile, Random(8930 + index))
    links = []

    @contextmanager
    def network(server, stage, folder, seat, assigned):
        # Both directions run independently of the game, the launcher and
        # command timestamps. Subtract the measured underlying RTT once.
        with observe(server, seat) as channel, socket.socket() as listener:
            channel.calibrate()
            listener.bind(("127.0.0.1", 0))
            listener.listen(1)
            listener.settimeout(12)
            settings = dict(os.environ, **{f"CHM_TEST_LOCAL_PORT_{seat}": str(listener.getsockname()[1])})
            endpoint = SimpleNamespace(host="127.0.0.1", unit="local")
            trace = dict(base=channel.rtt, rtt=profile[seat], up=up[seat], down=down[seat])
            links.append(trace)
            with ThreadPoolExecutor(2) as pool, Network(endpoint, stage, folder, seat, assigned, env=settings) as helper:
                client, _ = listener.accept()
                client.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)

                def uplink():
                    with client.makefile("rb") as source:
                        for raw in source:
                            start = ms()
                            msg = json.loads(raw)
                            order = msg["op"] == "submit"
                            leg = up[seat] if order else profile[seat] / 2
                            wait_until(start + leg - channel.rtt / 2)
                            if order:
                                assert "stamp" not in trace
                                trace.update(stamp=msg["stamp"], delayed=ms()-start)
                            channel.proc.stdin.write(raw)
                            channel.proc.stdin.flush()
                    if server.unit == "local":
                        channel.proc.socket.shutdown(socket.SHUT_WR)
                    else:
                        channel.proc.stdin.close()

                def downlink():
                    for raw in channel.proc.stdout:
                        start = ms()
                        decision = b'"command":"duel steps ' in raw
                        leg = down[seat] if decision else profile[seat] / 2
                        wait_until(start + leg - channel.rtt / 2)
                        client.sendall(raw)
                    client.shutdown(socket.SHUT_WR)

                tasks = [pool.submit(uplink), pool.submit(downlink)]
                yield helper
            client.close()
            for task in tasks:
                task.result()

    def contest(games, receipt, report, outage):
        before = [g.send(f"duel view {i}") for i, g in enumerate(games)]
        inputs = [gesture(kind, before, seat) for seat in (0, 1)]
        # The adjacent-window control starts the lower-ping player 20 ms
        # later. That order should arrive first but lose to the earlier click.
        deadline = sum(r["deadline"] for r in report["openings"][0]) / 2
        deadline += max(10, int((ms() - deadline) / WINDOW) + 8) * WINDOW

        def click(i):
            at = deadline + (WINDOW if adjacent and profile[i] == 50 else 0)
            first = games[i].send(f"at {at:.4f} {inputs[i]}")
            assert first["sent"] == 0 and first["order"][1] == i
            assert first == games[i].send(inputs[i])
            return first

        with ThreadPoolExecutor(2) as pool:
            report["clicks"] = list(pool.map(click, (0, 1)))
        assert [g.send(f"duel view {i}") for i, g in enumerate(games)] == before
        selections = [g.send("duel view timing")["selection"] for g in games]
        # One extra local draw after both orders have been sent. It must be
        # undone before the very first damage roll or ruin reward.
        faulty = index % 2
        extra = games[faulty].send("rng fault")
        assert extra != before[faulty]["seed"]
        assert games[faulty].send(f"duel view {faulty}") == dict(before[faulty], seed=extra)
        report["drift"] = dict(seat=faulty, seed=before[faulty]["seed"], extra=extra)

        def drift(game, owner, delta):
            hp = visible_archer(before[1-owner])["hp"]
            observed = games[game].send(f"duel hp drift {owner} {delta}")
            assert observed == hp + delta
            assert games[game].send("duel view timing")["dispatch"] == [[], []]
            report.setdefault("health_drift", []).append(dict(game=game, owner=owner, hp=hp, observed=observed))

        if kind in ("threshold", "shooter"):
            # The slower link clicked one window earlier. In the defender's
            # game, either 19 HP or a 15 HP shooter would leave it alive.
            target = profile.index(50)
            if kind == "threshold":
                drift(target, target, 1)
            else:
                drift(target, 1-target, -1)
        elif kind == "exchange":
            # Both survive. Each game has one wrong archer. Whichever fires
            # first would deal one less damage on its own client.
            drift(0, 0, -1)
            drift(1, 1, -1)

        result = collect(receipt, report).split()
        # The other order of the window gets its own decision right after.
        reply = collect(receipt, report).split()
        assert result[:2] == reply[:2] == ["duel", "steps"] and len(result) == 14, (result, reply)
        winner = int(result[3])
        if kind == "exchange":
            assert reply[2] == result[2] and len(reply) == 14, (result, reply)
            result += reply[3:]
        order = (winner, 1-winner) if kind == "exchange" else (winner,)
        for step, actor in enumerate(order):
            start = 3 + 11 * step
            assert list(map(int, result[start:start+5])) == report["clicks"][actor]["order"][1:6]
        centers = [midpoint(row["stamp"]) for row in links]
        clicks = [row[6] for row in selections]
        if adjacent:
            assert profile[winner] == 150 and centers[winner] == int(result[2]), (centers, winner)
            assert centers[1-winner] == centers[winner] + WINDOW
            assert reply[2:] == [str(int(centers[1-winner]))]
            timings, effective = [], []
        else:
            assert centers[0] == centers[1] == int(result[2]), (centers, links)
            assert kind == "exchange" or reply == result[:3], reply
            # A game reports the orders it played for its latest decision only.
            timings = [g.send("duel view timing") for g in games]
            for row in timings:
                assert not row["dispatch"][winner]
                assert row["dispatch"][1-winner][:6] == (
                    report["clicks"][1-winner]["order"][:6] if kind == "exchange" else [])
            effective = [row["dispatch"][1-winner][6] - clicks[i] for i, row in enumerate(timings)
                         if kind == "exchange"]
        if kind in ("ruin", "upgrade"):
            expected = [False, winner, winner == 0, winner == 1]
            assert all(g.send("duel view ruin") == expected for g in games)
            view = games[winner].send(f"duel view {winner}")
            if kind == "upgrade":
                upgraded, = [u for u in view["player"]["units"] if u["type"] == "UNIT_SPEARMAN"]
                assert upgraded["id"] != int(result[4]) and upgraded["moves"] == 0
            else:
                assert view["culture"] == 13
        else:
            archers = [u for i, g in enumerate(games) for u in g.send(f"duel view {i}")["player"]["units"]
                       if u["type"] == "UNIT_ARCHER"]
            if kind == "exchange":
                assert [u["hp"] for u in archers] == ([29, 46], [30, 45])[winner]
                assert all(u["xp"] == 4 for u in archers)
            else:
                survivor, = archers
                assert survivor["owner"] == winner and survivor["xp"] == 2
                assert survivor["hp"] == visible_archer(before[1-winner])["hp"]
        report.update(kind=kind, winner=winner, links=links, timings=timings, profile=profile,
                      effective_ms=effective, click_gap_ms=abs(clicks[0]-clicks[1]))
        print(kind, profile, "winner", winner, "click gap", round(report["click_gap_ms"], 2),
              "dispatch", [round(t, 2) for t in effective], flush=True)

    play(args, contest, ContestPeer, assigned=True, network=network)


if __name__ == "__main__":
    main()
