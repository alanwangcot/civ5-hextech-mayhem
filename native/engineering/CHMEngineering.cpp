#include "CvGameCoreDLLPCH.h"
#include "CHMEngineering.h"
#include "CvGame.h"
#include "CvPlayerAI.h"
#include "CvUnit.h"
#include "CvPlot.h"
#include "CvGameCoreUtils.h"
#include "CvTechClasses.h"
#include "CvTradeClasses.h"
#include "CvImprovementClasses.h"

namespace ChmEngineering
{
    bool Implemented(int card)
    {
        return card == CaravanRoads || card == Spotters || card == Canals;
    }

    // A gap in the coast must have water on two separate sides. Counting
    // runs around the hex permits a shortcut across a peninsula, while two
    // neighboring water tiles on an ordinary shoreline don't qualify.
    static bool CanalSite(const CvPlot& plot, const CvPlayer& player)
    {
        if (plot.getOwner() != player.GetID() || !plot.isFlatlands() || plot.isCity()) return false;
        const ImprovementTypes current = plot.getImprovementType();
        const ImprovementTypes canal = (ImprovementTypes)GC.getInfoTypeForString("IMPROVEMENT_CHM_CANAL");
        if (current == canal || (current != NO_IMPROVEMENT && GC.getImprovementInfo(current)->IsPermanent()))
            return false;
        if (!plot.canHaveImprovement(canal, player.getTeam(), false)) return false;

        bool wet[NUM_DIRECTION_TYPES];
        for (int d = 0; d < NUM_DIRECTION_TYPES; ++d)
        {
            const CvPlot* side = plotDirection(plot.getX(), plot.getY(), (DirectionTypes)d);
            wet[d] = side && side->isWater() && !side->isImpassable();
        }
        int runs = 0;
        for (int d = 0; d < NUM_DIRECTION_TYPES; ++d)
            if (wet[d] && !wet[(d+1) % NUM_DIRECTION_TYPES]) ++runs;
        return runs >= 2;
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
        static const int canal = GC.getInfoTypeForString("IMPROVEMENT_CHM_CANAL");
        return plot.getImprovementType() == canal && !plot.IsImprovementPillaged();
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
