"""Use the holder's borrowed unit or building at BNW class lookups."""


def apply(edit):
    for file in ("CvPlayer.cpp", "CvCity.cpp", "CvUnit.cpp", "CvBuildingClasses.cpp"):
        include = '#include "CvGameCoreDLLPCH.h"'
        edit(file, include, include + '\n#include "heritage/CHMHeritage.h"')

    # Keep the normal technology, obsolescence, location and resource checks.
    # The Nau has no effect on the player's existing Caravel-class option.
    line = "eThisPlayersUnitType=(UnitTypes)ChmSilverGold::ReplaceUnit(*this,eThisPlayersUnitType);"
    edit("CvPlayer.cpp", line, line + """
        eThisPlayersUnitType=(UnitTypes)ChmHeritage::ReplaceUnit(*this,eThisPlayersUnitType);
        if(ChmHeritage::AdditionalUnit(*this,eUnit)) eThisPlayersUnitType=eUnit;""")
    line = "eUpgradeUnitType = (UnitTypes) ChmSilverGold::ReplaceUnit(GET_PLAYER(getOwner()),kCiv.getCivilizationUnits(iI));"
    edit("CvUnit.cpp", line, line + """
                eUpgradeUnitType=(UnitTypes)ChmHeritage::ReplaceUnit(GET_PLAYER(getOwner()),eUpgradeUnitType);""")
    for file, owner, lookup, count in (
        ("CvCity.cpp", "GET_PLAYER(getOwner())", "thisCiv.getCivilizationUnits(iI)", 1),
        ("CvCity.cpp", "GET_PLAYER(getOwner())", "getCivilizationInfo().getCivilizationUnits(iI)", 1),
        ("CvPlayer.cpp", "*this", "getCivilizationInfo().getCivilizationUnits(eUpgradeUnitClass)", 2),
        # changeUnitClassMaking must reserve Horses for Companions but never for elephants.
        ("CvPlayer.cpp", "*this", "playerCivilizationInfo.getCivilizationUnits(eIndex)", 1),
    ):
        edit(file, lookup, f"ChmHeritage::ReplaceUnit({owner},{lookup})", count)
    edit.within("CvUnit.cpp", "int CvUnit::GetFlankAttackModifier() const",
                "return m_iFlankAttackModifier;", "return m_iFlankAttackModifier + ChmHeritage::Flanking(*this);")

    # City construction and local prerequisites already use SilverGoldCities.
    # Empire prerequisites, captures, religion, policy and class yields also
    # query the civilization's default building directly.
    for file, owner, lookup, count in (
        ("CvPlayer.cpp", "*this", "civilizationInfo.getCivilizationBuildings(iI)", 3),
        ("CvPlayer.cpp", "*this", "playerCivilizationInfo.getCivilizationBuildings(eBuildingClass)", 1),
        ("CvPlayer.cpp", "*this", " getCivilizationInfo().getCivilizationBuildings(eBuildingClass)", 3),
        ("CvPlayer.cpp", "*this", "getCivilizationInfo().getCivilizationBuildings(eBuildingClassThatGivesHappiness)", 1),
        ("CvCity.cpp", "GET_PLAYER(getOwner())", "thisCivInfo.getCivilizationBuildings(iI)", 2),
        ("CvCity.cpp", "GET_PLAYER(getOwner())", "playerCivilizationInfo.getCivilizationBuildings(eBuildingClass)", 2),
        ("CvCity.cpp", "kPlayer", "kPlayer.getCivilizationInfo().getCivilizationBuildings(eBuildingClass)", 2),
        ("CvBuildingClasses.cpp", "GET_PLAYER(m_pCity->getOwner())",
         "GC.getCivilizationInfo(m_pCity->getCivilizationType())->getCivilizationBuildings(eBuildingClass)", 1),
        ("CvBuildingClasses.cpp", "GET_PLAYER(m_pCity->getOwner())",
         "m_pCity->getCivilizationInfo().getCivilizationBuildings(eBuildingClass)", 1),
    ):
        edit(file, lookup, f"ChmHeritage::ReplaceBuilding({owner},{lookup})", count)

    # The Hanse route bonus loops over building *classes*, even after a real
    # Hanse has been constructed. Resolve the correct entry in that loop.
    lookup = "pkCivInfo->getCivilizationBuildings(eLoopBuildingClass)"
    edit.within("CvBuildingClasses.cpp", "int CvCityBuildings::GetCityStateTradeRouteProductionModifier() const",
                lookup, f"ChmHeritage::ReplaceBuilding(GET_PLAYER(m_pCity->getOwner()),{lookup})")
    line = "void CvCityBuildings::SetNumFreeBuilding(BuildingTypes eIndex, int iNewValue)\n{"
    edit("CvBuildingClasses.cpp", line, line + """
    if(iNewValue>0)
        eIndex=(BuildingTypes)ChmHeritage::ReplaceBuilding(GET_PLAYER(m_pCity->getOwner()),eIndex);""")
