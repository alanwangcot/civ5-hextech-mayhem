#pragma once
#include "CHMPoolP.h"
#include "CvCity.h"
#include "CvCityCitizens.h"
#include "CvPlayerAI.h"
#include "CvUnit.h"
#include "CvPlot.h"
#include "CvGameCoreUtils.h"
#include "CvBuildingClasses.h"
#include "CvInfos.h"
#include "CvTechClasses.h"
#include "CvTreasury.h"
#include <algorithm>
#include <set>

namespace ChmPoolP {
    using ChmEffects::Owned;
    int distance(const CvPlot&,const CvPlot&);
    bool inTopThree(const CvCity&);
    int spareLux(CvPlayer&);
    int barracksCount(const CvCity&);
    bool barracksGuard(const CvUnit&);
    bool nearbyGeneral(const CvCity&);
    int workers(const CvCity&);
    void unitGrants(CvPlayer&,Owned&);
}
