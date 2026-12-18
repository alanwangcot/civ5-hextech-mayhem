#include "CvGameCoreDLLPCH.h"
#include "CHMHeritage.h"
#include "../expansion/SilverGoldInternal.h"

namespace ChmHeritage
{
    using ChmSilverGold::held;
    using ChmSilverGold::tech;
    using ChmSilverGold::type;

    // Do not edit the shared civilization info. Two players can have the same
    // civilization and different cards. The Nau is additional, never a swap.
    struct Swap
    {
        int card;
        bool unit;
        int cls,ordinary,unique;
    };

    static const Swap* swaps()
    {
        static const Swap entries[] = {
            {Stele,false,type("BUILDINGCLASS_MONUMENT"),type("BUILDING_MONUMENT"),type("BUILDING_STELE")},
            {Hanse,false,type("BUILDINGCLASS_BANK"),type("BUILDING_BANK"),type("BUILDING_HANSE")},
            {Impi,false,type("BUILDINGCLASS_BARRACKS"),type("BUILDING_BARRACKS"),type("BUILDING_IKANDA")},
            {Bowman,true,type("UNITCLASS_ARCHER"),type("UNIT_ARCHER"),type("UNIT_BABYLONIAN_BOWMAN")},
            {Elephant,true,type("UNITCLASS_KNIGHT"),type("UNIT_KNIGHT"),type("UNIT_SIAMESE_WARELEPHANT")},
            {Impi,true,type("UNITCLASS_PIKEMAN"),type("UNIT_PIKEMAN"),type("UNIT_ZULU_IMPI")},
            {Greece,true,type("UNITCLASS_SPEARMAN"),type("UNIT_SPEARMAN"),type("UNIT_GREEK_HOPLITE")},
            {Greece,true,type("UNITCLASS_HORSEMAN"),type("UNIT_HORSEMAN"),type("UNIT_GREEK_COMPANIONCAVALRY")},
            {0,false,0,0,0}
        };
        return entries;
    }

    bool Implemented(int card)
    {
        return card==Stele || card==Bowman || card==Nau || card==Hanse ||
               card==Elephant || card==Impi || card==Greece;
    }

    bool Eligible(CvPlayer& p,int card)
    {
        if(!Implemented(card)) return false;
        if(card==Nau)
            return p.getCivilizationType()!=type("CIVILIZATION_PORTUGAL") &&
                   !tech(p,"TECH_STEAM_POWER") && ChmSilverGold::firstCity(p,true)!=NULL;
        if(card==Stele && GC.getGame().isOption(GAMEOPTION_NO_RELIGION)) return false;
        if(card==Hanse && GC.getGame().GetNumMinorCivsEver()==0) return false;
        if(card==Bowman && tech(p,"TECH_CONSTRUCTION")) return false;
        const CvCivilizationInfo& civ=p.getCivilizationInfo();
        for(const Swap* s=swaps();s->card;++s)
            if(s->card==card && (s->unit ? civ.getCivilizationUnits(s->cls) :
                     civ.getCivilizationBuildings(s->cls))!=s->ordinary) return false;
        return true;
    }

    static int replacement(const CvPlayer& p,int item,bool unit)
    {
        for(const Swap* s=swaps();s->card;++s)
            if(s->unit==unit && s->ordinary==item)
                return held(p.GetID(),s->card) ? s->unique:item;
        return item;
    }

    int ReplaceUnit(const CvPlayer& p,int unit) {return replacement(p,unit,true);}
    int ReplaceBuilding(const CvPlayer& p,int b) {return replacement(p,b,false);}

    bool AdditionalUnit(const CvPlayer& p,int unit)
    {
        return held(p.GetID(),Nau) && unit==type("UNIT_PORTUGUESE_NAU");
    }

    int Flanking(const CvUnit& u)
    {
        return held(u.getOwner(),Elephant) && u.getUnitType()==type("UNIT_SIAMESE_WARELEPHANT") ? 15:0;
    }

    static void changeBuilding(CvCity& c,BuildingTypes from,BuildingTypes to)
    {
        CvCityBuildings* b=c.GetCityBuildings();
        const int real=b->GetNumRealBuilding(from);
        const int freeCount=b->GetNumFreeBuilding(from);
        if(real)
        {
            const PlayerTypes owner=(PlayerTypes)b->GetBuildingOriginalOwner(from);
            const int time=b->GetBuildingOriginalTime(from);
            b->SetNumRealBuilding(from,0);
            if(!b->GetNumBuilding(to)) b->SetNumRealBuildingTimed(to,real,false,owner,time);
        }
        if(freeCount)
        {
            b->SetNumFreeBuilding(from,0);
            if(!b->GetNumBuilding(to)) b->SetNumFreeBuilding(to,freeCount);
        }
        const int progress=b->GetBuildingProductionTimes100(from);
        if(progress>0)
        {
            b->SetBuildingProductionTimes100(to,b->GetBuildingProductionTimes100(to)+progress);
            b->SetBuildingProductionTimes100(from,0);
            b->SetBuildingProductionTime(to,b->GetBuildingProductionTime(from));
            b->SetBuildingProductionTime(from,0);
        }
    }

    static void changeUnit(CvCity& c,UnitTypes from,UnitTypes to)
    {
        const int progress=c.getUnitProductionTimes100(from);
        if(progress>0)
        {
            c.setUnitProductionTimes100(to,c.getUnitProductionTimes100(to)+progress);
            c.setUnitProductionTimes100(from,0);
            c.setUnitProductionTime(to,c.getUnitProductionTime(from));
            c.setUnitProductionTime(from,0);
        }
    }

    // Orders retain their class, accumulated production and position. Only
    // Knights and elephants differ in resources reserved while in production.
    static void changeCities(CvPlayer& p,bool unit,int from,int to,int horses)
    {
        if(from==to) return;
        int it;
        for(CvCity* c=p.firstCity(&it);c;c=p.nextCity(&it))
        {
            if(unit) changeUnit(*c,(UnitTypes)from,(UnitTypes)to);
            else changeBuilding(*c,(BuildingTypes)from,(BuildingTypes)to);
            for(OrderData* o=c->headOrderQueueNode();o;o=c->nextOrderQueueNode(o))
            {
                if(o->eOrderType!=(unit ? ORDER_TRAIN:ORDER_CONSTRUCT) || o->iData1!=from) continue;
                o->iData1=to;
                if(horses) p.changeNumResourceUsed((ResourceTypes)type("RESOURCE_HORSE"),horses);
            }
        }
    }

    void Turn(CvPlayer& p)
    {
        ChmEffects::Owned* item=held(p.GetID(),Nau);
        if(!item || !item->aux || !tech(p,"TECH_ASTRONOMY")) return;
        const UnitTypes nau=(UnitTypes)type("UNIT_PORTUGUESE_NAU");
        int it;
        for(CvCity* c=p.firstCity(&it);c;c=p.nextCity(&it))
        {
            if(!c->isCoastal(GC.getMIN_WATER_SIZE_FOR_OCEAN())) continue;
            CvPlot* plot=ChmEffects::FindGrantPlot(p,nau,c);
            if(!plot) continue;
            CvUnit* u=p.initUnit(nau,plot->getX(),plot->getY(),NO_UNITAI,NO_DIRECTION,true);
            if(!u) return;
            item->aux=0;
            u->finishMoves();
            ChmEffects::ReportUnit(*u,Nau);
            ChmEffects::ReportReward(p,Nau,ChmEffects::RewardUnit,1,nau);
            return;
        }
    }

    void Tech(int team,int acquired)
    {
        if(acquired!=type("TECH_ASTRONOMY")) return;
        for(int i=0;i<MAX_MAJOR_CIVS;++i)
        {
            CvPlayer& p=GET_PLAYER((PlayerTypes)i);
            if(p.isAlive() && p.getTeam()==team) Turn(p);
        }
    }

    void Pick(CvPlayer& p,ChmEffects::Owned& item)
    {
        if(item.card==Nau) {item.aux=1;Turn(p);return;}
        for(const Swap* s=swaps();s->card;++s)
            if(s->card==item.card) changeCities(p,s->unit,s->ordinary,s->unique,item.card==Elephant ? -1:0);
    }

    void AfterRevoke(CvPlayer& p,int card)
    {
        if(!Implemented(card)) return;
        if(card==Nau)
        {
            const int nativeShip=p.getCivilizationInfo().getCivilizationUnits(type("UNITCLASS_CARAVEL"));
            changeCities(p,true,type("UNIT_PORTUGUESE_NAU"),nativeShip,0);
            return;
        }
        for(const Swap* s=swaps();s->card;++s)
            if(s->card==card) changeCities(p,s->unit,s->unique,s->ordinary,card==Elephant ? 1:0);
    }
}
