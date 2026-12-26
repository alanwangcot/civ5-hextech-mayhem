#include "CvGameCoreDLLPCH.h"
#include "PoolPInternal.h"
#include "CvTradeClasses.h"

namespace ChmPoolP {
static bool claimCity(Owned& v,const CvCity& c) {
    int plot=key(c),founded=c.getGameTurnFounded();
    for(size_t i=0;i+1<v.usedTargets.size();i+=2)
        if(v.usedTargets[i]==plot && v.usedTargets[i+1]==founded) return false;
    v.usedTargets.push_back(plot);v.usedTargets.push_back(founded);return true;
}
static TechTypes cheapest(CvPlayer& p,int from,int exclude) {
    TechTypes best=NO_TECH;int least=INT_MAX;
    for(int i=0;i<GC.getNumTechInfos();++i) {
        TechTypes t=(TechTypes)i;
        if(i==exclude || !p.GetPlayerTechs()->CanResearch(t) ||
           (from!=NO_TEAM && !GET_TEAM((TeamTypes)from).GetTeamTechs()->HasTech(t))) continue;
        int cost=p.GetPlayerTechs()->GetResearchCost(t);
        if(cost<least){best=t;least=cost;}
    }
    return best;
}
void capture(CvPlayer& p,CvCity& old) {
    Owned* v=held(p.GetID(),Reverse);
    if(!v || old.getOwner()>=MAX_MAJOR_CIVS || !claimCity(*v,old)) return;
    TechTypes t=cheapest(p,old.getTeam(),NO_TECH);
    if(t!=NO_TECH) GET_TEAM(p.getTeam()).setHasTech(t,true,p.GetID(),true,true);
    else science(p,p.GetScienceTimes100()*2/100);
}
void pillage(CvUnit& u) {
    Owned* v=held(u.getOwner(),Loot);CvPlot* t=u.plot();
    if(!v || !t || t->getOwner()<0 || t->getOwner()>=MAX_MAJOR_CIVS || !GET_TEAM(u.getTeam()).isAtWar(t->getTeam())) return;
    if(v->lastTurn!=GC.getGame().getGameTurn()) {v->lastTurn=GC.getGame().getGameTurn();v->aux=0;}
    if(!v->cityCredits.insert(std::make_pair(t->GetPlotIndex(),1)).second || v->aux>=3) return;
    ++v->aux;
    CvPlayer& p=GET_PLAYER(u.getOwner());int n=speed(8)*(1+p.GetCurrentEra());p.changeJONSCulture(n);science(p,n);
}
static void recordSight(CvPlayer& p,Owned& v,CvCity& c) {
    if(!claimCity(v,c)) return;
    int& counted=v.cityCredits[c.getOwner()];
    const int citizens=std::min(6-counted,c.getPopulation());
    if(citizens<=0) return;
    counted+=citizens;
    int n=citizens*speed(5);p.changeJONSCulture(n);science(p,n);
}
void checkSight(CvPlot& plot,int team) {
    CvCity* c=plot.getPlotCity();if(!c || c->getTeam()==team || c->getOwner()>=MAX_MAJOR_CIVS) return;
    for(int i=0;i<MAX_MAJOR_CIVS;++i) {
        Owned* v=held(i,FieldTrip);if(!v) continue;CvPlayer& p=GET_PLAYER((PlayerTypes)i);if(p.getTeam()!=team) continue;
        int it;for(CvUnit* u=p.firstUnit(&it);u;u=p.nextUnit(&it)) {
            if(u->plot() && u->plot()->canSeePlot(&plot,p.getTeam(),u->visibilityRange(),u->getFacingDirection(true))) {recordSight(p,*v,*c);break;}
        }
    }
}
void sight(CvPlayer& p) {
    if(!has(p.GetID(),FieldTrip)) return;
    for(int id=0;id<MAX_MAJOR_CIVS;++id) {
        CvPlayer& other=GET_PLAYER((PlayerTypes)id);if(!other.isAlive() || other.getTeam()==p.getTeam()) continue;
        int it;for(CvCity* c=other.firstCity(&it);c;c=other.nextCity(&it))
            if(c->plot()->isVisible(p.getTeam())) checkSight(*c->plot(),p.getTeam());
    }
}
void moved(CvUnit& u) {
    Owned* v=held(u.getOwner(),FieldTrip);
    if(!v || !u.plot() || u.isDelayedDeath()) return;
    for(int id=0;id<MAX_MAJOR_CIVS;++id) {
        CvPlayer& other=GET_PLAYER((PlayerTypes)id);if(!other.isAlive() || other.getTeam()==u.getTeam()) continue;
        int it;
        for(CvCity* c=other.firstCity(&it);c;c=other.nextCity(&it))
            if(c->plot()->isVisible(u.getTeam()) && u.plot()->canSeePlot(c->plot(),u.getTeam(),u.visibilityRange(),u.getFacingDirection(true)))
                recordSight(GET_PLAYER(u.getOwner()),*v,*c);
    }
}
void turn(CvPlayer& p) {
    capital(p);
    if(has(p.GetID(),Arts)) {
        int it,n=0;for(CvCity* c=p.firstCity(&it);c;c=p.nextCity(&it)) n+=barracksCount(*c);
        if(n) p.changeCombatExperience(n);
    }
    if(has(p.GetID(),RedInk)) {
        int last=(int)p.GetTreasury()->AverageIncome(1);
        if(last<0) p.GetTreasury()->ChangeGold(std::min(50,-last));else science(p,std::min(50,last/2));
    }
    if(has(p.GetID(),NightSchool)) {
        TechTypes current=p.GetPlayerTechs()->GetCurrentResearch();
        if(current!=NO_TECH) {
            TechTypes other=cheapest(p,NO_TEAM,current);if(other==NO_TECH) other=current;
            GET_TEAM(p.getTeam()).GetTeamTechs()->ChangeResearchProgressTimes100(other,p.GetScienceTimes100()*20/100,p.GetID());
        }
    }
    Owned* cannon=held(p.GetID(),Cannon);
    if(cannon) {
        for(std::map<int,int>::iterator it=cannon->cityCredits.begin();it!=cannon->cityCredits.end();++it) {
            CvCity* c=GC.getMap().plotByIndex(it->first)->getPlotCity();
            if(c && c->getOwner()==p.GetID()) c->changeDamage(-it->second);
        }
        cannon->cityCredits.clear();
    }
    sight(p);
}
int trade(const TradeConnection& route,bool origin,int y,int base) {
    CvPlayer& p=GET_PLAYER(route.m_eOriginOwner);
    if(origin && (y==YIELD_GOLD || y==YIELD_SCIENCE) && route.m_eConnectionType==TRADE_CONNECTION_INTERNATIONAL) {
        Owned* v=held(p.GetID(),Mileage);
        if(v && !v->cityCredits.count(route.m_iID))
            return base+100*std::min(8,plotDistance(route.m_iOriginX,route.m_iOriginY,route.m_iDestX,route.m_iDestY)/2);
    }
    if(!origin && has(p.GetID(),Freight) && route.m_eOriginOwner==route.m_eDestOwner) {
        int native=route.m_eConnectionType==TRADE_CONNECTION_FOOD?YIELD_FOOD:
            route.m_eConnectionType==TRADE_CONNECTION_PRODUCTION?YIELD_PRODUCTION:-1;
        if((native==YIELD_FOOD && y==YIELD_PRODUCTION) || (native==YIELD_PRODUCTION && y==YIELD_FOOD))
            return base+p.GetTrade()->GetTradeConnectionValueTimes100(route,(YieldTypes)native,false)/2;
    }
    return base;
}
bool barracksGuard(const CvUnit& u) {
    return u.getDomainType()==DOMAIN_LAND && u.IsCombatUnit() && u.getUnitCombatType()!=type("UNITCOMBAT_RECON");
}
void refreshGarrisons(const CvUnit& u,const CvPlot* from,const CvPlot* to) {
    if(!has(u.getOwner(),BarracksTown) || !barracksGuard(u)) return;
    CvPlayer& p=GET_PLAYER(u.getOwner());int it;
    for(CvCity* c=p.firstCity(&it);c;c=p.nextCity(&it)) {
        CvPlot* center=c->plot();
        // A spawn or death has one null endpoint. Movement within range keeps the same count.
        if((from && distance(*from,*center)==1)!=(to && distance(*to,*center)==1))
            center->updateYield();
    }
}
void refreshNeighbors(const CvPlot& t) {
    for(int i=0;i<6;++i) {CvPlot* x=plotDirection(t.getX(),t.getY(),(DirectionTypes)i);
        if(x && has(x->getOwner(),Zoning)) x->updateYield();}
}
}
