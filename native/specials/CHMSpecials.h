#pragma once
#include "../effects/CHMEffects.h"

class CvUnit;
class CvPlot;

namespace ChmSpecials
{
    enum { BarbarianCamp = 322 };
    int DropCooldown(const ChmEffects::Owned& item);
    int CampCooldown(const ChmEffects::Owned& item);
    bool Implemented(int card);
    void Pick(CvPlayer& player, ChmEffects::Owned& item);
    bool CanUse(CvPlayer& player, const ChmEffects::Owned& item, int target, int option);
    bool Use(CvPlayer& player, ChmEffects::Owned& item, int target, int option);
    int Detail(int player, int card, int field);
    int ReplaceUnit(const CvPlayer& player, int unit);
    bool CanBorrowBuilding(const CvPlayer& player, int type);
    bool MayConstruct(const CvCity& city, int type,bool continuing=false);
    int CompletedBuildingType(const CvCity& city,int type);
    bool PyramidPrerequisite(const CvCity& city, int type);
    bool CanBorrowImprovement(const CvPlayer& player, int type);
    void OnTech(int team);
    void OnTurn(CvPlayer& player);
    void OnCapital(CvPlayer& player);
}
