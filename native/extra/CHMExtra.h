#pragma once

class CvPlayer;
namespace ChmEffects { struct Owned; }
namespace ChmExtra {
    bool Implemented(int card);
    void Pick(CvPlayer& player, ChmEffects::Owned& state);
    bool CanUse(CvPlayer& player, const ChmEffects::Owned& state, int target, int option);
    bool Use(CvPlayer& player, ChmEffects::Owned& state, int target, int option);
}
