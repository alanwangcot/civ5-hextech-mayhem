#include <algorithm>
#include <cassert>
#include <climits>
#include <cstdlib>
#include <iostream>
#include <map>
#include <string>
#include <vector>
namespace ChmPoolSG {
typedef int PlayerTypes;
typedef int BuildingTypes;
const int NO_BUILDING=-1,MAX_MAJOR_CIVS=3;
struct Owned{int charges=0,target=-1,lastTurn=-1,aux=0;std::map<int,int> cityCredits;std::vector<int> usedTargets;};
struct CvCity;
struct Plot {int index=0,x=0,y=0,owner=0;CvCity* city=nullptr;int GetPlotIndex()const{return index;}int getX()const{return x;}int getY()const{return y;}
    int getOwner()const{return owner;}CvCity* getPlotCity()const{return city;}bool isCity()const{return city!=nullptr;}};
typedef Plot CvPlot;
int distance(const CvPlot& a,const CvPlot& b){return std::max(abs(a.x-b.x),abs(a.y-b.y));}
struct CvCity {
    int id=0,owner=0,pop=1,turn=0,acquired=0,worked=0,culture=0,food=0,production=0,price=50;bool garrison=false,canBuy=true;Plot at;
    int GetID()const{return id;}int getOwner()const{return owner;}int getPopulation()const{return pop;}
    int getGameTurnFounded()const{return turn;}int getGameTurnAcquired()const{return acquired;}
    const Plot* plot()const{return &at;}bool GetGarrisonedUnit()const{return garrison;}
    void changeFood(int n){food+=n;}void changeFoodTimes100(int n){food+=n/100;}
    int getFoodTimes100()const{return food*100;}void ChangeJONSCultureStored(int n){culture+=n;}
    bool CanBuyPlot(int,int,bool)const{return canBuy;}int GetBuyPlotCost(int,int)const{return price;}
    const CvCity* GetCityBuildings()const{return this;}int building=-1;int GetNumBuilding(int b)const{return building==b;}
};
struct CvPlayer {int id=0,culture=0,gold=0,sc=0;bool alive=true;std::vector<CvCity*> cities;
    int GetID()const{return id;}void changeJONSCulture(int n){culture+=n;}bool isAlive()const{return alive;}
    CvCity* firstCity(int* i){*i=0;return nextCity(i);}CvCity* nextCity(int* i){return *i<(int)cities.size()?cities[(*i)++]:NULL;}
    CvCity* getCapitalCity(){return cities.empty()?NULL:cities[0];}
} players[3];CvPlayer& GET_PLAYER(int n){return players[n];}
struct CvBuildingEntry {int b;int GetBuildingClassInfo()const{return b;}int GetBuildingClassType()const{return b;}
    int GetPrereqNumOfBuildingClass(int cls)const{return b==10 && cls==7?-1:0;}};
bool CapitalPrerequisite(const CvCity& c,int b){return b==7 && c.building==3;}
const int ACTIVITY_INTERCEPT=9;
struct CvUnit {int owner=0,id=0,damage=0,activity=0;bool land=true,mil=true,siege=false,isolated=false,canIntercept=true;
    CvPlot* tile=nullptr;CvPlot* plot()const{return tile;}int getDamage()const{return damage;}
    void changeDamage(int n){damage=std::max(0,damage+n);}void SetActivityType(int a){activity=a;}bool canAirDefend()const{return canIntercept;}
    int getOwner()const{return owner;}int GetID()const{return id;}const CvUnit& getUnitInfo()const{return *this;}
    int GetUnitCombatType()const{return siege?9:-1;}};
bool landArmy(const CvUnit& u){return u.land && u.mil;}bool isMilitary(const CvUnit& u){return u.mil;}
bool solo(const CvUnit& u){return u.isolated;}int adjacentWorked(const CvCity& c){return c.worked;}
bool organic(const CvCity&,int b){return b<10;}int type(const char* t){return std::string(t)=="UNITCOMBAT_SIEGE"?9:7;}
bool isWorldWonderClass(int cls){return cls==11;}bool isNationalWonderClass(int cls){return cls==10;}
struct Globals {CvBuildingEntry* getBuildingInfo(int b){static CvBuildingEntry e[16];e[b].b=b;return &e[b];}
    Globals& getGame(){return *this;}Globals& GetChmEngine(){return *this;}Globals& draft(){return *this;}int turnOf(int r){return r==2?10:130;}
    Globals& getMap(){return *this;}int numPlots()const{return 1;}CvPlot tile;CvPlot* plotByIndexUnchecked(int){return &tile;}
} GC;
int amount(int n){return n;}void cash(CvPlayer& p,int n){p.gold+=n;}void science(CvPlayer& p,int n){p.sc+=n;}
namespace ChmCities{void GrantProduction(CvCity& c,int n){c.production+=n;}}
std::map<std::pair<int,int>,Owned> cards;
Owned* held(int p,int c){auto it=cards.find({p,c});return it==cards.end()?NULL:&it->second;}
bool Has(int p,int c){return held(p,c)!=NULL;}
bool seen(const std::vector<int>& v,int a){return std::find(v.begin(),v.end(),a)!=v.end();}
#include "actual.inc"
void run(){
    for(int i=0;i<3;++i)players[i].id=i;
    int count=0;for(int i=0;i<800;++i)if(Implemented(i))++count;
    assert(count==97 && !Implemented(487) && !Implemented(507) && !Implemented(509) && !Implemented(518));
    CvCity a,b;a.at.index=10;b.at.index=12;b.id=1;b.turn=b.acquired=4;players[0].cities={&a,&b};
    a.at.city=&a;b.at.city=&b;
    cards[{0,National}];assert(!CapitalAllowsLocal(b,10,7));b.building=7;assert(!CapitalAllowsLocal(b,10,7));
    a.building=7;assert(CapitalAllowsLocal(b,10,7));
    assert(!CapitalAllowsLocal(b,10,8) && !CapitalAllowsLocal(b,9,7));
    a.building=3;assert(CapitalAllowsLocal(b,10,7));
    cards[{0,CityHeal}];CvUnit visitor;visitor.tile=&a.at;visitor.damage=0;Moved(visitor);
    visitor.damage=60;Moved(visitor);assert(visitor.damage==25);Moved(visitor);assert(visitor.damage==25);
    visitor.tile=&b.at;Moved(visitor);assert(!visitor.damage);
    CvCity rebuilt;rebuilt.turn=40;rebuilt.at.index=a.at.index;rebuilt.at.city=&rebuilt;
    visitor.tile=&rebuilt.at;visitor.damage=39;Moved(visitor);assert(visitor.damage==4);
    cards[{0,Rebase}];visitor.tile=&a.at;Rebased(visitor);assert(visitor.activity==ACTIVITY_INTERCEPT && CanInterceptAfterRebase(visitor));
    visitor.tile=&b.at;assert(Intercept(visitor,25,false)==25 && !CanInterceptAfterRebase(visitor));visitor.tile=&a.at;
    assert(Intercept(visitor,0,true)==0 && Intercept(visitor,12,false)==32 && Intercept(visitor,12,true)==32 && Intercept(visitor,12,true)==12);
    assert(CanInterceptAfterRebase(visitor));
    cards[{0,Rebase}].cityCredits.clear();assert(!CanInterceptAfterRebase(visitor));
    a.at.x=4;b.at.x=-4;b.price=45;assert(buyer(players[0],0)==&b);
    b.price=50;assert(buyer(players[0],0)==&a);a.at.x=3;assert(buyer(players[0],0)==&b);
    b.canBuy=false;assert(!buyer(players[0],0)&&!buyer(players[0],-1));
    assert(smallest(players[0],true)==&b && smallest(players[0],false)==&a);
    for(int c:{Ribbon,Welcome,Banquet,Library,Archive})cards[{0,c}];cards[{0,Archive}].charges=1;
    Building(a,7);Building(a,7);Building(b,7);
    assert(players[0].gold==39 && players[0].culture==24 && a.food==18 && b.food==18 && players[0].sc==40);
    cards[{1,News}];Building(a,10);Building(b,10);Building(a,11);
    assert(players[0].sc==70 && players[1].culture==25 && a.food==18);
    CvCity replacement;replacement.at.index=a.at.index;replacement.turn=50;Building(replacement,7);
    assert(players[0].culture==36 && players[0].sc==90 && replacement.food==18);
    cards[{0,Child}];Growth(b);assert(b.food==18);Growth(a);assert(a.food==28 && a.culture==10);
    cards[{0,NewCity}];a.food=20;Founded(b);assert(a.food==20 && b.food==28 && b.production==15);
    Founded(a);assert(a.food==20 && a.production==15);
    cards[{0,Shelter}];cards[{0,Defense}];cards[{0,Empty}];a.pop=50;a.worked=5;
    assert(CityStrength(a,1000,false)==5405 && CityStrength(a,1000,true)==4700);
    a.garrison=true;assert(CityStrength(a,1000,false)==4700);
    cards[{0,Pantry}];assert(FoodDifference(a,-300)==-100 && FoodDifference(a,-70)==0 && FoodDifference(a,200)==200);
    cards[{0,DraftGold}];int gold=players[0].gold;DraftLocked(0,2,2);DraftLocked(0,2,2);
    assert(players[0].gold==gold+2*(30+10/2));
    cards[{0,Assist}];cards[{0,Isolate}];cards[{1,Shield}];cards[{0,SiegeLock}];
    CvUnit one,two,enemy;one.id=4;two.id=5;enemy.id=4;enemy.owner=1;enemy.isolated=true;
    assert(FinalDamage(&one,&enemy,20,true)==20);Hit(&one,&enemy,NULL);
    assert(FinalDamage(&one,&enemy,20,true)==30 && FinalDamage(&two,&enemy,20,true)==39);
    Hit(&two,&enemy,NULL);assert(FinalDamage(&one,&enemy,20,true)==30);
    one.siege=true;Hit(&one,&enemy,NULL);a.owner=1;Hit(&one,NULL,&a);
    assert(!BlocksHeal(enemy)&&BlocksHeal(a));FinishedHealing(players[1],false);BeginHealing(players[1]);
    assert(BlocksHeal(enemy));FinishedHealing(players[0],false);assert(BlocksHeal(enemy));
    FinishedHealing(players[1],false);assert(!BlocksHeal(enemy)&&BlocksHeal(a));
    FinishedHealing(players[1],true);assert(!BlocksHeal(a));
}
}
int main(){ChmPoolSG::run();std::cout<<"PoolSG production logic: pass (97 registered, city credit, food, combat, healing and draft rewards)\n";}
