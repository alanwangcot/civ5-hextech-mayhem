def apply(edit):
    anchor = '#include "CvGameCoreDLLPCH.h"'
    edit("CvPlot.cpp", anchor, anchor + '\n#include "terrain/CHMTerrain.h"')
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
