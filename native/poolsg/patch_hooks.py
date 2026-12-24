"""Wire PoolSG cards to the authoritative BNW purchase, production, and combat paths."""
def apply(edit):
    inc='#include "CvGameCoreDLLPCH.h"'
    for f in ("CvCity","CvUnit","CvPlayer","CvTeam","CvPlot","CvUnitCombat","CvEspionageClasses","CvCityCitizens",
              "CvTreasury","CvVotingClasses","CvTradeClasses","CvTechClasses","CvBuildingClasses","CvDealClasses","CvCultureClasses","CvUnitMovement","CvReligionClasses"):
        edit(f+".cpp",inc,inc+'\n#include "poolsg/ChmPoolSG.h"')
    def w(f,sig,old,new): edit.within(f+".cpp",sig,old,new)
    def before(f,sig,old,new): w(f,sig,old,new+'\n\t'+old)
    def after(f,sig,old,new): w(f,sig,old,old+'\n\t'+new)
    def append(f,old,new,n=1): edit(f+".cpp",old,old+'\n\t'+new,n)
    def pre(f,old,new): edit(f+".cpp",old,new+'\n\t'+old)
    ns="ChmPoolSG::"
    append("CvCity","iCulturePerTurn += ChmSilverGold::CityYield(*this,YIELD_CULTURE);","iCulturePerTurn += "+ns+"CityYield(*this,YIELD_CULTURE);")
    a="return m_aiBaseYieldRateFromMisc[eIndex]"
    edit("CvCity.cpp",a,a+" + ChmPoolSG::CityYield(*this,eIndex)")
    a="iYield = calculateNatureYield(eYield, ((ePlayer != NO_PLAYER) ? GET_PLAYER(ePlayer).getTeam() : NO_TEAM));"
    append("CvPlot",a,"iYield += ChmPoolSG::PlotYield(*this,bDisplay ? getRevealedOwner(GC.getGame().getActiveTeam()) : getOwner(),IsImprovementPillaged()?NO_IMPROVEMENT:eImprovement,eYield);")
    a="iYield = std::max(iYield, kYield.getMinCity());"
    append("CvPlot",a,"iYield+=ChmPoolSG::CenterYield(*pCity,eYield);\n\t\tif(eYield==YIELD_PRODUCTION) iYield+=ChmPoolSG::FlatProduction(*this);",2)
    # Nearby terrain, improvements and routes affect adjacent centers. A new
    # border can also end S99 up to three tiles away. Route changes clear pillage.
    append("CvPlot","ChmSilverGold::PlotChanged(*this,eOldOwner);","ChmPoolSG::RefreshCenters(*this,3);")
    append("CvPlot","ChmSilverGold::PlotChanged(*this,getOwner());","ChmPoolSG::RefreshCenters(*this,1);",2)
    for assignment in ("m_eFeatureType = eNewValue;", "m_eTerrainType = eNewValue;", "m_bRoutePillaged = bPillaged;"):
        append("CvPlot",assignment,"ChmPoolSG::RefreshCenters(*this,1);")
    for signature in ("int CvPlot::calculateYield(YieldTypes eYield, bool bDisplay)",
                      "int CvPlot::getYieldWithBuild(BuildTypes eBuild, YieldTypes eYield, bool bWithUpgrade, PlayerTypes ePlayer) const"):
        a=signature+"\n{"
        edit("CvPlot.cpp",a,a+"""
    if((eYield==YIELD_FOOD || eYield==YIELD_PRODUCTION) && ChmPoolSG::SwapsFoodProduction(*this))
        eYield=(eYield==YIELD_FOOD)?YIELD_PRODUCTION:YIELD_FOOD;""")
    a="return std::max(0, (iModifier + 100));"
    w("CvCity","int CvCity::getBaseYieldRateModifier(",a,a.replace("iModifier + 100","iModifier + 100 + ChmPoolSG::CityModifier(*this,eIndex)"))
    a="iMultiplier += thisPlayer.getProductionModifier(eUnit, toolTipSink);"
    append("CvCity",a,"iMultiplier += ChmPoolSG::BuildModifier(*this,eUnit,NO_BUILDING);")
    a="iMultiplier += GET_PLAYER(getOwner()).getProductionModifier(eBuilding, toolTipSink);"
    append("CvCity",a,"iMultiplier += ChmPoolSG::BuildModifier(*this,NO_UNIT,eBuilding);")
    for sig,args in (("UnitTypes eUnit","eUnit,NO_BUILDING"),("BuildingTypes eBuilding","NO_UNIT,eBuilding")):
        a="return ChmPoolCiv::PuppetPrice(*this,iCost);"
        w("CvCity","int CvCity::GetPurchaseCost("+sig,a,"return ChmPoolSG::BuyPrice(*this,"+args+",ChmPoolCiv::PuppetPrice(*this,iCost));")
    a="return iValue;"
    w("CvCity","int CvCity::getStrengthValue(",a,"return ChmPoolSG::CityStrength(*this,iValue,true);")
    w("CvCity","int CvCity::getStrengthValue(","return m_iStrengthValue;","return ChmPoolSG::CityStrength(*this,m_iStrengthValue,false);")
    w("CvCity","int CvCity::foodDifferenceTimes100(","return iDifference;","return ChmPoolSG::FoodDifference(*this,iDifference);")
    a="int iDiff = foodDifferenceTimes100();"
    append("CvCity",a,"if(ChmPoolSG::Has(getOwner(),524) && GetCityCitizens()->IsForcedAvoidGrowth() && !isFoodProduction() && iDiff>0) iDiff-=100*std::min(12,iDiff/100);")
    before("CvCity","void CvCity::doGrowth(","changePopulation(1);","ChmPoolSG::Growth(*this);")
    append("CvCity","if (bResult) ChmEconomy::BuildingFinished(*this,eConstructBuilding);","if(bResult) ChmPoolSG::Building(*this,eConstructBuilding);")
    append("CvCity","if(iResult!=FFreeList::INVALID_INDEX) ChmSilverGold::Trained(kOwner.getUnit(iResult));","if(iResult!=FFreeList::INVALID_INDEX) ChmPoolSG::Trained(*this,kOwner.getUnit(iResult));")
    append("CvPlayer","ChmCities::OnFounded(*pCity);","ChmPoolSG::Founded(*pCity);")
    append("CvCity","DoAcquirePlot(pPlotToAcquire->getX(), pPlotToAcquire->getY());","ChmPoolSG::Border(*this);")
    after("CvCity","void CvCity::BuyPlot(","DoAcquirePlot(iPlotX, iPlotY);","ChmPoolSG::BoughtPlot(*this);")
    w("CvCity","int CvCity::GetJONSCultureThreshold(","return iCultureThreshold;","return ChmPoolSG::Has(getOwner(),304) ? std::max(1,iCultureThreshold*85/100) : iCultureThreshold;")
    w("CvBuildingClasses","int CvCityBuildings::GetSellBuildingRefund(","return iRefund;","return ChmPoolSG::Has(m_pCity->getOwner(),305)?iRefund+std::min(iRefund,ChmEffects::SpeedAmount(50)):iRefund;")
    for var in ("iAttackRange","iSearchRange","iRange"):
        a="int "+var+" = GC.getCITY_ATTACK_RANGE();"
        edit("CvCity.cpp",a,a.replace("GC.getCITY_ATTACK_RANGE()","(ChmPoolSG::Has(getOwner(),505)?std::max(3,GC.getCITY_ATTACK_RANGE()):GC.getCITY_ATTACK_RANGE())"))
    w("CvCity","bool CvCity::canRangeStrikeAt(","if(!GC.getCAN_CITY_USE_INDIRECT_FIRE())","if(!GC.getCAN_CITY_USE_INDIRECT_FIRE() && !ChmPoolSG::Has(getOwner(),505))")
    a="const int iMaxRange = /*3*/ GC.getMAXIMUM_BUY_PLOT_DISTANCE();"
    edit("CvCity.cpp",a,a.replace("GC.getMAXIMUM_BUY_PLOT_DISTANCE()","(ChmPoolSG::Has(getOwner(),506)?4:GC.getMAXIMUM_BUY_PLOT_DISTANCE())"),3)
    a="if(iNumHave < iNumNeeded)\n\t\t\t\t\t{\n\t\t\t\t\t\tePrereqBuilding ="
    before("CvPlayer","bool CvPlayer::canConstruct(",a,"if(ChmPoolSG::Has(GetID(),499) && isNationalWonderClass(kBuildingClass) && getCapitalCity() && (getCapitalCity()->GetCityBuildings()->GetNumBuilding(ePrereqBuilding)>0 || ChmPoolSG::CapitalPrerequisite(*getCapitalCity(),ePrereqBuilding))) iNumHave=iNumNeeded;")
    before("CvCity","bool CvCity::canConstruct(","if(!ChmSilverGold::BuildingPrerequisite(*this,ePrereqBuilding))","if(!ChmPoolSG::CapitalAllowsLocal(*this,eBuilding,ePrereqBuilding))")
    a="GC.getBuildInfo(eBuild)->getTechPrereq() != NO_TECH)"
    w("CvPlayer","bool CvPlayer::canBuild(",a,a[:-1]+" && !(ChmPoolSG::Has(GetID(),494) && eBuild==GC.getInfoTypeForString(\"BUILD_ROAD\")))")
    append("CvTradeClasses","iRange=ChmSilverGold::TradeRange(*m_pPlayer,eDomain,iRange);","if(eDomain==DOMAIN_LAND && ChmPoolSG::Has(m_pPlayer->GetID(),296)) iRange+=3;")
    w("CvPlayer","int CvPlayer::GetNumUnitsSupplied(","return iFreeUnits;","return iFreeUnits + (ChmPoolSG::Has(GetID(),286)?3:0);")
    a="if(pLoopUnit->isAlwaysHeal())"
    w("CvPlayer","void CvPlayer::DoUnitReset(",a,"if(pLoopUnit->isAlwaysHeal() || ChmPoolSG::CanHealMoved(*pLoopUnit))")
    a="pLoopUnit->setMoves(pLoopUnit->maxMoves());"
    after("CvPlayer","void CvPlayer::DoUnitReset(",a,"if(pLoopUnit->getDomainType()==DOMAIN_LAND && (pLoopUnit->IsCombatUnit() || pLoopUnit->IsCanAttackRanged())) { int moves=0; if(ChmPoolSG::Has(GetID(),280) && pLoopUnit->plot()->isCity() && pLoopUnit->plot()->getOwner()==GetID()) ++moves; if(ChmPoolSG::Has(GetID(),282) && pLoopUnit->GetCurrHitPoints()<=30) moves+=pLoopUnit->GetCurrHitPoints()<=15?2:1; pLoopUnit->changeMoves(moves*GC.getMOVE_DENOMINATOR()); }")
    append("CvPlayer","DoUnitReset();","ChmPoolSG::FinishedHealing(*this,false);")
    append("CvPlayer","if(!bNewValue && bDoTurn) ChmSilverGold::EndTurn(*this);","if(!bNewValue && bDoTurn) ChmPoolSG::EndTurn(*this);")
    after("CvCityCitizens","void CvCityCitizens::DoSpecialists(","DoSpawnGreatPerson(eUnit, true, false);","ChmPoolSG::SpawnGreat(*GetCity(),eSpecialist);")
    a="m_pTeam->setHasTech(eIndex, true, ePlayer, true, true);"
    append("CvTechClasses",a,"if(ePlayer!=NO_PLAYER) ChmPoolSG::Tech(GET_PLAYER(ePlayer),eIndex);")
    after("CvTeam","void CvTeam::meet(","GET_TEAM(eTeam).makeHasMet(GetID(), bSuppressMessages);","ChmPoolSG::Met(GetID(),eTeam);")
    after("CvTeam","void CvTeam::SetHasEmbassyAtTeam(","m_abEmbassy[eIndex] = bNewValue;","if(bNewValue) { ChmPoolSG::Embassy(GetID()); ChmPoolSG::EmbassyMap(GetID(),eIndex); }")
    for city,damage in (("pCity","iDamage"),("pCity","iAttackerDamageInflicted"),("pkDefender","iAttackerDamageInflicted")):
        append("CvUnitCombat",city+"->changeDamage("+damage+");","ChmPoolSG::CityHit(*"+city+",pkAttacker->getOwner(),"+damage+");")
    pre("CvCityCitizens","return kBuilding.GetSpecialistCount()+ChmSilverGold::WorkshopSlots(*GetCity(),kBuilding.GetID());",
        'if(kBuilding.GetID()==GC.getInfoTypeForString("BUILDING_CHM_PALACE_SCIENCE") && !GET_TEAM(GetCity()->getTeam()).GetTeamTechs()->HasTech((TechTypes)GC.getInfoTypeForString("TECH_EDUCATION"))) return 1;')
    a='if(pkImprovement->IsDestroyedWhenPillaged())'
    before("CvUnit","bool CvUnit::pillage(",a,"ChmPoolSG::Pillaged(*this,*pPlot);")
    a="if(bFinished)\n\t{"
    w("CvUnit","bool CvUnit::build(",a,a+"\n\t\tif(pkBuildInfo->getImprovement()!=NO_IMPROVEMENT) ChmPoolSG::Improved(*this,*pPlot);")
    # G134: bonus-resource removal, clearing yields and the Jungle clearing time.
    before("CvPlot","bool CvPlot::canBuild(","bValid = false;","if(ChmPoolSG::ResourceBuild(eBuild)) return ChmPoolSG::CanRemoveResource(*this,ePlayer);")
    # S123 Fox Apostles: bought only with Faith and only by holders, so they have no Gold price.
    # Preaching ends, not the unit, when charges or strength run out.
    before("CvCity","bool CvCity::IsCanPurchase(",'CvAssertMsg(eUnitType >= 0 || eBuildingType >= 0 || eProjectType >= 0, "No valid passed in");',
           "if(ChmPoolSG::Apostle(eUnitType) && !ChmPoolSG::CanBuyApostle(*this,ePurchaseYield,bTestTrainable)) return false;")
    before("CvCity","int CvCity::GetPurchaseCost(UnitTypes","int iModifier = pkUnitInfo->GetHurryCostModifier();",
           "if(ChmPoolSG::Apostle(eUnit)) return -1;")
    a="kPlayer.getProductionNeeded(getUnitType())"
    w("CvUnit","int CvUnit::upgradePriceBeforeCHM(",a,"kPlayer.getProductionNeeded((UnitTypes)ChmPoolSG::UpgradeFrom(kPlayer,getUnitType()))")
    a="if(GetReligionData()->GetSpreadsLeft() <= 0)"
    w("CvUnit","bool CvUnit::DoSpreadReligion(",a,"if(GetReligionData()->GetSpreadsLeft() <= 0 && !ChmPoolSG::ApostleSpent(*this))")
    a="if (iReligiousStrengthLoss > 0)"
    w("CvUnit","void CvUnit::DoAttrition(",a,"if (iReligiousStrengthLoss > 0 && !ChmPoolSG::ApostleAttrition(*this,iReligiousStrengthLoss))")
    # Missionary-style entry, after P74's own right of passage so P74 holders keep their units in place.
    before("CvUnit","bool CvUnit::canEnterTerritory(","if(kMyTeam.isFriendlyTerritory(eTeam))",
           "if(!bIsCity && ChmPoolSG::ApostleEntry(*this,eTeam)) return true;")
    a="GC.getMap().verifyUnitValidPlot();"
    w("CvTeam","void CvTeam::DoDeclareWar(",a,"ChmPoolSG::WarBump(GetID(),eTeam);\n\t"+a+"\n\tChmPoolSG::WarBump(NO_TEAM,NO_TEAM);")
    a="iTime += GC.getBuildInfo(eBuild)->getFeatureTime(getFeatureType());"
    w("CvPlot","int CvPlot::getBuildTime(",a,"iTime += ChmPoolSG::FeatureTime(*this,eBuild,ePlayer,GC.getBuildInfo(eBuild)->getFeatureTime(getFeatureType()));")
    a="return std::max(0, iProduction);"
    w("CvPlot","int CvPlot::getFeatureProduction(",a,"return ChmPoolSG::ClearProduction(*this,eBuild,ePlayer,*ppCity,std::max(0, iProduction));")
    before("CvPlot","bool CvPlot::changeBuildProgress(","setFeatureType(NO_FEATURE);","ChmPoolSG::ClearFood(*this,ePlayer,pCity);")
    before("CvPlot","bool CvPlot::changeBuildProgress(","bFinished = true;","ChmPoolSG::RemoveResource(*this,eBuild,ePlayer);")
    a="changeMoves(-GC.getMOVE_DENOMINATOR());"
    w("CvUnit","void CvUnit::setSetUpForRangedAttack(",a,"if(!ChmPoolSG::Has(getOwner(),306) || getUnitInfo().GetUnitCombatType()!=GC.getInfoTypeForString(\"UNITCOMBAT_SIEGE\")) "+a)
    a="setHasPromotion(ePromotion, true);"
    after("CvUnit","void CvUnit::promote(",a,"ChmPoolSG::Promotion(*this,false);")
    a="if(pkPromotionInfo->IsInstaHeal())"
    before("CvUnit","void CvUnit::promote(",a,"if(pkPromotionInfo->IsInstaHeal()) ChmPoolSG::Promotion(*this,true);")
    # P139 and S47 add their own free promotions to the extra module's check.
    a="ChmEconomy::FreePromotion(*this,false)"
    edit("CvUnit.cpp",a,"("+a+" || ChmPoolSG::FreePromotion(*this,false) || ChmSilverGold::FreePromotion(*this,false))")
    a="!ChmEconomy::FreePromotion(*this,true)"
    edit("CvUnit.cpp",a,"("+a+" && !ChmPoolSG::FreePromotion(*this,true) && !ChmSilverGold::FreePromotion(*this,true))")
    append("CvUnit","ChmEconomy::UpgradePrice(*this,upgradePriceBeforeCHM(eUnitType),true);","ChmPoolSG::Upgraded(*this);")
    before("CvUnit","void CvUnit::scrap(","kill(true);","ChmPoolSG::Scrap(*this);")
    before("CvUnit","void CvUnit::setXY(","CvCity* pkNewGarrisonCity = GetGarrisonedCity();","if(pOldPlot && pNewPlot && pNewPlot!=pOldPlot) ChmPoolSG::Moved(*this,*pOldPlot);")
    before("CvUnit","bool CvUnit::rebase(","return true;","ChmPoolSG::Rebased(*this);")
    # G119 bombers may attack after rebasing, but not rebase twice in a turn.
    before("CvUnit","bool CvUnit::canRebase(","return true;","if(!ChmPoolSG::CanRebaseAgain(*this)) return false;")
    # G122: melee and ranged attacks on cities, including the combat preview.
    w("CvUnit","int CvUnit::cityAttackModifier(","return (getExtraCityAttackPercent());","return getExtraCityAttackPercent()+ChmPoolSG::CityAttack(*this);")
    before("CvUnit","void CvUnit::doHeal(","changeDamage(","if(ChmPoolSG::BlocksHeal(*this))return;")
    after("CvUnit","int CvUnit::setDamage(","iOldValue = getDamage();","if(!restoreHealthState && iNewValue<iOldValue && ChmPoolSG::BlocksHeal(*this))return 0;")
    before("CvCity","void CvCity::doTurn(","changeDamage(-iHitsHealed);","if(!ChmPoolSG::BlocksHeal(*this))")
    a="int iModifier = GetGenericMaxStrengthModifier(pDefender, pToPlot, /*bIgnoreFlanking*/ false);"
    append("CvUnit",a,"iModifier+=ChmPoolSG::Attack(*this,pDefender,false);")
    a="iModifier = getExtraCombatPercent();"
    after("CvUnit","int CvUnit::GetMaxRangedCombatStrength(",a,"if(bAttacking) iModifier+=ChmPoolSG::Attack(*this,pOtherUnit,true);")
    a="int iAttackerTotalDamageInflicted = iAttackerDamageInflicted + pkDefender->getDamage();"
    before("CvUnitCombat","void CvUnitCombat::GenerateMeleeCombatInfo(",a,"iAttackerDamageInflicted=ChmPoolSG::FinalDamage(&kAttacker,pkDefender,iAttackerDamageInflicted,false);")
    for f,sig,att in (("CvUnit","int CvUnit::GetRangeCombatDamage(","this"),("CvUnit","int CvUnit::GetAirCombatDamage(","this"),("CvCity","int CvCity::rangeCombatDamage(","NULL")):
        before(f,sig,"return iAttackerDamage;","iAttackerDamage=ChmPoolSG::FinalDamage("+att+",pDefender,iAttackerDamage,true);")
    a="CvUnit* pDefender = kInfo.getUnit(BATTLE_UNIT_DEFENDER);"
    after("CvUnitCombat","void CvUnitCombat::ResolveCombat(",a,"if(kInfo.getDamageInflicted(BATTLE_UNIT_ATTACKER)>0) ChmPoolSG::Hit(pAttacker,pDefender,kInfo.getCity(BATTLE_UNIT_DEFENDER));")
    edit("CvUnit.cpp",
         "if((pLoopUnit->getDomainType() != DOMAIN_AIR) || !(pLoopUnit->hasMoved()))",
         "if(pLoopUnit->getDomainType() != DOMAIN_AIR || !pLoopUnit->hasMoved() || ChmPoolSG::CanInterceptAfterRebase(*pLoopUnit))", 2)
    # End-turn processing can also wake the aircraft before an enemy attacks.
    edit("CvUnit.cpp",
         "if((pLoopUnit->getDomainType() != DOMAIN_AIR) || (pLoopUnit->GetActivityType() == ACTIVITY_INTERCEPT))",
         "if(pLoopUnit->getDomainType() != DOMAIN_AIR || pLoopUnit->GetActivityType() == ACTIVITY_INTERCEPT || ChmPoolSG::CanInterceptAfterRebase(*pLoopUnit))", 2)
    w("CvUnit","int CvUnit::GetInterceptionDamage(","return iInterceptorDamage;","return ChmPoolSG::Intercept(*this,iInterceptorDamage,false);")
    after("CvUnitCombat","void CvUnitCombat::ResolveCombat(","CvUnit* pDefenderSupport = kInfo.getUnit(BATTLE_UNIT_INTERCEPTOR);","if(pDefenderSupport && kInfo.getDamageInflicted(BATTLE_UNIT_INTERCEPTOR)>0) ChmPoolSG::Intercept(*pDefenderSupport,1,true);")
    before("CvUnitCombat","void CvUnitCombat::GenerateAirSweepCombatInfo(","int iAttackerTotalDamageInflicted = iAttackerDamageInflicted + pkDefender->getDamage();","iDefenderDamageInflicted=ChmPoolSG::Intercept(*pkDefender,iDefenderDamageInflicted,false);")
    after("CvUnitCombat","void CvUnitCombat::ResolveAirSweep(","int iDefenderDamageInflicted = kCombatInfo.getDamageInflicted(BATTLE_UNIT_DEFENDER);","if(pkDefender && iDefenderDamageInflicted>0) ChmPoolSG::Intercept(*pkDefender,1,true);")
    w("CvEspionageClasses","int CvPlayerEspionage::CalcRequired(","return iTime;","return pCity && pCity->getOwner()!=m_pPlayer->GetID()?ChmPoolSG::EspionageTurns(m_pPlayer->GetID(),iTime):iTime;")
    w("CvVotingClasses","int CvLeague::CalculateStartingVotesForMember(","return iVotes;","return iVotes + (!IsInSpecialSession() && ChmPoolSG::Has(ePlayer,526)?1:0);")
    before("CvVotingClasses","void CvLeague::FinishSession(","DoClearProposals();","if(!IsInSpecialSession()) for(int i=0;i<MAX_MAJOR_CIVS;++i) if(ChmPoolSG::Has(i,526)) ChmPoolSG::Congress(i,GetSpentVotesForMember((PlayerTypes)i));")
    append("CvPlayer","pCityPlot = pOldCity->plot();","if(bConquest) ChmPoolSG::CaptureStart(*this,*pOldCity);")
    pre("CvPlayer","if(pNewCity) ChmEffects::OnCityReady(*this);","if(bConquest && pNewCity) ChmPoolSG::CaptureFinish(*this,*pNewCity);")
    a="GET_PLAYER(eAcceptedFromPlayer).GetTreasury()->ChangeGold(-iGoldAmount);"
    append("CvDealClasses",a,"if(iGoldAmount>0) ChmPoolSG::Spent(GET_PLAYER(eAcceptedFromPlayer));")
    a="GET_PLAYER(getOwner()).GetTreasury()->ChangeGold(-iGoldCost);"
    after("CvCity","void CvCity::Purchase(",a,"if(iGoldCost>0) ChmPoolSG::Spent(kPlayer);")
    for sig in ("CvUnit* CvPlayer::initUnit(","CvUnit* CvPlayer::initUnitWithNameOffset("):
        before("CvPlayer",sig,"return pUnit;","if(pUnit) ChmPoolSG::JointGreat(*pUnit);")
    before("CvCityCitizens","void CvCityCitizens::SetWorkingPlot(","if(GetCity()->isCitySelected())","ChmPoolSG::WorkersChanged(*GetCity());")
    a="return iMaintenance;"
    edit("CvTreasury.cpp",inc,inc+'\n#include "engineering/CHMEngineering.h"')
    w("CvTreasury","int CvTreasury::GetImprovementGoldMaintenance(",a,
      "return ChmPoolSG::RoadCost100(*m_pPlayer,iMaintenance)/100 + ChmEngineering::CanalMaintenance(*m_pPlayer);")
    a="iNetGold -= CalculateInflatedCosts() * 100;"
    after("CvTreasury","int CvTreasury::CalculateGrossGoldTimes100(",
          "iNetGold += GetGoldPerTurnFromReligion() * 100;",
          "iNetGold += ChmPoolSG::TollGold(*m_pPlayer) * 100;")
    after("CvTreasury","int CvTreasury::CalculateBaseNetGoldTimes100(",a,
        "if(ChmPoolSG::Has(m_pPlayer->GetID(),494) || ChmPrismatic::Has(m_pPlayer->GetID(),ChmPrismatic::Alpine)){int raw=m_iBaseImprovementGoldMaintenance*(100+m_pPlayer->GetRouteGoldMaintenanceMod())/100*m_pPlayer->getHandicapInfo().getRouteCostPercent()/100; iNetGold-=ChmPoolSG::RoadCost100(*m_pPlayer,raw)%100;}")
    append("CvEspionageClasses","m_aSpyList.push_back(kNewSpy);","ChmPoolSG::SpyArrived(*m_pPlayer);")
    # Stock owner visibility is contributed once per owned plot. Use the same
    # range when it is removed (transfer, border loss, hill/feature sight refresh).
    for flag in ("bIncrement","false","true"):
        a="changeAdjacentSight(getTeam(), GC.getPLOT_VISIBILITY_RANGE(), "+flag+", NO_INVISIBLE, NO_DIRECTION, false);"
        edit("CvPlot.cpp",a,a.replace("GC.getPLOT_VISIBILITY_RANGE()","GC.getPLOT_VISIBILITY_RANGE()+(ChmPoolSG::Has(getOwner(),279)?1:0)"))
    a="pLoopCity->doTurn();\n\t\t\t}"
    append("CvPlayer",a,"ChmPoolSG::FinishedHealing(*this,true);")
    a="int iModifier = GetGenericMaxStrengthModifier(pAttacker, pInPlot, /*bIgnoreUnitAdjacency*/ bFromRangedAttack);"
    append("CvUnit",a,"iModifier+=ChmPoolSG::Defend(*this,pAttacker);")
    a="if(bAttacking) iModifier+=ChmPoolSG::Attack(*this,pOtherUnit,true);"
    edit("CvUnit.cpp",a,a+" else iModifier+=ChmPoolSG::Defend(*this,pOtherUnit);")
    w("CvCity","bool CvCity::CanBuyAnyPlot(","const int iMaxRange = GC.getMAXIMUM_BUY_PLOT_DISTANCE();",
      "const int iMaxRange = ChmPoolSG::Has(getOwner(),506)?4:GC.getMAXIMUM_BUY_PLOT_DISTANCE();")
    # G137: natural wonders add Tourism to the capital and pay when another civilization finds them.
    before("CvCultureClasses","int CvCityCulture::GetBaseTourismBeforeModifiers()","return iBase;","iBase += ChmPoolSG::Tourism(*m_pCity);")
    after("CvPlot","bool CvPlot::setRevealed(","GET_TEAM(eTeam).ChangeNumNaturalWondersDiscovered(1);","ChmPoolSG::WonderFound(*this,eTeam);")
    # S127: moving along a river costs what a Road does, as the Iroquois move through friendly forest.
    a="\telse\n\t{\n\t\tiRouteCost = INT_MAX;\n\t\tiRouteFlatCost = INT_MAX;\n\t}"
    w("CvUnitMovement","void CvUnitMovement::GetCostsForMove(",a,"\telse if(ChmPoolSG::RiverRoad(*pUnit,*pFromPlot,*pToPlot))\n\t{\n\t\tCvRouteInfo* pRoadInfo = GC.getRouteInfo(ROUTE_ROAD);\n\t\tiRouteCost = pRoadInfo->getMovementCost();\n\t\tiRouteFlatCost = pRoadInfo->getFlatMovementCost() * iBaseMoves;\n\t}\n"+a)
    # G139: BNW's bonus for technologies that civilizations you have met already know is doubled.
    a="iModifier += (GC.getTECH_COST_TOTAL_KNOWN_TEAM_MODIFIER() * iKnownCount) / iPossibleKnownCount;"
    w("CvPlayer","int CvPlayer::calculateResearchModifier(",a,a.replace("iKnownCount)","iKnownCount * (ChmPoolSG::Has(GetID(),533) ? 2 : 1))"))
    # G140: a city that starts We Love the King Day sets the player's other cities celebrating.
    after("CvCity","void CvCity::DoTestResourceDemanded()","SetWeLoveTheKingDayCounter(/*20*/ GC.getCITY_RESOURCE_WLTKD_TURNS());","ChmPoolSG::Celebrated(*this);")
    append("CvPlayer","pLoopCity->doTurn();\n\t\t\t}","ChmPoolSG::CitiesDone(*this);")
    # S128: plundering pays double, and the plundering unit heals and gains experience.
    before("CvTradeClasses","bool CvPlayerTrade::PlunderTradeRoute(","m_pPlayer->GetTreasury()->ChangeGold(iPlunderGoldValue);",
           "iPlunderGoldValue = ChmPoolSG::Plundered(*m_pPlayer,*pPlunderPlot,iPlunderGoldValue);")
    # S129: cheaper Inquisitors; removing heresy pays Faith and keeps other religions out for a while.
    before("CvCity","int CvCity::GetFaithPurchaseCost(UnitTypes","// Make the number not be funky",
           "if(pkUnitInfo->IsRemoveHeresy() && ChmPoolSG::Has(getOwner(),326)) iCost = iCost * 70 / 100;\n")
    before("CvUnit","bool CvUnit::DoRemoveHeresy()","pCity->GetCityReligions()->RemoveOtherReligions(GetReligionData()->GetReligion(), getOwner());",
           "ChmPoolSG::Cleansed(*this,*pCity);")
    before("CvReligionClasses","bool CvCityReligions::IsDefendedAgainstSpread(","CvUnit* pLoopUnit;",
           "if(ChmPoolSG::Guarded(*m_pCity,eReligion)) return true;")
    for sig in ("void CvCityReligions::AddReligiousPressure(","void CvCityReligions::AddSpyPressure("):
        before("CvReligionClasses",sig,"ReligionTypes eOldMajorityReligion = GetReligiousMajority();",
               "if(ChmPoolSG::Guarded(*m_pCity,eReligion)) return;")
    w("CvReligionClasses","void CvCityReligions::AddHolyCityPressure()","if(it->m_bFoundedHere)",
      "if(it->m_bFoundedHere && !ChmPoolSG::Guarded(*m_pCity,it->m_eReligion))")
    # G142: citizens of a city being razed move to the player's other cities.
    before("CvCity","bool CvCity::DoRazingTurn()","kPlayer.disband(this);","ChmPoolSG::Resettle(*this,getPopulation());")
    before("CvCity","bool CvCity::DoRazingTurn()","changePopulation(-iPopulationDrop, true);","ChmPoolSG::Resettle(*this,std::min(iPopulationDrop,getPopulation()));")
    # S130: civilians take no Fallout damage.
    a="if(0 != GC.getFeatureInfo(eFeature)->getTurnDamage())"
    w("CvUnit","void CvUnit::doTurn()",a,a[:-1]+" && !ChmPoolSG::FalloutSafe(*this))")
    # G143: gifting a unit, in another civilization's territory or from afar to a city-state, pays Gold.
    before("CvUnit","void CvUnit::gift(","pGiftUnit->convert(this, false);","ChmPoolSG::Gifted(*this);")
    after("CvPlayer","void CvPlayer::AddIncomingUnit(","SetIncomingUnitType(eFromPlayer, eUnitType);","ChmPoolSG::Gifted(*pUnit);")
