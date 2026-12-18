"""Run the native diplomacy, spy and city effects against controlled BNW state."""

import os
from pathlib import Path
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent


def main():
    with tempfile.TemporaryDirectory(prefix="chm-relations-") as temp:
        work = Path(temp)
        source = HERE.parents[1] / "native/relations/CHMRelations.cpp"
        (work / "Rules.inc").write_text("\n".join(
            line for line in source.read_text(encoding="utf-8").splitlines()
            if not line.startswith("#include")), encoding="utf-8")
        exe = work / ("relations.exe" if os.name == "nt" else "relations")
        cpp = HERE / "Relations.cpp"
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
