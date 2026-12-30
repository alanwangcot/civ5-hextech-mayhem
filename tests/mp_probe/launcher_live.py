# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Two independent SDK games and two network helpers with no gameplay input pipe."""
from contextlib import ExitStack, contextmanager
import json
import os
from pathlib import Path
from queue import Queue
import socket
import ssl
import subprocess
import tempfile
from threading import Thread
from types import SimpleNamespace

from fields import archives, clear_archives
import full_state
from link import Seat, connect, wait_until
from online import arguments
from peer import Peer
from run import DLL, ROOT


class Network:
    def __init__(self, args, stage, folder, seat, assigned=False, *, env=None):
        self.folder = folder
        folder.mkdir(exist_ok=True)
        build = json.loads((stage / "baseline.json").read_bytes())["build"]
        self.events = Queue()
        self.log = folder / "helper.log"
        launcher = ROOT / "build/mp-session/CHM-Match-Test.exe"
        settings = os.environ if env is None else env
        if settings.get("CHM_INVITE_PORT"):
            if not assigned:
                raise ValueError("Invitations require an assigned game")
            command = [launcher, "--join-invite", Path(settings["RUNTIME_DIRECTORY"]) / f"seat{seat}.chmjoin"]
        else:
            command = ([launcher, "--join-server"] if assigned else [ROOT / "build/mp-session/CHM-Network-Test.exe"])
            command.extend((args.host, args.unit, str(seat), build))
        with self.log.open("wb") as log:
            self.p = subprocess.Popen(command,
                                      cwd=folder, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                      stderr=log, creationflags=subprocess.CREATE_NO_WINDOW)
        Thread(target=self.read, daemon=True).start()

    def read(self):
        for line in self.p.stdout:
            self.events.put(line)
        self.events.put(None)

    def event(self, timeout=55):
        raw = self.events.get(timeout=timeout)
        if not raw:
            raise RuntimeError(self.log.read_text())
        return json.loads(raw)

    def __enter__(self):
        return self

    def bind(self, game):
        # Only the private launcher learns the PID of the already running
        # game. All subsequent clicks go through the in-game controls.
        pid = game.p.pid
        self.p.stdin.write(f"{pid}\n".encode("ascii"))
        self.p.stdin.flush()
        assert self.event() == {"bound": pid}

    def __exit__(self, kind, value, traceback):
        self.p.stdin.close()
        try:
            code = self.p.wait(timeout=15)
        except subprocess.TimeoutExpired:
            self.p.kill()
            self.p.wait()
            raise
        if not kind and code:
            raise RuntimeError(self.log.read_text())


@contextmanager
def observe(args, i):
    # A test-only state comparison after the helpers exit. Never command a game.
    if os.getenv("CHM_INVITE_PORT"):
        runtime = Path(os.environ["RUNTIME_DIRECTORY"])
        invite = json.loads((runtime / f"seat{i}.chmjoin").read_bytes())
        ctx = ssl.create_default_context(cafile=str(runtime / "game.crt"))
        with socket.create_connection((invite["host"], invite["port"]), timeout=10) as channel, \
                ctx.wrap_socket(channel, server_hostname=invite["host"]) as secure, secure.makefile("rwb") as io:
            io.write(json.dumps(dict(ticket=invite["ticket"])).encode() + b"\n")
            io.flush()
            seat = Seat(i, SimpleNamespace(stdin=io, stdout=io, socket=secure))
            assert seat.read() == {"seat": i}
            yield seat
    elif args.unit == "local":
        port = int(os.environ[f"CHM_TEST_LOCAL_PORT_{i}"])
        with socket.create_connection(("127.0.0.1", port), timeout=10) as channel, \
                channel.makefile("rwb") as io:
            yield Seat(i, SimpleNamespace(stdin=io, stdout=io, socket=channel))
    else:
        with connect(args.host, args.unit, i) as seat:
            yield seat


def shared_opening(turn, receipt, report):
    rows = [receipt(i) for i in report.get("players", (0, 1))]
    expected = report.get("initialSequence", 0) + len(report["decisions"])
    assert all(row.get("opened") == turn and row["settled"] == expected for row in rows), rows
    times = [row["server"] for row in rows]
    assert max(times) - min(times) <= 1.01, rows
    wait_until(max(r["deadline"] for r in rows))
    report["openings"].append(rows)
    print("Shared opening", turn, "at", round(rows[0]["server"]), flush=True)
    full_state.check(label=f"opening {turn}")


def play(args, scenario, client=Peer, *, assigned=False, network=Network, continuing=False):
    stage = args.stage.resolve()
    run = Path(tempfile.mkdtemp(prefix="live-games-", dir=stage))
    print(run, flush=True)
    outage = os.getenv("CHM_TEST_OUTAGE")
    report = dict(sessions=[], clicks=[], decisions=[], views=[], recoveries=[[], []],
                  openings=[], checks=[[], []])
    with ExitStack() as players:
        games = []
        with ExitStack() as services:
            links = [services.enter_context(network(args, stage, run / f"net{i}", i, assigned)) for i in range(2)]
            for i, link in enumerate(links):
                info = link.event()
                if continuing:
                    assert assigned and not info["completed"] and not info["held"], info
                    if not i:
                        report.update(initialSequence=info["next"] - 1, initialTurn=info["turn"])
                    assert info["next"] == report["initialSequence"] + 1 and info["turn"] == report["initialTurn"]
                else:
                    assert info["next"] == 1 and info["turn"] == 0
                assert info["seat"] == i
                save = link.folder / "Match.Civ5Save"
                env = dict(CHM_TEST_LIVE_FRAMES="1")
                if assigned:
                    assert ("CHM-" + info["room"]).encode("ascii") in save.read_bytes()
                else:
                    assert save.read_bytes() == (stage / "seed/saves/Probe.Civ5Save").read_bytes()
                    env.update(CHM_TEST_MP="1", CHM_TEST_SEAT=str(i), CHM_LIVE_SEQUENCE=str(info["next"]),
                               CHM_PROBE_GATE_PORT=str(info["port"]))
                if i == 0:
                    env["CHM_PROBE_STEP_FAULT"] = "1"
                game = players.enter_context(client(stage.parent, DLL, run / str(i), save, env, "duel"))
                games.append(game)
                if assigned:
                    link.bind(game)
                view = game.send(f"duel view {i}")
                assert view["player"]["net"] and view["player"]["build"] == info["build"]
                joined = link.event()
                assert joined["joined"] == info["next"] - 1
                if assigned:
                    assert view["seat"] == i and view["seed"] == info["seed"] and not save.exists()
                report["sessions"].append(dict(info=info, joined=joined, pid=game.p.pid))
            for key, field in (("info", "room"), ("joined", "worker")):
                assert report["sessions"][0][key][field] == report["sessions"][1][key][field]
            print("Both games registered on the same worker", joined["worker"], flush=True)
            full_state.GAMES = games

            # Only the game receives gestures. No arm call or poll drives the reply.
            def receipt(i, *, during=False, reconnect=False):
                event = links[i].event()
                while "joined" in event or "verified" in event:
                    if "joined" in event:
                        report["recoveries"][i].append(event)
                        if reconnect:
                            return event
                    else:
                        report["checks"][i].append(event)
                        print("Verified", i, event, flush=True)
                        if during and event.get("during"):
                            return event
                    event = links[i].event()
                return event

            if assigned:
                shared_opening(report.get("initialTurn", 0), receipt, report)
            scenario(games, receipt, report, outage)

        # Leave both DLLs running while independently reading back the referee.
        for i, game in enumerate(games):
            assert game.p.poll() is None and game.p.pid == report["sessions"][i]["pid"]
            view = game.send(f"duel view {i}")
            info = report["sessions"][i]["info"]
            report["views"].append(view)
            if view.get("eliminated"):
                # A game that ended in defeat has no later turns to replay.
                assert report["defeat"]["eliminated"] == i
                continue
            with observe(args, i) as channel:
                match = channel.request("catchup", room=info["room"], build=info["build"], sequence=info["next"]-1)
                assert [o["command"] for o in match["orders"]] == [
                    d["receipts"][i]["command"] for d in report["decisions"]]
                answer = channel.request("report", sequence=match["sequence"], observed=view)
                while "opens" in answer:  # This connection also hears when the turn opens
                    answer = channel.read()
                assert answer == {"matched": True}, (i, answer)
        (run / "results.json").write_text(json.dumps(report, indent=2))
        print("Original games reached their verified state", flush=True)
        full_state.finish()


def movement(games, receipt, report, outage):
    canceled = int(outage == "uncommitted")
    for n, actor in enumerate([0] * canceled + [0, 1, 0], 1):
        for game in games:
            clear_archives(game)
        options = games[actor].send("duel choices")
        if actor == 0:
            target = [7, 8 if n <= canceled + 1 else 7]
            choice = next(c for c in options if [c["toX"], c["toY"]] == target)
        else:
            choice = options[0]
            target = [choice["toX"], choice["toY"]]
        before = [g.send(f"duel view {i}") for i, g in enumerate(games)]
        click = games[actor].send(f"duel click {choice['unit']} {target[0]} {target[1]}")
        assert click == dict(order=[0, actor, choice["unit"], 0, *target, 0, 0], sent=0), click
        report["clicks"].append(click)
        if n == 1:
            assert games[actor].send(f"duel click {choice['unit']} 8 7") == click
        assert before == [g.send(f"duel view {i}") for i, g in enumerate(games)]
        receipts = [receipt(i) for i in range(2)]
        assert all(r["settled"] == n for r in receipts) and receipts[0]["command"] == receipts[1]["command"]
        command = receipts[0]["command"]
        if n <= canceled:
            assert command == "duel cancel"
            assert before == [g.send(f"duel view {i}") for i, g in enumerate(games)]
            assert not any(archives(g, i, n) for i, g in enumerate(games))
            report["decisions"].append(dict(receipts=receipts))
            print("Uncommitted input released without moving", flush=True)
            continue
        assert list(map(int, command.split()[3:8])) == click["order"][1:6], command
        telemetry = []
        for i, game in enumerate(games):
            times = game.send("duel view timing")
            event = times["dispatch"][actor]
            assert event[:6] == click["order"][:6] and not times["dispatch"][1-actor], times
            assert game.send("duel movement")["sent"] == 0
            corrections = game.send("duel view corrections")
            value = corrections[0]
            assert value["expected"] == value["after"] == int(command.split()[10])
            assert value["expected"] - value["observed"] == int(i == 0 and n == canceled + 1)
            check = archives(game, i, n)
            if i == actor:
                assert check[f"unit-{i}-{choice['unit']}.bin"]
            telemetry.append(dict(timing=times, corrections=corrections, sync=check))
        stamp = telemetry[actor]["timing"]["selection"][6]
        delays = [item["timing"]["dispatch"][actor][6] - stamp for item in telemetry]
        report["decisions"].append(dict(receipts=receipts, telemetry=telemetry, delays=delays))
        print(n, "native click", actor, target, "dispatch ms", [round(t, 2) for t in delays],
              "correction", telemetry[0]["corrections"], flush=True)

    if outage:
        for recovered in report["recoveries"]:
            assert len(recovered) == 1 and recovered[0]["joined"] == 1
        print("Both helpers rejoined at decision 1", flush=True)


if __name__ == "__main__":
    play(arguments(__doc__), movement)
