"""Check capacity and home port when dispatching trade units."""


def apply(edit):
    # BNW already allows Change Home City from an inland city and rechecks
    # the chosen port on execution. Leave that action available for stranded
    # ships, including ships that were idle when the last Canal closed.
    edit.within("CvUnit.cpp", "bool CvUnit::canMakeTradeRoute(", "return true;",
                "return (getDomainType() != DOMAIN_SEA || pCity->isCoastal()) && "
                "ChmEngineering::HasTradeCapacity(GET_PLAYER(getOwner()));")

    # The AI can decide to scrap an idle unit before testing any more routes.
    # While full, leave it waiting just like a human player's spare unit.
    inc = '#include "CvGameCoreDLLPCH.h"'
    edit("CvTradeClasses.cpp", inc, inc + '\n#include "engineering/CHMEngineering.h"')
    edit.within("CvTradeClasses.cpp", "bool CvTradeAI::ChooseTradeUnitTargetPlot(", "bDisband = false;",
                "bDisband = false;\n\tif (!ChmEngineering::HasTradeCapacity(*m_pPlayer)) return false;")

    # Keep the lake allowance at the destination only. These checks cover
    # both AI/path previews and the final path generated for a new route.
    edit("CvTradeClasses.cpp", "pOriginCity->isCoastal(0) && pDestCity->isCoastal(0)",
         "pOriginCity->isCoastal() && pDestCity->isCoastal(0)", 2)
