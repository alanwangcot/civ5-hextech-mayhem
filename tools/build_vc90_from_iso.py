"""Extract the x86 VC9 tools from Microsoft VS 2008 Express SP1 media without installing them."""

import argparse
from pathlib import Path
import shutil
import subprocess
import tempfile

import _msi  # Windows CPython 3.10 through 3.12


def rows(db, query):
    view = db.OpenView(query)
    view.Execute(None)
    while True:
        row = view.Fetch()
        if row is None:
            return
        yield [row.GetString(i) for i in range(1, row.GetFieldCount() + 1)]


def unpack(archive, destination, files=()):
    result = subprocess.run(["7z", "x", str(archive), "-o" + str(destination), "-y", *files],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    # Some official SFX files contain a signing trailer that 7-Zip reports as a warning.
    if result.returncode > 1:
        raise RuntimeError(result.stdout.decode(errors="replace"))


def unpack_msi(source, destination, cabinet_dir):
    db = _msi.OpenDatabase(str(source), _msi.MSIDBOPEN_READONLY)
    dirs = {key: (parent, name) for key, parent, name in rows(
        db, "SELECT `Directory`, `Directory_Parent`, `DefaultDir` FROM `Directory`")}
    components = dict(rows(db, "SELECT `Component`, `Directory_` FROM `Component`"))
    for cabinet, in rows(db, "SELECT `Cabinet` FROM `Media`"):
        unpack(source.parent / cabinet, cabinet_dir)
    for file_id, component, name in rows(db, "SELECT `File`, `Component_`, `FileName` FROM `File`"):
        folder = components[component]
        parts = []
        while folder:
            folder, segment = dirs[folder]
            parts.append(segment.split(":")[0].split("|")[-1])
        parts.reverse()
        if "Program Files" not in parts:
            continue
        parts = parts[parts.index("Program Files")+1:]
        if not parts or parts[0] not in ("Microsoft Visual Studio 9.0", "Microsoft SDKs"):
            continue
        if parts[0] == "Microsoft Visual Studio 9.0" and parts[1:3] not in (
            ["VC", "bin"], ["VC", "include"], ["VC", "lib"], ["Common7", "IDE"]
        ):
            continue
        output = destination.joinpath(*parts, name.split("|")[-1])
        output.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(cabinet_dir / file_id, output)


def extract(media, destination):
    packages = {
        "Ixpvc.exe": "vs_setup.msi",
        "WinSDK_Build.exe": "VistaClientHeadersLibs-x86.msi",
        "WinSDK_Exp32Tools.exe": "VistaClientExpressTools-x86.msi",
    }
    with tempfile.TemporaryDirectory() as temp:
        tmp = Path(temp)
        unpack(media, tmp, ["VCExpress/Ixpvc.exe", "VCExpress/WCU/WinSDK/*"])
        for exe_name, msi_name in packages.items():
            package = next(tmp.rglob(exe_name))
            expanded = tmp / package.stem
            unpack(package, expanded)
            unpack_msi(expanded / msi_name, destination, expanded / "cab")
    print("VC:", destination / "Microsoft Visual Studio 9.0/VC")
    print("Windows SDK:", destination / "Microsoft SDKs/Windows/v6.0A")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("iso", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    extract(args.iso.resolve(), args.destination.resolve())
