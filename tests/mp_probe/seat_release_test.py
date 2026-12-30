# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Check that only an unjoined invitation connection gives up its seat. Loopback only, no game."""
import asyncio
import json
import os
from pathlib import Path
import socket
import ssl
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "server/multiplayer"))
import seat_access


class Match:
    hosted = "test"
    seats = 2
    build = "test-mp-probe"

    def __init__(self):
        self.clients, self.joined = {}, set()

    async def connect(self, seat, reader, writer):
        self.clients[seat] = writer
        try:
            while line := await reader.readline():
                if line == b"join\n":
                    self.joined.add(seat)
                writer.write(line)
        finally:
            self.joined.discard(seat)
            self.clients.pop(seat)
            writer.close()


async def check(runtime):
    seat_access.JOIN_SECONDS = 1
    match = Match()
    server = await seat_access.listen(match, local=True)
    context = ssl.create_default_context(cafile=str(runtime / "game.crt"))
    writers = []

    async def enter(seat):
        info = json.loads((runtime / f"seat{seat}.chmjoin").read_bytes())
        reader, writer = await asyncio.open_connection("127.0.0.1", info["port"], ssl=context,
                                                       server_hostname=info["host"], limit=1 << 20)
        writers.append(writer)
        writer.write(json.dumps({"ticket": info["ticket"]}).encode("ascii") + b"\n")
        return json.loads(await reader.readline()), reader, writer

    try:
        reply, idle, _ = await enter(0)
        assert reply == {"seat": 0}
        reply, playing, player = await enter(1)
        assert reply == {"seat": 1}
        player.write(b"join\n")
        assert await playing.readline() == b"join\n"
        assert (await enter(0))[0] == {"busy": True}

        # The idle seat closes without any action from its client.
        try:
            assert not await asyncio.wait_for(idle.read(), 5)
        except (ConnectionError, ssl.SSLError):
            pass
        assert (await enter(0))[0] == {"seat": 0}
        # Go past the joined seat's own limit before checking it.
        await asyncio.sleep(1)
        player.write(b"still here\n")
        assert await playing.readline() == b"still here\n"
        # The state of a player with many units and cities is one long line.
        player.write(b"x" * 300_000 + b"\n")
        assert len(await playing.readuntil(b"\n")) == 300_001
        assert (await enter(1))[0] == {"busy": True}
    finally:
        for writer in writers:
            writer.transport.abort()
        server.close()
        await asyncio.sleep(.1)
    print("An unjoined seat was released and reclaimed while the joined seat stayed connected and sent a long line")


if __name__ == "__main__":
    with TemporaryDirectory(prefix="chm-seat-") as folder:
        with socket.create_server(("127.0.0.1", 0)) as probe:
            port = probe.getsockname()[1]
        os.environ.update(RUNTIME_DIRECTORY=folder, CHM_INVITE_PORT=str(port), CHM_INVITE_HOST="localhost")
        os.environ.pop("CHM_MATCH_DATA", None)
        asyncio.run(asyncio.wait_for(check(Path(folder)), 30))
