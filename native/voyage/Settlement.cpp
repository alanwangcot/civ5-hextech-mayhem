#include "CvGameCoreDLLPCH.h"
#include "CHMVoyage.h"
#include "../poolp/CHMPoolP.h"
#include "CvGameCoreUtils.h"

namespace ChmVoyage {
using ChmEffects::Owned;
using ChmPoolP::held;
using ChmPoolP::type;

static int faith(const CvPlot& center) {
    int count=0;
    const int forest=type("FEATURE_FOREST");
    for(int d=0;d<NUM_DIRECTION_TYPES;++d) {
        const CvPlot* t=plotDirection(center.getX(),center.getY(),(DirectionTypes)d);
        if(t && t->getFeatureType()==forest && t->getImprovementType()==NO_IMPROVEMENT) ++count;
    }
    return count>=3 ? 2 : count>0 ? 1 : 0;
}

bool Eligible(CvPlayer& p,int card) {
    const int civ=p.getCivilizationType();
    if(card==DruidicLore) {
        if(GC.getGame().isOption(GAMEOPTION_NO_RELIGION) || civ==type("CIVILIZATION_CELTS")) return false;
        int it;
        for(const CvCity* c=p.firstCity(&it);c;c=p.nextCity(&it))
            if(faith(*c->plot())) return true;
        if(!p.GetNumCitiesFounded() && !p.getNumCities())
            for(CvUnit* u=p.firstUnit(&it);u;u=p.nextUnit(&it))
                if(u->isFound() && !u->isDelayedDeath() && u->plot() && faith(*u->plot())) return true;
        return false;
    }
    if(card==Voyage)
        return !GC.getGame().getElapsedGameTurns() && !p.GetNumCitiesFounded() && !p.getNumCities();
    if(card==Fathers) return civ!=type("CIVILIZATION_VENICE");
    if(card==LongCount) return civ!=type("CIVILIZATION_MAYA") &&
        GET_TEAM(p.getTeam()).GetTeamTechs()->HasTech((TechTypes)type("TECH_THEOLOGY"));
    return true;
}

int CenterYield(const CvCity& c,int y) {
    return y==YIELD_FAITH && held(c.getOwner(),DruidicLore) ? faith(*c.plot()) : 0;
}

int CityModifier(const CvCity& c,int) {
    if(!held(c.getOwner(),Radius)) return 0;
    const CvCity* cap=GET_PLAYER(c.getOwner()).getCapitalCity();
    if(!cap || cap==&c) return 0;
    return plotDistance(cap->getX(),cap->getY(),c.getX(),c.getY())<=6 ? 15 : -10;
}

int unitProduction(const CvCity& c,int u) {
    return u!=NO_UNIT && held(c.getOwner(),Fathers) &&
        GC.getUnitInfo((UnitTypes)u)->GetUnitClassType()==type("UNITCLASS_SETTLER") ? 30 : 0;
}

// Find the next native calendar boundary, including on month-based calendars.
// getTurnYear uses the actual start year, calendar and game-speed increments.
static int nextDate(int turn) {
    CvGame& game=GC.getGame();
    const int current=Baktun(game.getTurnYear(turn));
    int low=turn,high=turn+1;
    while(Baktun(game.getTurnYear(high))<=current) high=turn+2*(high-turn);
    while(low+1<high) {
        const int mid=low+(high-low)/2;
        if(Baktun(game.getTurnYear(mid))>current) high=mid;
        else low=mid;
    }
    return high;
}

int Date(int player,int index) {
    if(index<0 || index>1) return -1;
    const int first=nextDate(GC.getGame().getGameTurn());
    return index ? nextDate(first) : first;
}

void Pick(CvPlayer& p,Owned& item) {
    switch(item.card) {
    case Voyage: item.charges=1; break;
    case Fathers: item.charges=3; break;
    case LongCount:
        item.lastTurn=nextDate(GC.getGame().getGameTurn());
        break;
    case Patronage: case Corps: item.charges=1; break;
    case Radius: case DruidicLore: p.updateYield(); break;
    }
}

void Turn(CvPlayer& p) {
    Owned* calendar=held(p.GetID(),LongCount);
    if(!calendar) return;
    const int turn=GC.getGame().getGameTurn();
    // The first boundary is also stored by older saves. Recompute from that
    // boundary so reconnects and repeated turn callbacks cannot duplicate awards.
    CvGame& game=GC.getGame();
    const int earned=turn<calendar->lastTurn ? 0 :
        1+Baktun(game.getTurnYear(turn))-Baktun(game.getTurnYear(calendar->lastTurn));
    calendar->charges=std::max(0,earned-(int)calendar->usedTargets.size());
}

void EndTurn(CvPlayer& p) {
    Owned* v=held(p.GetID(),Voyage);
    const int turn=GC.getGame().getGameTurn();
    if(!v || !v->charges || p.getNumCities() || v->lastTurn==turn ||
       v->aux>=ChmEffects::SpeedAmount(10)) return;
    v->lastTurn=turn;
    ++v->aux;
    ChmPoolP::science(p,3);
    p.changeJONSCulture(3);
}

static void worker(CvPlayer& p,CvCity& city,Owned& card) {
    --card.charges;
    const UnitTypes worker=(UnitTypes)ChmEffects::CivilizationUnit(p,"UNITCLASS_WORKER");
    CvUnit* unit=p.initUnit(worker,city.getX(),city.getY());
    if(unit) {
        unit->finishMoves();
        ChmEffects::ReportUnit(*unit,card.card);
        ChmEffects::ReportReward(p,card.card,ChmEffects::RewardUnit,1,worker);
    }
}

void Founded(CvCity& city) {
    CvPlayer& p=GET_PLAYER(city.getOwner());
    Owned* v=held(p.GetID(),Voyage);
    if(v && v->charges && city.isCapital()) {
        city.changePopulation(1,true);
        worker(p,city,*v);
    }
    Owned* settlers=held(p.GetID(),Fathers);
    if(settlers && settlers->charges>0) worker(p,city,*settlers);
}
}
