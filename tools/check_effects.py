"""Exercise real draft/effect/special/save C++ against deterministic BNW test objects."""
import argparse
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import sqlite3
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", help="A C++17 compiler command (default: discover locally)")
    parser.add_argument("--sdk", type=Path, help="Also exercise plot yields, combat and UI bindings from a local patched BNW SDK")
    parser.add_argument("--dev-panel", action="store_true", help="Exercise developer grants and multiple simultaneous holdings")
    args = parser.parse_args()
    cpp = [ROOT / "tests/EffectsTest.cpp", ROOT / "tests/effects/ExpansionBoundary.cpp", ROOT / "native/ChmDraft.cpp",
           ROOT / "native/effects/CHMEffects.cpp", ROOT / "native/effects/CHMState.cpp",
           ROOT / "native/specials/CHMSpecials.cpp", ROOT / "native/effects/CHMCities.cpp",
           ROOT / "native/extra/CHMExtra.cpp", ROOT / "native/extra/CHMEconomy.cpp",
           ROOT / "native/terrain/CHMTerrain.cpp",
           ROOT / "native/units/CHMUnits.cpp", ROOT / "native/units/CHMUnitState.cpp",
           ROOT / "native/units/OwnerPromotions.cpp",
           ROOT / "native/nuclear/CHMNuclear.cpp", ROOT / "native/atlantis/Atlantis.cpp"]
    includes = [ROOT / "tests/effects", ROOT / "native", ROOT / "native/effects",
                ROOT / "native/specials", ROOT / "native/extra", ROOT / "native/units", ROOT / "native/nuclear", ROOT / "native/terrain"]
    with tempfile.TemporaryDirectory(prefix="chm-effects-") as scratch:
        scratch = Path(scratch)
        if args.sdk:
            runpy.run_path(str(ROOT / "tests/unit_sdk_hooks.py"))["write_unit_hooks"](args.sdk.resolve(), scratch)
        # Both normal picks and developer grants use this exact production reward path.
        engine = (ROOT / "native/ChmEngine.cpp").read_text()
        grant = engine[engine.index("void ChmEngine::grantEffect("):]
        (scratch / "PickedReward.inc").write_text(grant[grant.index("{")+1:grant.index("\n}")])
        pool = (ROOT / "native/poolp/PoolPEconomy.cpp").read_text(encoding="utf-8")
        scout, = (line for line in pool.splitlines() if "if(k==Immunity)" in line)
        (scratch / "ScoutGrant.inc").write_text(scout+"\n")
        # The real .cpp files use these Firaxis include names. Their test representations
        # are defined together in tests/effects/CvGameCoreDLLPCH.h.
        for source in cpp:
            for name in re.findall(r'^#include "(Cv[^"/]+\.h)"', source.read_text(), re.M):
                if name != "CvGameCoreDLLPCH.h":
                    (scratch / name).write_text('#include "CvGameCoreDLLPCH.h"\n')
        db = sqlite3.connect(":memory:")
        db.executescript((ROOT / "gameplay/CHM_Rules.sql").read_text(encoding="utf-8"))
        db.execute("CREATE TABLE IconTextureAtlases(Atlas,IconSize,Filename,IconsPerRow,IconsPerColumn)")
        db.execute("CREATE TABLE UnitPromotions(Type,Description,Help,CannotBeChosen,LostWithUpgrade,"
                   "MovesChange,VisibilityChange,PortraitIndex,IconAtlas,ExtraNavalMovement,EmbarkExtraVisibility,CombatPercent,"
                   "CanMoveAfterAttacking,CaptureDefeatedEnemy)")
        db.execute("CREATE TABLE CHM_PromotionText(Type PRIMARY KEY,EnglishName,EnglishHelp,ChineseName,ChineseHelp)")
        db.executescript((ROOT/"gameplay/stock/ZZOwnerPromotions.sql").read_text(encoding="utf-8"))
        for promo,ability in (("PRIZE_CREW","CaptureDefeatedEnemy"),("SHOOT_AND_SCOOT","CanMoveAfterAttacking"),
                              ("EYES_ON_THE_ROAD","VisibilityChange")):
            assert db.execute(f"SELECT LostWithUpgrade,CannotBeChosen,{ability} FROM UnitPromotions WHERE Type=?",
                              ("PROMOTION_CHM_"+promo,)).fetchall()==[(1,1,1)]
        for path in sorted((ROOT/"gameplay").glob("*Promotions.sql")):
            db.executescript(path.read_text(encoding="utf-8"))
        db.executescript((ROOT/"gameplay/stock/ZZUnitPromotions.sql").read_text(encoding="utf-8"))
        for promo in ("THIRD_HIT","DRAW_SWORD","COAST_GUARD","FRONT_DESK","GLASS_CANNON","HUNTER","CARTOGRAPHER","DIPLOMATIC_IMMUNITY"):
            assert db.execute("SELECT LostWithUpgrade,CannotBeChosen FROM UnitPromotions WHERE Type=?",
                              ("PROMOTION_CHM_"+promo,)).fetchall()==[(0,1)]
        travel_rows = ['{"%s",{%s}}' % (key,",".join(str(n or 0) for n in vals))
                       for key,*vals in db.execute("SELECT Type,MovesChange,VisibilityChange,ExtraNavalMovement,"
                           "EmbarkExtraVisibility,LostWithUpgrade FROM UnitPromotions "
                           "WHERE MovesChange OR VisibilityChange OR ExtraNavalMovement OR EmbarkExtraVisibility")]
        (scratch / "TravelStats.h").write_text("static const std::pair<const char*,TravelInfo> travelStats[]={\n"
                                               +",\n".join(travel_rows)+"\n};\n")
        db.executescript((ROOT/"gameplay/CHM_ZRoundValues.sql").read_text(encoding="utf-8"))
        rows = ["{%d,%s,{%s}}" % (card,json.dumps(key),",".join(map(str,vals)))
                for card,key,*vals in db.execute("SELECT CardID,Name,R1,R2,R3,R4,R5,R6,R7,R8,SpeedScaled FROM CHM_RoundValues ORDER BY CardID,Name")]
        (scratch / "ParamRows.h").write_text("static const Row rows[]={\n"+",\n".join(rows)+"\n};\n")
        (scratch / "ChmEngine.h").write_text('#include "CvGameCoreDLLPCH.h"\n')
        includes.insert(0,scratch)
        compiler = args.compiler or shutil.which("c++") or shutil.which("clang++") or shutil.which("cl")
        binary = scratch / ("effects.exe" if os.name=="nt" else "effects")
        if compiler and Path(compiler).name.lower() not in ("cl","cl.exe"):
            subprocess.run([compiler, "-std=c++17", *(["-DCHM_DEV_PANEL"] if args.dev_panel else []), *("-I"+str(p) for p in includes),
                            *map(str,cpp), "-o", str(binary)], cwd=scratch,check=True)
        else:
            vs = None
            if not compiler:
                installer = Path(os.environ["ProgramFiles(x86)"]) / "Microsoft Visual Studio/Installer/vswhere.exe"
                location = subprocess.check_output([str(installer), "-latest","-products","*","-requires",
                    "Microsoft.VisualStudio.Component.VC.Tools.x86.x64","-property","installationPath"],text=True).strip()
                vs = Path(location) / "VC/Auxiliary/Build/vcvars64.bat"
                if not vs.is_file():
                    parser.error("Install a C++17 compiler or pass --compiler")
            cmd = [compiler or "cl", "/nologo","/std:c++17","/EHsc", *(["/DCHM_DEV_PANEL"] if args.dev_panel else []), *("/I"+str(p) for p in includes),
                   *map(str,cpp), "/Fe:"+str(binary)]
            script = scratch / "compile.cmd"
            script.write_text("@echo off\n" + (f'call "{vs}" >nul\nif errorlevel 1 exit /b 1\n' if vs else "")
                              + subprocess.list2cmdline(cmd)+"\n")
            subprocess.run(["cmd","/d","/c",str(script)],cwd=scratch,check=True)
        subprocess.run([str(binary)],cwd=scratch,check=True)


if __name__=="__main__":
    main()
