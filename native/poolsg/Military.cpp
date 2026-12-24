#include "CvGameCoreDLLPCH.h"
#include "Internal.h"
namespace ChmPoolSG
{
    static bool solo(const CvUnit& u) {
        for(int d=0;d<6;++d){CvPlot* pl=plotDirection(u.getX(),u.getY(),(DirectionTypes)d);if(!pl)continue;
            for(int n=0;n<pl->getNumUnits();++n){CvUnit* v=pl->getUnitByIndex(n);if(v->getOwner()==u.getOwner()&&isMilitary(*v))return false;}}
        return true;
    }
    int Attack(const CvUnit& u,const CvUnit* target,bool ranged, ChmCombat::Rows* rows) {
        int out=0;
        if(Has(u.getOwner(),Unarmed) && strategic(GET_PLAYER(u.getOwner()))){
            bool free=true;for(int i=0;i<GC.getNumResourceInfos();++i)if(u.getUnitInfo().GetResourceQuantityRequirement(i)>0){free=false;break;}
            if(free)out+=ChmCombat::bonus(rows,Unarmed,15);}
        if(!target || !landArmy(u) || !isMilitary(*target))return out;
        if(Has(u.getOwner(),Underdog) && target->GetBaseCombatStrengthTimes100(true)<u.GetBaseCombatStrengthTimes100(true))out+=ChmCombat::bonus(rows,Underdog,33);
        if(ranged && Has(u.getOwner(),Aim) && target->getDamage()>0)out+=ChmCombat::bonus(rows,Aim,15);
        return out;
    }
    int Defend(const CvUnit& u,const CvUnit* attacker, ChmCombat::Rows* rows) {
        int out=Attack(u,NULL,false,rows);
        // G88: -15% when a military unit with higher base Combat Strength attacks.
        if(attacker && Has(u.getOwner(),Underdog) && landArmy(u) && isMilitary(*attacker) &&
           attacker->GetBaseCombatStrengthTimes100(true)>u.GetBaseCombatStrengthTimes100(true))out+=ChmCombat::bonus(rows,Underdog,-15);
        return out;
    }
    static int targetIndex(Owned& s,int owner,int unit,bool add) {
        for(size_t i=0;i+2<s.usedTargets.size();i+=3)if(s.usedTargets[i]==owner && s.usedTargets[i+1]==unit)return (int)i;
        if(!add)return -1;int i=(int)s.usedTargets.size();s.usedTargets.push_back(owner);s.usedTargets.push_back(unit);s.usedTargets.push_back(-1);return i;
    }
    int FinalDamage(const CvUnit* att,const CvUnit* def,int n,bool ranged, ChmCombat::Rows* offense, ChmCombat::Rows* defense) {
        if(!def || n<=0)return n;
        if(att && landArmy(*att)){
            if(ranged && Has(att->getOwner(),Isolate) && isMilitary(*def) && solo(*def))n=n*(100+ChmCombat::bonus(offense,Isolate,50,"damage"))/100;
            Owned* a=held(att->getOwner(),Assist);if(a && isMilitary(*def)){
                int i=targetIndex(*a,def->getOwner(),def->GetID(),false);
                if(i>=0 && a->usedTargets[i+2]>=0 && a->usedTargets[i+2]!=att->GetID())n=n*(100+ChmCombat::bonus(offense,Assist,20,"damage"))/100;
            }
        }
        Owned* s=held(def->getOwner(),Shield);if(s && landArmy(*def) && !seen(s->usedTargets,def->GetID()))n=std::max(1,n+ChmCombat::bonus(defense,Shield,-10,"flatReceived"));
        return n;
    }
    static void assistHit(CvUnit* att,CvUnit* def) {
        if(!landArmy(*att))return;
        Owned* a=held(att->getOwner(),Assist);
        if(a && def && isMilitary(*def)){
            int i=targetIndex(*a,def->getOwner(),def->GetID(),true);
            int& v=a->usedTargets[i+2];if(v==-1)v=att->GetID();
        }
    }
    void Hit(CvUnit* att,CvUnit* def,CvCity* city) {
        if(def){Owned* s=held(def->getOwner(),Shield);if(s && landArmy(*def))first(*s,def->GetID());}
        if(!att)return;
        assistHit(att,def);
        // Any ranged attacker can block unit healing. Only siege blocks city healing.
        if(!att->IsCanAttackRanged() || (city && att->getUnitCombatType()!=type("UNITCOMBAT_SIEGE")))return;
        Owned* s=held(att->getOwner(),SiegeLock);
        if(s && (def || city)){int key=def?def->GetID():-1-city->plot()->GetPlotIndex();
            int i=targetIndex(*s,def?def->getOwner():city->getOwner(),key,true);
            int& phase=s->usedTargets[i+2];phase=(key>=0 && phase>=2)?3:1;}
    }
    static bool healBlocked(int owner,int key) {
        for(int i=0;i<MAX_MAJOR_CIVS;++i){Owned* s=held(i,SiegeLock);if(!s)continue;
            int k=targetIndex(*s,owner,key,false);if(k>=0 && s->usedTargets[k+2]>=(key<0?1:2))return true;}
        return false;
    }
    bool BlocksHeal(const CvUnit& u){return healBlocked(u.getOwner(),u.GetID());}
    bool BlocksHeal(const CvCity& c){return healBlocked(c.getOwner(),-1-c.plot()->GetPlotIndex());}
    void BeginHealing(CvPlayer& p){
        for(int i=0;i<MAX_MAJOR_CIVS;++i){Owned* s=held(i,SiegeLock);if(!s)continue;
            for(size_t j=0;j+2<s->usedTargets.size();j+=3)if(s->usedTargets[j]==p.GetID() && s->usedTargets[j+1]>=0)s->usedTargets[j+2]=2;}
    }
    void FinishedHealing(CvPlayer& p,bool cities) {
        for(int i=0;i<MAX_MAJOR_CIVS;++i){Owned* s=held(i,SiegeLock);if(!s)continue;
            for(int j=(int)s->usedTargets.size()-3;j>=0;j-=3){
                if(s->usedTargets[j]!=p.GetID() || (s->usedTargets[j+1]<0)!=cities)continue;
                if(!cities && s->usedTargets[j+2]==3)s->usedTargets[j+2]=1;
                else if(cities || s->usedTargets[j+2]==2)s->usedTargets.erase(s->usedTargets.begin()+j,s->usedTargets.begin()+j+3);
            }}
    }
    bool CanHealMoved(const CvUnit& u) {
        if(!Has(u.getOwner(),Rest) || !landArmy(u) || !u.plot())return false;
        if(u.plot()->getOwner()==u.getOwner())return true;
        for(int d=0;d<6;++d){CvPlot* pl=plotDirection(u.getX(),u.getY(),(DirectionTypes)d);if(pl && pl->isCity() && pl->getOwner()==u.getOwner())return true;}
        return false;
    }
    static bool bomber(const CvUnit& u) {
        return u.getUnitCombatType()==type("UNITCOMBAT_BOMBER") && u.getUnitInfo().GetNukeDamageLevel()<0;
    }
    // Bombers keep one attack after rebasing. The negative key records the turn, so they cannot rebase again.
    void Rebased(CvUnit& u) {
        Owned* s=held(u.getOwner(),Rebase);if(!s || !u.plot() || !u.plot()->isCity() || u.plot()->getOwner()!=u.getOwner())return;
        if(bomber(u)){s->cityCredits[-1-u.GetID()]=now()+1;u.setMoves(u.maxMoves());}
        if(!u.canAirDefend())return;
        u.SetActivityType(ACTIVITY_INTERCEPT);s->cityCredits[u.GetID()]=u.plot()->GetPlotIndex()+1;
    }
    bool CanRebaseAgain(const CvUnit& u) {
        const Owned* s=held(u.getOwner(),Rebase);if(!s)return true;
        const std::map<int,int>::const_iterator spent=s->cityCredits.find(-1-u.GetID());
        return spent==s->cityCredits.end() || spent->second!=now()+1;
    }
    int CityAttack(const CvUnit& u){return Has(u.getOwner(),Rebuild)?10:0;}
    bool CanInterceptAfterRebase(const CvUnit& unit) {
        const Owned* card=held(unit.getOwner(),Rebase);
        const CvPlot* base=unit.plot();
        if(!card || !base) return false;
        const std::map<int,int>::const_iterator entry=card->cityCredits.find(unit.GetID());
        const int baseKey=base->GetPlotIndex()+1;
        return entry!=card->cityCredits.end() && (entry->second==baseKey || entry->second==-baseKey);
    }
    int Intercept(const CvUnit& u,int n,bool commit, ChmCombat::Rows* rows) {
        if(n<=0 || !CanInterceptAfterRebase(u)) return n;
        int& base=held(u.getOwner(),Rebase)->cityCredits.find(u.GetID())->second;
        if(base<0) return n;
        // Keep the aircraft eligible at this base after the bonus is spent.
        if(commit) base=-base;
        return n+ChmCombat::bonus(rows,Rebase,20,"intercept");
    }
    void CaptureStart(CvPlayer& p,CvCity& c) {
        Owned* s=held(p.GetID(),Rebuild);if(!s || seen(s->usedTargets,c.plot()->GetPlotIndex()))return;
        s->cityCredits.clear();s->target=c.plot()->GetPlotIndex();
        for(int i=0;i<GC.getNumBuildingInfos();++i)if(c.GetCityBuildings()->GetNumBuilding((BuildingTypes)i)>0 && organic(c,i)){
            CvBuildingEntry* e=GC.getBuildingInfo((BuildingTypes)i);
            s->cityCredits[e->GetBuildingClassType()]=e->GetProductionCost();
        }
    }
    void CaptureFinish(CvPlayer& p,CvCity& c) {
        Owned* s=held(p.GetID(),Rebuild);if(!s || s->target!=c.plot()->GetPlotIndex() || !first(*s,s->target))return;
        s->target=-1;CvCity* best=NULL;int build=-1,cost=-1,closest=INT_MAX,it;
        for(std::map<int,int>::const_iterator x=s->cityCredits.begin();x!=s->cityCredits.end();++x){
            if(x->second<cost)continue;
            int b=p.getCivilizationInfo().getCivilizationBuildings(x->first);
            if(b<0 || c.GetCityBuildings()->GetNumBuilding((BuildingTypes)b)>0)continue;
            for(CvCity* o=p.firstCity(&it);o;o=p.nextCity(&it)){if(o==&c || !o->canConstruct((BuildingTypes)b))continue;
                int d=distance(*c.plot(),*o->plot());if(x->second>cost || (x->second==cost && d<closest)){best=o;build=b;cost=x->second;closest=d;}}
        }
        s->cityCredits.clear();
        if(best)best->GetCityBuildings()->SetNumFreeBuilding((BuildingTypes)build,1);else cash(p,amount(40));
    }
    // S128 Privateer's Letter. BNW does not say which unit plundered, but only one military unit can stand
    // on the trade unit's tile: the plunderer.
    int Plundered(CvPlayer& p,const CvPlot& plot,int gold){
        if(!Has(p.GetID(),Privateer))return gold;
        for(int i=0;i<plot.getNumUnits();++i){CvUnit* u=plot.getUnitByIndex(i);
            if(u->getOwner()==p.GetID() && isMilitary(*u)){u->changeDamage(-30);u->changeExperience(10);break;}}
        return gold*3/2;
    }
    // G143 Lend-Lease: a unit gifted to another player pays 25% of its Production cost. The gift keeps the
    // mark, so passing a unit back and forth pays only once.
    void Gifted(CvUnit& u){
        if(!Has(u.getOwner(),LendLease))return;
        const PromotionTypes mark=(PromotionTypes)type("PROMOTION_CHM_LEND_LEASE");
        if(u.isHasPromotion(mark))return;
        u.setHasPromotion(mark,true);
        CvPlayer& p=GET_PLAYER(u.getOwner());cash(p,p.getProductionNeeded(u.getUnitType())/4);
    }
}
