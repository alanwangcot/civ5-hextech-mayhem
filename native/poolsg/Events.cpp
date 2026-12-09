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
