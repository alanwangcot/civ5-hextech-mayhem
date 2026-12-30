# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Start or resume an isolated two-player CHM game from its private Linux payload."""
import argparse
import json
import os
from pathlib import Path
import socket
import ssl
import subprocess
from time import monotonic, sleep

from forward_invites import forward, unit_name
from seat_access import endpoint


def ready(unit, address, host, port, storage):
    # Contact the same TLS listener as a player, without reserving a seat.
    context = ssl.create_default_context(cafile=str(storage / "game.crt"))
    deadline = monotonic() + 10
    while True:
        try:
            client = socket.create_connection((address, port), timeout=5)
            break
        except ConnectionRefusedError:
            if monotonic() >= deadline:
                raise RuntimeError(f"Check the listener with journalctl -u {unit}-forward") from None
            sleep(.1)
    with client, context.wrap_socket(client, server_hostname=host) as tls:
        tls.sendall(b"{}\n")
        with tls.makefile("rb") as response:
            if json.loads(response.readline(128)) != {"denied": True}:
                raise RuntimeError("The listener did not answer as a private invitation match")


def start(unit, address, host, port, minutes):
    payload = Path(__file__).resolve().parent
    build = (payload / "build-id.txt").read_text(encoding="ascii").strip()
    storage = Path("/var/lib") / unit
    invitations = [storage / f"seat{i}.chmjoin" for i in (0, 1)]
    for path in invitations:
        if path.exists():
            saved = json.loads(path.read_bytes())
            if (saved["build"], saved["host"], saved["port"]) != (build, host, port):
                raise ValueError("Resume with the original build, host and port or choose a new match name")
    # Fail before starting Wine if the chosen address is unavailable.
    family = socket.AF_INET6 if ":" in address else socket.AF_INET
    with socket.create_server((address, port), family=family):
        pass

    env = dict(os.environ, CHM_INVITE_HOST=host, CHM_INVITE_PORT=str(port), CHM_MATCH_MINUTES=str(minutes),
               CHM_TEST_ROOM="", CHM_TEST_OUTAGE="0", CHM_TEST_STALL="0")
    # A duplicate systemd unit fails here. Never stop a pre-existing game.
    subprocess.run(["/bin/sh", payload / "isolate.sh", unit, "--saved"], check=True, cwd=payload.parent, env=env)
    try:
        deadline = monotonic() + 90
        while not (Path("/run") / unit / "game.sock").is_socket():
            if monotonic() >= deadline or subprocess.run(["systemctl", "is-active", "--quiet", unit]).returncode:
                raise RuntimeError(f"Game failed to open. Check journalctl -u {unit}")
            sleep(.5)
        forward(unit, address, port)
        ready(unit, address, host, port, storage)
    except (Exception, KeyboardInterrupt):
        subprocess.run(["systemctl", "stop", unit])
        raise

    print(f"{unit} is accepting invitations for {build}. Session limit is {minutes} minutes.")
    print("Give each player only their own invitation.")
    for path in invitations:
        print(path)
    print(f"To pause this game run systemctl stop {unit}. Repeat the start command to resume.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("unit", type=unit_name, help="Unique chm-mp-* name to reuse for this game")
    parser.add_argument("--listen", default="127.0.0.1", help="One local IP address (default 127.0.0.1)")
    parser.add_argument("--host", help="Address used in invitations, defaults to the listening IP")
    parser.add_argument("--port", required=True, type=int)
    parser.add_argument("--minutes", type=int, default=240, help="Session lifetime in minutes (default 240)")
    args = parser.parse_args()
    try:
        address, kind = endpoint(args.listen)
        if kind != "IP" or not 1 <= args.port <= 65535 or args.minutes < 1:
            parser.error("Specify a local IP, a port from 1 to 65535 and a positive session lifetime")
        host, _ = endpoint((args.host or address).lower())
        start(args.unit, address, host, args.port, args.minutes)
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"{error}\n")
