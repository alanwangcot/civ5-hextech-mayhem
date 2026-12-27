"""Use BNW's unit commands, Worker builds, ship movement and trade pathfinder."""


import runpy
from pathlib import Path


def apply(edit):
    runpy.run_path(str(Path(__file__).with_name("canal_trade_hooks.py")))["apply"](edit)
    inc = '#include "CvGameCoreDLLPCH.h"'
    for file in ("CvPlayer.cpp", "CvUnit.cpp", "CvCity.cpp", "CvPlot.cpp", "CvAStar.cpp", "CvUnitMovement.cpp", "CvUnitMission.cpp", "CvMinorCivAI.cpp", "CvCityStrategyAI.cpp"):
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
    a = "if(pAdjacentPlot->isWater())"
    w("CvPlot.cpp", "bool CvPlot::isCoastalLand(", a,
      "if(isCity() && ChmEngineering::IsCanal(*pAdjacentPlot)) return true;\n\t\t\t" + a)
    # Only the city center gets P154 coastal status. Keep physical shore,
    # area IDs and adjacent improvement sites unchanged.
    w("CvPlot.cpp", "bool CvPlot::isCoastalLand(", "\n\treturn false;\n}",
      "\n\treturn ChmEngineering::LandAhoyPort(*this);\n}")
    # Eligible inland ports have no adjacent water area for the AI to count.
    w("CvCityStrategyAI.cpp", "void CvCityStrategyAI::ChooseProduction(", "else // this should never happen, but...",
      "else if (!ChmEngineering::HasLandAhoy(m_pCity->getOwner()))")
    w("CvAStar.cpp", "int WaterRouteValid(", "if(pNewPlot->isWater())",
      "if(pNewPlot->isWater() || ChmEngineering::IsCanal(*pNewPlot))")
    # A ship can rest on a Canal as it can in a coastal city. The plot stays
    # land for other actions, so the ship can't pillage its own passage.
    w("CvUnit.cpp", "bool CvUnit::canEnterTerrain(",
      "if(!enterPlot.isWater() && !canMoveAllTerrain())",
      "if(!enterPlot.isWater() && !canMoveAllTerrain() && !ChmEngineering::IsCanal(enterPlot) && "
      "!ChmEngineering::CanSail(*this, enterPlot))")
    # BNW normally approaches cities only from water. Without this check
    # its city exception also permits a land ship to enter a dry inland city.
    a = "!enterPlot.isFriendlyCity(*this, true) && !enterPlot.isEnemyCity(*this)"
    w("CvUnit.cpp", "bool CvUnit::canEnterTerrain(", a,
      "(" + a + ") || (ChmEngineering::LandShip(*this) && !enterPlot.isCoastalLand(0))")
    w("CvUnit.cpp", "bool CvUnit::PlotValid(",
      "if(pPlot->isWater() || canMoveAllTerrain())",
      "if(pPlot->isWater() || canMoveAllTerrain() || ChmEngineering::IsCanal(*pPlot) || "
      "ChmEngineering::CanSail(*this, *pPlot))")
    w("CvPlot.cpp", "bool CvPlot::isValidDomainForLocation(", "return isCity();",
      "return isCity() || (unit.getDomainType() == DOMAIN_SEA && "
      "(ChmEngineering::IsCanal(*this) || ChmEngineering::CanSail(unit, *this)));")
    # Ships can defend in a Canal and P154 ships can also defend on land. Keep the water-only domain checks
    # for torpedoes, pillaging and other actions separate from movement.
    w("CvUnit.cpp", "bool CvUnit::IsCanDefend(",
      "if(!pPlot->isValidDomainForAction(*this))",
      "if(!pPlot->isValidDomainForAction(*this) && !(getDomainType() == DOMAIN_SEA && "
      "ChmEngineering::IsCanal(*pPlot)) && !ChmEngineering::CanSail(*this, *pPlot))")
    w("CvUnit.cpp", "bool CvUnit::jumpToNearestValidPlot(",
      "|| pLoopPlot->isWater())", "|| pLoopPlot->isWater() || ChmEngineering::IsCanal(*pLoopPlot) || ChmEngineering::CanSail(*this, *pLoopPlot))")
    # BNW rechecks units when Open Borders ends, but a loss of friendship
    # normally just lets the city-state charge influence for trespassing.
    a = "else if(bWasAboveFriendsThreshold && !bNowAboveFriendsThreshold)\n\t{"
    w("CvMinorCivAI.cpp", "void CvMinorCivAI::DoFriendshipChangeEffects(", a, a +
      "\n\t\tif (ChmEngineering::HasLandAhoy(ePlayer))"
      "\n\t\t\tChmEngineering::RecheckLandShips(GET_PLAYER(ePlayer));")
    # Apply the same land combat slot to both directions of a move and swap.
    # Do not change AreUnitsOfSameType globally: it also controls prize ships.
    a = "pLoopUnit->AreUnitsOfSameType(*pUnit, bPretendEmbarked)"
    w("CvPlot.cpp", "int CvPlot::getNumFriendlyUnitsOfType(", a,
      a + " || ChmEngineering::SharesLandSlot(*this, *pLoopUnit, *pUnit)")
    a = "AreUnitsOfSameType(*pLoopUnit)"
    w("CvUnit.cpp", "bool CvUnit::CanSwapWithUnitHere(", a,
      a + " || ChmEngineering::SharesLandSlot(swapPlot, *this, *pLoopUnit)")
    a = "pUnit2->AreUnitsOfSameType(*(hUnit))"
    edit("CvUnitMission.cpp", a,
         "(" + a + " || ChmEngineering::SharesLandSlot(*pTargetPlot, *pUnit2, *hUnit))")

    # Both ordinary A* and ignore-units A* call the movement cost routines.
    # Going ashore or back to water ends the move. Ashore, stay below the fog
    # and ZOC checks but bypass road and feature pricing. Entering a port
    # city keeps BNW's one-point cost from either land or water.
    move = "CvUnitMovement.cpp"
    a = "if(!pToPlot->isRevealed(pUnit->getTeam()) && pUnit->isHuman())"
    w(move, "bool CvUnitMovement::ConsumesAllMoves(", a,
      "if(ChmEngineering::ChangesShore(*pUnit, *pFromPlot, *pToPlot)) return true;\n\t" + a)
    a = "if(!pToPlot->isValidDomainForAction(*pUnit))"
    w(move, "bool CvUnitMovement::CostsOnlyOne(", a,
      "if(ChmEngineering::SailingCost(*pUnit, *pToPlot) > 0) return false;\n\t" + a)
    a = "CvPlayerAI& kPlayer = GET_PLAYER(pUnit->getOwner());"
    w(move, "void CvUnitMovement::GetCostsForMove(", a, """const int sailing = ChmEngineering::SailingCost(*pUnit, *pToPlot);
    if (sailing > 0)
    {
        iRegularCost = iRouteCost = iRouteFlatCost = sailing;
        return;
    }
    """ + a)
    a = "bool bRiverCrossing = pFromPlot->isRiverCrossing(directionXY(pFromPlot, pToPlot))"
    w(move, "void CvUnitMovement::GetCostsForMove(", a,
      a + " || ChmEngineering::CanalCrossing(*pUnit, *pToPlot)")
    # On land a ship is held back by enemy land units but does not hold them back.
    a = "DomainTypes unit_domain_type = pUnit->getDomainType();"
    w(move, "bool CvUnitMovement::IsSlowedByZOC(", a, a +
      "\n\t\tif(ChmEngineering::CanSail(*pUnit, *pToPlot)) unit_domain_type = DOMAIN_LAND;")
    a = "DomainTypes loop_unit_domain_type = pLoopUnit->getDomainType();"
    w(move, "bool CvUnitMovement::IsSlowedByZOC(", a,
      "if(ChmEngineering::IgnoresZOC(*pUnit, *pLoopUnit, *pAdjPlot)) continue;\n\t\t\t\t\t\t" + a)
    # Only land units embark. Ships can exit ports and Canals normally.
    a = "!pUnit->canEmbarkOnto(*pFromPlot, *pToPlot, true)"
    w("CvAStar.cpp", "int IgnoreUnitsCost(", a, "pUnit->getDomainType() == DOMAIN_LAND && " + a)
    # setImprovementType assigns the new type before clearing old pillage
    # damage. In that case SetImprovementPillaged handles the opening itself.
    a = "ImprovementTypes eOldImprovement = getImprovementType();"
    w("CvPlot.cpp", "void CvPlot::setImprovementType(", a, a + """
    const int previousPorts = ChmEngineering::CanalPortsBefore(*this, eNewValue, IsImprovementPillaged());""")
    a = "SetImprovedByGiftFromMajor(bGiftFromMajor);"
    w("CvPlot.cpp", "void CvPlot::setImprovementType(", a, a + """
        if (previousPorts >= 0) ChmEngineering::CanalChanged(*this, previousPorts);""")
    a = "bool bWasPillaged = m_bImprovementPillaged;"
    w("CvPlot.cpp", "void CvPlot::SetImprovementPillaged(", a, a + """
    const int previousPorts = ChmEngineering::CanalPortsBefore(*this, getImprovementType(), bPillaged);""")
    w("CvPlot.cpp", "void CvPlot::SetImprovementPillaged(", "setLayoutDirty(true);",
      """setLayoutDirty(true);
        if (previousPorts >= 0)
        {
            ChmEngineering::CanalChanged(*this, previousPorts);
            ChmEngineering::RefreshCanalNeighbours(*this, GC.getGame().getActiveTeam());
        }""")

    # Keep ownership and slots intact. Apply the same continuous-effect path
    # as obsolescence, including when a suspended building is sold or captured.
    edit("CvBuildingClasses.cpp", inc, inc + '\n#include "engineering/CHMEngineering.h"')
    a = "if(!(owningTeam.isObsoleteBuilding(eBuilding)) || bObsolete)"
    w("CvCity.cpp", "void CvCity::processBuilding(", a,
      "if(bObsolete || (!owningTeam.isObsoleteBuilding(eBuilding) && !ChmEngineering::Suspended(*this, *pBuildingInfo)))")
    w("CvBuildingClasses.cpp", "int CvCityBuildings::GetNumActiveBuilding(", "return (GetNumBuilding(eIndex));",
      """const int count = GetNumBuilding(eIndex);
    if (count && ChmEngineering::Suspended(*m_pCity, *GC.getBuildingInfo(eIndex))) return 0;
    return count;""")
    # These direct lookups bypass processBuilding. Only consult active
    # buildings for benefits, leaving the raw counts used by the city UI.
    a = "GetNumBuilding((BuildingTypes)pBuildingEntry->GetID())"
    edit("CvTradeClasses.cpp", a, a.replace("GetNumBuilding", "GetNumActiveBuilding"), 5)
    a = "iBuildingCount = pLoopCity->GetCityBuildings()->GetNumBuilding(eBuilding);"
    edit("CvPlayer.cpp", a, a.replace("GetNumBuilding", "GetNumActiveBuilding"))
    for file, sig in (
        ("CvCity.cpp", "void CvCity::ChangeNumResourceLocal("),
        ("CvCity.cpp", "int CvCity::getProductionModifier(UnitTypes"),
        ("CvCity.cpp", "void CvCity::UpdateReligion("),
        ("CvCity.cpp", "int CvCity::GetLocalHappiness("),
        ("CvBuildingClasses.cpp", "int CvCityBuildings::GetThemingBonuses("),
        ("CvCultureClasses.cpp", "int CvCityCulture::GetThemingBonusIndex("),
        ("CvCultureClasses.cpp", "int CvCityCulture::GetBaseTourismBeforeModifiers("),
        ("CvCultureClasses.cpp", "int CvCityCulture::GetBaseTourism("),
        ("CvCultureClasses.cpp", "CvString CvCityCulture::GetTourismTooltip("),
        ("CvCultureClasses.cpp", "int CvCityCulture::GetCultureFromWonders("),
    ):
        def active(text):
            start = text.index(sig)
            end = text.index("\n}", start)
            return text[:start] + text[start:end].replace("GetNumBuilding(", "GetNumActiveBuilding(") + text[end:]
        edit.transform(file, active)

    # The graphics engine gets additional model IDs after the real improvements.
    # Keep the game database, plot storage, saves and IGE limited to one Canal.
    extra = 64 * 3 * 3 - 1 + 63  # Plus one city model for each nonempty set of Canal entrances.
    tags = ",\n\t\t\t".join(f'"ART_DEF_IMPROVEMENT_CHM_CANAL_{i}"' for i in range(1, extra + 1))
    w("CvDllContext.cpp", "int CvDllGameContext::GetNumImprovementInfos(",
      "return GC.getNumImprovementInfos();",
      'return GC.getNumImprovementInfos() + (GC.getInfoTypeForString("IMPROVEMENT_CHM_CANAL", true) >= 0 ? '
      + str(extra) + ' : 0);')
    a = "CvImprovementEntry* pkEntry = GC.getImprovementInfo(eImprovement);"
    w("CvDllContext.cpp", "ICvImprovementInfo1* CvDllGameContext::GetImprovementInfo(", a, """
    const int firstArt = GC.getNumImprovementInfos();
    if (eImprovement >= firstArt)
    {
        if (eImprovement >= GetNumImprovementInfos()) return NULL;
        static const char* const art[] = {
            """ + tags + """
        };
        ImprovementTypes canal = (ImprovementTypes)GC.getInfoTypeForString("IMPROVEMENT_CHM_CANAL");
        return new CvDllImprovementInfo(GC.getImprovementInfo(canal), art[eImprovement - firstArt]);
    }
    """ + a)
    edit("CvDllImprovementInfo.h", "_In_ CvImprovementEntry* pImprovementInfo);",
         "_In_ CvImprovementEntry* pImprovementInfo, const char* art = NULL);")
    edit("CvDllImprovementInfo.h", "CvImprovementEntry* m_pImprovementInfo;",
         "CvImprovementEntry* m_pImprovementInfo;\n\tconst char* m_canalArt;")
    edit("CvDllImprovementInfo.cpp", "CvDllImprovementInfo(CvImprovementEntry* pImprovementInfo)",
         "CvDllImprovementInfo(CvImprovementEntry* pImprovementInfo, const char* art)")
    edit("CvDllImprovementInfo.cpp", ", m_uiRefCount(1)", ", m_uiRefCount(1)\n\t, m_canalArt(art)")
    edit("CvDllImprovementInfo.cpp", "return m_pImprovementInfo->GetType();",
         'return m_canalArt ? m_canalArt + sizeof("ART_DEF_") - 1 : m_pImprovementInfo->GetType();')
    edit("CvDllImprovementInfo.cpp", "return m_pImprovementInfo->GetArtDefineTag();",
         "return m_canalArt ? m_canalArt : m_pImprovementInfo->GetArtDefineTag();")

    # Select a model from the revealed route before BNW substitutes any
    # unfinished road. The normal renderer still draws the route on the tile.
    a = "RouteTypes eRoute = getRevealedRouteType(eActiveTeam, bDebug);"
    w("CvPlot.cpp", "void CvPlot::updateLayout(", a, a +
      "\n\teThisImprovement = (ImprovementTypes)ChmEngineering::CanalArt(*this, eThisImprovement, eRoute, eActiveTeam, bDebug);")
    w("CvPlot.cpp", "bool CvPlot::setRevealedImprovementType(", "setLayoutDirty(true);",
      "setLayoutDirty(true);\n\t\t\tChmEngineering::RefreshCanalNeighbours(*this, eTeam);")
    # Terrain can be known long before a city is founded or discovered.
    a = "m_abRevealed.setAt(eIndex, bNewValue);"
    w("CvCity.cpp", "bool CvCity::setRevealed(", a, a + """
        if (eIndex == GC.getGame().getActiveTeam())
        {
            plot()->setLayoutDirty(true);
            ChmEngineering::RefreshCanalNeighbours(*plot(), eIndex);
        }""")
    a = "m_plotCity.reset();"
    w("CvPlot.cpp", "void CvPlot::setPlotCity(", a, a + """
            setLayoutDirty(true);
            ChmEngineering::RefreshCanalNeighbours(*this, GC.getGame().getActiveTeam());""")
    # Pillage damage is shown only in direct sight, even on previously explored plots.
    a = "updateCenterUnit();"
    w("CvPlot.cpp", "PlotVisibilityChangeResult CvPlot::changeVisibilityCount(", a, a + """
                if (IsImprovementPillaged() && getRevealedImprovementType(eTeam) == GC.getInfoTypeForString("IMPROVEMENT_CHM_CANAL"))
                {
                    setLayoutDirty(true);
                    ChmEngineering::RefreshCanalNeighbours(*this, eTeam);
                }""")
    a = "m_ePlotType = eNewValue;"
    w("CvPlot.cpp", "void CvPlot::setPlotType(", a, a + """
        if (bWasWater != isWater() && GC.getGame().isFinalInitialized())
            ChmEngineering::RefreshCanalNeighbours(*this, GC.getGame().getActiveTeam());""")
    a = "bVisbilityUpdated = true;\n\t\t\tupdateSymbols();"
    w("CvPlot.cpp", "bool CvPlot::setRevealed(", a, a +
      "\n\t\t\tif (isWater()) ChmEngineering::RefreshCanalNeighbours(*this, eTeam);")
    a = "m_eTerrainType = eNewValue;"
    w("CvPlot.cpp", "void CvPlot::setTerrainType(", a, a +
      '\n\t\tif (getImprovementType() != NO_IMPROVEMENT && getImprovementType() == GC.getInfoTypeForString("IMPROVEMENT_CHM_CANAL")) setLayoutDirty(true);')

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
