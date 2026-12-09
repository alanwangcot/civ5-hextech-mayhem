#pragma once

class CvPlayer;

namespace ChmNuclear
{
    void OnPicked(CvPlayer& player);
    bool ConnectsUranium(int player, int resource);
    bool EarlyManhattan(const CvPlayer& player, int project);
    bool EarlyBomb(const CvPlayer& player, int unit);
    bool SlotAvailable(const CvPlayer& player, int unit, bool continuing);
    void OnUnitBuilt(CvPlayer& player, int unit);
    bool IsAtomicBomb(int unit);
    int ProductionPrice(const CvPlayer& player, int unit, int base);
}
