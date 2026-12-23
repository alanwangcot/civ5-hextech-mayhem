"""Hook verified BNW Expansion2 source locations in the build's SDK staging copy."""

def apply(edit):
    for path in ("CvPlayer.cpp", "CvTeam.cpp", "CvCity.cpp", "CvUnit.cpp", "CvPlot.cpp", "CvDllNetMessageHandler.cpp", "CvBuildingClasses.cpp"):
        anchor = '#include "CvGameCoreDLLPCH.h"'
        edit(path, anchor, anchor + '\n#include "effects/CHMEffects.h"\n#include "effects/CHMCities.h"')

    # BNW normally sends only a notification in multiplayer. Send the same local
    # presentation as single player on first construction (also P11 and P42).
    # Keep the notification, replay and single-player achievement code intact.
    anchor = "CvNotifications* pNotifications = GET_PLAYER(m_pCity->getOwner()).GetNotifications();"
    edit.within("CvBuildingClasses.cpp", "void CvCityBuildings::SetNumRealBuildingTimed(",
                anchor, """if (m_pCity->getOwner() == GC.getGame().getActivePlayer())
                            {
                                CvPopupInfo popup(BUTTONPOPUP_WONDER_COMPLETED_ACTIVE_PLAYER, eIndex);
                                GC.GetEngineUserInterface()->AddPopup(popup);
                            }
                            """ + anchor)

    # S04 and G02 change both land sight and transport sight. Stock refreshes only the
    # land field; on a transport its later range refresh would subtract the new
    # radius before that extra ring had ever contributed visibility.
    anchor = "ChangeEmbarkExtraVisibility((thisPromotion.GetEmbarkExtraVisibility()) * iChange);"
    edit("CvUnit.cpp", anchor,
         "const bool chmEmbarkedSight = thisPromotion.GetEmbarkExtraVisibility() != 0 && isEmbarked() && "
         '(eIndex == GC.getInfoTypeForString("PROMOTION_CHM_TRAILBLAZER") || '
         'eIndex == GC.getInfoTypeForString("PROMOTION_CHM_SCOUT_SIGHT")) && canChangeVisibility();\n'
         "\t\tif (chmEmbarkedSight) plot()->changeAdjacentSight(getTeam(), visibilityRange(), false, "
         "getSeeInvisibleType(), getFacingDirection(true));\n\t\t" + anchor +
         "\n\t\tif (chmEmbarkedSight) plot()->changeAdjacentSight(getTeam(), visibilityRange(), true, "
         "getSeeInvisibleType(), getFacingDirection(true));")

    anchor = "m_iHappiness = getHandicapInfo().getHappinessDefault();"
    edit("CvPlayer.cpp", anchor, anchor + "\n\tm_iHappiness += ChmEffects::Happiness(GetID());")
    anchor = "iThreshold += GetNumGoldenAges() *"
    edit("CvPlayer.cpp", anchor,
         "iThreshold += std::max(0, GetNumGoldenAges() - ChmCities::GiftedGoldenAgeStarts(GetID())) *")
    # acquireCity uses the same allocator as founding, then overwrites the
    # city's population/buildings and may liberate or disband the temporary city.
    anchor = "CvCity* initCity(int iX, int iY, bool bBumpUnits = true, bool bInitialFounding = true);"
    edit("CvPlayer.h", anchor, anchor[:-2]+", bool bDeferChmRewards = false);")
    anchor = "CvCity* CvPlayer::initCity(int iX, int iY, bool bBumpUnits, bool bInitialFounding)"
    edit("CvPlayer.cpp", anchor, anchor[:-1]+", bool bDeferChmRewards)")
    anchor = "pCity->GetCityStrategyAI()->UpdateFlavorsForNewCity();"
    edit("CvPlayer.cpp", anchor, anchor+"\n\t\tif(!bDeferChmRewards) ChmEffects::OnCityReady(*this);")
    anchor = "pNewCity = initCity(pCityPlot->getX(), pCityPlot->getY(), !bConquest, (!bConquest && !bGift));"
    edit("CvPlayer.cpp", anchor, anchor[:-2]+", true);")
    anchor = "ICvEngineScriptSystem1* pkScriptSystem = gDLL->GetScriptSystem();\n\tif(pkScriptSystem && pNewCity != NULL)"
    edit("CvPlayer.cpp", anchor, "if(pNewCity) ChmEffects::OnCityReady(*this);\n\t"+anchor)
    anchor = "void CvPlayer::doTurn()\n{"
    edit("CvPlayer.cpp", anchor, anchor + "\n\tChmEffects::OnTurnStart(*this);")

    # Report Palace grants through BNW's actual building totals. Culture and
    # Faith have dedicated getters and do not pass through the normal four.
    for field, y in (("m_iJONSCulturePerTurnFromBuildings", "YIELD_CULTURE"),
                     ("m_iFaithPerTurnFromBuildings", "YIELD_FAITH"),
                     ("m_aiBaseYieldRateFromBuildings[eIndex]", "eIndex")):
        edit("CvCity.cpp", f"return {field};", f"return {field} + ChmEffects::PalaceYield(*this,{y});")
    anchor = "iTempMod = GetWonderProductionModifier();"
    edit("CvCity.cpp", anchor, anchor +
         "\n\t\tif (::isWorldWonderClass(kBuildingClassInfo))"
         "\n\t\t\tiTempMod += ChmEffects::WorldWonderProduction(*this);")

    anchor = "iProductionNeeded = getProductionNeeded(eTrainUnit) * 100;"
    edit("CvCity.cpp", anchor,
         "if (GC.getUnitInfo(eTrainUnit)->GetCombat() > 0 || GC.getUnitInfo(eTrainUnit)->GetRangedCombat() > 0 "
         "|| GC.getUnitInfo(eTrainUnit)->GetNukeDamageLevel() >= 0)\n\t\t\t\t\tChmEffects::OnEligibleOrderCompleted(kOwner);"
         "\n\t\t\t\t" + anchor)
    anchor = "iProductionNeeded = getProductionNeeded(eConstructBuilding) * 100;"
    edit("CvCity.cpp", anchor,
         "if (bResult && !::isLimitedWonderClass(pkBuildingInfo->GetBuildingClassInfo()))"
         "\n\t\t\t\t\tChmEffects::OnEligibleOrderCompleted(kOwner);\n\t\t\t\t" + anchor)

    anchor = "GetTeamTechs()->SetHasTech(eIndex, bNewValue);"
    edit("CvTeam.cpp", anchor, anchor + "\n\t\t\tif (bNewValue) ChmEffects::OnTechAcquired(GetID(), eIndex);")
    anchor = "m_eCurrentEra = eNewValue;"
    edit("CvTeam.cpp", anchor,
         "if (eNewValue > m_eCurrentEra) ChmEffects::OnEraEntered(GetID());\n\t\t" + anchor)

    anchor = "int iExtraTerritoryClaim = GetPlayerTraits()->GetExtraFoundedCityTerritoryClaimRange();"
    edit("CvPlayer.cpp", anchor, "ChmCities::OnFounded(*pCity);\n\t" + anchor)
    anchor = "GET_TEAM(getTeam()).GetTeamTechs()->ChangeResearchProgressTimes100(eCurrentTech, iBeakersTowardsTechTimes100, GetID());"
    edit("CvPlayer.cpp", anchor, "int chmResearchCost = GET_TEAM(getTeam()).GetTeamTechs()->GetResearchCost(eCurrentTech);\n\t\t\t\t" +
         anchor + "\n\t\t\t\tChmCities::OnResearchCompleted(*this, eCurrentTech, chmResearchCost);")
    anchor = "CvCivilizationInfo& thisCiv = getCivilizationInfo();\n\n\tif(!(owningTeam.isObsoleteBuilding(eBuilding)) || bObsolete)"
    edit("CvCity.cpp", anchor, anchor.replace("\n\n", "\n\tif (iChange > 0) ChmCities::OnBuildingCompleted(*this, eBuilding);\n\n"))
    # A policy can temporarily sell a real building while converting it to a free copy.
    # Only settle a removal after the genuine sale or loss of the last free copy.
    anchor = "pCity->GetCityBuildings()->DoSellBuilding(eBuilding);"
    edit("CvDllNetMessageHandler.cpp", anchor, anchor + "\n\t\tChmCities::ClearAbsentPaperMaker(*pCity,eBuilding);")
    anchor = "m_pCity->processBuilding(eIndex, iNewValue - iOldNumBuilding, true);"
    edit("CvBuildingClasses.cpp", anchor, anchor + "\n\t\t\t\tif(!iNewValue) ChmCities::ClearAbsentPaperMaker(*m_pCity,eIndex);")
    anchor = "changeFood(-(std::max(0, (growthThreshold() - getFoodKept()))));\n\t\t\tchangePopulation(1);"
    edit("CvCity.cpp", anchor, anchor.replace("getFoodKept()", "ChmCities::GrowthFoodKept(*this,growthThreshold(),getFoodKept())") + "\n\t\t\tChmCities::OnGrowth(*this);")
    for anchor, changed in (
        ("return m_aiBaseYieldRateFromMisc[eIndex];", "return m_aiBaseYieldRateFromMisc[eIndex] + ChmCities::CityYield(*this,eIndex);"),
        ("int iFaith = GetFaithPerTurnFromBuildings();", "int iFaith = GetFaithPerTurnFromBuildings() + ChmCities::CityYield(*this,YIELD_FAITH);"),
        ("iCulturePerTurn += GetJONSCulturePerTurnFromBuildings();", "iCulturePerTurn += GetJONSCulturePerTurnFromBuildings() + ChmCities::CityYield(*this,YIELD_CULTURE);"),
        ("iTempMod = getYieldRateModifier(eIndex);", "iTempMod = getYieldRateModifier(eIndex) + ChmCities::SoloCapitalModifier(*this,eIndex);"),
    ):
        edit("CvCity.cpp", anchor, changed)
    for anchor, extra in (
        ("pTraits->GetGoldenAgeMoveChange()", "ChmCities::GoldenAgeMoves(getOwner())"),
        ("kPlayer.GetPlayerTraits()->GetGoldenAgeCombatModifier()", "ChmCities::GoldenAgeStrength(getOwner())"),
        ("pTraits->GetGoldenAgeCombatModifier()", "ChmCities::GoldenAgeStrength(getOwner())"),
    ):
        edit("CvUnit.cpp", anchor + ";", anchor + " + " + extra + ";")

    anchor = "int iStartedYet = pPlot->getBuildProgress(eBuild);"
    edit("CvUnit.cpp", anchor, anchor + "\n\tconst bool chmFast = ChmCities::FastBuild(*this,eBuild);")
    anchor = "bFinished = pPlot->changeBuildProgress(eBuild, workRate(false), getOwner());"
    edit("CvUnit.cpp", "\t\t" + anchor, "\t\tif (!chmFast) " + anchor)
    edit("CvUnit.cpp", "\n\t" + anchor, "\n\tbFinished = pPlot->changeBuildProgress(eBuild, chmFast ? "
         "std::max(1,pPlot->getBuildTime(eBuild,getOwner())-pPlot->getBuildProgress(eBuild)) : workRate(false), getOwner());")
    anchor = "// Update Resource info\n\t\tif(pkBuildInfo)"
    edit("CvUnit.cpp", anchor, "ChmCities::OnBuildFinished(*this,eBuild,chmFast);\n\t\t" + anchor)
    edit.within("CvUnit.cpp","bool CvUnit::discover()","kill(true);",
                "kill(true);\n\tChmCities::ScientistDiscovered(*this);")

    anchor = "PlayerTypes eOldOwner = getOwner();;"
    edit("CvPlot.cpp", anchor, anchor + "\n\t\tChmCities::BeaconOwnerChanged(*this,eNewValue);")
    anchor = "ImprovementTypes eOldImprovement = getImprovementType();"
    edit("CvPlot.cpp", anchor, anchor + "\n\tif (eOldImprovement != eNewValue) ChmCities::ImprovementChanged(*this,eOldImprovement);")
    # S10 needs the unit that actually supplied sight, including when two
    # units share a tile. Non-unit sources (borders, map trades, etc.) pass NULL.
    for arg, default in (("bool bBasedOnUnit","=true"), ("bool bAlwaysSeeInvisible",""),
                         ("TeamTypes eFromTeam"," = NO_TEAM")):
        edit("CvPlot.h", arg+default+");", arg+default+", CvUnit* pSightUnit = NULL);")
        edit("CvPlot.cpp", arg+")", arg+", CvUnit* pSightUnit)")
    end = "true, getSeeInvisibleType(), getFacingDirection(true)"
    edit("CvUnit.cpp", end+");", end+", true, this);", 8)
    end = "pLoopUnit->getSeeInvisibleType(), pLoopUnit->getFacingDirection(true)"
    edit("CvPlot.cpp", end+");", end+", true, pLoopUnit);", 2)
    end = "(bBasedOnUnit && thisRing < 2)?true:false"
    edit("CvPlot.cpp", end+");", end+", pSightUnit);", 8)
    end = "changeVisibilityCount(eTeam, 1, eSeeInvisible, false /*bInformExplorationTracking*/, false"
    edit("CvPlot.cpp", end+");", end+", pSightUnit);")
    edit("CvPlot.cpp", "if (!setRevealed(eTeam, true))",
         "if (!setRevealed(eTeam, true, false, NO_TEAM, pSightUnit))")
    anchor = "m_bfRevealed.ToggleBit(eTeam);"
    edit("CvPlot.cpp", anchor, anchor + "\n\t\tif (bNewValue && pSightUnit) ChmCities::OnPlotRevealed(*pSightUnit,*this);")

    anchor = "bool CvCity::canContinueProduction(OrderData order)\n{"
    edit("CvCity.cpp", anchor, anchor + "\n\tif (!ChmCities::MayProduce(*this,order.eOrderType,order.iData1)) return false;")
    anchor = "void CvCity::pushOrder(OrderTypes eOrder, int iData1, int iData2, bool bSave, bool bPop, bool bAppend, bool bRush)\n{"
    edit("CvCity.cpp", anchor, anchor + "\n\tif (!ChmCities::MayProduce(*this,eOrder,iData1)) return;")
    anchor = "iMultiplier += thisPlayer.getProductionModifier(eUnit, toolTipSink);"
    edit("CvCity.cpp", anchor, anchor + "\n\tiMultiplier += ChmCities::DrillModifier(*this,eUnit);")
    anchor = "doProduction(bAllowNoProduction);"
    edit("CvCity.cpp", anchor, anchor + "\n\t\tChmCities::FinishDrillTurn(*this);")
    edit("Lua/CvLuaCity.cpp", '#include "CvLuaCity.h"', '#include "CvLuaCity.h"\n#include "../effects/CHMCities.h"')
    for func, order, param in (("Train","ORDER_TRAIN","iUnit"),("Construct","ORDER_CONSTRUCT","iBuilding"),
                               ("Create","ORDER_CREATE","iProject"),("Prepare","ORDER_PREPARE","iSpecialist"),
                               ("Maintain","ORDER_MAINTAIN","iProcess")):
        anchor = "const bool bResult = pkCity->can"+func+"("
        allowed = "ChmCities::MayProduce(*pkCity,"+order+","+param+")"
        if func=="Train":
            allowed = "(bWillPurchase || "+allowed+")"
        edit("Lua/CvLuaCity.cpp", anchor, "const bool bResult = "+allowed+" && pkCity->can"+func+"(")

    anchor = "if(!(GET_PLAYER(getOwner()).canConstruct(eBuilding, bContinue, bTestVisible, bIgnoreCost, toolTipSink)))"
    edit("CvCity.cpp", anchor, "if (!ChmCities::MayConstruct(*this,eBuilding)) return false;\n\t" + anchor)
    anchor = "const CvBuildingClassInfo& kBuildingClassInfo = thisBuildingEntry->GetBuildingClassInfo();"
    edit("CvCity.cpp", anchor, anchor + "\n\tiMultiplier += ChmCities::BuildingProductionModifier(*this,eBuilding);")
    anchor = "changeProductionTimes100(getCurrentProductionDifferenceTimes100(false, true));"
    edit("CvCity.cpp", anchor, anchor + "\n\t\tChmCities::ApplyCredits(*this);")
    anchor = "iProductionGold = ((iBuildingProduction * iMaxedBuildingGoldPercent) / 100);"
    edit("CvCity.cpp", anchor, "ChmCities::OnWonderLost(*this,eExpiredBuilding,iBuildingProduction);\n\t\t\t\t\t" + anchor)
