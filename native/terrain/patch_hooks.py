def apply(edit):
    anchor = '#include "CvGameCoreDLLPCH.h"'
    for file in ("CvPlot.cpp", "CvCity.cpp", "CvCityStrategyAI.cpp", "CvTradeClasses.cpp"):
        edit(file, anchor, anchor + '\n#include "terrain/CHMTerrain.h"')

    # G157 waives only the Observatory's adjacent mountain check. The separate
    # nearby-mountain rule for Machu Picchu and Neuschwanstein still applies.
    location = "bool CvCity::isValidBuildingLocation("
    edit.within("CvCity.cpp", location, "if(pkBuildingInfo->IsMountain())",
                "if(pkBuildingInfo->IsMountain() && !ChmTerrain::IgnoreObservatoryMountain(*this,eBuilding))")

    # G158 supplies a city site, leaving the actual rivers and freshwater
    # on plots intact for tile yields, improvements, movement and combat.
    edit.within("CvCity.cpp", location, "if(!(plot()->isRiver()))", "if(!ChmTerrain::RiverCity(*this))")
    edit.within("CvCity.cpp", location, "if(!plot()->isFreshWater())",
                "if(!plot()->isFreshWater() && !ChmTerrain::RiverCity(*this))")
    edit.within("CvCity.cpp", "int CvCity::GetLocalHappiness(", "if(plot()->isRiver())",
                "if(ChmTerrain::RiverCity(*this))")
    edit.within("CvCityStrategyAI.cpp", "bool CityStrategyAIHelpers::IsTestCityStrategy_RiverCity(",
                "if(pCity->plot()->isRiver())", "if(ChmTerrain::RiverCity(*pCity))")
    for side in ("Origin", "Dest"):
        city = "p" + side + "City"
        edit.within("CvTradeClasses.cpp", "int CvPlayerTrade::GetTradeConnectionRiverValueModifierTimes100(",
                    f"CvPlot* {city}Plot = {city}->plot();\n\t\t\t\tif ({city}Plot->isRiver())",
                    f"if (ChmTerrain::RiverCity(*{city}))")
    anchor = 'iYield = calculateNatureYield(eYield, ((ePlayer != NO_PLAYER) ? GET_PLAYER(ePlayer).getTeam() : NO_TEAM));'
    edit("CvPlot.cpp", anchor, anchor +
         '\n\tiYield += ChmTerrain::PlotYield(*this,bDisplay ? getRevealedOwner(GC.getGame().getActiveTeam()) : getOwner(),'
         'getFeatureType(),IsImprovementPillaged() ? NO_IMPROVEMENT : eImprovement,IsRoutePillaged() ? NO_ROUTE : eRoute,eYield);')
    # eImprovement/eRoute at this point describe the projected tile. Firaxis later
    # reuses eImprovement for the current route's ordinary modifier.
    anchor2 = 'if(eRoute != NO_ROUTE)\n\t{\n\t\teImprovement = getImprovementType();'
    edit("CvPlot.cpp", anchor2,
         'iYield += ChmTerrain::PlotYield(*this,getOwner(),bIgnoreFeature ? NO_FEATURE : getFeatureType(),'
         'eImprovement,GC.getBuildInfo(eBuild)->IsRemoveRoute() ? NO_ROUTE : eRoute,eYield);\n\t' + anchor2)
    # Apply the city-center bonus after BNW's minimum yield in both paths.
    floor = "iYield = std::max(iYield, kYield.getMinCity());"
    edit("CvPlot.cpp", floor, floor + "\n\t\tiYield += ChmTerrain::CityCenterYield(*this,getOwner(),eYield);", 2)
    changed = "updateYield();\n\n\t\t// Update the amount of a Resource used up by this Improvement"
    edit("CvPlot.cpp", changed, "if(eOldImprovement==GC.getInfoTypeForString(\"IMPROVEMENT_FARM\") || "
         "eNewValue==GC.getInfoTypeForString(\"IMPROVEMENT_FARM\")) ChmTerrain::RefreshAdjacentFarms(*this);\n\t\t"+changed)
    pillage = "updateYield();"
    edit.within("CvPlot.cpp", "void CvPlot::SetImprovementPillaged(", pillage, pillage+"\n\t\tif(getImprovementType()==GC.getInfoTypeForString(\"IMPROVEMENT_FARM\")) "
         "ChmTerrain::RefreshAdjacentFarms(*this);")
