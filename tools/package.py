"""Create a standalone BNW multiplayer DLC ZIP from a matching build and CHM assets."""

import argparse
from pathlib import Path
import runpy
import shutil
import sqlite3
import tempfile
import xml.etree.ElementTree as ET
import zipfile


ROOT = Path(__file__).resolve().parents[1]


def write_xml(root, path):
    ET.indent(root, space="  ")
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)


def write_audio(game, dest, generate_cues=None):
    """Add the draft cues to BNW's own audio lists.

    Alpha 30 named its own lists with <AudioDefines> and <AudioScripts2D> as the official
    packages do, but the game never loaded them and every AS2D_CHM_* cue raised "Sound cannot
    be found". Like the overrides Alpha 3 shipped, same-named copies in a gameplay directory
    replace BNW's lists, so they carry BNW's entries and ours. Our entries name each WAV by its
    path under Sounds/Interface (tools/make_chm_sounds.py).
    """
    if generate_cues:
        generate_cues(game, dest / "Sounds/Interface")
    else:
        shutil.copytree(ROOT / "sounds/Interface", dest / "Sounds/Interface")
    (dest / "Sounds/XML").mkdir()
    stock = game / "Assets/DLC/Expansion2/Sounds/XML"
    for name, ours, entries in [("AudioDefinesExpansion2.xml", "CHM_AudioDefines.xml", "SoundDatas"),
                                ("Audio2DScriptsExpansion2.xml", "CHM_Audio2DScripts.xml", "Script2DSounds")]:
        original = (stock / name).read_bytes()
        closing = f"</{entries}>".encode()
        if original.count(closing) != 1:
            raise ValueError(f"Unrecognized BNW audio list at {stock / name}")
        added = "".join("  " + ET.tostring(entry, encoding="unicode").strip() + "\n  "
                        for entry in ET.parse(ROOT / "sounds/XML" / ours).getroot().find(entries))
        newline = "\r\n" if b"\r\n" in original else "\n"
        merged = original.replace(closing, added.replace("\n", newline).encode() + closing)
        (dest / "Sounds/XML" / name).write_bytes(merged)


def make_gameplay_sql(target, game, build_id="dev"):
    # Evaluate canonical data on the build machine. Emit individual INSERTs
    # for the embedded SQLite version shipped with Civilization V.
    source = game / "Assets/DLC/Expansion2/Gameplay/XML/Units/CIV5UnitPromotions.xml"
    columns = ET.parse(source).find(".//Table[@name='UnitPromotions']").findall("Column")
    schema = ", ".join('"' + col.get("name") + '" ' + col.get("type") for col in columns)
    translations=runpy.run_path(str(ROOT/"tools/round_text.py"))["dictionaries"]
    en,zh=translations("en_US"),translations("ZH_HANT_HK")
    statements = [f"-- Hextech Mayhem gameplay {build_id}", "SAVEPOINT chm_import;"]
    with sqlite3.connect(":memory:") as db:
        db.execute("CREATE TABLE UnitPromotions (" + schema + ")")
        db.execute("PRAGMA foreign_keys=ON")
        for path in sorted((ROOT / "gameplay").glob("*.sql")):
            db.executescript(path.read_text(encoding="utf-8-sig"))
        db.execute("CREATE TABLE CHM_PromotionText (Type TEXT PRIMARY KEY, EnglishName TEXT, EnglishHelp TEXT, ChineseName TEXT, ChineseHelp TEXT)")
        for unit, name, help_key in db.execute("SELECT Type,Description,Help FROM UnitPromotions"):
            db.execute("INSERT INTO CHM_PromotionText VALUES (?,?,?,?,?)",
                       (unit, en[name], en[help_key], zh[name], zh[help_key]))
        db.execute("CREATE TABLE CHM_PackageVersion (BuildID TEXT NOT NULL)")
        db.execute("INSERT INTO CHM_PackageVersion VALUES (?)",(build_id,))
        tables=db.execute("SELECT name,sql FROM sqlite_master WHERE type='table' ORDER BY rowid").fetchall()
        # Child tables precede CHM_Augments during removal. Stock objects and their IDs survive.
        for table,_ in reversed(tables):
            if table.startswith("CHM_"): statements.append(f"DROP TABLE IF EXISTS {table};")
        for table, definition in tables:
            if table.startswith("CHM_"):
                statements.append(definition + ";")
            elif table != "UnitPromotions":
                continue
            names = [col[1] for col in db.execute('PRAGMA table_info("' + table + '")')]
            for values in db.execute('SELECT * FROM "' + table + '" ORDER BY rowid'):
                row = [(name, value) for name, value in zip(names, values) if value is not None]
                fields = ",".join(name for name, _ in row)
                literals = ",".join(db.execute("SELECT quote(?)", (value,)).fetchone()[0] for _, value in row)
                if table=="UnitPromotions":
                    # Preserve every saved promotion ID. Seed missing Types, then refresh in place.
                    unit_type=db.execute("SELECT quote(?)",(values[names.index("Type")],)).fetchone()[0]
                    statements.append(f"INSERT INTO UnitPromotions ({fields}) SELECT {literals} WHERE NOT EXISTS "
                                      f"(SELECT 1 FROM UnitPromotions WHERE Type={unit_type});")
                    updated=[]
                    for col,value in zip(columns,values):
                        key=col.get("name")
                        if key in ("ID","Type"): continue
                        if value is None:
                            value=col.get("default")
                            if value in (None,"NULL"): value=None
                            elif col.get("type")=="boolean": value=int(value.lower() in ("true","1"))
                            elif col.get("type")=="integer": value=int(value)
                        literal=db.execute("SELECT quote(?)",(value,)).fetchone()[0]
                        updated.append(f'"{key}"={literal}')
                    statements.append("UPDATE UnitPromotions SET "+",".join(updated)+f" WHERE Type={unit_type};")
                else:
                    statements.append(f"INSERT INTO {table} ({fields}) VALUES ({literals});")
    for extension in sorted((ROOT / "gameplay/stock").glob("*.sql")):
        statements.append(extension.read_text(encoding="utf-8"))
    statements.append("RELEASE chm_import;")
    target.write_bytes("\n".join(statements).encode("utf-8"))


def stage_assets(game, folder, dest, version, flavor, observer):
    """Build CHM's own data before adding local BNW files or audio."""
    dest.mkdir()
    shutil.copy2(folder / "CvGameCore_Expansion2.dll", dest)
    shutil.copy2(folder / "build-id.txt", dest)
    shutil.copy2(ROOT / "LICENSE", dest)
    shutil.copy2(ROOT / "packaging/PLAYTEST.md", dest)
    if flavor == "dev":
        shutil.copy2(ROOT / "packaging/DEVELOPER.md", dest)
    make_gameplay_sql(dest / "CHM_Gameplay.sql", game, version)

    ui = ROOT / "ui"
    for required in ["CHMDraft.lua", "CHMDraft.xml", "CHMTierPanel.lua", "CHMActions.lua", "CHMWonderCompletion.lua"]:
        if not (ui / required).is_file():
            raise ValueError(f"Missing UI entry {required}")
    skip = ["CHM_UI_Text.xml", "__pycache__"]
    skip.extend(observer["UI_FILES"])
    if flavor != "dev":
        skip.extend(("CHMWorld.lua", "CHMWorld.xml"))
    shutil.copytree(ui, dest / "UI", ignore=shutil.ignore_patterns(*skip))
    runpy.run_path(str(ROOT / "tools/ui_strings.py"))["write_ui_strings"](dest / "UI")
    runpy.run_path(str(ROOT / "tools/launcher_catalog.py"))["write_package_catalog"](dest, version)
    # One copy serves both the map models and Strategic View through CHM.Civ5Pkg.
    (dest / "Art").mkdir()
    for path in (ROOT / "art/improvements").iterdir():
        if path.suffix.lower() in (".fxsxml", ".gr2", ".dds"):
            shutil.copy2(path, dest / "Art" / path.name)
    runpy.run_path(str(ROOT / "tools/canal_models.py"))["write_models"](dest / "Art")


def finish_game(game, dest, flavor, generate_cues=None):
    """Complete the package with files from the player's local game."""
    ui = ROOT / "ui"
    panel_fonts = {node.attrib["Font"] for node in ET.parse(dest / "UI/CHMDraft.xml").iter() if "Font" in node.attrib}
    game_fonts = {font.stem for font in (game / "Assets/UI/Fonts").rglob("*.ggxml")}
    if panel_fonts - game_fonts:
        raise ValueError(f"BNW cannot load panel fonts {sorted(panel_fonts - game_fonts)}")
    write_audio(game, dest, generate_cues)
    # CHMDraft handles the same completion event as WonderPopup. Keep
    # NaturalWonderPopup and all other stock contexts in place.
    origin = game / "Assets/DLC/Expansion2/UI/InGame/InGame.xml"
    original = origin.read_bytes()
    wonder = b'<LuaContext FileName="Assets/UI/InGame/Popups/WonderPopup" ID="WonderPopup" Hidden="True"/>'
    if original.count(b"</Context>") != 1 or original.count(wonder) != 1:
        raise ValueError(f"Unrecognized BNW context XML at {origin}")
    # Supply the extra tech icon before the tree and chooser load.
    unlock = (b'<Instance Name="CHMTechUnlock"><Button ID="B6" Anchor="L,C" '
              b'Size="45,45" NoStateChange="1" Hidden="1"/></Instance>')
    original = original.replace(wonder, b"")
    first_context = original.index(b"<LuaContext ")
    original = original[:first_context] + unlock + b"\n" + original[first_context:]
    child = b'<LuaContext FileName="Assets/DLC/HextechMayhem/UI/CHMDraft" ID="CHMDraft"/>'
    if flavor == "dev":
        # Keep the recorder standalone even when the optional GameObserver
        # DLC is absent. Unique include names avoid collisions with that DLC.
        for module in ("Director", "Data", "People", "WonderSource", "Wonders", "Diplomacy", "Alerts"):
            source = "CHMDirector" if module == "Director" else "CHMObserver" + module
            shutil.copyfile(ui / (source + ".lua"), dest / "UI" / ("CHMWeb" + module + ".lua"))
        child += b'\n<LuaContext FileName="Assets/DLC/HextechMayhem/UI/CHMWorld" ID="CHMWorld"/>'
    (dest / "UI/InGame.xml").write_bytes(original.replace(b"</Context>", child + b"\n</Context>"))
    shutil.copyfile(origin.with_name("InfoTooltipInclude.lua"), dest / "UI/CHMStockInfoTooltip.lua")
    runpy.run_path(str(ROOT / "native/cityui/income.py"))["write_income_ui"](origin.parent, dest / "UI")
    runpy.run_path(str(ROOT / "native/units/preview_patch.py"))["write_combat_preview"](game, dest / "UI")
    manifest = ET.parse(ROOT / "packaging/CHM.Civ5Pkg").getroot()
    skin = manifest.find("UISkin/GameplaySkin")
    for item in sorted((dest / "UI").rglob("*")):
        if item.is_dir() and any(f.is_file() for f in item.iterdir()):
            ET.SubElement(skin, "Directory").text = item.relative_to(dest).as_posix()
    write_xml(manifest, dest / "CHM.Civ5Pkg")


def stage_game(game, folder, dest, version, flavor, observer):
    stage_assets(game, folder, dest, version, flavor, observer)
    finish_game(game, dest, flavor)


def make_package(args):
    flavor = args.flavor
    folder = ROOT / "build" / flavor
    version = (folder / "build-id.txt").read_text().strip()
    _, separator, suffix = version.rpartition("-")
    binary_flavor = suffix if separator and suffix in ("dev", "fixture") else "release"
    if binary_flavor != flavor or version == "stock":
        raise ValueError("The binary Build ID does not match the requested package")
    observer = runpy.run_path(str(ROOT / "tools/package_observer.py"))
    if args.with_observer and flavor != "dev":
        raise ValueError("Only developer downloads can include the optional observer DLC")
    output = ROOT / "dist"
    output.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output) as temp:
        dest = Path(temp) / "HextechMayhem"
        stage_game(args.game, folder, dest, version, flavor, observer)
        # One signed download, two independent launcher installation targets.
        packages = [dest]
        if args.with_observer:
            sibling = Path(temp) / observer["folder_name"](True)
            observer["stage"](args.game, sibling, core=True)
            if (sibling / "build-id.txt").read_text().strip() != version.removesuffix("-dev") + "-bnw-observer":
                raise ValueError("Rebuild the BNW observer with the same base Build ID as the developer package")
            packages.append(sibling)
        archive = Path(temp) / f"HextechMayhem-{version}.zip"
        # The same level as in match_package.py, so that a launcher can take equal files from either package.
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zf:
            for package in packages:
                for path in sorted(package.rglob("*")):
                    if path.is_file():
                        zf.write(path, path.relative_to(temp))
        final = output / archive.name
        archive.replace(final)
    print(final)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game", type=Path, required=True, help="Installed BNW game directory (read-only)")
    parser.add_argument("--with-observer", action="store_true", help="Include a matching independent GameObserver DLC in the dev ZIP")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--fixture", dest="flavor", action="store_const", const="fixture", help="Package the fixed T0 fixture")
    modes.add_argument("--dev-panel", dest="flavor", action="store_const", const="dev", help="Package the developer panel with normal random drafts")
    parser.set_defaults(flavor="release")
    make_package(parser.parse_args())
