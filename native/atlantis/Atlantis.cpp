#include "CvGameCoreDLLPCH.h"
#include "Atlantis.h"
#include "CvCity.h"
#include "CvGame.h"
#include "CvPlayerAI.h"
#include "CvPlot.h"

namespace ChmAtlantis
{
    static bool sea(const CvPlot& plot)
    {
        return plot.isWater() && !plot.isLake() &&
            (plot.getTerrainType()==GC.getSHALLOW_WATER_TERRAIN() || plot.getTerrainType()==GC.getDEEP_WATER_TERRAIN());
    }

    bool Has(const CvPlayer& player)
    {
        return GC.getGame().GetChmEffects().Find(player.GetID(),Card)!=NULL;
    }

    bool CanFound(const CvPlot& plot, const CvPlayer* player)
    {
        return player && Has(*player) && sea(plot) && !plot.isCity();
    }

    bool IsSettler(int unitClass)
    {
        return unitClass==GC.getInfoTypeForString("UNITCLASS_SETTLER");
    }

    bool IsWorkBoat(int unit)
    {
        static const int boat=GC.getInfoTypeForString("UNIT_CHM_ATLANTIS_WORKBOAT");
        return unit==boat;
    }

    bool IsPlatformBuild(int build)
    {
        static const int platform=GC.getInfoTypeForString("BUILD_CHM_ATLANTIS_PLATFORM");
        return build==platform;
    }

    bool CanBuildPlatform(const CvPlot& plot, const CvPlayer& player)
    {
        return Has(player) && sea(plot) && plot.getResourceType()==NO_RESOURCE &&
            plot.getImprovementType()==NO_IMPROVEMENT;
    }

    bool Walks(const CvPlot& plot, int player)
    {
        return player!=NO_PLAYER && plot.getOwner()==player && plot.isWater() && Has(GET_PLAYER((PlayerTypes)player));
    }

    int WaterYield(const CvPlot& plot, int owner, const CvCity* city, int yield)
    {
        if(owner==NO_PLAYER || !plot.isWater() || plot.isImpassable() ||
           !Has(GET_PLAYER((PlayerTypes)owner))) return 0;
        if(yield==YIELD_FOOD) return 1;
        if(yield!=YIELD_PRODUCTION) return 0;
        // A Lighthouse adds another +1 Production to Ocean tiles of its own city.
        static const BuildingTypes lighthouse=(BuildingTypes)GC.getInfoTypeForString("BUILDING_LIGHTHOUSE");
        const bool lit=plot.getTerrainType()==GC.getDEEP_WATER_TERRAIN() && !plot.isLake() && city &&
            city->getOwner()==owner && city->GetCityBuildings()->GetNumBuilding(lighthouse)>0;
        return lit ? 2 : 1;
    }
}
