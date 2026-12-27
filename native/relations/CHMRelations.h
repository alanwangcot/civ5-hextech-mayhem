#pragma once
#include "../combat/CombatPreview.h"
#include "../effects/CHMEffects.h"

struct TradeConnection;
namespace ChmRelations
{
    bool Implemented(int card);
    bool Eligible(const CvPlayer& player,int card);
    void Pick(CvPlayer& player,ChmEffects::Owned& item);
    void Turn(CvPlayer& player);
    void AfterRevoke(CvPlayer& player,int card);

    void FirstContact(CvPlayer& minor,int team);
    int AdwaStrength(int owner);
    void PreviewAdwa(const CvUnit& unit,const CvUnit* opponent,bool attacking,bool ranged,ChmCombat::Rows& rows);
    int Combat(const CvUnit& unit,const CvUnit* opponent,const CvCity* city, ChmCombat::Rows* rows=NULL);
    int SpyRange(const CvPlayer& player,bool diplomat);
    int SpyRange(const CvPlayer& player,CvCity* city);
    int Happiness(const CvPlayer& player);
    int CityModifier(const CvCity& city,int yield);
    int ProductionModifier(const CvCity& city,int unit);
    int EmpireBonus(const CvPlayer& player,int yield,int base);
    int DomesticTrade100(const TradeConnection& route,bool origin,int yield);
    bool Closed(const CvPlayer& player);
}
