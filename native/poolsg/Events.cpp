#include "CvGameCoreDLLPCH.h"
#include "Internal.h"
namespace ChmPoolSG
{
    void Building(CvCity& c,int b) {
        if(b==NO_BUILDING)return;
        CvPlayer& p=GET_PLAYER(c.getOwner());int id=p.GetID();
        CvBuildingEntry* info=GC.getBuildingInfo((BuildingTypes)b);
        if(isWorldWonderClass(info->GetBuildingClassInfo()))for(int i=0;i<MAX_MAJOR_CIVS;++i){
            CvPlayer& o=GET_PLAYER((PlayerTypes)i);if(o.isAlive() && Has(i,News))o.changeJONSCulture(amount(25));}
        Owned* s=held(id,Archive);if(s && s->charges && isNationalWonderClass(info->GetBuildingClassInfo())){s->charges=0;science(p,amount(30));}
        s=held(id,Library);if(s && info->GetBuildingClassType()==type("BUILDINGCLASS_LIBRARY") && cityFirst(*s,c))science(p,amount(20));
        if(!organic(c,b))return;
        if(Has(id,Ribbon))cash(p,std::max(amount(5),std::min(c.getPopulation(),amount(15))));
        s=held(id,Banquet);if(s && cityFirst(*s,c))c.changeFood(amount(18));
        s=held(id,Welcome);if(s && cityFirst(*s,c)){cash(p,amount(12));p.changeJONSCulture(amount(12));}
    }
    void Trained(CvCity& c,CvUnit* u) {
        if(!u)return;CvPlayer& p=GET_PLAYER(c.getOwner());int id=p.GetID();
        if(Has(id,Lunch) && u->getUnitClassType()==type("UNITCLASS_SETTLER"))c.changeFood(amount(15));
        if(!isMilitary(*u))return;
        Owned* s=held(id,Collection);if(s && first(*s,u->getUnitClassType()))p.changeJONSCulture(amount(8));
        s=held(id,FirstPromote);if(s && cityFirst(*s,c)){s->usedTargets.push_back(u->GetID());u->testPromotionReady();}
        if(!landArmy(*u))return;
        s=held(id,Medic);if(s && s->charges && c.isCapital()){--s->charges;u->setHasPromotion((PromotionTypes)type("PROMOTION_MEDIC"),true);u->changeExperience(10);}
        CvUnit* g=c.GetGarrisonedUnit();if(g && g!=u && Has(id,Mentor)){u->changeExperience(6);g->changeExperience(2);}
    }
    bool FreePromotion(CvUnit& u,bool consume) {
        Owned* s=held(u.getOwner(),FirstPromote);if(!s)return false;
        std::vector<int>::iterator it=std::find(s->usedTargets.begin(),s->usedTargets.end(),u.GetID());
        if(it==s->usedTargets.end())return false;
        if(consume)s->usedTargets.erase(it);return true;
    }
    void Promotion(CvUnit& u,bool heal) {
        CvPlayer& p=GET_PLAYER(u.getOwner());
        if(Has(p.GetID(),PromotionHeal) && !heal)u.changeDamage(-50);
        Owned* s=held(p.GetID(),Lessons);
        if(s && isMilitary(u) && first(*s,u.GetID()))science(p,amount(6));
    }
    void Upgraded(CvUnit& u) {
        if(Has(u.getOwner(),Upgrade))GET_PLAYER(u.getOwner()).changeJONSCulture(std::min(amount(15),amount(3)*u.getLevel()));
        Spent(GET_PLAYER(u.getOwner()));
    }
    void Founded(CvCity& c) {
        CvPlayer& p=GET_PLAYER(c.getOwner());if(Has(p.GetID(),NewCity)) {
            ChmCities::GrantProduction(c,amount(15));CvCity* cap=p.getCapitalCity();
            if(cap && cap!=&c)c.changeFoodTimes100(cap->getFoodTimes100()/2);
        }
    }
    void Border(CvCity& c) {if(Has(c.getOwner(),Stamps))cash(GET_PLAYER(c.getOwner()),amount(7));}
    void BoughtPlot(CvCity& c) {
        Spent(GET_PLAYER(c.getOwner()));Owned* s=held(c.getOwner(),LandDeal);
        if(s && cityFirst(*s,c)){CvPlot* pl=c.GetNextBuyablePlot();if(pl && !pl->isOwned())c.DoAcquirePlot(pl->getX(),pl->getY());}
    }
    void Growth(CvCity& c) {
        CvPlayer& p=GET_PLAYER(c.getOwner());
        if(Has(p.GetID(),Child) && smallest(p,false)==&c){c.changeFood(amount(10));c.ChangeJONSCultureStored(amount(10));p.changeJONSCulture(amount(10));}
    }
    void Pillaged(CvUnit& u,CvPlot& pl) {
        if(pl.getOwner()==NO_PLAYER || !GET_TEAM(u.getTeam()).isAtWar(pl.getTeam()) || pl.getImprovementType()==NO_IMPROVEMENT || pl.IsImprovementPillaged())return;
        CvPlayer& att=GET_PLAYER(u.getOwner());CvPlayer& victim=GET_PLAYER(pl.getOwner());
        if(Has(att.GetID(),Salvage))cash(att,amount(3)+GC.getGame().getJonRandNum(amount(12)-amount(3)+1,"CHM scrap metal"));
        if(Has(victim.GetID(),Insurance)){cash(victim,amount(8));CvCity* c=ChmSilverGold::nearest(victim,pl,NULL);if(c)ChmCities::GrantProduction(*c,amount(8));}
    }
    void Improved(CvUnit& u,CvPlot& pl) {
        CvPlayer& p=GET_PLAYER(u.getOwner());Owned* s=held(p.GetID(),Worker);
        if(!s || u.getUnitClassType()!=type("UNITCLASS_WORKER") || !first(*s,pl.GetPlotIndex()))return;
        science(p,amount(6));CvCity* c=pl.getWorkingCity();
        if(!c || c->getOwner()!=p.GetID() || !c->GetCityCitizens()->IsWorkingPlot(&pl))c=ChmSilverGold::nearest(p,pl,NULL);
        if(c)c->changeFood(amount(6));else s->aux+=amount(6);
    }
    // G134 pays 150% of BNW's Forest chop at this plot to the city that receives
    // the chop Production, provided that city belongs to the builder.
    static int chopBonus(const CvPlot& pl,int player,const CvCity* city) {
        if(!city || city->getOwner()!=player || !Has(player,Chop))return 0;
        const CvPlayer& p=GET_PLAYER((PlayerTypes)player);
        int n=p.GetAllFeatureProduction()>0?p.GetAllFeatureProduction():
            GC.getBuildInfo((BuildTypes)type("BUILD_REMOVE_FOREST"))->getFeatureProduction(type("FEATURE_FOREST"));
        n-=std::max(0,plotDistance(pl.getX(),pl.getY(),city->getX(),city->getY())-2)*5;
        n=n*std::max(0,p.getFeatureProductionModifier()+100)/100;
        n=n*GC.getGame().getGameSpeedInfo().getFeatureProductionPercent()/100;
        if(pl.getTeam()!=p.getTeam())n=n*GC.getDIFFERENT_TEAM_FEATURE_PRODUCTION_PERCENT()/100;
        return std::max(0,n)*3/2;
    }
    // The technology of the standard build that improves this resource, e.g. Trapping for Deer.
    static int improveTech(int resource) {
        for(int b=0;b<GC.getNumBuildInfos();++b) {
            const CvBuildInfo* build=GC.getBuildInfo((BuildTypes)b);
            const int improvement=build ? build->getImprovement() : NO_IMPROVEMENT;
            if(improvement==NO_IMPROVEMENT)continue;
            const CvImprovementEntry* info=GC.getImprovementInfo((ImprovementTypes)improvement);
            if(info && !info->IsSpecificCivRequired() && info->IsImprovementResourceTrade(resource))return build->getTechPrereq();
        }
        return NO_TECH;
    }
    static bool foodResource(int resource) {
        return resource==type("RESOURCE_SHEEP") || resource==type("RESOURCE_WHEAT") || resource==type("RESOURCE_BANANA");
    }
    bool ResourceBuild(int build) {return build==type("BUILD_CHM_REMOVE_RESOURCE");}
    bool CanRemoveResource(const CvPlot& pl,int player) {
        const TeamTypes team=GET_PLAYER((PlayerTypes)player).getTeam();
        const ResourceTypes r=pl.getResourceType(team);
        if(!Has(player,Chop) || r==NO_RESOURCE || pl.isWater() || pl.isCity() || (pl.isOwned() && pl.getOwner()!=player) ||
           GC.getResourceInfo(r)->getResourceUsage()!=RESOURCEUSAGE_BONUS)return false;
        const int tech=improveTech(r);
        return tech==NO_TECH || GET_TEAM(team).GetTeamTechs()->HasTech((TechTypes)tech);
    }
    int FeatureTime(const CvPlot& pl,int build,int player,int time) {
        const int feature=pl.getFeatureType();
        if((feature!=type("FEATURE_JUNGLE") && feature!=type("FEATURE_MARSH")) || !Has(player,Chop) ||
           !GC.getBuildInfo((BuildTypes)build)->isFeatureRemove(feature))return time;
        return std::min(time,GC.getBuildInfo((BuildTypes)type("BUILD_REMOVE_FOREST"))->getFeatureTime(type("FEATURE_FOREST")));
    }
    int ClearProduction(const CvPlot& pl,int build,int player,const CvCity* city,int production) {
        const int feature=pl.getFeatureType(),bonus=chopBonus(pl,player,city);
        if(!bonus || !GC.getBuildInfo((BuildTypes)build)->isFeatureRemove(feature))return production;
        return feature==type("FEATURE_FOREST")?bonus:feature==type("FEATURE_JUNGLE")?bonus/2:production;
    }
    void ClearFood(const CvPlot& pl,int player,CvCity* city) {
        const int feature=pl.getFeatureType(),bonus=chopBonus(pl,player,city);
        if(bonus && feature==type("FEATURE_JUNGLE"))city->changeFood(bonus-bonus/2);
        else if(bonus && feature==type("FEATURE_MARSH"))city->changeFood(bonus);
    }
    // A removed resource pays 20 Food (Sheep, Wheat, Bananas) or 20 Production, plus 10 turns of
    // every yield the plot loses, in that yield. Amounts are at Quick; unclaimed land pays half.
    void RemoveResource(CvPlot& pl,int build,int player) {
        if(!ResourceBuild(build))return;
        const TeamTypes team=GET_PLAYER((PlayerTypes)player).getTeam();
        CvCity* city=pl.getWorkingCity();
        if(!city)city=GC.getMap().findCity(pl.getX(),pl.getY(),NO_PLAYER,team,false);
        const int base=foodResource(pl.getResourceType())?YIELD_FOOD:YIELD_PRODUCTION;
        int before[NUM_YIELD_TYPES];
        for(int y=0;y<NUM_YIELD_TYPES;++y)before[y]=pl.getYield((YieldTypes)y);
        // Unlink first, as a razed city does, so the linked city stops counting the resource
        // toward Stone Works and Stables.
        pl.SetResourceLinkedCity(NULL);
        pl.setResourceType(NO_RESOURCE,0);
        // Pastures, Camps, Plantations and Quarries need the resource. A Farm on Wheat stays.
        const ImprovementTypes improvement=pl.getImprovementType();
        if(improvement!=NO_IMPROVEMENT && !pl.canHaveImprovement(improvement,team))pl.setImprovementType(NO_IMPROVEMENT);
        if(!city || city->getOwner()!=player || !Has(player,Chop))return;
        CvPlayer& p=GET_PLAYER((PlayerTypes)player);
        const int share=pl.getTeam()==team?100:50;
        for(int y=0;y<NUM_YIELD_TYPES;++y) {
            const int n=(std::max(0,before[y]-pl.getYield((YieldTypes)y))*amount(10)+(y==base?amount(20):0))*share/100;
            if(n<=0)continue;
            switch(y) {
            case YIELD_FOOD:city->changeFood(n);break;
            case YIELD_PRODUCTION:city->changeFeatureProduction(n);break;
            case YIELD_GOLD:cash(p,n);break;
            case YIELD_SCIENCE:science(p,n);break;
            case YIELD_CULTURE:p.changeJONSCulture(n);break;
            case YIELD_FAITH:p.ChangeFaith(n);break;
            }
        }
    }
    void Moved(CvUnit& u) {
        Owned* s=held(u.getOwner(),CityHeal);if(!s || !landArmy(u) || !u.plot() || !u.plot()->isCity() ||
                u.plot()->getOwner()!=u.getOwner() || !u.getDamage())return;
        int plot=u.plot()->GetPlotIndex(),founded=u.plot()->getPlotCity()->getGameTurnFounded();
        for(size_t i=0;i+2<s->usedTargets.size();i+=3)if(s->usedTargets[i]==u.GetID() && s->usedTargets[i+1]==plot && s->usedTargets[i+2]==founded)return;
        s->usedTargets.push_back(u.GetID());s->usedTargets.push_back(plot);s->usedTargets.push_back(founded);u.changeDamage(-35);
    }
    void Scrap(CvUnit& u) {
        Owned* s=held(u.getOwner(),Swords);
        if(!s || !landArmy(u) || !u.plot() || u.plot()->getOwner()!=u.getOwner())return;
        CvCity* c=u.plot()->getPlotCity();
        if(c && s->cityCredits[c->GetID()]!=now()+1){s->cityCredits[c->GetID()]=now()+1;ChmCities::GrantProduction(*c,std::max(0,u.getUnitInfo().GetProductionCost()/2));}
    }
    void SpawnGreat(CvCity& c,int specialist) {
        if(Has(c.getOwner(),Office)){c.ChangeJONSCultureStored(amount(30));GET_PLAYER(c.getOwner()).changeJONSCulture(amount(30));}
        if(!Has(c.getOwner(),Joint))return;
        const int specs[]={type("SPECIALIST_SCIENTIST"),type("SPECIALIST_ENGINEER"),type("SPECIALIST_MERCHANT")};
        if(specialist!=specs[0] && specialist!=specs[1] && specialist!=specs[2])return;
        for(int i=0;i<3;++i)if(specs[i]!=specialist)c.GetCityCitizens()->ChangeSpecialistGreatPersonProgressTimes100((SpecialistTypes)specs[i],100*amount(30));
    }
    void Tech(CvPlayer& p,int tech) {
        Owned* focus=held(p.GetID(),PalaceFocus);if(focus)focus->charges=1;
        if(!Has(p.GetID(),Footnote))return;
        CvTeamTechs* tt=GET_TEAM(p.getTeam()).GetTeamTechs();
        int add=8*p.GetPlayerTechs()->GetResearchCost((TechTypes)tech)/100;
        for(int i=0;i<GC.getNumTechInfos();++i){TechTypes t=(TechTypes)i;
            if(!p.GetPlayerTechs()->CanResearch(t) || tt->HasTech(t))continue;
            CvTechEntry* e=GC.getTechInfo(t);bool required=false,otherOr=false,ourOr=false;
            for(int j=0;j<GC.getNUM_AND_TECH_PREREQS();++j)if(e->GetPrereqAndTechs(j)==tech)required=true;
            for(int j=0;j<GC.getNUM_OR_TECH_PREREQS();++j){int k=e->GetPrereqOrTechs(j);if(k==tech)ourOr=true;else if(k!=NO_TECH && tt->HasTech((TechTypes)k))otherOr=true;}
            if(required || (ourOr && !otherOr)){int q=std::min(add,p.GetPlayerTechs()->GetResearchCost(t)-tt->GetResearchProgress(t)-1);if(q>0)tt->ChangeResearchProgress(t,q,p.GetID());}}
    }
    void Adopted(CvPlayer& p){Owned* s=held(p.GetID(),PalaceFocus);if(s)s->charges=1;}
    void Spent(CvPlayer& p){Owned* s=held(p.GetID(),SaveGold);if(s)s->lastTurn=now();}
    // S123 Fox Apostles. The unit is a Longswordsman with a Missionary's FaithCost, charges and
    // strength, so BNW prices it and fills its religion like a Missionary bought in that city.
    bool Apostle(int unit) {return unit!=NO_UNIT && unit==type("UNIT_CHM_FOX_APOSTLE");}
    static int sword(const CvPlayer& p) {return p.getCivilizationInfo().getCivilizationUnits(type("UNITCLASS_LONGSWORDSMAN"));}
    int ApostleGold(CvCity& c) {
        const int unit=sword(GET_PLAYER(c.getOwner())),step=GC.getGOLD_PURCHASE_VISIBLE_DIVISOR();
        return unit==NO_UNIT ? -1 : c.GetPurchaseCost((UnitTypes)unit)/2/step*step;
    }
    bool CanBuyApostle(CvCity& c,int yield,bool testCost,bool testTrainable) {
        CvPlayer& p=GET_PLAYER(c.getOwner());
        if(yield!=YIELD_FAITH || !Has(p.GetID(),Apostles) ||
           !c.canTrain((UnitTypes)type("UNIT_CHM_FOX_APOSTLE"),false,!testTrainable,true,true)) return false;
        const int gold=ApostleGold(c);
        return gold>0 && (!testCost || p.GetTreasury()->GetGold()>=gold);
    }
    void PayApostle(CvCity& c) {CvPlayer& p=GET_PLAYER(c.getOwner());p.GetTreasury()->ChangeGold(-ApostleGold(c));Spent(p);}
    // Upgrades cost what a Longswordsman's would.
    int UpgradeFrom(const CvPlayer& p,int unit) {return Apostle(unit) ? sword(p) : unit;}
    // A Fox Apostle outlives its preaching: after its last spread, or when rival territory wears
    // its religious strength away, it keeps fighting without a religion.
    static void stopPreaching(CvUnit& u) {
        CvUnitReligion* r=u.GetReligionData();
        r->SetReligion(NO_RELIGION);r->SetSpreadsLeft(0);r->SetReligiousStrength(0);
    }
    bool ApostleSpent(CvUnit& u) {if(!Apostle(u.getUnitType()))return false;stopPreaching(u);return true;}
    bool ApostleAttrition(CvUnit& u,int lossPercent) {
        if(!Apostle(u.getUnitType()))return false;
        CvUnitReligion* r=u.GetReligionData();
        if(r->GetReligion()<=RELIGION_PANTHEON)return true;
        const int left=r->GetReligiousStrength()-u.getUnitInfo().GetReligiousStrength()*lossPercent/100;
        if(left>0)r->SetReligiousStrength(left);else stopPreaching(u);
        return true;
    }
    // Like a Missionary, a Fox Apostle may enter any civilization's territory. When war breaks out,
    // BNW ejects units that lose their right of entry before the war starts; the apostle's right to
    // the two warring teams' land is suspended for that ejection, so it leaves like other soldiers.
    static int bumpTeams[2]={NO_TEAM,NO_TEAM};
    void WarBump(int team,int other){bumpTeams[0]=team;bumpTeams[1]=other;}
    bool ApostleEntry(const CvUnit& u,int team) {
        if(!Apostle(u.getUnitType()))return false;
        const int mine=u.getTeam();
        return !((mine==bumpTeams[0] && team==bumpTeams[1]) || (mine==bumpTeams[1] && team==bumpTeams[0]));
    }
    void EndTurn(CvPlayer& p) {
        Owned* s=held(p.GetID(),SaveGold);CvCity* cap=p.getCapitalCity();
        if(s && cap && s->lastTurn!=now() && s->aux!=now()+1){s->aux=now()+1;ChmCities::GrantProduction(*cap,std::min(15,3*p.getNumCities()));}
        s=held(p.GetID(),Masters);if(cap && s && s->target>=1 && s->target<=3){
            int jobs[]={type("SPECIALIST_SCIENTIST"),type("SPECIALIST_ENGINEER"),type("SPECIALIST_MERCHANT")};
            cap->GetCityCitizens()->ChangeSpecialistGreatPersonProgressTimes100((SpecialistTypes)jobs[s->target-1],200);}
    }
    void TileSight(CvPlot& pl,int owner,bool add) {
        if(owner==NO_PLAYER || !Has(owner,Watch))return;
        CvPlayer& p=GET_PLAYER((PlayerTypes)owner);
        const int range=GC.getPLOT_VISIBILITY_RANGE();
        pl.changeAdjacentSight(p.getTeam(),range,!add,NO_INVISIBLE,NO_DIRECTION,false);
        pl.changeAdjacentSight(p.getTeam(),range+1,add,NO_INVISIBLE,NO_DIRECTION,false);
    }
    static void contactCulture(CvPlayer& p,int n,Owned& source) {
        p.changeJONSCulture(n);CvCity* c=p.getCapitalCity();
        if(c)c->ChangeJONSCultureStored(n);
        else source.cityCredits[-1-(int)p.GetID()]+=n;
    }
    void updateContacts(CvPlayer& p) {
        Owned* e=held(p.GetID(),Postcards);Owned* m=held(p.GetID(),Meet);
        if(!e && !m)return;
        for(int i=0;i<MAX_MAJOR_CIVS;++i){CvPlayer& o=GET_PLAYER((PlayerTypes)i);if(!o.isAlive() || o.getTeam()==p.getTeam())continue;
            if(e && GET_TEAM(p.getTeam()).HasEmbassyAtTeam(o.getTeam()) && first(*e,i))science(p,amount(18));
            if(m && GET_TEAM(p.getTeam()).isHasMet(o.getTeam()) && first(*m,i)){
                cash(p,amount(20));cash(o,amount(20));contactCulture(p,amount(15),*m);contactCulture(o,amount(15),*m);}
        }
    }
    void Embassy(int t) {for(int i=0;i<MAX_MAJOR_CIVS;++i){CvPlayer& p=GET_PLAYER((PlayerTypes)i);if(p.isAlive() && p.getTeam()==t)updateContacts(p);}}
    void Met(int a,int b){Embassy(a);Embassy(b);}
    void Peace(int a,int b) {
        if(a>=MAX_MAJOR_CIVS || b>=MAX_MAJOR_CIVS || a==b)return;
        for(int i=0;i<MAX_MAJOR_CIVS;++i){CvPlayer& p=GET_PLAYER((PlayerTypes)i);if(!p.isAlive() || (p.getTeam()!=a && p.getTeam()!=b))continue;
            Owned* s=held(i,PeaceTreaty);int other=p.getTeam()==a?b:a;if(!s || !first(*s,other))continue;
            int it;for(CvCity* c=p.firstCity(&it);c;c=p.nextCity(&it))c->changeDamage(-50);
            contactCulture(p,amount(40),*s);}
    }
    void DraftLocked(int player,int round,int slots) {
        Owned* s=held(player,DraftGold);if(!s || !first(*s,round))return;
        const int scheduled=GC.getGame().GetChmEngine().draft().turnOf(round);
        cash(GET_PLAYER((PlayerTypes)player),slots*(amount(30)+scheduled/2));
    }
    int EspionageTurns(int owner,int turns){return Has(owner,Brief)?std::max(1,turns-2):turns;}
    void Congress(int player,int votes){if(Has(player,Delegates))GET_PLAYER((PlayerTypes)player).changeJONSCulture(std::min(amount(96),votes*amount(12)));}
}
