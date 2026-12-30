"""Check the observer DLC in a dev download or beside separate CHM builds."""
from argparse import ArgumentParser
from pathlib import Path, PurePosixPath
import xml.etree.ElementTree as ET
from zipfile import ZipFile


def check(archive, mods, game):
    bundled = archive.name.startswith("HextechMayhem-")
    core = bundled or archive.name == "CHMObserver-BNW-Core.zip"
    folder = "GameObserver" if core else "CHMObserver"
    if core:
        assert "expansion2" < folder.lower() < "hextechmayhem"
    with ZipFile(archive) as package:
        files = set(package.namelist())
        if bundled:
            assert len(files) == len(package.infolist())
            assert {name.split("/")[0] for name in files} == {"HextechMayhem", "GameObserver"}
            dev_id = package.read("HextechMayhem/build-id.txt").strip()
            assert dev_id.endswith(b"-dev")
            assert package.read("GameObserver/build-id.txt").strip() == dev_id.removesuffix(b"-dev") + b"-bnw-observer"
            assert b"ChmObserverSnapshot" in package.read("HextechMayhem/CvGameCore_Expansion2.dll")
            files = {name for name in files if name.startswith("GameObserver/")}
            mods = [archive, *mods]
        assert all(name.startswith(f"{folder}/") for name in files)
        assert not any(name.lower().endswith(".sql") for name in files)
        dlls = {n for n in files if n.lower().endswith(".dll")}
        manifest = ET.fromstring(package.read(f"{folder}/CHMObserver.Civ5Pkg"))
        assert manifest.findtext("UISkin/GameplaySkin/Directory") == "UI"
        if core:
            assert dlls == {f"{folder}/CvGameCore_Expansion2.dll"}
            assert package.read(f"{folder}/build-id.txt").strip().endswith(b"-bnw-observer")
            assert manifest.findtext("Gameplay/GameCore") == "CvGameCore_Expansion2.dll"
            assert len(manifest.find("Gameplay")) == 1
            stock = ET.parse(game / "Assets/DLC/Expansion2/Expansion2.Civ5Pkg")
            assert int(stock.findtext("Priority")) < int(manifest.findtext("Priority"))
            binary = package.read(next(iter(dlls)))
            assert b"ChmObserverLedger" in binary
            assert b"ChmObserverSnapshot" not in binary and b"ChmGetHistory" not in binary
        else:
            assert not dlls
            assert manifest.find("Gameplay") is None
        for item in ("Open Observer.cmd", "Open Broadcast.cmd", "world.py", "world.js", "cast.js", "cast.css", "worldmap.js"):
            assert f"{folder}/Observer/{item}" in files
        director = package.read(f"{folder}/UI/CHMDirector.lua")
        ui = {PurePosixPath(name).name.lower() for name in files if name.startswith(f"{folder}/UI/")}
        assert not ui.intersection({"ingame.xml", "ingame.lua", "worldview.xml"})
        assert {"chmobserver.xml", "chmobserver.lua", "chmobservermount.lua",
                "chmobserverdata.lua", "chmobserverevents.lua", "chmobservermap.lua",
                "chmobserverstates.lua", "chmobserverruins.lua", "chmobserverresources.lua",
                "chmobserveraugments.lua", "chmbroadcast.lua", "chmdirector.lua"} <= ui
        root = ET.fromstring(package.read(f"{folder}/UI/GenericWorldAnchor.xml"))
        mount = root.findall("LuaContext[@ID='CHMObserverMount']")
        assert len(mount) == 1 and mount[0].get("FileName") == f"Assets/DLC/{folder}/UI/CHMObserverMount"
        root.remove(mount[0])
        original = ET.parse(game / "Assets/UI/InGame/GenericWorldAnchor.xml").getroot()
        assert ET.tostring(root) == ET.tostring(original)
        screen = package.read(f"{folder}/UI/CHMObserver.xml")
        assert b"CHM_Interface.dds" not in screen
        tree = ET.fromstring(screen)
        restore = tree.find("./Button[@ID='Restore']")
        assert restore is not None and restore.get("Hidden") == "1" and restore.get("Anchor") == "C,T"
        assert restore.find("ShowOnMouseOver/Label[@ID='RestoreText']") is not None
        assert all(child.tag == "ShowOnMouseOver" for child in restore)
        assert tree.find(".//ReplayMap[@ID='CHMMapAtlas']") is not None
        for key in ("States", "CastStates", "StatePage", "StateRows"):
            assert tree.find(f".//*[@ID='{key}']") is not None
        assert tree.find(".//*[@ID='CastAugments']").get("Hidden") == "1"
        for element in tree.find(".//*[@ID='CHMMapPanel']").iter():
            assert "F" not in element.get("Size", "")
        eui = game / "Assets/DLC/UI_bc1"
        if eui.is_dir():
            assert ui.isdisjoint(p.name.lower() for p in eui.rglob("*") if p.is_file())
    for mod in mods:
        with ZipFile(mod) as package:
            chm = ET.fromstring(package.read("HextechMayhem/CHM.Civ5Pkg"))
            assert manifest.findtext("GUID") != chm.findtext("GUID")
            if core:
                assert int(manifest.findtext("Priority")) < int(chm.findtext("Priority"))
                assert chm.findtext("Gameplay/GameCore")
            assert ui.isdisjoint(PurePosixPath(n).name.lower() for n in package.namelist()
                                 if n.startswith("HextechMayhem/"))
            assert not any(n.startswith("HextechMayhem/Observer/") for n in package.namelist())
            root = ET.fromstring(package.read("HextechMayhem/UI/InGame.xml"))
            assert root.find("LuaContext[@ID='CHMObserver']") is None
            assert root.find("LuaContext[@ID='CHMDraft']") is not None
            dev = package.read("HextechMayhem/build-id.txt").strip().endswith(b"-dev")
            assert (root.find("LuaContext[@ID='CHMWorld']") is not None) == dev
            assert ("HextechMayhem/UI/CHMWorld.lua" in package.namelist()) == dev
            binary = package.read("HextechMayhem/CvGameCore_Expansion2.dll")
            for feature in (b"ChmWorldFrame", b"ChmWorldStats"):
                assert (feature in binary) == dev
            if dev:
                assert package.read("HextechMayhem/UI/CHMWebDirector.lua") == director
                ET.fromstring(package.read("HextechMayhem/UI/CHMWorld.xml"))
                for module in ("Data", "People", "WonderSource", "Wonders", "Diplomacy", "Alerts"):
                    assert f"HextechMayhem/UI/CHMWeb{module}.lua" in package.namelist()
            for lang in ("English", "TraditionalChinese"):
                assert f"HextechMayhem/UI/CHM_{lang}.lua" in package.namelist()
    print(f"Verified {folder} in {archive.name} and compatibility with {len(mods)} CHM build(s)")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--game", type=Path, required=True)
    parser.add_argument("observer", type=Path)
    parser.add_argument("mods", type=Path, nargs="*")
    args = parser.parse_args()
    check(args.observer, args.mods, args.game)
