"""Use BNW's unit commands, Worker builds, ship movement and trade pathfinder."""


def apply(edit):
    inc = '#include "CvGameCoreDLLPCH.h"'
    for file in ("CvPlayer.cpp", "CvUnit.cpp", "CvPlot.cpp", "CvAStar.cpp"):
        edit(file, inc, inc + '\n#include "engineering/CHMEngineering.h"')

    # Production costs are used for a normal Gold upgrade. Only the card
    # grants a Balloon or Drone, and moving either changes the aura immediately.
    w = edit.within
    a = "CvUnitEntry* pUnitInfoPtr = GC.getUnitInfo(eUnit);"
    w("CvPlayer.cpp", "bool CvPlayer::canTrain(", a,
      "if (ChmEngineering::IsSpotter(eUnit)) return false;\n\t" + a)
    w("CvUnit.cpp", "int CvUnit::GetRange() const",
      "return (m_pUnitInfo->GetRange() + m_iExtraRange);",
      "return m_pUnitInfo->GetRange() + m_iExtraRange + "
      "((m_iExtraRange == 0 && ChmEngineering::SiegeSupport(*this) != ChmEngineering::None) ? 1 : 0);")
    a = "iTempModifier = cityAttackModifier();"
    w("CvUnit.cpp", "int CvUnit::GetMaxRangedCombatStrength(", a, a +
      "\n\t\tif (bAttacking && bForRangedAttack && ChmEngineering::SiegeSupport(*this) == ChmEngineering::Drone) iTempModifier += 10;")

    # Keep normal terrain, technology, ownership, feature and Worker checks.
    a = "CvBuildInfo& thisBuildInfo = *GC.getBuildInfo(eBuild);"
    w("CvPlot.cpp", "bool CvPlot::canBuild(", a,
      "if (!ChmEngineering::AllowsBuild(*this, ePlayer, eBuild)) return false;\n\t" + a)
    # A ship can rest on a Canal as it can in a coastal city. The plot stays
    # land for other actions, so the ship can't pillage its own passage.
    w("CvUnit.cpp", "bool CvUnit::canEnterTerrain(",
      "if(!enterPlot.isWater() && !canMoveAllTerrain())",
      "if(!enterPlot.isWater() && !canMoveAllTerrain() && !ChmEngineering::IsCanal(enterPlot))")
    w("CvUnit.cpp", "bool CvUnit::PlotValid(",
      "if(pPlot->isWater() || canMoveAllTerrain())",
      "if(pPlot->isWater() || canMoveAllTerrain() || ChmEngineering::IsCanal(*pPlot))")
    w("CvPlot.cpp", "bool CvPlot::isValidDomainForLocation(", "return isCity();",
      "return isCity() || (unit.getDomainType() == DOMAIN_SEA && ChmEngineering::IsCanal(*this));")
    # Route Cargo Ships as through a coastal city, including the exit into a
    # different water area. No change to land trade or the map's area IDs.
    for func, var in (("TradeRouteWaterPathCost", "pToPlot"),
                      ("TradeRouteWaterValid", "pNewPlot"),
                      ("TradeRouteWaterValid", "pParentPlot")):
        w("CvAStar.cpp", f"int {func}(", f"!{var}->isCity()",
          f"!{var}->isCity() && !ChmEngineering::IsCanal(*{var})")
    a = "SetImprovedByGiftFromMajor(bGiftFromMajor);"
    w("CvPlot.cpp", "void CvPlot::setImprovementType(", a, a +
      '\n\t\tif (eOldImprovement == GC.getInfoTypeForString("IMPROVEMENT_CHM_CANAL")) verifyUnitValidPlot();')
    w("CvPlot.cpp", "void CvPlot::SetImprovementPillaged(", "setLayoutDirty(true);",
      'setLayoutDirty(true);\n\t\tif (bPillaged && getImprovementType() == GC.getInfoTypeForString("IMPROVEMENT_CHM_CANAL")) verifyUnitValidPlot();')

    # Unlike the hashed build/unit arrays, these vectors load with the exact
    # length written by Beta 1.0. Append zero entries for the two spotter
    # classes and Canal so a resumed match can use them without changing format.
    for file, field, kind, anchor in (
        ("CvPlayer", "m_paiUnitClassCount", "UnitClass", ""),
        ("CvPlayer", "m_paiUnitClassMaking", "UnitClass", ""),
        ("CvUnit", "m_unitClassModifier", "UnitClass", "kStream >> m_syncArchive;"),
        ("CvTraitClasses", "m_abNoTrain", "UnitClass", "m_abNoTrain.push_back(bValue);\n\t}"),
        ("CvCity", "m_paiImprovementFreeSpecialists", "Improvement", ""),
        ("CvPlayer", "m_paiImprovementCount", "Improvement", ""),
    ):
        a = anchor or f"kStream >> {field};"
        count = f"GC.getNum{kind}Infos()"
        edit(file + ".cpp", a, a + f"\n\tif ({field}.size() < (size_t){count}) {field}.resize({count});")

    # Firaxis::Array has no constructor that initializes its individual yields.
    a = "kStream >> m_ppaaiImprovementYieldChange;"
    for file in ("CvPlayer.cpp", "CvTraitClasses.cpp"):
        edit(file, a, a + """
    if (m_ppaaiImprovementYieldChange.size() < (size_t)GC.getNumImprovementInfos())
    {
        Firaxis::Array<int, NUM_YIELD_TYPES> emptyYields;
        memset(&emptyYields, 0, sizeof(emptyYields));
        m_ppaaiImprovementYieldChange.resize(GC.getNumImprovementInfos(), emptyYields);
    }""")
