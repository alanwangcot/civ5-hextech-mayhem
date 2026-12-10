"""Preserve BNW commands and their cost, tile, charge and ownership checks for the civilization augments."""
def apply(edit):
    inc='#include "CvGameCoreDLLPCH.h"'
    for file in ("CvGame.cpp","CvCity.cpp","CvPlot.cpp","CvPlayer.cpp","CvUnit.cpp","CvUnitMovement.cpp"):
        edit(file,inc,inc+'\n#include "poolciv/ChmPoolCiv.h"')
    def after(file,line,code): edit(file,line,line+'\n\t'+code)
    def w(file,signature,old,new): edit.within(file,signature,old,new)

    a="iYield = calculateNatureYield(eYield, ((ePlayer != NO_PLAYER) ? GET_PLAYER(ePlayer).getTeam() : NO_TEAM));"
    after("CvPlot.cpp",a,"iYield += ChmPoolCiv::PlotYield(*this,bDisplay ? getRevealedOwner(GC.getGame().getActiveTeam()) : getOwner(),getFeatureType(),IsImprovementPillaged()?NO_IMPROVEMENT:eImprovement,eYield);")
    a="if(eRoute != NO_ROUTE)\n\t{\n\t\teImprovement = getImprovementType();"
    edit("CvPlot.cpp",a,"iYield += ChmPoolCiv::PlotYield(*this,getOwner(),bIgnoreFeature?NO_FEATURE:getFeatureType(),eImprovement,eYield);\n\t"+a)
    a="return m_aiBaseYieldRateFromMisc[eIndex]"
    edit("CvCity.cpp",a,a+" + ChmPoolCiv::CityYield(*this,eIndex)")
    w("CvCity.cpp","int CvCity::GetBaseJONSCulturePerTurn()","return iCulturePerTurn;","return iCulturePerTurn+ChmPoolCiv::CityYield(*this,YIELD_CULTURE);")
    a="CvCivilizationInfo& thisCiv = getCivilizationInfo();"
    w("CvCity.cpp","void CvCity::processBuilding(",a,a+"\n\tif(iChange>0) ChmPoolCiv::Building(*this,eBuilding);")
    a="if (!pUnit->getUnitInfo().CanMoveAfterPurchase())"
    edit("CvCity.cpp",a,"if (!ChmPoolCiv::Purchase(*pUnit) && !pUnit->getUnitInfo().CanMoveAfterPurchase())")
    a="CvUnit* pUnit = kPlayer.getUnit(iResult);\n\t\t\tpUnit->setMoves(0);"
    edit("CvCity.cpp",a,a.replace("pUnit->setMoves(0);","if(!ChmPoolCiv::Purchase(*pUnit)) pUnit->setMoves(0);"))
    w("CvCity.cpp","int CvCity::getProductionNeeded(UnitTypes","return iNumProductionNeeded;","return ChmPoolCiv::TrainingCost(*this,eUnit,iNumProductionNeeded);")
    a="GetPurchaseCostFromProduction(getProductionNeeded(eUnit))"
    w("CvCity.cpp","int CvCity::GetPurchaseCost(UnitTypes",a,
      "GetPurchaseCostFromProduction(ChmPoolCiv::Has(getOwner(),ChmPoolCiv::Anglers) && eUnit==GC.getInfoTypeForString(\"UNIT_WORKBOAT\") ? GET_PLAYER(getOwner()).getProductionNeeded(eUnit) : getProductionNeeded(eUnit))")
    for typ in ("UnitTypes","BuildingTypes"):
        w("CvCity.cpp","int CvCity::GetPurchaseCost("+typ,"return iCost;","return ChmPoolCiv::PuppetPrice(*this,iCost);")
    a="if(GC.getBuildInfo(eBuild)->getTechPrereq() != NO_TECH)"
    w("CvPlayer.cpp","bool CvPlayer::canBuild(",a,"if(!ChmPoolCiv::EarlierBuild(*this,eBuild) && GC.getBuildInfo(eBuild)->getTechPrereq() != NO_TECH)")
    a="if(!canHaveImprovement(eImprovement, eTeam, bTestVisible))"
    w("CvPlot.cpp","bool CvPlot::canBuild(",a,"if(!ChmPoolCiv::LuxurySite(*this,ePlayer,eBuild) && !canHaveImprovement(eImprovement, eTeam, bTestVisible))")
    a="if(!GC.getImprovementInfo(eImprovement)->IsIgnoreOwnership())"
    w("CvPlot.cpp","bool CvPlot::canBuild(",a,"if(!ChmPoolCiv::LuxurySite(*this,ePlayer,eBuild) && !GC.getImprovementInfo(eImprovement)->IsIgnoreOwnership())")
    a="if(!(m_pUnitInfo->GetBuilds(eBuild)))"
    w("CvUnit.cpp","bool CvUnit::canBuild(",a,
      "if(ChmPoolCiv::BoatStation(*this,eBuild) && (!pPlot->isWater() || !ChmPoolCiv::LuxurySite(*pPlot,getOwner(),eBuild))) return false;\n\tif(pPlot->isWater() && ChmPoolCiv::LuxurySite(*pPlot,getOwner(),eBuild) && !ChmPoolCiv::BoatStation(*this,eBuild)) return false;\n\t"+a)
    a="if (!chmFast && !ChmSilverGold::CanRepair(*this,eBuild)) bFinished = pPlot->changeBuildProgress(eBuild, workRate(false), getOwner());"
    w("CvUnit.cpp","bool CvUnit::build(",a,a.replace("if (!chmFast", "if (!ChmPoolCiv::BoatStation(*this,eBuild) && !chmFast").replace("workRate(false)","workRate(false,eBuild)"))
    w("CvUnit.cpp","bool CvUnit::build(",": workRate(false), getOwner());",": workRate(false,eBuild), getOwner());")
    a="(chmFast || ChmSilverGold::CanRepair(*this,eBuild)) ?"
    w("CvUnit.cpp","bool CvUnit::build(",a,"(chmFast || ChmSilverGold::CanRepair(*this,eBuild) || ChmPoolCiv::BoatStation(*this,eBuild)) ?")
    w("CvUnit.cpp","bool CvUnit::build(","if(pkBuildInfo->isKill())","if(pkBuildInfo->isKill() || ChmPoolCiv::BoatStation(*this,eBuild))")
    w("CvUnit.cpp","int CvUnit::workRate(","return iRate;","iRate=ChmPoolCiv::WorkRate(*this,eBuild==NO_BUILD ? getBuildType() : eBuild,iRate);\n\treturn iRate;")
    w("CvUnit.cpp","int CvUnit::GetCaptureChance(","return iRtnValue;","return ChmPoolCiv::CaptureChance(*this,iRtnValue);")
    after("CvPlot.cpp","setImprovementType(eImprovement, ePlayer);","ChmPoolCiv::FinishedImprovement(*this,ePlayer,eImprovement);")
    after("CvPlot.cpp","SetImprovedByGiftFromMajor(bGiftFromMajor);","ChmPoolCiv::RefreshStation(*this);")
    w("CvPlot.cpp","void CvPlot::SetImprovementPillaged(","// Quantified Resource changes","ChmPoolCiv::RefreshStation(*this);\n\t\t// Quantified Resource changes")
    w("CvPlot.cpp","void CvPlot::setResourceType(","updateYield();","ChmPoolCiv::RefreshStation(*this);\n\t\tupdateYield();")
    a="// Update happiness if there's a luxury or natural wonder here"
    w("CvPlot.cpp","void CvPlot::setOwner(",a,"ChmPoolCiv::RefreshStation(*this);\n\t\t\t"+a)
    a="// Propagate any actual changes"
    w("CvPlayer.cpp","void CvPlayer::UpdateResourcesSiphoned()",a,"std::vector<int> chmCopies; ChmPoolCiv::StationCopies(*this,chmCopies);\n\tfor(size_t i=0;i<chmCopies.size();++i) vDeltas[i]+=chmCopies[i];\n\t"+a)

    # Use the stock synchronized Found mission. Only this Merchant's path bypasses Venice's secondary-city restriction.
    for file,old,new in (
        ("CvPlayer.h","bool canFound(int iX, int iY, bool bTestVisible = false) const;","bool canFound(int iX, int iY, bool bTestVisible = false,bool merchant=false) const;"),
        ("CvPlayer.h","void found(int iX, int iY);","void found(int iX, int iY,bool merchant=false);"),
        ("CvPlayer.cpp","bool CvPlayer::canFound(int iX, int iY, bool bTestVisible) const","bool CvPlayer::canFound(int iX, int iY, bool bTestVisible,bool merchant) const"),
        ("CvPlayer.cpp","void CvPlayer::found(int iX, int iY)","void CvPlayer::found(int iX, int iY,bool merchant)")):
        edit(file,old,new)
    w("CvPlayer.cpp","bool CvPlayer::canFound(","if (GetPlayerTraits()->IsNoAnnexing() && getCapitalCity())",
       "if (!merchant && GetPlayerTraits()->IsNoAnnexing() && getCapitalCity())")
    w("CvPlayer.cpp","void CvPlayer::found(","if(!canFound(iX, iY))","if(!canFound(iX, iY,false,merchant))")
    w("CvUnit.cpp","bool CvUnit::canFound(","if(!m_pUnitInfo->IsFound())","if(!m_pUnitInfo->IsFound() && !ChmPoolCiv::MerchantFounder(*this))")
    w("CvUnit.cpp","bool CvUnit::canFound(","canFound(pPlot->getX(), pPlot->getY(), bTestVisible)","canFound(pPlot->getX(), pPlot->getY(), bTestVisible,ChmPoolCiv::MerchantFounder(*this))")
    w("CvUnit.cpp","bool CvUnit::found()","kPlayer.found(getX(), getY());",
      "const bool merchant=ChmPoolCiv::MerchantFounder(*this);\n\tkPlayer.found(getX(),getY(),merchant);\n\tif(merchant && pPlot->getPlotCity()) { ChmPoolCiv::Puppet(kPlayer,*pPlot->getPlotCity()); kPlayer.DoGreatPersonExpended(getUnitType()); }")
    a="kUnitTeam.isBridgeBuilding() ||"
    edit("CvUnitMovement.cpp",a,"kUnitTeam.isBridgeBuilding() || ChmPoolCiv::Has(pUnit->getOwner(),ChmPoolCiv::Rivers) ||")
    a="int iTempMod;"
    w("CvCity.cpp","int CvCity::getBaseYieldRateModifier(",a,a+"\n\tif(eIndex==YIELD_PRODUCTION) iModifier+=ChmPoolCiv::RiverProduction(*this);")
    a="int iTraitMod = GetPlayerTraits()->GetDOFGreatPersonModifier();"
    w("CvPlayer.cpp","int CvPlayer::GetGreatPeopleRateModFromFriendships()",a,"int iTraitMod=ChmPoolCiv::FriendshipModifier(*this,GetPlayerTraits()->GetDOFGreatPersonModifier());")
    a="iRtnValue = GetDiplomacyAI()->GetNumDoF() * iTraitMod;"
    w("CvPlayer.cpp","int CvPlayer::GetGreatPeopleRateModFromFriendships()",a,"iRtnValue = ChmPoolCiv::FriendshipCount(*this,GetDiplomacyAI()->GetNumDoF()) * iTraitMod;")
    a="m_chmEngine.closeTurn(*this);"
    edit("CvGame.cpp",a,"ChmPoolCiv::Snapshot();\n\t"+a)
    w("CvCity.cpp","int CvCity::getYieldRateTimes100(","return iModifiedYield;","return iModifiedYield+ChmPoolCiv::FriendshipYield100(*this,eIndex);")
    w("CvCity.cpp","int CvCity::getProductionDifferenceTimes100(","return iModifiedProduction;","return iModifiedProduction+ChmPoolCiv::FriendshipYield100(*this,YIELD_PRODUCTION);")
    w("CvCity.cpp","int CvCity::getProductionDifference(","return iModifiedProduction;","return iModifiedProduction+ChmPoolCiv::FriendshipYield100(*this,YIELD_PRODUCTION)/100;")
    w("CvCity.cpp","int CvCity::GetFaithPerTurn()","return iFaith;","return iFaith+ChmPoolCiv::FriendshipYield100(*this,YIELD_FAITH)/100;")
