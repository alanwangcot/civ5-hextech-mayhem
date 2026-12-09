"""Keep scientist, engineer and merchant specialist costs independent in BNW."""


def apply(edit):
    header = "CvPlayer.h"
    player = "CvPlayer.cpp"
    edit(header, "int getGreatPeopleCreated() const;",
         "int GetChmBirthCount(UnitClassTypes unitClass) const;\n"
         "\tvoid IncrementChmBirthCount(UnitClassTypes unitClass);\n\tint getGreatPeopleCreated() const;")
    edit(header, "int m_iGreatWritersCreated;", "int m_aiChmBirths[3];\n\tint m_iGreatWritersCreated;")
    edit(player, "const int g_CurrentCvPlayerVersion = 16;", "const int g_CurrentCvPlayerVersion = 17;")
    edit(player, "m_iGreatPeopleCreated = 0;", "m_iGreatPeopleCreated = 0;\n"
         "\tfor (int i = 0; i < 3; ++i) m_aiChmBirths[i] = 0;")
    edit(player, "kStream << m_iGreatPeopleCreated;", "kStream << m_iGreatPeopleCreated;\n"
         "\tfor (int i = 0; i < 3; ++i) kStream << m_aiChmBirths[i];")
    # Earlier saves record only the combined total. Preserve the displayed
    # specialist cost for each class at load, then advance it independently.
    edit(player, "kStream >> m_iGreatPeopleCreated;", """kStream >> m_iGreatPeopleCreated;
    for (int i = 0; i < 3; ++i)
    {
        if (uiVersion >= 17) kStream >> m_aiChmBirths[i];
        else m_aiChmBirths[i] = m_iGreatPeopleCreated;
    }""")
    edit("CvCityCitizens.cpp", "iNumCreated = GET_PLAYER(GetCity()->getOwner()).getGreatPeopleCreated();",
         "iNumCreated = GET_PLAYER(GetCity()->getOwner()).GetChmBirthCount(eUnitClass);")
    edit("CvCityCitizens.cpp", "kPlayer.incrementGreatPeopleCreated();",
         "kPlayer.IncrementChmBirthCount(newUnit->getUnitClassType());")
    edit("CvCity.cpp", "owningPlayer.incrementGreatPeopleCreated();",
         "owningPlayer.IncrementChmBirthCount(pFreeUnit->getUnitClassType());")
    edit(player, "incrementGreatPeopleCreated();\n\t\t\t}", "IncrementChmBirthCount(pNewGreatPeople->getUnitClassType());\n\t\t\t}")
    edit(player, "incrementGreatPeopleCreated();\n\t\t\t\t\t\t\t\t\t\tpNewUnit",
         "IncrementChmBirthCount(pNewUnit->getUnitClassType());\n\t\t\t\t\t\t\t\t\t\tpNewUnit")
    anchor = "int CvPlayer::getGreatPeopleCreated() const"
    edit(player, anchor, """static int ChmBirthIndex(UnitClassTypes unitClass)
{
    if (unitClass == GC.getInfoTypeForString("UNITCLASS_SCIENTIST")) return 0;
    if (unitClass == GC.getInfoTypeForString("UNITCLASS_ENGINEER")) return 1;
    if (unitClass == GC.getInfoTypeForString("UNITCLASS_MERCHANT")) return 2;
    return -1;
}

int CvPlayer::GetChmBirthCount(UnitClassTypes unitClass) const
{
    const int index = ChmBirthIndex(unitClass);
    if (index >= 0) return m_aiChmBirths[index];
    if (unitClass == GC.getInfoTypeForString("UNITCLASS_PROPHET")) return GetReligions()->GetNumProphetsSpawned();
    return getGreatPeopleCreated();
}

void CvPlayer::IncrementChmBirthCount(UnitClassTypes unitClass)
{
    incrementGreatPeopleCreated();
    const int index = ChmBirthIndex(unitClass);
    if (index >= 0) ++m_aiChmBirths[index];
}

""" + anchor)
