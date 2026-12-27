"""Compile selected production effect bodies against deterministic map, city, and combat inputs."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
NATIVE=ROOT/"native"/"expansion"

def body(file,signature):
    source=(NATIVE/file).read_text(encoding="utf8")
    start=source.index(signature)
    pos=source.index("{",start)
    depth=1
    for i in range(pos+1,len(source)):
        depth+=(source[i]=="{")-(source[i]=="}")
        if not depth:
            return source[start:i+1]
    raise ValueError(signature)

def main():
    with tempfile.TemporaryDirectory(prefix="chm-expansion-") as tmp:
        work=Path(tmp)
        functions=[
            ("ChmSilverGold.cpp","bool Implemented("),
            ("SilverGoldCities.cpp","static int guildJobs("),("SilverGoldCities.cpp","static int tradeYield("),
            ("SilverGoldCities.cpp","int TradeRange("),("SilverGoldCities.cpp","int LocalHappiness("),("SilverGoldCities.cpp","int EmpireHappiness("),("SilverGoldCities.cpp","static bool paysFriend("),("SilverGoldCities.cpp","int PalaceYield("),("SilverGoldCities.cpp","int CityYield("),("SilverGoldCities.cpp","int CenterYield("),
            ("SilverGoldTerrain.cpp","static bool openPlot("),("SilverGoldTerrain.cpp","static bool eligibleSite("),
            ("SilverGoldTerrain.cpp","static CvPlot* bestSite("),("SilverGoldTerrain.cpp","bool hasBananaSite("),
            ("SilverGoldTerrain.cpp","void terrainGrant("),("ChmSilverGold.cpp","bool Eligible("),
            ("SilverGoldTerrain.cpp","int PlotYield("),("SilverGoldTerrain.cpp","int TundraCenter("),
            ("SilverGoldMilitary.cpp","void EndTurn("),
            ("SilverGoldMilitary.cpp","static bool meleeLand("),("SilverGoldMilitary.cpp","int RangedDamage("),
            ("SilverGoldMilitary.cpp","static bool discountedMove("),("SilverGoldMilitary.cpp","int MovementCost("),
            ("SilverGoldMilitary.cpp","void militaryGrant("),("SilverGoldMilitary.cpp","bool FreePromotion("),
            ("SilverGoldMilitary.cpp","int ReplaceUnit("),("SilverGoldCities.cpp","int DomesticPressure("),
            ("SilverGoldCities.cpp","static void examination("),("SilverGoldCities.cpp","void Policy("),
        ]
        (work/"Rules.inc").write_text("\n".join(body(*spec) for spec in functions),encoding="utf8")
        cpp=HERE/"Mechanics.cpp"
        exe=work/("effects.exe" if os.name=="nt" else "effects")
        cxx=shutil.which("c++") or shutil.which("clang++")
        if cxx:
            subprocess.run([cxx,"-std=c++17","-I"+str(work),str(cpp),"-o",str(exe)],check=True,cwd=work)
        else:
            vswhere=Path(os.environ["ProgramFiles(x86)"])/"Microsoft Visual Studio/Installer/vswhere.exe"
            vs=Path(subprocess.check_output([vswhere,"-latest","-products","*","-requires",
                    "Microsoft.VisualStudio.Component.VC.Tools.x86.x64","-property","installationPath"],text=True).strip())
            args=["cl","/nologo","/EHsc","/std:c++17","/I"+str(work),str(cpp),"/Fe:"+str(exe)]
            bat=work/"compile.cmd"
            bat.write_text('@echo off\ncall "'+str(vs/"VC/Auxiliary/Build/vcvars64.bat")+'" >nul\nif errorlevel 1 exit /b 1\n'+subprocess.list2cmdline(args))
            subprocess.run(["cmd","/d","/c",str(bat)],check=True,cwd=work)
        subprocess.run([exe],cwd=work,check=True)

if __name__=="__main__":
    main()

