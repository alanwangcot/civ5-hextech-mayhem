"""Exercise native End Turn input and approval while the game runs idle frames."""
import argparse
from contextlib import ExitStack
import json
from pathlib import Path
import select
import socket
import struct
import tempfile
import time

from fields import archives, clear_archives
from peer import Peer
from run import DLL


def status(game):
    # Unlike probes that run an extra Update, this read only observes the game.
    return game.send("duel view turngate")


def wait_for(game, predicate):
    until = time.monotonic() + 5
    while time.monotonic() < until:
        phase = status(game)
        if predicate(phase):
            return phase
        time.sleep(.02)
    raise AssertionError(phase)


def pair(work, run, save, automatic):
    with ExitStack() as stack:
        def launch(seat, **settings):
            env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT=str(seat), **settings)
            return stack.enter_context(Peer(work, DLL, run / str(seat), save, env, "duel"))

        referee = launch("server")
        sockets, games = [], []
        for i in range(2):
            link = stack.enter_context(socket.socket(socket.AF_INET, socket.SOCK_DGRAM))
            link.bind(("127.0.0.1", 0))
            link.settimeout(3)
            sockets.append(link)
            options = dict(CHM_TEST_LIVE_FRAMES="1", CHM_PROBE_TURN_PORT=str(link.getsockname()[1]))
            if automatic:
                options["CHM_TEST_AUTO_END_TURN"] = ("ready", "moved")[i]
            games.append(launch(i, **options))

        drafts = [game.send("state")["draft"] for game in games]
        referee.send("state")
        for game in [referee, *games]:
            clear_archives(game)
            if not automatic:
                game.send("duel prepare")
                if game != referee:
                    for action in ("click", "force"):
                        blocked = game.send("turngate " + action)
                        assert blocked["canEnd"] and not blocked["sent"] and not blocked["held"]
            for seat, draft in enumerate(drafts):
                game.send(f"duel draft {seat} pick {draft['round']} 2 {draft['revision']}")
            if automatic:
                game.send("duel prepare")

        approvals, samples = [], []
        for i, (game, link) in enumerate(zip(games, sockets)):
            if not automatic:
                game.send("turngate " + ("click", "force")[i])
            message, endpoint = link.recvfrom(64)
            order = list(struct.unpack("<4i", message))
            assert order == [1, 0, i, 13 if automatic or not i else 15], order
            before = status(game)
            assert before["held"] == order and not before["sent"] and not any(before["ready"]), before
            for field in range(4):
                stale = order.copy()
                stale[field] += 1
                link.sendto(struct.pack("<4i", *stale), endpoint)
            sample = archives(game, i, 1)
            assert sample == archives(referee, i, 1, server=True), (i, sample.keys())
            assert {key.split("-")[0] for key in sample} == {"unit", "city"}
            approvals.append((message, endpoint))
            samples.append({key: len(data) // 2 for key, data in sample.items()})

        # No command input while the gate receives invalid decisions, then
        # releases the original control through a subsequent game update.
        assert not select.select(sockets, [], [], .2)[0]
        for game, link, approval in zip(games, sockets, approvals):
            assert status(game)["held"] == list(struct.unpack("<4i", approval[0]))
            link.sendto(*approval)
            link.sendto(*approval)
        for i, game in enumerate(games):
            sent = wait_for(game, lambda p: p["sent"])
            assert sent["sent"] == 1 and not sent["held"] and not sent["all"], sent
            assert sent["ready"] == [i == 0, i == 1], sent
            assert not archives(game, i, 2)
            assert game.send(f"turngate remote 0 {1-i}")["applied"]
            assert game.send("turngate barrier 0")["applied"]
        after = []
        for game, link, approval in zip(games, sockets, approvals):
            wait_for(game, lambda p: p["turn"] == 1 and all(p["active"]))
            link.sendto(*approval)
        assert not select.select(sockets, [], [], .25)[0], [status(game) for game in games]
        for game in games:
            phase = status(game)
            assert phase["turn"] == 1 and phase["sent"] == 1 and not phase["held"] and not phase["canEnd"], phase
            after.append(phase)
        return dict(held=[struct.unpack("<4i", item[0]) for item in approvals], sync_bytes=samples, after=after)


def main():
    if not __debug__:
        raise SystemExit("Run without -O so the probe assertions execute.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--save", type=Path, required=True)
    args = parser.parse_args()
    work, save = args.work.resolve(), args.save.resolve(strict=True)
    run = Path(tempfile.mkdtemp(prefix="turn-relay-", dir=work))
    print(run, flush=True)
    for name in ("automatic", "manual"):
        result = pair(work, run / name, save, name == "automatic")
        (run / (name + ".json")).write_text(json.dumps(result, indent=2))
        print("PASS", name, result["held"], flush=True)


if __name__ == "__main__":
    main()
