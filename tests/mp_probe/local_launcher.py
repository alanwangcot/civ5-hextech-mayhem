# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Run a private two-launcher test and its usual referee on one Windows PC."""
import argparse
import asyncio
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from uuid import uuid4

from coordinator import Match
import full_state
from peer import Peer
from run import DLL, ROOT


HERE = Path(__file__).resolve().parent


async def serve(stage, ports):
    def launch(run, scenario, save, settings):
        return Peer(stage.parent, DLL, run / "authority", save, dict(CHM_TEST_MP="1", **settings), scenario)

    sys.path.insert(0, str(ROOT / "server/multiplayer"))
    match = Match(launch, stage / "seed/saves/Probe.Civ5Save")
    listeners = []
    try:
        match.recover()
        match.watch_worker()
        states = asyncio.create_task(full_state.serve(match))
        if os.getenv("CHM_INVITE_PORT"):
            import seat_access
            listeners.append(await seat_access.listen(match, local=True))
        else:
            for seat, port in enumerate(ports):
                listener = await asyncio.start_server(
                    lambda reader, writer, i=seat: match.connect(i, reader, writer), "127.0.0.1", port, limit=1 << 20)
                listeners.append(listener)
        print("PORTS", *(s.sockets[0].getsockname()[1] for s in listeners), flush=True)
        await asyncio.to_thread(sys.stdin.readline)
        # A scripted partner can finish before the other PC's final
        # comparison. The helper closes its own connection after verification.
        if match.result:
            await asyncio.gather(*(match.clients[i].wait_closed() for i in match.watchers),
                                 return_exceptions=True)
    finally:
        for listener in listeners:
            listener.close()
            await listener.wait_closed()
        match.resources.close()
        match.log.close()


async def repeat(output):
    while line := await output.readline():
        print("Server:", line.decode().rstrip(), flush=True)


async def run(args, runtime):
    # The injected coordinator outages use os._exit(70). Keep the driver and
    # both launchers alive while a fresh process reopens this match's journal.
    env = dict(os.environ, RUNTIME_DIRECTORY=runtime, TEMP=runtime, TMP=runtime)
    # A retained match creates its room once and reads it back on restart.
    if args.dedicated and not env.get("CHM_MATCH_DATA"):
        env["CHM_TEST_ROOM"] = uuid4().hex
    ports = ["0"] * args.seats
    driver = None
    try:
        while True:
            told = None
            server = await asyncio.create_subprocess_exec(
                sys.executable, "-B", __file__, "--serve", args.stage, *ports, env=env,
                stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE)
            try:
                while line := await server.stdout.readline():
                    if line.startswith(b"PORTS "):
                        ports = line.decode().split()[1:]
                        break
                    print(line.decode().rstrip(), flush=True)
                else:
                    raise SystemExit(f"Local coordinator failed to start ({await server.wait()})")
                # What the server says later, such as why it could not repair a game, belongs in the output too.
                told = asyncio.create_task(repeat(server.stdout))
                if driver is None:
                    for seat in range(args.seats):
                        key = f"CHM_TEST_LOCAL_PORT_{seat}"
                        if env.get("CHM_INVITE_PORT"):
                            env.pop(key, None)
                        else:
                            env[key] = ports[seat]
                    driver = await asyncio.create_subprocess_exec(
                        sys.executable, "-B", HERE / (args.test + ".py"), *args.options,
                        "--stage", args.stage, "--host", "127.0.0.1", "--unit", "local", env=env)
                    done = asyncio.create_task(driver.wait())
                stopped = asyncio.create_task(server.wait())
                await asyncio.wait([done, stopped], return_when=asyncio.FIRST_COMPLETED)
                if done.done():
                    if done.result():
                        raise SystemExit(done.result())
                    if env.get("CHM_TEST_OUTAGE"):
                        raise SystemExit("The requested coordinator outage never occurred")
                    return
                if stopped.result() != 70 or not env.pop("CHM_TEST_OUTAGE", None):
                    raise SystemExit(f"Local coordinator stopped unexpectedly ({stopped.result()})")
                print("Restarting the coordinator on the same loopback ports", flush=True)
            finally:
                server.stdin.close()
                await server.wait()
                if told:
                    await told
    finally:
        if driver and driver.returncode is None:
            driver.terminate()
            await driver.wait()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, required=True, help="Directory printed by stage.py")
    parser.add_argument("--seats", type=int, choices=(2, 4, 6, 8), default=2)
    parser.add_argument("--dedicated", action="store_true", help="Start the game before either player connects")
    parser.add_argument("test", choices=sorted(p.stem for p in HERE.glob("launcher*.py")))
    parser.add_argument("options", nargs=argparse.REMAINDER, help="Additional arguments for that test")
    args = parser.parse_args()
    args.stage = args.stage.resolve()
    for path in (args.stage / "seed/saves/Probe.Civ5Save", DLL, ROOT / "build/mp-session/CHM-Match-Test.exe"):
        if not path.is_file():
            parser.error(f"Missing private test input {path}")
    with TemporaryDirectory(prefix="local-coordinator-", dir=args.stage) as runtime:
        asyncio.run(run(args, runtime))


if __name__ == "__main__":
    if sys.argv[1:2] == ["--serve"]:
        asyncio.run(serve(Path(sys.argv[2]), list(map(int, sys.argv[3:]))))
    else:
        main()
