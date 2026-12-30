# Copyright (c) 2026 Alan Wang
"""Run one staged CHM menu on the headless host with stand-ins for the retail controls."""
import argparse
import json
import shutil
from pathlib import Path
import tempfile
import xml.etree.ElementTree as ET

from peer import Peer


def stage_menu(base, game, package, eui_root=None):
    # Never put probe files in the installation or change the base replica.
    shutil.copytree(base, game)
    dlc = game / "Assets/DLC"

    def stage(folder, name):
        for f in folder.rglob("*"):
            if f.suffix.lower() in (".lua", ".xml", ".civ5pkg"):
                target = dlc / name / f.relative_to(folder)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(f, target)
    stage(package, "HextechMayhem")
    # CHM.Civ5Pkg, or BNWMatch.Civ5Pkg without any CHM rules beside it.
    manifest, = package.glob("*.Civ5Pkg")
    core = ET.parse(manifest).findtext("Gameplay/GameCore")
    assert core == "CvGameCore_Expansion2.dll"
    for path in (package / core, *package.glob("CHM_Gameplay.sql"), package / "build-id.txt"):
        shutil.copyfile(path, dlc / "HextechMayhem" / path.name)
    if eui_root:
        stage(eui_root, "UI_bc1")
    return dlc / "HextechMayhem"


def mount_menu(run, args, settings, package, eui_root=None, *, game=None):
    index = args.index("--game-dir") + 1
    if game is None:
        game = run / "game"
        package = stage_menu(args[index], game, package, eui_root)
    # The DLL opens stock and EUI renderer scripts relative to the executable.
    # CHM_Gameplay.sql resolves relative to the DLL, as in the retail layout.
    args[index] = game
    args[0] = shutil.copyfile(args[0], game / Path(args[0]).name)
    args[args.index("--dll") + 1] = package / "CvGameCore_Expansion2.dll"
    settings["CHM_TEST_MENU"] = "MultiplayerSelect" if (package / "FrontEnd/MultiplayerSelect.lua").exists() else "MainMenu"
    shutil.copyfile(Path(__file__).with_name("JoinUiTest.lua"), run / "join-menu.lua")
    index = args.index("--load")
    del args[index:index+2]
    return package


class MenuTest(Peer):
    eui_root = None
    reject = ()

    def _launch(self, args, settings):
        package = Path(args[args.index("--dll") + 1]).parent
        menu = package / "FrontEnd"
        eui = not (menu / "MultiplayerSelect.lua").is_file()
        if not eui:
            stock = ET.parse(menu / "MultiplayerSelect.xml")
            assert stock.find(".//GridButton[@ID='ChmJoinButton']") is not None
        path, = package.glob("*.Civ5Pkg")
        manifest = ET.parse(path)
        assert "FrontEnd" in [d.text for d in manifest.findall("UISkin/Skin/Directory")]
        assert "UI" in [d.text for d in manifest.findall("UISkin/GameplaySkin/Directory")]
        assert all(ET.parse(p).find("Box[@ID='Panel']") is not None
                   for p in (menu / "CHMRoom.xml", package / "UI/CHMGameRoom.xml"))
        if path.name == "CHM.Civ5Pkg":
            assert ET.parse(package / "UI/InGame.xml").find("LuaContext[@ID='CHMDraft']") is not None
        else:
            assert not (package / "UI/InGame.xml").exists() and not list(package.glob("CHM_*"))
        save = args[args.index("--load") + 1]
        shutil.copyfile(save, self.run / "Withdrawn.Civ5Save")
        mount_menu(self.run, args, settings, package, self.eui_root)
        rejected = ",".join(json.dumps(str(p.resolve(strict=True)), ensure_ascii=False) for p in self.reject)
        script = self.run / "join-menu.lua"
        script.write_bytes(("local rejectedFiles = {" + rejected + "}\n").encode() + script.read_bytes())
        with (self.run / "peer.lua").open("a", encoding="utf-8") as f:
            f.write("\nlocal eui = " + json.dumps(eui) + "\n")
            f.write(Path(__file__).with_name("JoinResearchTest.lua").read_text(encoding="utf-8"))
        super()._launch(args, settings)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, required=True, help="Prepared headless host directory")
    parser.add_argument("--package", type=Path, required=True, help="Private folder from join_ui.py")
    parser.add_argument("--save", type=Path, required=True, help="Same assigned file as the menu")
    parser.add_argument("--eui", type=Path, help="Also stage the local UI_bc1 Lua files for priority checks")
    parser.add_argument("--reject", action="append", type=Path, default=[],
                        help="Real incompatible SP or native MP save that must keep Join hidden")
    args = parser.parse_args()
    MenuTest.reject = args.reject
    MenuTest.eui_root = args.eui
    package = args.package.resolve()
    run = Path(tempfile.mkdtemp(dir=args.work.resolve(), prefix="vfs-"))
    print(run, flush=True)
    with MenuTest(args.work, package / "CvGameCore_Expansion2.dll", run / "client",
                  args.save.resolve(), {}, "duel") as game:
        result = game.send("duel view menu")
        assert result is True, result
        assert not game.send("state")["net"]
    report = json.loads((game.run / "host-report.json").read_bytes())
    assert Path(report["load"]["path"]) == args.save.resolve()
    assert Path(report["host"]["exe"]).parent == game.run / "game"
    assert Path(report["dll"]["path"]).parent == game.run / "game/Assets/DLC/HextechMayhem"
    assert not (game.run / "Withdrawn.Civ5Save").exists()
    assert not json.loads((game.run / "newgame-report.json").read_bytes())["newgame"]["lua_errors"]
    print("VFS menu selected the assigned file, host loaded", report["load"]["bodyBytes"], "bytes")


if __name__ == "__main__":
    main()
