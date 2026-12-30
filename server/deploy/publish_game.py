#!/usr/bin/env python3
# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Offer one match build to players' launchers beside the normal releases.

It adds two new files, named after the build. latest.json and launcher.json,
which decide what every player receives, are never opened.
"""
import base64
from io import BytesIO
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from zipfile import ZipFile

GAME = Path("/opt/chm-match/current/games/chm")
RELEASES = Path("/srv/chm/public/chm/releases")
KEY = Path("/srv/chm/ci/signing.pem")
LIMIT = 128 * 1024 * 1024
SAME = ("build-id.txt", "CvGameCore_Expansion2.dll")


def server_game(build, game):
    # One package serves both games. Only the core for plain Brave New World is separate.
    for folder in (game, game / "bnw"):
        name = folder / "build-id.txt"
        if name.is_file() and name.read_text(encoding="ascii").strip() == build:
            return folder
    raise SystemExit(f"This server does not play {build}. Install its release first.")


def add(name, data):
    """Published names are permanent. Never replace one."""
    path = RELEASES / name
    if os.path.lexists(path):
        if path.is_symlink() or path.read_bytes() != data:
            raise SystemExit(f"{name} is already published with different contents.")
        print(name, "was already there")
        return
    # The update service's account can write in this folder too. A new random name and
    # a link that must not exist yet never follow or replace anything put there.
    number, draft = tempfile.mkstemp(dir=RELEASES, prefix=".CHM-Match-")
    try:
        with os.fdopen(number, "wb") as file:
            file.write(data)
            os.fchmod(number, 0o644)
        os.link(draft, path, follow_symlinks=False)
    finally:
        os.unlink(draft)
    print(name, "added")


def main(path, game=None):
    match = re.fullmatch(r"CHM-Match-([A-Za-z0-9._-]{1,80}-mp-probe)\.zip", path.name)
    if not match or path.stat().st_size > LIMIT:
        raise SystemExit("Give the CHM-Match-….zip from tools/match_package.py.")
    build, data = match[1], path.read_bytes()
    game = server_game(build, game or GAME)
    with ZipFile(BytesIO(data)) as package:
        if package.testzip():
            raise SystemExit("The ZIP is damaged. Copy it to the server again.")
        # Players and server must run the same game core, or every turn would differ.
        for name in SAME:
            if package.read("common/" + name).strip() != (game / name).read_bytes().strip():
                raise SystemExit(f"{name} differs from the server's own copy of {build}.")
    signature = subprocess.check_output(["openssl", "dgst", "-sha256", "-sign", KEY], input=data)
    add(path.name, data)
    add(path.stem + ".json", json.dumps(dict(buildId=build, signature=base64.b64encode(signature).decode("ascii")),
                                        separators=(",", ":")).encode("ascii"))


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3) or not sys.argv[1]:
        raise SystemExit("Give the match ZIP.")
    # A release that is not in service yet names its own game folder.
    main(*map(Path, sys.argv[1:]))
