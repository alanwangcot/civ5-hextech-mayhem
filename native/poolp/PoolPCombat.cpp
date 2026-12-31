#include "CvGameCoreDLLPCH.h"
#include "PoolPInternal.h"
#include "../units/CHMUnits.h"
#include "CvUnitCombat.h"

namespace ChmPoolP {
static bool land(const CvUnit& u) {return u.getDomainType()==DOMAIN_LAND && u.IsCombatUnit();}
static bool melee(const CvUnit& u) {return land(u) && !u.isRanged() && !u.isEmbarked();}
static bool major(int p) {return p>=0 && p<MAX_MAJOR_CIVS;}
static bool beside(const CvPlot& plot,const CvUnit& unit) {return distance(plot,*unit.plot())==1;}
static bool seen(const Owned& v,int id) {return std::find(v.usedTargets.begin(),v.usedTargets.end(),id)!=v.usedTargets.end();}
static void newTurn(Owned& v) {
    int turn=GC.getGame().getGameTurn();
    if(v.lastTurn!=turn) {v.lastTurn=turn;v.cityCredits.clear();}
}
void unitGrants(CvPlayer& p,Owned& v) {
    if(v.card==Packs) {
        int t=ChmUnits::Infantry(p);ChmEffects::QueueReward(p,v.card,t);ChmEffects::QueueReward(p,v.card,t);return;
    }
    int strength=-1,unit=-1;
    for(int i=0;i<GC.getNumUnitClassInfos();++i) {
        int candidate=p.getCivilizationInfo().getCivilizationUnits((UnitClassTypes)i);
        if(candidate<0) continue;
        CvUnitEntry* info=GC.getUnitInfo((UnitTypes)candidate);
        int score=info->GetRangedCombat();
        if(info->GetDomainType()!=DOMAIN_LAND || info->GetProductionCost()<=0 || info->GetNukeDamageLevel()>=0 || score<=strength || score<=0) continue;
        {
            if(info->GetUnitCombatType()!=type("UNITCOMBAT_SIEGE")) continue;
            bool strategic=false;for(int r=0;r<GC.getNumResourceInfos();++r)
                if(info->GetResourceQuantityRequirement((ResourceTypes)r)>0) strategic=true;
            if(strategic) continue;
            int it;bool available=false;for(CvCity* c=p.firstCity(&it);c;c=p.nextCity(&it))
                if(c->canTrain((UnitTypes)candidate)) {available=true;break;}
            if(!available) continue;
        }
        unit=candidate;strength=score;
    }
    if(unit<0) unit=ChmEffects::CivilizationUnit(p,v.card==Fire?"UNITCLASS_CATAPULT":"UNITCLASS_ARCHER");
    ChmEffects::QueueReward(p,v.card,unit);
}
// Both the Palace and combat use the same permanent tally. Older saves can
// already contain five wins, so the payout itself also observes the new cap.
int honoursBonus(int player) {
    const Owned* card=held(player,Honours);
    return card ? 5*std::min(HonoursLimit,(int)card->usedTargets.size()) : 0;
}
// The active card lists the same unit types that govern the next award.
// Old saves only recorded the class. Credit the holder's native unit in that class.
int honouredType(int player,int slot) {
    const Owned* card=held(player,Honours);
    if(!card || slot<0 || slot>=HonoursLimit || slot>=(int)card->usedTargets.size()) return NO_UNIT;
    const int id=card->usedTargets[slot];
    if(card->aux) return id;
    return GET_PLAYER((PlayerTypes)player).getCivilizationInfo().getCivilizationUnits((UnitClassTypes)id);
}
int combatBonus(const CvUnit& u,const CvPlot* site,bool defense, ChmCombat::Rows* rows, bool ranged) {
    if(!land(u)) return 0;
    const int p=u.getOwner();
    int n=ChmCombat::bonus(rows,Honours,honoursBonus(p));
    // P76 helps in every defense and in melee attacks, but never a unit that shoots.
    if((defense || !ranged) && has(p,LastStand)) {
        const int hp=u.GetCurrHitPoints()*100,full=u.GetMaxHitPoints();
        n+=ChmCombat::bonus(rows,LastStand,hp<33*full?25:hp<50*full?15:0);
    }
    if(!site) site=u.plot();if(!site) return n;
    if(has(p,HomeField) && site->getOwner()==p) {
        const bool road=defense && site->getRouteType()!=NO_ROUTE && !site->IsRoutePillaged();
        n+=ChmCombat::bonus(rows,HomeField,road?35:25);
    }
    if(has(p,Formation) && (u.getUnitCombatType()==type("UNITCOMBAT_MELEE") || u.getUnitCombatType()==type("UNITCOMBAT_GUN"))) {
        int adjacent=0;
        for(int d=0;d<6;++d) {CvPlot* t=plotDirection(site->getX(),site->getY(),(DirectionTypes)d);if(!t) continue;
            for(int i=0;i<t->getNumUnits();++i) {CvUnit* x=t->getUnitByIndex(i);
                if(x && x!=&u && x->getOwner()==p && x->getUnitClassType()==u.getUnitClassType() && !x->isDelayedDeath()) ++adjacent;}
        }
        n+=ChmCombat::bonus(rows,Formation,15*std::min(3,adjacent));
    }
    return n;
}
bool doubleFlanking(const CvUnit& u) {
    return u.getDomainType()==DOMAIN_LAND && !u.isRanged() && has(u.getOwner(),Packs);
}
int fortifiedDamage(const CvUnit* u,int damage, ChmCombat::Rows* rows) {
    if(!u || u->getDomainType()!=DOMAIN_LAND || u->getFortifyTurns()<GC.getMAX_FORTIFY_TURNS() || !has(u->getOwner(),Fortify))
        return damage;
    const int modifier=ChmCombat::bonus(rows,Fortify,-25,"received");
    return std::max(1,damage*(100+modifier)/100);
}
bool noRetaliation(const CvUnit& a,const CvUnit& d) {
    if(!has(a.getOwner(),Arms) || !melee(a) || !d.IsCombatUnit()) return false;
    for(int dir=0;dir<6;++dir) {
        CvPlot* t=plotDirection(a.getX(),a.getY(),(DirectionTypes)dir);if(!t) continue;
        for(int i=0;i<t->getNumUnits();++i) {CvUnit* x=t->getUnitByIndex(i);
            if(x && x->getOwner()==a.getOwner() && land(*x) && x->isRanged() && !x->isDelayedDeath()) return true;}
    }
    return false;
}
int cityDamage(const CvUnit& a,const CvCity& d,int base, ChmCombat::Rows* rows) {
    if(melee(a)) {
        Owned* ram=held(a.getOwner(),Ram);
        if(ram && (ram->lastTurn!=GC.getGame().getGameTurn() || !ram->cityCredits.count(a.GetID()))) return base+ChmCombat::bonus(rows,Ram,15,"flatDamage");
    }
    Owned* fire=held(a.getOwner(),Fire);
    // P119: every other ranged unit, siege or not, at sea or in the air, adds damage against the marked city.
    if(fire && a.IsCanAttackRanged() && major(d.getOwner()) && fire->lastTurn==GC.getGame().getGameTurn()) {
        std::map<int,int>::const_iterator mark=fire->cityCredits.find(key(d));
        if(mark!=fire->cityCredits.end() && mark->second!=a.GetID()) {
            int hp=std::max(0,d.GetMaxHitPoints()-d.getDamage()-base);
            return base+hp*ChmCombat::bonus(rows,Fire,5,"remaining")/100;
        }
    }
    return base;
}
static void loss(CvUnit& loser,int opponent) {
    Owned* v=held(loser.getOwner(),Memorial);
    int turn=GC.getGame().getGameTurn();
    if(v && major(opponent) && land(loser) && military(loser.getUnitType()) && v->lastTurn!=turn) {
        v->lastTurn=turn;v->aux+=GET_PLAYER(loser.getOwner()).getProductionNeeded(loser.getUnitType())/2;
    }
}
void beforeCombat(const CvCombatInfo& battle) {
    CvUnit* a=battle.getUnit(BATTLE_UNIT_ATTACKER),*d=battle.getUnit(BATTLE_UNIT_DEFENDER);
    CvCity* city=battle.getCity(BATTLE_UNIT_DEFENDER),*gun=battle.getCity(BATTLE_UNIT_ATTACKER);
    if(a && city && battle.getDamageInflicted(BATTLE_UNIT_ATTACKER)>0) {
        Owned* v=held(a->getOwner(),Ram);
        if(v && melee(*a)){newTurn(*v);v->cityCredits[a->GetID()]=1;}
        v=held(a->getOwner(),Fire);
        // P119: only siege units mark the city.
        if(v && major(city->getOwner()) && a->getUnitCombatType()==type("UNITCOMBAT_SIEGE")) {
            newTurn(*v);v->cityCredits.insert(std::make_pair(key(*city),a->GetID()));
        }
    }
    if(a && city && battle.getFinalDamage(BATTLE_UNIT_ATTACKER)>=a->GetMaxHitPoints()) loss(*a,city->getOwner());
    if(a && d && !battle.getAttackIsRanged() && !battle.getAttackIsBombingMission() && melee(*a)) {
        Owned* v=held(a->getOwner(),LastStand);
        if(v) v->target=(a->GetCurrHitPoints()*2<a->GetMaxHitPoints() &&
            battle.getFinalDamage(BATTLE_UNIT_DEFENDER)>=d->GetMaxHitPoints() && !battle.getDefenderCaptured())?a->GetID():-1;
    }
    if(!gun || !d || !battle.getAttackIsRanged()) return;
    if(battle.getFinalDamage(BATTLE_UNIT_DEFENDER)>=d->GetMaxHitPoints()) loss(*d,gun->getOwner());
    Owned* cannon=held(gun->getOwner(),Cannon);if(!cannon) return;
    int dmg=std::min(d->GetCurrHitPoints(),battle.getDamageInflicted(BATTLE_UNIT_ATTACKER));if(dmg<=0) return;
    int count=1;std::vector<IDInfo> splash;
    for(int dir=0;dir<6;++dir) {CvPlot* t=plotDirection(d->getX(),d->getY(),(DirectionTypes)dir);if(!t) continue;
        for(int i=0;i<t->getNumUnits();++i) {CvUnit* x=t->getUnitByIndex(i);
            if(x && x->IsCombatUnit() && GET_TEAM(gun->getTeam()).isAtWar(x->getTeam()) && !x->isDelayedDeath()) splash.push_back(x->GetIDInfo());}}
    for(size_t i=0;i<splash.size();++i) {CvUnit* x=GetPlayerUnit(splash[i]);if(x){if(dmg>=x->GetCurrHitPoints()) loss(*x,gun->getOwner());x->changeDamage(dmg,gun->getOwner());++count;}}
    cannon->cityCredits[key(*gun)]+=5*count;
}
void killed(CvUnit* winner,CvUnit* loser) {
    if(!winner || !loser) return;
    int w=winner->getOwner(),l=loser->getOwner();
    Owned* v=held(w,LastStand);
    if(v && v->target==winner->GetID()) {winner->changeDamage(-15);v->target=-1;}
    loss(*loser,w);
    if(!major(l) || !loser->IsCombatUnit() || !land(*winner)) return;
    v=held(w,Honours);
    if(v) {
        // Convert legacy class IDs once before appending exact unit IDs.
        if(!v->aux) {
            if(v->usedTargets.size()>HonoursLimit) v->usedTargets.resize(HonoursLimit);
            for(int i=0;i<(int)v->usedTargets.size();++i)
                v->usedTargets[i]=honouredType(w,i);
            v->aux=1;
        }
        // A Legion and a Swordsman have different UnitTypes. A renamed,
        // promoted or merged Swordsman is still a Swordsman.
        const int type=winner->getUnitType();
        if(v->usedTargets.size()<HonoursLimit && !seen(*v,type)) v->usedTargets.push_back(type);
        // Promotion Food is personal, even for duplicate types or after the cap.
        v->cityCredits[winner->GetID()]=1;
    }
    // P136 is no longer dealt; earlier holders keep its effect.
    v=held(w,Songs);
    if(v && !v->cityCredits.count(winner->GetID())) {v->cityCredits[winner->GetID()]=1;v->aux=std::min(12,v->aux+1);}
}
static bool honoured(const CvUnit& u) {
    const int cards[]={Honours,Songs};
    for(int i=0;i<2;++i) {Owned* v=held(u.getOwner(),cards[i]);if(v && v->cityCredits.count(u.GetID())) return true;}
    return false;
}
void promote(CvUnit& u) {
    if(!honoured(u)) return;
    int it,bestDist=INT_MAX;CvCity* best=NULL;CvPlayer& p=GET_PLAYER(u.getOwner());
    for(CvCity* c=p.firstCity(&it);c;c=p.nextCity(&it)) {int d=distance(*u.plot(),*c->plot());
        if(d<bestDist || (d==bestDist && c->GetID()<best->GetID())) {best=c;bestDist=d;}}
    if(best) best->changeFood(speed(15));
}
void upgrade(const CvUnit& old,const CvUnit& next) {
    if(old.getOwner()!=next.getOwner()) return;
    const int cards[]={Honours,Songs,Ram};
    for(int i=0;i<3;++i) {Owned* v=held(old.getOwner(),cards[i]);if(v && v->cityCredits.erase(old.GetID())) v->cityCredits[next.GetID()]=1;}
}
void experience(CvUnit& u,int amount) {
    if(amount<=0 || !has(u.getOwner(),Manual) || !land(u)) return;
    for(int d=0;d<6;++d) {CvPlot* t=plotDirection(u.getX(),u.getY(),(DirectionTypes)d);if(!t) continue;
        for(int i=0;i<t->getNumUnits();++i) {CvUnit* x=t->getUnitByIndex(i);
            if(x && x->getOwner()==u.getOwner() && land(*x) && !x->isDelayedDeath()) x->changeExperience(amount);}}
}
bool passage(const CvUnit& u,int team) {
    if(team==NO_TEAM) return false;
    return has(u.getOwner(),Passage) || (has(u.getOwner(),Immunity) && !GET_TEAM((TeamTypes)team).isMinorCiv() && u.getUnitCombatType()==type("UNITCOMBAT_RECON"));
}
int workRate(const CvUnit& u,int build,int rate) {
    return has(u.getOwner(),Forts) && build==type("BUILD_FORT") ? rate*3/2 : rate;
}
void unitTurn(CvUnit& u) {
    if(!land(u) || !has(u.getOwner(),Forts)) return;
    for(int d=-1;d<6;++d) {
        CvPlot* t=d<0?u.plot():plotDirection(u.getX(),u.getY(),(DirectionTypes)d);
        if(t && t->getOwner()==u.getOwner() && !t->IsImprovementPillaged() &&
           (t->getImprovementType()==type("IMPROVEMENT_FORT") || t->getImprovementType()==type("IMPROVEMENT_CITADEL"))) {
            u.changeDamage(-12);
            if(d<0) u.changeMoves(GC.getMOVE_DENOMINATOR());
            return;
        }
    }
}
// P138: each damaged land unit regains 10 HP per adjacent full-health land unit, up to 30.
// Health is read before anyone heals, so a unit healed to full does not cover others this turn.
void endTurn(CvPlayer& p) {
    if(!has(p.GetID(),Cover)) return;
    std::vector<const CvPlot*> healthy;int it;
    for(CvUnit* u=p.firstUnit(&it);u;u=p.nextUnit(&it)) if(land(*u) && !u->getDamage()) healthy.push_back(u->plot());
    for(CvUnit* u=p.firstUnit(&it);u;u=p.nextUnit(&it)) {
        if(!land(*u) || !u->getDamage()) continue;
        int cover=0;for(size_t i=0;i<healthy.size();++i) if(beside(*healthy[i],*u)) ++cover;
        if(cover) u->changeDamage(-10*std::min(3,cover));
    }
}
}
