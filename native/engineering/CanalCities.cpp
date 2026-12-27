#include "CvGameCoreDLLPCH.h"
#include "CHMEngineering.h"
#include "../prismatic/CHMPrismatic.h"
#include "CvGame.h"
#include "CvPlayerAI.h"
#include "CvPlot.h"
#include "CvCity.h"
#include "CvUnit.h"
#include "CvGameCoreUtils.h"
#include "CvAStar.h"
#include "CvBuildingClasses.h"
#include "CvCityConnections.h"
#include "CvTradeClasses.h"
#include "CvTreasury.h"

namespace ChmEngineering
{
    bool Suspended(const CvCity& city, const CvBuildingEntry& building)
    {
        return building.IsWater() && !city.isCoastal(building.GetMinAreaSize());
    }

    // Track actual changes in coastal access, not just adjacent improvements.
    // A repair next to a natural port or a second Canal must not add effects twice.
    int CanalPortsBefore(const CvPlot& tile, int nextType, bool pillaged)
    {
        static const int canal = GC.getInfoTypeForString("IMPROVEMENT_CHM_CANAL");
        if (IsCanal(tile) == (nextType == canal && !pillaged) || !GC.getGame().isFinalInitialized())
            return -1;

        int ports = 0;
        for (int d = 0; d < NUM_DIRECTION_TYPES; ++d)
        {
            const CvPlot* side = plotDirection(tile.getX(), tile.getY(), (DirectionTypes)d);
            const CvCity* city = side ? side->getPlotCity() : NULL;
            if (city && city->isCoastal()) ports |= 1 << d;
        }
        return ports;
    }

    // Use BNW's obsolescence path to reverse only ongoing effects. Preserve
    // ownership, construction dates, Great Works, maintenance and first-build grants.
    static bool PortEffects(CvCity& city, CvPlayer& owner, bool open)
    {
        CvCityBuildings* buildings = city.GetCityBuildings();
        bool changed = false;
        bool capacityLost = false;
        for (int i = 0; i < GC.getNumBuildingInfos(); ++i)
        {
            const BuildingTypes type = (BuildingTypes)i;
            const int count = buildings->GetNumBuilding(type);
            if (!count && !(open && owner.isBuildingFree(type))) continue;
            const CvBuildingEntry* info = GC.getBuildingInfo(type);
            if (!info || !info->IsWater() || GET_TEAM(city.getTeam()).isObsoleteBuilding(type)) continue;

            if (!count)
            {
                // A newly eligible Carthaginian city receives its free Harbor.
                if (city.isValidBuildingLocation(type)) buildings->SetNumFreeBuilding(type, 1);
                continue;
            }
            if (!open && !Suspended(city, *info)) continue;
            city.processBuilding(type, open ? count : -count, false, true);
            changed = true;
            if (open) continue;

            if (info->GetNumTradeRouteBonus() > 0) capacityLost = true;
            // BNW bestows Great Lighthouse on existing ships when the first
            // source appears, but dropping the last source only changes the count.
            const PromotionTypes promo = (PromotionTypes)info->GetFreePromotion();
            if (promo != NO_PROMOTION && !owner.IsFreePromotion(promo))
            {
                int it;
                for (CvUnit* unit = owner.firstUnit(&it); unit; unit = owner.nextUnit(&it))
                {
                    if (!unit->isHasPromotion(promo)) continue;
                    unit->setHasPromotion(promo, false);
                    if (unit->getMoves() > unit->maxMoves()) unit->setMoves(unit->maxMoves());
                }
            }
        }
        if (open) ChmPrismatic::GrantHarbor(owner, city);
        if (capacityLost) EnforceCanalCapacity(owner);
        return changed;
    }

    static void UpdatePort(CvCity& city, bool open)
    {
        if (!open)
        {
            city.CleanUpQueue();
            RelocateCanalUnits(*city.plot());
        }
        // Coastal policy yields are cached on the city-center plot.
        city.plot()->updateYield();
        city.invalidateYieldRankCache();
    }

    static void RefreshConnections(CvPlayer& player)
    {
        player.GetCityConnections()->Update();
        player.GetTreasury()->DoUpdateCityConnectionGold();
        player.DoUpdateHappiness();
    }

    // Each player recalculates only its own half of a connection. A foreign
    // Caravan can keep visiting a suspended Colossus, and other routes to a
    // destination may gain exclusivity when a competing route is interrupted.
    static void RefreshTradeValues()
    {
        const TradeConnectionList& routes = GC.getGame().GetGameTrade()->m_aTradeConnections;
        bool partners[MAX_CIV_PLAYERS] = {};
        for (size_t i = 0; i < routes.size(); ++i)
        {
            if (routes[i].m_eOriginOwner == NO_PLAYER) continue;
            partners[routes[i].m_eOriginOwner] = partners[routes[i].m_eDestOwner] = true;
        }
        for (int i = 0; i < MAX_CIV_PLAYERS; ++i)
            if (partners[i]) GET_PLAYER((PlayerTypes)i).GetTrade()->UpdateTradeConnectionValues();
    }

    void LandAhoyPorts(CvPlayer& player, ChmEffects::Owned* item)
    {
        // A new pick and an older save both start with the coastal bonus off.
        // When revoking, the card has already been removed.
        if (item && item->aux) return;
        std::vector<CvCity*> ports;
        int it;
        for (CvCity* city = player.firstCity(&it); city; city = player.nextCity(&it))
            if (!city->isCoastal() && CoastInReach(*city->plot())) ports.push_back(city);

        const bool open = item != NULL;
        if (open) item->aux = 1;
        else RecheckSeaTrade(&player); // Return broken routes before losing any Colossus slot.
        for (size_t i = 0; i < ports.size(); ++i)
        {
            PortEffects(*ports[i], player, open);
            UpdatePort(*ports[i], open);
        }
        if (!player.getCapitalCity()) return;
        if (!ports.empty())
        {
            GC.GetWaterRouteFinder().ForceReset();
            GC.getRouteFinder().ForceReset();
            RefreshConnections(player);
        }
        if (!ports.empty() || !open) RefreshTradeValues();
    }

    void CanalChanged(CvPlot& tile, int previousPorts)
    {
        const bool open = IsCanal(tile);
        if (!open)
        {
            // First return ships on broken routes. They may already free the
            // slot lost to a suspended Colossus.
            RecheckSeaTrade();
            RelocateCanalUnits(tile);
        }

        bool affected[MAX_CIV_PLAYERS] = {};
        for (int d = 0; d < NUM_DIRECTION_TYPES; ++d)
        {
            CvPlot* side = plotDirection(tile.getX(), tile.getY(), (DirectionTypes)d);
            CvCity* city = side ? side->getPlotCity() : NULL;
            if (!city || city->isCoastal() == ((previousPorts & (1 << d)) != 0)) continue;
            affected[city->getOwner()] = true;
            PortEffects(*city, GET_PLAYER(city->getOwner()), open);
            UpdatePort(*city, open);
        }

        // A through route between two remote Harbors can also change. BNW
        // reuses both the water search and the mixed road/Harbor search.
        GC.GetWaterRouteFinder().ForceReset();
        GC.getRouteFinder().ForceReset();
        static const BuildingClassTypes harbor = (BuildingClassTypes)GC.getInfoTypeForString("BUILDINGCLASS_HARBOR");
        for (int i = 0; i < MAX_CIV_PLAYERS; ++i)
        {
            CvPlayer& player = GET_PLAYER((PlayerTypes)i);
            if (!player.isAlive() || !player.getCapitalCity()) continue;
            if (affected[i] || player.getBuildingClassCount(harbor)) RefreshConnections(player);
        }
        RefreshTradeValues();
    }

    // Old saves may already have an inland port with its full effects cached.
    // Reconcile those cities once, after the map and trade routes have loaded.
    void RefreshLegacyPorts()
    {
        RecheckSeaTrade();
        for (int i = 0; i < MAX_CIV_PLAYERS; ++i)
        {
            CvPlayer& owner = GET_PLAYER((PlayerTypes)i);
            if (!owner.isAlive() || !owner.getCapitalCity()) continue;
            bool changed = false;
            int it;
            for (CvCity* city = owner.firstCity(&it); city; city = owner.nextCity(&it))
            {
                if (!city->isCoastal() && PortEffects(*city, owner, false))
                {
                    UpdatePort(*city, false);
                    changed = true;
                }
            }
            if (changed) RefreshConnections(owner);
        }
        RefreshTradeValues();
    }
}
