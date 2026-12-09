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
        int t=ChmUnits::Infantry(p);ChmEffects::QueueType(p,t);ChmEffects::QueueType(p,t);return;
    }
    int strength=-1,unit=-1;
    for(int i=0;i<GC.getNumUnitClassInfos();++i) {
        int candidate=p.getCivilizationInfo().getCivilizationUnits((UnitClassTypes)i);
        if(candidate<0) continue;
        CvUnitEntry* info=GC.getUnitInfo((UnitTypes)candidate);
        int score=info->GetRangedCombat();
        if(info->GetDomainType()!=DOMAIN_LAND || info->GetProductionCost()<=0 || info->GetNukeDamageLevel()>=0 || score<=strength || score<=0) continue;
        if(v.card==Skirmish) {
            TechTypes t=(TechTypes)info->GetPrereqAndTech();
            if(t!=NO_TECH && GC.getTechInfo(t)->GetEra()>GC.getGame().getCurrentEra()) continue;
        } else {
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
    ChmEffects::QueueType(p,unit,-1,v.card==Skirmish?15:0);
}
void upgradeUnitPromos(CvUnit& u) {
    if(!has(u.getOwner(),Skirmish) || !land(u) || !u.isRanged()) return;
    int cls=u.getUnitCombatType();
    PromotionTypes move=(PromotionTypes)type("PROMOTION_CAN_MOVE_AFTER_ATTACKING");
    if((cls==type("UNITCOMBAT_ARCHER") || cls==type("UNITCOMBAT_GUN")) && !u.isHasPromotion(move)) {
        Owned* item=held(u.getOwner(),Skirmish);
        if(!seen(*item,u.GetID())) item->usedTargets.push_back(u.GetID());
        u.setHasPromotion(move,true);
    }
}
void unitCreated(CvUnit& u) {upgradeUnitPromos(u);}
int combatBonus(const CvUnit& u,const CvPlot* site,bool defense) {
    if(!land(u)) return 0;
    int n=0,p=u.getOwner();Owned* v=held(p,Honours);if(v) n+=3*(int)v->usedTargets.size();
    if(has(p,LastStand) && u.GetCurrHitPoints()*2<u.GetMaxHitPoints()) n+=100;
    if(!site) site=u.plot();if(!site) return n;
    if(has(p,HomeField) && site->getOwner()==p) {
        n+=25;if(defense && site->getRouteType()!=NO_ROUTE && !site->IsRoutePillaged()) n+=10;
    }
    if(has(p,Formation) && (u.getUnitCombatType()==type("UNITCOMBAT_MELEE") || u.getUnitCombatType()==type("UNITCOMBAT_GUN"))) {
        int adjacent=0;
        for(int d=0;d<6;++d) {CvPlot* t=plotDirection(site->getX(),site->getY(),(DirectionTypes)d);if(!t) continue;
            for(int i=0;i<t->getNumUnits();++i) {CvUnit* x=t->getUnitByIndex(i);
                if(x && x!=&u && x->getOwner()==p && x->getUnitClassType()==u.getUnitClassType() && !x->isDelayedDeath()) ++adjacent;}
        }
        n+=adjacent>=3?100:adjacent*33;
    }
    return n;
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
int cityDamage(const CvUnit& a,const CvCity& d,int base) {
    if(melee(a)) {
        Owned* ram=held(a.getOwner(),Ram);
        if(ram && (ram->lastTurn!=GC.getGame().getGameTurn() || !ram->cityCredits.count(a.GetID()))) return base+20;
    }
    Owned* fire=held(a.getOwner(),Fire);
    if(fire && a.getUnitCombatType()==type("UNITCOMBAT_SIEGE") && major(d.getOwner()) && fire->lastTurn==GC.getGame().getGameTurn()) {
        std::map<int,int>::const_iterator mark=fire->cityCredits.find(key(d));
        if(mark!=fire->cityCredits.end() && mark->second!=a.GetID()) {
            int hp=std::max(0,d.GetMaxHitPoints()-d.getDamage()-base);
            return base+hp*8/100;
        }
    }
    return base;
}
static void loss(CvUnit& loser,int opponent) {
    Owned* v=held(loser.getOwner(),Memorial);
    int turn=GC.getGame().getGameTurn();
    if(v && major(opponent) && land(loser) && military(loser.getUnitType()) && v->lastTurn!=turn) {
        v->lastTurn=turn;v->aux+=GET_PLAYER(loser.getOwner()).getProductionNeeded(loser.getUnitType());
    }
}
void beforeCombat(const CvCombatInfo& battle) {
    CvUnit* a=battle.getUnit(BATTLE_UNIT_ATTACKER),*d=battle.getUnit(BATTLE_UNIT_DEFENDER);
    CvCity* city=battle.getCity(BATTLE_UNIT_DEFENDER),*gun=battle.getCity(BATTLE_UNIT_ATTACKER);
    if(a && city && battle.getDamageInflicted(BATTLE_UNIT_ATTACKER)>0) {
        Owned* v=held(a->getOwner(),Ram);
        if(v && melee(*a)){newTurn(*v);v->cityCredits[a->GetID()]=1;}
        v=held(a->getOwner(),Fire);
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
    if(v && v->target==winner->GetID()) {winner->changeDamage(-25);v->target=-1;}
    loss(*loser,w);
    if(!major(l) || !loser->IsCombatUnit() || !land(*winner)) return;
    v=held(w,Honours);int cls=winner->getUnitClassType();
    if(v && v->usedTargets.size()<5 && !seen(*v,cls)) v->usedTargets.push_back(cls);
    v=held(w,Songs);
    if(v && !v->cityCredits.count(winner->GetID())) {v->cityCredits[winner->GetID()]=1;v->aux=std::min(12,v->aux+1);}
}
void promote(CvUnit& u) {
    Owned* v=held(u.getOwner(),Songs);if(!v || !v->cityCredits.count(u.GetID())) return;
    int it,bestDist=INT_MAX;CvCity* best=NULL;CvPlayer& p=GET_PLAYER(u.getOwner());
    for(CvCity* c=p.firstCity(&it);c;c=p.nextCity(&it)) {int d=distance(*u.plot(),*c->plot());
        if(d<bestDist || (d==bestDist && c->GetID()<best->GetID())) {best=c;bestDist=d;}}
    if(best) best->changeFood(speed(15));
}
void upgrade(const CvUnit& old,const CvUnit& next) {
    if(old.getOwner()!=next.getOwner()) return;
    const int cards[]={Songs,Ram};
    for(int i=0;i<2;++i) {Owned* v=held(old.getOwner(),cards[i]);if(v && v->cityCredits.erase(old.GetID())) v->cityCredits[next.GetID()]=1;}
    Owned* v=held(old.getOwner(),Skirmish);
    if(v) {
        const PromotionTypes move=(PromotionTypes)type("PROMOTION_CAN_MOVE_AFTER_ATTACKING");
        bool inherited=old.isHasPromotion(move) && !seen(*v,old.GetID());
        if(inherited || GC.getUnitInfo(next.getUnitType())->GetFreePromotions(move))
            v->usedTargets.erase(std::remove(v->usedTargets.begin(),v->usedTargets.end(),next.GetID()),v->usedTargets.end());
        else if(!seen(*v,next.GetID())) std::replace(v->usedTargets.begin(),v->usedTargets.end(),old.GetID(),next.GetID());
    }
}
void experience(CvUnit& u,int amount) {
    if(amount<=0 || !has(u.getOwner(),Manual) || !land(u)) return;
    for(int d=0;d<6;++d) {CvPlot* t=plotDirection(u.getX(),u.getY(),(DirectionTypes)d);if(!t) continue;
        for(int i=0;i<t->getNumUnits();++i) {CvUnit* x=t->getUnitByIndex(i);
            if(x && x->getOwner()==u.getOwner() && land(*x) && !x->isDelayedDeath()) x->changeExperience((amount+1)/2);}}
}
bool passage(const CvUnit& u,int team) {
    if(team==NO_TEAM) return false;
    return has(u.getOwner(),Passage) || (has(u.getOwner(),Immunity) && !GET_TEAM((TeamTypes)team).isMinorCiv() && u.getUnitCombatType()==type("UNITCOMBAT_RECON"));
}
void unitTurn(CvUnit& u) {
    if(!land(u) || !has(u.getOwner(),Forts)) return;
    for(int d=-1;d<6;++d) {
        CvPlot* t=d<0?u.plot():plotDirection(u.getX(),u.getY(),(DirectionTypes)d);
        if(t && t->getOwner()==u.getOwner() && !t->IsImprovementPillaged() &&
           (t->getImprovementType()==type("IMPROVEMENT_FORT") || t->getImprovementType()==type("IMPROVEMENT_CITADEL"))) {
            u.changeDamage(-18);u.changeMoves(GC.getMOVE_DENOMINATOR());return;
        }
    }
}
void endTurn(CvPlayer& p) {
    if(!has(p.GetID(),Cover)) return;
    std::vector<int> healthy;std::set<int> healed;int it;
    for(CvUnit* u=p.firstUnit(&it);u;u=p.nextUnit(&it)) if(land(*u) && !u->getDamage()) healthy.push_back(u->GetID());
    std::sort(healthy.begin(),healthy.end());
    for(size_t i=0;i<healthy.size();++i) {CvUnit* src=p.getUnit(healthy[i]),*best=NULL;
        for(CvUnit* u=p.firstUnit(&it);u;u=p.nextUnit(&it)) {
            if(!land(*u) || !u->getDamage() || healed.count(u->GetID()) || !beside(*src->plot(),*u)) continue;
            if(!best || u->GetCurrHitPoints()<best->GetCurrHitPoints() || (u->GetCurrHitPoints()==best->GetCurrHitPoints() && u->GetID()<best->GetID())) best=u;
        }
        if(best) {healed.insert(best->GetID());best->changeDamage(-20);}
    }
}
}
