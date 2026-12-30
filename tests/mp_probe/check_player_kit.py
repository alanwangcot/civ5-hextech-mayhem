# Copyright (c) 2026 Alan Wang
"""Check a local player kit against normal private staging without installing or starting Civ V."""
import argparse
import filecmp
from pathlib import Path
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

from join_ui import stage
from player_kit import files, runtime_files, write_kit


def check_profile(folder, setup):
    source = folder / "Documents" / setup["SETTINGS"]
    source.mkdir(parents=True)
    graphics = b"FullScreen = 1\r\nWindowResX = 1366\r\nWindowResY = 768\r\n"
    user = b"SkipIntroVideo = 0\r\nMultiplayerQuickMovementEnabled = 0\r\nName = \xff\r\n"
    (source / "GraphicsSettingsDX11.ini").write_bytes(graphics)
    (source / "UserSettings.ini").write_bytes(user)
    (source / "Saves").mkdir()
    profile = folder / "private"
    setup["copy_profile"](source, profile)
    target = profile / "Documents" / setup["SETTINGS"]
    assert (target / "GraphicsSettingsDX11.ini").read_bytes() == graphics
    assert (target / "UserSettings.ini").read_bytes() == user.replace(b" = 0", b" = 1")
    assert not (target / "Saves").exists()
    assert (source / "UserSettings.ini").read_bytes() == user


def check_destination(folder, setup):
    # Keep these checks on a tiny fixture, away from the real Steam library.
    steam = folder / "SteamApps"
    source = steam / "common/Civ V"
    (source / "Assets/DLC/Expansion2").mkdir(parents=True)
    (source / "CivilizationV_DX11.exe").touch()
    for parent, reason in ((steam, "Steam library"), (setup["ROOT"], "extracted kit")):
        target = parent / "私人 玩家"
        try:
            setup["prepare"](source, target, False)
        except ValueError as error:
            assert reason in str(error) and not target.exists(), error
        else:
            raise AssertionError("Accepted an unsafe player folder")


def check(game, bundle, runtime):
    with TemporaryDirectory(dir=bundle.parent) as tmp:
        unpacked = Path(tmp) / "kit"
        with ZipFile(bundle) as archive:
            assert sorted(archive.namelist()) == sorted([name for name, _ in files(Path())] + list(runtime))
            archive.extractall(unpacked)
        assert (unpacked / "CHM-Setup.exe").is_file()
        assets = unpacked / "Player/HextechMayhem"
        repeated = Path(tmp) / "repeat.zip"
        write_kit(assets, repeated, runtime)
        assert filecmp.cmp(bundle, repeated, shallow=False), "Kit contents changed"
        # Check profile and destination handling without copying a game.
        with patch.dict(sys.modules), patch.object(sys, "path", [str(unpacked), *sys.path]):
            del sys.modules["join_ui"]
            setup = runpy.run_path(str(unpacked / "setup.py"))
            assert setup["KIT"] == unpacked / "Player" and setup["ROOT"] == unpacked
            check_profile(Path(tmp), setup)
            check_destination(Path(tmp), setup)

        def entries(path):
            return sorted(p.relative_to(path) for p in path.rglob("*") if p.is_file())

        skins = [None]
        eui = game / "Assets/DLC/UI_bc1"
        if eui.is_dir():
            skins.append(eui)
        for skin in skins:
            with TemporaryDirectory(dir=tmp) as a, TemporaryDirectory(dir=tmp) as b:
                original = stage(game, eui=skin, folder=Path(a))
                # Run the recipient's embedded Python against the local game.
                subprocess.run([unpacked / "Runtime/python.exe", "-I", "-B", "-X", "utf8", "-c", """
from pathlib import Path
import runpy, sys
setup = runpy.run_path("setup.py")
setup["stage"](Path(sys.argv[1]), eui=Path(sys.argv[3]) if sys.argv[3] else None, folder=Path(sys.argv[2]))
""", game, b, skin or ""], cwd=unpacked, check=True)
                installed = Path(b) / "HextechMayhem"
                paths = entries(original)
                assert paths == entries(installed), "Different file lists"
                for name in paths:
                    assert filecmp.cmp(original / name, installed / name, shallow=False), name
                print("EUI" if skin else "Stock", len(paths), "identical files")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game", required=True, type=Path)
    parser.add_argument("--runtime", required=True, type=Path, nargs=2, metavar=("PYTHON_ZIP", "NUMPY_WHEEL"))
    parser.add_argument("zip", type=Path)
    args = parser.parse_args()
    check(args.game.resolve(strict=True), args.zip.resolve(strict=True), runtime_files(args.runtime))
