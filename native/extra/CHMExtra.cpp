#include "CvGameCoreDLLPCH.h"
#include "CHMExtra.h"
#include "CHMEconomy.h"
#include "../effects/CHMEffects.h"
#include "../units/CHMUnits.h"
#include "../nuclear/CHMNuclear.h"

namespace ChmExtra {
bool Implemented(int card) {
    return card==87 || ChmUnits::Implemented(card) || ChmEconomy::Implemented(card);
}
void Pick(CvPlayer& player, ChmEffects::Owned& state) {
    if (state.card==87) ChmNuclear::OnPicked(player);
    else if (ChmUnits::Implemented(state.card)) ChmUnits::Pick(player, state);
    else if (ChmEconomy::Implemented(state.card)) ChmEconomy::Pick(player,state);
}
bool CanUse(CvPlayer& player, const ChmEffects::Owned& state, int target, int option) {
    if (ChmUnits::Implemented(state.card)) return ChmUnits::CanUse(player,state,target,option);
    return ChmEconomy::CanUse(player,state,target,option);
}
bool Use(CvPlayer& player, ChmEffects::Owned& state, int target, int option) {
    if (ChmUnits::Implemented(state.card)) return ChmUnits::Use(player,state,target,option);
    return ChmEconomy::Use(player,state,target,option);
}
}
