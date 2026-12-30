#!/usr/bin/env python3
# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Unpack a private Wine 11 for the match service. The system's packages stay as they are.

    wine.py DOWNLOADS TARGET

Missing packages are downloaded to DOWNLOADS. Each must match its checksum below.
If a download fails, put the file there by hand and run this again.
"""
import hashlib
from pathlib import Path
import shutil
import sys
import tarfile
from urllib.request import urlopen

WINE = "https://dl.winehq.org/wine-builds/debian/pool/main/w/wine/"
PACKAGES = (
    (WINE + "wine-stable_11.0.0.0~bookworm-1_amd64.deb", "9d7d50a25006af1793901369bb2119d5810389c0cb74c56142b27de44135835d"),
    (WINE + "wine-stable-amd64_11.0.0.0~bookworm-1_amd64.deb", "e9c3d15171cd8d3bb164d742cdab7af43c0159dd8a91cd7ef237c7e5c8259675"),
    (WINE + "wine-stable-i386_11.0.0.0~bookworm-1_i386.deb", "aec8a5d52308813118cab9ce4b3d34cd287dc13ff208571821c5320157c27421"),
    ("https://deb.debian.org/debian/pool/main/libu/libunwind/libunwind8_1.6.2-3_amd64.deb",
     "7b297868682836e4c87be349f17e4a56bc287586e3576503e84a5cb5485ce925"),
)
# WINEARCH=wow64 runs the 32-bit game core without 32-bit Linux libraries.
ENV = """PATH=/opt/chm-match/wine/opt/wine-stable/bin:/usr/local/bin:/usr/bin:/bin
LD_LIBRARY_PATH=/opt/chm-match/wine/lib
WINEARCH=wow64
"""


def fetch(folder, url, expected):
    path = folder / url.rsplit("/", 1)[1]
    if not path.exists():
        print("Downloading", path.name, flush=True)
        draft = path.with_name(path.name + ".partial")
        with urlopen(url, timeout=60) as source, draft.open("wb") as copy:
            shutil.copyfileobj(source, copy)
        draft.replace(path)
    with path.open("rb") as file:
        if hashlib.file_digest(file, "sha256").hexdigest() != expected:
            raise SystemExit(f"{path} does not match its checksum. Move it away and try again.")
    return path


def contents(deb):
    """Go to the file archive inside a Debian package."""
    deb.seek(8)
    while header := deb.read(60):
        if header.startswith(b"data.tar"):
            return tarfile.open(fileobj=deb, mode="r|*")
        size = int(header[48:58])
        deb.seek(size + size % 2, 1)
    raise SystemExit("Unrecognized package")


def place(name):
    """Where a packaged file goes. None leaves it out."""
    name = name.removeprefix("./")
    if name.startswith("opt/wine-stable/"):
        # Import libraries are for compilers. The 32-bit Linux half is unused.
        return None if name.endswith(".a") or "/i386-unix/" in name or "/share/man/" in name else name
    if "/libunwind" in name and ".so.8" in name:
        return "lib/" + name.rsplit("/", 1)[1]
    return "licenses/" + name.split("/doc/")[1] if "/doc/" in name and "README-" not in name else None


def main(downloads, target):
    downloads.mkdir(parents=True, exist_ok=True)
    files = [fetch(downloads, *package) for package in PACKAGES]
    target.mkdir()
    for path in files:
        print("Unpacking", path.name, flush=True)
        with path.open("rb") as deb, contents(deb) as package:
            for member in package:
                if (name := place(member.name)) and not member.isdir():
                    member.name = name
                    package.extract(member, target, set_attrs=member.isfile(), numeric_owner=True, filter="tar")
    (target / "env").write_text(ENV, encoding="ascii")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    main(Path(sys.argv[1]), Path(sys.argv[2]))
