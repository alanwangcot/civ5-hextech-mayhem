"""Formation, settlement, calendar and city output hooks for the voyage expansion."""


def apply(edit):
    inc = '#include "CvGameCoreDLLPCH.h"'
    for path in ("CvCity.cpp", "CvPlayer.cpp", "CvTraitClasses.cpp", "CvCityCitizens.cpp", "CvUnit.cpp"):
        edit(path, inc, inc+'\n#include "voyage/CHMVoyage.h"')

    # Keep fractional base strength until BNW applies the sum of its modifiers.
    # Whole-point callers still use the original SDK signatures.
    for name, params, args, raw in (
        ("GetBaseCombatStrength", "bool bIgnoreEmbarked = false", "bIgnoreEmbarked", "m_iBaseCombat"),
        ("GetBaseRangedCombatStrength", "", "", "m_pUnitInfo->GetRangedCombat()"),
    ):
        header = f"int {name}({params}) const;"
        edit("CvUnit.h", header, header + f"\n\tint {name}Times100({params}) const;")
        signature = f"int CvUnit::{name}({params.removesuffix(' = false')}) const"
        edit("CvUnit.cpp", signature, signature + f"""
{{
    return ({name}Times100({args}) + 50) / 100;
}}

""" + signature.replace(name, name+"Times100"))
        edit.within("CvUnit.cpp", f"int CvUnit::{name}Times100(", f"return {raw};",
                    f"return ChmVoyage::BaseStrength100(*this, {raw});")
        edit("Lua/CvLuaUnit.cpp", f"const int iResult = pkUnit->{name}();\n\tlua_pushinteger(L, iResult);",
             f"lua_pushnumber(L, pkUnit->{name}Times100() / 100.0);")
    # Embarked defense comes from the era, with BNW's original whole-point base.
    edit.within("CvUnit.cpp", "int CvUnit::GetBaseCombatStrengthTimes100(",
                "return GetEmbarkedUnitDefense() / 100;", "return (GetEmbarkedUnitDefense() / 100) * 100;")
    edit("CvCity.cpp", "pGarrisonedUnit->GetBaseCombatStrength() * 100",
         "pGarrisonedUnit->GetBaseCombatStrengthTimes100()")

    for mode, arg in (("Attack", "bIsEmbarkedAttackingLand"), ("Defense", "")):
        method = f"int CvUnit::GetMax{mode}Strength("
        edit.within("CvUnit.cpp", method, f"if(GetBaseCombatStrength({arg}) == 0)",
                    f"const int base100 = GetBaseCombatStrengthTimes100({arg});\n\tif(base100 == 0)")
        edit.within("CvUnit.cpp", method, f"GetBaseCombatStrength({arg}) * (iModifier + 100)",
                    "ChmVoyage::ModifiedStrength(base100, iModifier)")
    # Support fire uses half the original melee strength, rounded down by BNW.
    edit("CvUnit.cpp", "isRangedSupportFire() ? GetBaseCombatStrength() / 2 : GetBaseRangedCombatStrength();",
         """isRangedSupportFire()
        ? (m_bEmbarked ? GetBaseCombatStrength() / 2 * 100 : ChmVoyage::BaseStrength100(*this, m_iBaseCombat / 2))
        : GetBaseRangedCombatStrengthTimes100();""")
    edit("CvUnit.cpp", "iCombat = (iStr * (iModifier + 100));",
         "iCombat = ChmVoyage::ModifiedStrength(iStr, iModifier);")

    read = "m_Promotions.Read(kStream);"
    edit.within("CvUnit.cpp", "void CvUnit::read(", read, read + """
    if (ChmVoyage::FormationBonus(*this))
        m_iExtraCombatPercent = ChmVoyage::PromotionCombatPercent(*this);""")

    # An augment birth uses the same accounting as a normal specialist birth.
    # Replace only its notification, after BNW has chosen the final spawn tile.
    args = "DoSpawnGreatPerson(UnitTypes eUnit, bool bIncrementCount, bool bCountAsProphet"
    edit("CvCityCitizens.h", args + ");", args + ", int chmCard = 0);")
    edit("CvCityCitizens.cpp", args + ")", args + ", int chmCard)")
    edit.within("CvCityCitizens.cpp", "void CvCityCitizens::DoSpawnGreatPerson(",
                "if(GET_PLAYER(GetOwner()).GetNotifications())", """if(chmCard)
    {
        ChmEffects::ReportUnit(*newUnit,chmCard);
        ChmEffects::ReportReward(kPlayer,chmCard,ChmEffects::RewardUnit,1,newUnit->getUnitType());
    }
    else if(GET_PLAYER(GetOwner()).GetNotifications())""")

    def after(path, anchor, call):
        edit(path, anchor, anchor+'\n\t'+call)

    after("CvPlayer.cpp", "ChmCities::OnFounded(*pCity);", "ChmVoyage::Founded(*pCity);")
    after("CvPlayer.cpp", "if(!bNewValue && bDoTurn) ChmPoolP::endTurn(*this);",
          "if(!bNewValue && bDoTurn) ChmVoyage::EndTurn(*this);")
    after("CvCity.cpp", "iMultiplier+=ChmPoolP::unitProduction(*this,eUnit);",
          "iMultiplier+=ChmVoyage::unitProduction(*this,eUnit);")
    after("CvCity.cpp", "iTempMod+=ChmPoolP::yieldModifier(*this,eIndex);",
          "iTempMod+=ChmVoyage::CityModifier(*this,eIndex);")
    # BNW computes culture and faith separately from the four ordinary yields.
    edit.within("CvCity.cpp", "int CvCity::getJONSCulturePerTurn() const",
                "iModifier += getCultureRateModifier();",
                "iModifier += getCultureRateModifier() + ChmVoyage::CityModifier(*this,YIELD_CULTURE);")
    edit("CvPlot.cpp", inc, inc+'\n#include "voyage/CHMVoyage.h"')
    floor = "iYield = std::max(iYield, kYield.getMinCity());"
    edit("CvPlot.cpp", floor, floor + "\n\t\tiYield += ChmVoyage::CenterYield(*pCity,eYield);", 2)
    edit.within("CvCity.cpp", "int CvCity::GetFaithPerTurn() const",
                """int iModifier = 0;
\tif(IsPuppet())
\t{
\t\tiModifier = GC.getPUPPET_FAITH_MODIFIER();
\t\tiFaith *= (100 + iModifier);
\t\tiFaith /= 100;
\t}""", """int iModifier = ChmVoyage::CityModifier(*this,YIELD_FAITH);
\tif(IsPuppet()) iModifier += GC.getPUPPET_FAITH_MODIFIER();
\tiFaith = iFaith * (100 + iModifier) / 100;""")
    # Use the game's own calendar constants. Reading the Maya trait's current
    # state here would advance its previous-baktun counter during UI previews.
    anchor = "void CvPlayerTraits::ComputeMayaDate()"
    edit("CvTraitClasses.cpp", anchor, """int ChmVoyage::Baktun(int year)
{
    if(year < CALENDAR_START) return 0;
    const float days = (float(year) - CALENDAR_START) * DAYS_IN_YEAR;
    return int(days / DAYS_IN_BAKTUN);
}

""" + anchor)
