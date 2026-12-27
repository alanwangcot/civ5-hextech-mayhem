#include "CvGameCoreDLLPCH.h"
#include "CHMEngineering.h"
#include "../poolsg/ChmPoolSG.h"
#include "CvGame.h"
#include "CvMinorCivAI.h"
#include "CvPlayerAI.h"
#include "CvUnit.h"
#include "CvPlot.h"
#include "CvCity.h"
#include "CvGameCoreUtils.h"
#include "CvTechClasses.h"
#include "CvTradeClasses.h"
#include "CvImprovementClasses.h"

namespace ChmEngineering
{
    bool Implemented(int card)
    {
        return card == CaravanRoads || card == Spotters || card == Canals || card == LandShips;
    }

    static ImprovementTypes CanalType()
    {
        static const ImprovementTypes canal = (ImprovementTypes)GC.getInfoTypeForString("IMPROVEMENT_CHM_CANAL");
        return canal;
    }

    static bool CanalSite(const CvPlot& plot, const CvPlayer& player)
    {
        if (plot.getOwner() != player.GetID() || !plot.isFlatlands() || plot.isCity()) return false;
        const ImprovementTypes current = plot.getImprovementType();
        const ImprovementTypes canal = CanalType();
        if (current == canal || (current != NO_IMPROVEMENT && GC.getImprovementInfo(current)->IsPermanent()))
            return false;
        if (!plot.canHaveImprovement(canal, player.getTeam(), false)) return false;

        // Only natural water qualifies. A chain of Canals cannot extend the radius.
        for (int dx = -2; dx <= 2; ++dx)
            for (int dy = -2; dy <= 2; ++dy)
            {
                const CvPlot* nearby = plotXYWithRangeCheck(plot.getX(), plot.getY(), dx, dy, 2);
                if (nearby && nearby->isWater()) return true;
            }
        return false;
    }

    bool Eligible(const CvPlayer& player, int card)
    {
        if (card != Canals) return true;
        for (int i = 0; i < GC.getMap().numPlots(); ++i)
            if (CanalSite(*GC.getMap().plotByIndexUnchecked(i), player)) return true;
        return false;
    }

    bool AllowsBuild(const CvPlot& plot, int player, int build)
    {
        static const int canal = GC.getInfoTypeForString("BUILD_CHM_CANAL");
        return build != canal || (GC.getGame().GetChmEffects().Find(player, Canals) &&
            CanalSite(plot, GET_PLAYER((PlayerTypes)player)));
    }

    bool IsCanal(const CvPlot& plot)
    {
        return plot.getImprovementType() == CanalType() && !plot.IsImprovementPillaged();
    }

    static bool RevealedCity(const CvPlot& plot, TeamTypes viewer, bool debug)
    {
        const CvCity* city = plot.getPlotCity();
        return city && plot.isRevealed(viewer, debug) && city->isRevealed(viewer, debug);
    }

    // Adjacent water edges form a single stretch of shore, including NW to NE.
    // Pick the widest turn from existing branches, breaking ties near mid-shore.
    static int ShoreOutlets(int water, int branches)
    {
        const int n = NUM_DIRECTION_TYPES;
        if (water == (1 << n) - 1) return 1; // A one-hex island has no first shore edge.
        int outlets = 0;
        for (int start = 0; start < n; ++start)
        {
            if (!(water & (1 << start)) || (water & (1 << ((start + n - 1) % n)))) continue;
            int length = 1;
            while (water & (1 << ((start + length) % n))) ++length;

            int best = start, widest = 0, nearest = n;
            for (int i = 0; i < length; ++i)
            {
                const int d = (start + i) % n;
                int gap = 1;
                while (gap < n / 2 && !(branches & (1 << ((d + gap) % n))) &&
                       !(branches & (1 << ((d + n - gap) % n)))) ++gap;
                const int offset = abs(2 * i + 1 - length);
                if (gap > widest || (gap == widest && offset < nearest))
                {
                    best = d;
                    widest = gap;
                    nearest = offset;
                }
            }
            outlets |= 1 << best;
        }
        return outlets;
    }

    // Bits follow BNW's six directions, beginning with northeast. Only the
    // renderer sees these extra IDs. Index zero is the ordinary Canal.
    int CanalArt(const CvPlot& plot, int improvement, int route, int team, bool debug)
    {
        if (team == NO_TEAM) return improvement;
        const TeamTypes viewer = (TeamTypes)team;
        const bool city = improvement == NO_IMPROVEMENT && RevealedCity(plot, viewer, debug);
        if (!city && improvement != CanalType()) return improvement;
        int mask = 0, water = 0;
        for (int d = 0; d < NUM_DIRECTION_TYPES; ++d)
        {
            const CvPlot* side = plotDirection(plot.getX(), plot.getY(), (DirectionTypes)d);
            if (!side || !side->isRevealed(viewer, debug)) continue;
            const bool canal = side->getRevealedImprovementType(viewer, debug) == CanalType();
            if (city)
            {
                // A city receives only the Canals that actually reach it.
                // Match BNW's rule for showing pillage damage through fog.
                if (canal && !(side->isVisible(viewer, debug) && side->IsImprovementPillaged()))
                    mask |= 1 << d;
            }
            else if (canal || RevealedCity(*side, viewer, debug))
                mask |= 1 << d;
            else if (side->isWater())
                water |= 1 << d;
        }
        // The 63 nonempty city layouts follow the 576 ordinary Canal models.
        if (city)
        {
            const int firstQuay = GC.getNumImprovementInfos() + 64 * 3 * 3 - 1;
            return mask ? firstQuay + mask - 1 : improvement;
        }

        if (water) mask |= ShoreOutlets(water, mask);
        static const int desert = GC.getInfoTypeForString("TERRAIN_DESERT");
        static const int tundra = GC.getInfoTypeForString("TERRAIN_TUNDRA");
        static const int snow = GC.getInfoTypeForString("TERRAIN_SNOW");
        const int terrain = plot.getTerrainType();
        const int material = terrain == desert ? 1 : (terrain == tundra || terrain == snow) ? 2 : 0;
        const int span = route == NO_ROUTE || plot.IsRoutePillaged() ? 0 : route == ROUTE_RAILROAD ? 2 : 1;
        const int index = mask + 64 * span + 192 * material;
        return index ? GC.getNumImprovementInfos() + index - 1 : improvement;
    }

    void RefreshCanalNeighbours(const CvPlot& plot, int team)
    {
        if (team == NO_TEAM) return;
        const TeamTypes viewer = (TeamTypes)team;
        for (int d = 0; d < NUM_DIRECTION_TYPES; ++d)
        {
            CvPlot* side = plotDirection(plot.getX(), plot.getY(), (DirectionTypes)d);
            if (side && (side->getRevealedImprovementType(viewer) == CanalType() || RevealedCity(*side, viewer, false)))
                side->setLayoutDirty(true);
        }
    }

    // The saved base maintenance total predates the fee. Count owned tiles
    // directly so existing Canals also cost 5 GPT, independent of road rebates.
    int CanalMaintenance(const CvPlayer& player)
    {
        return 5 * player.getImprovementCount(CanalType());
    }

    bool CanalCrossing(const CvUnit& unit, const CvPlot& to)
    {
        return unit.getDomainType() == DOMAIN_LAND && IsCanal(to) &&
            (to.getRouteType() == NO_ROUTE || to.IsRoutePillaged());
    }

    bool HasLandAhoy(int player)
    {
        return GC.getGame().GetChmEffects().Find(player, LandShips) != NULL;
    }

    // Keep the unit naval. Changing its domain would also change promotions,
    // embarked movement, transport and submarine targeting.
    bool LandShip(const CvUnit& unit)
    {
        return unit.getDomainType() == DOMAIN_SEA && unit.IsCombatUnit() && !unit.isEmbarked() && HasLandAhoy(unit.getOwner());
    }

    // Ordinary passage permits both hostile territory and trespassing in a
    // city-state. A warship needs the landowner's permission to go ashore.
    static bool HasLandingRights(const CvUnit& unit, const CvPlot& land)
    {
        const PlayerTypes owner = land.getOwner();
        if (owner == NO_PLAYER) return false;
        if (owner == unit.getOwner()) return true;
        const TeamTypes team = land.getTeam();
        if (GET_TEAM(unit.getTeam()).isAtWar(team) || ChmPoolSG::DeclaringWar(unit.getTeam(), team)) return false;
        if (GET_PLAYER(owner).isMinorCiv())
            return GET_PLAYER(owner).GetMinorCivAI()->IsFriends(unit.getOwner()); // Includes allies.
        return GET_TEAM(team).IsAllowsOpenBordersToTeam(unit.getTeam());
    }

    static bool LakeOrCoast(const CvPlot& tile)
    {
        return tile.isWater() && (tile.isLake() || tile.getTerrainType() == GC.getSHALLOW_WATER_TERRAIN());
    }

    bool CoastInReach(const CvPlot& site)
    {
        for (int dx = -2; dx <= 2; ++dx)
            for (int dy = -2; dy <= 2; ++dy)
            {
                const CvPlot* tile = plotXYWithRangeCheck(site.getX(), site.getY(), dx, dy, 2);
                if (tile && LakeOrCoast(*tile)) return true;
            }
        return false;
    }

    bool LandAhoyPort(const CvPlot& site)
    {
        const CvCity* city = site.getPlotCity();
        if (!city) return false;
        const ChmEffects::Owned* item = GC.getGame().GetChmEffects().Find(city->getOwner(), LandShips);
        return item && item->aux && CoastInReach(site);
    }

    bool NearWater(const CvPlot& land)
    {
        // A river borders the destination itself. Lakes, Coast and Oases occupy adjacent hexes.
        if (land.isRiver()) return true;
        static const int oasis = GC.getInfoTypeForString("FEATURE_OASIS");
        for (int d = 0; d < NUM_DIRECTION_TYPES; ++d)
        {
            const CvPlot* side = plotDirection(land.getX(), land.getY(), (DirectionTypes)d);
            if (!side) continue;
            if (side->getFeatureType() == oasis || LakeOrCoast(*side)) return true;
        }
        return false;
    }

    bool CanSail(const CvUnit& unit, const CvPlot& land)
    {
        return !land.isWater() && LandShip(unit) && !land.isMountain() && !land.isImpassable() &&
            HasLandingRights(unit, land) && NearWater(land);
    }

    // A city or an intact Canal is a port. A ship there keeps BNW's naval
    // slot and movement, so only other land counts as ashore.
    static bool Ashore(const CvPlot& plot)
    {
        return !plot.isWater() && !plot.isCity() && !IsCanal(plot);
    }

    // Roads and railroads give no discount. Forest and Jungle add 1 Movement.
    int SailingCost(const CvUnit& unit, const CvPlot& to)
    {
        if (!Ashore(to) || !CanSail(unit, to)) return 0;
        static const int forest = GC.getInfoTypeForString("FEATURE_FOREST");
        static const int jungle = GC.getInfoTypeForString("FEATURE_JUNGLE");
        const int move = GC.getMOVE_DENOMINATOR();
        const int feature = to.getFeatureType();
        return (to.isHills() ? 2 * move : move * 3 / 2) + ((feature == forest || feature == jungle) ? move : 0);
    }

    // Entering a city costs the normal 1 Movement even from land.
    bool ChangesShore(const CvUnit& unit, const CvPlot& from, const CvPlot& to)
    {
        return !to.isCity() && LandShip(unit) && Ashore(from) != Ashore(to);
    }

    // BNW lets ships slow land units. A ship standing on land does not.
    bool IgnoresZOC(const CvUnit& mover, const CvUnit& enemy, const CvPlot& at)
    {
        return mover.getDomainType() == DOMAIN_LAND && enemy.getDomainType() == DOMAIN_SEA && Ashore(at);
    }

    // Ashore a ship takes the military slot.
    bool SharesLandSlot(const CvPlot& plot, const CvUnit& a, const CvUnit& b)
    {
        if (a.getDomainType() == b.getDomainType() || !Ashore(plot) ||
            a.getOwner() != b.getOwner() || !a.IsCombatUnit() || !b.IsCombatUnit() ||
            a.isEmbarked() || b.isEmbarked()) return false;
        return (a.getDomainType() == DOMAIN_LAND && LandShip(b)) ||
               (b.getDomainType() == DOMAIN_LAND && LandShip(a));
    }

    void RecheckLandShips(CvPlayer& player)
    {
        // Include inland cities where a ship can be stranded after revocation.
        // Let BNW relocate the ship just as it does when Open Borders ends.
        std::vector<int> displaced;
        int it;
        for (CvUnit* unit = player.firstUnit(&it); unit; unit = player.nextUnit(&it))
        {
            if (unit->getDomainType() != DOMAIN_SEA || !unit->IsCombatUnit() ||
                unit->isDelayedDeath() || unit->isCargo() || unit->canMoveAllTerrain()) continue;
            const CvPlot* tile = unit->plot();
            if (tile && !tile->isWater() && !IsCanal(*tile) && !(tile->isCity() && tile->isCoastalLand()) &&
                !CanSail(*unit, *tile))
                displaced.push_back(unit->GetID());
        }
        for (size_t i = 0; i < displaced.size(); ++i)
        {
            CvUnit* unit = player.getUnit(displaced[i]);
            if (unit && !unit->jumpToNearestValidPlot()) unit->kill(false);
        }
    }

    void AfterRevoke(CvPlayer& player, int card)
    {
        if (card != LandShips) return;
        LandAhoyPorts(player, NULL);
        RecheckLandShips(player);
    }

    void Turn(CvPlayer& player)
    {
        if (!GC.getGame().GetChmEffects().Find(player.GetID(), CaravanRoads)) return;
        const BuildTypes road = (BuildTypes)GC.getInfoTypeForString("BUILD_ROAD");
        const TradeConnectionList& routes = GC.getGame().GetGameTrade()->m_aTradeConnections;
        for (size_t i = 0; i < routes.size(); ++i)
        {
            const TradeConnection& route = routes[i];
            if (route.m_eOriginOwner != player.GetID() || route.m_eDomain != DOMAIN_LAND) continue;
            for (size_t n = 0; n < route.m_aPlotList.size(); ++n)
            {
                CvPlot* tile = GC.getMap().plot(route.m_aPlotList[n].m_iX, route.m_aPlotList[n].m_iY);
                if (!tile || tile->getOwner() != player.GetID() || tile->isCity() || tile->isWater() ||
                    tile->isMountain() || tile->isImpassable() || tile->getRouteType() != NO_ROUTE) continue;
                // canBuild includes G94's early Road access. Normal completion
                // clears any partial work and charges the usual maintenance.
                if (!player.canBuild(tile, road)) continue;
                tile->changeBuildProgress(road, tile->getBuildTime(road, player.GetID()), player.GetID());
                break;
            }
        }
    }

    static bool GrantSpotter(CvPlayer& player, ChmEffects::Owned& item)
    {
        if (item.aux) return false;
        const CvTeamTechs* techs = GET_TEAM(player.getTeam()).GetTeamTechs();
        const bool radar = techs->HasTech((TechTypes)GC.getInfoTypeForString("TECH_RADAR"));
        if (!radar && !techs->HasTech((TechTypes)GC.getInfoTypeForString("TECH_MILITARY_SCIENCE")))
            return false;
        item.aux = 1;
        ChmEffects::QueueReward(player, Spotters, radar ? "UNITCLASS_CHM_DRONE" : "UNITCLASS_CHM_OBSERVATION_BALLOON");
        return true;
    }

    void Pick(CvPlayer& player, ChmEffects::Owned& item)
    {
        if (item.card == Spotters) GrantSpotter(player, item);
        if (item.card == LandShips) LandAhoyPorts(player, &item);
    }

    void OnTech(int team, int tech)
    {
        if (tech != GC.getInfoTypeForString("TECH_MILITARY_SCIENCE") && tech != GC.getInfoTypeForString("TECH_RADAR"))
            return;
        for (int i = 0; i < MAX_MAJOR_CIVS; ++i)
        {
            CvPlayer& player = GET_PLAYER((PlayerTypes)i);
            if (!player.isAlive() || player.getTeam() != team) continue;
            ChmEffects::Owned* item = GC.getGame().GetChmEffects().Find(i, Spotters);
            if (item && GrantSpotter(player, *item)) ChmEffects::OnCapitalReady(player);
        }
    }

    static Support SpotterType(int unit)
    {
        static const int balloon = GC.getInfoTypeForString("UNIT_CHM_OBSERVATION_BALLOON");
        static const int drone = GC.getInfoTypeForString("UNIT_CHM_DRONE");
        return unit == balloon ? Balloon : unit == drone ? Drone : None;
    }

    bool IsSpotter(int unit) { return SpotterType(unit) != None; }

    Support SiegeSupport(const CvUnit& siege)
    {
        static const int combat = GC.getInfoTypeForString("UNITCOMBAT_SIEGE");
        if (siege.getUnitCombatType() != combat || !siege.plot() || siege.isEmbarked() ||
            !GC.getGame().GetChmEffects().Find(siege.getOwner(), Spotters)) return None;

        Support result = None;
        for (int d = -1; d < NUM_DIRECTION_TYPES; ++d)
        {
            const CvPlot* tile = d < 0 ? siege.plot() : plotDirection(siege.getX(), siege.getY(), (DirectionTypes)d);
            if (!tile) continue;
            for (int i = 0; i < tile->getNumUnits(); ++i)
            {
                const CvUnit* unit = tile->getUnitByIndex(i);
                if (!unit || unit->getOwner() != siege.getOwner() || unit->isDelayedDeath() ||
                    unit->isEmbarked() || unit->isCargo()) continue;
                const Support support = SpotterType(unit->getUnitType());
                if (support == Drone) return Drone;
                if (support == Balloon) result = Balloon;
            }
        }
        return result;
    }
}
