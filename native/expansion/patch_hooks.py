"""Silver and gold expansion effects at the corresponding BNW simulation entry points."""
def apply(edit):
    inc='#include "CvGameCoreDLLPCH.h"'
    for f in ("CvPlot.cpp","CvUnit.cpp","CvBarbarians.cpp","CvCity.cpp","CvPlayer.cpp","CvTeam.cpp",
              "CvUnitCombat.cpp","CvCityCitizens.cpp","CvCultureClasses.cpp","CvTradeClasses.cpp","CvReligionClasses.cpp"):
        edit(f,inc,inc+'\n#include "expansion/ChmSilverGold.h"')
    def add(f,signature,anchor,line,before=False):
        edit.within(f,signature,anchor,line+"\n\t"+anchor if before else anchor+"\n\t"+line)
    def place(f,anchor,line,before=False):
        edit(f,anchor,line+"\n\t"+anchor if before else anchor+"\n\t"+line)
    # Keep the stock code in use for current plots, projected improvements and city minimum yields.
    a='iYield = calculateNatureYield(eYield, ((ePlayer != NO_PLAYER) ? GET_PLAYER(ePlayer).getTeam() : NO_TEAM));'
    place("CvPlot.cpp",a,'iYield += ChmSilverGold::PlotYield(*this,bDisplay ? getRevealedOwner(GC.getGame().getActiveTeam()) : getOwner(),getFeatureType(),IsImprovementPillaged()?NO_IMPROVEMENT:eImprovement,eYield);')
    a='if(eRoute != NO_ROUTE)\n\t{\n\t\teImprovement = getImprovementType();'
    place("CvPlot.cpp",a,'iYield += ChmSilverGold::PlotYield(*this,getOwner(),bIgnoreFeature?NO_FEATURE:getFeatureType(),eImprovement,eYield);',True)
    a='iYield = std::max(iYield, kYield.getMinCity());'
    edit("CvPlot.cpp",a,a+'\n\t\tiYield += ChmSilverGold::TundraCenter(*this,getOwner(),eYield);\n\t\tiYield += ChmSilverGold::CenterYield(*pCity,eYield);',2)
    a='return m_aiBaseYieldRateFromMisc[eIndex]'
    edit("CvCity.cpp",a,a+' + ChmSilverGold::CityYield(*this,eIndex)')
    # G60 scales with the owner's era. This loop runs after the new era is assigned.
    add("CvTeam.cpp","void CvTeam::SetCurrentEra(","gDLL->GameplayEraChanged(ePlayer, eNewValue);",
        """if(GC.getGame().GetChmEffects().Find(ePlayer,ChmSilverGold::Polar)) {
            int it;
            for(CvCity* city=kPlayer.firstCity(&it);city;city=kPlayer.nextCity(&it))
                city->plot()->updateYield();
        }""",True)
    # G34: Minutemen replace an ordinary Musketman in training and upgrades.
    a='UnitTypes eThisPlayersUnitType = (UnitTypes) getCivilizationInfo().getCivilizationUnits(eUnitClass);'
    place("CvPlayer.cpp",a,'eThisPlayersUnitType=(UnitTypes)ChmSilverGold::ReplaceUnit(*this,eThisPlayersUnitType);')
    a='eUpgradeUnitType = (UnitTypes) kCiv.getCivilizationUnits(iI);'
    edit("CvUnit.cpp",a,'eUpgradeUnitType = (UnitTypes) ChmSilverGold::ReplaceUnit(GET_PLAYER(getOwner()),kCiv.getCivilizationUnits(iI));')
    a='iCulturePerTurn += GetJONSCulturePerTurnFromBuildings() + ChmCities::CityYield(*this,YIELD_CULTURE);'
    place("CvCity.cpp",a,'iCulturePerTurn += ChmSilverGold::CityYield(*this,YIELD_CULTURE);',True)
    a='int iFaith = GetFaithPerTurnFromBuildings() + ChmCities::CityYield(*this,YIELD_FAITH);'
    place("CvCity.cpp",a,"iFaith += ChmSilverGold::CityYield(*this,YIELD_FAITH);")
    place("CvPlayer.cpp","m_iHappiness += ChmEffects::Happiness(GetID());","m_iHappiness += ChmSilverGold::EmpireHappiness(*this);")
    a='int iLocalHappinessCap = getPopulation();'  
    place("CvCity.cpp",a,'iLocalHappiness += ChmSilverGold::LocalHappiness(*this);',True)
    add("CvCultureClasses.cpp","int CvCityCulture::GetBaseTourismBeforeModifiers()", "return iBase;",
        "iBase += ChmSilverGold::Tourism(*m_pCity);",True)
    add("CvTradeClasses.cpp","int CvPlayerTrade::GetTradeRouteRange", "return iRange;",
        "iRange=ChmSilverGold::TradeRange(*m_pPlayer,eDomain,iRange);",True)
    a='\n\treturn iPressure;\n}'
    edit.within("CvReligionClasses.cpp","int CvGameReligions::GetAdjacentCityReligiousPressure",a,
                '\n\treturn ChmSilverGold::DomesticPressure(pFromCity,pToCity,eReligion,iNumTradeRoutesInfluencing,iPressure);\n}')
    # G52: pathfinding and the actual move both see the half-move cost.
    a="return CvUnitMovement::MovementCost(pUnit, pFromPlot, this, pUnit->baseMoves(isWater()?DOMAIN_SEA:NO_DOMAIN), pUnit->maxMoves(), iMovesRemaining);"
    edit("CvPlot.cpp",a,"int cost="+a[7:]+'\n\treturn ChmSilverGold::MovementCost(*pUnit,*pFromPlot,*this,cost);')
    add("CvPlayer.cpp","void CvPlayer::setTurnActive(", "m_bTurnActive = bNewValue;",
        "if(!bNewValue && bDoTurn) ChmSilverGold::EndTurn(*this);",True)
    add("CvPlayer.cpp","void CvPlayer::doAdoptPolicy(", "setHasPolicy(ePolicy, true);","ChmSilverGold::Policy(*this);")
    # Foreign unique buildings/improvements still pass Firaxis' regular location, technology and cost rules.
    a="if(getCivilizationInfo().getCivilizationBuildings(eBuildingClass) != eBuilding)"
    place("CvPlayer.cpp",a,"if(!ChmSilverGold::IsBorrowed(*this,eBuilding))",True)
    a="if(pkEntry->IsSpecificCivRequired())"
    edit.within("CvPlayer.cpp","bool CvPlayer::canBuild(",a,
                "if(pkEntry->IsSpecificCivRequired() && !ChmSilverGold::IsPolder(*this,eImprovement))")
    place("CvCity.cpp","if(m_pCityBuildings->GetNumBuilding(eBuilding) >= GC.getCITY_MAX_NUM_BUILDINGS())",
          "if(!ChmSilverGold::CanConstruct(*this,eBuilding,bContinue)) return false;",True)
    # G40: the river, lake or oasis check is shared with the replacement building.
    edit.within("CvCity.cpp","bool CvCity::isValidBuildingLocation(","if(pkBuildingInfo->IsFreshWater())",
                "if(pkBuildingInfo->IsFreshWater() && !ChmSilverGold::IgnoresFreshWater(*this,eBuilding))")
    a='bool CvCity::CreateBuilding(BuildingTypes eBuildingType)\n{'
    place("CvCity.cpp",a,"eBuildingType=(BuildingTypes)ChmSilverGold::ReplacedBuilding(*this,eBuildingType);")
    for anchor in ("if(GetCityBuildings()->GetNumBuilding(ePrereqBuilding) == 0)",
                   "if(0 == m_pCityBuildings->GetNumBuilding(ePrereqBuilding) /*"):
        place("CvCity.cpp",anchor,"if(!ChmSilverGold::BuildingPrerequisite(*this,ePrereqBuilding))",True)
    # Extend library/shrine's shared prerequisite check used for empire-wide prerequisites.
    a="CvCivilizationInfo& thisCiv = getCivilizationInfo();"
    add("CvCity.cpp","void CvCity::processBuilding(",a,"ChmSilverGold::BuildingChanged(*this,eBuilding);")
    a='void CvBarbarians::DoBarbCampCleared(CvPlot* pPlot, PlayerTypes ePlayer)\n{'
    place("CvBarbarians.cpp",a,"if(ePlayer!=NO_PLAYER) ChmSilverGold::ClearCamp(GET_PLAYER(ePlayer));")
    a="\tstatic void DoCamps();"
    edit("CvBarbarians.h",a,a+"\n\tstatic void PlaceCamp(CvPlot* pPlot);")
    a="void CvBarbarians::DoCamps()"
    edit("CvBarbarians.cpp",a,"""void CvBarbarians::PlaceCamp(CvPlot* pPlot)
{
    const ImprovementTypes camp = GC.getGame().GetBarbarianCampImprovementType();
    pPlot->setImprovementType(camp);
    m_aiPlotBarbCampNumUnitsSpawned[pPlot->GetPlotIndex()] = -1;
    DoCampActivationNotice(pPlot);

    for (int id = 0; id < MAX_MAJOR_CIVS; ++id)
    {
        const CvPlayer& player = GET_PLAYER((PlayerTypes)id);
        if (player.isAlive() && player.IsAlwaysSeeBarbCamps() && pPlot->isRevealed(player.getTeam()))
            pPlot->setRevealedImprovementType(player.getTeam(), camp);
    }
}

"""+a)
    add("CvUnit.cpp","bool CvUnit::blastTourism(", "kUnitOwner.GetCulture()->ChangeInfluenceOn(eOwner, iTourismBlast);",
        "ChmSilverGold::SpecialistConcert(*this);")
    add("CvUnit.cpp","bool CvUnit::DoSpreadReligion(", "GetReligionData()->SetSpreadsLeft(GetReligionData()->GetSpreadsLeft() - 1);","ChmSilverGold::Spread(*this);")
    a="ChmEffects::OnTechAcquired(GetID(), eIndex);"
    edit("CvTeam.cpp",a,"{ "+a+" ChmSilverGold::TechChange(GetID()); }")
    add("CvPlayer.cpp","CvUnit* CvPlayer::initUnit(", "return pUnit;","if(pUnit) ChmSilverGold::Spawned(*pUnit);",True)
    add("CvPlayer.cpp","CvUnit* CvPlayer::initUnitWithNameOffset(", "return pUnit;","if(pUnit) ChmSilverGold::Spawned(*pUnit);",True)
    a="int iResult = CreateUnit(eTrainUnit, eTrainAIUnit);"
    place("CvCity.cpp",a,"if(iResult!=FFreeList::INVALID_INDEX) ChmSilverGold::Trained(kOwner.getUnit(iResult));")
    a="if(!kPlayer.GetPlayerTraits()->IsAbleToCrossMountains() && !IsHoveringUnit() && !canMoveAllTerrain())"
    edit("CvUnit.cpp",a,a.replace(" && !IsHoveringUnit()"," && !(getDomainType()==DOMAIN_LAND && ChmSilverGold::CrossMountains(kPlayer)) && !IsHoveringUnit()"))
    a="changeDamage(50, NO_PLAYER, 0.0, &strAppendText);"
    edit("CvUnit.cpp",a,a.replace("50,", "ChmSilverGold::MountainDamage(*this,50),"))
    a="int iModifier = GetGenericMaxStrengthModifier(pAttacker, pInPlot, /*bIgnoreUnitAdjacency*/ bFromRangedAttack);"
    place("CvUnit.cpp",a,"iModifier+=ChmSilverGold::Defense(*this,pInPlot);")
    a="int iModifier = GetGenericMaxStrengthModifier(pDefender, pToPlot, /*bIgnoreFlanking*/ false);"
    place("CvUnit.cpp",a,"iModifier+=ChmSilverGold::Attack(pToPlot,*this);")
    add("CvUnit.cpp","int CvUnit::GetMaxRangedCombatStrength(", "iModifier = getExtraCombatPercent();",
        "if(bAttacking) iModifier+=ChmSilverGold::Attack(pOtherUnit ? pOtherUnit->plot() : pCity ? pCity->plot() : NULL,*this); else iModifier+=ChmSilverGold::Defense(*this,plot());")
    for f,sig in (("CvUnit.cpp","int CvUnit::GetRangeCombatDamage("),("CvUnit.cpp","int CvUnit::GetAirCombatDamage("),("CvCity.cpp","int CvCity::rangeCombatDamage(")):
        add(f,sig,"return iAttackerDamage;","iAttackerDamage=ChmSilverGold::RangedDamage(pDefender,iAttackerDamage);",True)
    a="void CvUnitCombat::ApplyPostCombatTraitEffects(CvUnit* pkWinner, CvUnit* pkLoser)\n{"
    place("CvUnitCombat.cpp",a,"ChmSilverGold::Killed(pkWinner,pkLoser);")
    add("CvUnitCombat.cpp","void CvUnitCombat::ResolveCombat(", "CvUnit* pDefender = kInfo.getUnit(BATTLE_UNIT_DEFENDER);",
        "CvCity* cityHit=kInfo.getCity(BATTLE_UNIT_DEFENDER);\n\tif(cityHit && kInfo.getDamageInflicted(BATTLE_UNIT_ATTACKER)>0) ChmSilverGold::CityHit(*cityHit);")
    add("CvCity.cpp","int CvCity::getStrengthValue(", "return iValue;","iValue=ChmSilverGold::CityAttack(*this,iValue);",True)
    place("CvCity.cpp","iMultiplier += thisPlayer.getProductionModifier(eUnit, toolTipSink);","iMultiplier+=ChmSilverGold::SignalProduction(*this,eUnit);")
    add("CvUnit.cpp","int CvUnit::visibilityRange(", "return iRtnValue;","iRtnValue+=ChmSilverGold::ForestSight(*this);",True)
    a='m_eFeatureType = eNewValue;'
    edit("CvPlot.cpp",a,'if(!bUpdateSight) ChmSilverGold::ScoutFeatureSight(*this,false);\n\t\t'+a+'\n\t\tif(!bUpdateSight) ChmSilverGold::ScoutFeatureSight(*this,true);')
    a='m_eOwner = eNewValue;'
    add("CvPlot.cpp","void CvPlot::setOwner(",a,"ChmSilverGold::PlotChanged(*this,eOldOwner);")
    a='updateYield();\n\n\t\t// Update the amount of a Resource used up by this Improvement'
    place("CvPlot.cpp",a,"ChmSilverGold::Improved(*this);\n\t\tChmSilverGold::PlotChanged(*this,getOwner());",True)
    a='m_bImprovementPillaged = bPillaged;\n\t\tupdateYield();'
    place("CvPlot.cpp",a,"ChmSilverGold::PlotChanged(*this,getOwner());")
    a="return kBuilding.GetSpecialistCount();"
    edit("CvCityCitizens.cpp",a,"return kBuilding.GetSpecialistCount()+ChmSilverGold::WorkshopSlots(*GetCity(),kBuilding.GetID());")
    a="iNumSpecialistsAssigned < GC.getBuildingInfo(eBuilding)->GetSpecialistCount()"
    edit("CvCityCitizens.cpp",a,"iNumSpecialistsAssigned < GetNumSpecialistsAllowedByBuilding(*GC.getBuildingInfo(eBuilding))")
    a='else if(IsGarrisonFreeMaintenance() && pLoopUnit->IsGarrisoned())'
    edit("CvPlayer.cpp",a,'else if((IsGarrisonFreeMaintenance() && pLoopUnit->IsGarrisoned()) || ChmSilverGold::MaintenanceFree(*pLoopUnit))')
    a="if (!chmFast) bFinished = pPlot->changeBuildProgress"
    edit("CvUnit.cpp",a,a.replace("!chmFast","!chmFast && !ChmSilverGold::CanRepair(*this,eBuild)"))
    a="bFinished = pPlot->changeBuildProgress(eBuild, chmFast ? "
    edit("CvUnit.cpp",a,a.replace("chmFast ?","(chmFast || ChmSilverGold::CanRepair(*this,eBuild)) ?"))
