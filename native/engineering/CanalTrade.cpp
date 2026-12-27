#include "CvGameCoreDLLPCH.h"
#include "engineering/CHMEngineering.h"
#include "CvGame.h"
#include "CvPlayerAI.h"
#include "CvPlot.h"
#include "CvCity.h"
#include "CvGameCoreUtils.h"
#include "CvTradeClasses.h"

namespace ChmEngineering
{
    // BNW accepts lakes at the destination. Extra inland ports belong to the
    // route owner, even when the receiving city belongs to another player.
    bool TradePort(const CvCity& city, int trader, bool destination)
    {
        return city.isCoastal(destination ? 0 : -1) || (HasLandAhoy(trader) && NearWater(*city.plot()));
    }

    static bool ReturnTradeUnit(CvGameTrade& trade, int index)
    {
        // Follow BNW's route expiration path. EmptyTradeRoute clears the route
        // in place, removes its visual unit and updates both players.
        const TradeConnection& route = trade.m_aTradeConnections[index];
        CvPlayer& owner = GET_PLAYER(route.m_eOriginOwner);
        const UnitTypes type = CvPlayerTrade::GetTradeUnit(route.m_eDomain);
        const int x = route.m_iOriginX, y = route.m_iOriginY;
        if (!trade.EmptyTradeRoute(index)) return false;
        owner.initUnit(type, x, y, UNITAI_TRADE_UNIT);
        return true;
    }

    // BNW follows the saved path without revalidating it. A closed Canal may
    // cost a port its only access, but P154 never needs a Canal in transit.
    void RecheckSeaTrade(const CvPlayer* owner)
    {
        CvGameTrade* trade = GC.getGame().GetGameTrade();
        for (size_t i = 0; i < trade->m_aTradeConnections.size(); ++i)
        {
            const TradeConnection& route = trade->m_aTradeConnections[i];
            const PlayerTypes trader = route.m_eOriginOwner;
            if (route.m_eDomain != DOMAIN_SEA || trader == NO_PLAYER) continue;
            if (owner && owner->GetID() != trader && owner->GetID() != route.m_eDestOwner) continue;
            const CvCity* home = GC.getMap().plot(route.m_iOriginX, route.m_iOriginY)->getPlotCity();
            const CvCity* dest = GC.getMap().plot(route.m_iDestX, route.m_iDestY)->getPlotCity();
            if (!home || !dest) continue; // BNW clears connections when removing a city.
            bool broken = !TradePort(*home, trader) || !TradePort(*dest, trader, true);
            if (!broken && HasLandAhoy(trader)) continue;
            for (size_t n = 0; !broken && n < route.m_aPlotList.size(); ++n)
            {
                const CvPlot* tile = GC.getMap().plot(route.m_aPlotList[n].m_iX, route.m_aPlotList[n].m_iY);
                broken = !tile->isWater() && !tile->isCity() && !IsCanal(*tile);
            }
            if (broken) ReturnTradeUnit(*trade, (int)i);
        }
    }

    // BNW counts idle trade units against production limits. Only active
    // connections consume dispatch slots, including routes on land.
    static int OpenTradeSlots(const CvPlayer& player, int* newest = NULL)
    {
        const TradeConnectionList& routes = GC.getGame().GetGameTrade()->m_aTradeConnections;
        int slots = (int)player.GetTrade()->GetNumTradeRoutesPossible();
        if (newest) *newest = -1;
        for (size_t i = 0; i < routes.size(); ++i)
        {
            if (routes[i].m_eOriginOwner != player.GetID()) continue;
            --slots;
            // Indices are reused when a route ends. IDs follow creation order.
            if (newest && (*newest < 0 || routes[i].m_iID > routes[*newest].m_iID))
                *newest = (int)i;
        }
        return slots;
    }

    bool HasTradeCapacity(const CvPlayer& player)
    {
        return OpenTradeSlots(player) > 0;
    }

    void EnforceCanalCapacity(CvPlayer& player)
    {
        int newest;
        while (OpenTradeSlots(player, &newest) < 0)
            if (!ReturnTradeUnit(*GC.getGame().GetGameTrade(), newest)) break;
    }
}
