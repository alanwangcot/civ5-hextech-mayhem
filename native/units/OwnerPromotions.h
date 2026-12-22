#pragma once

class CvUnit;
class CvPlayer;

namespace ChmUnits {
    void ApplyOwnerPromotions(CvUnit& unit);
    void OwnerCardChanged(CvPlayer& player,int card);
    void RestoreOwnerPromotions();
}
