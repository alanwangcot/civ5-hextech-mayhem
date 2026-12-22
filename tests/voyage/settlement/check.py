"""Exercise the production settlement rules and the native Long Count calculation."""

import os
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
NATIVE = HERE.parents[2] / "native/voyage"


def rules():
    # The game builds Baktun alongside the Maya trait to use its calendar constants.
    calendar = []

    def edit(file, anchor, replacement, count=1):
        if file == "CvTraitClasses.cpp" and "ChmVoyage::Baktun" in replacement:
            calendar.append(replacement.replace(anchor, ""))

    edit.within = lambda *args: None
    runpy.run_path(str(NATIVE / "patch_hooks.py"))["apply"](edit)
    source = (NATIVE / "Settlement.cpp").read_text(encoding="utf-8")
    return "\n".join(calendar + [line for line in source.splitlines() if not line.startswith("#include")])


def main():
    with tempfile.TemporaryDirectory(prefix="chm-settlement-") as temp:
        work = Path(temp)
        (work / "Settlement.inc").write_text(rules(), encoding="utf-8")
        exe = work / ("settlement.exe" if os.name == "nt" else "settlement")
        cpp = HERE / "SettlementTest.cpp"
        compiler = shutil.which("c++") or shutil.which("clang++")
        if compiler:
            subprocess.run([compiler, "-std=c++17", "-I" + str(work), str(cpp), "-o", str(exe)],
                           cwd=work, check=True)
        else:
            vswhere = Path(os.environ["ProgramFiles(x86)"]) / "Microsoft Visual Studio/Installer/vswhere.exe"
            vs = Path(subprocess.check_output([vswhere, "-latest", "-products", "*", "-requires",
                "Microsoft.VisualStudio.Component.VC.Tools.x86.x64", "-property", "installationPath"], text=True).strip())
            bat = work / "compile.cmd"
            args = ["cl", "/nologo", "/EHsc", "/std:c++17", "/I" + str(work), str(cpp), "/Fe:" + str(exe)]
            bat.write_text('@echo off\ncall "' + str(vs / "VC/Auxiliary/Build/vcvars64.bat") +
                           '" >nul\nif errorlevel 1 exit /b 1\n' + subprocess.list2cmdline(args))
            subprocess.run(["cmd", "/d", "/c", str(bat)], cwd=work, check=True)
        subprocess.run([exe], cwd=work, check=True)


if __name__ == "__main__":
    main()
