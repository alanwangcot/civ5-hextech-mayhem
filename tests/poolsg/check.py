"""Exercise the same native reward and combat functions called by the SDK hooks."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

HERE=Path(__file__).resolve().parent
NATIVE=HERE.parents[1]/"native"/"poolsg"

def body(file,signature):
    s=(NATIVE/file).read_text(encoding="utf8")
    i=s.index(signature)
    pos=s.index("{",i)
    depth=0
    for j in range(pos,len(s)):
        depth+=(s[j]=="{")-(s[j]=="}")
        if depth==0:return s[i:j+1]
    raise ValueError(signature)

def main():
    functions={
        "Internal.h":["enum Card {","inline bool first(","inline bool cityFirst("],
        "ChmPoolSG.cpp":["int RoadCost100(","bool Implemented(","bool newer(","CvCity* newest(","bool CapitalAllowsLocal(","static void GrantSpy("],
        "CityYields.cpp":["int CenterYield(","void RefreshCenters(","int BuildModifier(","int TollGold(","static bool majorWar(","int PalaceYield(","int CityStrength(","int FoodDifference("],
        "Actions.cpp":["static CvCity* buyer(","static bool levyable(","static void levy(","bool SwapsFoodProduction(",
                       "int Remaining(","static bool barePlot(","static bool mountainPair(","static void moveMountain(",
                       "bool MountainPlan(","bool CanUse(","bool Use(","void AutoUse("],
        "Events.cpp":["int PalaceGreatPersonPoints(","void EndTurn(","void Cleansed(","bool Guarded(","void Resettle(","void Celebrated(","void CitiesDone(","void Building(","void Trained(","bool FreePromotion(","void Growth(","void Founded(","void DraftLocked(","void Moved(","void JointGreat(",
                      "static int chopBonus(","static int improveTech(","static bool foodResource(","bool ResourceBuild(","bool CanRemoveResource(","static bool scrubs(","bool FalloutSafe(","int FeatureTime(",
                      "int ClearProduction(","void ClearFood(","void RemoveResource(",
                      "bool Apostle(int","static void stopPreaching(","bool ApostleSpent(","bool ApostleAttrition(",
                      "static int bumpTeams[2]","void WarBump(","bool DeclaringWar(","bool ApostleEntry("],
        "World.cpp":["static bool sameWonder(","static bool wonderTile(","bool wonderSite(","int Tourism(","void WonderFound(","static void shareMaps(","void EmbassyMap(","void atlasPicked(","bool AlongRiver(","bool RiverRoad("],
        "Military.cpp":["static bool bomber(","void Rebased(","bool CanRebaseAgain(","bool CanInterceptAfterRebase(","int Intercept(","static int targetIndex(","int FinalDamage(","static void assistHit(","void Hit(","static bool healBlocked(",
                        "bool BlocksHeal(const CvUnit","bool BlocksHeal(const CvCity","void BeginHealing(","void FinishedHealing(","int Plundered(","void Gifted("],
    }
    with tempfile.TemporaryDirectory(prefix="chm-poolsg-") as directory:
        work=Path(directory)
        source=[]
        for f,signatures in functions.items():
            for sig in signatures:source.append(body(f,sig)+(";" if sig.startswith(("enum ","static int bumpTeams")) else ""))
        source.extend(body("ChmPoolSG.cpp",sig) for sig in ("void Pick(","void OnTurn("))
        (work/"actual.inc").write_text("\n".join(source),encoding="utf8")
        exe=work/("mechanics.exe" if os.name=="nt" else "mechanics")
        cpp=HERE/"Mechanics.cpp"
        compiler=shutil.which("c++") or shutil.which("clang++")
        if compiler:
            subprocess.run([compiler,"-std=c++17","-I"+str(work),str(cpp),"-o",str(exe)],check=True)
        else:
            vswhere=Path(os.environ["ProgramFiles(x86)"])/"Microsoft Visual Studio/Installer/vswhere.exe"
            vs=Path(subprocess.check_output([vswhere,"-latest","-products","*","-requires","Microsoft.VisualStudio.Component.VC.Tools.x86.x64","-property","installationPath"],text=True).strip())
            bat=work/"compile.cmd"
            cmd=["cl","/nologo","/EHsc","/std:c++17","/I"+str(work),str(cpp),"/Fe:"+str(exe)]
            bat.write_text('@echo off\ncall "'+str(vs/"VC/Auxiliary/Build/vcvars64.bat")+'" >nul\nif errorlevel 1 exit /b 1\n'+subprocess.list2cmdline(cmd))
            subprocess.run(["cmd","/d","/c",str(bat)],cwd=work,check=True)
        subprocess.run([exe],cwd=work,check=True)
if __name__=="__main__":main()
