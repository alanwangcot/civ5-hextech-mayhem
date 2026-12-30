# Copyright (c) 2026 Alan Wang
"""Pack the match build that players' launchers fetch when a room needs it.

    python tools/match_package.py --game "D:/SteamLibrary/steamapps/common/Sid Meier's Civilization V"

One ZIP serves players with and without EUI. common/ is the same for both, then
eui/ or stock/ is added. eui.json names the EUI files that this build changes.
Build the DLL with tools/build.py --mp-probe first, from the same commit as the
server's game package. --stock and --eui pack two finished folders instead.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
CORE = "CvGameCore_Expansion2.dll"


def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def tree(folder):
    return {path.relative_to(folder).as_posix(): path for path in sorted(folder.rglob("*")) if path.is_file()}


def replaced(eui, names):
    """Civ V finds interface files by name alone, so ours replace EUI's files of the same name."""
    ours = {name.rsplit("/", 1)[-1].lower() for name in names}
    return {name: digest(path) for name, path in tree(eui).items() if path.name.lower() in ours}


def pack(stock, eui, own_eui, output):
    folders = dict(stock=tree(stock), eui=tree(eui))
    build = (stock / "build-id.txt").read_text(encoding="ascii").strip()
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,80}-mp-probe", build):
        raise ValueError(f"{build} is not a match build")
    common = {name for name in folders["stock"].keys() & folders["eui"].keys()
              if digest(folders["stock"][name]) == digest(folders["eui"][name])}
    for name in ("build-id.txt", CORE):
        if name not in common:
            raise ValueError(f"The two folders need the same {name}")
    if any((folder / "FrontEnd/CHMJoinFile.lua").read_text(encoding="utf-8").strip() != "CHMJoinFile = nil"
           for folder in (stock, eui) if (folder / "FrontEnd/CHMJoinFile.lua").exists()):
        raise ValueError("A staged folder is still set up for one player's game")
    for name in folders["stock"].keys() | folders["eui"].keys():
        if name.endswith((".Civ5Save", ".chmjoin", ".sqlite")):
            raise ValueError(f"{name} belongs to one player's game")
    output.mkdir(parents=True, exist_ok=True)
    final = output / f"CHM-Match-{build}.zip"
    draft = final.with_suffix(".partial")
    with zipfile.ZipFile(draft, "w", zipfile.ZIP_DEFLATED) as package:
        def add(name, data):
            entry = zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0))
            entry.compress_type, entry.external_attr = zipfile.ZIP_DEFLATED, 0o644 << 16
            package.writestr(entry, data)

        for name in sorted(common):
            add("common/" + name, folders["stock"][name].read_bytes())
        for kind, files in folders.items():
            for name in sorted(files.keys() - common):
                add(f"{kind}/{name}", files[name].read_bytes())
        add("eui.json", json.dumps(replaced(own_eui, folders["eui"]), indent=1).encode("utf-8"))
    draft.replace(final)
    return final


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--game", type=Path, required=True, help="Installed BNW with EUI in Assets/DLC/UI_bc1 (read only)")
    parser.add_argument("--build", type=Path, help="build/mp-bnw for plain Brave New World")
    parser.add_argument("--stock", type=Path, help="Finished folder for players without EUI")
    parser.add_argument("--eui", type=Path, help="Finished folder for players with EUI")
    parser.add_argument("--output", type=Path, default=ROOT / "dist")
    args = parser.parse_args()
    own_eui = args.game / "Assets/DLC/UI_bc1"
    if not own_eui.is_dir():
        parser.error("Install EUI first, so the package fits players who use it")
    if bool(args.stock) != bool(args.eui):
        parser.error("Give both --stock and --eui, or neither")
    if args.stock:
        final = pack(args.stock, args.eui, own_eui, args.output)
    else:
        sys.path.insert(0, str(ROOT / "tests/mp_probe"))
        from join_ui import stage
        args.output.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=args.output) as temp:
            made = []
            for kind, folder in (("stock", None), ("eui", own_eui)):
                (Path(temp) / kind).mkdir()
                made.append(stage(args.game, eui=folder, folder=Path(temp) / kind, build=args.build))
            final = pack(*made, own_eui, args.output)
    print(final, f"{final.stat().st_size >> 20} MB")


if __name__ == "__main__":
    main()
