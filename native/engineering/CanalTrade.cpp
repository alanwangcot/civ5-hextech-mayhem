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
    static bool Interrupted(const TradeConnection& route, const CvPlot& closed, const CvPlot& origin)
    {
        // The Cargo Ship may be on the far side of the map when the Canal closes.
        for (size_t n = 0; n < route.m_aPlotList.size(); ++n)
            if (route.m_aPlotList[n].m_iX == closed.getX() && route.m_aPlotList[n].m_iY == closed.getY())
                return true;

        // A route over a lake can miss the Canal that qualified its home port.
        for (int d = 0; d < NUM_DIRECTION_TYPES; ++d)
            if (plotDirection(closed.getX(), closed.getY(), (DirectionTypes)d) == &origin)
                return !origin.getPlotCity()->isCoastal();
        return false;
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

    void StopCanalTrade(CvPlot& closed)
    {
        CvGameTrade* trade = GC.getGame().GetGameTrade();
        for (size_t i = 0; i < trade->m_aTradeConnections.size(); ++i)
        {
            const TradeConnection& route = trade->m_aTradeConnections[i];
            if (route.m_eDomain != DOMAIN_SEA || route.m_eOriginOwner == NO_PLAYER) continue;
            CvPlot* origin = GC.getMap().plot(route.m_iOriginX, route.m_iOriginY);
            if (Interrupted(route, closed, *origin)) ReturnTradeUnit(*trade, (int)i);
        }
    }

    // Older saves keep each route's original plot list. BNW follows that list
    // without rechecking the terrain, even across a Canal that no longer exists.
    void RefreshLegacyTrade()
    {
        CvGameTrade* trade = GC.getGame().GetGameTrade();
        for (size_t i = 0; i < trade->m_aTradeConnections.size(); ++i)
        {
            const TradeConnection& route = trade->m_aTradeConnections[i];
            if (route.m_eDomain != DOMAIN_SEA || route.m_eOriginOwner == NO_PLAYER) continue;
            const CvPlot* home = GC.getMap().plot(route.m_iOriginX, route.m_iOriginY);
            bool broken = !home->getPlotCity()->isCoastal();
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
