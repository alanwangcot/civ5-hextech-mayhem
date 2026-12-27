"""Cargo Ship ports, trade capacity and water pathfinding for Canals and Land Ahoy."""


def apply(edit):
    # BNW already allows Change Home City from an inland city and rechecks
    # the chosen port on execution. Leave that action available for stranded
    # ships, including ships that were idle when the last Canal closed.
    edit.within("CvUnit.cpp", "bool CvUnit::canMakeTradeRoute(", "return true;",
                "return (getDomainType() != DOMAIN_SEA || ChmEngineering::TradePort(*pCity, getOwner())) && "
                "ChmEngineering::HasTradeCapacity(GET_PLAYER(getOwner()));")

    # The AI can decide to scrap an idle unit before testing any more routes.
    # While full, leave it waiting just like a human player's spare unit.
    inc = '#include "CvGameCoreDLLPCH.h"'
    edit("CvTradeClasses.cpp", inc, inc + '\n#include "engineering/CHMEngineering.h"')
    edit.within("CvTradeClasses.cpp", "bool CvTradeAI::ChooseTradeUnitTargetPlot(", "bDisband = false;",
                "bDisband = false;\n\tif (!ChmEngineering::HasTradeCapacity(*m_pPlayer)) return false;")

    # P154 qualifies only Cargo Ships. Other naval units and coastal buildings
    # still need a regular port. Use the sender's card for both endpoints.
    edit.within("CvPlot.cpp", "bool CvPlot::canTrain(", "!isCoastalLand(thisUnitEntry.GetMinAreaSize())",
                "!isCoastalLand(thisUnitEntry.GetMinAreaSize()) && "
                "!(thisUnitEntry.IsTrade() && ChmEngineering::TradePort(*getPlotCity(), getOwner()))")
    edit.within("CvUnit.cpp", "bool CvUnit::canChangeTradeUnitHomeCityAt(", "!pToCity->isCoastal()",
                "!ChmEngineering::TradePort(*pToCity, getOwner())")
    edit("CvTradeClasses.cpp", "pOriginCity->isCoastal(0) && pDestCity->isCoastal(0)",
         "ChmEngineering::TradePort(*pOriginCity, eOriginPlayer) && "
         "ChmEngineering::TradePort(*pDestCity, eOriginPlayer, true)", 2)

    # Cache the origin player's effect once per path search, alongside the
    # ocean technology check. Keep enemy avoidance and real water restrictions.
    edit.within("CvAStar.cpp", "struct TradePathCacheData", "bool m_bCanEmbarkAllWaterPassage;",
                "bool m_bCanEmbarkAllWaterPassage;\n\tbool m_bLandAhoy;")
    a = "pCacheData->m_pTeam = &GET_TEAM(eTeam);"
    edit.within("CvAStar.cpp", "void TradePathInitialize(", a, a +
                "\n\tpCacheData->m_bLandAhoy = ChmEngineering::HasLandAhoy(ePlayer);")
    a = "if (!pToPlot->isWater())"
    edit.within("CvAStar.cpp", "int TradeRouteWaterPathCost(", a,
                "if (pCacheData->m_bLandAhoy && !pToPlot->isWater()) return iCost;\n\t\t" + a)
    edit.within("CvAStar.cpp", "int TradeRouteWaterValid(",
                "if (!pNewPlot->isWater())\n\t\t{\n\t\t\treturn FALSE;",
                "if (!pNewPlot->isWater())\n\t\t{\n\t\t\treturn pCacheData->m_bLandAhoy;")
    edit.within("CvAStar.cpp", "int TradeRouteWaterValid(", "!pParentPlot->isCity()",
                "!pParentPlot->isCity() && !(pCacheData->m_bLandAhoy && !pParentPlot->isWater())")

    # Route Cargo Ships as through a coastal city, including the exit into a
    # different water area. No change to land trade or the map's area IDs.
    for func, var in (("TradeRouteWaterPathCost", "pToPlot"),
                      ("TradeRouteWaterValid", "pNewPlot"),
                      ("TradeRouteWaterValid", "pParentPlot")):
        edit.within("CvAStar.cpp", f"int {func}(", f"!{var}->isCity()",
                    f"!{var}->isCity() && !ChmEngineering::IsCanal(*{var})")
