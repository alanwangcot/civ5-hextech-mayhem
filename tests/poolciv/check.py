"""Execute both production civilization units with controlled BNW players, cities and plots."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent


def main():
    with tempfile.TemporaryDirectory(prefix="chm-civ-effects-") as tmp:
        work = Path(tmp)
        source = ROOT/"native/poolciv"
        files = [source/"ChmPoolCiv.h", source/"ChmPoolCiv.cpp", source/"CivTrade.cpp"]
        (work/"Rules.inc").write_text("\n".join(line for path in files
            for line in path.read_text(encoding="utf-8").splitlines()
            if not line.startswith(("#include", "#pragma"))), encoding="utf-8")
        program = work / ("civilizations.exe" if os.name=="nt" else "civilizations")
        compiler = shutil.which("c++") or shutil.which("clang++")
        if compiler:
            subprocess.run([compiler,"-std=c++17","-I"+str(work),str(HERE/"Civilizations.cpp"),"-o",str(program)],cwd=work,check=True)
        else:
            vswhere = Path(os.environ["ProgramFiles(x86)"])/"Microsoft Visual Studio/Installer/vswhere.exe"
            vs = Path(subprocess.check_output([vswhere,"-latest","-products","*","-requires",
                "Microsoft.VisualStudio.Component.VC.Tools.x86.x64","-property","installationPath"],text=True).strip())
            args = ["cl","/nologo","/EHsc","/std:c++17","/I"+str(work),str(HERE/"Civilizations.cpp"),"/Fe:"+str(program)]
            bat = work/"compile.cmd"
            bat.write_text('@echo off\ncall "'+str(vs/"VC/Auxiliary/Build/vcvars64.bat")+'" >nul\nif errorlevel 1 exit /b 1\n'+subprocess.list2cmdline(args))
            subprocess.run(["cmd","/d","/c",str(bat)],cwd=work,check=True)
        subprocess.run([program],cwd=work,check=True)

if __name__=="__main__":
    main()
