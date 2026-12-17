"""Create a standalone BNW multiplayer DLC ZIP from a matching build and CHM assets."""

import argparse
from pathlib import Path
import re
import runpy
import struct
import shutil
import sqlite3
import tempfile
import xml.etree.ElementTree as ET
import zipfile


ROOT = Path(__file__).resolve().parents[1]


def write_xml(root, path):
    ET.indent(root, space="  ")
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)


def write_audio(game, dest):
    """Add the draft cues to BNW's own audio lists.

    Alpha 30 named its own lists with <AudioDefines> and <AudioScripts2D> as the official
    packages do, but the game never loaded them and every AS2D_CHM_* cue raised "Sound cannot
    be found". Like the overrides Alpha 3 shipped, same-named copies in a gameplay directory
    replace BNW's lists, so they carry BNW's entries and ours. Our entries name each WAV by its
    path under Sounds/Interface (tools/make_chm_sounds.py).
    """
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


def site_textures(rows, path):
    """Derive the BC1 page extents from the padded cells in the camera track."""
    sizes = {}
    for index, row in enumerate(rows):
        if not re.fullmatch(r"[0-9]+[.][0-9]+(,[0-9]+[.][0-9]+){2}(,[0-9]+){7}", row):
            raise ValueError(f"Invalid construction frame {index} at {path}")
        page, x, y, w, h, top, finished = map(int, row.split(",")[3:])
        if index >= 300 and page == 0:
            continue
        if (not page or min(x, y, w, h) < 4 or max(x+w, y+h) > 2044
                or w > 1664 or top+h > 936 or finished not in (top+h, 936)):
            raise ValueError(f"Invalid construction cell {index} at {path}")
        width, height = sizes.get(page, (0, 0))
        sizes[page] = max(width, x+w+4), max(height, y+h+4)
    yield "_Final", 1664, 1872
    for page, (width, height) in sizes.items():
        yield "" if page == 1 else f"_{page}", width, height


def add_wonder_cards(source, ui):
    """Include the motion sheets and finished view for each spoken wonder."""
    popup = ui / "CHMWonderCompletion.lua"
    keys = re.findall(r"^    ([A-Z_]+)=true,", popup.read_text(encoding="utf-8"), re.M)
    if len(set(keys)) != 47 or len(keys) != 47:
        raise ValueError("Expected 47 unique wonder keys")
    assets = []
    cameras = []
    for key in keys:
        textures = [("", 1944, 1472), ("_Final", 960, 540)]
        path = source / f"CHM_W_{key}.camera"
        if path.is_file():
            rows = path.read_text(encoding="ascii").splitlines()
            if len(rows) == 361:
                textures = site_textures(rows, path)
            elif len(rows) != 49 or any(not re.fullmatch(r"[0-9]+[.][0-9]+(,[0-9]+[.][0-9]+){3}", row) for row in rows):
                raise ValueError(f"Expected 49 or 361 camera samples at {path}")
            cameras.append(f"CHMWonder.Cameras.{key}=" + "{{" + "},{".join(rows) + "}}")
        for suffix, width, height in textures:
            path = source / f"CHM_W_{key}{suffix}.dds"
            with path.open("rb") as stream:
                header = stream.read(128)
            if (header[:4] != b"DDS " or header[84:88] != b"DXT1"
                    or struct.unpack_from("<II", header, 12) != (height, width)
                    or path.stat().st_size != 128 + width * height // 2):
                raise ValueError(f"Expected a {width} x {height} BC1 texture at {path}")
            assets.append(path)
    if sum(path.stat().st_size for path in assets) > 100_000_000:
        raise ValueError("Combined wonder textures exceed 100 MB")
    for path in assets:
        shutil.copy2(path, ui)
    with popup.open("ab") as stream:
        stream.write(b"\nCHMWonder.Rendered=true\n")
        for camera in cameras:
            stream.write((camera + "\n").encode("ascii"))


def make_package(args):
    flavor = args.flavor
    folder = ROOT / "build" / flavor
    version = (folder / "build-id.txt").read_text().strip()
    _, separator, suffix = version.rpartition("-")
    binary_flavor = suffix if separator and suffix in ("dev", "fixture") else "release"
    if binary_flavor != flavor or version == "stock":
        raise ValueError("The binary Build ID does not match the requested package")
    output = ROOT / "dist"
    output.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output) as temp:
        dest = Path(temp) / "HextechMayhem"
        dest.mkdir()
        shutil.copy2(folder / "CvGameCore_Expansion2.dll", dest)
        shutil.copy2(folder / "build-id.txt", dest)
        shutil.copy2(ROOT / "LICENSE", dest)
        shutil.copy2(ROOT / "packaging/PLAYTEST.md", dest)
        if flavor == "dev":
            shutil.copy2(ROOT / "packaging/DEVELOPER.md", dest)
        make_gameplay_sql(dest / "CHM_Gameplay.sql", args.game, version)

        ui = ROOT / "ui"
        for required in ["CHMDraft.lua", "CHMDraft.xml", "CHMActions.lua", "CHMWonderCompletion.lua"]:
            if not (ui / required).is_file():
                raise ValueError(f"Missing UI entry {required}")
        panel_fonts = {node.attrib["Font"] for node in ET.parse(ui / "CHMDraft.xml").iter() if "Font" in node.attrib}
        game_fonts = {font.stem for font in (args.game / "Assets/UI/Fonts").rglob("*.ggxml")}
        if panel_fonts - game_fonts:
            raise ValueError(f"BNW cannot load panel fonts {sorted(panel_fonts - game_fonts)}")
        omitted = ["CHM_UI_Text.xml", "__pycache__"]
        if args.wonders:
            omitted.append("CHM_Wonder*.dds")
        shutil.copytree(ui, dest / "UI", ignore=shutil.ignore_patterns(*omitted))
        if args.wonders:
            add_wonder_cards(args.wonders, dest / "UI")
        runpy.run_path(str(ROOT / "tools/ui_strings.py"))["write_ui_strings"](dest / "UI")
        runpy.run_path(str(ROOT / "tools/launcher_catalog.py"))["write_package_catalog"](dest, version)
        write_audio(args.game, dest)
        # One copy serves both the map models and Strategic View through CHM.Civ5Pkg.
        (dest / "Art").mkdir()
        for path in (ROOT / "art/improvements").iterdir():
            if path.suffix.lower() in (".fxsxml", ".gr2", ".dds"):
                shutil.copy2(path, dest / "Art" / path.name)
        # CHMDraft now handles BNW's wonder popup alongside the draft. Leave
        # natural wonders and the active client's InGame.lua untouched.
        origin = args.game / "Assets/DLC/Expansion2/UI/InGame/InGame.xml"
        original = origin.read_bytes()
        wonder = b'<LuaContext FileName="Assets/UI/InGame/Popups/WonderPopup" ID="WonderPopup" Hidden="True"/>'
        if original.count(b"</Context>") != 1 or original.count(wonder) != 1:
            raise ValueError(f"Unrecognized BNW context XML at {origin}")
        original = original.replace(wonder, b"")
        child = b'<LuaContext FileName="Assets/DLC/HextechMayhem/UI/CHMDraft" ID="CHMDraft"/>'
        (dest / "UI/InGame.xml").write_bytes(original.replace(b"</Context>", child + b"\n</Context>"))
        shutil.copyfile(origin.with_name("InfoTooltipInclude.lua"), dest / "UI/CHMStockInfoTooltip.lua")
        panel = args.game / "Assets/DLC/Expansion2/UI/InGame/WorldView/EnemyUnitPanel.lua"
        transform = runpy.run_path(str(ROOT / "native/units/preview_patch.py"))["patch_combat_preview"]
        # Preserve all other UI source bytes, including the stock encoding.
        patched = transform(panel.read_bytes().decode("latin-1")).encode("latin-1")
        (dest / "UI/EnemyUnitPanel.lua").write_bytes(patched)
        manifest = ET.parse(ROOT / "packaging/CHM.Civ5Pkg").getroot()
        skin = manifest.find("UISkin/GameplaySkin")
        for item in sorted((dest / "UI").rglob("*")):
            if item.is_dir() and any(f.is_file() for f in item.iterdir()):
                ET.SubElement(skin, "Directory").text = item.relative_to(dest).as_posix()
        write_xml(manifest, dest / "CHM.Civ5Pkg")
        suffix = "-wonders" if args.wonders else ""
        archive = Path(temp) / f"HextechMayhem-{version}{suffix}.zip"
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zf:
            for path in sorted(dest.rglob("*")):
                if path.is_file():
                    zf.write(path, path.relative_to(temp))
        final = output / archive.name
        archive.replace(final)
    print(final)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game", type=Path, required=True, help="Installed BNW game directory (read-only)")
    parser.add_argument("--wonders", type=Path, help="Include all 47 rendered wonder cards from this directory")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--fixture", dest="flavor", action="store_const", const="fixture", help="Package the fixed T0 fixture")
    modes.add_argument("--dev-panel", dest="flavor", action="store_const", const="dev", help="Package the developer panel with normal random drafts")
    parser.set_defaults(flavor="release")
    make_package(parser.parse_args())
