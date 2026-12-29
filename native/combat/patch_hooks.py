"""Use BNW's combat panel, prediction banner and per-hit damage path."""
def apply(edit):
    pch = '#include "CvGameCoreDLLPCH.h"'
    game = "Lua/CvLuaGame.cpp"
    edit(game, pch, pch + '\n#include "../combat/CombatPreview.h"')
    register = "void CvLuaGame::RegisterMembers(lua_State* L)\n{"
    edit(game, register, register + """
    RegisterMethod(L, ChmCombat::Preview, "ChmCombatPreview");
    RegisterMethod(L, ChmCombat::PreviewDamage, "ChmPreviewDamage");""")
    edit.within("Lua/CvLuaCity.cpp", "int CvLuaCity::lGetStrengthValue(",
                "pkCity->getStrengthValue();", "pkCity->getStrengthValue(lua_toboolean(L, 2) != 0);")

    # Air strikes target a unit or a city. BNW's Lua binding requires both
    # by default, so the unused nil argument aborts the panel update.
    air = "int CvLuaUnit::lGetAirCombatDamage("
    edit.within("Lua/CvLuaUnit.cpp", air, "GetInstance(L, 2);", "GetInstance(L, 2, false);")
    edit.within("Lua/CvLuaUnit.cpp", air, "CvLuaCity::GetInstance(L, 3);",
                "CvLuaCity::GetInstance(L, 3, pkDefender == NULL);")

    edit("CvGame.cpp", pch, pch + '''
#include "combat/CombatPreview.h"
#include "poolsg/ChmPoolSG.h"
#include "poolp/CHMPoolP.h"
#include "units/CHMUnits.h"''')
    anchor = "int iMaxUnitHitPoints = GC.getMAX_HIT_POINTS();"
    edit.within("CvGame.cpp", "CombatPredictionTypes CvGame::GetCombatPrediction(", anchor,
                """iAttackingDamageInflicted = ChmPoolSG::FinalDamage(pAttackingUnit, pDefendingUnit, iAttackingDamageInflicted, false);
    iAttackingDamageInflicted = ChmCombat::Received(pDefendingUnit, NULL, pAttackingUnit->getOwner(),
        ChmUnits::IncomingDamage(pDefendingUnit, iAttackingDamageInflicted));
    iDefenderDamageInflicted = ChmPoolP::noRetaliation(*pAttackingUnit, *pDefendingUnit) ? 0 :
        ChmCombat::Received(pAttackingUnit, NULL, pDefendingUnit->getOwner(),
            ChmUnits::IncomingDamage(pAttackingUnit, iDefenderDamageInflicted));
    """ + anchor)
