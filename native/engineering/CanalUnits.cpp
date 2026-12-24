#include "CvGameCoreDLLPCH.h"
#include "CHMEngineering.h"
#include "CvPlayerAI.h"
#include "CvUnit.h"
#include "CvPlot.h"
#include "CvCity.h"
#include "CvMap.h"
#include "CvGameCoreUtils.h"

namespace ChmEngineering
{
    static CvPlot* NearestBerth(const CvUnit& unit, const CvPlot& from)
    {
        // BNW's jumpToNearestValidPlot weights a nearby city and landmass.
        // For a lost port use hex distance alone, then plot index for ties.
        CvMap& map = GC.getMap();
        CvPlot* best = NULL;
        int closest = 0;
        for (int i = 0; i < map.numPlots(); ++i)
        {
            CvPlot* target = map.plotByIndexUnchecked(i);
            const int distance = plotDistance(from.getX(), from.getY(), target->getX(), target->getY());
            if (!distance || (best && distance >= closest)) continue;
            if (!target->isRevealed(unit.getTeam()) || target->isMountain() ||
                !target->isValidDomainForLocation(unit)) continue;
            const CvCity* city = target->getPlotCity();
            if (city && !city->isCoastal()) continue;

            // Check actual territory and occupants even under fog. Moving a
            // ship with setXY must never capture a civilian or displace a foe.
            const TeamTypes team = target->getTeam();
            if (!unit.canEnterTerritory(team, false, city != NULL, false) ||
                (!unit.isBarbarian() && team != NO_TEAM && unit.isEnemy(team, target)) ||
                target->plotCheck(PUF_isEnemy, unit.getOwner(), 0) ||
                target->getNumFriendlyUnitsOfType(&unit) >= GC.getPLOT_UNIT_LIMIT() ||
                !unit.canMoveInto(*target, CvUnit::MOVEFLAG_DESTINATION)) continue;

            best = target;
            closest = distance;
            if (closest == 1) break;
        }
        return best;
    }

    void RelocateCanalUnits(CvPlot& tile)
    {
        // BNW moves a carrier's cargo with it, changing the plot's unit list.
        std::vector<IDInfo> ships;
        for (int i = 0; i < tile.getNumUnits(); ++i)
        {
            CvUnit* unit = tile.getUnitByIndex(i);
            if (unit && unit->getDomainType() == DOMAIN_SEA && !unit->isTrade() && !unit->isCargo())
                ships.push_back(unit->GetIDInfo());
        }
        for (size_t i = 0; i < ships.size(); ++i)
        {
            CvUnit* unit = ::getUnit(ships[i]);
            if (!unit || unit->plot() != &tile || unit->isDelayedDeath() || unit->isInCombat()) continue;
            CvPlot* target = NearestBerth(*unit, tile);
            if (!target) continue;
            unit->setXY(target->getX(), target->getY());
            unit->ClearMissionQueue();
            unit->SetActivityType(ACTIVITY_AWAKE);
        }
    }
}
