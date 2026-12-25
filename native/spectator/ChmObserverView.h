#pragma once

// Observers have full vision at setup but are not alive teams. BNW skips
// their saved discovery arrays on later changes. Read the live plot only
// for the local display, never for diplomacy, AI, or another team's sight.
#include "CvPlot.h"
#include "CvGame.h"
#include "CvPlayerAI.h"

namespace ChmObserverView {
    inline bool Active()
    {
        const PlayerTypes id = GC.getGame().getActivePlayer();
        return id != NO_PLAYER && GET_PLAYER(id).isObserver();
    }

    inline bool LocalTeam(TeamTypes team)
    {
        return team != NO_TEAM && Active() && team == GC.getGame().getActiveTeam();
    }

    inline void RefreshRoute(CvPlot& plot)
    {
        if (Active()) plot.setLayoutDirty(true);
    }
}
