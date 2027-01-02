#!/usr/bin/env python3
# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Pack one server release: website, match service, game package, pictures and install files.

    python server/deploy/bundle.py --game PATH/game.tar.gz --art FOLDER
    python server/deploy/bundle.py --keep-game FILE --art FOLDER

One game package serves CHM and plain Brave New World. Its bnw folder has the core for plain matches.

With --keep-game the server goes on with the game it has, so players download nothing. FILE holds the
builds that the server reports. Only the match scripts are taken from this commit then.

The result holds licensed game data. Keep it private and out of Git.
"""
import argparse
from io import BytesIO
import json
from pathlib import Path
import re
import subprocess
import sys
import tarfile

ROOT = Path(__file__).resolve().parents[2]


def git(*args):
    return subprocess.check_output(["git", "-C", ROOT, *args], text=True, encoding="utf-8").strip()


def scripts():
    """The match server's scripts, as tests/mp_probe/stage.py puts them beside the game."""
    sys.path.insert(0, str(ROOT / "tests/mp_probe"))
    from stage import worker_files
    return list(worker_files())


def art_files(folder):
    """Older CI art bundles predate the match report's research tab. Use the game's own technology IDs."""
    catalog = None
    db = folder.parent / "cache/Civ5DebugDatabase.db"
    languages = {"live/names-zh.json": "zh-CN", "live/names-en.json": "en"}
    for path in sorted(folder.rglob("*")):
        if not path.is_file():
            continue
        name, data = path.relative_to(folder).as_posix(), path.read_bytes()
        if name in languages and db.is_file():
            book = json.loads(data)
            if "tech" not in book["names"]:
                if catalog is None:
                    sys.path.insert(0, str(ROOT / "tools/spectator"))
                    from catalog import catalogs
                    catalog = catalogs(db)
                book["names"]["tech"] = catalog[languages[name]]["tech"]
                data = json.dumps(book, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        yield "art/" + name, data


def add_game(source, add):
    """Add one game package. Return the build of each game it can play."""
    builds = {}
    with tarfile.open(source) as package:
        for member in package:
            path = member.name.removeprefix("./")
            if member.isdir():
                continue
            if not member.isfile() or path.startswith("/") or ".." in path.split("/"):
                raise SystemExit(f"Unexpected entry {member.name}")
            data = package.extractfile(member).read()
            if path in ("build-id.txt", "bnw/build-id.txt"):
                builds["bnw" if path.startswith("bnw/") else "chm"] = data.decode("ascii").strip()
            # Openings and test baselines belong to one test, not to a release.
            if re.fullmatch(r"[^/]*\.(Civ5Save|sqlite)|baseline\.json", path):
                continue
            add(f"games/chm/{path}", data, 0o755 if path.endswith(".exe") else 0o644)
    if "chm" not in builds:
        raise SystemExit(f"{source} has no build-id.txt")
    return builds


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--game", type=Path, help="game.tar.gz from fresh_stage.py")
    source.add_argument("--keep-game", type=Path, metavar="FILE", help="JSON with the builds on the server")
    parser.add_argument("--game-key", default="", help="What the game was made from, see tools/ci_match.py")
    parser.add_argument("--art", type=Path, required=True, help="Folder from server/web/build_art.py")
    parser.add_argument("--output", type=Path, default=ROOT / "dist")
    parser.add_argument("--name", help="Release name. The default is the date and the commit")
    args = parser.parse_args()
    if git("status", "--porcelain", "--", "server", "tools/spectator"):
        parser.error("Commit the changes under server and tools/spectator first, so the release can be found again")
    name = args.name or git("log", "-1", "--format=%cd-%h", "--date=format:%Y%m%d", "--abbrev=8")
    top = f"chm-match-{name}"
    args.output.mkdir(parents=True, exist_ok=True)
    output = args.output / f"{top}.tar.gz"
    draft = output.with_suffix(".partial")
    with tarfile.open(draft, "w:gz", compresslevel=6) as release:
        def add(path, data, mode=0o644):
            info = tarfile.TarInfo(f"{top}/{path}")
            info.size, info.mode = len(data), mode
            release.addfile(info, BytesIO(data))

        # The committed files, with the line endings Linux needs on any PC.
        for path in git("ls-files", "server", "tools/spectator").splitlines():
            place = path.removeprefix("server/") if path.startswith("server/deploy/") else path
            data = subprocess.check_output(["git", "-C", ROOT, "cat-file", "blob", "HEAD:" + path])
            add(place, data, 0o755 if path.endswith("/chm-match") else 0o644)
        for path, data in art_files(args.art):
            add(path, data)
        if args.game:
            builds = add_game(args.game, add)
        else:
            builds = json.loads(args.keep_game.read_text(encoding="utf-8"))
            for path in scripts():
                add(f"games/chm/{path.name}", path.read_bytes().replace(b"\r\n", b"\n"))
        if args.game_key:
            add("GAME", args.game_key.encode("ascii"))
        add("games.json", json.dumps(builds, indent=2).encode("ascii"))
        add("VERSION", name.encode("ascii"))
    draft.replace(output)
    print(output)
    for mod in ("chm", "bnw"):
        print(f"  {mod}: {builds.get(mod, 'not in this package')}")


if __name__ == "__main__":
    main()
