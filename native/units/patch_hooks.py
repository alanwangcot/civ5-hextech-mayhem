def apply(edit):
    for file in ("CvUnit.cpp","CvUnitCombat.cpp","CvPlayer.cpp","CvCity.cpp"):
        anchor = '#include "CvGameCoreDLLPCH.h"'
        edit(file,anchor,anchor+'\n#include "units/CHMUnits.h"')
    # Only units trained or purchased by a city count toward P16. Free rewards use initUnit.
    edit.within("CvCity.cpp","int CvCity::CreateUnit(", "addProductionExperience(pUnit);",
                "addProductionExperience(pUnit);\n\tChmUnits::OnTrainedOrPurchased(*pUnit);")
    for sig in ("CvUnit* CvPlayer::initUnit(", "CvUnit* CvPlayer::initUnitWithNameOffset("):
        anchor="CvUnitEntry* pkUnitDef = GC.getUnitInfo(eUnit);"
        edit.within("CvPlayer.cpp",sig,anchor,
            'if(eUnit==GC.getInfoTypeForString("UNIT_GREAT_GENERAL") && GC.getGame().GetChmEffects().Find(GetID(),84)) eUnit=(UnitTypes)GC.getInfoTypeForString("UNIT_MONGOLIAN_KHAN");\n\t'+anchor)
        edit.within("CvPlayer.cpp",sig,"return pUnit;","if(pUnit) ChmUnits::ApplyOwnerPromotions(*pUnit);\n\treturn pUnit;")
    # A gift creates the recipient's unit, then BNW replaces its promotions from the donor.
    for file in ("CvPlayer.cpp","CvUnit.cpp"):
        edit(file,'#include "units/CHMUnits.h"','#include "units/CHMUnits.h"\n#include "units/OwnerPromotions.h"')
    anchor = "setGameTurnCreated(pUnit->getGameTurnCreated());"
    edit.within("CvUnit.cpp","void CvUnit::convert(",anchor,"ChmUnits::ApplyOwnerPromotions(*this,pUnit);\n\t"+anchor)
    anchor = "ChmEffects::OnTurnStart(*this);"
    edit("CvPlayer.cpp",anchor,"ChmUnits::OnTurn(*this);\n\t"+anchor)
    anchor = "GC.getEMBARKED_UNIT_MOVEMENT() + getExtraNavalMoves()"
    edit("CvUnit.cpp",anchor,"ChmUnits::ExtraMoves(*this) + "+anchor)
    anchor = "m_pUnitInfo->GetMoves() + getExtraMoves() + thisTeam.getExtraMoves(eDomain)"
    edit("CvUnit.cpp",anchor,"ChmUnits::ExtraMoves(*this) + "+anchor)
    anchor = "changeDamage(-(healRate(plot())));"
    edit("CvUnit.cpp",anchor,"changeDamage(-(healRate(plot()) / (hasMoved() && !isAlwaysHeal() && ChmPoolSG::CanHealMoved(*this) ? 2 : 1) + ChmUnits::ExtraHealing(*this)));")
    anchor = "void CvUnitCombat::ApplyPostCombatTraitEffects(CvUnit* pkWinner, CvUnit* pkLoser)\n{"
    edit("CvUnitCombat.cpp",anchor,anchor+"\n\tChmUnits::OnBattleKill(pkWinner,pkLoser);")
    # Both upgrades and gifts copy persistent promotions before retiring the source unit.
    edit.within("CvUnit.cpp","void CvUnit::convert(CvUnit* pUnit, bool bIsUpgrade)",
                "pUnit->kill(true);","ChmUnits::OnUpgrade(*pUnit,*this);\n\tpUnit->kill(true);")
    anchor = "void setMadeAttack(bool bNewValue);"
    edit("CvUnit.h",anchor,anchor+"\n    void CopyChmAttackCount(const CvUnit& other) { m_iAttacksMade=other.m_iAttacksMade; }")
    anchor="iCombat = GetBaseCombatStrength(bIsEmbarkedAttackingLand) * (iModifier + 100);"
    edit.within("CvUnit.cpp","int CvUnit::GetMaxAttackStrength(",anchor,
                "iModifier += ChmUnits::AttackBonus(*this,pDefender,false);\n\t"+anchor)
    edit.within("CvUnit.cpp","int CvUnit::GetMaxRangedCombatStrength(","iModifier = getExtraCombatPercent();",
                "iModifier = getExtraCombatPercent();\n\tif(bAttacking) iModifier += ChmUnits::AttackBonus(*this,pOtherUnit,true);")
    for file, signature in (("CvUnit.cpp","int CvUnit::GetRangeCombatDamage("),("CvUnit.cpp","int CvUnit::GetAirCombatDamage("),
                            ("CvCity.cpp","int CvCity::rangeCombatDamage(")):
        edit.within(file,signature,"return iAttackerDamage;","return ChmUnits::IncomingDamage(pDefender,iAttackerDamage);")
    # Apply the multiplier before settling lethal melee blows in either direction.
    signature="void CvUnitCombat::GenerateMeleeCombatInfo("
    anchor="int iAttackerTotalDamageInflicted = iAttackerDamageInflicted + pkDefender->getDamage();"
    edit.within("CvUnitCombat.cpp",signature,anchor,
                "iAttackerDamageInflicted=ChmUnits::IncomingDamage(pkDefender,iAttackerDamageInflicted);\n"
                "\t\tiDefenderDamageInflicted=ChmUnits::IncomingDamage(&kAttacker,iDefenderDamageInflicted);\n\t\t"+anchor)
    # The city retaliation branch uses the same melee function.
    anchor="int iAttackerTotalDamageInflicted = iAttackerDamageInflicted + pkCity->getDamage();"
    edit.within("CvUnitCombat.cpp",signature,anchor,
                "iDefenderDamageInflicted=ChmUnits::IncomingDamage(&kAttacker,iDefenderDamageInflicted);\n\t\t"+anchor)
    anchor="CvUnitCombat::ATTACK_OPTION /* eOption */)"
    sig="CvUnitCombat::ATTACK_RESULT CvUnitCombat::AttackRanged(CvUnit&"
    edit.within("CvUnitCombat.cpp",sig,anchor+"\n{",
                "CvUnitCombat::ATTACK_OPTION eOption)\n{\n\tChmUnits::SupportScope scope(eOption==ATTACK_OPTION_NO_DEFENSIVE_SUPPORT);")
    sig="void CvUnitCombat::ResolveCombat("
    anchor="CvUnit* pDefender = kInfo.getUnit(BATTLE_UNIT_DEFENDER);"
    edit.within("CvUnitCombat.cpp",sig,anchor,anchor+"""
    ChmUnits::CombatScope combatScope(kInfo.getDefenderCaptured() ? pDefender : NULL);
    const int chmAttackerID = pAttacker ? pAttacker->GetID() : -1;
    const bool chmMilitary = pDefender && !kInfo.getCity(BATTLE_UNIT_DEFENDER) &&
        (pDefender->getUnitInfo().GetCombat()>0 || pDefender->getUnitInfo().GetRangedCombat()>0);
""")
    anchor="// Clear popup blocking after combat resolves"
    edit.within("CvUnitCombat.cpp",sig,anchor,
                "ChmUnits::AfterAttack(eAttackingPlayer,chmAttackerID,chmMilitary,!kInfo.getAttackIsRanged() && "
                "!kInfo.getAttackIsNuclear() && !kInfo.getAttackIsAirSweep() && !kInfo.getAttackIsBombingMission());\n\t"+anchor)
    anchor="auto_ptr<ICvUnit1> pDllThisUnit = GC.WrapUnitPointer(this);"
    edit.within("CvUnit.cpp","void CvUnit::kill(bool bDelay",anchor,"ChmUnits::CombatDeath(*this);\n\t"+anchor)
    anchor = '#include "CvGameCoreDLLPCH.h"'
    edit("Lua/CvLuaUnit.cpp",anchor,anchor+'\n#include "../units/CHMUnits.h"')
    edit.within("Lua/CvLuaUnit.cpp","int CvLuaUnit::lGetCombatDamage(",
                "lua_pushinteger(L, iResult);",
                "CvUnit* victim=lua_gettop(L)>=8 ? GetInstance(L,8,false) : NULL;\n"
                "\tlua_pushinteger(L, ChmUnits::IncomingDamage(victim,iResult));")
