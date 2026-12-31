#include "CvGameCoreDLLPCH.h"
#include "CombatPreview.h"
#include "CvUnit.h"
#include "CvCity.h"
#include "CvPlayerAI.h"
#include "CvPlot.h"
#include "CvPromotionClasses.h"
#include "Lua/CvLuaSupport.h"
#include "Lua/CvLuaCity.h"
#include "Lua/CvLuaUnit.h"
#include "../units/CHMUnits.h"
#include "../voyage/CHMVoyage.h"
#include "../poolp/CHMPoolP.h"
#include "../poolsg/ChmPoolSG.h"
#include "../pool/ChmConcept.h"
#include "../effects/CHMCities.h"
#include "../expansion/ChmSilverGold.h"
#include "../relations/CHMRelations.h"
#include "../heritage/CHMHeritage.h"
#include "../engineering/CHMEngineering.h"

namespace ChmCombat
{
    // The combat info object applies these last, separately for each hit.
    int Received(const CvUnit* unit, const CvCity* city, int source, int damage, Rows* rows)
    {
        if (damage <= 0) return damage;
        if (unit && ChmConcept::Shield(*unit)) {
            bonus(rows, 664, -100, "received");
            return 0;
        }
        if ((unit && ChmConcept::Duel(unit->getOwner(), source)) ||
            (city && ChmConcept::Duel(city->getOwner(), source)))
            return damage * (100 + bonus(rows, 477, -25, "received")) / 100;
        return damage;
    }

    // BNW adds these permanent promotions to getExtraCombatPercent(). Split
    // out the exact database values, including for units gifted to an ally.
    static void promotionStrength(Rows& rows, const CvUnit& unit, int card, const char* name)
    {
        const PromotionTypes promotion = (PromotionTypes)GC.getInfoTypeForString(name);
        if (unit.isHasPromotion(promotion))
            bonus(&rows, card, GC.getPromotionInfo(promotion)->GetCombatPercent());
    }

    static void strength(Rows& rows, const CvUnit& unit, const CvUnit* other,
                         const CvCity* city, bool attacking, bool ranged)
    {
        promotionStrength(rows, unit, 79, "PROMOTION_CHM_HUNTER");
        promotionStrength(rows, unit, 84, "PROMOTION_CHM_ARMY");
        bonus(&rows, ChmVoyage::Corps, ChmVoyage::FormationBonus(unit), "baseStrength");
        if (GET_PLAYER(unit.getOwner()).isGoldenAge())
            bonus(&rows, 72, ChmCities::GoldenAgeStrength(unit.getOwner()));
        if (!ranged && other && other->GetNumEnemyUnitsAdjacent(&unit) > 0) {
            if (ChmPoolP::doubleFlanking(unit)) bonus(&rows, ChmPoolP::Packs, 100, "flank");
            bonus(&rows, ChmHeritage::Elephant, ChmHeritage::Flanking(unit), "flank");
        }
        ChmRelations::PreviewAdwa(unit, other, attacking, ranged, rows);
        ChmRelations::Combat(unit, other, city, &rows);
        ChmPoolP::combatBonus(unit, unit.plot(), !attacking, &rows, ranged);
        if (attacking) {
            ChmPoolSG::Attack(unit, other, ranged, &rows);
            ChmSilverGold::Attack(city ? city->plot() : other->plot(), unit, &rows);
            bonus(&rows, 54, ChmUnits::GlassAttack(unit, ranged));
            bonus(&rows, 28, ChmUnits::ThirdAttack(unit, other));
            if (city) {
                bonus(&rows, 522, ChmPoolSG::CityAttack(unit));
                if (ranged && ChmEngineering::SiegeSupport(unit) == ChmEngineering::Drone)
                    bonus(&rows, ChmEngineering::Spotters, 10);
            }
        } else {
            ChmPoolSG::Defend(unit, other, &rows);
            ChmSilverGold::Defense(unit, unit.plot(), &rows);
        }
    }

    // Ask the combat rules for their active terms. The nominal bases here only
    // select modifiers. HP and strength displayed by the panel use the real rolls.
    static void collect(Rows& offense, Rows& defense, const CvUnit* attacker, CvUnit* defender,
                        const CvCity* fromCity, const CvCity* toCity, bool ranged)
    {
        if (attacker)
            strength(offense, *attacker, defender, toCity, true, ranged);
        else {
            ChmSilverGold::CityAttack(*fromCity, 100, &offense);
            ChmPoolSG::CityStrength(*fromCity, 100, true, &offense);
        }
        if (toCity) {
            ChmPoolSG::CityStrength(*toCity, 100, false, &defense);
            ChmPoolP::cityDamage(*attacker, *toCity, 0, &offense);
            Received(NULL, toCity, attacker->getOwner(), 100, &defense);
        } else {
            if (defender->IsCombatUnit() && !defender->isEmbarked())
                strength(defense, *defender, attacker, fromCity, false, ranged);
            const int source = attacker ? attacker->getOwner() : fromCity->getOwner();
            if (Received(defender, NULL, source, 100, &defense) > 0) {
                if (ranged) {
                    ChmSilverGold::RangedDamage(defender, 100, &defense);
                    if (attacker) ChmPoolP::fortifiedDamage(defender, 100, &defense);
                }
                ChmPoolSG::FinalDamage(attacker, defender, 100, ranged, &offense, &defense);
                bonus(&defense, 54, ChmUnits::GlassIncoming(*defender), "received");
            }
        }
        if (attacker && ranged && attacker->getDomainType() == DOMAIN_AIR) {
            // A visible fighter may intercept. Never add speculative damage
            // to the HP bar or consume the fighter's once-only bonus on hover.
            const CvPlot* target = toCity ? toCity->plot() : defender->plot();
            CvUnit* fighter = attacker->GetBestInterceptor(*target, defender, false, true);
            if (fighter && !fighter->isInvisible(attacker->getTeam(), false))
                ChmPoolSG::Intercept(*fighter, 100, false, &defense);
            Received(attacker, NULL, toCity ? toCity->getOwner() : defender->getOwner(), 100, &offense);
        } else if (!ranged && attacker) {
            if (defender && ChmPoolP::noRetaliation(*attacker, *defender))
                bonus(&offense, ChmPoolP::Arms, -100, "retaliation");
            else if (toCity || defender->IsCombatUnit()) {
                const int source = toCity ? toCity->getOwner() : defender->getOwner();
                if (Received(attacker, NULL, source, 100, &offense) > 0)
                    bonus(&offense, 54, ChmUnits::GlassIncoming(*attacker), "received");
            }
        }
    }

    static void append(lua_State* L, const Rows& rows, int side, int& index)
    {
        for (Rows::const_iterator i = rows.begin(); i != rows.end(); ++i) {
            lua_createtable(L, 0, 4);
            lua_pushinteger(L, side); lua_setfield(L, -2, "side");
            lua_pushinteger(L, i->card); lua_setfield(L, -2, "card");
            lua_pushstring(L, i->kind); lua_setfield(L, -2, "kind");
            lua_pushinteger(L, i->value); lua_setfield(L, -2, "value");
            lua_rawseti(L, -2, ++index);
        }
    }

    int Preview(lua_State* L)
    {
        CvUnit* a = lua_istable(L, 1) ? CvLuaUnit::GetInstance(L, 1, false) : NULL;
        CvUnit* d = lua_istable(L, 2) ? CvLuaUnit::GetInstance(L, 2, false) : NULL;
        CvCity* from = lua_istable(L, 3) ? CvLuaCity::GetInstance(L, 3, false) : NULL;
        CvCity* to = lua_istable(L, 4) ? CvLuaCity::GetInstance(L, 4, false) : NULL;
        const bool ranged = from || lua_toboolean(L, 5);
        lua_newtable(L);
        if ((a == NULL) == (from == NULL) || (d == NULL) == (to == NULL) || (from && to)) return 1;
        Rows offense, defense;
        collect(offense, defense, a, d, from, to, ranged);
        int index = 0;
        append(L, offense, 0, index);
        append(L, defense, 1, index);
        return 1;
    }

    int PreviewDamage(lua_State* L)
    {
        CvUnit* unit = lua_istable(L, 1) ? CvLuaUnit::GetInstance(L, 1, false) : NULL;
        CvCity* city = lua_istable(L, 2) ? CvLuaCity::GetInstance(L, 2, false) : NULL;
        lua_pushinteger(L, Received(unit, city, lua_tointeger(L, 3), lua_tointeger(L, 4)));
        return 1;
    }
}
