#include "CvGameCoreDLLPCH.h"
#include "CHMEffects.h"
#include "CvGame.h"
#include "CvPlayerAI.h"
#include "CvUnit.h"
#include "Lua/CvLuaArgsHandle.h"
#include "Lua/CvLuaSupport.h"

// Notices to the unit owner's panel script. They live apart from the effect code, which the
// effect and network tests compile against their own stand-ins for the game and Lua.
namespace ChmEffects
{
    void ReportUnit(const CvUnit& unit, int card)
    {
        if (unit.getOwner() != GC.getGame().getActivePlayer()) return;
        ICvEngineScriptSystem1* scripts = gDLL->GetScriptSystem();
        if (!scripts) return;
        CvLuaArgsHandle args;
        args->Push(unit.getOwner());
        args->Push(card);
        args->Push(unit.GetID());
        bool handled = false;
        LuaSupport::CallHook(scripts, "ChmUnitAffected", args.get(), handled);
    }

    void ReportChosenUnit(CvPlayer& player, int card, int target, int option)
    {
        // Units an action converts or copies are reported where the new unit appears.
        const bool unitTarget = card==4 || card==10 || card==15 || card==28 || card==75 || card==482 || (card==664 && option==0);
        const CvUnit* unit = unitTarget ? player.getUnit(target) : NULL;
        if (unit && !unit->isDelayedDeath()) ReportUnit(*unit, card);
    }
}
