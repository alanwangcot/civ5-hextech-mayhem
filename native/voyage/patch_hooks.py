"""Settlement, calendar and city output hooks for the voyage expansion."""


def apply(edit):
    inc = '#include "CvGameCoreDLLPCH.h"'
    for path in ("CvCity.cpp", "CvPlayer.cpp", "CvTraitClasses.cpp"):
        edit(path, inc, inc+'\n#include "voyage/CHMVoyage.h"')

    def after(path, anchor, call):
        edit(path, anchor, anchor+'\n\t'+call)

    after("CvPlayer.cpp", "ChmCities::OnFounded(*pCity);", "ChmVoyage::Founded(*pCity);")
    after("CvPlayer.cpp", "if(!bNewValue && bDoTurn) ChmPoolP::endTurn(*this);",
          "if(!bNewValue && bDoTurn) ChmVoyage::EndTurn(*this);")
    after("CvCity.cpp", "iMultiplier+=ChmPoolP::unitProduction(*this,eUnit);",
          "iMultiplier+=ChmVoyage::unitProduction(*this,eUnit);")
    after("CvCity.cpp", "iTempMod+=ChmPoolP::yieldModifier(*this,eIndex);",
          "iTempMod+=ChmVoyage::CityModifier(*this,eIndex);")
    # BNW computes culture and faith separately from the four ordinary yields.
    edit.within("CvCity.cpp", "int CvCity::getJONSCulturePerTurn() const",
                "iModifier += getCultureRateModifier();",
                "iModifier += getCultureRateModifier() + ChmVoyage::CityModifier(*this,YIELD_CULTURE);")
    after("CvCity.cpp", "iFaith += GetFaithPerTurnFromTraits();",
          "iFaith += ChmVoyage::CityYield(*this,YIELD_FAITH);")
    edit.within("CvCity.cpp", "int CvCity::GetFaithPerTurn() const",
                """int iModifier = 0;
\tif(IsPuppet())
\t{
\t\tiModifier = GC.getPUPPET_FAITH_MODIFIER();
\t\tiFaith *= (100 + iModifier);
\t\tiFaith /= 100;
\t}""", """int iModifier = ChmVoyage::CityModifier(*this,YIELD_FAITH);
\tif(IsPuppet()) iModifier += GC.getPUPPET_FAITH_MODIFIER();
\tiFaith = iFaith * (100 + iModifier) / 100;""")
    # Use the game's own calendar constants. Reading the Maya trait's current
    # state here would advance its previous-baktun counter during UI previews.
    anchor = "void CvPlayerTraits::ComputeMayaDate()"
    edit("CvTraitClasses.cpp", anchor, """int ChmVoyage::Baktun(int year)
{
    if(year < CALENDAR_START) return 0;
    const float days = (float(year) - CALENDAR_START) * DAYS_IN_YEAR;
    return int(days / DAYS_IN_BAKTUN);
}

""" + anchor)
