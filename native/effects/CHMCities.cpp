#include "CvGameCoreDLLPCH.h"
#include "CHMCities.h"
#include "CvGameCoreUtils.h"
#include "CvInternalGameCoreUtils.h"
#include "CvBuildingClasses.h"
#include "CvCityCitizens.h"
#include "CvPlayerAI.h"
#include "CvTreasury.h"
#include "CvTechClasses.h"
#include "CvUnitClasses.h"
#include "CvImprovementClasses.h"
#include "../specials/CHMSpecials.h"
#include <algorithm>
#include <sstream>

namespace ChmCities
{
    using ChmEffects::Owned;
    enum Card
    {
        Winter=2, Tools=3, Claims=5, Light=7, FastMines=8, ScoutMap=10, Brain=12, 
        Books=18, Meal=21, SplitCredit=23, Policy=25, Clinic=26, Barracks=27, Beacon=29, Exchange=30,
        Growth=33, Basics=34, Library=36, Settled=38, Interest=41, Reassign=43, Settler=51,
        LostWonder=52, Snowball=55, Pandora=56, Thinkers=60, Founding=61, Single=62, Scientist=66,
        Poland=67, Boom=70, Persia=72, Rome=82, Census=85, Arsenal=90
    };

    static ChmEffects::State& state() { return GC.getGame().GetChmEffects(); }
    static int val(const Owned& c, const char* key) { return ChmEffects::Value(c.card, key, c.stage); }
    static Owned* get(const CvPlayer& p, int card) { return state().Find(p.GetID(), card); }
    static bool seen(const std::vector<int>& v, int id) { return std::find(v.begin(), v.end(), id) != v.end(); }
    static int turn() { return GC.getGame().getGameTurn(); }
    static bool ordinary(BuildingTypes b) { return b != NO_BUILDING && !isLimitedWonderClass(GC.getBuildingInfo(b)->GetBuildingClassInfo()); }
    static BuildingTypes building(CvPlayer& p, const char* key)
    {
        return (BuildingTypes)p.getCivilizationInfo().getCivilizationBuildings(GC.getInfoTypeForString(key));
    }
    static void giveBuilding(CvCity& city, BuildingTypes b)
    {
        if (b != NO_BUILDING && city.GetCityBuildings()->GetNumBuilding(b) == 0)
            city.GetCityBuildings()->SetNumFreeBuilding(b, 1);
    }
    // Every civilization can receive these, with or without fresh water. They
    // take the place of a Water Mill, which the city can't build again.
    static void giveFloatingGardens(CvCity& city)
    {
        CvCityBuildings* buildings=city.GetCityBuildings();
        const BuildingTypes mill=(BuildingTypes)GC.getInfoTypeForString("BUILDING_WATERMILL");
        buildings->SetNumRealBuilding(mill,0);
        buildings->SetNumFreeBuilding(mill,0);
        buildings->SetNumFreeBuilding((BuildingTypes)GC.getInfoTypeForString("BUILDING_FLOATING_GARDENS"),1);
    }
    void GrantProduction(CvCity& city,int production)
    {
        if(city.isProduction() && !city.isProductionProcess()) city.changeProductionTimes100(100*production);
        else city.changeOverflowProductionTimes100(100*production);
    }
    void MigrateSilverReviews()
    {
        std::vector<Owned>& cards=state().owned;
        for(size_t i=0;i<cards.size();++i) {
            Owned& c=cards[i];
            if(c.card==1) c.charges+=2;
            if(c.card==FastMines) c.charges=std::max(0,c.charges-(c.stage==0 ? 0 : c.stage==4 ? 1 : 2));
            if(c.card==22) {
                const int oldCredit[]={30,65,120};
                c.charges+=val(c,"Gold")-oldCredit[c.stage==0 ? 0 : c.stage==4 ? 1 : 2];
            }
            if(c.card==Books) { c.charges=0;c.target=-1; }
            if(c.card==Beacon && c.target>=0) {
                CvPlot* tile=GC.getMap().plotByIndex(c.target);
                if(tile && tile->getOwner()==c.player) {
                    const TeamTypes team=GET_PLAYER((PlayerTypes)c.player).getTeam();
                    tile->changeAdjacentSight(team,2,false,NO_INVISIBLE,NO_DIRECTION,false);
                    tile->changeAdjacentSight(team,val(c,"Radius"),true,NO_INVISIBLE,NO_DIRECTION,false);
                } else c.target=-1;
            }
        }
    }
    static void science(CvPlayer& p, int n)
    {
        TechTypes tech = p.GetPlayerTechs()->GetCurrentResearch();
        if (tech == NO_TECH) p.changeOverflowResearch(n);
        else GET_TEAM(p.getTeam()).GetTeamTechs()->ChangeResearchProgress(tech, n, p.GetID());
    }

    int LastYield(int player, int yield)
    {
        if (GC.getGame().getElapsedGameTurns() <= 0) return 0;
        CvPlayer& p = GET_PLAYER((PlayerTypes)player);
        const char* key = yield == YIELD_SCIENCE ? "REPLAYDATASET_SCIENCEPERTURN" : "REPLAYDATASET_CULTUREPERTURN";
        return std::max(0,p.getReplayDataValue(p.getReplayDataSetIndex(key), turn()-1));
    }

    static bool popOrder(CvCity* a, CvCity* b)
    {
        return a->getPopulation() == b->getPopulation() ? a->GetID() < b->GetID() : a->getPopulation() > b->getPopulation();
    }
    static bool acquiredOrder(const CvCity* a, const CvCity* b)
    {
        return a->getGameTurnAcquired() == b->getGameTurnAcquired() ? a->GetID() < b->GetID() : a->getGameTurnAcquired() < b->getGameTurnAcquired();
    }
    static std::vector<CvCity*> cities(CvPlayer& p)
    {
        std::vector<CvCity*> result;
        int i;
        for (CvCity* c = p.firstCity(&i); c; c = p.nextCity(&i)) result.push_back(c);
        std::sort(result.begin(),result.end(),popOrder);
        return result;
    }

    static void applyCensus(CvPlayer& p, Owned& c)
    {
        std::vector<CvCity*> list = cities(p);
        const BuildingTypes aqueduct = building(p,"BUILDINGCLASS_AQUEDUCT");
        for (size_t i=0;i<list.size();++i)
        {
            list[i]->changePopulation(val(c,"Population"));
            if ((int)i >= val(c,"LargestCities")) continue;
            if (list[i]->GetCityBuildings()->GetNumBuilding(aqueduct)>0) giveFloatingGardens(*list[i]);
            else giveBuilding(*list[i],aqueduct);
        }
    }

    static void giveLibrary(CvPlayer& p,Owned& c,CvCity& city)
    {
        CvCityBuildings* b=city.GetCityBuildings();
        BuildingTypes paper=(BuildingTypes)GC.getInfoTypeForString("BUILDING_PAPER_MAKER");
        BuildingTypes ordinary=(BuildingTypes)GC.getInfoTypeForString("BUILDING_LIBRARY");
        BuildingTypes native=building(p,"BUILDINGCLASS_LIBRARY");
        BuildingTypes candidates[]={ordinary,native};
        for(int i=0;i<2;++i) {
            BuildingTypes old=candidates[i];
            if(old==NO_BUILDING || old==paper || !b->GetNumBuilding(old)) continue;
            if(b->GetNumGreatWorksInBuilding((BuildingClassTypes)GC.getInfoTypeForString("BUILDINGCLASS_LIBRARY"))>0) continue;
            bool real=b->GetNumRealBuilding(old)>0;
            b->SetNumRealBuilding(old,0);
            b->SetNumFreeBuilding(old,0);
            if(b->GetNumBuilding(paper)==0) {
                if(real) b->SetNumRealBuilding(paper,1);
                else b->SetNumFreeBuilding(paper,1);
            }
        }
        if(b->GetNumBuilding(paper)==0) return;
        const int plot=city.plot()->GetPlotIndex(), founded=city.getGameTurnFounded()+1;
        if(c.cityCredits[plot]==founded) return;
        c.cityCredits[plot]=founded;
        p.GetTreasury()->ChangeGold(val(c,"Gold"));
    }

    bool FoundingDiscount(const CvCity& city)
    {
        if(city.getOriginalOwner()!=city.getOwner() || !state().Find(city.getOwner(),Settled)) return false;
        std::map<int,std::vector<int> >::const_iterator seat=state().firstFoundedPlots.find(city.getOwner());
        if(seat==state().firstFoundedPlots.end()) return false;
        for(size_t i=0;i+1<seat->second.size();i+=2)
            if(seat->second[i]==city.plot()->GetPlotIndex() && seat->second[i+1]==city.getGameTurnFounded()) return true;
        return false;
    }

    static void settlement(CvPlayer& p, Owned& c, CvCity& city)
    {
        std::vector<int>& plots = state().firstFoundedPlots[p.GetID()];
        int limit = val(c,"Cities");
        int index = city.plot()->GetPlotIndex();
        int ordinal=-1;
        for(size_t i=0;i+1<plots.size();i+=2)
            if(plots[i]==index && plots[i+1]==city.getGameTurnFounded()) { ordinal=(int)i/2; break; }
        if(ordinal<0 || ordinal>=limit || seen(c.usedTargets,ordinal) || city.getOriginalOwner()!=p.GetID()) return;
        c.usedTargets.push_back(ordinal);
        if (c.card==Founding)
        {
            giveBuilding(city,building(p,"BUILDINGCLASS_GRANARY"));
        }
        else
        {
            int remaining=val(c,"PlotsPerCity");
            while (remaining>0)
            {
                CvPlot* best=NULL;
                int bestDistance=INT_MAX;
                for(int i=0;i<GC.getMap().numPlots();++i)
                {
                    CvPlot* tile=GC.getMap().plotByIndexUnchecked(i);
                    if(tile->getOwner()!=NO_PLAYER || tile->isWater()) continue;
                    int distance=plotDistance(city.getX(),city.getY(),tile->getX(),tile->getY());
                    if(distance>GC.getMAXIMUM_BUY_PLOT_DISTANCE() || distance>=bestDistance) continue;
                    for(int dir=0;dir<NUM_DIRECTION_TYPES;++dir)
                    {
                        CvPlot* next=plotDirection(tile->getX(),tile->getY(),(DirectionTypes)dir);
                        if(next && next->getOwner()==p.GetID() && next->GetCityPurchaseID()==city.GetID())
                        { best=tile; bestDistance=distance; break; }
                    }
                }
                if(!best) break;
                city.DoAcquirePlot(best->getX(),best->getY());
                --remaining;
            }
        }
    }

    void OnFounded(CvCity& city)
    {
        CvPlayer& p=GET_PLAYER(city.getOwner());
        std::vector<int>& founded=state().firstFoundedPlots[p.GetID()];
        if (founded.size()<6)
        {
            founded.push_back(city.plot()->GetPlotIndex());
            founded.push_back(city.getGameTurnFounded());
        }
        Owned* c=get(p,Founding);
        if(c) settlement(p,*c,city);
        c=get(p,Settled);
        if(c) settlement(p,*c,city);
        c=get(p,Settler);
        if(c && c->aux==0)
        {
            c->aux=1;
            giveBuilding(city,building(p,"BUILDINGCLASS_MONUMENT"));
        }
    }

    void OnCapital(CvPlayer& p)
    {
        CvCity* cap=p.getCapitalCity();
        // A saved charge is an undelivered reward, including an unfinished choice from an older game.
        Owned* c=get(p,Exchange);
        if(c && c->charges>0) {
            c->charges=0;
            p.ChangeFaith(std::max(val(*c,"MinPayout"),std::min(val(*c,"MaxPayout"),LastYield(p.GetID(),YIELD_SCIENCE))));
        }
        c=get(p,Settler);
        if(c && c->charges>0) { c->charges=0; ChmEffects::QueueReward(p,Settler,"UNITCLASS_SETTLER"); }
        c=get(p,Pandora);
        if(c && c->charges>0) {
            const int prize=std::abs(c->aux);
            if(prize==1) { c->charges=0; p.GetTreasury()->ChangeGold(val(*c,"Gold")); }
            else if(prize>=4 && prize<=6) {
                c->charges=0;
                if(prize==4) p.changeJONSCulture(val(*c,"Culture"));
                else if(prize==5) p.ChangeFaith(val(*c,"Faith"));
                else science(p,val(*c,"Science"));
            }
            else if(cap && (prize==2 || prize==3)) {
                c->charges=0;
                if(prize==2) GrantProduction(*cap,val(*c,"Production"));
                else cap->changeFood(val(*c,"Food"));
            }
        }
        if(!cap) return;
        c=get(p,SplitCredit);
        if(c && c->charges>0) {
            std::vector<CvCity*> ranked=cities(p);
            for(size_t i=0;i<ranked.size() && c->charges>0;++i) {
                int city=ranked[i]->GetID();
                if(ranked.size()>1 && seen(c->usedTargets,city)) continue;
                int grants=ranked.size()==1 ? c->charges : 1;
                c->cityCredits[city]+=100*grants*val(*c,"Production");
                c->usedTargets.push_back(city);
                c->charges-=grants;
            }
        }
        c=get(p,Winter);
        if(c && !c->aux) { c->aux=1; cap->changeFood(val(*c,"Food")); }
        c=get(p,Single);
        if(c && !c->aux) {
            c->aux=1; c->lastTurn=turn(); cap->changePopulation(val(*c,"Population"));
            for(int i=0;i<val(*c,"Plots");++i) {
                CvPlot* next=cap->GetNextBuyablePlot();
                if(!next) break;
                cap->DoAcquirePlot(next->getX(),next->getY());
            }
        }
        if(c && c->aux==1) {
            if(p.getNumCities()!=1) c->lastTurn=-1;
            else if(c->lastTurn<0) c->lastTurn=turn();
            else if(turn()>=c->lastTurn+ChmEffects::SpeedAmount(10)) {
                c->aux=2;
                cap->changePopulation(val(*c,"Population"));
            }
        }
        c=get(p,Boom);
        if(c && !c->aux) { c->aux=1; cap->changePopulation(val(*c,"Population")); cap->changeFood(val(*c,"Food")); }
        c=get(p,Census);
        if(c && !c->aux) { c->aux=1; applyCensus(p,*c); }
        c=get(p,Library);
        if(c) { int iter; for(CvCity* city=p.firstCity(&iter);city;city=p.nextCity(&iter)) giveLibrary(p,*c,*city); }
        c=get(p,Tools);
        if(c && !c->aux) { c->aux=1; GrantProduction(*cap,val(*c,"Production")); }
    }

    void OnTurn(CvPlayer& p)
    {
        Owned* item=get(p,Reassign);
        if(item && item->lastTurn!=turn()) {
            std::map<int,int>::iterator next=item->cityCredits.find(-1);
            if(next!=item->cityCredits.end()) {
                if(p.getCity(next->second)) item->target=next->second;
                item->cityCredits.erase(next);
            }
        }
        Owned* sci=get(p,Scientist);
        if(sci && !sci->aux && sci->target>=0 && turn()>=sci->target) {
            sci->aux=1;
            sci->target=-1;
            ChmEffects::QueueReward(p,Scientist,"UNITCLASS_SCIENTIST");
        }
        Owned* meal=get(p,Meal);
        if(meal && meal->charges>0 && turn()>=meal->lastTurn+ChmEffects::SpeedAmount(7)) {
            const int gold=val(*meal,"Gold");
            p.GetTreasury()->ChangeGold(gold);
            --meal->charges;
            meal->lastTurn=turn();
            ChmEffects::ReportReward(p,Meal,ChmEffects::RewardGold,gold);
        }
        Owned* c=get(p,Interest);
        if(c && c->lastTurn!=turn())
        {
            c->lastTurn=turn();
            const int balance=std::max(0,p.GetTreasury()->GetGold());
            const int rate=val(*c,"InterestPercent");
            const int gold=balance/100*rate+(balance%100)*rate/100;
            const int cap=std::min(50,GC.getGame().getElapsedGameTurns());
            p.GetTreasury()->ChangeGold(std::min(cap,std::max(5,gold)));
        }
    }

    int Assignment(int player,int card,int field)
    {
        Owned* c=state().Find(player,card);
        if(!c) return -1;
        int id=c->target;
        if(field==1)
        {
            // These two cards have no production credits. Key -1 holds the queued city ID.
            std::map<int,int>::const_iterator next=c->cityCredits.find(-1);
            id=next==c->cityCredits.end() ? -1 : next->second;
        }
        return id>=0 && GET_PLAYER((PlayerTypes)player).getCity(id) ? id : -1;
    }

    int GrowthFoodKept(const CvCity& city,int threshold,int stock)
    {
        Owned* c=state().Find(city.getOwner(),Winter);
        return c && c->charges>0 && city.isCapital() ? std::max(stock,threshold*val(*c,"FoodKeptPercent")/100) : stock;
    }

    void OnGrowth(CvCity& city)
    {
        CvPlayer& p=GET_PLAYER(city.getOwner());
        if(city.isCapital())
        {
            Owned* c=get(p,Winter);
            if(c && c->charges>0) --c->charges;
            c=get(p,Growth);
            if(c && c->charges>0 && city.isProduction()) { --c->charges; city.changeProduction(val(*c,"Production")); }
            c=get(p,Boom);
            if(c) {
                if(GET_TEAM(p.getTeam()).GetTeamTechs()->HasTech((TechTypes)GC.getInfoTypeForString("TECH_WRITING")))
                    science(p,val(*c,"Science"));
                p.GetTreasury()->ChangeGold(val(*c,"Gold"));
            }
        }
    }

    void MigratePrismaticReviews()
    {
        std::vector<Owned>& cards=state().owned;
        for(size_t i=0;i<cards.size();++i) {
            Owned& c=cards[i];
            if(c.card==73) c.charges=0;
            if(c.card==76) {
                c.charges=std::max(0,val(c,"Units")-(int)c.usedTargets.size());
                CvPlayer& p=GET_PLAYER((PlayerTypes)c.player);
                for(size_t n=0;n<c.usedTargets.size();++n) {
                    CvUnit* u=p.getUnit(c.usedTargets[n]);
                    if(u) u->setHasPromotion((PromotionTypes)GC.getInfoTypeForString("PROMOTION_SECOND_ATTACK"),true);
                }
            }
            if(c.card==Rome && c.charges>0) c.charges=1;
            if(c.card==Scientist) c.target=-1;
        }
    }

    void MigrateGoldReviews()
    {
        std::vector<Owned>& cards=state().owned;
        for(size_t i=0;i<cards.size();++i) {
            Owned& c=cards[i];
            CvPlayer& player=GET_PLAYER((PlayerTypes)c.player);
            if(c.card==Settled) player.ChangePlotGoldCostMod(val(c,"DiscountPercent"));
            if(c.card==Basics) c.cityCredits.clear();
            if(c.card==Library && c.aux && player.getCapitalCity()) {
                CvCity* city=player.getCapitalCity();
                c.cityCredits[city->plot()->GetPlotIndex()]=city->getGameTurnFounded()+1;
            }
            if(c.card==49 && c.aux>0) c.charges=0; // Its undelivered recruit gets the new persistent bounty promotion.
            if(c.card==54) c.charges=std::max(0,val(c,"Units")-(int)c.usedTargets.size());
            if(c.card==57 && c.target==1) c.charges=0;
        }
    }

    void OnEra(int team)
    {
        for(int i=0;i<MAX_MAJOR_CIVS;++i)
        {
            CvPlayer& p=GET_PLAYER((PlayerTypes)i);
            if(p.isAlive() && p.getTeam()==team)
            {
                Owned* c=get(p,Poland);
                if(c) p.ChangeNumFreePolicies(val(*c,"PoliciesPerEra"));
            }
        }
    }

    void OnResearchCompleted(CvPlayer& p,int tech,int cost)
    {
        Owned* c=get(p,Thinkers);
        if(c && GET_TEAM(p.getTeam()).GetTeamTechs()->HasTech((TechTypes)tech))
            p.changeJONSCulture(std::min(val(*c,"MaxCulture"),cost*val(*c,"CulturePercent")/100));
    }

    void ClearAbsentPaperMaker(const CvCity& city,int b)
    {
        if(b!=GC.getInfoTypeForString("BUILDING_PAPER_MAKER") || city.GetCityBuildings()->GetNumBuilding((BuildingTypes)b)>0) return;
        Owned* library=state().Find(city.getOwner(),Library);
        if(library) library->cityCredits.erase(city.plot()->GetPlotIndex());
    }

    void OnBuildingCompleted(CvCity& city,int b)
    {
        CvPlayer& p=GET_PLAYER(city.getOwner());
        Owned* c=get(p,Library);
        if(c && b==GC.getInfoTypeForString("BUILDING_PAPER_MAKER"))
            giveLibrary(p,*c,city);
    }

    int PalaceYield(const CvCity& city,int y)
    {
        CvPlayer& p=GET_PLAYER(city.getOwner());
        int result=0;
        Owned* c=get(p,Light);
        if(c && y==YIELD_FAITH) result+=val(*c,"CapitalFaith");
        c=get(p,Growth);
        if(c && y==YIELD_FOOD) result+=val(*c,"Food");
        c=get(p,Books);
        if(c && (y==YIELD_SCIENCE || y==YIELD_CULTURE))
        {
            BuildingTypes type=building(p,y==YIELD_SCIENCE ? "BUILDINGCLASS_LIBRARY" : "BUILDINGCLASS_AMPHITHEATER");
            result+=val(*c,y==YIELD_SCIENCE ? "Science" : "Culture");
            bool hasBuilding=type!=NO_BUILDING && city.GetCityBuildings()->GetNumBuilding(type)>0;
            if(y==YIELD_SCIENCE && !hasBuilding) {
                BuildingTypes paper=(BuildingTypes)GC.getInfoTypeForString("BUILDING_PAPER_MAKER");
                hasBuilding=city.GetCityBuildings()->GetNumBuilding(paper)>0;
            }
            if(hasBuilding) result+=val(*c,"BuildingBonus");
        }
        return result;
    }

    int CityYield(const CvCity& city,int y)
    {
        CvPlayer& p=GET_PLAYER(city.getOwner());
        int result=0;
        Owned* c=get(p,Clinic);
        if(c && c->target==city.GetID() && (y==YIELD_FOOD || y==YIELD_PRODUCTION || y==YIELD_CULTURE))
            result+=val(*c,y==YIELD_FOOD ? "Food" : y==YIELD_PRODUCTION ? "Production" : "Culture");
        c=get(p,Basics);
        if(c && c->target==city.GetID() && y==YIELD_PRODUCTION) result+=val(*c,"CityProduction");
        c=get(p,Reassign);
        if(c && c->target==city.GetID() && y==YIELD_PRODUCTION) result+=val(*c,"Production");
        c=get(p,Arsenal);
        if(c && y==YIELD_PRODUCTION)
        {
            UnitTypes u=city.getProductionUnit();
            if(u!=NO_UNIT)
            {
                const CvUnitEntry* info=GC.getUnitInfo(u);
                if(info->GetNukeDamageLevel()<0 && (info->GetCombat()>0 || info->GetRangedCombat()>0))
                    result+=city.getJONSCulturePerTurn()*val(*c,"CulturePercent")/100;
            }
        }
        return result;
    }

    int SoloCapitalModifier(const CvCity& city,int y)
    {
        CvPlayer& p=GET_PLAYER(city.getOwner());
        Owned* c=get(p,Single);
        if(!c || !city.isCapital() || p.getNumCities()!=1) return 0;
        return y==YIELD_FOOD ? val(*c,"FoodPercent") : y==YIELD_PRODUCTION ? val(*c,"ProductionPercent") : 0;
    }
    int EmpireHappiness(int player)
    {
        Owned* c=state().Find(player,Snowball);
        return c ? val(*c,"Happiness") : 0;
    }
    void GrantGoldenAge(CvPlayer& player, Owned& item)
    {
        // BNW counts a transition into an age, but does not count an extension.
        item.aux=player.isGoldenAge() ? 0 : 1;
        player.changeGoldenAgeTurns(player.getGoldenAgeLength());
    }
    int GiftedGoldenAgeStarts(int player)
    {
        const Owned* culture=state().Find(player,37);
        const Owned* persia=state().Find(player,Persia);
        return (culture ? culture->aux : 0) + (persia ? persia->aux : 0);
    }
    int GoldenAgeMoves(int player)
    {
        Owned* c=state().Find(player,Persia);
        return c ? val(*c,"Moves") : 0;
    }
    int GoldenAgeStrength(int player)
    {
        Owned* c=state().Find(player,Persia);
        return c ? val(*c,"StrengthPercent") : 0;
    }

    int Cooldown(const Owned& c)
    {
        return c.lastTurn<0 ? 0 : std::max(0,c.lastTurn+val(c,"Cooldown")-turn());
    }

    void BeaconSight(CvPlot& plot,int owner,bool add)
    {
        if(owner==NO_PLAYER) return;
        Owned* c=state().Find(owner,Beacon);
        if(c && seen(c->usedTargets,plot.GetPlotIndex()))
            plot.changeAdjacentSight(GET_PLAYER((PlayerTypes)owner).getTeam(),val(*c,"Radius"),add,NO_INVISIBLE,NO_DIRECTION,false);
    }

    // S29's beacons are the IMPROVEMENT_CHM_BEACON on their tiles.
    static ImprovementTypes beaconImprovement() { return (ImprovementTypes)GC.getInfoTypeForString("IMPROVEMENT_CHM_BEACON"); }

    // Every beacon on the tile except keep's is lost with its sight.
    static void loseBeacons(CvPlot& plot,int keep)
    {
        std::vector<Owned>& cards=state().owned;
        for(size_t i=0;i<cards.size();++i) {
            Owned& c=cards[i];
            if(c.card!=Beacon || c.player==keep || !seen(c.usedTargets,plot.GetPlotIndex())) continue;
            BeaconSight(plot,c.player,false);
            c.usedTargets.erase(std::find(c.usedTargets.begin(),c.usedTargets.end(),plot.GetPlotIndex()));
        }
    }

    // Another civilization or city-state claiming the tile destroys the beacon. Its holder keeps it.
    void BeaconOwnerChanged(CvPlot& plot,int newOwner)
    {
        if(newOwner==NO_PLAYER) return;
        loseBeacons(plot,newOwner);
        const Owned* kept=state().Find(newOwner,Beacon);
        if(plot.getImprovementType()==beaconImprovement() && !(kept && seen(kept->usedTargets,plot.GetPlotIndex())))
            plot.setImprovementType(NO_IMPROVEMENT,NO_PLAYER);
    }

    // Pillaging, replacing or removing the improvement loses the beacon.
    void ImprovementChanged(CvPlot& plot,int oldImprovement)
    {
        if(oldImprovement==beaconImprovement()) loseBeacons(plot,NO_PLAYER);
    }

    void ClearBeacons(int player)
    {
        const Owned* c=state().Find(player,Beacon);
        if(!c) return;
        const std::vector<int> beacons=c->usedTargets;
        for(size_t i=0;i<beacons.size();++i) {
            CvPlot* tile=GC.getMap().plotByIndexUnchecked(beacons[i]);
            if(tile->getImprovementType()==beaconImprovement()) tile->setImprovementType(NO_IMPROVEMENT,NO_PLAYER);
            else BeaconSight(*tile,player,false);
        }
        state().Find(player,Beacon)->usedTargets.clear();
    }

    // Beacons placed before they were improvements gain one where their tile holds none.
    void RestoreBeaconArt()
    {
        const std::vector<Owned>& cards=state().owned;
        for(size_t i=0;i<cards.size();++i) {
            if(cards[i].card!=Beacon) continue;
            for(size_t j=0;j<cards[i].usedTargets.size();++j) {
                CvPlot* tile=GC.getMap().plotByIndexUnchecked(cards[i].usedTargets[j]);
                if(tile->getImprovementType()==NO_IMPROVEMENT && !tile->isCity())
                    tile->setImprovementType(beaconImprovement(),(PlayerTypes)cards[i].player);
            }
        }
    }
    static PromotionTypes cartographer()
    {
        return (PromotionTypes)GC.getInfoTypeForString("PROMOTION_CHM_CARTOGRAPHER");
    }

    void OnPlotRevealed(CvUnit& unit, const CvPlot& tile)
    {
        Owned* card=state().Find(unit.getOwner(),ScoutMap);
        if(!card || card->target!=unit.GetID() || card->aux<=0) return;
        const int gold=std::min(card->aux,val(*card,"GoldPerTile"));
        card->aux-=gold;
        GET_PLAYER(unit.getOwner()).GetTreasury()->ChangeGold(gold);
        if(!card->aux) unit.setHasPromotion(cartographer(),false);
        if(unit.getOwner()==GC.getGame().getActivePlayer()) {
            std::ostringstream text;
            text<<"[COLOR_YELLOW]+"<<gold<<"[ENDCOLOR][ICON_GOLD]";
            GC.GetEngineUserInterface()->AddPopupText(tile.getX(),tile.getY(),text.str().c_str(),0.0f);
        }
    }

    // P06: using the gifted Great Scientist for a technology or an Academy schedules the next one.
    // aux marks the second Scientist as delivered; target is the turn it is due.
    static void scientistUsed(const CvUnit& unit)
    {
        if(!unit.isHasPromotion((PromotionTypes)GC.getInfoTypeForString("PROMOTION_CHM_SCIENTIST"))) return;
        Owned* c=state().Find(unit.getOwner(),Scientist);
        if(c && !c->aux && c->target<0) c->target=turn()+val(*c,"Delay");
    }
    void ScientistDiscovered(CvUnit& unit) { scientistUsed(unit); }

    bool FastBuild(CvUnit& unit,int build)
    {
        Owned* c=get(GET_PLAYER(unit.getOwner()),FastMines);
        if(!c || c->charges<=0 || unit.getUnitClassType()!=GC.getInfoTypeForString("UNITCLASS_WORKER") || unit.workRate(false)<=0) return false;
        const CvBuildInfo* info=GC.getBuildInfo((BuildTypes)build);
        if(info->getImprovement()!=NO_IMPROVEMENT) return true;
        const int feature=unit.plot()->getFeatureType();
        return (feature==GC.getInfoTypeForString("FEATURE_FOREST") || feature==GC.getInfoTypeForString("FEATURE_JUNGLE"))
            && info->isFeatureRemove(feature);
    }
    void OnBuildFinished(CvUnit& unit,int build,bool fast)
    {
        CvPlayer& p=GET_PLAYER(unit.getOwner());
        if(GC.getBuildInfo((BuildTypes)build)->getImprovement()==GC.getInfoTypeForString("IMPROVEMENT_ACADEMY")) scientistUsed(unit);
        if(fast)
        {
            Owned* c=get(p,FastMines);
            if(c && c->charges>0) --c->charges;
        }
    }

    bool MilitaryDrill(const CvCity& city)
    {
        Owned* c=state().Find(city.getOwner(),Barracks);
        return c && c->target==city.GetID() && c->aux>0;
    }
    void FinishDrillTurn(const CvCity& city)
    {
        Owned* c=state().Find(city.getOwner(),Barracks);
        if(c && c->target==city.GetID() && c->aux>0 && c->lastTurn!=turn()) {
            --c->aux;
            c->lastTurn=turn();
        }
    }
    static bool militaryUnit(int type)
    {
        const CvUnitEntry* unit=type>=0 ? GC.getUnitInfo((UnitTypes)type) : NULL;
        return unit && (unit->GetCombat()>0 || unit->GetRangedCombat()>0 || unit->GetNukeDamageLevel()>=0);
    }
    bool MayProduce(const CvCity& city,int order,int item)
    {
        return !MilitaryDrill(city) || (order==ORDER_TRAIN && militaryUnit(item));
    }
    int DrillModifier(const CvCity& city,int type)
    {
        return MilitaryDrill(city) && militaryUnit(type) ? val(*state().Find(city.getOwner(),Barracks),"ProductionPercent") : 0;
    }

    bool MayConstruct(const CvCity& city,int b)
    {
        if(b==GC.getInfoTypeForString("BUILDING_PETRA") && state().Find(city.getOwner(),64)) return false;
        Owned* c=get(GET_PLAYER(city.getOwner()),Basics);
        return !c || c->target!=city.GetID() || !isWorldWonderClass(GC.getBuildingInfo((BuildingTypes)b)->GetBuildingClassInfo());
    }
    int BuildingProductionModifier(const CvCity& city,int b)
    {
        CvPlayer& p=GET_PLAYER(city.getOwner());
        BuildingTypes type=(BuildingTypes)b;
        int add=0;
        Owned* c=get(p,LostWonder);
        if(c && isWorldWonderClass(GC.getBuildingInfo(type)->GetBuildingClassInfo())) add+=val(*c,"ProductionPercent");
        c=get(p,Basics);
        if(c && c->target==city.GetID() && ordinary(type)) add+=val(*c,"BuildingPercent");
        c=get(p,Rome);
        const CvCity* cap=p.getCapitalCity();
        if(c && cap && cap!=&city && cap->GetCityBuildings()->GetNumBuilding(type)>0) add+=val(*c,"ProductionPercent");
        return add;
    }
    void OnWonderLost(CvCity& city,int b,int production)
    {
        CvPlayer& p=GET_PLAYER(city.getOwner());
        Owned* c=get(p,LostWonder);
        if(c && isWorldWonderClass(GC.getBuildingInfo((BuildingTypes)b)->GetBuildingClassInfo()))
            p.changeJONSCulture(production*val(*c,"RefundCulturePercent")/100);
    }
    void ApplyCredits(CvCity& city)
    {
        if(!city.isProduction() || city.isProductionProcess()) return;
        CvPlayer& p=GET_PLAYER(city.getOwner());
        BuildingTypes b=city.getProductionBuilding();
        UnitTypes u=city.getProductionUnit();
        bool ord=ordinary(b);
        const CvUnitEntry* unit=u!=NO_UNIT ? GC.getUnitInfo(u) : NULL;
        int cards[]={Tools,SplitCredit,Barracks,Basics,Pandora};
        for(int i=0;i<5;++i)
        {
            Owned* c=get(p,cards[i]);
            if(!c) continue;
            // The toolbox belongs to the current capital, including after capture or relocation.
            if(c->card==Tools && !city.isCapital()) continue;
            std::map<int,int>::iterator cr=c->card==Tools ? c->cityCredits.begin() : c->cityCredits.find(city.GetID());
            if(cr==c->cityCredits.end() || cr->second<=0) continue;
            bool allowed=false;
            switch(c->card)
            {
            case Tools: allowed=true; break;
            case SplitCredit: case Basics: allowed=ord; break;
            case Barracks: allowed=unit && (unit->GetCombat()>0 || unit->GetRangedCombat()>0 || unit->GetNukeDamageLevel()>=0); break;
            case Pandora: allowed=ord || (unit && unit->GetNukeDamageLevel()<0); break;
            }
            if(allowed)
            {
                int gap=100*city.getProductionNeeded()-city.getProductionTimes100();
                int use=std::min(cr->second,std::max(0,gap));
                city.changeProductionTimes100(use);
                cr->second-=use;
            }
        }
    }

    static bool hasQueuedWonder(CvCity& city)
    {
        for(const OrderData* order=city.headOrderQueueNode();order;order=city.nextOrderQueueNode(order))
            if(order->eOrderType==ORDER_CONSTRUCT &&
               isWorldWonderClass(GC.getBuildingInfo((BuildingTypes)order->iData1)->GetBuildingClassInfo())) return true;
        return false;
    }

    bool Implemented(int card)
    {
        switch(card)
        {
        case Winter: case Claims: case Light: case ScoutMap: case Brain:
        case Books: case Meal: case Policy: case Clinic: case Exchange:
        case Growth: case Library: case Settled: case Interest: case Reassign:
        case Settler: case Thinkers: case Founding: case Single: case Poland:
        case Boom: case Persia: case Census: case Scientist:
        case FastMines: case Beacon: case Tools: case SplitCredit:
        case Barracks: case Basics: case LostWonder: case Pandora: case Rome: case Arsenal: return true;
        default: return false;
        }
    }

    // P22: Swordsmen already owned become Legions, keeping experience and promotions. Each Legion is shown on the map.
    static void legions(CvPlayer& p,int card)
    {
        const UnitTypes legion=(UnitTypes)GC.getInfoTypeForString("UNIT_ROMAN_LEGION");
        const int sword=GC.getInfoTypeForString("UNITCLASS_SWORDSMAN");
        std::vector<CvUnit*> old;
        int iter;
        for(CvUnit* u=p.firstUnit(&iter);u;u=p.nextUnit(&iter))
            if(u->getUnitClassType()==sword && u->getUnitType()!=legion && !u->isDelayedDeath()) old.push_back(u);
        int converted=0;
        for(size_t i=0;i<old.size();++i) {
            CvUnit* replacement=p.initUnit(legion,old[i]->getX(),old[i]->getY(),NO_UNITAI,NO_DIRECTION,false);
            if(!replacement) continue;
            replacement->convert(old[i],true);
            old[i]->kill(true);
            ChmEffects::ReportUnit(*replacement,card);
            ++converted;
        }
        if(converted) ChmEffects::ReportReward(p,card,ChmEffects::RewardUnit,converted,legion);
    }

    void Pick(CvPlayer& p,Owned& c,int prize)
    {
        switch(c.card)
        {
        case Winter: case Growth: c.charges=val(c,"Growths"); break;
        case Light: p.ChangeFaith(val(c,"Faith")); break;
        case Brain: science(p,val(c,"Science")); break;
        case Claims: c.charges=val(c,"Claims"); break;
        case FastMines: c.charges=val(c,"Builds"); break;
        case SplitCredit: c.charges=val(c,"Cities"); break;
        case Barracks: case Basics: c.charges=1; break;
        case Rome: c.charges=val(c,"Selections"); legions(p,c.card); break;
        case Arsenal: p.ChangeNumFreePolicies(val(c,"FreePolicies")); break;
        case Pandora: c.aux=prize; c.charges=1; break;
        case Scientist:
            ChmEffects::QueueClass(p,"UNITCLASS_SCIENTIST","PROMOTION_CHM_SCIENTIST");
            break;
        case Beacon: c.charges=val(c,"Beacons"); break;
        case Meal: c.charges=4; c.lastTurn=turn(); break;
        case Interest: c.lastTurn=turn(); break;
        case ScoutMap: case Clinic: case Exchange:
        case Reassign: case Settler: c.charges=1; break;
        case Policy:
            p.changeJONSCulture(val(c,"BaseCulture")+p.getNextPolicyCost()*val(c,"PolicyCostPercent")/100);
            break;
        case Thinkers: science(p,std::max(LastYield(p.GetID(),YIELD_SCIENCE),val(c,"MinScience"))); break;
        case Settled: case Founding:
        {
            if(c.card==Founding) ChmEffects::QueueClass(p,"UNITCLASS_SETTLER");
            std::vector<CvCity*> list=cities(p);
            for(size_t i=0;i<list.size();++i) settlement(p,c,*list[i]);
            break;
        }
        case Poland: p.ChangeNumFreePolicies(val(c,"FreePolicies")); break;
        case Persia:
            p.changeGoldenAgeModifier(val(c,"LengthPercent"));
            GrantGoldenAge(p,c);
            break;
        default: break;
        }
    }

    bool CanUse(CvPlayer& p,const Owned& c,int target,int option)
    {
        if(c.charges<=0) return false;
        switch(c.card)
        {
        case Claims:
        {
            CvPlot* tile=GC.getMap().plotByIndex(target);
            CvCity* cap=p.getCapitalCity();
            return tile && cap && !tile->isWater() && tile->getOwner()==NO_PLAYER &&
                tile->isAdjacentPlayer(p.GetID()) && plotDistance(cap->getX(),cap->getY(),tile->getX(),tile->getY())<=val(c,"Radius");
        }
        case Beacon:
        {
            CvPlot* tile=GC.getMap().plotByIndex(target);
            return tile && tile->getOwner()==NO_PLAYER && tile->getImprovementType()==NO_IMPROVEMENT &&
                !tile->isImpassable() && !seen(c.usedTargets,target) && Cooldown(c)==0;
        }
        case ScoutMap:
        {
            CvUnit* u=target>=0 ? p.getUnit(target):NULL;
            return u && !u->isDelayedDeath() && u->getDomainType()==DOMAIN_LAND;
        }
        case Reassign:
        {
            if(target<0 || !p.getCity(target)) return false;
            std::map<int,int>::const_iterator next=c.cityCredits.find(-1);
            return target!=(next==c.cityCredits.end() ? c.target : next->second);
        }
        case Barracks: return target>=0 && p.getCity(target);
        case Basics: return target>=0 && target!=c.target && p.getCity(target) && !hasQueuedWonder(*p.getCity(target)) && Cooldown(c)==0;
        case Rome:
        {
            CvCity* cap=p.getCapitalCity();
            if(!cap || option<0 || option>=GC.getNumBuildingInfos()) return false;
            BuildingTypes b=(BuildingTypes)option;
            if(!ordinary(b) || (c.aux && c.aux!=option+1)) return false;
            if(!c.aux && cap->GetCityBuildings()->GetNumBuilding(b)==0) return false;
            if(target!=-1) return false;
            int iter;
            for(CvCity* city=p.firstCity(&iter);city;city=p.nextCity(&iter))
                if(city!=cap && !seen(c.usedTargets,city->GetID()) && !city->GetCityBuildings()->GetNumBuilding(b) && city->canConstruct(b)) return true;
            return false;
        }
        case Clinic: return target>=0 && p.getCity(target);
        default: return false;
        }
    }

    bool Use(CvPlayer& p,Owned& c,int target,int option)
    {
        if(!CanUse(p,c,target,option)) return false;
        switch(c.card)
        {
        case Claims:
        {
            CvPlot* tile=GC.getMap().plotByIndex(target);
            p.getCapitalCity()->DoAcquirePlot(tile->getX(),tile->getY());
            break;
        }
        case Beacon:
        {
            CvPlot* tile=GC.getMap().plotByIndex(target);
            c.usedTargets.push_back(target);
            c.lastTurn=turn();
            BeaconSight(*tile,p.GetID(),true);
            tile->setImprovementType(beaconImprovement(),p.GetID());
            break;
        }
        case ScoutMap:
        {
            CvUnit* unit=p.getUnit(target);
            c.target=target;
            unit->setHasPromotion(cartographer(),true);
            // Older saves retained the unpaid balance but no unit ID. Let the
            // player assign it once without repeating the survey or its fee.
            if(c.aux>0) break;
            const int fee=val(c,"Gold"),radius=val(c,"Radius");
            p.GetTreasury()->ChangeGold(fee);
            c.aux=val(c,"MaxGold")-fee;
            for(int i=0;i<GC.getMap().numPlots();++i)
            {
                CvPlot* tile=GC.getMap().plotByIndexUnchecked(i);
                if(plotDistance(unit->getX(),unit->getY(),tile->getX(),tile->getY())<=radius && !tile->isRevealed(p.getTeam()))
                    tile->setRevealed(p.getTeam(),true,false,NO_TEAM,unit);
            }
            break;
        }
        case Reassign:
            if(c.target<0) c.target=target;
            else if(c.target==target) c.cityCredits.erase(-1);
            else { c.cityCredits[-1]=target; c.lastTurn=turn(); }
            return true;
        case Basics: c.target=target; c.lastTurn=turn(); return true; // Moving the bonus frees the previous city for World Wonders.
        case Barracks:
            c.target=target;
            c.aux=val(c,"Turns");
            {
                CvCity* city=p.getCity(target);
                for(int i=city->getOrderQueueLength()-1;i>=0;--i) {
                    const OrderData* order=city->getOrderFromQueue(i);
                    if(!MayProduce(*city,order->eOrderType,order->iData1)) city->popOrder(i,false,i==0);
                }
            }
            break;
        case Rome: {
            c.aux=option+1;
            CvCity* cap=p.getCapitalCity();
            std::vector<CvCity*> receivers;
            int iter;
            for(CvCity* city=p.firstCity(&iter);city;city=p.nextCity(&iter))
                if(city!=cap && !seen(c.usedTargets,city->GetID()) && city->canConstruct((BuildingTypes)option))
                    receivers.push_back(city);
            // The cities held longest receive it, up to the limit.
            std::sort(receivers.begin(),receivers.end(),acquiredOrder);
            for(size_t i=0;i<receivers.size() && (int)i<val(c,"Cities");++i) giveBuilding(*receivers[i],(BuildingTypes)option);
            c.charges=0;
            return true;
        }
        case Clinic: p.getCity(target)->changeDamage(-75); c.target=target; break;
        default: return false;
        }
        --c.charges;
        return true;
    }
}
