"""Player-scoped BNW unique permissions and normal building-class prerequisites."""

def apply(edit):
    for f in ("CvPlayer.cpp", "CvCity.cpp", "CvUnit.cpp"):
        line = '#include "CvGameCoreDLLPCH.h"'
        edit(f, line, line + '\n#include "specials/CHMSpecials.h"')

    # After G34's replacement from the expansion hooks.
    old = "eThisPlayersUnitType=(UnitTypes)ChmSilverGold::ReplaceUnit(*this,eThisPlayersUnitType);"
    edit("CvPlayer.cpp", old, old + "\n\teThisPlayersUnitType=(UnitTypes)ChmSpecials::ReplaceUnit(*this,eThisPlayersUnitType);")
    old = "eUpgradeUnitType = (UnitTypes) ChmSilverGold::ReplaceUnit(GET_PLAYER(getOwner()),kCiv.getCivilizationUnits(iI));"
    edit("CvUnit.cpp", old, old + "\n\t\teUpgradeUnitType = (UnitTypes) ChmSpecials::ReplaceUnit(GET_PLAYER(getOwner()),eUpgradeUnitType);")
    old = "if(getCivilizationInfo().getCivilizationBuildings(eBuildingClass) != eBuilding)"
    edit("CvPlayer.cpp", old, "if(getCivilizationInfo().getCivilizationBuildings(eBuildingClass) != eBuilding && "
         "!ChmSpecials::CanBorrowBuilding(*this,eBuilding))")
    old = "CivilizationTypes eCiv = pkEntry->GetRequiredCivilization();\n\t\t\tif(eCiv != getCivilizationType())"
    edit("CvPlayer.cpp", old, old.replace("eCiv != getCivilizationType()", "eCiv != getCivilizationType() && "
                                         "!ChmSpecials::CanBorrowImprovement(*this,eImprovement)"))
    old = "if(m_pCityBuildings->GetNumBuilding(eBuilding) >= GC.getCITY_MAX_NUM_BUILDINGS())"
    edit("CvCity.cpp", old, "if(!ChmSpecials::MayConstruct(*this,eBuilding,bContinue)) return false;\n\t" + old)
    old = "bool CvCity::CreateBuilding(BuildingTypes eBuildingType)\n{"
    edit("CvCity.cpp",old,old+"\n\teBuildingType=(BuildingTypes)ChmSpecials::CompletedBuildingType(*this,eBuildingType);\n\tChmCities::ClearAbsentPaperMaker(*this,eBuildingType);")
    # The native tech/building requirements remain. A borrowed Pyramid satisfies Shrine-class prerequisites.
    for old, new in (
        ("if(GetCityBuildings()->GetNumBuilding(ePrereqBuilding) == 0)",
         "if(GetCityBuildings()->GetNumBuilding(ePrereqBuilding) == 0 && !ChmSpecials::PyramidPrerequisite(*this,ePrereqBuilding))"),
        ("if(0 == m_pCityBuildings->GetNumBuilding(ePrereqBuilding) /*", "if(0 == m_pCityBuildings->GetNumBuilding(ePrereqBuilding) && "
         "!ChmSpecials::PyramidPrerequisite(*this,ePrereqBuilding) /*"),
    ):
        edit("CvCity.cpp", old, new)
    for test, condition in (("> 0", "||"), ("== 0", "&& !")):
        old = "pLoopCity && !pLoopCity->IsPuppet() && pLoopCity->GetCityBuildings()->GetNumBuilding(ePrereqBuilding) " + test
        new = "pLoopCity && !pLoopCity->IsPuppet() && (pLoopCity->GetCityBuildings()->GetNumBuilding(ePrereqBuilding) " + test
        edit("CvPlayer.cpp", old, new + " " + condition + " ChmSpecials::PyramidPrerequisite(*pLoopCity,ePrereqBuilding))")
