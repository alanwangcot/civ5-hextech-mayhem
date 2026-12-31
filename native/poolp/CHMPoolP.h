#pragma once
#include "../combat/CombatPreview.h"
#include "../effects/CHMEffects.h"
#include <utility>
#include <set>

class CvUnit;
class CvCombatInfo;
struct TradeConnection;
namespace ChmPoolP {
    enum Card { Formation=672, Ram, Passage, Skirmish, LastStand, Cannon, Forts, Manual, Fortify,
        Memorial, Wealth, Rising, HomeField, PostRoad, Numbers, Rent, Board, NightSchool, Finish,
        Patent, Franchise, Campus, Zoning, OuterRing, Collector, Spare, Arts, Shock, Living, NewGame,
        Packs, Standard, Citizen, Feast, Pride, BarracksTown, ArtTour, Immunity, Breadwinner, RedInk,
        Placement, History, Blueprint, Waste, Arms, Built, BackCatalogue, Fire, Loot, Imports,
        FieldTrip, Specialize, Freight, HomeRule, Command, Curriculum, Reverse, Treatise, Mileage,
        Honours, Heritage, Migration, Foundry, Builders, Songs, Seat, Cover, Sprawl, Tithe };
    struct World {
        std::map<int,int> workOrigins;
        std::map<std::pair<int,int>,int> wonderEras;
        std::set<std::pair<int,int> > trainedTypes; // City plot, exact military unit type.
        void Read(FDataStream&,int rules);
        void Write(FDataStream&,int rules) const;
    };
    bool Implemented(int card);
    void Pick(CvPlayer&,ChmEffects::Owned&);
    void Revoke(CvPlayer&,ChmEffects::Owned&);
    void AfterRevoke(CvPlayer&,int card);
    ChmEffects::Owned* held(int player,int card);
    bool has(int player,int card);
    int type(const char*);
    int speed(int);
    bool ordinary(int building);
    bool national(int building);
    bool worldWonder(int building);
    bool military(int unit);
    bool hasClass(const CvCity&,const char*);
    bool worked(const CvCity&,const CvPlot*);
    int key(const CvCity&);
    void science(CvPlayer&,int amount);
    void capital(CvPlayer&);
    void turn(CvPlayer&);
    void endTurn(CvPlayer&);
    void unitTurn(CvUnit&);
    int workRate(const CvUnit&,int build,int rate);
    void found(CvCity&);
    void razed(CvCity&);
    void growth(CvCity&);
    void policy(CvPlayer&);
    void trained(CvCity&,CvUnit&);
    void built(CvCity&,int building);
    void credits(CvCity&);
    void capture(CvPlayer&,CvCity&);
    void placeWork(CvCity&,int work);
    void builtWonder(CvCity&,int building);
    int PalaceHappiness(const CvCity& city);
    int PalaceYield(const CvCity& city, int yield);
    int wealthScience100(const CvCity&);
    int cityYield(const CvCity&,int yield);
    int plotYield(const CvPlot&,int owner,int improvement,int yield,bool ignoreFeature=false);
    int centerYield(const CvPlot&,int owner,int yield);
    int happy(CvPlayer&);
    int unitProduction(const CvCity&,int unit);
    int buildingProduction(const CvCity&,int building);
    int buildingCost(const CvCity&,int building,int cost);
    int yieldModifier(const CvCity&,int yield);
    int maintenance(const CvPlayer&,int base);
    int tourism(const CvCity&);
    bool freeWorker(const CvUnit&);
    bool oldBuilding(const CvCity&,int building);
    int trade(const TradeConnection&,bool origin,int yield,int base);
    void promote(CvUnit&);
    void upgrade(const CvUnit&,const CvUnit&);
    const int HonoursLimit=4;
    int honoursBonus(int player);
    int honouredType(int player,int slot);
    int combatBonus(const CvUnit&,const CvPlot*,bool defense, ChmCombat::Rows* rows=NULL, bool ranged=false);
    int cityDamage(const CvUnit&,const CvCity&,int base, ChmCombat::Rows* rows=NULL);
    bool doubleFlanking(const CvUnit&);
    int fortifiedDamage(const CvUnit*,int damage, ChmCombat::Rows* rows=NULL);
    bool noRetaliation(const CvUnit&,const CvUnit&);
    void beforeCombat(const CvCombatInfo&);
    void killed(CvUnit*,CvUnit*);
    void experience(CvUnit&,int gained);
    void pillage(CvUnit&);
    void sight(CvPlayer&);
    void checkSight(CvPlot&,int team);
    void moved(CvUnit&);
    void greatWriter(CvUnit& writer);
    void wroteWork(CvUnit& writer,int workClass);
    int imports(const CvPlayer&,int resource);
    int researchCost(int player,int cost,int oneCity,int allCities);
    int settlerCost(const CvPlayer&,int unit,int cost);
    void cityUnit(CvCity&,CvUnit&);
    bool goldForFaith(CvCity&,int unit,int building);
    int faithPrice(CvCity&,int unit,int building,int cost);
    bool passage(const CvUnit&,int team);
    void refreshNeighbors(const CvPlot&);
    void refreshGarrisons(const CvUnit&,const CvPlot* from,const CvPlot* to);
}
