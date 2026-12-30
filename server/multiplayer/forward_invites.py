# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Opt in to one transient, unprivileged TCP listener in front of a private match."""
import argparse
from pathlib import Path
import re
import stat
import subprocess

from seat_access import endpoint


def unit_name(value):
    if not re.fullmatch("chm-mp-[a-z0-9-]+", value):
        raise argparse.ArgumentTypeError("Expected a private chm-mp-* match name")
    return value


def proxy(path, address, port):
    host, kind = endpoint(address)
    if kind != "IP" or not 1 <= port <= 65535:
        raise ValueError("Specify one local IP address and a port from 1 to 65535")
    bind = f"[{host}]:{port}" if ":" in host else f"{host}:{port}"
    return ["/usr/bin/systemd-socket-activate", "--listen=" + bind,
            "/usr/lib/systemd/systemd-socket-proxyd", str(path)]


def forward(unit, address, port):
    runtime = Path("/run") / unit
    path = runtime / "game.sock"
    info = path.lstat()
    if not stat.S_ISSOCK(info.st_mode) or not info.st_uid:
        raise ValueError("Start a dedicated invitation match first")
    # Keep TLS in the coordinator. The proxy needs the socket owner's UID,
    # but no key, ticket, or access to a player's files.
    hidden = " ".join("-" + str(runtime / name) for name in
                      ("game.key", "seat0.chmjoin", "seat1.chmjoin", "duel.sqlite", "opening.Civ5Save"))
    hidden += f" -/var/lib/private/{unit} -/var/lib/{unit}"
    subprocess.run(["systemd-run", "--quiet", "--collect", "--service-type=exec",
                    "--unit=" + unit + "-forward", f"--uid={info.st_uid}", f"--gid={info.st_gid}",
                    "-p", "BindsTo=" + unit + ".service", "-p", "After=" + unit + ".service",
                    "-p", "NoNewPrivileges=yes", "-p", "PrivateTmp=yes", "-p", "ProtectSystem=strict",
                    "-p", "ProtectHome=yes", "-p", "InaccessiblePaths=" + hidden,
                    *proxy(path, address, port)], check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("unit", type=unit_name, help="Active chm-mp-* test match")
    parser.add_argument("address", help="One numeric IP address on this machine")
    parser.add_argument("port", type=int, help="Same port as the invitations")
    args = parser.parse_args()
    forward(args.unit, args.address, args.port)
