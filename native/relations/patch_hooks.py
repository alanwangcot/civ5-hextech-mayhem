"""Use BNW's first-contact, surveillance, combat, city yield and founding paths."""


def apply(edit):
    include = '#include "CvGameCoreDLLPCH.h"'
    for name in ("CvMinorCivAI", "CvPlayer", "CvCity", "CvUnit", "CvTradeClasses", "CvEspionageClasses", "CvPlot"):
        edit(name + ".cpp", include, include + '\n#include "relations/CHMRelations.h"')

    def after(file, signature, anchor, line):
        edit.within(file, signature, anchor, anchor + "\n\t" + line)

    def before(file, signature, anchor, line):
        edit.within(file, signature, anchor, line + "\n\t" + anchor)

    before("CvMinorCivAI.cpp", "void CvMinorCivAI::DoFirstContactWithMajor(", "// Set intrusion flag",
           "ChmRelations::FirstContact(*GetPlayer(),eTeam);")

    # The defensive paths normally discard the attacking city's identity.
    # Carry it separately so BNW's city-attack modifiers stay off on defense.
    for signature in (
        "GetMaxDefenseStrength(const CvPlot* pInPlot, const CvUnit* pAttacker, bool bFromRangedAttack",
        "GetMaxRangedCombatStrength(const CvUnit* pOtherUnit, const CvCity* pCity, bool bAttacking, bool bForRangedAttack",
    ):
        header = signature + (" = false" if "Defense" in signature else "")
        edit("CvUnit.h", header + ") const;", header + ", const CvCity* combatCity = NULL) const;")
        edit("CvUnit.cpp", "int CvUnit::" + signature + ") const",
             "int CvUnit::" + signature + ", const CvCity* combatCity) const")
    for call, count in (
        ("pDefender->GetMaxRangedCombatStrength(NULL, /*pCity*/ NULL, false, false", 2),
        ("pDefender->GetMaxDefenseStrength(pDefender->plot(), NULL, /*bFromRangedAttack*/ true", 1),
        ("pAttacker->GetMaxRangedCombatStrength(NULL, /*pCity*/ NULL, true, false", 1),
    ):
        edit("CvCity.cpp", call + ")", call + ", this)", count)
    # Let BNW apply G147 at the same time and under the same conditions as Spirit of Adwa.
    trait = "GET_PLAYER(getOwner()).GetPlayerTraits()->GetCombatBonusVsLargerCiv()"
    edit.within("CvUnit.cpp", "int CvUnit::GetGenericMaxStrengthModifier(",
                trait + ";", trait + " + ChmRelations::AdwaStrength(getOwner());")

    after("CvUnit.cpp", "int CvUnit::GetMaxAttackStrength(",
          "int iModifier = GetGenericMaxStrengthModifier(pDefender, pToPlot, /*bIgnoreFlanking*/ false);",
          "iModifier+=ChmRelations::Combat(*this,pDefender,pToPlot ? pToPlot->getPlotCity() : NULL);")
    after("CvUnit.cpp", "int CvUnit::GetMaxDefenseStrength(",
          "int iModifier = GetGenericMaxStrengthModifier(pAttacker, pInPlot, /*bIgnoreUnitAdjacency*/ bFromRangedAttack);",
          "iModifier+=ChmRelations::Combat(*this,pAttacker,combatCity);")
    after("CvUnit.cpp", "int CvUnit::GetMaxRangedCombatStrength(", "iModifier = getExtraCombatPercent();",
          "iModifier+=ChmRelations::Combat(*this,pOtherUnit,pCity ? pCity : combatCity);")

    # Sight is reference-counted. Establishment, withdrawal, ownership changes
    # and terrain-triggered visibility rebuilds must all use the same radius.
    radius = "GC.getESPIONAGE_SURVEILLANCE_SIGHT_RANGE()"
    edit("CvEspionageClasses.cpp", radius,
         "ChmRelations::SpyRange(*m_pPlayer,m_aSpyList[uiSpyIndex].m_bIsDiplomat)", 2)
    edit.within("CvPlot.cpp", "void CvPlot::updateSight(", radius,
                "ChmRelations::SpyRange(GET_PLAYER(ePlayer),pCity)")
    edit("CvPlot.cpp", radius, "ChmRelations::SpyRange(GET_PLAYER(ePlayer),pOldCity)", 2)

    after("CvPlayer.cpp", "void CvPlayer::DoUpdateHappiness(", "m_iHappiness += GetHappinessFromTradeRoutes();",
          "m_iHappiness += ChmRelations::Happiness(*this);")
    after("CvCity.cpp", "int CvCity::getBaseYieldRateModifier(", "int iTempMod;",
          "iModifier+=ChmRelations::CityModifier(*this,eIndex);")
    after("CvCity.cpp", "int CvCity::getProductionModifier(UnitTypes",
          "iMultiplier += thisPlayer.getProductionModifier(eUnit, toolTipSink);",
          "iMultiplier+=ChmRelations::ProductionModifier(*this,eUnit);")
    before("CvPlayer.cpp", "int CvPlayer::GetTotalJONSCulturePerTurn()", "return iCulturePerTurn;",
           "iCulturePerTurn+=ChmRelations::EmpireBonus(*this,YIELD_CULTURE,iCulturePerTurn);")
    before("CvPlayer.cpp", "int CvPlayer::GetTotalFaithPerTurn()", "return iFaithPerTurn;",
           "iFaithPerTurn+=ChmRelations::EmpireBonus(*this,YIELD_FAITH,iFaithPerTurn);")
    after("CvTradeClasses.cpp", "int CvPlayerTrade::GetTradeConnectionValueTimes100 (",
          "iValue=ChmPoolP::trade(kTradeConnection,bAsOriginPlayer,eYield,iValue);",
          "iValue+=ChmRelations::DomesticTrade100(kTradeConnection,bAsOriginPlayer,eYield);")
    before("CvPlayer.cpp", "bool CvPlayer::canFound(", "CvPlot* pPlot;",
           "if(ChmRelations::Closed(*this)) return false;")
