"""Run the engineering code and patched BNW build, range and movement checks."""
import argparse
import os
from pathlib import Path
import runpy
import shutil
import sqlite3
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def spotter_bindings(db):
    units = []
    for unit, filename, tech, sight in (("OBSERVATION_BALLOON", "ObservationBalloon", "MILITARY_SCIENCE", 2),
                                        ("DRONE", "Drone", "RADAR", 3)):
        row, = db.execute("""
            SELECT u.ID,u.UnitArtInfo,u.PrereqTech,u.BaseSightRange,u.Domain,u.Combat,u.Range,
                   u.IconAtlas,u.PortraitIndex,u.UnitFlagAtlas,u.UnitFlagIconOffset
            FROM Units u
            JOIN UnitClasses c ON c.DefaultUnit=u.Type AND c.Type=u.Class
            JOIN ArtDefine_UnitInfos a ON a.Type=u.UnitArtInfo
            WHERE u.Type=?""", ("UNIT_CHM_" + unit,))
        units.append(row[:2])
        portrait, flag = f"CHM_{unit}_ATLAS", f"CHM_{unit}_FLAG_ATLAS"
        assert row[2:] == ("TECH_" + tech, sight, "DOMAIN_LAND", 0, 0, portrait, 0, flag, 0), row
        icons = db.execute("""
            SELECT Atlas,IconSize,Filename,IconsPerRow*1,IconsPerColumn*1 FROM IconTextureAtlases
            WHERE Atlas IN (?,?) ORDER BY IconSize DESC""", (portrait, flag)).fetchall()
        assert icons == [(portrait, size, f"CHM_{filename}{size}.dds", 1, 1)
                         for size in (256, 128, 80, 64, 45)] + [(flag, 32, f"CHM_{filename}Flag32.dds", 1, 1)], icons
    return units


def build_bindings(db):
    ids = []
    for action, tech, card, filename in (("CANAL", "MACHINERY", "P153", "Canal"),
                                          ("ATLANTIS_PLATFORM", "COMPASS", "P143", "AtlanteanPlatform")):
        row, = db.execute("""
            SELECT b.ID,i.ID,b.PrereqTech,b.ShowInTechTree,b.Kill,b.Help,b.IconAtlas,b.IconIndex,
                   i.IconAtlas,i.PortraitIndex,t.EnglishName,t.ChineseName,h.EnglishHelp,h.ChineseHelp
            FROM Builds b JOIN Improvements i ON i.Type=b.ImprovementType
            JOIN CHM_BuildText t ON t.Type=b.Type JOIN CHM_ImprovementText h ON h.Type=i.Type
            WHERE b.Type=?""", ("BUILD_CHM_" + action,))
        ids.append(row[:2])
        atlas = f"CHM_{action}_ATLAS"
        assert row[2:10] == ("TECH_" + tech, 1, 0, None, atlas, 0, atlas, 0), row
        assert all(card in text for text in row[10:]), row
        icons = db.execute("""SELECT IconSize,Filename FROM IconTextureAtlases
                              WHERE Atlas=? ORDER BY IconSize""", (atlas,)).fetchall()
        assert icons == [(size, f"CHM_{filename}{size}.dds") for size in (36, 45, 50, 64, 256)], icons
        for size, file in icons:
            dds = (ROOT / "ui" / file).read_bytes()
            assert dds[:4] == b"DDS " and dds[12:20] == size.to_bytes(4, "little") * 2, file
    return ids


def canal_models(db):
    art = ROOT / "art/improvements"
    base = "ART_DEF_IMPROVEMENT_CHM_CANAL"
    assert db.execute("""SELECT Type,ArtDefineTag FROM Improvements
                         WHERE Type GLOB 'IMPROVEMENT_CHM_CANAL*'""").fetchall() == [
        ("IMPROVEMENT_CHM_CANAL", base)]
    rows = db.execute("""
        SELECT t.Type,l.State,l.Model,l.TerrainContour,l.Scale,s.Asset
        FROM ArtDefine_LandmarkTypes t JOIN ArtDefine_Landmarks l ON t.Type=l.ImprovementType
        JOIN ArtDefine_StrategicView s ON t.Type=s.StrategicViewType
        WHERE t.Type GLOB 'ART_DEF_IMPROVEMENT_CHM_CANAL*' ORDER BY t.Type,l.State""").fetchall()
    expected = []
    for i in range(576 + 63):
        icon = "CHM_SV_Canal.dds" if i < 576 else "CHM_SV_Quay.dds"
        for state in ("Constructed", "Pillaged", "UnderConstruction"):
            model = f"CHM_Canal_{i}.fxsxml" if state == "Constructed" else "CHM_Canal_Works.fxsxml"
            expected.append((base if not i else f"{base}_{i}", state, model, 1, 1.0, icon))
    assert rows == sorted(expected)
    dds = (art / "CHM_SV_Canal.dds").read_bytes()
    assert dds[:4] == b"DDS " and dds[84:88] == b"DXT5" and len(dds) == 87536
    return rows


def stock_values(cache):
    with sqlite3.connect(cache.resolve().as_uri() + "?mode=ro", uri=True) as src, sqlite3.connect(":memory:") as db:
        src.backup(db)
        stock = ROOT / "gameplay/stock"
        atlantis = (stock / "Atlantis.sql").read_text(encoding="utf8")
        db.executescript(atlantis)
        engineering = (stock / "ZEngineering.sql").read_text(encoding="utf8")
        old = db.execute("SELECT ID FROM Improvements WHERE Type='IMPROVEMENT_CHM_CANAL'").fetchone()
        db.executescript(engineering)
        if old:
            assert db.execute("SELECT ID FROM Improvements WHERE Type='IMPROVEMENT_CHM_CANAL'").fetchone() == old
        units = spotter_bindings(db)
        models = canal_models(db)
        # Simulate a fresh install even if the cache already contained Beta 1.0.8.
        db.executescript("""
            DELETE FROM Improvements WHERE Type='IMPROVEMENT_CHM_CANAL';
            DELETE FROM ArtDefine_Landmarks WHERE ImprovementType GLOB 'ART_DEF_IMPROVEMENT_CHM_CANAL*';
            DELETE FROM ArtDefine_StrategicView WHERE StrategicViewType GLOB 'ART_DEF_IMPROVEMENT_CHM_CANAL*';
            DELETE FROM ArtDefine_LandmarkTypes WHERE Type GLOB 'ART_DEF_IMPROVEMENT_CHM_CANAL*';
        """)
        db.executescript(engineering)
        assert canal_models(db) == models
        actions = build_bindings(db)
        # The previous release registered 26 graphical appearances in Improvements.
        db.execute("""INSERT INTO Improvements (Type,Description,ArtDefineTag,GraphicalOnly)
                      VALUES ('IMPROVEMENT_CHM_CANAL_SAND_OPEN_NE','Canal','ART_DEF_IMPROVEMENT_CHM_CANAL_SAND_OPEN_NE',1)""")
        db.execute("UPDATE Improvements SET ArtDefineTag='ART_DEF_IMPROVEMENT_POLDER' WHERE Type='IMPROVEMENT_CHM_CANAL'")
        # Reproduce the hidden Dev 29 Canal and the platform's Fishing Boat tooltip.
        db.execute("UPDATE Builds SET ShowInTechTree=0,IconAtlas='UNIT_ACTION_ATLAS' WHERE Type='BUILD_CHM_CANAL'")
        db.execute("UPDATE Builds SET Help='TXT_KEY_BUILD_CONSUMED_HELP' WHERE Type='BUILD_CHM_ATLANTIS_PLATFORM'")
        db.execute("DELETE FROM IconTextureAtlases WHERE Atlas IN ('CHM_CANAL_ATLAS','CHM_ATLANTIS_PLATFORM_ATLAS')")
        # Restore the old airship and helicopter icon bindings in the in-memory cache.
        db.execute("""UPDATE Units SET IconAtlas='EXPANSION_SCEN_UNIT_ATLAS',PortraitIndex=8,
                      UnitFlagAtlas='EXPANSION_SCEN_UNIT_FLAG_ATLAS',UnitFlagIconOffset=8
                      WHERE Type='UNIT_CHM_OBSERVATION_BALLOON'""")
        helicopter = db.execute("""SELECT IconAtlas,PortraitIndex,UnitFlagAtlas,UnitFlagIconOffset
                                   FROM Units WHERE Type='UNIT_HELICOPTER_GUNSHIP'""").fetchone()
        db.execute("""UPDATE Units SET IconAtlas=?,PortraitIndex=?,UnitFlagAtlas=?,UnitFlagIconOffset=?
                      WHERE Type='UNIT_CHM_DRONE'""", helicopter)
        db.execute("""DELETE FROM IconTextureAtlases WHERE Atlas IN ('CHM_OBSERVATION_BALLOON_ATLAS',
                      'CHM_OBSERVATION_BALLOON_FLAG_ATLAS','CHM_DRONE_ATLAS','CHM_DRONE_FLAG_ATLAS')""")
        for _ in range(2):
            db.executescript(atlantis)
            db.executescript(engineering)
            assert spotter_bindings(db) == units
            assert build_bindings(db) == actions
            assert canal_models(db) == models
        assert db.execute("SELECT UnitClassType FROM Unit_ClassUpgrades WHERE UnitType='UNIT_CHM_OBSERVATION_BALLOON'").fetchall() == [("UNITCLASS_CHM_DRONE",)]
        assert db.execute("SELECT UnitType FROM Unit_Builds WHERE BuildType='BUILD_CHM_CANAL'").fetchall() == [("UNIT_WORKER",)]
        result = []
        for table, field, key in (("Builds", "Time", "BUILD_CHM_CANAL"), ("Builds", "Time", "BUILD_ROAD"),
                                  ("GameSpeeds", "BuildPercent", "GAMESPEED_QUICK"), ("Eras", "BuildPercent", "ERA_ANCIENT"),
                                  ("Terrains", "BuildModifier", "TERRAIN_GRASS"), ("Units", "WorkRate", "UNIT_WORKER")):
            result.append(db.execute(f"SELECT {field} FROM {table} WHERE Type=?", (key,)).fetchone()[0])
        assert db.execute("SELECT PrereqTech FROM Builds WHERE Type='BUILD_CHM_CANAL'").fetchone() == ("TECH_MACHINERY",)
        assert db.execute("SELECT PrereqTech FROM Builds WHERE Type='BUILD_ROAD'").fetchone() == ("TECH_THE_WHEEL",)
        return result


def stage(sdk, work):
    name = "CvGameCoreDLL_Expansion2"
    project = work / "sdk" / name
    (project / "Lua").mkdir(parents=True)
    config = name + ".vs2013.vcxproj"
    shutil.copyfile(sdk / name / config, project / config)
    runpy.run_path(str(ROOT / "native/integration/apply_sdk.py"))["apply"](sdk, project.parent)

    def method(src, sig, end="\n}"):
        text = (project / (src + ".cpp")).read_text(encoding="latin1")
        start = text.index(sig)
        return text[start:text.index(end, start) + len(end)]

    # Use the actual BNW access check, with the fixture providing only clear,
    # no-cost tiles and no civilization-specific improvement restrictions.
    gate = method("CvPlayer", "bool CvPlayer::canBuild(")
    gate = gate[:gate.index("// Is this an improvement")] + "return true;\n}"
    city = method("CvUnit", "int CvUnit::GetMaxRangedCombatStrength(")
    city = city[city.index("iTempModifier = cityAttackModifier();"):city.index("// Nearby unit sapping")]
    for sig in ("bool CvUnit::CanUpgradeRightNow(", "UnitTypes CvUnit::GetUpgradeUnitType(", "CvUnit* CvUnit::DoUpgrade("):
        assert "canTrain(" not in method("CvUnit", sig)
    assert "ChmEngineering::IsSpotter(eUnit)" in method("CvPlayer", "bool CvPlayer::canTrain(")
    layout = method("CvPlot", "void CvPlot::updateLayout(")
    assert layout.index("ChmEngineering::CanalArt(") < layout.index("ROAD_UNDER_CONSTRUCTION")
    for sig in ("void CvPlot::setPlotType(", "bool CvPlot::setRevealedImprovementType(", "bool CvPlot::setRevealed(",
                "void CvPlot::setPlotCity(", "void CvPlot::SetImprovementPillaged(",
                "PlotVisibilityChangeResult CvPlot::changeVisibilityCount("):
        assert "ChmEngineering::RefreshCanalNeighbours(" in method("CvPlot", sig)
    assert "ChmEngineering::RefreshCanalNeighbours(" in method("CvCity", "bool CvCity::setRevealed(")
    render = [
        method("CvDllContext", "int CvDllGameContext::GetNumImprovementInfos("),
        method("CvDllContext", "ICvImprovementInfo1* CvDllGameContext::GetImprovementInfo("),
        method("CvDllImprovementInfo", "CvDllImprovementInfo::CvDllImprovementInfo("),
        method("CvDllImprovementInfo", "const char* CvDllImprovementInfo::GetType() const"),
        method("CvDllImprovementInfo", "const char* CvDllImprovementInfo::GetArtDefineTag() const"),
    ]
    # Launch both cost paths from the same hooks used for real moves and A*.
    for path in ("PathCost", "PathAdd", "IgnoreUnitsCost", "IgnoreUnitsPathAdd"):
        cost = "MovementCostNoZOC" if path.startswith("Ignore") else "MovementCost"
        assert "CvUnitMovement::" + cost + "(" in method("CvAStar", "int " + path + "(")
    assert "pUnit->getDomainType() == DOMAIN_LAND && !pUnit->canEmbarkOnto" in method("CvAStar", "int IgnoreUnitsCost(")
    assert "ChmEngineering::SharesLandSlot" in method("CvUnit", "bool CvUnit::CanSwapWithUnitHere(")
    assert "ChmEngineering::SharesLandSlot" in (project / "CvUnitMission.cpp").read_text(encoding="latin1")
    movement = [
        method("CvTreasury", "int CvTreasury::GetImprovementGoldMaintenance("),
        method("CvPlot", "bool CvPlot::isCoastalLand("),
        method("CvPlot", "bool CvPlot::canTrain("),
        method("CvAStar", "void TradePathInitialize("),
        method("CvAStar", "int TradeRouteWaterPathCost("),
        method("CvAStar", "int TradeRouteWaterValid("),
        method("CvAStar", "int WaterRouteValid("),
        method("CvUnitMovement", "void CvUnitMovement::GetCostsForMove("),
        method("CvUnitMovement", "bool CvUnitMovement::ConsumesAllMoves("),
        method("CvUnitMovement", "bool CvUnitMovement::CostsOnlyOne("),
        method("CvUnitMovement", "bool CvUnitMovement::IsSlowedByZOC("),
        method("CvUnitMovement", "int CvUnitMovement::MovementCost("),
        method("CvUnitMovement", "int CvUnitMovement::MovementCostNoZOC("),
        method("CvPlot", "int CvPlot::movementCost("),
        method("CvPlot", "bool CvPlot::isValidDomainForAction("),
        method("CvPlot", "int CvPlot::getNumFriendlyUnitsOfType("),
        method("CvUnit", "bool CvUnit::canEnterTerrain("),
        method("CvUnit", "bool CvUnit::PlotValid("),
        method("CvUnit", "bool CvUnit::IsCanDefend("),
        method("CvUnit", "int CvUnit::SearchRange("),
    ]
    # Both the player and trait vectors read Beta 1.0's smaller yield table.
    migrations = []
    for file in ("CvPlayer", "CvTraitClasses"):
        text = (project / (file + ".cpp")).read_text(encoding="latin1")
        code = text.split("kStream >> m_ppaaiImprovementYieldChange;", 1)[1].split("kStream >>", 1)[0]
        migrations.append(f"void load{file}(YieldTable& m_ppaaiImprovementYieldChange) {{" + code + "}")

    def engineering(name):
        body = (project / "engineering" / (name + ".cpp")).read_text()
        return "\n".join(line for line in body.splitlines() if not line.startswith("#include"))

    (work / "trade_cache.inc").write_text(method("CvAStar", "struct TradePathCacheData", "\n};"), encoding="ascii")
    (work / "canal_units.inc").write_text(engineering("CanalUnits"), encoding="ascii")
    (work / "canal_cities.inc").write_text(engineering("CanalCities") + "\n" +
        method("CvBuildingClasses", "int CvCityBuildings::GetNumActiveBuilding("), encoding="ascii")
    (work / "actual.inc").write_text("\n".join((
        "namespace ChmPoolSG {", method("poolsg/Events", "static int bumpTeams[2]", "\n    }"), "}",
        engineering("CHMEngineering"), engineering("CanalTrade"),
        method("CvCity", "bool CvCity::isCoastal("),
        method("CvUnit", "bool CvUnit::canMakeTradeRoute("),
        method("CvUnit", "bool CvUnit::canChangeTradeUnitHomeCity("),
        method("CvUnit", "bool CvUnit::canChangeTradeUnitHomeCityAt("),
        gate, method("CvPlot", "int CvPlot::getBuildTime("),
        method("CvPlot", "bool CvPlot::isValidDomainForLocation("),
        method("CvUnit", "int CvUnit::GetRange() const"),
        "int CvUnit::cityBonus(bool bAttacking, bool bForRangedAttack) const { int iTempModifier, iModifier=0;",
        city, "return iModifier; }", *migrations, *movement, *render)), encoding="ascii")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdk", type=Path, required=True, help="Unmodified CvGameCoreSource")
    parser.add_argument("--stock", type=Path, required=True, help="BNW Civ5DebugDatabase.db")
    args = parser.parse_args()
    values = stock_values(args.stock)
    runpy.run_path(str(HERE / "canal_models.py"))["check"]()
    with tempfile.TemporaryDirectory(prefix="chm-engineering-") as folder:
        work = Path(folder)
        stage(args.sdk, work)
        run_fixture(work, "Engineering", values)
        run_fixture(work, "CanalUnits", [])
        run_fixture(work, "CanalCities", [])


def run_fixture(work, name, args):
    cpp = HERE / (name + ".cpp")
    program = work / (name + ".exe" if os.name == "nt" else name)
    compiler = shutil.which("c++") or shutil.which("clang++")
    if compiler:
        subprocess.run([compiler, "-std=c++17", "-I" + str(work), cpp, "-o", program], check=True)
    else:
        vswhere = Path(os.environ["ProgramFiles(x86)"]) / "Microsoft Visual Studio/Installer/vswhere.exe"
        vs = Path(subprocess.check_output([vswhere, "-latest", "-products", "*", "-requires",
            "Microsoft.VisualStudio.Component.VC.Tools.x86.x64", "-property", "installationPath"], text=True).strip())
        cmd = ["cl", "/nologo", "/EHsc", "/std:c++17", "/I" + str(work), str(cpp), "/Fe:" + str(program)]
        bat = work / "compile.cmd"
        bat.write_text('@echo off\ncall "' + str(vs / "VC/Auxiliary/Build/vcvars64.bat") +
                       '" >nul\nif errorlevel 1 exit /b 1\n' + subprocess.list2cmdline(cmd))
        subprocess.run(["cmd", "/d", "/c", str(bat)], cwd=work, check=True)
    subprocess.run([program, *map(str, args)], cwd=work, check=True)


if __name__ == "__main__":
    main()
