"""Mark the city contributions used by the read-only yield breakdown.

Run after the effect families so their settlement hooks remain the source of
truth. In particular, the terrain and plot yield paths run in both readings.
"""
import re


def apply(edit):
    city = "CvCity.cpp"
    trade = "CvTradeClasses.cpp"
    culture = "CvCultureClasses.cpp"
    lua = "Lua/CvLuaCity.cpp"
    lua_game = "Lua/CvLuaGame.cpp"
    include = '#include "CvGameCoreDLLPCH.h"'
    for name in (city, trade, culture, lua, lua_game):
        prefix = "../" if name.startswith("Lua/") else ""
        edit(name, include, include + f'\n#include "{prefix}cityui/ChmCityYields.h"')
    register = "void CvLuaGame::RegisterMembers(lua_State* L)\n{"
    edit(lua_game, register, register +
         '\n    RegisterMethod(L, ChmCityYields::LoadEuiTooltip, "ChmLoadEuiTooltip");'
         '\n    RegisterMethod(L, ChmCityYields::LoadTechHelp, "ChmLoadTechHelp");')

    edit(lua, '#include "CvLuaCity.h"', '#include "CvLuaCity.h"\n#include "../poolciv/ChmPoolCiv.h"'
         '\n#include "../poolsg/ChmPoolSG.h"\n#include "../poolp/CHMPoolP.h"\n#include "../prismatic/CHMPrismatic.h"')

    # Like a worked tile, the Palace is already itemized in both readings.
    # Counting it in the residual Hextech line as well would duplicate the grant.
    enabled = "ChmCityYields::Include()"

    def bonuses(source):
        functions = (
            "CityYield|cityYield|FriendshipYield100|WorldWonderProduction|"
            "DrillModifier|BuildingProductionModifier|SignalProduction|unitProduction|buildingProduction|"
            "BuildModifier|ProductionModifier|Factory|RiverProduction|SoloCapitalModifier|CityModifier|yieldModifier"
        )
        pattern = rf"\b(Chm\w+::(?:{functions})\(\*this(?:,[^()\n]*)?\))"
        return re.sub(pattern, rf"({enabled} ? \1 : 0)", source)

    edit.transform(city, bonuses)
    for condition in (
        "eIndex==YIELD_PRODUCTION && ChmConcept::WarProduction",
        "if(ChmConcept::WarProduction",
        "if(ChmConcept::Has(getOwner(),668)",
        "if(ChmPoolP::has(getOwner(),ChmPoolP::Board))",
        "if((eIndex==YIELD_GOLD || eIndex==YIELD_SCIENCE) && getProductionProcess()",
    ):
        if condition.startswith("if("):
            edit(city, condition, "if(" + enabled + " && " + condition[3:])
        else:
            edit(city, condition, enabled + " && " + condition)
    call = "ChmPoolSG::FoodDifference(*this,iDifference)"
    edit(city, call, enabled + " ? " + call + " : iDifference")

    # Maritime city-state food is physically carried by the city center's
    # yield in BNW. Only remove the extra aid, including BNW's rounding.
    minor = "CvMinorCivAI.cpp"
    edit(minor, include, include + '\n#include "cityui/ChmCityYields.h"')
    call = "ChmPrismatic::SiamBonus(ePlayer)"
    edit(minor, call, "(" + enabled + " ? " + call + " : 0)", 7)
    edit.within(city, "int CvCity::GetBaseYieldRateFromTerrain(",
                "return m_aiBaseYieldRateFromTerrain[eIndex];", f"""int terrain = m_aiBaseYieldRateFromTerrain[eIndex];
    if (!{enabled} && eIndex == YIELD_FOOD)
    {{
        const CvPlayer& owner = GET_PLAYER(getOwner());
        int cityFood100 = owner.GetCityYieldChange(eIndex);
        if (isCapital())
            cityFood100 += owner.GetCapitalYieldChange(eIndex);
        terrain -= cityFood100 / 100 - (cityFood100 - ChmPrismatic::SiamCityFood100(*this)) / 100;
    }}
    return terrain;""")

    def tourism(source):
        pattern = r"(Chm\w+::(?:Tourism|tourism)\(\*m_pCity\))"
        return re.sub(pattern, rf"({enabled} ? \1 : 0)", source)

    edit.transform(culture, tourism)
    edit(culture, "return ChmPrismatic::Has(m_pCity->getOwner(),ChmPrismatic::Theme)",
         "return " + enabled + " && ChmPrismatic::Has(m_pCity->getOwner(),ChmPrismatic::Theme)")

    # The ordinary route total comes from the engine's cached route yields.
    # Re-evaluate just the route's card effect for the breakdown.
    anchor = "iValue=ChmPoolP::trade(kTradeConnection,bAsOriginPlayer,eYield,iValue);"
    edit(trade, anchor, "if(!" + enabled + ") return iValue;\n\t" + anchor)
    for side, origin in (("Origin", "true"), ("Dest", "false")):
        anchor = f"iResult += pConnection->m_ai{side}Yields[eYield];"
        signature = "int CvPlayerTrade::GetTradeValuesAtCityTimes100 ("
        edit.within(trade, signature, anchor, anchor + f"""
                if (!{enabled})
                {{
                    const int withoutCards = GetTradeConnectionValueTimes100(*pConnection, eYield, {origin});
                    ChmCityYields::Exclude includeCards(false);
                    iResult -= GetTradeConnectionValueTimes100(*pConnection, eYield, {origin}) - withoutCards;
                }}""")

    # Keep scope lifetime entirely inside a native call. Lua only receives numbers.
    signature = "int CvLuaCity::lGetYieldModifierTooltip(lua_State* L)"
    edit.within(lua, signature, "CvString toolTip;",
                "ChmCityYields::Exclude withoutCards(lua_toboolean(L, 3) != 0);\n\tCvString toolTip;")
    edit(lua, "\tMethod(GetYieldModifierTooltip);",
         "\tMethod(GetYieldModifierTooltip);\n\tMethod(ChmGetYieldBreakdown);\n\tMethod(ChmGetPalaceBonuses);")
    header = "Lua/CvLuaCity.h"
    edit(header, "static int lGetYieldModifierTooltip(lua_State* L);",
         "static int lGetYieldModifierTooltip(lua_State* L);\n\tstatic int lChmGetYieldBreakdown(lua_State* L);\n\tstatic int lChmGetPalaceBonuses(lua_State* L);")
    edit(lua, signature, """namespace
{
    int CityOutput100(CvCity& city, int yield)
    {
        switch (yield)
        {
        case YIELD_FOOD: return city.foodDifferenceTimes100(false);
        case YIELD_PRODUCTION: return city.getCurrentProductionDifferenceTimes100(false, false);
        case YIELD_CULTURE: return 100 * city.getJONSCulturePerTurn();
        case YIELD_FAITH: return 100 * city.GetFaithPerTurn();
        case NUM_YIELD_TYPES: return city.GetCityCulture()->GetBaseTourism();
        default: return city.getYieldRateTimes100((YieldTypes)yield, false);
        }
    }
}

int CvLuaCity::lChmGetPalaceBonuses(lua_State* L)
{
    CvCity* city = GetInstance(L);
    if (city->getOwner() != GC.getGame().getActivePlayer() || !ChmEffects::HasPalace(*city))
        return 0;

    lua_createtable(L, NUM_YIELD_TYPES, 0);
    lua_createtable(L, NUM_YIELD_TYPES, 0);
    for (int y = 0; y < NUM_YIELD_TYPES; ++y)
    {
        lua_pushinteger(L, ChmEffects::PalaceYield(*city, y));
        lua_rawseti(L, -3, y);
        // P62 is paid after modifiers. Faith uses the whole-number BNW getter.
        int friends = ChmPoolCiv::FriendshipYield100(*city, y);
        lua_pushinteger(L, y == YIELD_FAITH ? friends / 100 * 100 : friends);
        lua_rawseti(L, -2, y);
    }
    lua_pushinteger(L, ChmPoolSG::Tourism(*city) + ChmPrismatic::PalaceTourism(*city));
    lua_pushinteger(L, ChmPoolP::PalaceHappiness(*city));
    int specialist = -1;
    lua_pushinteger(L, ChmPoolSG::PalaceGreatPersonPoints(*city, specialist));
    lua_pushinteger(L, specialist);
    return 6;
}

int CvLuaCity::lChmGetYieldBreakdown(lua_State* L)
{
    CvCity* city = GetInstance(L);
    const int yield = (int)luaL_checkinteger(L, 2);
    if (yield < 0 || yield > NUM_YIELD_TYPES || city->getOwner() != GC.getGame().getActivePlayer())
        return 0;

    const int total = CityOutput100(*city, yield);
    ChmCityYields::Exclude withoutCards;
    lua_pushinteger(L, total - CityOutput100(*city, yield));
    if (yield == YIELD_CULTURE)
    {
        lua_pushinteger(L, city->GetJONSCulturePerTurnFromBuildings());
        lua_pushinteger(L, city->GetBaseJONSCulturePerTurn());
        lua_pushinteger(L, city->GetJONSCulturePerTurnFromGreatWorks());
        return 4;
    }
    if (yield > YIELD_SCIENCE)
        return 1;
    lua_pushinteger(L, city->GetBaseYieldRateFromMisc((YieldTypes)yield));
    lua_pushinteger(L, city->getBaseYieldRate((YieldTypes)yield));
    if (yield != YIELD_FOOD && yield != YIELD_PRODUCTION)
        return 3;
    lua_pushinteger(L, city->getYieldRate(YIELD_FOOD, false));
    lua_pushinteger(L, city->getYieldRate(YIELD_FOOD, true));
    lua_pushinteger(L, city->foodConsumption(true));
    lua_pushinteger(L, city->GetBaseYieldRateFromTerrain(YIELD_FOOD));
    return 7;
}

""" + signature)
