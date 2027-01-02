# Copyright (c) 2027 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Start offline campaigns and carry a standalone Beta save into the unified game.

    py -3.12 -B tests/mp_probe/single_player_saves.py --work build/peer-test --previous dist/HextechMayhem-1.0.24.zip --unified build/mp-probe

Use the Windows SDK host described in tests/mp_probe/README.md. Supply trusted
release ZIPs or folders with the DLL, build-id.txt and matching CHM_Gameplay.sql.
With 1.0.24 as the previous build, also test restoring that release after an upgrade.
All saves come from the test itself. Neither Steam nor a server room is needed.
"""
import argparse
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from threading import Timer
from zipfile import ZipFile

from peer import Peer


def package(source, dest):
    if source.is_file():
        dest.mkdir()
        with ZipFile(source) as archive:
            root = "common/" if "common/build-id.txt" in archive.namelist() else "HextechMayhem/"
            for name in ("build-id.txt", "CHM_Gameplay.sql", "CvGameCore_Expansion2.dll"):
                (dest / name).write_bytes(archive.read(root + name))
        source = dest
    return source / "CvGameCore_Expansion2.dll", (source / "build-id.txt").read_text(encoding="ascii").strip()


def snapshot(game, build):
    state = game.send("state")
    assert not state["net"] and state["active"] and state["build"] == build, state
    # A legacy DLL lacks the probe's visible-enemy list. Compare native local data.
    return {key: state[key] for key in ("turn", "gold", "units", "draft")}


def advance(game, turn):
    state = game.send("turn")
    assert state["turn"] == turn and state["active"] and not state["net"], state


def reload_campaign(work, folder, package, saved, later, production):
    dll, build = package
    with Peer(work, dll, folder, saved, scenario="city") as game:
        # The old DLL hangs during load if the unified game writes network AI blocks.
        timeout = Timer(60, game.p.kill)
        timeout.start()
        try:
            assert snapshot(game, build) == later and game.send("city state") == production
            advance(game, 6)
        finally:
            timeout.cancel()


def exercise(work, folder, source, unified):
    dll, version = source
    target, build = unified
    # Peer defaults to one human and one AI. No forced MP type or assigned seat.
    with Peer(work, dll, folder / "start", scenario="city") as game:
        assert snapshot(game, version)["turn"] == 0
        game.send("reroll 1")
        pending = snapshot(game, version)
        card, rerolled = pending["draft"]["slots"][0]
        assert rerolled and not pending["draft"]["locked"]
        opening = folder / "opening.Civ5Save"
        copyfile(game.send("save"), opening)
        assert game.send("pick 1")["draft"]["locked"] == card
        game.send("city setup")
        for turn in range(1, 4):
            advance(game, turn)
        settled = snapshot(game, version)
        city = game.send("city state")
        assert settled["draft"]["locked"] == card and city["production100"] > 0
        campaign = game.send("save")

    # A player may save while choosing a card before founding the first city.
    with Peer(work, target, folder / "draft", opening) as game:
        assert snapshot(game, build) == pending
        assert game.send("pick 1")["draft"]["locked"] == card

    with Peer(work, target, folder / "resume", campaign, scenario="city") as game:
        assert snapshot(game, build) == settled
        assert game.send("city state") == city
        advance(game, 4)
        advance(game, 5)
        later = snapshot(game, build)
        production = game.send("city state")
        saved = game.send("save")

    reload_campaign(work, folder / "reload", unified, saved, later, production)
    print(f"{version} to {build} preserved the turn-zero draft and turn-three campaign, then reloaded and reached turn six.")
    return saved, later, production


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--previous", type=Path, required=True)
    parser.add_argument("--unified", type=Path, required=True)
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run without -O to check all assertions")
    with TemporaryDirectory(dir=args.work.resolve()) as temp:
        root = Path(temp)
        previous = package(args.previous.resolve(), root / "previous")
        current = package(args.unified.resolve(), root / "unified")
        assert previous[1] != current[1], "Supply the two distinct builds"
        for name, source in (("upgrade", previous), ("fresh", current)):
            folder = root / name
            checkpoint = exercise(args.work, folder, source, current)
            if previous[1] == "1.0.24":
                reload_campaign(args.work, folder / "rollback", previous, *checkpoint)
                print("Beta 1.0.24 also loaded the unified save and reached turn six.")
