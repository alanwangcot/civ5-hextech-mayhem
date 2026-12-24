"""Exercise prismatic decisions and the second-belief SDK hook on a deterministic game state."""

import os
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]


def function(source, signature):
    start = source.index(signature)
    opening = source.index("{", start)
    depth = 1
    for i in range(opening + 1, len(source)):
        depth += (source[i] == "{") - (source[i] == "}")
        if depth == 0:
            return source[start:i+1]
    raise ValueError(signature)


def main():
    core = (ROOT / "native/prismatic/CHMPrismatic.cpp").read_text()
    yields = (ROOT / "native/prismatic/PrismaticYields.cpp").read_text()
    hooks = {}

    def capture(file, old, new, count=1):
        if "void CvGameReligions::AddChmPantheon(" in new:
            hooks["apply"] = function(new, "void CvGameReligions::AddChmPantheon(")
        elif "const int chmSecond=" in new:
            hooks["inherit"] = new

    capture.within = lambda *args: None
    runpy.run_path(str(ROOT / "native/prismatic/patch_hooks.py"))["apply"](capture)

    with tempfile.TemporaryDirectory(prefix="chm-prismatic-") as directory:
        scratch = Path(directory)
        signatures = ("static int type(", "static Owned* held(", "bool Has(", "static bool power(",
                      "int ProductionModifier(", "static bool palaceAvailable(", "static bool mayClaimPalace(", "static void grantPalace(",
                      "static bool freeBuilding(", "bool GrantHarbor(", "static void grantWall(",
                      "int SiamBonus(", "static int maritimeFood100(", "int SiamCityFood(", "void MigrateSiamFood(",
                      "bool CanUse(", "bool Use(", "int SecondBelief(", "void Killed(", "bool LocalResourceWaived(")
        code = [function(core, sig) for sig in signatures]
        code.append(core[core.index("enum ResourcePass {"):core.index("bool Eligible(")])
        code += [function(core, sig) for sig in ("void Pick(", "void Refresh(")]
        code += [function(yields, sig) for sig in ("static Owned* owned(", "static int id(", "bool IceWork(", "int PlotYield(", "void UpdateSeaConnections(", "bool CanMaintain(", "static void influence(", "void FaithPurchase(",
                 "static int turtleYield(", "static int buildings(", "int CityYield(")]
        (scratch / "PrismaticRules.inc").write_text("\n".join(code))
        effects = (ROOT / "native/effects/CHMEffects.cpp").read_text(encoding="utf-8")
        (scratch / "WonderRefund.inc").write_text(function(effects, "void BanWonder("))
        masterwork = ["static bool calculatingMasterwork = false;", "static bool refreshingMasterwork = false;"]
        masterwork += [function(yields, sig) for sig in ("bool MasterworkDoubles(", "void RefreshMasterwork(")]
        (scratch / "MasterworkRules.inc").write_text("\n".join(masterwork))
        (scratch / "PantheonHook.inc").write_text(hooks["apply"])
        (scratch / "InheritBelief.inc").write_text(hooks["inherit"])
        src = ROOT / "tests/prismatic/PrismaticCases.cpp"
        exe = scratch / ("prismatic.exe" if os.name=="nt" else "prismatic")
        compiler = shutil.which("c++") or shutil.which("clang++")
        if compiler:
            subprocess.run([compiler, "-std=c++17", "-I"+str(scratch), str(src), "-o",str(exe)], check=True)
        else:
            vswhere = Path(os.environ["ProgramFiles(x86)"]) / "Microsoft Visual Studio/Installer/vswhere.exe"
            vs = subprocess.check_output([str(vswhere), "-latest", "-products", "*", "-requires",
                                          "Microsoft.VisualStudio.Component.VC.Tools.x86.x64", "-property",
                                          "installationPath"], text=True).strip()
            env = Path(vs) / "VC/Auxiliary/Build/vcvars64.bat"
            cmd = scratch / "compile.cmd"
            cmd.write_text('@echo off\ncall "'+str(env)+'" >nul\nif errorlevel 1 exit /b 1\n'+
                           subprocess.list2cmdline(["cl","/nologo","/std:c++17","/EHsc","/Fo"+str(scratch / "PrismaticCases.obj"),"/I"+str(scratch),
                                                    str(src),"/Fe:"+str(exe)])+"\n")
            subprocess.run(["cmd","/d","/c",str(cmd)],cwd=ROOT,check=True)
        subprocess.run([str(exe)],check=True)
        src = ROOT / "tests/prismatic/MasterworkCases.cpp"
        exe = scratch / ("masterwork.exe" if os.name=="nt" else "masterwork")
        if compiler:
            subprocess.run([compiler, "-std=c++17", "-I"+str(scratch), str(src), "-o",str(exe)], check=True)
        else:
            cmd.write_text('@echo off\ncall "'+str(env)+'" >nul\nif errorlevel 1 exit /b 1\n'+
                           subprocess.list2cmdline(["cl","/nologo","/std:c++17","/EHsc","/Fo"+str(scratch / "MasterworkCases.obj"),"/I"+str(scratch),
                                                    str(src),"/Fe:"+str(exe)])+"\n")
            subprocess.run(["cmd","/d","/c",str(cmd)],cwd=ROOT,check=True)
        subprocess.run([str(exe)],check=True)


if __name__=="__main__":
    main()
