#!/usr/bin/env python3
# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Check a release that GitHub handed over, and unpack it for chm-match to install. Runs as root.

    receive.py BOX INSTALLED FOLDER     prints the release folder and then the players' packages

The box belongs to the account that GitHub's key opens. Nothing in it is run or followed as a link.
The install files (deploy/) work as root, so a release that changes them is not taken. Install that one by hand.
"""
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tarfile
from zipfile import BadZipFile, ZipFile

LIMIT = 256 * 1024 * 1024
RELEASE = re.compile(r"chm-match-([A-Za-z0-9._-]{1,60})\.tar\.gz")
PLAYERS = re.compile(r"CHM-Match-[A-Za-z0-9._-]{1,80}-mp-probe\.zip")


def take(box, folder):
    """Copy the one file into root's own folder first, so nobody can change it after it was checked."""
    with os.fdopen(os.open(box / "release.zip", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as source, \
            (folder / "release.zip").open("wb") as copy:
        if os.fstat(source.fileno()).st_size > LIMIT:
            raise SystemExit("The release is too large.")
        shutil.copyfileobj(source, copy)
    return folder / "release.zip"


def unpack(bundle, folder):
    with ZipFile(bundle) as package:
        names = [item.filename for item in package.infolist()]
        releases, players = [n for n in names if RELEASE.fullmatch(n)], [n for n in names if PLAYERS.fullmatch(n)]
        if len(releases) != 1 or len(players) > 2 or len(set(names)) != 1 + len(players) or sum(i.file_size for i in package.infolist()) > LIMIT:
            raise SystemExit("Expected one server release and at most two players' packages.")
        for name in names:
            with package.open(name) as source, (folder / name).open("xb") as copy:
                shutil.copyfileobj(source, copy)
    name, top = RELEASE.fullmatch(releases[0])[1], releases[0].removesuffix(".tar.gz")
    with tarfile.open(folder / releases[0]) as archive:
        members = archive.getmembers()
        if sum(m.size for m in members) > LIMIT or any(
                not (m.isfile() or m.isdir()) or m.name.split("/")[0] != top or ".." in m.name.split("/") for m in members):
            raise SystemExit("The server release holds something unexpected.")
        archive.extractall(folder, members, filter="data")
    if (folder / top / "VERSION").read_text(encoding="ascii") != name:
        raise SystemExit("The release does not match its name.")
    return folder / top, [folder / n for n in sorted(players)]


def tree(folder):
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def keep_game(release, installed):
    """A release without a game of its own goes on with the installed one. Only its scripts can be newer."""
    if (release / "games/chm/build-id.txt").exists():
        return
    if json.loads((release / "games.json").read_text()) != json.loads((installed / "games.json").read_text()):
        raise SystemExit("This release was made for another installed game.")
    newer = tree(release / "games/chm") if (release / "games/chm").exists() else {}
    if any(not re.fullmatch(r"(CHM_\w+|choice_fields|[A-Za-z_]\w*)\.(py|lua|sh|txt)", name) for name in newer):
        raise SystemExit("Only scripts can be newer than the installed game.")
    shutil.rmtree(release / "games", ignore_errors=True)
    shutil.copytree(installed / "games", release / "games")
    for name, data in newer.items():
        (release / "games/chm" / name).write_bytes(data)


def main(box, installed, folder):
    release, players = unpack(take(box, folder), folder)
    ours, theirs = tree(release / "deploy"), tree(installed / "deploy")
    for files in (ours, theirs):
        files.pop("README.md", None)
    if ours != theirs:
        raise SystemExit("BY HAND: this release changes the server's install files.")
    keep_game(release, installed)
    print(release, *players, sep="\n")


if __name__ == "__main__":
    try:
        main(*map(Path, sys.argv[1:]))
    except (BadZipFile, KeyError, OSError, ValueError, tarfile.TarError) as error:
        raise SystemExit(f"{type(error).__name__}: {error}") from None
