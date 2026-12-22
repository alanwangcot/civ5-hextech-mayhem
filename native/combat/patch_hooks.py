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
