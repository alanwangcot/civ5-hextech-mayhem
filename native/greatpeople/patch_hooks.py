"""Keep scientist, engineer and merchant specialist costs independent in BNW,
and let Great Merchants hold a trade mission anywhere."""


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

    # A trade mission may be held anywhere on the map. In another major civilization's
    # territory it also pays twice that civilization's Gold per turn, from 50 to 200,
    # at every game speed. Only a city-state at peace with the merchant gains Influence.
    unit = "CvUnit.cpp"
    edit.within(unit, "bool CvUnit::canTrade(", """\t// Things that block usage but not visibility
\tif(!bTestVisible)
\t{
\t\t// Not owned
\t\tif(pPlot->getOwner() == NO_PLAYER)
\t\t\treturn false;

\t\t// Owned by a non-minor civ
\t\tif(!GET_PLAYER(pPlot->getOwner()).isMinorCiv())
\t\t\treturn false;

\t\tif(GET_TEAM(pPlot->getTeam()).isAtWar(getTeam()))
\t\t{
\t\t\treturn false;
\t\t}
\t}
""", """\tif(!bTestVisible && pPlot == NULL)
\t\treturn false;
""")
    edit(unit, "int CvUnit::getTradeGold(const CvPlot* /*pPlot*/) const", "int CvUnit::getTradeGold(const CvPlot* pPlot) const")
    edit.within(unit, "int CvUnit::getTradeGold(", "\treturn std::max(0, iGold);", """\tconst PlayerTypes eChmHost = pPlot ? pPlot->getOwner() : NO_PLAYER;
\tif(eChmHost != NO_PLAYER && eChmHost < MAX_MAJOR_CIVS && GET_PLAYER(eChmHost).getTeam() != getTeam())
\t\tiGold += std::min(200, std::max(50, 2 * GET_PLAYER(eChmHost).GetTreasury()->CalculateBaseNetGoldTimes100() / 100));

\treturn std::max(0, iGold);""")
    edit.within(unit, "bool CvUnit::trade()", """\tCvAssertMsg(eMinor != NO_PLAYER, "Performing a trade mission and not in city state territory. This is bad. Please send Jon this with your last 5 autosaves and what changelist # you're playing.");
\tint iFriendship = getTradeInfluence(pPlot);
\tGET_PLAYER(eMinor).GetMinorCivAI()->ChangeFriendshipWithMajor(getOwner(), iFriendship);""",
        """\tconst bool bChmCityState = eMinor != NO_PLAYER && GET_PLAYER(eMinor).isMinorCiv() && !GET_TEAM(pPlot->getTeam()).isAtWar(getTeam());
\tconst int iFriendship = bChmCityState ? getTradeInfluence(pPlot) : 0;
\tif(bChmCityState)
\t\tGET_PLAYER(eMinor).GetMinorCivAI()->ChangeFriendshipWithMajor(getOwner(), iFriendship);""")
    message = 'DLLUI->AddUnitMessage(0, GetIDInfo(), getOwner(), true, GC.getEVENT_MESSAGE_TIME(), GetLocalizedText("TXT_KEY_MERCHANT_RESULT", iTradeGold, iFriendship));'
    edit.within(unit, "bool CvUnit::trade()", message, """if(bChmCityState)
\t\t\t""" + message + """
\t\telse
\t\t{
\t\t\tchar text[64] = {0};
\t\t\tsprintf_s(text, "[COLOR_YELLOW]+%d[ENDCOLOR][ICON_GOLD]", iTradeGold);
\t\t\tDLLUI->AddPopupText(pPlot->getX(), pPlot->getY(), text, 0.0f);
\t\t}""")
