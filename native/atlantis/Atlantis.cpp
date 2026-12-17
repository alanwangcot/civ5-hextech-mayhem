#include "CvGameCoreDLLPCH.h"
#include "Atlantis.h"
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
}
