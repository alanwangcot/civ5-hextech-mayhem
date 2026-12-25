"""Check a local spectator archive alone and beside one or more CHM builds."""
from argparse import ArgumentParser
from pathlib import Path, PurePosixPath
import xml.etree.ElementTree as ET
from zipfile import ZipFile


def check(archive, mods, game):
    with ZipFile(archive) as package:
        files = set(package.namelist())
        assert all(name.startswith("CHMObserver/") for name in files)
        assert not any(name.lower().endswith((".dll", ".sql")) for name in files)
        manifest = ET.fromstring(package.read("CHMObserver/CHMObserver.Civ5Pkg"))
        assert manifest.findtext("UISkin/GameplaySkin/Directory") == "UI"
        assert manifest.find("Gameplay") is None
        assert "CHMObserver/Observer/Open Observer.cmd" in files
        ui = {PurePosixPath(name).name.lower() for name in files if name.startswith("CHMObserver/UI/")}
        assert not ui.intersection({"ingame.xml", "ingame.lua", "worldview.xml"})
        assert {"chmobserver.xml", "chmobserver.lua", "chmobservermount.lua",
                "chmobserverdata.lua", "chmobserverevents.lua", "chmobservermap.lua",
                "chmobserveraugments.lua", "chmbroadcast.lua"} <= ui
        root = ET.fromstring(package.read("CHMObserver/UI/GenericWorldAnchor.xml"))
        mount = root.findall("LuaContext[@ID='CHMObserverMount']")
        assert len(mount) == 1 and mount[0].get("FileName") == "Assets/DLC/CHMObserver/UI/CHMObserverMount"
        root.remove(mount[0])
        original = ET.parse(game / "Assets/UI/InGame/GenericWorldAnchor.xml").getroot()
        assert ET.tostring(root) == ET.tostring(original)
        screen = package.read("CHMObserver/UI/CHMObserver.xml")
        assert b"CHM_Interface.dds" not in screen
        tree = ET.fromstring(screen)
        assert tree.find(".//ReplayMap[@ID='CHMMapAtlas']") is not None
        assert tree.find(".//*[@ID='CastAugments']").get("Hidden") == "1"
        for element in tree.find(".//*[@ID='CHMMapPanel']").iter():
            assert "F" not in element.get("Size", "")
        eui = game / "Assets/DLC/UI_bc1"
        if eui.is_dir():
            assert ui.isdisjoint(p.name.lower() for p in eui.rglob("*") if p.is_file())
    for mod in mods:
        with ZipFile(mod) as package:
            assert manifest.findtext("GUID") != ET.fromstring(package.read("HextechMayhem/CHM.Civ5Pkg")).findtext("GUID")
            assert ui.isdisjoint(PurePosixPath(n).name.lower() for n in package.namelist())
            assert not any(n.startswith("HextechMayhem/Observer/") for n in package.namelist())
            root = ET.fromstring(package.read("HextechMayhem/UI/InGame.xml"))
            assert root.find("LuaContext[@ID='CHMObserver']") is None
            assert root.find("LuaContext[@ID='CHMDraft']") is not None
            for lang in ("English", "TraditionalChinese"):
                assert f"HextechMayhem/UI/CHM_{lang}.lua" in package.namelist()
    print("BNW observer-only package and", len(mods), "independent gameplay packages passed")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--game", type=Path, required=True)
    parser.add_argument("observer", type=Path)
    parser.add_argument("mods", type=Path, nargs="*")
    args = parser.parse_args()
    check(args.observer, args.mods, args.game)
