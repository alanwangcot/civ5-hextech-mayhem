#include "../../native/voyage/CHMVoyage.h"
#include <algorithm>
#include <cassert>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <set>
#include <string>

typedef int UnitTypes, UnitClassTypes, SpecialistTypes, PromotionTypes;
enum { NO_UNIT=-1, NO_UNITCLASS=-1, NO_PLAYER=-1, GAMEOPTION_NO_RELIGION=1, DOMAIN_LAND=2 };
enum { Scientist, Merchant, VenetianMerchant, Prophet, Warrior };
struct CvUnitEntry {
    int type;
    int GetUnitClassType() const {return type==VenetianMerchant ? Merchant : type;}
    int GetSpecialUnitType() const {return type==Warrior ? -1 : 40;}
    bool IsFoundReligion() const {return type==Prophet;}
};
struct Specialist {int cls;int getGreatPeopleUnitClass() const {return cls;}};
struct Game {
    bool secular=false;
    bool isOption(int) const {return secular;}
} game;
struct Promotion {
    int bonus=0,xpRate=0;
    int GetCombatPercent() const {return bonus;}
};
struct Globals {
    Promotion promotions[100];
    int getNumPromotionInfos() {return 100;}
    Promotion* getPromotionInfo(int id) {return promotions+id;}
    Specialist specs[3]={{-1},{Scientist},{Merchant}};
    CvUnitEntry units[5]={{Scientist},{Merchant},{VenetianMerchant},{Prophet},{Warrior}};
    Game& getGame() {return game;}
    int getNumUnitInfos() {return 5;}
    int getNumSpecialistInfos() {return 3;}
    Specialist* getSpecialistInfo(int i) {return specs+i;}
    CvUnitEntry* getUnitInfo(int i) {return units+i;}
    int getInfoTypeForString(const char* type) {
        if(!strcmp(type,"SPECIALUNIT_PEOPLE")) return 40;
        return !strcmp(type,"PROMOTION_CHM_CORPS") ? 21 : 22;
    }
} GC;
struct CvCityCitizens {
    int progress[3]={0,6050,7000};
    std::vector<int> born,sourceCards;
    int GetSpecialistUpgradeThreshold(int cls) {return cls==Merchant ? 100 : 67;}
    int GetSpecialistGreatPersonProgress(int n) {return progress[n]/100;}
    void DoResetSpecialistGreatPersonProgressTimes100(int n) {progress[n]=0;}
    void DoSpawnGreatPerson(int unit,bool count,bool prophet,int card) {
        assert(count && !prophet);born.push_back(unit);sourceCards.push_back(card);
    }
};
class CvCity {
public:
    int owner=1;
    CvCityCitizens citizens;
    int getOwner() {return owner;}
    CvCityCitizens* GetCityCitizens() {return &citizens;}
};
class CvUnit {
public:
    int owner=1,x=0,exp=0,type=Warrior,domain=DOMAIN_LAND;
    int damage=0,xpRate=0;
    bool dead=false,combat=false,cargo=false,checked=false;
    int GetID() const {return x;}
    int getDamage() const {return damage;}
    void setDamage(int n,int,float,const char*,bool restore) {assert(restore);damage=n;}
    void testPromotionReady() {checked=true;}
    std::set<int> promotions;
    int getOwner() const {return owner;}
    int getDomainType() const {return domain;}
    bool IsCombatUnit() const {return type==Warrior;}
    bool isDelayedDeath() const {return dead;}
    bool isInCombat() const {return combat;}
    bool hasCargo() const {return cargo;}
    bool isCargo() const {return false;}
    bool isHasPromotion(int n) const {return promotions.count(n)>0;}
    void setHasPromotion(int n,bool on) {
        if(on==isHasPromotion(n)) return;
        xpRate+=(on?1:-1)*GC.promotions[n].xpRate;
        if(on) promotions.insert(n);else promotions.erase(n);
    }
    bool plot() const {return true;}
    int getX() const {return x;}
    int getY() const {return 0;}
    int getUnitType() const {return type;}
    int getExperience() const {return exp;}
    void kill(bool delay,int killer) {assert(!delay && killer==NO_PLAYER);dead=true;}
};
int plotDistance(int x,int,int y,int) {return abs(x-y);}
class CvPlayer {
public:
    int gold=35,faith=120,era=1;
    CvCity city;
    CvUnit units[4];
    int GetID() const {return 1;}
    int GetCurrentEra() {return era;}
    CvPlayer& getCivilizationInfo() {return *this;}
    int getCivilizationUnits(int cls) {return cls==Merchant ? VenetianMerchant : cls;}
    CvCity* getCity(int id) {return id==7 ? &city : NULL;}
    CvCity* getCapitalCity() {return &city;}
    CvCity* GetGreatPersonSpawnCity(int) {return &city;}
    CvUnit* getUnit(int n) {return n>=0 && n<4 ? units+n : NULL;}
    CvPlayer* GetTreasury() {return this;}
    int GetFaith() {return faith;}
    int GetGold() {return gold;}
    void ChangeFaith(int n) {faith+=n;}
    void ChangeGold(int n) {gold+=n;}
};
namespace ChmSilverGold {
    std::set<std::string> known;
    bool tech(const CvPlayer&,const char* name) {return known.count(name)>0;}
}
namespace ChmUnits {
    void TransferPromotionProgress(int owner,int id,CvUnit& unit) {
        assert(owner==unit.getOwner() && id!=unit.GetID());
    }
}
int lastSpec=-1;
namespace ChmPoolSG {void SpawnGreat(CvCity&,int spec) {lastSpec=spec;}}
void ChmEffects::ReportUnit(const CvUnit&,int) {}
#include "Actions.inc"

int main() {
    using namespace ChmVoyage;
    CvPlayer p;
    ChmEffects::Owned patron={1,Patronage,0,1,-1,0,-1};
    assert(!CanUse(p,patron,7,-1) && !CanUse(p,patron,7,0) && !CanUse(p,patron,7,6));
    assert(!CanUse(p,patron,8,2) && Price(p,7,2)==35 && Price(p,7,3)==28);
    p.city.owner=0;assert(!CanUse(p,patron,7,2));p.city.owner=1;
    p.gold=34;assert(!CanUse(p,patron,7,2));++p.gold;
    assert(CanUse(p,patron,7,2) && Use(p,patron,7,2));
    CvCityCitizens& city=p.city.citizens;
    assert(!p.gold && p.faith==120 && lastSpec==1 && city.progress[1]==0 && city.born.back()==Scientist);
    assert(!CanUse(p,patron,7,5));
    ++p.era;game.secular=true;assert(!CanUse(p,patron,7,5));
    game.secular=false;assert(CanUse(p,patron,7,5) && Use(p,patron,7,5));
    assert(!p.faith && city.born.back()==VenetianMerchant && lastSpec==2 && city.progress[2]==0);

    ChmEffects::Owned dates={1,LongCount,0,0};
    assert(!CanUse(p,dates,Scientist,0));
    dates.charges=2;game.secular=true;
    assert(!CanUse(p,dates,Prophet,0) && !CanUse(p,dates,Merchant,0) && !CanUse(p,dates,Warrior,0));
    assert(CanUse(p,dates,Scientist,0) && Use(p,dates,Scientist,0));
    assert(!CanUse(p,dates,Scientist,0) && dates.charges==1);
    assert(CanUse(p,dates,VenetianMerchant,0) && Use(p,dates,VenetianMerchant,0));
    assert(!dates.charges && dates.usedTargets[1]==Merchant && city.born.size()==4);
    assert(city.sourceCards==std::vector<int>({Patronage,Patronage,LongCount,LongCount}));

    dates.charges=3;
    assert(CanUse(p,dates,Scientist,0)); // no Prophet in secular games
    game.secular=false;
    assert(!CanUse(p,dates,Scientist,0) && Use(p,dates,Prophet,0));
    assert(Use(p,dates,Scientist,0) && Use(p,dates,Scientist,0));
    assert(!dates.charges && dates.usedTargets.size()==5);

    ChmEffects::Owned formation={1,Corps,0,1};
    CvUnit& a=p.units[0];CvUnit& b=p.units[1];CvUnit& c=p.units[2];CvUnit& d=p.units[3];
    a.exp=20;b.x=1;b.exp=45;c.x=2;c.exp=60;d.x=3;
    b.damage=70; // 30 HP and 100 HP become 65 HP.
    GC.promotions[11].xpRate=25;
    GC.promotions[12].xpRate=50;
    a.setHasPromotion(10,true);a.setHasPromotion(11,true);
    b.setHasPromotion(11,true);b.setHasPromotion(12,true);
    c.setHasPromotion(12,true);
    assert(!Remaining(p,formation) && !CanUse(p,formation,0,1));
    ChmSilverGold::known.insert("TECH_MILITARY_SCIENCE");
    assert(Remaining(p,formation));
    assert(!CanUse(p,formation,0,0) && !CanUse(p,formation,0,2));
    a.owner=0;assert(!CanUse(p,formation,0,1));a.owner=1;
    a.combat=true;assert(!CanUse(p,formation,0,1));a.combat=false;
    a.domain=3;assert(!CanUse(p,formation,0,1));a.domain=DOMAIN_LAND;
    a.cargo=true;assert(!CanUse(p,formation,0,1));a.cargo=false;
    GC.promotions[99].bonus=20;
    c.promotions.insert(99);
    assert(FormationBonus(c)==0 && ModifiedStrength(BaseStrength100(c,20),50)==3000);
    assert(CanUse(p,formation,0,1) && Use(p,formation,0,1));
    assert(a.dead && b.isHasPromotion(corps()) && !CanUse(p,formation,0,1));
    assert(b.exp==45 && b.damage==35 && b.checked && b.xpRate==75);
    assert(b.isHasPromotion(10) && b.isHasPromotion(11) && b.isHasPromotion(12));
    assert(FormationBonus(b)==35 && ModifiedStrength(BaseStrength100(b,20),50)==4050);
    assert(ModifiedStrength(BaseStrength100(b,8),25)==1350);
    assert(BaseStrength100(b,17)==2295 && ModifiedStrength(BaseStrength100(b,17),15)==2639);
    assert(PromotionCombatPercent(b)==0);
    assert(!CanUse(p,formation,1,2) && !CanUse(p,formation,2,1));
    assert(CanUse(p,formation,2,3));
    ChmSilverGold::known.insert("TECH_REPLACEABLE_PARTS");
    assert(CanUse(p,formation,2,1));
    c.setHasPromotion(corps(),true);assert(!CanUse(p,formation,1,2));c.setHasPromotion(corps(),false);
    assert(CanUse(p,formation,1,2) && Use(p,formation,1,2));
    assert(b.dead && c.isHasPromotion(army()) && !c.isHasPromotion(corps()) && c.isHasPromotion(99));
    // The third unit wins on XP. Average the Corps and unit equally, rounding 82.5 HP up.
    assert(c.exp==60 && c.damage==17 && c.checked && c.xpRate==75);
    assert(c.isHasPromotion(10) && c.isHasPromotion(11) && c.isHasPromotion(12));
    assert(!CanUse(p,formation,2,3));
    c.owner=0; // The army and the veteran's other promotion both survive gifting.
    assert(FormationBonus(c)==60 && ModifiedStrength(BaseStrength100(c,20),50)==4800);
    assert(PromotionCombatPercent(c)==20);
    assert(ModifiedStrength(BaseStrength100(c,20),PromotionCombatPercent(c))==3840);
    // In a tie the first unit stays. A wounded recruit can reduce the survivor's HP.
    CvPlayer tie;
    CvUnit& first=tie.units[0];CvUnit& second=tie.units[1];CvUnit& third=tie.units[2];
    first.exp=second.exp=10;second.x=1;second.damage=98;
    assert(Use(tie,formation,0,1) && second.dead && first.damage==49 && first.exp==10);
    third.x=1;third.damage=99;third.setHasPromotion(10,true);
    assert(Use(tie,formation,0,2) && third.dead && first.damage==74 && first.isHasPromotion(10));
    assert(first.isHasPromotion(army()) && !first.isHasPromotion(corps()));
    puts("Passed patronage, Long Count, Corps and Army XP, promotions, XP rates and averaged HP.");
}
