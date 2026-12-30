# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Admit one connection per invitation to a private, already running match."""
import asyncio
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import ssl
import subprocess

import match_watch

# Time to load Civ V and join before an idle connection gives up its seat.
JOIN_SECONDS = 180
LINE = 1 << 20  # Bytes. A player with many units and cities reports them all in one line.


def endpoint(value):
    try:
        address = ipaddress.ip_address(value)
    except ValueError:
        label = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
        if (len(value) > 253 or not re.search("[a-z]", value)
                or not all(re.fullmatch(label, part) for part in value.split("."))):
            raise ValueError("Invalid invitation hostname") from None
        return value, "DNS"
    if address.version == 6 and address.ipv4_mapped:
        address = address.ipv4_mapped
    if address.is_unspecified or address.is_multicast or str(address) == "255.255.255.255" or "%" in value:
        raise ValueError("Use one unicast address for the match")
    return str(address), "IP"


def identity(runtime, host, kind, *, days=1):
    cert, key = runtime / "game.crt", runtime / "game.key"
    if not cert.exists():
        openssl = shutil.which("openssl")
        if not openssl and os.name == "nt" and (git := shutil.which("git")):
            openssl = Path(git).parents[1] / "usr/bin/openssl.exe"
        subprocess.run([openssl or "openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                        "-sha256", "-days", str(days), "-subj", "/CN=" + (host if len(host) <= 64 else "CHM"),
                        "-addext", f"subjectAltName={kind}:{host}", "-out", cert, "-keyout", key],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(cert, key)
    der = ssl.PEM_cert_to_DER_cert(cert.read_text(encoding="ascii"))
    return context, hashlib.sha256(der).hexdigest()


def invitation(path, host, port, fingerprint, build):
    # The private runtime belongs to one match and survives coordinator recovery.
    if path.exists():
        previous = json.loads(path.read_text(encoding="ascii"))
        if (previous["host"], previous["port"]) != (host, port):
            raise ValueError("The match must resume at its original invitation address")
        if (previous["certificate"], previous["build"]) != (fingerprint, build):
            raise ValueError("The saved invitation does not match the certificate or gameplay build")
        return previous["ticket"]
    ticket = secrets.token_hex(32)
    data = dict(host=host, port=port, certificate=fingerprint, ticket=ticket, build=build)
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="ascii") as f:
        json.dump(data, f, separators=(",", ":"))
    return ticket


async def authenticate(reader, tickets):
    # Limit only the introduction. Subsequent SDK reports need the normal
    # stream buffer, and an already queued game request must remain intact.
    line = bytearray()
    for _ in range(128):
        byte = await reader.readexactly(1)
        if byte == b"\n":
            request = json.loads(line.decode("ascii"))
            if isinstance(request, dict) and request.keys() == {"ticket"}:
                value = request["ticket"]
                if isinstance(value, str) and value.isascii():
                    for seat, ticket in enumerate(tickets):
                        if secrets.compare_digest(ticket, value):
                            return seat
            return None
        line.extend(byte)
    return None


async def listen(match, *, local=False):
    if not match.hosted:
        raise ValueError("Invitations require a dedicated match")
    port = int(os.environ["CHM_INVITE_PORT"])
    if not 1 <= port <= 65535:
        raise ValueError("Invalid invitation port")
    runtime = Path(os.environ["RUNTIME_DIRECTORY"])
    storage = Path(os.getenv("CHM_MATCH_DATA") or runtime)
    host, kind = endpoint(os.getenv("CHM_INVITE_HOST", "localhost").lower())
    context, fingerprint = identity(storage, host, kind, days=30 if storage != runtime else 1)
    tickets = [invitation(storage / f"seat{i}.chmjoin", host, port, fingerprint, match.build)
               for i in range(match.seats)]
    if watching := getattr(match, "watching", None):
        # The administrator's ticket opens the whole map but no seat.
        tickets.append(invitation(storage / "watch.chmjoin", host, port, fingerprint, match.build))

    async def admit(reader, writer):
        try:
            seat = await asyncio.wait_for(authenticate(reader, tickets), 5)
        except (ValueError, asyncio.IncompleteReadError, asyncio.TimeoutError, ConnectionError):
            seat = None
        if seat is None:
            writer.write(b'{"denied":true}\n')
        elif seat == match.seats:
            if len(watching.viewers) < match_watch.MOST:
                writer.write(b'{"seat":%d}\n' % match_watch.WATCHER)
                await watching.connect(reader, writer)
                return
            writer.write(b'{"busy":true}\n')
        elif seat in match.clients:
            writer.write(b'{"busy":true}\n')
        else:
            writer.write(b'{"seat":%d}\n' % seat)
            # Presence checks start when Civ V joins. If a PC is lost at the
            # menu, the proxy may never see it close. Release that seat. A
            # helper that is still running reconnects when its player joins.
            release = asyncio.get_running_loop().call_later(
                JOIN_SECONDS, lambda: seat in match.joined or writer.transport.abort())
            try:
                # Match.connect reserves the seat before its first await.
                await match.connect(seat, reader, writer)
            finally:
                release.cancel()
            return
        writer.close()

    if address := "127.0.0.1" if local else os.getenv("CHM_LISTEN"):
        return await asyncio.start_server(admit, address, port, ssl=context, ssl_handshake_timeout=5, limit=LINE)
    return await asyncio.start_unix_server(admit, runtime / "game.sock", ssl=context, ssl_handshake_timeout=5, limit=LINE)
