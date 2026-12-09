"""BNW economic and diplomacy entry points used by the CHM card set."""

def apply(edit):
    inc = '#include "CvGameCoreDLLPCH.h"'
    for file in ["CvCity.cpp", "CvUnit.cpp", "CvPlayer.cpp", "CvMinorCivAI.cpp", "CvTradeClasses.cpp"]:
        edit(file, inc, inc + '\n#include "extra/CHMEconomy.h"')

    at = "GC.getPLOT_COST_APPEARANCE_DIVISOR();\n\tiCost /= iDivisor;\n\tiCost *= iDivisor;\n\n\treturn iCost;"
    edit("CvCity.cpp", at, at.replace("return iCost;", "return ChmEconomy::PlotPrice(getOwner(),iCost,this);"))
    at = "thisPlayer.ChangeNumPlotsBought(1);"
    edit("CvCity.cpp", at, at + "\n\tChmEconomy::BoughtPlot(getOwner());")

    # Leave the engine's original cost available when a successful upgrade
    # consumes just its unpaid credit. Tooltips use the ordinary public function.
    decl = "int upgradePrice(UnitTypes eUnit) const;"
    edit("CvUnit.h", decl, decl + "\n\tint upgradePriceBeforeCHM(UnitTypes eUnit) const;")
    at = "int CvUnit::upgradePrice(UnitTypes eUnit) const"
    edit("CvUnit.cpp", at, at +
         "\n{\n    return ChmEconomy::UpgradePrice(*this,upgradePriceBeforeCHM(eUnit),false);\n}\n\n" +
         "int CvUnit::upgradePriceBeforeCHM(UnitTypes eUnit) const")
    at = "pNewUnit->convert(this, true);\n\t\tpNewUnit->setupGraphical();"
    edit("CvUnit.cpp", at, "ChmEconomy::UpgradePrice(*this,upgradePriceBeforeCHM(eUnitType),true);\n\t\t" + at)
    at = "int iResult = CreateUnit(eTrainUnit, eTrainAIUnit);"
    edit("CvCity.cpp", at, at +
         "\n\t\t\tif(iResult != FFreeList::INVALID_INDEX) ChmEconomy::Trained(kOwner.getUnit(iResult));")

    at = "CvUnit* pUnit = kPlayer.getUnit(iResult);\n\t\t\t\tif (!pUnit->getUnitInfo().CanMoveAfterPurchase())"
    edit("CvCity.cpp", at, "ChmEconomy::GoldPurchase(*this,iGoldCost);\n\t\t\t\t" + at)
    at = "bResult = CreateBuilding(eBuildingType);\n\n\t\t\tICvEngineScriptSystem1*"
    edit("CvCity.cpp", at, at.replace("\n\n", "\n\t\t\tif(bResult) ChmEconomy::GoldPurchase(*this,iGoldCost);\n\n"))
    at = "iFriendship *= iVisibleDivisor;\n\n\treturn iFriendship;"
    edit("CvMinorCivAI.cpp", at, at.replace("return iFriendship;", "return ChmEconomy::GiftInfluence(eMajor,iFriendship);"))
    at = "void CvPlayer::DoYieldsFromKill(UnitTypes eAttackingUnitType, UnitTypes eKilledUnitType, int iX, int iY, bool bWasBarbarian, int iExistingDelay)\n{"
    edit("CvPlayer.cpp", at, at + """
    if(bWasBarbarian && eKilledUnitType!=NO_UNIT) {
        CvUnitEntry* killed=GC.getUnitInfo(eKilledUnitType);
        if(killed && (killed->GetCombat()>0 || killed->GetRangedCombat()>0)) ChmEconomy::BarbarianKilled(GetID());
    }""")
    at = "iNumRoutes /= 100;\n\n\treturn iNumRoutes;"
    edit("CvTradeClasses.cpp", at, at.replace("return iNumRoutes;", "return iNumRoutes + ChmEconomy::ExtraRoutes(m_pPlayer->GetID());"))
    at = "return m_aiBaseYieldRateFromMisc[eIndex]"
    edit("CvCity.cpp", at, at + " + ChmEconomy::CityYield(*this,eIndex)")
    at = "iCulturePerTurn += GetJONSCulturePerTurnFromBuildings() + ChmCities::CityYield(*this,YIELD_CULTURE);"
    edit("CvCity.cpp",at,at[:-1]+" + ChmEconomy::CityYield(*this,YIELD_CULTURE);")
    at = "bool bResult = CreateBuilding(eConstructBuilding);"
    edit("CvCity.cpp", at, at + "\n\t\t\t\tif (bResult) ChmEconomy::BuildingFinished(*this,eConstructBuilding);")
    at = "ChmEffects::OnTurnStart(*this);"
    edit("CvPlayer.cpp", at, at+"\n\tChmEconomy::ResolveHunters(*this);")
    at = "(getExperience() >= experienceNeeded()) && canAcquirePromotionAny()"
    edit("CvUnit.cpp",at,"(getExperience() >= experienceNeeded() || ChmEconomy::FreePromotion(*this,false)) && canAcquirePromotionAny()")
    at = "if(!isPromotionReady())"
    edit.within("CvUnit.cpp","bool CvUnit::canPromote(",at,
                "if(!isPromotionReady() || (pkPromotionInfo->IsInstaHeal() && getExperience()<experienceNeeded()))")
    at = "if(!pkPromotionInfo->IsLeader())\n\t{\n\t\tchangeLevel(1);"
    edit("CvUnit.cpp",at,at.replace("if(!pkPromotionInfo->IsLeader())",
         "if(!pkPromotionInfo->IsLeader() && (pkPromotionInfo->IsInstaHeal() || !ChmEconomy::FreePromotion(*this,true)))"))
