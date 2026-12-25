"""Build the local UI-only BNW spectator DLC without compiling a GameCore."""
import argparse
from pathlib import Path
import tempfile
import shutil
import zipfile
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
UI_FILES = (
    "CHMObserverMount.lua", "CHMObserverMount.xml", "CHMObserver.lua", "CHMObserver.xml",
    "CHMBroadcast.lua", "CHMCityPicker.lua", "CHMDirector.lua", "CHMCleanView.lua",
    "CHMObserverMap.lua", "CHMObserverData.lua", "CHMObserverAugments.lua", "CHMObserverEvents.lua",
)


def stage(game, dest):
    # A child on a small, stock XML context avoids competing with either
    # InGame.xml (CHM) or InGame.lua (EUI). The original Lua stays in place.
    game = Path(game)
    anchors = game / "Assets/UI/InGame/GenericWorldAnchor.xml"
    if not (game / "Assets/DLC/Expansion2/Expansion2.Civ5Pkg").is_file():
        raise ValueError("Brave New World is required")
    original = anchors.read_bytes()
    if original.count(b"</Context>") != 1 or b'ID="NaturalWonderStore"' not in original:
        raise ValueError(f"Unknown world-anchor XML in {anchors}")
    mount = b'<LuaContext FileName="Assets/DLC/CHMObserver/UI/CHMObserverMount" ID="CHMObserverMount"/>'
    ui = dest / "UI"
    ui.mkdir(parents=True)
    (ui / anchors.name).write_bytes(original.replace(b"</Context>", mount + b"\n</Context>"))
    for name in UI_FILES:
        shutil.copyfile(ROOT / "ui" / name, ui / name)
    for xml in ui.glob("*.xml"):
        ET.parse(xml)
    shutil.copyfile(ROOT / "packaging/CHMObserver.Civ5Pkg", dest / "CHMObserver.Civ5Pkg")
    shutil.copyfile(ROOT / "LICENSE", dest / "LICENSE")
    shutil.copyfile(ROOT / "tools/spectator/README.md", dest / "README.md")
    shutil.copytree(ROOT / "tools/spectator", dest / "Observer",
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "README.md"))


def make_package(game):
    output = ROOT / "dist"
    output.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output) as temp:
        dest = Path(temp) / "CHMObserver"
        stage(game, dest)
        archive = Path(temp) / "CHMObserver-BNW.zip"
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zf:
            for path in sorted(dest.rglob("*")):
                if path.is_file():
                    zf.write(path, path.relative_to(temp))
        final = archive.replace(output / archive.name)
    return final


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game", type=Path, required=True, help="Local BNW installation (read-only)")
    print(make_package(parser.parse_args().game))
