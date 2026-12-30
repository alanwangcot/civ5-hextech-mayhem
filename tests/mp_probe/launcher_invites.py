# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Check admission and reconnect through a local dedicated invitation listener."""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import socket
import ssl
import subprocess
from tempfile import TemporaryDirectory

from run import ROOT


def check(runtime):
    context = ssl.create_default_context(cafile=str(runtime / "game.crt"))
    seats = [json.loads((runtime / f"seat{i}.chmjoin").read_bytes()) for i in (0, 1)]
    assert seats[0]["ticket"] != seats[1]["ticket"]

    @contextmanager
    def join(slot, expected, intro=None):
        info = seats[slot]
        if intro is None:
            intro = json.dumps({"ticket": info["ticket"]}).encode("ascii") + b"\n"
        with socket.create_connection(("127.0.0.1", info["port"]), 8) as raw:
            with context.wrap_socket(raw, server_hostname=info["host"]) as client:
                assert hashlib.sha256(client.getpeercert(True)).hexdigest() == info["certificate"]
                with client.makefile("rb") as reply:
                    client.sendall(intro)
                    assert json.loads(reply.readline()) == expected
                    if "seat" in expected:
                        client.sendall(b'{"op":"time"}\n')
                        assert json.loads(reply.readline())["seat"] == slot
                    else:
                        assert not reply.read(1)
                    yield
                    if "seat" in expected:
                        client.unwrap().close()

    def refuse(info):
        # Exercise the real helper. No save or invitation may escape a failed join.
        with TemporaryDirectory(dir=runtime) as directory:
            result = subprocess.run([ROOT / "build/mp-session/CHM-Network-Test.exe", "--invite"],
                                    input=json.dumps(info) + "\n", cwd=directory, timeout=18,
                                    capture_output=True, text=True, creationflags=subprocess.CREATE_NO_WINDOW)
            assert result.returncode and not result.stdout
            assert not (Path(directory) / "Match.Civ5Save").exists()
            assert all(i["ticket"] not in result.stderr for i in seats)
            assert info["ticket"] not in result.stderr
            return result.stderr

    assert "Invalid CHM match invitation" in refuse(dict(seats[0], port=0))
    assert "AuthenticationException" in refuse(dict(seats[0], certificate="0" * 64))
    assert "did not grant access" in refuse(dict(seats[0], ticket="1" * 64))
    assert "No running game" in refuse(dict(seats[0], build="different-mp-probe"))

    for bad in (b'{"ticket":"invalid"}\n', b" " * 128,
                json.dumps(dict(ticket=seats[1]["ticket"], seat=0)).encode("ascii") + b"\n"):
        with join(0, {"denied": True}, bad):
            pass
    with join(1, {"seat": 1}):
        assert "already connected" in refuse(seats[1])
        with join(0, {"seat": 0}), join(0, {"busy": True}):
            pass
        with join(0, {"seat": 0}), join(1, {"busy": True}):
            pass
    print("Both invitations admitted their own seat, rejected invalid and duplicate joins and allowed return")


if __name__ == "__main__":
    check(Path(os.environ["RUNTIME_DIRECTORY"]))
