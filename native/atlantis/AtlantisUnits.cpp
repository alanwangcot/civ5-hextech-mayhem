#include "CvGameCoreDLLPCH.h"
#include "Atlantis.h"
#include "CvPlayerAI.h"
#include "CvPlot.h"
#include "CvUnit.h"

namespace ChmAtlantis
{
    void RefreshUnits(CvPlot& plot)
    {
        if(!plot.isWater() || plot.isCity()) return;
        std::vector<CvUnit*> units;
        for(int i=0;i<plot.getNumUnits();++i) units.push_back(plot.getUnitByIndex(i));
        for(size_t i=0;i<units.size();++i)
        {
            CvUnit& unit=*units[i];
            if(unit.getDomainType()!=DOMAIN_LAND || unit.IsHoveringUnit() || unit.canMoveAllTerrain() ||
               unit.isCargo() || unit.isDelayedDeath()) continue;
            const bool walks=plot.IsAllowsWalkWater(unit.getOwner());
            if(walks && unit.isEmbarked()) unit.disembark(&plot);
            else if(!walks && !unit.isEmbarked() && unit.IsHasEmbarkAbility()) unit.embark(&plot);
        }
    }

    // On pick and on loss of the card. Units that can neither walk nor embark move to the nearest valid tile.
    void Refresh(CvPlayer& player)
    {
        CvMap& map=GC.getMap();
        for(int i=0;i<map.numPlots();++i)
        {
            CvPlot* plot=map.plotByIndexUnchecked(i);
            if(plot->getOwner()!=player.GetID() || !plot->isWater()) continue;
            RefreshUnits(*plot);
            plot->verifyUnitValidPlot();
        }
    }
}
