"""Bind P72–P142 to the BNW calculations that drive the game, UI and AI."""

def apply(edit):
    inc = '#include "CvGameCoreDLLPCH.h"'
    for file in ("CvCity.cpp", "CvPlayer.cpp", "CvUnit.cpp", "CvPlot.cpp", "CvTradeClasses.cpp",
                 "CvCityCitizens.cpp", "CvCultureClasses.cpp", "CvTechClasses.cpp", "CvPolicyClasses.cpp",
                 "CvMinorCivAI.cpp", "CvTreasury.cpp", "CvUnitMovement.cpp", "CvUnitCombat.cpp",
                 "CvBuildingClasses.cpp", "Lua/CvLuaUnit.cpp"):
        edit(file, inc, inc+'\n#include "poolp/CHMPoolP.h"')

    def add(file, anchor, statement, *, before=False, within=None):
        new = statement+"\n\t"+anchor if before else anchor+"\n\t"+statement
        if within: edit.within(file,within,anchor,new)
        else: edit(file,anchor,new)

    # First city, population, queue and policy events. popOrder's completion
    # branches are intentionally distinct from purchases and free grants.
    add("CvPlayer.cpp","ChmEffects::OnTurnStart(*this);","ChmPoolP::turn(*this);")
    # P78: Forts are built 50% faster. Poolciv already scales the same work rate.
    add("CvUnit.cpp","iRate=ChmPoolCiv::WorkRate(","iRate=ChmPoolP::workRate(*this,eBuild==NO_BUILD ? getBuildType() : eBuild,iRate);",before=True,within="int CvUnit::workRate(")
    add("CvPlayer.cpp","ChmCities::OnFounded(*pCity);","ChmPoolP::found(*pCity);")
    add("CvCity.cpp","PreKill();","ChmPoolP::razed(*this);",before=True,within="void CvCity::kill()")
    add("CvPlayer.cpp","if(!bDeferChmRewards) ChmEffects::OnCityReady(*this);",
        "if(!bDeferChmRewards) ChmPoolP::capital(*this);")
    add("CvPlayer.cpp","if(pNewCity) ChmEffects::OnCityReady(*this);","if(pNewCity) ChmPoolP::capital(*this);")
    add("CvPlayer.cpp","m_iCapitalCityID = FFreeList::INVALID_INDEX;\n\t\t}",
        "\tif(ChmPoolP::has(GetID(),ChmPoolP::Breadwinner) || GC.getGame().GetChmEffects().Find(GetID(),24)) updateYield();",within="void CvPlayer::setCapitalCity(")
    add("CvPlayer.cpp","m_bTurnActive = bNewValue;","if(!bNewValue && bDoTurn) ChmPoolP::endTurn(*this);",
        before=True,within="void CvPlayer::setTurnActive(")
    add("CvCity.cpp","ChmCities::OnGrowth(*this);","ChmPoolP::growth(*this);")
    add("CvPlayer.cpp","changeJONSCulture(-getNextPolicyCost());","ChmPoolP::policy(*this);",within="void CvPlayer::doAdoptPolicy(")
    add("CvCity.cpp","int iResult = CreateUnit(eTrainUnit, eTrainAIUnit);",
        "if(iResult!=FFreeList::INVALID_INDEX) ChmPoolP::trained(*this,*kOwner.getUnit(iResult));")
    add("CvCity.cpp","iProductionNeeded = getProductionNeeded(eConstructBuilding) * 100;",
        "if(bResult) ChmPoolP::built(*this,eConstructBuilding);",before=True)
    add("CvCity.cpp","ChmCities::ApplyCredits(*this);","ChmPoolP::credits(*this);")
    add("CvBuildingClasses.cpp","int iChangeNumRealBuilding = iNewValue - GetNumRealBuilding(eIndex);",
        "if(iChangeNumRealBuilding>0) ChmPoolP::builtWonder(*m_pCity,eIndex);",
        within="void CvCityBuildings::SetNumRealBuildingTimed(")
    add("CvBuildingClasses.cpp","void CvCityBuildings::SetBuildingGreatWork(BuildingClassTypes eBuildingClass, int iSlot, int iGreatWorkIndex)\n{",
        "ChmPoolP::placeWork(*m_pCity,GetBuildingGreatWork(eBuildingClass,iSlot));\n\tChmPoolP::placeWork(*m_pCity,iGreatWorkIndex);")
    add("CvUnit.cpp","// Free policies","ChmPoolP::greatWriter(*this);",before=True,within="bool CvUnit::givePolicies(")
    add("CvUnit.cpp","pCity->GetCityBuildings()->SetBuildingGreatWork(eBuildingClass, iSlot, iGWindex);","ChmPoolP::wroteWork(*this,eClass);",
        within="bool CvUnit::createGreatWork(")
    add("CvPlayer.cpp","IDInfo* pUnitNode;","if(bConquest) ChmPoolP::capture(*this,*pOldCity);",
        before=True,within="void CvPlayer::acquireCity(")
    edit.within("CvPlayer.cpp","void CvPlayer::acquireCity(","if(!bRecapture && bConquest)",
                "if(!bRecapture && bConquest && !ChmPoolP::has(GetID(),ChmPoolP::Shock))")
    edit.within("CvPlayer.cpp","void CvPlayer::acquireCity(","if(!pkLoopBuildingInfo->IsNeverCapture())",
                "if(!pkLoopBuildingInfo->IsNeverCapture() || (bConquest && !pkLoopBuildingInfo->IsCapital() && ChmPoolP::has(GetID(),ChmPoolP::Shock)))")
    edit.within("CvPlayer.cpp","void CvPlayer::acquireCity(","if(!bConquest || bRecapture ||",
                "if(!bConquest || bRecapture || ChmPoolP::has(GetID(),ChmPoolP::Shock) ||")
    edit.within("CvPlayer.cpp","void CvPlayer::acquireCity(","if (iResistanceTurns > 0)",
                "if (iResistanceTurns > 0 && !ChmPoolP::has(GetID(),ChmPoolP::Shock))")

    # Base yields and the separate BNW culture/tourism paths.
    anchor="return m_aiBaseYieldRateFromMisc[eIndex]"
    edit("CvCity.cpp",anchor,anchor+" + ChmPoolP::cityYield(*this,eIndex)")
    add("CvCity.cpp","iCulturePerTurn += ChmSilverGold::CityYield(*this,YIELD_CULTURE);",
        "iCulturePerTurn += ChmPoolP::cityYield(*this,YIELD_CULTURE);")
    add("CvPlayer.cpp","m_iHappiness += GetHappinessFromTradeRoutes();","m_iHappiness += ChmPoolP::happy(*this);")
    add("CvCultureClasses.cpp","return iBase;","iBase+=ChmPoolP::tourism(*m_pCity);",
        before=True,within="int CvCityCulture::GetBaseTourismBeforeModifiers()")
    add("CvCity.cpp","iTempMod = getYieldRateModifier(eIndex) + ChmCities::SoloCapitalModifier(*this,eIndex);",
        "iTempMod+=ChmPoolP::yieldModifier(*this,eIndex);")
    add("CvPlot.cpp","iYield = calculateNatureYield(eYield, ((ePlayer != NO_PLAYER) ? GET_PLAYER(ePlayer).getTeam() : NO_TEAM));",
        "iYield+=ChmPoolP::plotYield(*this,bDisplay?getRevealedOwner(GC.getGame().getActiveTeam()):getOwner(),IsImprovementPillaged()?NO_IMPROVEMENT:eImprovement,eYield);")
    add("CvPlot.cpp","if(eRoute != NO_ROUTE)\n\t{\n\t\teImprovement = getImprovementType();",
        "iYield+=ChmPoolP::plotYield(*this,getOwner(),eImprovement,eYield);",before=True)
    floor="iYield = std::max(iYield, kYield.getMinCity());"
    edit("CvPlot.cpp",floor,floor+"\n\t\tiYield+=ChmPoolP::centerYield(*this,getOwner(),eYield);",2)
    add("CvPlot.cpp","ChmSilverGold::Improved(*this);","ChmPoolP::refreshNeighbors(*this);")
    add("CvPlot.cpp","m_bImprovementPillaged = bPillaged;\n\t\tupdateYield();","ChmPoolP::refreshNeighbors(*this);")
    add("CvPlot.cpp","m_eOwner = eNewValue;","ChmPoolP::refreshNeighbors(*this);",within="void CvPlot::setOwner(")
    add("CvPlot.cpp","m_aiVisibilityCount[eTeam] += iChange;","if(iChange>0 && isCity()) ChmPoolP::checkSight(*this,eTeam);")
    # Costs keep vanilla modifiers, divisors, faith prices and eligibility checks.
    edit.within("CvCity.cpp","int CvCity::getProductionNeeded(BuildingTypes","return iNumProductionNeeded;",
                "return ChmPoolP::buildingCost(*this,eBuilding,iNumProductionNeeded);")
    edit.within("CvCity.cpp","int CvCity::GetPurchaseCost(BuildingTypes",
                "GetPurchaseCostFromProduction(getProductionNeeded(eBuilding))",
                "GetPurchaseCostFromProduction(ChmPoolP::oldBuilding(*this,eBuilding) ? GET_PLAYER(getOwner()).getProductionNeeded(eBuilding) : getProductionNeeded(eBuilding))")
    add("CvCity.cpp","int iDivisor = /*10*/ GC.getGOLD_PURCHASE_VISIBLE_DIVISOR();",
        "if(ChmPoolP::oldBuilding(*this,eBuilding)) iCost/=2;",before=True,within="int CvCity::GetPurchaseCost(BuildingTypes")
    add("CvCity.cpp","iMultiplier += thisPlayer.getProductionModifier(eUnit, toolTipSink);","iMultiplier+=ChmPoolP::unitProduction(*this,eUnit);")
    add("CvCity.cpp","iMultiplier += GET_PLAYER(getOwner()).getProductionModifier(eBuilding, toolTipSink);",
        "iMultiplier+=ChmPoolP::buildingProduction(*this,eBuilding);")
    add("CvTreasury.cpp","int iMaintenance = GetBaseBuildingGoldMaintenance();","iMaintenance=ChmPoolP::maintenance(*m_pPlayer,iMaintenance);")
    add("CvTreasury.cpp","return std::max(0, int(dFinalCost));","if(ChmPoolP::has(m_pPlayer->GetID(),ChmPoolP::BarracksTown)) dFinalCost*=0.70;",
        before=True,within="int CvTreasury::CalculateUnitCost(")
    edit("CvPlayer.cpp","ChmSilverGold::MaintenanceFree(*pLoopUnit)","(ChmSilverGold::MaintenanceFree(*pLoopUnit) || ChmPoolP::freeWorker(*pLoopUnit))")
    add("CvCity.cpp","if(GET_PLAYER(getOwner()).isHalfSpecialistFood())",
        "if(ChmPoolP::has(getOwner(),ChmPoolP::Board)) return std::max(0,iNum-GetCityCitizens()->GetTotalSpecialistCount()*iFoodPerPop);",
        before=True,within="int CvCity::foodConsumption(")
    add("CvCity.cpp","return (iNumFoodNeeded);","if(getPopulation()%2==0 && ChmPoolP::has(getOwner(),ChmPoolP::Citizen)) iNumFoodNeeded=std::max(1,iNumFoodNeeded*75/100);",
        before=True,within="int CvCity::growthThreshold()")
    add("CvPlayer.cpp","if(!(GET_TEAM(getTeam()).GetTeamTechs()->HasTech((TechTypes)(pkProcessInfo->getTechPrereq()))))",
        'if(eProcess!=GC.getInfoTypeForString("PROCESS_WEALTH") || !ChmPoolP::has(GetID(),ChmPoolP::Wealth))',before=True)
    add("CvCity.cpp","return m_aiProductionToYieldModifier[eIndex];",
        'if((eIndex==YIELD_GOLD || eIndex==YIELD_SCIENCE) && getProductionProcess()==GC.getInfoTypeForString("PROCESS_WEALTH") && ChmPoolP::has(getOwner(),ChmPoolP::Wealth)) return 50;',before=True)
    add("CvTechClasses.cpp","iMod = iMod * m_pPlayer->GetMaxEffectiveCities(/*bIncludePuppets*/ true);",
        "const int poolBase=iMod;",before=True)
    edit.within("CvTechClasses.cpp","int CvPlayerTechs::GetResearchCost(",
                "iResearchCost = iResearchCost * (100 + iMod) / 100;", "iResearchCost=ChmPoolP::researchCost(m_pPlayer->GetID(),iResearchCost,poolBase,iMod);")
    add("CvTechClasses.cpp","iNumCitiesMod = iNumCitiesMod * GET_PLAYER(ePlayer).GetMaxEffectiveCities(/*bIncludePuppets*/ true);",
        "const int poolBase=iNumCitiesMod;",before=True)
    edit("CvTechClasses.cpp","iResearchCost = iResearchCost * (100 + iNumCitiesMod) / 100;",
         "iResearchCost=ChmPoolP::researchCost(ePlayer,iResearchCost,poolBase,iNumCitiesMod);")
    # P90: Social Policies cost 15% less, added to the modifier Cristo Redentor lowers by 10%.
    edit.within("CvPolicyClasses.cpp","int CvPlayerPolicies::GetNextPolicyCost(","iCost *= (100 + m_pPlayer->getPolicyCostModifier());",
                "iCost *= (100 + m_pPlayer->getPolicyCostModifier() - (ChmPoolP::has(m_pPlayer->GetID(),ChmPoolP::Finish) ? 15 : 0));")
    add("CvPolicyClasses.cpp","iMod = (iCost * (iNumCities - 1) * iMod);",
        "if(ChmPoolP::has(m_pPlayer->GetID(),ChmPoolP::HomeRule)) iMod/=3;\n\tif(ChmPoolP::has(m_pPlayer->GetID(),ChmPoolP::Sprawl)) iMod/=2;")
    # P141: no unhappiness from the number of cities, and costlier Settlers. CreateUnit
    # serves training and every purchase, so it counts both.
    add("CvPlayer.cpp","int iUnhappiness = 0;","if(ChmPoolP::has(GetID(),ChmPoolP::Sprawl)) return 0;",
        within="int CvPlayer::GetUnhappinessFromCityCount(")
    # BNW gives Settlers no base Cost: their whole price is the extra cost added last.
    add("CvPlayer.cpp","iProductionNeeded += getUnitExtraCost(eUnitClass);",
        "iProductionNeeded += ChmPoolP::settlerCost(*this,eUnit,iProductionNeeded);",within="int CvPlayer::getProductionNeeded(UnitTypes")
    add("CvCity.cpp","addProductionExperience(pUnit);","ChmPoolP::cityUnit(*this,*pUnit);",within="int CvCity::CreateUnit(")
    add("CvMinorCivAI.cpp","if (pNewUnit->jumpToNearestValidPlot())\n\t\t\t{","ChmPoolP::freeUnit(*pNewUnit);",within="void CvMinorCivAI::DoSpawnUnit(")
    # P141: other civilizations cannot gift the holder Settlers, as city-states already refuse them.
    add("CvUnit.cpp","// No for religious units",
        "if((isFound() || IsFoundAbroad()) && ChmPoolP::has(pPlot->getOwner(),ChmPoolP::Sprawl))\n\t\treturn false;",
        before=True,within="bool CvUnit::canGift(")
    # P142: +30% Faith, and Faith buys what Gold buys for half the Gold price. Gold eligibility and
    # the Gold price come from the Gold path itself; the outer checks cover resistance and placement.
    add("CvPlayer.cpp","iFaithPerTurn += GetFaithPerTurnFromReligion();",
        "if(ChmPoolP::has(GetID(),ChmPoolP::Tithe)) iFaithPerTurn=iFaithPerTurn*130/100;",within="int CvPlayer::GetTotalFaithPerTurn()")
    add("CvCity.cpp","// Does this city have a majority religion?",
        "if(ChmPoolP::goldForFaith(*this,eUnitType,eBuildingType)) {\n"
        "\t\tconst int price=eUnitType!=NO_UNIT ? GetFaithPurchaseCost(eUnitType,true) : GetFaithPurchaseCost(eBuildingType);\n"
        "\t\treturn price>0 && (!bTestPurchaseCost || GET_PLAYER(getOwner()).GetFaith()>=price) && IsCanPurchase(false,bTestTrainable,eUnitType,eBuildingType,eProjectType,YIELD_GOLD);\n"
        "\t}",before=True,within="bool CvCity::IsCanPurchase(")
    for kind,args in (("UnitTypes","eUnit,NO_BUILDING"),("BuildingTypes","NO_UNIT,eBuilding")):
        edit.within("CvCity.cpp","int CvCity::GetFaithPurchaseCost("+kind,"\tiCost *= iDivisor;\n\n\treturn iCost;",
                    "\tiCost *= iDivisor;\n\n\treturn ChmPoolP::faithPrice(*this,"+args+",iCost);")
    add("CvPlayer.cpp","iTotalNumResource += getResourceImport(eIndex);","iTotalNumResource+=ChmPoolP::imports(*this,eIndex);")
    add("CvTradeClasses.cpp","iNumRoutes /= 100;","if(ChmPoolP::has(m_pPlayer->GetID(),ChmPoolP::Freight)) ++iNumRoutes;\n\tif(ChmPoolP::has(m_pPlayer->GetID(),ChmPoolP::Mileage)) ++iNumRoutes;")
    add("CvTradeClasses.cpp","return iValue;","iValue=ChmPoolP::trade(kTradeConnection,bAsOriginPlayer,eYield,iValue);",before=True,
        within="int CvPlayerTrade::GetTradeConnectionValueTimes100 (")
    add("CvCityCitizens.cpp","return kBuilding.GetSpecialistCount()+ChmSilverGold::WorkshopSlots(*GetCity(),kBuilding.GetID());",
        'if(kBuilding.IsCapital() && ChmPoolP::has(GetCity()->getOwner(),ChmPoolP::Specialize)) return 1;\n\tif(kBuilding.GetBuildingClassType()==GC.getInfoTypeForString("BUILDINGCLASS_NATIONAL_COLLEGE") && ChmPoolP::has(GetCity()->getOwner(),ChmPoolP::Curriculum)) return 2;',before=True)
    add("CvCityCitizens.cpp","iGPPChange = pkSpecialistInfo->getGreatPeopleRateChange() * iCount * 100;",
        "if(iCount>=2 && ChmPoolP::has(GetCity()->getOwner(),ChmPoolP::Specialize)) iGPPChange=iGPPChange*150/100;")
    # Combat modifiers are shared by predictions and both human/AI attacks.
    add("CvUnit.cpp","int iModifier = GetGenericMaxStrengthModifier(pDefender, pToPlot, /*bIgnoreFlanking*/ false);",
        "iModifier+=ChmPoolP::combatBonus(*this,pFromPlot,false);")
    add("CvUnit.cpp","int iModifier = GetGenericMaxStrengthModifier(pAttacker, pInPlot, /*bIgnoreUnitAdjacency*/ bFromRangedAttack);",
        "iModifier+=ChmPoolP::combatBonus(*this,pInPlot,true);")
    add("CvUnit.cpp","iModifier = getExtraCombatPercent();","iModifier+=ChmPoolP::combatBonus(*this,plot(),!bAttacking);",
        within="int CvUnit::GetMaxRangedCombatStrength(")
    add("CvUnit.cpp","int iFlankModifier = GetFlankAttackModifier();",
        "if(getDomainType()==DOMAIN_LAND && !isRanged() && ChmPoolP::has(getOwner(),ChmPoolP::Packs)) iTempModifier*=3;")
    add("CvUnit.cpp","iNewValue = range(iNewValue, 0, GC.getMAX_FORTIFY_TURNS());",
        "if(iNewValue>0 && getDomainType()==DOMAIN_LAND && IsCombatUnit() && ChmPoolP::has(getOwner(),ChmPoolP::Fortify)) iNewValue=GC.getMAX_FORTIFY_TURNS();")
    for sig in ("int CvUnit::GetRangeCombatDamage(", "int CvUnit::GetAirCombatDamage("):
        add("CvUnit.cpp","return iAttackerDamage;",
            "if(pDefender && pDefender->getDomainType()==DOMAIN_LAND && pDefender->getFortifyTurns()>=GC.getMAX_FORTIFY_TURNS() && ChmPoolP::has(pDefender->getOwner(),ChmPoolP::Fortify)) iAttackerDamage=std::max(1,iAttackerDamage*34/100);",
            before=True,within=sig)
    for sig in ("int CvUnit::GetRangeCombatDamage(","int CvUnit::GetAirCombatDamage("):
        add("CvUnit.cpp","return iAttackerDamage;","if(pCity) iAttackerDamage=ChmPoolP::cityDamage(*this,*pCity,iAttackerDamage);",before=True,within=sig)
    add("CvUnitCombat.cpp","int iAttackerTotalDamageInflicted = iAttackerDamageInflicted + pkCity->getDamage();",
        "iAttackerDamageInflicted=ChmPoolP::cityDamage(kAttacker,*pkCity,iAttackerDamageInflicted);",before=True)
    add("CvUnitCombat.cpp","int iAttackerTotalDamageInflicted = iAttackerDamageInflicted + pkDefender->getDamage();",
        "if(ChmPoolP::noRetaliation(kAttacker,*pkDefender)) iDefenderDamageInflicted=0;",before=True,within="void CvUnitCombat::GenerateMeleeCombatInfo(")
    add("CvUnitCombat.cpp","// Nuclear Mission","ChmPoolP::beforeCombat(kInfo);",before=True,within="void CvUnitCombat::ResolveCombat(")
    add("CvUnitCombat.cpp","void CvUnitCombat::ApplyPostCombatTraitEffects(CvUnit* pkWinner, CvUnit* pkLoser)\n{","ChmPoolP::killed(pkWinner,pkLoser);")
    add("CvUnit.cpp","GET_PLAYER(eNewOwner).acquireCity(pNewCity, true, false); // will delete the pointer",
        "if(ChmPoolP::has(getOwner(),ChmPoolP::Ram) && getDomainType()==DOMAIN_LAND && !isRanged()) setDamage(0);")
    add("CvUnit.cpp","setExperience((getExperience() + iUnitExperience), iMax);","const int poolOldXP=getExperience();",before=True)
    add("CvUnit.cpp","setExperience((getExperience() + iUnitExperience), iMax);","if(bFromCombat) ChmPoolP::experience(*this,getExperience()-poolOldXP);")
    add("CvUnit.cpp","setHasPromotion(ePromotion, true);","ChmPoolP::promote(*this);",within="void CvUnit::promote(")
    add("CvUnit.cpp","void CvUnit::convert(CvUnit* pUnit, bool bIsUpgrade)\n{","if(bIsUpgrade) ChmPoolP::upgrade(*pUnit,*this);")
    add("CvUnit.cpp","setGameTurnCreated(pUnit->getGameTurnCreated());","ChmPoolP::unitCreated(*this);",before=True)
    add("CvPlayer.cpp","pLoopUnit->SetIgnoreDangerWakeup(false);","ChmPoolP::unitTurn(*pLoopUnit);")
    for sig in ("CvUnit* CvPlayer::initUnit(", "CvUnit* CvPlayer::initUnitWithNameOffset("):
        add("CvPlayer.cpp","return pUnit;","if(pUnit) ChmPoolP::unitCreated(*pUnit);",before=True,within=sig)
    add("CvUnit.cpp","if(kMyTeam.isFriendlyTerritory(eTeam))",
        "if(!bIsCity && ChmPoolP::passage(*this,eTeam)) return true;",before=True,within="bool CvUnit::canEnterTerritory(")
    add("CvMinorCivAI.cpp","if(!GET_PLAYER(pLoopUnit->getOwner()).GetPlayerTraits()->IsAngerFreeIntrusionOfCityStates())",
        "if(!ChmPoolP::has(pLoopUnit->getOwner(),ChmPoolP::Passage))",before=True)
    add("CvUnitMovement.cpp","if (pUnit->IsIgnoreZOC() || CostsOnlyOne(pUnit, pFromPlot, pToPlot))",
        'if(ChmPoolP::has(pUnit->getOwner(),ChmPoolP::Immunity) && pUnit->getUnitCombatType()==GC.getInfoTypeForString("UNITCOMBAT_RECON")) return false;',before=True)
    edit.within("CvPlayer.cpp","bool CvPlayer::canBuild(","if(!(GET_TEAM(getTeam()).GetTeamTechs()->HasTech((TechTypes)GC.getBuildInfo(eBuild)->getTechPrereq())))",
                'if((eBuild!=GC.getInfoTypeForString("BUILD_FORT") || !ChmPoolP::has(GetID(),ChmPoolP::Forts)) && !(GET_TEAM(getTeam()).GetTeamTechs()->HasTech((TechTypes)GC.getBuildInfo(eBuild)->getTechPrereq())))')
    add("CvUnit.cpp","bSuccessfulNonRoadPillage = true;","ChmPoolP::pillage(*this);")
    add("CvUnit.cpp","if(isEmbarked())",'if(pPlot->getTeam()!=NO_TEAM && pPlot->getTeam()!=getTeam() && !GET_TEAM(getTeam()).isAtWar(pPlot->getTeam()) && getUnitCombatType()==GC.getInfoTypeForString("UNITCOMBAT_RECON") && ChmPoolP::has(getOwner(),ChmPoolP::Immunity)) return false;',before=True,within="bool CvUnit::canPillage(")
    add("CvUnit.cpp","// Units moving into and out of cities change garrison happiness",
        "if(pNewPlot) ChmPoolP::moved(*this);",before=True,within="void CvUnit::setXY(")
    edit("Lua/CvLuaUnit.cpp",inc,inc+'\n#include "CvLuaCity.h"')
    sig="int CvLuaUnit::lGetCombatDamage("
    edit.within("Lua/CvLuaUnit.cpp",sig,"const int iResult = pkUnit->getCombatDamage(", "int iResult = pkUnit->getCombatDamage(")
    add("Lua/CvLuaUnit.cpp","lua_pushinteger(L, iResult);","""if(bDefenderIsCity && lua_istable(L,9)) {
        CvCity* city=CvLuaCity::GetInstance(L,9,false);
        if(city) iResult=ChmPoolP::cityDamage(*pkUnit,*city,iResult);
    } else if(lua_isboolean(L,9) && lua_toboolean(L,9)) {
        CvUnit* attacker=GetInstance(L,8,false);
        if(attacker && ChmPoolP::noRetaliation(*attacker,*pkUnit)) iResult=0;
    }""",before=True,within=sig)
