# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Prepare the private Windows player next to a local copy of the owner's Civ V."""
import argparse
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

# The embedded interpreter isolates imports from the working directory.
# Allow setup's own sibling modules after the bundled standard library.
if sys.flags.isolated:
    sys.path.append(str(Path(__file__).resolve().parent))

from join_ui import KIT, ROOT, stage

SETTINGS = Path("My Games/Sid Meier's Civilization 5")


def documents():
    # Ask Windows for My Documents (CSIDL_PERSONAL), including redirected folders.
    from ctypes import create_unicode_buffer, windll
    folder = create_unicode_buffer(260)
    if windll.shell32.SHGetFolderPathW(None, 5, None, 0, folder) or not folder.value:
        raise OSError("Windows could not locate your Documents folder.")
    return Path(folder.value)


def copy_profile(source, profile):
    graphics = source / "GraphicsSettingsDX11.ini"
    user = source / "UserSettings.ini"
    if not graphics.is_file() or not user.is_file():
        raise ValueError("Start Civ V in DirectX 11 once, close it and run setup again.")

    # Retain the owner's display mode and resolution. Apply the private
    # playtest preferences only to keys present in this copy of Civ V.
    data = user.read_bytes()
    for key, value in {
        b"SkipIntroVideo": b"1", b"SinglePlayerQuickMovementEnabled": b"1",
        b"MultiplayerQuickMovementEnabled": b"1", b"TutorialLevel": b"-1", b"AdvisorLevel": b"-1",
        b"DisableAdvisorSpeech": b"1", b"AdvisorBadAttackInterrupt": b"0",
        b"AdvisorCityAttackInterrupt": b"0", b"NoTileRecommendations": b"1",
    }.items():
        data = re.sub(rb"(?m)^([ \t]*" + key + rb"[ \t]*=[ \t]*)-?\d+", rb"\g<1>" + value, data)
    target = profile / "Documents" / SETTINGS
    target.mkdir(parents=True)
    shutil.copyfile(graphics, target / graphics.name)
    (target / user.name).write_bytes(data)


def copy_data(source, target, *exclude):
    options = ["/E", "/R:1", "/W:1", "/XJ", "/NFL", "/NDL", "/NJH", "/NJS", "/NP"]
    if exclude:
        options.extend(["/XD", *exclude])
    # Only add files to a new, separate game. Never mirror back or share writable files.
    result = subprocess.run(["robocopy.exe", source, target, *options])
    if result.returncode >= 8:
        raise RuntimeError(f"Could not copy {source} (robocopy {result.returncode})")


def install(source, folder):
    folder.mkdir()
    shutil.copy2(source / "CivilizationV_DX11.exe", folder)
    for library in source.glob("*.dll"):
        shutil.copy2(library, folder)
    for name in ("Locale", "Miles", "Resource", "Tutorials"):
        copy_data(source / name, folder / name)
    copy_data(source / "Assets", folder / "Assets", source / "Assets/DLC")
    for item in (source / "Assets/DLC").iterdir():
        if item.name.startswith("DLC_") or item.name in {"Expansion", "Expansion2", "Shared", "Tablet", "UI_bc1"}:
            if item.is_dir():
                copy_data(item, folder / "Assets/DLC" / item.name)


def prepare(source, home, refresh):
    source, home = source.resolve(strict=True), home.resolve()
    game, profile = home / "game", home / "profile"
    target = game / "Assets/DLC/HextechMayhem"
    if KIT.is_dir() and home.is_relative_to(ROOT):
        raise ValueError("Choose a separate player folder outside the extracted kit.")
    if any(part.lower() == "steamapps" for part in home.parts):
        raise ValueError("Choose a private folder outside the Steam library.")
    if source.is_relative_to(home) or home.is_relative_to(source):
        raise ValueError("Choose a separate folder outside the installed game.")
    if not (source / "CivilizationV_DX11.exe").is_file() or not (source / "Assets/DLC/Expansion2").is_dir():
        raise ValueError("Use a local Brave New World installation.")
    if refresh:
        if (target.resolve() != target or profile.resolve() != profile or
                not (home / "CHM-Play.exe").is_file() or not (game / "CivilizationV_DX11.exe").is_file() or
                not (target / "build-id.txt").read_text().strip().endswith("-mp-probe")):
            raise ValueError("Refresh only a prepared private player folder.")
        if (game / "Match.Civ5Save").exists() or (target / "FrontEnd/CHMJoinFile.lua").read_text().strip() != "CHMJoinFile = nil":
            raise ValueError("The last session did not close cleanly. Open an invitation in CHM-Play.exe once, "
                             "close Civ V and refresh again.")
    elif home.exists() and any(home.iterdir()):
        raise ValueError("Use a new or empty folder for the first installation. If setup was interrupted, "
                         "choose another folder or delete the unfinished one.")

    # Check the precise folder, so an unrelated launcher never becomes a target.
    if refresh:
        subprocess.run(["powershell.exe", "-NoProfile", "-Command", """
            $dir = (Get-Location).Path
            foreach ($name in 'CHM-Play.exe', 'CHM-Network.exe', 'game/CivilizationV_DX11.exe') {
                $exe = [IO.Path]::GetFullPath((Join-Path $dir $name))
                if (Get-Process -Name ([IO.Path]::GetFileNameWithoutExtension($exe)) -ErrorAction SilentlyContinue |
                    Where-Object { $_.Path -eq $exe }) { throw 'Close the private player before refreshing.' }
            }
        """], cwd=home, check=True)
    if KIT.is_dir():
        player = KIT
    else:
        player = ROOT / "build/mp-player"
        subprocess.run(["powershell.exe", "-NoProfile", "-File",
                        ROOT / "tests/mp_probe/build_launcher.ps1", "-Player"], check=True)
    home.mkdir(parents=True, exist_ok=True)
    # Check local menus and audio before copying several GiB into a new home.
    local = game if refresh else source
    eui = local / "Assets/DLC/UI_bc1"
    with TemporaryDirectory(prefix="chm-player-", dir=home) as staging:
        package = stage(local, eui=eui if eui.is_dir() else None, folder=Path(staging))
        if not refresh:
            copy_profile(documents() / SETTINGS, profile)
            install(source, game)
        shutil.copytree(package, target, dirs_exist_ok=refresh)
    for exe in ("CHM-Play.exe", "CHM-Network.exe"):
        shutil.copy2(player / exe, home)
    print(home / "CHM-Play.exe")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game", required=True, type=Path, help="Local, licensed Civ V folder (read only)")
    parser.add_argument("--home", required=True, type=Path, help="Separate private player directory")
    parser.add_argument("--refresh", action="store_true", help="Update the private launcher and mod only")
    args = parser.parse_args()
    try:
        prepare(args.game, args.home, args.refresh)
    except (OSError, ValueError) as error:
        parser.error(str(error))
