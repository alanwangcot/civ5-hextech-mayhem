"""Build the local BNW spectator DLC, optionally with the standalone recording core."""
import argparse
from pathlib import Path
import tempfile
import shutil
import zipfile
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
UI_FILES = (
    "CHMObserverMount.lua", "CHMObserverMount.xml", "CHMObserver.lua", "CHMObserver.xml",
    "CHMBroadcast.lua", "CHMCastTables.lua", "CHMObserverPeople.lua", "CHMCityPicker.lua", "CHMDirector.lua", "CHMCleanView.lua",
    "CHMObserverStates.lua", "CHMObserverRuins.lua", "CHMObserverResources.lua",
    "CHMObserverYields.lua", "CHMObserverDiplomacy.lua", "CHMObserverAlerts.lua",
    "CHMObserverWonderSource.lua", "CHMObserverWonders.lua", "CHMObserverToast.lua",
    "CHMObserverMap.lua", "CHMObserverData.lua", "CHMObserverAugments.lua", "CHMObserverEvents.lua",
)


def folder_name(core):
    # BNW also resolves duplicate GameCore filenames in DLC folder order.
    # CHMObserver sorts before Expansion2 and silently loses to the retail DLL.
    return "GameObserver" if core else "CHMObserver"


def stage(game, dest, core=False):
    # A child on a small, stock XML context avoids competing with either
    # InGame.xml (CHM) or InGame.lua (EUI). The original Lua stays in place.
    game = Path(game)
    anchors = game / "Assets/UI/InGame/GenericWorldAnchor.xml"
    if not (game / "Assets/DLC/Expansion2/Expansion2.Civ5Pkg").is_file():
        raise ValueError("Brave New World is required")
    original = anchors.read_bytes()
    if original.count(b"</Context>") != 1 or b'ID="NaturalWonderStore"' not in original:
        raise ValueError(f"Unknown world-anchor XML in {anchors}")
    mount = (f'<LuaContext FileName="Assets/DLC/{folder_name(core)}/UI/CHMObserverMount" '
             'ID="CHMObserverMount"/>').encode("ascii")
    ui = dest / "UI"
    ui.mkdir(parents=True)
    (ui / anchors.name).write_bytes(original.replace(b"</Context>", mount + b"\n</Context>"))
    for name in UI_FILES:
        shutil.copyfile(ROOT / "ui" / name, ui / name)
    for xml in ui.glob("*.xml"):
        ET.parse(xml)
    package = dest / "CHMObserver.Civ5Pkg"
    shutil.copyfile(ROOT / "packaging/CHMObserver.Civ5Pkg", package)
    if core:
        build = ROOT / "build/bnw-observer"
        if not (build / "build-id.txt").read_text().strip().endswith("-bnw-observer"):
            raise ValueError("Build the standalone BNW observer core first")
        dll = "CvGameCore_Expansion2.dll"
        for name in (dll, "build-id.txt"):
            shutil.copyfile(build / name, dest / name)
        # Select the stock recorder after Expansion2 (200), before CHM (275).
        manifest = ET.parse(package)
        root = manifest.getroot()
        root.find("Priority").text = "250"
        gameplay = ET.Element("Gameplay")
        ET.SubElement(gameplay, "GameCore").text = dll
        root.insert(list(root).index(root.find("UISkin")), gameplay)
        manifest.write(package, encoding="utf-8", xml_declaration=True)
    shutil.copyfile(ROOT / "LICENSE", dest / "LICENSE")
    shutil.copyfile(ROOT / "tools/spectator/README.md", dest / "README.md")
    shutil.copytree(ROOT / "tools/spectator", dest / "Observer",
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "README.md"))


def make_package(game, core=False):
    output = ROOT / "dist"
    output.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output) as temp:
        dest = Path(temp) / folder_name(core)
        stage(game, dest, core)
        archive = Path(temp) / ("CHMObserver-BNW-Core.zip" if core else "CHMObserver-BNW.zip")
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zf:
            for path in sorted(dest.rglob("*")):
                if path.is_file():
                    zf.write(path, path.relative_to(temp))
        final = archive.replace(output / archive.name)
    return final


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game", type=Path, required=True, help="Local BNW installation (read-only)")
    parser.add_argument("--bnw-observer", action="store_true", help="Include the prebuilt BNW observer GameCore")
    args = parser.parse_args()
    print(make_package(args.game, args.bnw_observer))
