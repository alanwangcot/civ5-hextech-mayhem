#include "CvGameCoreDLLPCH.h"
#include "SilverGoldInternal.h"
#include "CvImprovementClasses.h"
#include "CvCityCitizens.h"
#include "CvPolicyClasses.h"
#include "CvReligionClasses.h"

namespace ChmSilverGold {
    static bool meleeLand(const CvUnit& u) {return landArmy(u) && u.getUnitInfo().GetRangedCombat()==0;}
    static bool coastalShip(const CvUnit& u) {return u.getUnitCombatType()==type("UNITCOMBAT_NAVALMELEE");}
    void Spawned(CvUnit& u) {
        Owned* a=held(u.getOwner(),Alps);
        if(a && u.getUnitClassType()==type("UNITCLASS_GREAT_GENERAL")) a->aux=1;
    }
    void Trained(CvUnit* u) {
        if(u && held(u->getOwner(),PrizeCrew) && coastalShip(*u))
            u->setHasPromotion((PromotionTypes)type("PROMOTION_BOARDING_PARTY_1"),true);
    }
    static CvUnit* deploy(CvPlayer& p,int card,int unit,const CvCity* origin=NULL) {
        if(unit==NO_UNIT) return NULL;
        CvPlot* pl=ChmEffects::FindGrantPlot(p,unit,origin);
        if(!pl) return NULL;
        CvUnit* u=p.initUnit((UnitTypes)unit,pl->getX(),pl->getY(),NO_UNITAI,NO_DIRECTION,true);
        if(u) {u->finishMoves();ChmEffects::ReportUnit(*u,card);}
        return u;
    }
    void militaryGrant(CvPlayer& p,Owned& c) {
        switch(c.card) {
        case Boats: {
            CvUnit* boat=deploy(p,c.card,ChmEffects::CivilizationUnit(p,"UNITCLASS_WORKBOAT"),firstCity(p,true));
            if(!boat) return;
            ChmEffects::ReportReward(p,c.card,ChmEffects::RewardUnit,1,boat->getUnitType());
            break;
        }
        case Archers:ChmEffects::QueueReward(p,c.card,ChmEffects::CivilizationUnit(p,"UNITCLASS_ARCHER"),NO_PROMOTION,c.aux);break;
        case CoastGuard: {
            // Two Triremes, each with one free promotion of the player's choice.
            const int trireme=ChmEffects::CivilizationUnit(p,"UNITCLASS_TRIREME");
            // Track arrivals independently of the ship's unspent promotion.
            const int before=c.aux;
            while(c.aux<2) {
                CvUnit* u=deploy(p,c.card,trireme,firstCity(p,true));
                if(!u) break;
                ++c.aux;
                u->setHasPromotion((PromotionTypes)type("PROMOTION_CHM_COAST_GUARD"),true);
                u->testPromotionReady();
            }
            if(c.aux>before) ChmEffects::ReportReward(p,c.card,ChmEffects::RewardUnit,c.aux-before,trireme);
            if(c.aux<2) return;
            break;
        }
        case Legion:
            for(int i=0;i<2;++i) ChmEffects::QueueReward(p,c.card,type("UNIT_FRENCH_FOREIGNLEGION"));
            break;
        case Impi:
            if(!tech(p,"TECH_CIVIL_SERVICE")) return;
            for(int i=0;i<3;++i) ChmEffects::QueueReward(p,c.card,type("UNIT_ZULU_IMPI"),type("PROMOTION_BUFFALO_HORNS"));
            break;
        case Broadside:
            if(!tech(p,"TECH_NAVIGATION")) return;
            p.changeNumResourceTotal((ResourceTypes)type("RESOURCE_IRON"),1);
            ChmEffects::QueueReward(p,c.card,type("UNIT_ENGLISH_SHIPOFTHELINE"),-1,15);
            ChmEffects::QueueReward(p,c.card,ChmEffects::CivilizationUnit(p,"UNITCLASS_PRIVATEER"),-1,15);break;
        case Missionary:{
            ReligionTypes rel=p.getCapitalCity()->GetCityReligions()->GetReligiousMajority();
            if(rel<=RELIGION_PANTHEON) return;
            CvUnit* u=deploy(p,c.card,ChmEffects::CivilizationUnit(p,"UNITCLASS_MISSIONARY"));if(!u) return;
            u->GetReligionData()->SetReligion(rel);u->GetReligionData()->SetReligiousStrength(u->getUnitInfo().GetReligiousStrength());
            u->GetReligionData()->SetSpreadsLeft(4);
            ChmEffects::ReportReward(p,c.card,ChmEffects::RewardUnit,1,u->getUnitType());
            break;
        }
        case Standard:ChmEffects::QueueReward(p,c.card,"UNITCLASS_GREAT_GENERAL");break;
        case Merchant:ChmEffects::QueueReward(p,c.card,"UNITCLASS_MERCHANT");break;
        default:return;
        }
        c.charges=0;
    }
    bool FreePromotion(CvUnit& u,bool spend) {
        const PromotionTypes mark=(PromotionTypes)type("PROMOTION_CHM_COAST_GUARD");
        if(!u.isHasPromotion(mark)) return false;
        if(spend) u.setHasPromotion(mark,false);
        return true;
    }
    // G34 trains Minutemen in place of the ordinary Musketman. A civilization's own Musketman replacement stays.
    int ReplaceUnit(const CvPlayer& p,int unit) {
        return unit==type("UNIT_MUSKETMAN") && held(p.GetID(),America) ? type("UNIT_AMERICAN_MINUTEMAN") : unit;
    }
    bool CrossMountains(const CvPlayer& p) {
        Owned* c=held(p.GetID(),Alps);return c && (c->aux || p.getGreatGeneralsCreated()>0);
    }
    int MountainDamage(const CvUnit& u,int damage) {
        return held(u.getOwner(),Alps) && GET_PLAYER(u.getOwner()).getCivilizationType()==type("CIVILIZATION_CARTHAGE")?damage/2:damage;
    }
    static int ironStrength(const CvUnit& u) {
        return held(u.getOwner(),Iron) && u.getUnitInfo().GetResourceQuantityRequirement((ResourceTypes)type("RESOURCE_IRON"))>0 ? 10:0;
    }
    int Defense(const CvUnit& u,const CvPlot* pl, ChmCombat::Rows* rows) {
        if(!pl) pl=u.plot();if(!pl) return 0;
        if(!landArmy(u)) return 0;
        int n=held(u.getOwner(),HillGuard) && pl->isHills()?15:0;
        ChmCombat::bonus(rows,HillGuard,n);
        return n+ChmCombat::bonus(rows,Iron,ironStrength(u));
    }
    int Attack(const CvPlot* pl,const CvUnit& attacker, ChmCombat::Rows* rows) {
        const int camp=pl && held(attacker.getOwner(),Camp) && pl->getImprovementType()==type("IMPROVEMENT_BARBARIAN_CAMP")?10:0;
        ChmCombat::bonus(rows,Camp,camp);
        return camp+ChmCombat::bonus(rows,Iron,landArmy(attacker)?ironStrength(attacker):0);
    }
    int RangedDamage(const CvUnit* u,int damage, ChmCombat::Rows* rows) {
        if(!u || !u->plot() || !held(u->getOwner(),Shields) || !meleeLand(*u)) return damage;
        for(int i=0;i<NUM_DIRECTION_TYPES;++i) {
            CvPlot* pl=plotDirection(u->getX(),u->getY(),(DirectionTypes)i);
            if(!pl) continue;
            for(int j=0;j<pl->getNumUnits();++j) {
                CvUnit* other=pl->getUnitByIndex(j);
                if(other && other->getOwner()==u->getOwner() && !other->isDelayedDeath() && meleeLand(*other)) return damage*(100+ChmCombat::bonus(rows,Shields,-15,"received"))/100;
            }
        }
        return damage;
    }
    int ForestSight(const CvUnit& u) {
        int extra=landArmy(u) && held(u.getOwner(),America) ? 1:0;
        if(!u.isEmbarked() && held(u.getOwner(),Scouts) && u.getUnitCombatType()==type("UNITCOMBAT_RECON") && u.plot() && u.plot()->getFeatureType()==type("FEATURE_FOREST")) ++extra;
        return extra;
    }
    void ScoutFeatureSight(CvPlot& pl,bool add) {
        for(int i=0;i<pl.getNumUnits();++i) {
            CvUnit* u=pl.getUnitByIndex(i);
            if(u && !u->isEmbarked() && u->canChangeVisibility() && held(u->getOwner(),Scouts) && u->getUnitCombatType()==type("UNITCOMBAT_RECON"))
                pl.changeAdjacentSight(u->getTeam(),u->visibilityRange(),add,u->getSeeInvisibleType(),u->getFacingDirection(true));
        }
    }
    void updateSight(CvPlayer& p,int added,bool grant) {
        int it;for(CvUnit* u=p.firstUnit(&it);u;u=p.nextUnit(&it)) {
            if(!u->plot() || !u->canChangeVisibility() || (added==Scouts && u->isEmbarked())) continue;
            if(added==America ? !landArmy(*u) : u->getUnitCombatType()!=type("UNITCOMBAT_RECON") || u->plot()->getFeatureType()!=type("FEATURE_FOREST")) continue;
            int range=u->visibilityRange();
            u->plot()->changeAdjacentSight(u->getTeam(),range-(grant?1:0),false,u->getSeeInvisibleType(),u->getFacingDirection(true));
            u->plot()->changeAdjacentSight(u->getTeam(),range-(grant?0:1),true,u->getSeeInvisibleType(),u->getFacingDirection(true));
        }
    }
    static bool discountedMove(const CvUnit& u,const CvPlot& from,const CvPlot& to) {
        return held(u.getOwner(),Mile) && from.getRouteType()!=NO_ROUTE && !from.IsRoutePillaged() &&
            to.getTeam()!=NO_TEAM && GET_TEAM(u.getTeam()).isAtWar(to.getTeam()) && distance(from,to)==1;
    }
    int MovementCost(const CvUnit& u,const CvPlot& from,const CvPlot& to,int base) {
        return discountedMove(u,from,to) ? std::min(base,GC.getMOVE_DENOMINATOR()/2):base;
    }
    void Killed(CvUnit* winner,CvUnit* loser) {
        if(!winner || !loser || !winner->plot() || loser->getOwner()>=MAX_MAJOR_CIVS || !isMilitary(*loser) ||
           !held(winner->getOwner(),Standard)) return;
        CvPlayer& p=GET_PLAYER(winner->getOwner());int it;
        for(CvUnit* g=p.firstUnit(&it);g;g=p.nextUnit(&it)) if(g->plot() && g->getUnitClassType()==type("UNITCLASS_GREAT_GENERAL") &&
            !g->isDelayedDeath() && distance(*winner->plot(),*g->plot())<=2) {
            int strength=loser->getUnitInfo().GetCombat();if(!strength) strength=loser->getUnitInfo().GetRangedCombat();
            p.ChangeFaith(strength);p.changeCombatExperience(strength/2);break;
        }
    }
    void ClearCamp(CvPlayer& p) {if(held(p.GetID(),Camp)) p.changeJONSCulture(ChmEffects::SpeedAmount(20));}
    void SpecialistConcert(CvUnit& u) {
        if(held(u.getOwner(),Concerts) && GET_PLAYER(u.getOwner()).getCapitalCity()) {
            const int award=ChmEffects::SpeedAmount(40);
            GET_PLAYER(u.getOwner()).changeJONSCulture(award);
            GET_PLAYER(u.getOwner()).getCapitalCity()->ChangeJONSCultureStored(award);
        }
    }
    void Spread(CvUnit& u) {
        if(held(u.getOwner(),Missionary) && u.getUnitClassType()==type("UNITCLASS_MISSIONARY")) GET_PLAYER(u.getOwner()).GetTreasury()->ChangeGold(ChmEffects::SpeedAmount(25));
    }
    bool CanRepair(const CvUnit& u,int build) {
        return held(u.getOwner(),Repair) && build==type("BUILD_REPAIR");
    }
    int SignalProduction(const CvCity& c,int unit) {
        Owned* signal=held(c.getOwner(),Signals);
        if(!signal || unit==NO_UNIT || !GC.getUnitInfo((UnitTypes)unit)->IsMilitaryProduction()) return 0;
        std::map<int,int>::const_iterator it=signal->cityCredits.find(c.GetID());
        return it!=signal->cityCredits.end() && it->second>0?25:0;
    }
    int CityAttack(const CvCity& c,int base, ChmCombat::Rows* rows) {return held(c.getOwner(),Signals)?base*(100+ChmCombat::bonus(rows,Signals,15))/100:base;}
    void CityHit(CvCity& c) {
        Owned* signal=held(c.getOwner(),Signals);if(!signal) return;
        signal->cityCredits[-1-c.GetID()]=3;
        CvCity* ally=nearest(GET_PLAYER(c.getOwner()),*c.plot(),&c);
        if(ally) signal->cityCredits[ally->GetID()]=3;
    }
    void EndTurn(CvPlayer& p) {
        int it,turn=GC.getGame().getGameTurn();
        Owned* dock=held(p.GetID(),Drydock);
        if(dock && dock->lastTurn!=turn) {
            dock->lastTurn=turn;
            for(CvUnit* u=p.firstUnit(&it);u;u=p.nextUnit(&it)) if(u->getDomainType()==DOMAIN_SEA && isMilitary(*u) &&
                u->plot() && u->plot()->isOwned() && u->getDamage() &&
                (!u->hasMoved() || !GET_TEAM(u->getTeam()).isAtWar(u->plot()->getTeam()))) u->changeDamage(-30);
        }
        Owned* night=held(p.GetID(),Night);
        if(night && night->lastTurn!=turn) {
            night->lastTurn=turn;
            for(CvCity* c=p.firstCity(&it);c;c=p.nextCity(&it)) {CvUnit* u=c->GetGarrisonedUnit();
                if(u && landArmy(*u) && u->getDamage()) u->changeDamage(-8);}
        }
        Owned* signal=held(p.GetID(),Signals);
        if(signal && signal->lastTurn!=turn) {
            signal->lastTurn=turn;
            for(std::map<int,int>::iterator f=signal->cityCredits.begin();f!=signal->cityCredits.end();) {
                if(f->first<0) {
                    CvCity* c=p.getCity(-1-f->first);if(c && c->getDamage()>0) c->changeDamage(-5);
                }
                if(--f->second<=0) signal->cityCredits.erase(f++);else ++f;
            }
        }
    }
}

