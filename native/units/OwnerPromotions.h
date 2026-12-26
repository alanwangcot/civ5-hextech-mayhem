#pragma once

class CvUnit;
class CvPlayer;

namespace ChmUnits {
    void ApplyOwnerPromotions(CvUnit& unit,const CvUnit* previous=0);
    void OwnerCardChanged(CvPlayer& player,int card);
    void RestoreOwnerPromotions();
}
